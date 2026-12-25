//! Drain pending stdin bytes (terminal paste burst in cooked mode).

#[cfg(unix)]
pub fn drain_pending() -> Option<String> {
    use std::io::Read;
    use std::os::unix::io::AsRawFd;

    let stdin = std::io::stdin();
    let fd = stdin.as_raw_fd();
    let mut pollfd = libc::pollfd {
        fd,
        events: libc::POLLIN,
        revents: 0,
    };
    let n = unsafe { libc::poll(&mut pollfd, 1, 0) };
    if n <= 0 || pollfd.revents & libc::POLLIN == 0 {
        return None;
    }
    let mut buf = [0u8; 65536];
    let mut out = Vec::new();
    loop {
        let n = unsafe {
            libc::read(
                fd,
                buf.as_mut_ptr() as *mut libc::c_void,
                buf.len(),
            )
        };
        if n <= 0 {
            break;
        }
        out.extend_from_slice(&buf[..n as usize]);
        if (n as usize) < buf.len() {
            break;
        }
    }
    if out.is_empty() {
        None
    } else {
        Some(String::from_utf8_lossy(&out).into_owned())
    }
}

#[cfg(not(unix))]
pub fn drain_pending() -> Option<String> {
    None
}

/// True when raw TUI breaks normal terminal paste (Herdr embedded pane).
pub fn herdr_pane() -> bool {
    std::env::var("TERM_PROGRAM")
        .map(|v| v.eq_ignore_ascii_case("herdr"))
        .unwrap_or(false)
}

pub fn want_ratatui_tui() -> bool {
    match std::env::var("GPT_TUI").ok().as_deref() {
        Some("0") | Some("false") | Some("no") => return false,
        Some("force") => return true,
        Some("1") | Some("true") | Some("yes") => {}
        _ => return false,
    }
    if herdr_pane() {
        return false;
    }
    true
}