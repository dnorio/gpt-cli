//! Desktop clipboard (wl-paste / xclip) — text and images → `[!!path]`.

use anyhow::{bail, Context, Result};
use std::path::{Path, PathBuf};
use std::process::Command;
use uuid::Uuid;

const IMAGE_MIMES: &[&str] = &["image/png", "image/jpeg", "image/webp", "image/gif"];

pub fn paste_clipboard(paste_dir: &Path) -> Result<String> {
    if std::env::var("SSH_CONNECTION").is_ok() {
        bail!("clipboard paste disabled over SSH (would read remote host)");
    }
    std::fs::create_dir_all(paste_dir)?;
    if std::env::var("WAYLAND_DISPLAY").is_ok() && which("wl-paste") {
        return paste_wl(paste_dir);
    }
    if which("xclip") {
        return paste_x11(paste_dir);
    }
    bail!("install wl-paste (Wayland) or xclip (X11) for Ctrl+V paste")
}

fn has_mime(targets: &[&str], mime: &str) -> bool {
    targets.iter().any(|t| *t == mime)
}

fn which(cmd: &str) -> bool {
    std::env::var_os("PATH").is_some_and(|paths| {
        std::env::split_paths(&paths).any(|d| d.join(cmd).is_file())
    })
}

fn run_bytes(args: &[&str]) -> Result<Vec<u8>> {
    let out = Command::new(args[0])
        .args(&args[1..])
        .output()
        .with_context(|| format!("run {}", args[0]))?;
    if !out.status.success() {
        bail!("{} failed", args[0]);
    }
    Ok(out.stdout)
}

fn paste_wl(paste_dir: &Path) -> Result<String> {
    let raw = run_bytes(&["wl-paste", "--list-types"])?;
    let types = String::from_utf8_lossy(&raw);
    let targets: Vec<&str> = types.lines().collect();
    for mime in IMAGE_MIMES {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["wl-paste", "--no-newline", "--type", mime])?;
            return save_image(paste_dir, mime, &data);
        }
    }
    for mime in ["text/plain;charset=utf-8", "text/plain", "UTF8_STRING"] {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["wl-paste", "--no-newline", "--type", mime])?;
            return Ok(sanitize_text(&data));
        }
    }
    bail!("clipboard has no supported image or text")
}

fn paste_x11(paste_dir: &Path) -> Result<String> {
    let raw = run_bytes(&[
        "xclip",
        "-selection",
        "clipboard",
        "-o",
        "-t",
        "TARGETS",
    ])?;
    let types = String::from_utf8_lossy(&raw);
    let targets: Vec<&str> = types.split('\n').map(str::trim).collect();
    for mime in IMAGE_MIMES {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["xclip", "-selection", "clipboard", "-o", "-t", mime])?;
            return save_image(paste_dir, mime, &data);
        }
    }
    for mime in ["UTF8_STRING", "text/plain;charset=utf-8", "text/plain", "STRING"] {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["xclip", "-selection", "clipboard", "-o", "-t", mime])?;
            return Ok(sanitize_text(&data));
        }
    }
    bail!("clipboard has no supported image or text")
}

fn save_image(paste_dir: &Path, mime: &str, data: &[u8]) -> Result<String> {
    let ext = match mime {
        "image/png" => ".png",
        "image/jpeg" => ".jpg",
        "image/webp" => ".webp",
        "image/gif" => ".gif",
        _ => ".png",
    };
    let path: PathBuf = paste_dir.join(format!("clipboard-{}{ext}", Uuid::new_v4().simple()));
    std::fs::write(&path, data).context("write clipboard image")?;
    Ok(format!("[!!{}]", path.display()))
}

fn sanitize_text(data: &[u8]) -> String {
    String::from_utf8_lossy(data)
        .chars()
        .filter(|c| c.is_ascii_graphic() || *c == '\n' || *c == '\t' || *c == ' ')
        .collect()
}