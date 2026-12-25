use anyhow::Result;
use gpt_core::credentials_path;
use std::process::Command;

pub fn run(register: bool) -> Result<()> {
    let keys = [
        ("CHATGPT_CDP", std::env::var("CHATGPT_CDP").unwrap_or_else(|_| "http://127.0.0.1:9222".into())),
        ("CHATGPT_CREDENTIALS", credentials_path().display().to_string()),
        (
            "GPT_WORKSPACE",
            std::env::var("GPT_WORKSPACE").unwrap_or_else(|_| {
                dirs::home_dir()
                    .map(|h| h.join("projects").display().to_string())
                    .unwrap_or_else(|| "~/projects".into())
            }),
        ),
        ("GPT_MODEL", std::env::var("GPT_MODEL").unwrap_or_else(|_| "(default)".into())),
        ("GPT_CLI_CFG", std::env::var("GPT_CLI_CFG").unwrap_or_else(|_| "(auto)".into())),
    ];
    for (k, v) in keys {
        println!("{k}={v}");
    }

    let herdr_ok = Command::new("herdr")
        .args(["status", "client"])
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false);
    println!("herdr_client={}", if herdr_ok { "up" } else { "down" });
    if !herdr_ok {
        std::process::exit(1);
    }

    if register {
        let ok = Command::new("herdr")
            .args(["agent", "register", "chatgpt"])
            .status()
            .map(|s| s.success())
            .unwrap_or(false);
        println!("register={}", if ok { "ok" } else { "fail" });
        if !ok {
            std::process::exit(1);
        }
    }

    let listed = Command::new("herdr")
        .args(["agent", "list"])
        .output();
    if let Ok(out) = listed {
        if let Ok(v) = serde_json::from_slice::<serde_json::Value>(&out.stdout) {
            if let Some(agents) = v
                .pointer("/result/agents")
                .and_then(|a| a.as_array())
            {
                let ids: Vec<String> = agents
                    .iter()
                    .filter_map(|a| a.get("agent").and_then(|x| x.as_str()))
                    .map(str::to_string)
                    .collect();
                println!("herdr_agents={}", ids.join(","));
                println!(
                    "chatgpt_in_list={}",
                    if ids.iter().any(|id| id == "chatgpt") {
                        "yes"
                    } else {
                        "no"
                    }
                );
            }
        }
    }
    Ok(())
}