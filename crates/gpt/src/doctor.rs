use crate::cdp;
use crate::cfg;
use anyhow::Result;
use gpt_core::{credentials_path, load_credentials};
use std::path::Path;

pub fn run() -> Result<()> {
    let strict = std::env::var("GPT_DOCTOR_STRICT")
        .map(|s| matches!(s.to_lowercase().as_str(), "1" | "yes" | "true"))
        .unwrap_or(false);

    let mut hard: Vec<String> = Vec::new();
    let mut soft: Vec<String> = Vec::new();

    hard.extend(repo_secrets());
    hard.extend(harness_system());

    soft.extend(credentials_issues());

    let cdp_endpoint = std::env::var("CHATGPT_CDP").unwrap_or_else(|_| "http://127.0.0.1:9222".into());
    match cdp::probe(&cdp_endpoint) {
        Ok(detail) => soft.push(format!("CDP online: {detail}")),
        Err(e) => soft.push(format!("CDP offline ({cdp_endpoint}): {e}")),
    }

    if let Some(msg) = probe_herdr() {
        soft.push(msg);
    }

    let issues: Vec<String> = if strict {
        hard.iter().chain(soft.iter()).cloned().collect()
    } else {
        hard.clone()
    };

    if !issues.is_empty() {
        eprintln!("gpt doctor: FAILED");
        for line in &hard {
            eprintln!("  - {line}");
        }
        if !strict && !soft.is_empty() {
            eprintln!("  warnings (set GPT_DOCTOR_STRICT=1 to fail):");
            for line in &soft {
                eprintln!("    · {line}");
            }
        } else if strict {
            for line in &soft {
                eprintln!("  - {line}");
            }
        }
        std::process::exit(1);
    }

    println!("gpt doctor: OK");
    println!("  engine: Rust (gpt-core / gpt-cdp / gpt-harness)");
    if let Ok(root) = cfg::config_root() {
        println!("  gpt-cli: {}", root.display());
    }
    for line in &soft {
        println!("    · {line}");
    }
    println!("  gpt · gpt chat · gpt agent · gpt sync");
    Ok(())
}

fn repo_secrets() -> Vec<String> {
    let Ok(root) = cfg::config_root() else {
        return vec![];
    };
    let bad = ["creds.json", "tokens.json", ".env", ".auth-server-token"];
    let mut found = Vec::new();
    walk_secrets(&root, &bad, &mut found, 0);
    if found.is_empty() {
        vec![]
    } else {
        vec![format!("sensitive files in tree: {}", found.join(", "))]
    }
}

fn walk_secrets(dir: &Path, bad: &[&str], found: &mut Vec<String>, depth: usize) {
    if depth > 8 {
        return;
    }
    let Ok(read) = std::fs::read_dir(dir) else {
        return;
    };
    for ent in read.flatten() {
        let path = ent.path();
        let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if bad.contains(&name) && path.is_file() {
            found.push(name.to_string());
        }
        if path.is_dir() {
            let base = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
            if base == "target" || base == ".git" || base.starts_with("node_modules") {
                continue;
            }
            walk_secrets(&path, bad, found, depth + 1);
        }
    }
}

fn harness_system() -> Vec<String> {
    let Ok(root) = cfg::config_root() else {
        return vec!["cannot resolve GPT_CLI_CFG".into()];
    };
    let system = root.join("harness/SYSTEM.md");
    if !system.is_file() {
        return vec!["missing harness/SYSTEM.md".into()];
    }
    let body = std::fs::read_to_string(&system).unwrap_or_default();
    if !body.contains("OUTPUT PROTOCOL") || !body.contains("# Workspace") {
        return vec!["harness/SYSTEM.md incomplete".into()];
    }
    vec![]
}

fn credentials_issues() -> Vec<String> {
    let mut issues = Vec::new();
    let p = credentials_path();
    if !p.is_file() {
        issues.push(format!("no credentials at {} (gpt sync)", p.display()));
        return issues;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Ok(meta) = std::fs::metadata(&p) {
            if meta.permissions().mode() & 0o077 != 0 {
                issues.push(format!("{} permissions too open (chmod 600)", p.display()));
            }
        }
    }
    match load_credentials(&p) {
        Ok(creds) => {
            if creds.auth.as_deref().unwrap_or("").is_empty() {
                issues.push("creds missing auth — gpt sync".into());
            } else if !creds.sentinel_ok() {
                issues.push("incomplete bundle — send a message in ChatGPT + gpt sync".into());
            }
        }
        Err(e) => issues.push(format!("invalid creds: {e}")),
    }
    issues
}

fn probe_herdr() -> Option<String> {
    let which = |cmd: &str| {
        std::env::var_os("PATH").and_then(|paths| {
            std::env::split_paths(&paths).find_map(|dir| {
                let p = dir.join(cmd);
                if p.is_file() { Some(p) } else { None }
            })
        })
    };
    if which("herdr").is_none() {
        return Some("Herdr: herdr not on PATH".into());
    }
    let status = std::process::Command::new("herdr")
        .args(["status", "client"])
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .ok()?;
    if !status.success() {
        return Some("Herdr: client offline".into());
    }
    let listed = std::process::Command::new("herdr")
        .args(["agent", "list"])
        .output()
        .ok()?;
    let agents = String::from_utf8_lossy(&listed.stdout);
    if !agents.contains("\"chatgpt\"") {
        return Some("Herdr: chatgpt agent missing — gpt layout / gpt restart".into());
    }
    Some("Herdr: chatgpt agent listed".into())
}