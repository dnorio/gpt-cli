//! Image markers `[!!path]` and ChatGPT file upload (composer protocol).

use crate::client::{ChatClient, BASE};
use crate::error::CoreError;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::io::Cursor;
use std::path::{Path, PathBuf};
use std::time::Duration;

const MAX_IMAGE_BYTES: usize = 20 * 1024 * 1024;
const MARKER: &str = "[!!";

pub struct LocalImage {
    pub name: String,
    pub data: Vec<u8>,
    pub mime_type: String,
    pub width: u32,
    pub height: u32,
}

pub fn extract_images(message: &str) -> Result<(String, Vec<LocalImage>), CoreError> {
    let mut out = String::with_capacity(message.len());
    let mut images = Vec::new();
    let mut rest = message;
    while let Some(start) = rest.find(MARKER) {
        out.push_str(&rest[..start]);
        rest = &rest[start + MARKER.len()..];
        let Some(end) = rest.find(']') else {
            return Err(CoreError::Other(anyhow::anyhow!("unclosed [!! image marker")));
        };
        let raw = rest[..end].trim();
        rest = &rest[end + 1..];
        let path = expand_path(raw);
        images.push(load_image_file(&path)?);
    }
    out.push_str(rest);
    Ok((out, images))
}

fn expand_path(raw: &str) -> PathBuf {
    if let Some(stripped) = raw.strip_prefix("~/") {
        if let Some(home) = std::env::var_os("HOME") {
            return PathBuf::from(home).join(stripped);
        }
    }
    PathBuf::from(raw)
}

pub fn load_image_file(path: &Path) -> Result<LocalImage, CoreError> {
    let data = std::fs::read(path)
        .map_err(|e| CoreError::Other(anyhow::anyhow!("cannot read {}: {e}", path.display())))?;
    if data.len() > MAX_IMAGE_BYTES {
        return Err(CoreError::Other(anyhow::anyhow!(
            "image exceeds 20 MiB: {}",
            path.display()
        )));
    }
    let name = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("image")
        .to_string();
    let reader = image::ImageReader::new(Cursor::new(&data))
        .with_guessed_format()
        .map_err(|e| CoreError::Other(anyhow::anyhow!("invalid image: {e}")))?;
    let format = reader
        .format()
        .ok_or_else(|| CoreError::Other(anyhow::anyhow!("unsupported image format")))?;
    let img = reader
        .decode()
        .map_err(|e| CoreError::Other(anyhow::anyhow!("invalid image: {e}")))?;
    let mime_type = match format {
        image::ImageFormat::Png => "image/png",
        image::ImageFormat::Jpeg => "image/jpeg",
        image::ImageFormat::Gif => "image/gif",
        image::ImageFormat::WebP => "image/webp",
        _ => {
            return Err(CoreError::Other(anyhow::anyhow!(
                "unsupported image format (use PNG, JPEG, WebP, GIF)"
            )))
        }
    }
    .to_string();
    let width = img.width();
    let height = img.height();
    Ok(LocalImage {
        name,
        data,
        mime_type,
        width,
        height,
    })
}

pub struct UploadedImage {
    pub part: Value,
    pub attachment: Value,
}

pub fn upload_image(
    client: &ChatClient,
    image: &LocalImage,
    referer: &str,
) -> Result<UploadedImage, CoreError> {
    let file_id = upload_blob(
        client,
        referer,
        &image.name,
        &image.data,
        &image.mime_type,
        "multimodal",
        "file_picker",
        false,
        "Image upload failed",
    )?;
    let part = json!({
        "content_type": "image_asset_pointer",
        "asset_pointer": format!("sediment://{file_id}"),
        "size_bytes": image.data.len(),
        "width": image.width,
        "height": image.height,
    });
    let attachment = json!({
        "id": file_id,
        "size": image.data.len(),
        "name": image.name,
        "mime_type": image.mime_type,
        "width": image.width,
        "height": image.height,
        "source": "local",
        "is_big_paste": false,
    });
    Ok(UploadedImage { part, attachment })
}

fn upload_blob(
    client: &ChatClient,
    referer: &str,
    name: &str,
    data: &[u8],
    mime_type: &str,
    use_case: &str,
    selection_method: &str,
    index_for_retrieval: bool,
    failure: &str,
) -> Result<String, CoreError> {
    let offset = chrono::Local::now().offset().local_minus_utc() / 60;
    let create_path = "/backend-api/files";
    let create = json!({
        "file_name": name,
        "file_size": data.len(),
        "use_case": use_case,
        "timezone_offset_min": offset,
        "reset_rate_limits": false,
        "supports_direct_azure_multipart": true,
        "mime_type": mime_type,
        "entry_surface": "chat_composer",
        "selection_method": selection_method,
        "client_resolved_mime_type": mime_type,
        "store_in_library": true,
        "library_persistence_mode": "opportunistic",
    });
    let metadata = json!({
        "store_in_library": true,
        "is_temporary_chat": false,
        "library_eligibility_reason": "eligible",
        "is_project_thread": false,
    });
    let create_bytes = serde_json::to_vec(&create)?;
    let resp = client.post_json(create_path, referer, &create_bytes, "application/json")?;
    let file_id = resp
        .get("file_id")
        .and_then(|v| v.as_str())
        .ok_or_else(|| CoreError::Other(anyhow::anyhow!("{failure}: no file_id")))?;
    let upload_url = resp
        .get("upload_url")
        .and_then(|v| v.as_str())
        .ok_or_else(|| CoreError::Other(anyhow::anyhow!("{failure}: no upload_url")))?;
    let storage = Client::builder()
        .timeout(Duration::from_secs(120))
        .redirect(reqwest::redirect::Policy::none())
        .build()?;
    let put = storage
        .put(upload_url)
        .header("Content-Type", mime_type)
        .header("x-ms-blob-type", "BlockBlob")
        .header("x-ms-version", "2020-04-08")
        .header("Origin", BASE)
        .body(data.to_vec())
        .send()
        .map_err(|e| CoreError::Other(anyhow::anyhow!("{failure}: storage {e}")))?;
    if !put.status().is_success() {
        return Err(CoreError::Http {
            status: put.status().as_u16(),
            detail: "storage upload".into(),
        });
    }
    let process_path = "/backend-api/files/process_upload_stream";
    let process_body = serde_json::to_vec(&json!({
        "file_id": file_id,
        "use_case": use_case,
        "index_for_retrieval": index_for_retrieval,
        "file_name": name,
        "library_persistence_mode": "opportunistic",
        "entry_surface": "chat_composer",
        "metadata": metadata,
    }))?;
    let stream_resp = client.post_stream(process_path, referer, &process_body)?;
    if !wait_file_processed(&stream_resp, file_id)? {
        return Err(CoreError::Other(anyhow::anyhow!(
            "{failure}: processing incomplete"
        )));
    }
    Ok(file_id.to_string())
}

#[cfg(test)]
mod tests {
    use super::extract_images;

    #[test]
    fn unclosed_marker_errors() {
        assert!(extract_images("hello [!!/tmp/x.png").is_err());
    }
}

fn wait_file_processed(text: &str, file_id: &str) -> Result<bool, CoreError> {
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with(':') {
            continue;
        }
        let data = line.strip_prefix("data:").map(str::trim).unwrap_or(line);
        if data == "[DONE]" {
            break;
        }
        let Ok(event) = serde_json::from_str::<Value>(data) else {
            continue;
        };
        if event.get("file_id").and_then(|v| v.as_str()) != Some(file_id) {
            continue;
        }
        if event.get("event").and_then(|v| v.as_str()) == Some("file.processing.completed") {
            return Ok(true);
        }
        if event.get("error").is_some() {
            return Ok(false);
        }
        if let Some(ev) = event.get("event").and_then(|v| v.as_str()) {
            if ev.contains("error") || ev.contains("failed") {
                return Ok(false);
            }
        }
    }
    Ok(false)
}
