//! Clipboard → text or `[!!image-path]` (arboard, then wl-paste/xclip).

use anyhow::{bail, Context, Result};
use std::path::{Path, PathBuf};
use std::process::Command;
use uuid::Uuid;

pub fn paste_clipboard(paste_dir: &Path) -> Result<String> {
    if std::env::var("SSH_CONNECTION").is_ok() {
        bail!("clipboard paste disabled over SSH");
    }
    std::fs::create_dir_all(paste_dir)?;
    if let Ok(text) = paste_arboard(paste_dir) {
        return Ok(text);
    }
    if std::env::var("WAYLAND_DISPLAY").is_ok() && which("wl-paste") {
        if let Ok(text) = paste_wl(paste_dir) {
            return Ok(text);
        }
    }
    if which("xclip") {
        return paste_x11(paste_dir);
    }
    bail!("clipboard empty or unavailable (WSL: ensure DISPLAY=:0 and xclip)")
}

fn paste_arboard(paste_dir: &Path) -> Result<String> {
    let mut cb = arboard::Clipboard::new().context("arboard init")?;
    if let Ok(img) = cb.get_image() {
        let path = save_rgba_image(paste_dir, &img)?;
        return Ok(format!("[!!{}]", path.display()));
    }
    if let Ok(text) = cb.get_text() {
        if !text.trim().is_empty() {
            return Ok(text);
        }
    }
    bail!("arboard: no image or text")
}

fn save_rgba_image(paste_dir: &Path, img: &arboard::ImageData) -> Result<PathBuf> {
    use image::{ImageBuffer, Rgba};
    let w = img.width as u32;
    let h = img.height as u32;
    let buf = ImageBuffer::<Rgba<u8>, _>::from_raw(w, h, img.bytes.clone())
        .ok_or_else(|| anyhow::anyhow!("invalid clipboard image dimensions"))?;
    let path = paste_dir.join(format!("clipboard-{}.png", Uuid::new_v4().simple()));
    buf.save(&path).context("save clipboard png")?;
    Ok(path)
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
        bail!("{} failed: {}", args[0], String::from_utf8_lossy(&out.stderr));
    }
    Ok(out.stdout)
}

fn has_mime(targets: &[&str], mime: &str) -> bool {
    targets.iter().any(|t| *t == mime)
}

fn paste_wl(paste_dir: &Path) -> Result<String> {
    let raw = run_bytes(&["wl-paste", "--list-types"])?;
    let types = String::from_utf8_lossy(&raw);
    let targets: Vec<&str> = types.lines().collect();
    for mime in ["image/png", "image/jpeg", "image/webp", "image/gif"] {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["wl-paste", "--no-newline", "--type", mime])?;
            return save_image_bytes(paste_dir, mime, &data);
        }
    }
    for mime in ["text/plain;charset=utf-8", "text/plain", "UTF8_STRING"] {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["wl-paste", "--no-newline", "--type", mime])?;
            return Ok(String::from_utf8_lossy(&data).into_owned());
        }
    }
    bail!("wl-paste: no supported type")
}

fn paste_x11(paste_dir: &Path) -> Result<String> {
    let raw = run_bytes(&["xclip", "-selection", "clipboard", "-o", "-t", "TARGETS"])?;
    let types = String::from_utf8_lossy(&raw);
    let targets: Vec<&str> = types.lines().map(str::trim).collect();
    for mime in ["image/png", "image/jpeg", "image/webp", "image/gif"] {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["xclip", "-selection", "clipboard", "-o", "-t", mime])?;
            return save_image_bytes(paste_dir, mime, &data);
        }
    }
    for mime in ["UTF8_STRING", "text/plain;charset=utf-8", "text/plain", "STRING"] {
        if has_mime(&targets, mime) {
            let data = run_bytes(&["xclip", "-selection", "clipboard", "-o", "-t", mime])?;
            return Ok(String::from_utf8_lossy(&data).into_owned());
        }
    }
    bail!("xclip: clipboard has no text or image (copy something first)")
}

fn save_image_bytes(paste_dir: &Path, mime: &str, data: &[u8]) -> Result<String> {
    let ext = match mime {
        "image/png" => ".png",
        "image/jpeg" => ".jpg",
        "image/webp" => ".webp",
        "image/gif" => ".gif",
        _ => ".png",
    };
    let path = paste_dir.join(format!("clipboard-{}{ext}", Uuid::new_v4().simple()));
    std::fs::write(&path, data).context("write clipboard image")?;
    Ok(format!("[!!{}]", path.display()))
}