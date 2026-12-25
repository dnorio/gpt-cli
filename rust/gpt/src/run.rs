use crate::cfg;
use anyhow::{Context, Result};
use std::os::unix::process::CommandExt;
use std::path::Path;
use std::process::Command;

pub fn harness() -> Result<()> {
    std::env::set_var("GPT_SKIP_BOOT", std::env::var("GPT_SKIP_BOOT").unwrap_or_else(|_| "1".into()));
    std::env::set_var("GPT_SKIP_LAYOUT", std::env::var("GPT_SKIP_LAYOUT").unwrap_or_else(|_| "1".into()));
    python_script("gpt-harness-interactive.py", &[])
}

pub fn chat(continue_thread: bool) -> Result<()> {
    if continue_thread {
        std::env::set_var("GPT_CONTINUE", "1");
    }
    std::env::set_var("GPT_SKIP_BOOT", std::env::var("GPT_SKIP_BOOT").unwrap_or_else(|_| "1".into()));
    std::env::set_var("GPT_SKIP_LAYOUT", std::env::var("GPT_SKIP_LAYOUT").unwrap_or_else(|_| "1".into()));
    std::env::remove_var("GPT_PLAIN");
    if std::env::var("GPT_PLAIN_FORCE").as_deref() == Ok("1") {
        return python_script("gpt-chat.py", &[]);
    }
    python_script("gpt-interactive.py", &[])
}

pub fn cat_keys() -> Result<()> {
    let root = cfg::config_root()?;
    let p = cfg::script_path(&root, "GPT-TUI.md")?;
    let status = Command::new("cat").arg(p).status().context("cat")?;
    if status.success() {
        Ok(())
    } else {
        anyhow::bail!("cat falhou")
    }
}

pub fn python_script(name: &str, args: &[String]) -> Result<()> {
    let root = cfg::config_root()?;
    let script = cfg::script_path(&root, name)?;
    if !std::env::var("GPT_CLI_CFG").is_ok() {
        std::env::set_var("GPT_CLI_CFG", root.to_string_lossy().as_ref());
    }
    let python = std::env::var("GPT_PYTHON").unwrap_or_else(|_| "python3".into());
    let err = Command::new(&python)
        .arg(&script)
        .args(args)
        .env("GPT_CLI_CFG", &root)
        .exec();
    Err(anyhow::Error::new(err).context(format!("exec {python} {name}")))
}

pub fn shell_bin(name: &str, args: &[String]) -> Result<()> {
    let bin = cfg::home_bin().join(name);
    let program = if bin.is_file() {
        bin
    } else {
        else_path("/usr/local/bin", name)?
    };
    let err = Command::new(&program).args(args).exec();
    Err(anyhow::Error::new(err).context(format!("exec {}", program.display())))
}

fn else_path(prefix: &str, name: &str) -> Result<std::path::PathBuf> {
    let p = Path::new(prefix).join(name);
    if p.is_file() {
        Ok(p)
    } else {
        anyhow::bail!("{name} not found on PATH or in ~/bin")
    }
}

pub fn bash_script(name: &str, args: &[String]) -> Result<()> {
    let root = cfg::config_root()?;
    let script = cfg::script_path(&root, name)?;
    let err = Command::new("bash").arg(script).args(args).exec();
    Err(anyhow::Error::new(err).context(format!("bash {name}")))
}

pub fn gpty_raw(args: &[String]) -> Result<()> {
    let root = cfg::config_root()?;
    std::env::set_var("GPT_CLI_CFG", root.to_string_lossy().as_ref());
    let exec_sh = cfg::home_bin().join("_gpt-exec.sh");
    if !exec_sh.is_file() {
        anyhow::bail!("_gpt-exec.sh missing from ~/bin — run install.sh");
    }
    let mut cmd = Command::new("bash");
    cmd.arg("-ueo").arg("pipefail").arg(&exec_sh);
    cmd.args(args);
    let err = cmd.exec();
    Err(anyhow::Error::new(err).context("gpty raw"))
}