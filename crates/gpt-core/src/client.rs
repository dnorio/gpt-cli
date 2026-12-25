use crate::creds::Credentials;
use crate::error::CoreError;
use crate::sse::read_reply_text;
use chrono::Local;
use reqwest::blocking::Client;
use reqwest::header::{HeaderMap, HeaderName, HeaderValue};
use serde_json::{json, Value};
use std::time::Duration;
use uuid::Uuid;

pub const BASE: &str = "https://chatgpt.com";
const CONVERSATION: &str = "/backend-api/f/conversation";
const PREPARE: &str = "/backend-api/f/conversation/prepare";

#[derive(Debug, Clone)]
pub struct ThreadItem {
    pub id: String,
    pub title: String,
}

#[derive(Debug, Clone)]
pub struct SendResult {
    pub text: String,
    pub conversation_id: String,
    pub message_id: String,
}

#[derive(Debug, Clone, Default)]
pub struct ThreadState {
    pub conversation_id: Option<String>,
    pub parent_message_id: String,
}

impl ThreadState {
    pub fn new_chat() -> Self {
        Self {
            conversation_id: None,
            parent_message_id: "client-created-root".into(),
        }
    }

    pub fn apply_send(&mut self, result: &SendResult) {
        self.conversation_id = Some(result.conversation_id.clone());
        self.parent_message_id = result.message_id.clone();
    }
}

pub struct ChatClient {
    creds: Credentials,
    http: Client,
    model: String,
}

impl ChatClient {
    pub fn new(creds: Credentials, model: impl Into<String>) -> Result<Self, CoreError> {
        let cookie = creds.cookie_header()?;
        let mut headers = HeaderMap::new();
        headers.insert(
            HeaderName::from_static("user-agent"),
            HeaderValue::from_static(
                "Mozilla/5.0 (X11; Linux x86_64; rv:156.0) Gecko/20100101 Firefox/156.0",
            ),
        );
        let http = Client::builder()
            .cookie_store(true)
            .default_headers(headers)
            .timeout(Duration::from_secs(120))
            .redirect(reqwest::redirect::Policy::none())
            .build()?;
        let client = Self {
            creds,
            http,
            model: model.into(),
        };
        // Prime cookies on chatgpt.com
        let _ = client
            .http
            .get(format!("{BASE}/"))
            .header("cookie", cookie.clone())
            .send();
        Ok(client)
    }

    fn map_headers(
        &self,
        path: &str,
        referer: &str,
        content_len: Option<usize>,
        extra: &[(&str, &str)],
    ) -> Result<HeaderMap, CoreError> {
        let aliases: [(&str, &str); 11] = [
            ("authorization", "auth"),
            ("oai-device-id", "device"),
            ("oai-client-version", "version"),
            ("oai-client-build-number", "build"),
            ("oai-session-id", "session"),
            ("oai-language", "lang"),
            ("oai-echo-logs", "echo"),
            ("oai-telemetry", "telemetry"),
            ("oai-genui-client-actions", "genui"),
            ("chatgpt-account-id", "account"),
            ("referer", ""),
        ];
        let template: [(&str, &str); 20] = [
            ("accept", if path == CONVERSATION { "text/event-stream" } else { "*/*" }),
            ("accept-language", "en-US,en;q=0.5"),
            ("content-type", "application/json"),
            ("origin", BASE),
            ("referer", referer),
            ("x-openai-target-path", path),
            ("x-openai-target-route", path),
            ("sec-fetch-dest", "empty"),
            ("sec-fetch-mode", "cors"),
            ("sec-fetch-site", "same-origin"),
            ("te", "trailers"),
            ("priority", "u=1"),
            ("oai-device-id", ""),
            ("oai-session-id", ""),
            ("oai-client-version", ""),
            ("oai-client-build-number", ""),
            ("oai-language", ""),
            ("authorization", ""),
            ("chatgpt-account-id", ""),
            ("oai-genui-client-actions", ""),
        ];
        let mut map = HeaderMap::new();
        let bearer = self.creds.bearer()?;
        let cookie = self.creds.cookie_header()?;
        for (name, default) in template {
            let mut value = default.to_string();
            for (hdr, key) in aliases {
                if hdr == name && !key.is_empty() {
                    if let Some(v) = credential_field(&self.creds, key) {
                        value = if hdr == "authorization" {
                            bearer.clone()
                        } else {
                            v
                        };
                    }
                }
            }
            for (k, v) in extra {
                if k.eq_ignore_ascii_case(name) {
                    value = (*v).to_string();
                }
            }
            if name == "content-length" {
                if let Some(n) = content_len {
                    value = n.to_string();
                } else {
                    continue;
                }
            }
            if let Ok(hn) = HeaderName::from_bytes(name.as_bytes()) {
                if let Ok(hv) = HeaderValue::from_str(&value) {
                    map.insert(hn, hv);
                }
            }
        }
        map.insert(
            HeaderName::from_static("cookie"),
            HeaderValue::from_str(&cookie)
                .map_err(|e| CoreError::Creds(format!("cookie header: {e}")))?,
        );
        Ok(map)
    }

    fn check(&self, status: reqwest::StatusCode, path: &str) -> Result<(), CoreError> {
        if status == reqwest::StatusCode::FORBIDDEN {
            return Err(CoreError::Challenge(format!("{path}: HTTP 403 — run gpt sync")));
        }
        if status == reqwest::StatusCode::UNAUTHORIZED {
            return Err(CoreError::Creds("HTTP 401 — refresh credentials".into()));
        }
        if !status.is_success() {
            return Err(CoreError::Http {
                status: status.as_u16(),
                detail: path.to_string(),
            });
        }
        Ok(())
    }

    pub fn list_threads(&self, limit: u32) -> Result<Vec<ThreadItem>, CoreError> {
        let path = "/backend-api/conversations";
        let referer = format!("{BASE}/");
        let headers = self.map_headers(path, &referer, None, &[])?;
        let resp = self
            .http
            .get(format!("{BASE}{path}"))
            .headers(headers)
            .query(&[
                ("offset", "0"),
                ("limit", &limit.to_string()),
                ("order", "updated"),
                ("is_archived", "false"),
            ])
            .send()?;
        self.check(resp.status(), path)?;
        let body: Value = resp.json()?;
        let items = body
            .get("items")
            .and_then(|v| v.as_array())
            .ok_or_else(|| CoreError::Other(anyhow::anyhow!("missing items")))?;
        let mut out = Vec::new();
        for item in items {
            let id = item.get("id").and_then(|v| v.as_str()).unwrap_or_default();
            let title = item
                .get("title")
                .and_then(|v| v.as_str())
                .unwrap_or("(untitled)");
            if !id.is_empty() {
                out.push(ThreadItem {
                    id: id.to_string(),
                    title: title.to_string(),
                });
            }
        }
        Ok(out)
    }

    pub fn get_conversation(&self, conversation_id: &str) -> Result<Value, CoreError> {
        let id = conversation_id.trim().trim_start_matches("WEB:");
        if id.is_empty() {
            return Err(CoreError::Other(anyhow::anyhow!("empty conversation id")));
        }
        let path = format!("/backend-api/conversation/{id}");
        let referer = format!("{BASE}/c/{id}");
        let headers = self.map_headers(&path, &referer, None, &[])?;
        let resp = self
            .http
            .get(format!("{BASE}{path}"))
            .headers(headers)
            .send()?;
        self.check(resp.status(), &path)?;
        Ok(resp.json()?)
    }

    /// Active branch parent message id for continuing a web thread.
    pub fn resume_parent_id(&self, conversation_id: &str) -> Result<(String, Option<String>), CoreError> {
        let history = self.get_conversation(conversation_id)?;
        let mapping = history
            .get("mapping")
            .and_then(|v| v.as_object())
            .ok_or_else(|| CoreError::Other(anyhow::anyhow!("conversation missing mapping")))?;
        let current = history
            .get("current_node")
            .and_then(|v| v.as_str())
            .ok_or_else(|| CoreError::Other(anyhow::anyhow!("conversation missing current_node")))?;
        let node = mapping
            .get(current)
            .and_then(|v| v.as_object())
            .ok_or_else(|| CoreError::Other(anyhow::anyhow!("invalid current node")))?;
        let parent = node
            .get("message")
            .and_then(|m| m.get("id"))
            .and_then(|v| v.as_str())
            .unwrap_or(current);
        let model = history
            .get("default_model_slug")
            .and_then(|v| v.as_str())
            .map(str::to_string);
        Ok((parent.to_string(), model))
    }

    pub fn send(
        &self,
        message: &str,
        thread: &ThreadState,
    ) -> Result<SendResult, CoreError> {
        if !self.creds.sentinel_ok() {
            return Err(CoreError::Challenge(
                "missing chatreq/turnstile/proof — run gpt sync (Chrome CDP)".into(),
            ));
        }
        let (message, images) = crate::attachments::extract_images(message)?;
        if message.trim().is_empty() && images.is_empty() {
            return Err(CoreError::Other(anyhow::anyhow!(
                "message must contain text or an image"
            )));
        }
        let referer = match &thread.conversation_id {
            Some(id) => format!("{BASE}/c/{id}"),
            None => format!("{BASE}/c/WEB:{}", Uuid::new_v4()),
        };
        let trace_id = Uuid::new_v4().to_string();
        let sentinel = [
            (
                "openai-sentinel-chat-requirements-token",
                self.creds.chatreq.as_deref().unwrap_or_default(),
            ),
            (
                "openai-sentinel-turnstile-token",
                self.creds.turnstile.as_deref().unwrap_or_default(),
            ),
            (
                "openai-sentinel-proof-token",
                self.creds.proof.as_deref().unwrap_or_default(),
            ),
        ];
        let mut extra: Vec<(&str, &str)> = sentinel.to_vec();
        for (k, v) in &self.creds.headers {
            extra.push((k.as_str(), v.as_str()));
        }
        extra.push(("x-oai-turn-trace-id", &trace_id));

        let uploaded: Vec<crate::attachments::UploadedImage> = images
            .iter()
            .map(|img| crate::attachments::upload_image(self, img, &referer))
            .collect::<Result<Vec<_>, _>>()?;

        let body = self.base_body(CONVERSATION)?;
        let prepare = self.base_body(PREPARE)?;
        let parent = thread.parent_message_id.as_str();

        let mut prepare_body = prepare;
        prepare_body["parent_message_id"] = json!(parent);
        prepare_body["model"] = json!(self.model);
        prepare_body["client_prepare_dispatch"] = json!("immediate");
        prepare_body["client_prepare_source"] = json!(if uploaded.is_empty() {
            "context_change"
        } else {
            "file_picker"
        });
        if let Some(obj) = prepare_body.as_object_mut() {
            obj.remove("partial_query");
            if uploaded.is_empty() {
                obj.remove("attachment_mime_types");
            } else {
                let mimes: Vec<&str> = images.iter().map(|i| i.mime_type.as_str()).collect();
                obj.insert("attachment_mime_types".into(), json!(mimes));
            }
        }

        let prepare_bytes = serde_json::to_vec(&prepare_body)?;
        let prep_headers = self.map_headers(
            PREPARE,
            &referer,
            Some(prepare_bytes.len()),
            &extra,
        )?;
        let prep_resp = self
            .http
            .post(format!("{BASE}{PREPARE}"))
            .headers(prep_headers)
            .body(prepare_bytes)
            .send()?;
        self.check(prep_resp.status(), PREPARE)?;
        let prepared: Value = prep_resp.json()?;

        let conduit = prepared
            .get("conduit_token")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .ok_or_else(|| CoreError::Stream("prepare returned no conduit_token".into()))?;

        let mut send_body = body;
        send_body["parent_message_id"] = json!(parent);
        send_body["model"] = json!(self.model);
        send_body["client_prepare_state"] = json!("success");
        if let Some(cid) = &thread.conversation_id {
            send_body["conversation_id"] = json!(cid);
        }
        let mut user_msg = json!({
            "id": Uuid::new_v4().to_string(),
            "author": { "role": "user" },
            "create_time": chrono::Utc::now().timestamp() as f64,
            "content": { "content_type": "text", "parts": [message] },
            "metadata": { "selected_sources": [], "submission_mode": "manual_send", "serialization_metadata": { "custom_symbol_offsets": [] } }
        });
        if !uploaded.is_empty() {
            let mut parts: Vec<Value> = uploaded.iter().map(|u| u.part.clone()).collect();
            if !message.trim().is_empty() {
                parts.push(Value::String(message.clone()));
            }
            user_msg["content"] = json!({
                "content_type": "multimodal_text",
                "parts": parts,
            });
            let attachments: Vec<Value> = uploaded.iter().map(|u| u.attachment.clone()).collect();
            if let Some(meta) = user_msg.get_mut("metadata").and_then(|v| v.as_object_mut()) {
                meta.insert("attachments".into(), json!(attachments));
            }
        }
        send_body["messages"] = json!([user_msg]);

        let mut send_extra = extra.clone();
        send_extra.push(("x-conduit-token", conduit));
        let send_bytes = serde_json::to_vec(&send_body)?;
        let send_headers = self.map_headers(
            CONVERSATION,
            &referer,
            Some(send_bytes.len()),
            &send_extra,
        )?;

        let resp = self
            .http
            .post(format!("{BASE}{CONVERSATION}"))
            .headers(send_headers)
            .body(send_bytes)
            .send()?;
        self.check(resp.status(), CONVERSATION)?;
        let raw = resp.text()?;
        let reply = read_reply_text(raw.lines().map(|s| s.to_string()))?;
        Ok(SendResult {
            text: reply.text,
            conversation_id: reply.conversation_id,
            message_id: reply.message_id,
        })
    }

    fn base_body(&self, path: &str) -> Result<Value, CoreError> {
        if path != CONVERSATION && path != PREPARE {
            return Err(CoreError::Other(anyhow::anyhow!("invalid path")));
        }
        let tz = std::env::var("TZ").unwrap_or_else(|_| "UTC".into());
        let offset_min = Local::now().offset().local_minus_utc() / 60;
        let effort = "standard";
        let mut body = json!({
            "action": "next",
            "parent_message_id": "client-created-root",
            "client_prepare_state": "none",
            "timezone_offset_min": offset_min,
            "timezone": tz,
            "conversation_mode": { "kind": "primary_assistant" },
            "system_hints": [],
            "model_response_contracts": [{
                "id": "photo_upload_action.v1",
                "protocol_version": 1,
                "presets": ["cap:image", "placement:end"]
            }],
            "supports_buffering": true,
            "supported_encodings": ["v1"],
            "client_contextual_info": {
                "app_name": "chatgpt.com",
                "has_web_push_capabilities": false,
                "web_push_notification_permission": "default"
            },
            "thinking_effort": effort,
            "local_function_names": ["local.continue_in_work"]
        });
        if path == CONVERSATION {
            body["messages"] = json!([{
                "author": { "role": "user" },
                "metadata": { "selected_sources": [], "submission_mode": "manual_send" }
            }]);
            body["enable_message_followups"] = json!(true);
            body["paragen_cot_summary_display_override"] = json!("allow");
            body["force_parallel_switch"] = json!("auto");
        }
        Ok(body)
    }

    pub(crate) fn post_json(
        &self,
        api_path: &str,
        referer: &str,
        body: &[u8],
        accept: &str,
    ) -> Result<Value, CoreError> {
        let extra = [
            ("accept", accept),
            ("content-type", "application/json"),
            ("x-openai-target-path", api_path),
            ("x-openai-target-route", api_path),
        ];
        let headers = self.map_headers(CONVERSATION, referer, Some(body.len()), &extra)?;
        let resp = self
            .http
            .post(format!("{BASE}{api_path}"))
            .headers(headers)
            .body(body.to_vec())
            .send()?;
        self.check(resp.status(), api_path)?;
        Ok(resp.json()?)
    }

    pub(crate) fn post_stream(
        &self,
        api_path: &str,
        referer: &str,
        body: &[u8],
    ) -> Result<String, CoreError> {
        let extra = [
            ("accept", "text/event-stream"),
            ("content-type", "application/json"),
            ("x-openai-target-path", api_path),
            ("x-openai-target-route", api_path),
        ];
        let headers = self.map_headers(CONVERSATION, referer, Some(body.len()), &extra)?;
        let resp = self
            .http
            .post(format!("{BASE}{api_path}"))
            .headers(headers)
            .body(body.to_vec())
            .send()?;
        self.check(resp.status(), api_path)?;
        Ok(resp.text()?)
    }
}

fn credential_field(creds: &Credentials, key: &str) -> Option<String> {
    match key {
        "auth" => creds.auth.clone(),
        "device" => creds.device.clone(),
        "session" => creds.session.clone(),
        "version" => creds.version.clone(),
        "build" => creds.build.clone(),
        "lang" => creds.lang.clone(),
        "echo" => creds.echo.clone(),
        "telemetry" => creds.telemetry.clone(),
        "genui" => creds.genui.clone(),
        "account" => creds.account.clone(),
        _ => None,
    }
}