mod cfg;
mod cdp;
mod clipboard;
mod doctor;
mod engine;
mod env_bootstrap;
mod env_cmd;
mod run;
mod stdin_paste;
mod sync;
mod tui;

use anyhow::Result;
use clap::{Parser, Subcommand};
#[cfg(unix)]
use std::os::unix::process::CommandExt;

const VERSION: &str = env!("CARGO_PKG_VERSION");

#[derive(Parser)]
#[command(
    name = "gpt",
    version = VERSION,
    about = "ChatGPT in the terminal (native Rust client)",
    disable_help_subcommand = false
)]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Commands>,
}

#[derive(Subcommand)]
enum Commands {
    /// Workspace agent harness (Rust port; use GPT_LEGACY=1 for Python)
    #[command(visible_alias = "agent")]
    Harness,
    /// Interactive chat REPL (Rust)
    Chat,
    #[command(visible_aliases = ["-c"])]
    Continue,
    /// List recent conversations (Rust)
    List {
        #[arg(long, default_value_t = 50)]
        limit: u32,
    },
    /// Send one message to a new chat (Rust)
    Send {
        message: String,
        #[arg(long)]
        conversation_id: Option<String>,
    },
    #[command(visible_alias = "keys")]
    Keys,
    Layout,
    Sync {
        #[arg(long)]
        no_reload: bool,
        #[arg(long)]
        sniff_send: bool,
        #[arg(long)]
        auto: bool,
        #[arg(long)]
        wait: Option<f64>,
        #[arg(long)]
        credentials: Option<String>,
    },
    Doctor,
    #[command(visible_alias = "check")]
    Check,
    Env {
        #[arg(long)]
        register: bool,
    },
    Kill {
        #[arg(trailing_var_arg = true, allow_hyphen_values = true)]
        args: Vec<String>,
    },
    Restart,
    #[command(visible_alias = "reload")]
    Reload,
    Go {
        #[arg(trailing_var_arg = true, allow_hyphen_values = true)]
        args: Vec<String>,
    },
    Herdr,
    /// Legacy gpty Python CLI (requires GPT_PYTHON + uv gpty)
    Cli {
        #[arg(trailing_var_arg = true, allow_hyphen_values = true)]
        args: Vec<String>,
    },
    Probe,
    /// Print clipboard text or image marker (debug paste)
    Paste,
}

fn main() -> Result<()> {
    env_bootstrap::load_config_env();
    let cli = Cli::parse();
    if std::env::var("GPT_DRY_RUN").as_deref() == Ok("1") {
        eprintln!("gpt-dry-run: {:?}", std::env::args().collect::<Vec<_>>());
        return Ok(());
    }

    match cli.cmd {
        None => run::chat(false)?,
        Some(Commands::Harness) => run::maybe_legacy_harness()?,
        Some(Commands::Chat) => run::chat(false)?,
        Some(Commands::Continue) => run::chat(true)?,
        Some(Commands::List { limit }) => engine::list(limit)?,
        Some(Commands::Send {
            message,
            conversation_id,
        }) => engine::send(&message, conversation_id.as_deref())?,
        Some(Commands::Keys) => run::cat_keys()?,
        Some(Commands::Layout) => run::legacy_python("herdr_layout.py", &[])?,
        Some(Commands::Sync {
            no_reload,
            sniff_send,
            auto,
            wait,
            credentials,
        }) => sync::run(no_reload, sniff_send, auto, wait, credentials)?,
        Some(Commands::Doctor | Commands::Check) => doctor::run()?,
        Some(Commands::Env { register }) => env_cmd::run(register)?,
        Some(Commands::Kill { args }) => run::shell_bin("gpt-kill", &args)?,
        Some(Commands::Restart | Commands::Reload) => run::shell_bin("gpt-restart", &[])?,
        Some(Commands::Go { args }) => run::bash_script("gpt_quickstart.sh", &args)?,
        Some(Commands::Herdr) => run::shell_bin("gpt-herdr", &[])?,
        Some(Commands::Cli { args }) => legacy_gpty(&args)?,
        Some(Commands::Probe) => probe()?,
        Some(Commands::Paste) => {
            let dir = std::env::temp_dir().join(format!("gpt-paste-{}", std::process::id()));
            println!("{}", clipboard::paste_clipboard(&dir)?);
        }
    }
    Ok(())
}

fn legacy_gpty(args: &[String]) -> Result<()> {
    let exec_sh = cfg::home_bin().join("_gpt-exec.sh");
    if !exec_sh.is_file() {
        anyhow::bail!("_gpt-exec.sh missing — legacy `gpt cli` needs Python gpty installed");
    }
    let err = std::process::Command::new("bash")
        .arg("-ueo")
        .arg("pipefail")
        .arg(&exec_sh)
        .args(args)
        .exec();
    Err(anyhow::Error::new(err).context("legacy gpty"))
}

fn probe() -> Result<()> {
    let root = cfg::config_root()?;
    println!("gpt-cli {} ({})", VERSION, root.display());
    let cdp = std::env::var("CHATGPT_CDP").unwrap_or_else(|_| "http://127.0.0.1:9222".into());
    match cdp::probe(&cdp) {
        Ok(info) => println!("CDP: {info}"),
        Err(e) => println!("CDP: offline ({e})"),
    }
    println!("engine: Rust (gpt-core)");
    Ok(())
}