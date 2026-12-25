use crate::cfg;
use anyhow::Result;
use gpt_cdp::{sync_to_path, CaptureOptions};
use gpt_core::credentials_path;

pub fn run(
    no_reload: bool,
    sniff_send: bool,
    auto: bool,
    wait: Option<f64>,
    credentials: Option<String>,
) -> Result<()> {
    let cdp = std::env::var("CHATGPT_CDP").unwrap_or_else(|_| "http://127.0.0.1:9222".into());
    let mut opts = CaptureOptions::default();
    if auto {
        opts.reload = true;
        opts.sniff_send = false;
        opts.auto_send = true;
    } else {
        opts.reload = !no_reload && !sniff_send;
        opts.sniff_send = sniff_send;
        opts.auto_send = false;
    }
    opts.wait_s = wait.unwrap_or_else(|| {
        if auto {
            30.0
        } else if sniff_send {
            60.0
        } else {
            25.0
        }
    });
    let path = credentials
        .map(std::path::PathBuf::from)
        .unwrap_or_else(credentials_path);
    let _missing = sync_to_path(&cdp, opts, &path)?;
    let root = cfg::config_root()?;
    std::env::set_var("GPT_CLI_CFG", root.to_string_lossy().as_ref());
    Ok(())
}