//! Ratatui chat UI — network only on background threads.

use anyhow::{Context, Result};
use crossterm::event::{
    self, DisableBracketedPaste, EnableBracketedPaste, Event, KeyCode, KeyModifiers,
};
use crossterm::terminal::{disable_raw_mode, enable_raw_mode, EnterAlternateScreen, LeaveAlternateScreen};
use crossterm::ExecutableCommand;
use gpt_core::{ChatClient, SendResult, ThreadState};
use ratatui::layout::{Constraint, Direction, Layout, Margin};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, Borders, Paragraph, Wrap};
use ratatui::Frame;
use std::io::stdout;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{mpsc, Arc};
use std::time::{Duration, Instant};

static JOB_SEQ: AtomicU64 = AtomicU64::new(1);

const MAX_LOG_LINES: usize = 400;
const IDLE_POLL_MS: u64 = 50;

struct ChatMsg {
    role: &'static str,
    body: String,
}

struct App {
    messages: Vec<ChatMsg>,
    cached_log: Vec<Line<'static>>,
    log_dirty: bool,
    input: String,
    thread: ThreadState,
    busy: bool,
    status: String,
    scroll: u16,
    quit: bool,
    active_job: u64,
    last_draw: Instant,
    paste_path: PathBuf,
    _paste_temp: tempfile::TempDir,
}

enum WorkerMsg {
    SendDone {
        id: u64,
        result: Result<SendResult, String>,
    },
    ListDone {
        id: u64,
        body: Result<String, String>,
    },
    PasteDone {
        id: u64,
        body: Result<String, String>,
    },
}

pub fn run_chat(client: ChatClient, model: String) -> Result<()> {
    enable_raw_mode().context("raw mode")?;
    let mut out = stdout();
    out.execute(EnableBracketedPaste)
        .context("bracketed paste")?;
    out.execute(EnterAlternateScreen).context("alt screen")?;
    let paste_temp = tempfile::Builder::new()
        .prefix("gpt-paste-")
        .tempdir()
        .context("paste tempdir")?;
    let paste_path = paste_temp.path().to_path_buf();
    let backend = ratatui::backend::CrosstermBackend::new(out);
    let mut terminal = ratatui::Terminal::new(backend).context("terminal")?;
    let client = Arc::new(client);

    let mut app = App {
        messages: vec![ChatMsg {
            role: "system",
            body: format!(
                "ChatGPT · {model} · Ctrl+V paste (xclip/wl-paste) · Enter send · /paste · /new /list /quit"
            ),
        }],
        cached_log: Vec::new(),
        log_dirty: true,
        input: String::new(),
        thread: ThreadState::new_chat(),
        busy: false,
        status: String::new(),
        scroll: 0,
        quit: false,
        active_job: 0,
        last_draw: Instant::now(),
        paste_path: paste_path.clone(),
        _paste_temp: paste_temp,
    };

    let (tx, rx) = mpsc::channel();

    while !app.quit {
        let must_draw = app.log_dirty
            || app.busy
            || app.last_draw.elapsed() > Duration::from_millis(250);
        if must_draw {
            rebuild_log_cache(&mut app);
            terminal.draw(|f| draw(f, &app))?;
            app.log_dirty = false;
            app.last_draw = Instant::now();
        }

        let poll_ms = if app.busy { 80 } else { IDLE_POLL_MS };
        if event::poll(Duration::from_millis(poll_ms))? {
            match event::read()? {
                Event::Paste(text) => {
                    if !app.busy {
                        app.input.push_str(&text);
                        app.log_dirty = true;
                    }
                }
                Event::Key(key) => {
                if app.busy
                    && key.code == KeyCode::Char('c')
                    && key.modifiers.contains(KeyModifiers::CONTROL)
                {
                    app.busy = false;
                    app.active_job = 0;
                    app.status = "Canceled wait (late reply ignored).".into();
                    app.log_dirty = true;
                    continue;
                }
                if app.busy {
                    continue;
                }
                match key.code {
                    KeyCode::Char('q') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                        app.quit = true
                    }
                    KeyCode::Esc => app.quit = true,
                    KeyCode::PageUp => {
                        app.scroll = app.scroll.saturating_add(8);
                        app.log_dirty = true;
                    }
                    KeyCode::PageDown => {
                        app.scroll = app.scroll.saturating_sub(8);
                        app.log_dirty = true;
                    }
                    KeyCode::Enter => {
                        let line = app.input.trim().to_string();
                        if line.is_empty() {
                            continue;
                        }
                        app.input.clear();
                        if handle_slash(&mut app, &client, &tx, &line)? {
                            app.log_dirty = true;
                            continue;
                        }
                        app.messages.push(ChatMsg {
                            role: "user",
                            body: line.clone(),
                        });
                        app.busy = true;
                        app.status = "Thinking…".into();
                        app.log_dirty = true;
                        let job = JOB_SEQ.fetch_add(1, Ordering::Relaxed);
                        app.active_job = job;
                        let thread = app.thread.clone();
                        let txw = tx.clone();
                        let client = Arc::clone(&client);
                        std::thread::spawn(move || {
                            let result = client.send(&line, &thread).map_err(|e| e.to_string());
                            let _ = txw.send(WorkerMsg::SendDone { id: job, result });
                        });
                    }
                    KeyCode::Backspace => {
                        app.input.pop();
                        app.log_dirty = true;
                    }
                    KeyCode::Char('v') | KeyCode::Char('V')
                        if key.modifiers.contains(KeyModifiers::CONTROL) =>
                    {
                        spawn_paste(&mut app, &tx);
                    }
                    KeyCode::Insert if key.modifiers.contains(KeyModifiers::SHIFT) => {
                        spawn_paste(&mut app, &tx);
                    }
                    KeyCode::F(2) => {
                        spawn_paste(&mut app, &tx);
                    }
                    KeyCode::Char(c) => {
                        app.input.push(c);
                        app.log_dirty = true;
                    }
                    _ => {}
                }
                }
                _ => {}
            }
        }

        while let Ok(msg) = rx.try_recv() {
            match msg {
                WorkerMsg::SendDone { id, result } => {
                    if app.active_job != 0 && id != app.active_job {
                        continue;
                    }
                    app.busy = false;
                    app.active_job = 0;
                    match result {
                        Ok(send) => {
                            app.thread.apply_send(&send);
                            app.messages.push(ChatMsg {
                                role: "assistant",
                                body: send.text,
                            });
                            app.scroll = 0;
                            app.status.clear();
                        }
                        Err(e) => app.status = e,
                    }
                    app.log_dirty = true;
                }
                WorkerMsg::PasteDone { id, body } => {
                    if app.active_job != 0 && id != app.active_job {
                        continue;
                    }
                    app.busy = false;
                    app.active_job = 0;
                    match body {
                        Ok(chunk) => {
                            if !app.input.is_empty() && !chunk.starts_with("[!!") {
                                app.input.push(' ');
                            }
                            app.input.push_str(&chunk);
                            app.status = "Pasted.".into();
                        }
                        Err(e) => app.status = e,
                    }
                    app.log_dirty = true;
                }
                WorkerMsg::ListDone { id, body } => {
                    if app.active_job != 0 && id != app.active_job {
                        continue;
                    }
                    app.busy = false;
                    app.active_job = 0;
                    match body {
                        Ok(text) => {
                            app.messages.push(ChatMsg {
                                role: "system",
                                body: text,
                            });
                            app.status.clear();
                        }
                        Err(e) => app.status = e,
                    }
                    app.log_dirty = true;
                }
            }
        }
    }

    disable_raw_mode().ok();
    let mut out = stdout();
    let _ = out.execute(DisableBracketedPaste);
    let _ = out.execute(LeaveAlternateScreen);
    Ok(())
}

fn spawn_paste(app: &mut App, tx: &mpsc::Sender<WorkerMsg>) {
    app.busy = true;
    app.status = "Reading clipboard…".into();
    app.log_dirty = true;
    let job = JOB_SEQ.fetch_add(1, Ordering::Relaxed);
    app.active_job = job;
    let dir = app.paste_path.clone();
    let tx = tx.clone();
    std::thread::spawn(move || {
        let body = crate::clipboard::paste_clipboard(&dir).map_err(|e| e.to_string());
        let _ = tx.send(WorkerMsg::PasteDone { id: job, body });
    });
}

fn rebuild_log_cache(app: &mut App) {
    if !app.log_dirty && !app.cached_log.is_empty() {
        return;
    }
    let mut lines: Vec<Line<'static>> = Vec::new();
    let start = app.messages.len().saturating_sub(80);
    for m in &app.messages[start..] {
        let style = match m.role {
            "user" => Style::default().fg(Color::Cyan),
            "assistant" => Style::default().fg(Color::Green),
            _ => Style::default().fg(Color::DarkGray),
        };
        lines.push(Line::from(vec![Span::styled(
            format!("{}:", m.role),
            style.add_modifier(Modifier::BOLD),
        )]));
        let mut count = 0usize;
        for row in m.body.lines() {
            if lines.len() >= MAX_LOG_LINES {
                break;
            }
            lines.push(Line::from(Span::styled(row.to_string(), style)));
            count += 1;
        }
        let _ = count;
        lines.push(Line::from(""));
    }
    app.cached_log = lines;
}

fn handle_slash(
    app: &mut App,
    client: &Arc<ChatClient>,
    tx: &mpsc::Sender<WorkerMsg>,
    line: &str,
) -> Result<bool> {
    match line {
        "/quit" | "/q" => {
            app.quit = true;
            Ok(true)
        }
        "/new" => {
            app.thread = ThreadState::new_chat();
            app.status = "New chat.".into();
            Ok(true)
        }
        "/paste" => {
            spawn_paste(app, tx);
            Ok(true)
        }
        "/list" => {
            app.busy = true;
            app.status = "Listing threads…".into();
            let job = JOB_SEQ.fetch_add(1, Ordering::Relaxed);
            app.active_job = job;
            let tx = tx.clone();
            let client = Arc::clone(client);
            std::thread::spawn(move || {
                let body = match client.list_threads(25) {
                    Ok(threads) => {
                        let mut text = String::from("Recent threads:\n");
                        for t in threads {
                            text.push_str(&format!(
                                "  {}  {}\n",
                                &t.id[..8.min(t.id.len())],
                                t.title
                            ));
                        }
                        Ok(text)
                    }
                    Err(e) => Err(e.to_string()),
                };
                let _ = tx.send(WorkerMsg::ListDone { id: job, body });
            });
            Ok(true)
        }
        _ if line.starts_with('/') => {
            app.status = format!("Unknown command: {line}");
            Ok(true)
        }
        _ => Ok(false),
    }
}

fn draw(f: &mut Frame, app: &App) {
    let chunks = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Min(3),
            Constraint::Length(3),
            Constraint::Length(1),
        ])
        .split(f.area());

    let log = Paragraph::new(app.cached_log.clone())
        .block(Block::default().borders(Borders::ALL).title("gpt chat"))
        .scroll((app.scroll, 0))
        .wrap(Wrap { trim: false });
    f.render_widget(log, chunks[0]);

    let input = Paragraph::new(app.input.as_str())
        .block(Block::default().borders(Borders::ALL).title("message"));
    f.render_widget(input, chunks[1]);

    let status = if app.busy {
        format!("{} [busy]", app.status)
    } else {
        app.status.clone()
    };
    let bar = Paragraph::new(status).style(Style::default().fg(Color::Yellow));
    f.render_widget(
        bar,
        chunks[2].inner(Margin {
            vertical: 0,
            horizontal: 1,
        }),
    );
}