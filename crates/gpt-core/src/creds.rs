use crate::error::CoreError;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashMap;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub struct Credentials {
    pub auth: Option<String>,
    pub cookie: Option<Value>,
    pub device: Option<String>,
    pub session: Option<String>,
    pub version: Option<String>,
    pub build: Option<String>,
    pub lang: Option<String>,
    pub echo: Option<String>,
    pub telemetry: Option<String>,
    pub genui: Option<String>,
    pub account: Option<String>,
    pub chatreq: Option<String>,
    pub turnstile: Option<String>,
    pub proof: Option<String>,
    pub p: Option<Value>,
    pub issued_at: Option<f64>,
    pub expires_at: Option<Value>,
    pub cookie_scope: Option<String>,
    #[serde(default)]
    pub headers: HashMap<String, String>,
}

impl Credentials {
    pub fn cookie_header(&self) -> Result<String, CoreError> {
        match &self.cookie {
            Some(Value::String(s)) => Ok(s.clone()),
            Some(Value::Object(map)) => {
                let pairs: Vec<String> = map
                    .iter()
                    .filter_map(|(k, v)| v.as_str().map(|vs| format!("{k}={vs}")))
                    .collect();
                Ok(pairs.join("; "))
            }
            _ => Err(CoreError::Creds("missing cookie".into())),
        }
    }

    pub fn bearer(&self) -> Result<String, CoreError> {
        let auth = self.auth.as_deref().ok_or_else(|| CoreError::Creds("missing auth".into()))?;
        if auth.to_ascii_lowercase().starts_with("bearer ") {
            Ok(auth.to_string())
        } else {
            Ok(format!("Bearer {auth}"))
        }
    }

    pub fn sentinel_ok(&self) -> bool {
        self.chatreq.as_ref().is_some_and(|s| !s.is_empty())
            && self.turnstile.as_ref().is_some_and(|s| !s.is_empty())
            && self.proof.as_ref().is_some_and(|s| !s.is_empty())
    }
}

pub fn credentials_path() -> PathBuf {
    std::env::var("CHATGPT_CREDENTIALS")
        .map(PathBuf::from)
        .unwrap_or_else(|_| {
            dirs::home_dir()
                .unwrap_or_else(|| PathBuf::from("/"))
                .join(".chatgpt/creds.json")
        })
}

const FIELD_MAP: &[(&str, &str)] = &[
    ("oai-device-id", "device"),
    ("oai-session-id", "session"),
    ("oai-client-version", "version"),
    ("oai-client-build-number", "build"),
    ("oai-language", "lang"),
    ("oai-echo-logs", "echo"),
    ("oai-telemetry", "telemetry"),
    ("oai-genui-client-actions", "genui"),
    ("chatgpt-account-id", "account"),
];

/// Build credentials from captured HTTP headers (DevTools / CDP).
pub fn headers_to_creds(headers: &HashMap<String, String>) -> Result<Credentials, CoreError> {
    let auth = headers
        .get("authorization")
        .cloned()
        .ok_or_else(|| CoreError::Creds("missing authorization in capture".into()))?;
    let cookie = headers
        .get("cookie")
        .cloned()
        .ok_or_else(|| CoreError::Creds("missing cookie in capture".into()))?;
    let mut creds = Credentials {
        auth: Some(auth),
        cookie: Some(Value::String(cookie)),
        device: None,
        session: None,
        version: None,
        build: None,
        lang: None,
        echo: None,
        telemetry: None,
        genui: None,
        account: None,
        chatreq: headers.get("openai-sentinel-chat-requirements-token").cloned(),
        turnstile: headers.get("openai-sentinel-turnstile-token").cloned(),
        proof: headers.get("openai-sentinel-proof-token").cloned(),
        p: None,
        issued_at: Some(
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_secs_f64())
                .unwrap_or(0.0),
        ),
        expires_at: None,
        cookie_scope: Some("devtools-import".into()),
        headers: HashMap::new(),
    };
  for (hdr, field) in FIELD_MAP {
        if let Some(v) = headers.get(*hdr) {
            set_field(&mut creds, field, v.clone());
        }
    }
    for name in ["x-oai-is-pending-updates", "x-oai-is-client-observation"] {
        if let Some(v) = headers.get(name) {
            creds.headers.insert(name.to_string(), v.clone());
        }
    }
    Ok(creds)
}

fn set_field(creds: &mut Credentials, field: &str, value: String) {
    match field {
        "device" => creds.device = Some(value),
        "session" => creds.session = Some(value),
        "version" => creds.version = Some(value),
        "build" => creds.build = Some(value),
        "lang" => creds.lang = Some(value),
        "echo" => creds.echo = Some(value),
        "telemetry" => creds.telemetry = Some(value),
        "genui" => creds.genui = Some(value),
        "account" => creds.account = Some(value),
        _ => {}
    }
}

/// Atomic write with mode 0600.
pub fn save_credentials(path: &Path, creds: &Credentials) -> Result<(), CoreError> {
    let parent = path.parent().ok_or_else(|| CoreError::Creds("no parent dir".into()))?;
    std::fs::create_dir_all(parent).map_err(|e| CoreError::Creds(e.to_string()))?;
    let tmp = path.with_extension("json.tmp");
    let body = serde_json::to_string_pretty(creds).map_err(|e| CoreError::Creds(e.to_string()))?;
    std::fs::write(&tmp, format!("{body}\n")).map_err(|e| CoreError::Creds(e.to_string()))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600))
            .map_err(|e| CoreError::Creds(e.to_string()))?;
    }
    std::fs::rename(&tmp, path).map_err(|e| CoreError::Creds(e.to_string()))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o600));
    }
    Ok(())
}

pub fn load_credentials(path: &Path) -> Result<Credentials, CoreError> {
    let text = std::fs::read_to_string(path)
        .map_err(|e| CoreError::Creds(format!("{}: {e}", path.display())))?;
    serde_json::from_str(&text).map_err(|e| CoreError::Creds(format!("invalid JSON: {e}")))
}

// thin wrapper so gpt-core does not depend on dirs if we only use creds_path from env
mod dirs {
    pub fn home_dir() -> Option<std::path::PathBuf> {
        std::env::var_os("HOME").map(std::path::PathBuf::from)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    #[test]
    fn headers_to_creds_maps_sentinel_and_device() {
        let mut h = HashMap::new();
        h.insert("authorization".into(), "Bearer tok".into());
        h.insert("cookie".into(), "a=1".into());
        h.insert(
            "openai-sentinel-chat-requirements-token".into(),
            "cr".into(),
        );
        h.insert("openai-sentinel-turnstile-token".into(), "tu".into());
        h.insert("openai-sentinel-proof-token".into(), "pr".into());
        h.insert("oai-device-id".into(), "dev".into());
        let c = headers_to_creds(&h).expect("creds");
        assert!(c.sentinel_ok());
        assert_eq!(c.device.as_deref(), Some("dev"));
    }

    #[test]
    fn headers_to_creds_requires_auth_and_cookie() {
        let h = HashMap::new();
        assert!(headers_to_creds(&h).is_err());
    }

    #[test]
    fn save_and_load_roundtrip() {
        let path = std::env::temp_dir().join(format!("gpt-creds-test-{}.json", std::process::id()));
        let mut h = HashMap::new();
        h.insert("authorization".into(), "Bearer x".into());
        h.insert("cookie".into(), "k=v".into());
        let c = headers_to_creds(&h).unwrap();
        save_credentials(&path, &c).unwrap();
        let loaded = load_credentials(&path).unwrap();
        assert_eq!(loaded.auth, c.auth);
        let _ = std::fs::remove_file(path);
    }
}