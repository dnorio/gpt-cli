use anyhow::{Context, Result};
use std::path::{Path, PathBuf};

pub fn config_root() -> Result<PathBuf> {
    if let Ok(raw) = std::env::var("GPT_CLI_CFG") {
        let p = PathBuf::from(raw);
        if p.join("VERSION").is_file() || p.join("gpt_doctor.py").is_file() {
            return Ok(p);
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(bin_dir) = exe.parent() {
            let share = bin_dir.join("gpt-cli");
            if share.join("VERSION").is_file() || share.join("gpt_doctor.py").is_file() {
                return Ok(share);
            }
            let sibling = bin_dir.join("../share/gpt-cli");
            if let Ok(c) = sibling.canonicalize() {
                if c.join("VERSION").is_file() || c.join("gpt_doctor.py").is_file() {
                    return Ok(c);
                }
            }
        }
    }
    let home = dirs::home_dir().context("HOME")?;
    Ok(home.join(".config/gpt-cli"))
}

pub fn home_bin() -> PathBuf {
    dirs::home_dir()
        .map(|h| h.join("bin"))
        .unwrap_or_else(|| PathBuf::from("/usr/local/bin"))
}

pub fn script_path(root: &Path, name: &str) -> Result<PathBuf> {
    let p = root.join(name);
    if p.is_file() {
        Ok(p)
    } else {
        anyhow::bail!("{} not found under {}", name, root.display())
    }
}