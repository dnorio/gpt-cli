use crate::error::CoreError;
use serde::Deserialize;
use serde_json::Value;
use std::collections::HashMap;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Deserialize)]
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