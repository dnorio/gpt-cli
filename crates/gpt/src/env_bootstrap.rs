//! Load `~/.config/gpt-cli/env.sh` so Herdr panes get the same exports as interactive shells.

use std::path::PathBuf;
use std::process::Command;

pub fn load_config_env() {
    let Some(home) = dirs::home_dir() else {
        return;
    };
    let path = home.join(".config/gpt-cli/env.sh");
    if !path.is_file() {
        return;
    }
    let script = format!(
        "set -a; source {} 2>/dev/null; env -0",
        shell_escape(path.to_string_lossy().as_ref())
    );
    let out = match Command::new("bash").arg("-lc").arg(&script).output() {
        Ok(o) if o.status.success() => o.stdout,
        _ => return,
    };
    for entry in out.split(|&b| b == 0) {
        if entry.is_empty() {
            continue;
        }
        let Some(eq) = entry.iter().position(|&b| b == b'=') else {
            continue;
        };
        let key = String::from_utf8_lossy(&entry[..eq]).into_owned();
        if key.is_empty() {
            continue;
        }
        if std::env::var_os(&key).is_some() {
            continue;
        }
        let val = String::from_utf8_lossy(&entry[eq + 1..]).into_owned();
        std::env::set_var(&key, val);
    }
}

fn shell_escape(s: &str) -> String {
    if s.chars().all(|c| c.is_ascii_alphanumeric() || "/._-".contains(c)) {
        format!("'{s}'")
    } else {
        format!("'{}'", s.replace('\'', "'\\''"))
    }
}

pub fn config_env_path() -> PathBuf {
    dirs::home_dir()
        .map(|h| h.join(".config/gpt-cli/env.sh"))
        .unwrap_or_else(|| PathBuf::from("/dev/null"))
}