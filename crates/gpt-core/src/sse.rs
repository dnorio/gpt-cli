use crate::error::CoreError;
use serde_json::Value;

#[derive(Debug, Clone)]
pub struct Reply {
    pub text: String,
    pub conversation_id: String,
    pub message_id: String,
}

/// Minimal SSE parser: enough for plain assistant text replies.
pub fn read_reply_text(lines: impl Iterator<Item = String>) -> Result<Reply, CoreError> {
    let mut conversation_id: Option<String> = None;
    let mut messages: std::collections::HashMap<String, Value> = std::collections::HashMap::new();
    let mut answers: std::collections::HashMap<String, String> = std::collections::HashMap::new();
    let mut complete = false;

    for line in lines {
        let line = line.trim_end_matches(['\r', '\n']);
        if line.is_empty() {
            continue;
        }
        let Some(data) = line.strip_prefix("data:") else {
            continue;
        };
        let data = data.trim_start();
        if data == "[DONE]" {
            complete = true;
            break;
        }
        let event: Value = serde_json::from_str(data)
            .map_err(|e| CoreError::Stream(format!("invalid JSON: {e}")))?;
        if event == Value::String("v1".into()) {
            continue;
        }
        if event.get("error").is_some() || event.get("type").and_then(|v| v.as_str()) == Some("error") {
            return Err(CoreError::Stream("server error in stream".into()));
        }
        conversation_id = event
            .get("conversation_id")
            .and_then(|v| v.as_str())
            .map(str::to_string)
            .or(conversation_id);
        if let Some(msg) = event.get("message") {
            if let Some(id) = msg.get("id").and_then(|v| v.as_str()) {
                messages.insert(id.to_string(), msg.clone());
                if msg.get("author")
                    .and_then(|a| a.get("role"))
                    .and_then(|r| r.as_str())
                    == Some("assistant")
                {
                    if let Some(parts) = msg
                        .get("content")
                        .and_then(|c| c.get("parts"))
                        .and_then(|p| p.as_array())
                    {
                        let text: String = parts
                            .iter()
                            .filter_map(|p| p.as_str())
                            .collect();
                        if !text.is_empty() {
                            answers.insert(id.to_string(), text);
                        }
                    }
                }
            }
        }
        if event.get("type").and_then(|v| v.as_str()) == Some("message_stream_complete") {
            complete = true;
        }
    }

    if !complete {
        return Err(CoreError::Stream(
            "stream ended before completion; run gpt sync for a fresh bundle".into(),
        ));
    }
    let conversation_id =
        conversation_id.ok_or_else(|| CoreError::Stream("no conversation_id in stream".into()))?;
    let (message_id, text) = answers
        .into_iter()
        .last()
        .ok_or_else(|| CoreError::Stream("no assistant text in stream".into()))?;
    Ok(Reply {
        text,
        conversation_id,
        message_id,
    })
}