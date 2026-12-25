//! Native ChatGPT web API client (no Python runtime).

mod client;
mod creds;
mod error;
mod sse;

pub use client::{ChatClient, SendResult, ThreadItem};
pub use creds::{Credentials, credentials_path};
pub use error::CoreError;