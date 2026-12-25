//! Chrome DevTools credential capture for ChatGPT web traffic.

use anyhow::{bail, Context, Result};
use gpt_core::{headers_to_creds, save_credentials, Credentials};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::net::TcpStream;
use std::path::Path;
use std::time::{Duration, Instant};
use tungstenite::stream::MaybeTlsStream;
use tungstenite::{connect, Message, WebSocket};

const BACKEND_PREFIX: &str = "https://chatgpt.com/backend-api/";
const FINALIZE_PATH: &str = "sentinel/chat-requirements/finalize";
const CONV_PREPARE: &str = "f/conversation/prepare";
const CONV_SEND: &str = "f/conversation";

#[derive(Debug, Clone)]
pub struct CaptureOptions {
    pub reload: bool,
    pub wait_s: f64,
    pub sniff_send: bool,
    pub auto_send: bool,
}

impl Default for CaptureOptions {
    fn default() -> Self {
        Self {
            reload: true,
            wait_s: 25.0,
            sniff_send: false,
            auto_send: false,
        }
    }
}

fn http_json(client: &reqwest::blocking::Client, url: &str) -> Result<Value> {
    let resp = client
        .get(url)
        .send()
        .with_context(|| format!("GET {url}"))?;
    Ok(resp.json()?)
}

fn pick_chatgpt_target(targets: &[Value]) -> Result<&Value> {
    for t in targets {
        let url = t.get("url").and_then(|v| v.as_str()).unwrap_or("");
        let kind = t.get("type").and_then(|v| v.as_str()).unwrap_or("");
        if url.contains("chatgpt.com") && kind == "page" {
            return Ok(t);
        }
    }
    for t in targets {
        let url = t.get("url").and_then(|v| v.as_str()).unwrap_or("");
        if url.starts_with("https://chatgpt.com") {
            return Ok(t);
        }
    }
    bail!("No chatgpt.com tab in Chrome. Open ChatGPT logged in and retry.");
}

fn hdr_lower(headers: &Value) -> HashMap<String, String> {
    let mut out = HashMap::new();
    match headers {
        Value::Object(map) => {
            for (k, v) in map {
                if let Some(s) = v.as_str() {
                    out.insert(k.to_ascii_lowercase(), s.to_string());
                }
            }
        }
        Value::Array(items) => {
            for item in items {
                if let Some(obj) = item.as_object() {
                    let name = obj
                        .get("name")
                        .or_else(|| obj.get("key"))
                        .and_then(|v| v.as_str());
                    let val = obj.get("value").and_then(|v| v.as_str());
                    if let (Some(n), Some(v)) = (name, val) {
                        out.insert(n.to_ascii_lowercase(), v.to_string());
                    }
                }
            }
        }
        _ => {}
    }
    out
}

fn cookies_header(extra: &Value) -> String {
    let Some(arr) = extra.get("associatedCookies").and_then(|v| v.as_array()) else {
        return String::new();
    };
    let mut parts = Vec::new();
    for c in arr {
        if let Some(obj) = c.as_object() {
            if let (Some(n), Some(v)) = (obj.get("name"), obj.get("value")) {
                if let (Some(ns), Some(vs)) = (n.as_str(), v.as_str()) {
                    parts.push(format!("{ns}={vs}"));
                }
            }
        }
    }
    parts.join("; ")
}

fn merge_request_headers(sent: &Value, extra: Option<&Value>) -> HashMap<String, String> {
    let req = sent.get("request").unwrap_or(sent);
    let mut headers = hdr_lower(req.get("headers").unwrap_or(&Value::Null));
    if let Some(ex) = extra {
        for (k, v) in hdr_lower(ex.get("headers").unwrap_or(&Value::Null)) {
            headers.entry(k).or_insert(v);
        }
        let cookie = cookies_header(ex);
        if !cookie.is_empty() && !headers.contains_key("cookie") {
            headers.insert("cookie".to_string(), cookie);
        }
    }
    headers
}

struct PendingMeta {
    url: String,
    sent: Value,
    extra: Option<Value>,
    response: Option<Value>,
}

struct CdpSession {
    ws: WebSocket<MaybeTlsStream<TcpStream>>,
    next_id: u64,
    pending: HashMap<String, PendingMeta>,
    finished: HashSet<String>,
}

impl CdpSession {
    fn connect(ws_url: &str) -> Result<Self> {
        let (mut ws, _resp) = connect(ws_url).context("CDP websocket")?;
        if let MaybeTlsStream::Plain(stream) = ws.get_mut() {
            let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
        }
        Ok(Self {
            ws,
            next_id: 0,
            pending: HashMap::new(),
            finished: HashSet::new(),
        })
    }

    fn close(mut self) {
        let _ = self.ws.close(None);
    }

    fn on_event(&mut self, msg: &Value) {
        let method = msg.get("method").and_then(|v| v.as_str()).unwrap_or("");
        let params = msg.get("params").cloned().unwrap_or(Value::Null);
        match method {
            "Network.requestWillBeSent" => self.on_request_will_be_sent(&params),
            "Network.requestWillBeSentExtraInfo" => self.on_extra_info(&params),
            "Network.responseReceived" => self.on_response_received(&params),
            "Network.loadingFinished" => self.on_loading_finished(&params),
            _ => {}
        }
    }

    fn on_request_will_be_sent(&mut self, params: &Value) {
        let url = params
            .get("request")
            .and_then(|r| r.get("url"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        if !url.starts_with(BACKEND_PREFIX) {
            return;
        }
        let Some(rid) = params.get("requestId").and_then(|v| v.as_str()) else {
            return;
        };
        self.pending.insert(
            rid.to_string(),
            PendingMeta {
                url: url.to_string(),
                sent: params.clone(),
                extra: None,
                response: None,
            },
        );
    }

    fn on_extra_info(&mut self, params: &Value) {
        let Some(rid) = params.get("requestId").and_then(|v| v.as_str()) else {
            return;
        };
        if let Some(meta) = self.pending.get_mut(rid) {
            meta.extra = Some(params.clone());
        }
    }

    fn on_response_received(&mut self, params: &Value) {
        let Some(rid) = params.get("requestId").and_then(|v| v.as_str()) else {
            return;
        };
        if let Some(meta) = self.pending.get_mut(rid) {
            meta.response = params.get("response").cloned();
        }
    }

    fn on_loading_finished(&mut self, params: &Value) {
        if let Some(rid) = params.get("requestId").and_then(|v| v.as_str()) {
            self.finished.insert(rid.to_string());
        }
    }

    fn call(&mut self, method: &str, params: Option<Value>) -> Result<Value> {
        self.next_id += 1;
        let mid = self.next_id;
        let mut payload = json!({ "id": mid, "method": method });
        if let Some(p) = params {
            payload["params"] = p;
        }
        self.ws
            .send(Message::Text(payload.to_string()))
            .context("CDP send")?;
        loop {
            let raw = match self.ws.read() {
                Ok(Message::Text(t)) => t,
                Ok(Message::Binary(b)) => String::from_utf8_lossy(&b).into_owned(),
                Ok(Message::Ping(_)) | Ok(Message::Pong(_)) => continue,
                Ok(Message::Close(_)) => bail!("CDP socket closed"),
                Ok(Message::Frame(_)) => continue,
                Err(tungstenite::Error::Io(e))
                    if e.kind() == std::io::ErrorKind::WouldBlock
                        || e.kind() == std::io::ErrorKind::TimedOut =>
                {
                    continue;
                }
                Err(e) => return Err(e.into()),
            };
            let msg: Value = serde_json::from_str(&raw).context("CDP JSON")?;
            if msg.get("id").and_then(|v| v.as_u64()) == Some(mid) {
                if let Some(err) = msg.get("error") {
                    bail!("CDP {}: {}", method, err);
                }
                return Ok(msg.get("result").cloned().unwrap_or(Value::Null));
            }
            self.on_event(&msg);
        }
    }

    fn drain(&mut self, seconds: f64) {
        let deadline = Instant::now() + Duration::from_secs_f64(seconds);
        while Instant::now() < deadline {
            match self.ws.read() {
                Ok(Message::Text(t)) => {
                    if let Ok(msg) = serde_json::from_str(&t) {
                        self.on_event(&msg);
                    }
                }
                Ok(Message::Binary(b)) => {
                    if let Ok(msg) = serde_json::from_slice(&b) {
                        self.on_event(&msg);
                    }
                }
                Ok(_) => {}
                Err(tungstenite::Error::Io(e))
                    if e.kind() == std::io::ErrorKind::WouldBlock
                        || e.kind() == std::io::ErrorKind::TimedOut =>
                {
                    continue;
                }
                Err(_) => break,
            }
        }
    }
}

fn apply_sentinel_headers(creds: &mut Credentials, headers: &HashMap<String, String>) {
    if let Some(v) = headers.get("openai-sentinel-chat-requirements-token") {
        creds.chatreq = Some(v.clone());
    }
    if let Some(v) = headers.get("openai-sentinel-turnstile-token") {
        creds.turnstile = Some(v.clone());
    }
    if let Some(v) = headers.get("openai-sentinel-proof-token") {
        creds.proof = Some(v.clone());
    }
}

fn apply_sentinel_from_finalize(session: &mut CdpSession, creds: &mut Credentials) -> bool {
    let rids: Vec<String> = session
        .pending
        .iter()
        .filter(|(rid, meta)| meta.url.contains(FINALIZE_PATH) && session.finished.contains(*rid))
        .map(|(rid, _)| rid.clone())
        .collect();
    for rid in rids {
        let post_raw = session
            .call(
                "Network.getRequestPostData",
                Some(json!({ "requestId": &rid })),
            )
            .ok()
            .and_then(|v| v.get("postData").and_then(|p| p.as_str()).map(str::to_string));
        if let Some(post_raw) = post_raw {
            if let Ok(post) = serde_json::from_str::<Value>(&post_raw) {
                for (src, dst) in [("turnstile", "turnstile"), ("proofofwork", "proof")] {
                    if let Some(val) = post.get(src).and_then(|v| v.as_str()) {
                        if !val.trim().is_empty() {
                            match dst {
                                "turnstile" => creds.turnstile = Some(val.trim().to_string()),
                                "proof" => creds.proof = Some(val.trim().to_string()),
                                _ => {}
                            }
                        }
                    }
                }
            }
        }
        let body = session
            .call("Network.getResponseBody", Some(json!({ "requestId": &rid })))
            .ok()
            .and_then(|v| v.get("body").and_then(|b| b.as_str()).map(str::to_string));
        let Some(body) = body else { continue };
        if let Ok(data) = serde_json::from_str::<Value>(&body) {
            if let Some(t) = data
                .get("token")
                .or_else(|| data.get("chat_requirements_token"))
                .and_then(|v| v.as_str())
            {
                if !t.trim().is_empty() {
                    creds.chatreq = Some(t.trim().to_string());
                }
            }
            if data.get("expire_at").is_some() {
                creds.expires_at = data.get("expire_at").cloned();
            }
        }
        return creds.sentinel_ok();
    }
    false
}

fn cdp_focus_composer(session: &mut CdpSession) -> bool {
    let result = session
        .call(
            "Runtime.evaluate",
            Some(json!({
                "expression": r#"(() => {
              const sels = [
                '#prompt-textarea',
                '[data-testid="composer-text-input"]',
                'div.ProseMirror'
              ];
              for (const sel of sels) {
                const el = document.querySelector(sel);
                if (el) { el.focus(); return true; }
              }
              const any = document.querySelector('[contenteditable="true"]');
              if (any) { any.focus(); return true; }
              return false;
            })()"#,
                "returnByValue": true,
            })),
        )
        .unwrap_or(Value::Null);
    result
        .get("result")
        .and_then(|r| r.get("value"))
        .and_then(|v| v.as_bool())
        .unwrap_or(false)
}

fn cdp_press_enter(session: &mut CdpSession) {
    for typ in ["keyDown", "keyUp"] {
        let _ = session.call(
            "Input.dispatchKeyEvent",
            Some(json!({
                "type": typ,
                "key": "Enter",
                "code": "Enter",
                "windowsVirtualKeyCode": 13,
                "nativeVirtualKeyCode": 13,
            })),
        );
    }
}

fn auto_send_probe(session: &mut CdpSession, wait_s: f64) -> bool {
    let _ = session.call("Page.enable", None);
    let _ = session.call("Runtime.enable", None);
    let _ = session.call("Input.enable", None);
    let _ = session.call(
        "Page.navigate",
        Some(json!({ "url": "https://chatgpt.com/" })),
    );
    let deadline = Instant::now() + Duration::from_secs(22);
    let mut focused = false;
    while Instant::now() < deadline {
        session.drain(0.45);
        if cdp_focus_composer(session) {
            focused = true;
            std::thread::sleep(Duration::from_millis(600));
            break;
        }
    }
    if !focused {
        return false;
    }
    let _ = session.call("Input.insertText", Some(json!({ "text": "." })));
    std::thread::sleep(Duration::from_millis(250));
    cdp_press_enter(session);
    let end = Instant::now() + Duration::from_secs_f64(wait_s);
    while Instant::now() < end {
        session.drain(0.4);
        for meta in session.pending.values() {
            if !meta.url.contains(CONV_SEND) {
                continue;
            }
            let method = meta
                .sent
                .get("request")
                .and_then(|r| r.get("method"))
                .and_then(|v| v.as_str())
                .unwrap_or("");
            if method != "POST" {
                continue;
            }
            let headers = merge_request_headers(&meta.sent, meta.extra.as_ref());
            if headers.contains_key("openai-sentinel-chat-requirements-token") {
                return true;
            }
        }
    }
    false
}

fn bundle_from_pending(session: &mut CdpSession, creds: &mut Credentials) -> bool {
    for meta in session.pending.values() {
        if !meta.url.contains(CONV_SEND) {
            continue;
        }
        let method = meta
            .sent
            .get("request")
            .and_then(|r| r.get("method"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        if method != "POST" {
            continue;
        }
        let headers = merge_request_headers(&meta.sent, meta.extra.as_ref());
        apply_sentinel_headers(creds, &headers);
    }
    if !creds.sentinel_ok() {
        let _ = apply_sentinel_from_finalize(session, creds);
    }
    creds.sentinel_ok()
}

pub fn capture_from_chrome(cdp_base: &str, opts: CaptureOptions) -> Result<Credentials> {
    let base = cdp_base.trim_end_matches('/');
    let client = reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(5))
        .build()?;
    http_json(&client, &format!("{base}/json/version")).context("Chrome CDP offline — start Chrome with --remote-debugging-port=9222")?;
    let targets = http_json(&client, &format!("{base}/json/list"))?;
    let list = targets.as_array().context("CDP /json/list")?;
    let target = pick_chatgpt_target(list)?;
    let ws_url = target
        .get("webSocketDebuggerUrl")
        .and_then(|v| v.as_str())
        .context("missing webSocketDebuggerUrl")?;

    let mut session = CdpSession::connect(ws_url)?;
    session.call(
        "Network.enable",
        Some(json!({ "maxPostDataSize": 5_000_000 })),
    )?;
    session.call("Page.enable", None)?;
    if opts.reload {
        session.call("Page.reload", Some(json!({ "ignoreCache": true })))?;
    } else if opts.sniff_send {
        eprintln!("Sniff: send ONE short message in ChatGPT (Enter in the tab)…");
    }

    let deadline = Instant::now() + Duration::from_secs_f64(opts.wait_s);
    while Instant::now() < deadline {
        session.drain(0.4);
        let mut auth_ready = false;
        let mut bundle_ok = false;
        let mut saw_send = false;
        for (rid, meta) in &session.pending {
            let headers = merge_request_headers(&meta.sent, meta.extra.as_ref());
            if headers.contains_key("authorization") && headers.contains_key("cookie") {
                auth_ready = true;
            }
            let method = meta
                .sent
                .get("request")
                .and_then(|r| r.get("method"))
                .and_then(|v| v.as_str())
                .unwrap_or("");
            if opts.sniff_send && meta.url.contains(CONV_SEND) && method == "POST" {
                saw_send = true;
                if headers.contains_key("openai-sentinel-chat-requirements-token") {
                    bundle_ok = true;
                }
            }
            if meta.url.contains(FINALIZE_PATH) && session.finished.contains(rid) {
                bundle_ok = true;
            }
        }
        if opts.sniff_send && saw_send && auth_ready && bundle_ok {
            break;
        }
        if !opts.sniff_send && auth_ready && bundle_ok {
            break;
        }
        if auth_ready && !opts.reload && !opts.sniff_send && Instant::now() > deadline - Duration::from_secs(5) {
            break;
        }
    }

    let mut best_headers: Option<HashMap<String, String>> = None;
    for meta in session.pending.values() {
        let headers = merge_request_headers(&meta.sent, meta.extra.as_ref());
        if !headers.contains_key("authorization") || !headers.contains_key("cookie") {
            continue;
        }
        best_headers = Some(headers.clone());
        if meta.url.contains("conversations") {
            break;
        }
    }
    let best_headers = best_headers.context(
        "No authorization+cookie in traffic. Reload chatgpt.com or run: gpt sync --reload",
    )?;

    let mut creds = headers_to_creds(&best_headers).context("headers_to_creds")?;

    for meta in session.pending.values() {
        if !meta.url.contains(CONV_SEND) {
            continue;
        }
        let method = meta
            .sent
            .get("request")
            .and_then(|r| r.get("method"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        if method != "POST" {
            continue;
        }
        let headers = merge_request_headers(&meta.sent, meta.extra.as_ref());
        apply_sentinel_headers(&mut creds, &headers);
        if creds.sentinel_ok() {
            break;
        }
    }
    if !creds.sentinel_ok() {
        let _ = apply_sentinel_from_finalize(&mut session, &mut creds);
    }

    if opts.auto_send && !creds.sentinel_ok() {
        eprintln!("Auto: probe '.' on chatgpt.com (CDP)…");
        if auto_send_probe(&mut session, opts.wait_s) {
            let _ = bundle_from_pending(&mut session, &mut creds);
        }
    }

    for meta in session.pending.values() {
        if !meta.url.contains(FINALIZE_PATH) && !meta.url.contains(CONV_PREPARE) {
            continue;
        }
        let headers = merge_request_headers(&meta.sent, meta.extra.as_ref());
        apply_sentinel_headers(&mut creds, &headers);
    }

    creds.cookie_scope = Some("chrome-cdp-sync".into());
    creds.issued_at = Some(
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs_f64())
            .unwrap_or(0.0),
    );
    session.close();
    Ok(creds)
}

pub fn sync_to_path(cdp_base: &str, opts: CaptureOptions, path: &Path) -> Result<bool> {
    let creds = capture_from_chrome(cdp_base, opts)?;
    let missing = !creds.sentinel_ok();
    save_credentials(path, &creds).context("save credentials")?;
    println!("OK: {}", path.display());
    if missing {
        eprintln!("Warning: incomplete sentinel bundle — gpt send may be slow.");
        eprintln!("Send a short message in ChatGPT, then: gpt sync --no-reload");
    } else {
        println!("Bundle sentinel OK.");
    }
    Ok(missing)
}