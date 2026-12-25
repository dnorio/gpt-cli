use anyhow::{Context, Result};
use serde::Deserialize;

#[derive(Deserialize)]
struct CdpVersion {
    #[serde(rename = "Browser")]
    browser: Option<String>,
}

pub fn probe(endpoint: &str) -> Result<String> {
    let url = format!("{}/json/version", endpoint.trim_end_matches('/'));
    let client = reqwest::blocking::Client::builder()
        .timeout(std::time::Duration::from_secs(3))
        .build()?;
    let body = client.get(&url).send().context("CDP request")?;
    let v: CdpVersion = body.json().context("CDP JSON")?;
    Ok(v.browser.unwrap_or_else(|| "chrome".into()))
}