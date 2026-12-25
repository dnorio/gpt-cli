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
    use std::io::{self, Write};
    use std::io::BufRead;

    let c = client()?;
    eprintln!("ChatGPT (Rust) — /list /quit · model {}", model());
    let mut thread = ThreadState::new_chat();
    loop {
        print!("chatgpt› ");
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