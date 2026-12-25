mod cfg;
mod cdp;
mod run;

use anyhow::Result;
use clap::{Parser, Subcommand};

const VERSION: &str = env!("CARGO_PKG_VERSION");

#[derive(Parser)]
#[command(
    name = "gpt",
    version = VERSION,
    about = "ChatGPT no terminal (gpt-cli + gpty)",
    disable_help_subcommand = false
)]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Commands>,
}

#[derive(Subcommand)]
enum Commands {
    /// Agente no workspace (default se sem subcomando)
    #[command(visible_alias = "agent")]
    Harness,
    /// TUI conversa
    Chat,
    /// Última thread no chat
    #[command(visible_aliases = ["-c"])]
    Continue,
    Atalhos,
    #[command(visible_alias = "keys")]
    Keys,
    Layout,
    Sync {
        #[arg(trailing_var_arg = true, allow_hyphen_values = true)]
        args: Vec<String>,
    },
    Doctor,
    #[command(visible_alias = "check")]
    Check,
    Env {
        #[arg(trailing_var_arg = true, allow_hyphen_values = true)]
        args: Vec<String>,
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
    /// gpty cru via _gpt-exec
    Cli {
        #[arg(trailing_var_arg = true, allow_hyphen_values = true)]
        args: Vec<String>,
    },
    /// Checagem rápida CDP + layout de config (sem Python)
    Probe,
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    if std::env::var("GPT_DRY_RUN").as_deref() == Ok("1") {
        eprintln!("gpt-dry-run: {:?}", std::env::args().collect::<Vec<_>>());
        return Ok(());
    }

    match cli.cmd {
        None => run::harness()?,
        Some(Commands::Harness) => run::harness()?,
        Some(Commands::Chat) => run::chat(false)?,
        Some(Commands::Continue) => run::chat(true)?,
        Some(Commands::Atalhos | Commands::Keys) => run::cat_keys()?,
        Some(Commands::Layout) => run::python_script("herdr_layout.py", &[])?,
        Some(Commands::Sync { args }) => run::python_script("gpt-sync-cdp.py", &args)?,
        Some(Commands::Doctor | Commands::Check) => run::python_script("gpt_doctor.py", &[])?,
        Some(Commands::Env { args }) => run::python_script("gpt_env.py", &args)?,
        Some(Commands::Kill { args }) => run::shell_bin("gpt-kill", &args)?,
        Some(Commands::Restart | Commands::Reload) => run::shell_bin("gpt-restart", &[])?,
        Some(Commands::Go { args }) => run::bash_script("gpt_quickstart.sh", &args)?,
        Some(Commands::Herdr) => run::shell_bin("gpt-herdr", &[])?,
        Some(Commands::Cli { args }) => run::gpty_raw(&args)?,
        Some(Commands::Probe) => probe()?,
    }
    Ok(())
}

fn probe() -> Result<()> {
    let root = cfg::config_root()?;
    println!("gpt-cli {} ({})", VERSION, root.display());
    let cdp = std::env::var("CHATGPT_CDP").unwrap_or_else(|_| "http://127.0.0.1:9222".into());
    match cdp::probe(&cdp) {
        Ok(info) => println!("CDP: {info}"),
        Err(e) => println!("CDP: offline ({e})"),
    }
    if root.join("gpty_harness_enhance.py").is_file() {
        println!("payload: OK");
    } else {
        anyhow::bail!("payload incompleto em {}", root.display());
    }
    Ok(())
}