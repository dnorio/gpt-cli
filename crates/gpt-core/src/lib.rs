//! Native ChatGPT web API client (no Python runtime).

mod attachments;
mod client;
mod creds;
mod error;
mod sse;

pub use client::{ChatClient, SendResult, ThreadItem, ThreadState};
pub use creds::{
    headers_to_creds, load_credentials, save_credentials, Credentials, credentials_path,
};
pub use error::CoreError;