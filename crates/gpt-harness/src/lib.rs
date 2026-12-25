//! External agent harness: ChatGPT emits JSON tool requests; we execute locally.

use anyhow::{bail, Context, Result};
use gpt_core::{load_credentials, credentials_path, ChatClient, ThreadState};
use serde::Deserialize;
use serde_json::{json, Value};
use std::io::{self, IsTerminal, Write};
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

const TOOLS_XML: &str = r#"<available-tools>
- list_files: {"path":"relative/dir"}
- read_file: {"path":"relative/file"}
- shell: {"command":"bash one-liner"} or {"command":["argv","..."]}
</available-tools>"#;

#[derive(Debug, Deserialize)]
struct ModelReply {
    #[serde(rename = "type")]
    kind: String,
    name: Option<String>,
    arguments: Option<Value>,
    content: Option<String>,
}

pub fn workspace_root() -> PathBuf {
    std::env::var("GPT_WORKSPACE")
        .map(PathBuf::from)
        .unwrap_or_else(|_| {
            dirs_home()
                .unwrap_or_else(|| PathBuf::from("/"))
                .join("projects")
        })
}

fn dirs_home() -> Option<PathBuf> {
    std::env::var_os("HOME").map(PathBuf::from)
}

fn inside_root(root: &Path, raw: &str) -> Result<PathBuf> {
    let candidate = root.join(raw).canonicalize().with_context(|| format!("resolve {raw}"))?;
    let root = root.canonicalize().unwrap_or_else(|_| root.to_path_buf());
    if candidate.strip_prefix(&root).is_err() {
        bail!("path escapes workspace: {raw}");
    }
    Ok(candidate)
}

fn list_files(root: &Path, path: &str) -> Result<Value> {
    let dir = inside_root(root, path)?;
    let mut names = Vec::new();
    for ent in std::fs::read_dir(&dir)? {
        let ent = ent?;
        let name = ent.file_name().to_string_lossy().into_owned();
        names.push(name);
    }
    names.sort();
    Ok(json!({ "path": path, "entries": names }))
}

fn read_file(root: &Path, path: &str) -> Result<Value> {
    let file = inside_root(root, path)?;
    let meta = std::fs::metadata(&file)?;
    if meta.len() > 2_000_000 {
        bail!("file too large (>2MB): {path}");
    }
    let text = std::fs::read_to_string(&file).with_context(|| format!("read {path}"))?;
    Ok(json!({ "path": path, "content": text }))
}

fn shell(root: &Path, command: &Value) -> Result<Value> {
    let timeout = Duration::from_secs(
        std::env::var("GPT_SHELL_TIMEOUT")
            .ok()
            .and_then(|s| s.parse().ok())
            .unwrap_or(120),
    );
    let started = Instant::now();
    let output = match command {
        Value::String(cmd) => Command::new("bash")
            .arg("-c")
            .arg(cmd)
            .current_dir(root)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .output()
            .context("shell")?,
        Value::Array(argv) => {
            let parts: Vec<String> = argv
                .iter()
                .filter_map(|v| v.as_str().map(str::to_string))
                .collect();
            if parts.is_empty() {
                bail!("shell command list empty");
            }
            Command::new(&parts[0])
                .args(&parts[1..])
                .current_dir(root)
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .output()
                .context("shell argv")?
        }
        _ => bail!("shell command must be string or array"),
    };
    if started.elapsed() > timeout {
        bail!("shell timed out");
    }
    let stdout = String::from_utf8_lossy(&output.stdout).into_owned();
    let stderr = String::from_utf8_lossy(&output.stderr).into_owned();
    Ok(json!({
        "exit_code": output.status.code(),
        "stdout": stdout,
        "stderr": stderr,
    }))
}

fn run_tool(root: &Path, name: &str, args: &Value) -> Result<Value> {
    match name {
        "list_files" => {
            let path = args.get("path").and_then(|v| v.as_str()).unwrap_or(".");
            list_files(root, path)
        }
        "read_file" => {
            let path = args
                .get("path")
                .and_then(|v| v.as_str())
                .context("read_file needs path")?;
            read_file(root, path)
        }
        "shell" => {
            let cmd = args.get("command").context("shell needs command")?;
            shell(root, cmd)
        }
        other => bail!("unknown tool: {other}"),
    }
}

fn parse_model_json(text: &str) -> Result<ModelReply> {
    let trimmed = text.trim();
    serde_json::from_str(trimmed).with_context(|| format!("model JSON parse failed: {trimmed:.200}"))
}

fn tool_result_message(name: &str, value: &Value) -> String {
    format!(
        "<tool-result name=\"{name}\">\n{}\n</tool-result>",
        serde_json::to_string_pretty(value).unwrap_or_else(|_| value.to_string())
    )
}

pub fn run_interactive(system_path: Option<&Path>) -> Result<()> {
    if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
        bail!("TTY required for harness");
    }
    let root = workspace_root();
    std::env::set_current_dir(&root).ok();

    let path = credentials_path();
    let creds = load_credentials(&path).with_context(|| format!("load {}", path.display()))?;
    let model = std::env::var("GPT_MODEL").unwrap_or_else(|_| "gpt-4o".into());
    let client = ChatClient::new(creds, model)?;

    let system = if let Some(p) = system_path {
        std::fs::read_to_string(p).with_context(|| format!("read {}", p.display()))?
    } else {
        String::new()
    };
    if system.is_empty() {
        bail!("harness system prompt missing — set GPT_CLI_CFG/harness/SYSTEM.md");
    }

    eprintln!(
        "Harness (Rust) · workspace {} · Ctrl+C abort step · /quit",
        root.display()
    );

    let mut thread = ThreadState::new_chat();
    let mut session_open = true;
    loop {
        print!("harness› ");
        io::stdout().flush()?;
        let mut line = String::new();
        let n = io::stdin().read_line(&mut line)?;
        if n == 0 {
            break;
        }
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        if line == "/quit" || line == "/q" {
            break;
        }

        let user_body = if session_open {
            session_open = false;
            format!(
                "{system}\n\n{TOOLS_XML}\n\n<context>\n<user-request>\n{line}\n</user-request>\n</context>"
            )
        } else {
            format!("<user-request>\n{line}\n</user-request>")
        };

        let mut steps = 0;
        let mut pending = user_body;
        loop {
            steps += 1;
            if steps > 40 {
                bail!("tool loop limit");
            }
            eprint!("… ");
            io::stderr().flush()?;
            let out = client.send(&pending, &thread)?;
            thread.apply_send(&out);
            eprintln!("ok");

            match parse_model_json(&out.text) {
                Ok(reply) if reply.kind == "tool" => {
                    let name = reply.name.as_deref().unwrap_or_default();
                    let args = reply.arguments.as_ref().unwrap_or(&Value::Null);
                    eprintln!("[tool {name}]");
                    let result = run_tool(&root, name, args)?;
                    pending = tool_result_message(name, &result);
                }
                Ok(reply) if reply.kind == "text" => {
                    if let Some(c) = reply.content {
                        println!("\n{c}\n");
                    }
                    break;
                }
                Ok(reply) if reply.kind == "done" => {
                    println!("[done]");
                    break;
                }
                Ok(_) => {
                    println!("\n{}\n", out.text);
                    break;
                }
                Err(_) => {
                    println!("\n{}\n", out.text);
                    break;
                }
            }
        }
    }
    Ok(())
}

/// Safe path join helper for tests.
#[cfg(test)]
mod tests {
    use super::inside_root;
    use std::path::PathBuf;

    #[test]
    fn path_escape_rejected() {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        assert!(inside_root(&root, "../outside").is_err());
    }
}

fn is_safe_rel(path: &str) -> bool {
    Path::new(path)
        .components()
        .all(|c| !matches!(c, Component::ParentDir | Component::RootDir | Component::Prefix(_)))
}