use thiserror::Error;

#[derive(Debug, Error)]
pub enum CoreError {
    #[error("HTTP {status}: {detail}")]
    Http { status: u16, detail: String },
    #[error("challenge required: {0}")]
    Challenge(String),
    #[error("credentials: {0}")]
    Creds(String),
    #[error("stream: {0}")]
    Stream(String),
    #[error(transparent)]
    Reqwest(#[from] reqwest::Error),
    #[error(transparent)]
    Json(#[from] serde_json::Error),
    #[error(transparent)]
    Other(#[from] anyhow::Error),
}