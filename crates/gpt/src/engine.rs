use anyhow::{Context, Result};
use gpt_core::{credentials_path, load_credentials, ChatClient, ThreadState};

fn model() -> String {
    std::env::var("GPT_MODEL").unwrap_or_else(|_| "gpt-4o".into())
}

fn client() -> Result<ChatClient> {
    let path = credentials_path();
    let creds = load_credentials(&path).with_context(|| format!("load {}", path.display()))?;
    ChatClient::new(creds, model()).context("HTTP client")
}

pub fn list(limit: u32) -> Result<()> {
    let c = client()?;
    for t in c.list_threads(limit)? {
        println!("{}\t{}", t.id, t.title);
    }
    Ok(())
}

pub fn send(message: &str, conversation_id: Option<&str>) -> Result<()> {
    let c = client()?;
    let mut thread = ThreadState::new_chat();
    if let Some(id) = conversation_id {
        let (parent, _) = c.resume_parent_id(id)?;
        thread.conversation_id = Some(id.trim().trim_start_matches("WEB:").to_string());
        thread.parent_message_id = parent;
    }
    let out = c.send(message, &thread)?;
    eprintln!("[conversation {}]", out.conversation_id);
    println!("{}", out.text);
    Ok(())
}

pub fn repl() -> Result<()> {
    use std::io::IsTerminal;

    let c = client()?;
    let m = model();
    if crate::stdin_paste::want_ratatui_tui()
        && std::io::stdin().is_terminal()
        && std::io::stdout().is_terminal()
    {
        return crate::tui::run_chat(c, m);
    }
    repl_stdio(c, m)
}

fn repl_stdio(c: ChatClient, model: String) -> Result<()> {
    use std::io::{self, BufRead, Write};

    if crate::stdin_paste::herdr_pane() {
        eprintln!(
            "Herdr pane: line REPL (cola com Ctrl+Shift+V, /paste, ou Shift+Insert). GPT_TUI=force para TUI."
        );
    }
    eprintln!("ChatGPT (Rust) — /paste prompts multiline · /list /quit · model {model}");
    let mut thread = ThreadState::new_chat();
    let mut injected: Option<String> = None;
    loop {
        print!("chatgpt› ");
        io::stdout().flush()?;
        let mut line = if let Some(s) = injected.take() {
            s
        } else if let Some(pending) = crate::stdin_paste::drain_pending() {
            pending
        } else {
            let mut buf = String::new();
            let n = io::stdin().read_line(&mut buf)?;
            if n == 0 {
                break;
            }
            buf
        };
        if line.ends_with('\n') {
            line = line.trim_end_matches('\n').to_string();
        }
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        if line == "/quit" || line == "/q" {
            break;
        }
        if line == "/paste" {
            let dir = std::env::temp_dir().join(format!("gpt-paste-{}", std::process::id()));
            match crate::clipboard::paste_clipboard(&dir) {
                Ok(chunk) => {
                    injected = Some(chunk);
                    continue;
                }
                Err(e) => {
                    eprintln!("paste: {e}");
                    continue;
                }
            }
        }
        if line == "/list" {
            for t in c.list_threads(30)? {
                println!("  {}  {}", &t.id[..8.min(t.id.len())], t.title);
            }
            continue;
        }
        if line == "/new" {
            thread = ThreadState::new_chat();
            continue;
        }
        let out = c.send(line, &thread)?;
        thread.apply_send(&out);
        println!("\n{}\n", out.text);
    }
    Ok(())
}