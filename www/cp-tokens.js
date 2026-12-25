/* gpty — local capture. chatgpt.com only. Does not send data anywhere. */
(() => {
  const OK = ['https://chatgpt.com', 'https://www.chatgpt.com'];
  if (!OK.includes(location.origin)) {
    alert('Open https://chatgpt.com (ChatGPT tab). This bookmarklet does not run on localhost.');
    return;
  }
  const key = '__chatgptTokenBundleCapture';
  if (window[key]) {
    window[key].focus();
    return;
  }
  const CAPTURE = new Set(['/backend-api/f/conversation', '/backend-api/conversation']);
  const original = window.fetch;
  const panel = document.createElement('div');
  panel.style.cssText = 'position:fixed;right:16px;top:16px;z-index:2147483647;background:#15181e;color:#fff;padding:18px;border:2px solid #59c2ff;border-radius:12px;max-width:440px;font:14px/1.5 system-ui;box-shadow:0 8px 40px #000a';
  const title = document.createElement('strong');
  title.textContent = 'gpty — capture login';
  title.style.fontSize = '16px';
  const hint = document.createElement('p');
  hint.style.cssText = 'background:#2a2210;border:1px solid #ffb454;border-radius:8px;padding:10px;margin:10px 0;color:#ffe8b0';
  hint.innerHTML = '<b>NOW:</b> go to the <b>ChatGPT message box</b> (bottom of the page), type <code>hi</code> and click <b>Send</b> (Enter).<br><small>Do not type in this gray panel.</small>';
  const status = document.createElement('p');
  status.textContent = 'Waiting for you to send a chat message…';
  const copy = document.createElement('button');
  copy.textContent = 'Copy JSON';
  copy.title = 'Works only after you send a chat message';
  const close = document.createElement('button');
  close.textContent = 'Cancel';
  const textarea = document.createElement('textarea');
  textarea.readOnly = true;
  textarea.setAttribute('aria-label', 'Captured JSON');
  textarea.placeholder = 'JSON appears here after you send a chat message.';
  textarea.style.cssText = 'display:block;width:100%;height:180px;margin-top:12px;color:#fff;background:#252b35;border:1px solid #697386;border-radius:6px;padding:8px;font:12px monospace';
  const cookieLabel = document.createElement('label');
  cookieLabel.innerHTML = '<b>Recommended:</b> F12 → Network → open a <code>conversation</code> request → Headers → copy the full <code>Cookie:</code> value below (terminal may fail without it).';
  cookieLabel.style.cssText = 'display:block;margin-top:12px;font-size:12px;line-height:1.4';
  const cookieInput = document.createElement('textarea');
  cookieInput.setAttribute('placeholder', 'Paste the Cookie header value here (optional but recommended)');
  cookieInput.style.cssText = 'display:block;width:100%;height:56px;margin-top:6px;color:#fff;background:#252b35;border:1px solid #697386;border-radius:6px;padding:6px;font:11px monospace';
  for (const button of [copy, close]) {
    button.style.cssText = 'padding:10px 14px;margin:8px 8px 0 0;border:1px solid #697386;border-radius:6px;color:white;background:#303846;cursor:pointer;font-weight:600';
  }
  panel.append(title, hint, status, copy, close, cookieLabel, cookieInput, textarea);
  document.documentElement.append(panel);

  let bundle = null;

  function buildExport() {
    const fullCookie = (cookieInput.value || '').trim().replace(/^cookie:\s*/i, '');
    const exported = fullCookie
      ? { ...bundle, cookie: fullCookie, cookie_scope: 'user-supplied-header' }
      : bundle;
    return JSON.stringify(exported, null, 2);
  }

  function showJson() {
    const json = buildExport();
    textarea.value = json;
    textarea.focus();
    textarea.select();
  }

  const stop = () => {
    clearTimeout(timer);
    if (window.fetch === intercept) window.fetch = original;
    if (window[key]?.panel === panel) delete window[key];
    panel.remove();
  };

  const abort = () => Promise.reject(new DOMException('Paused to export tokens', 'AbortError'));

  function intercept(input, init) {
    let url;
    try {
      url = new URL(typeof input === 'string' || input instanceof URL ? input : input.url, location.href);
    } catch {
      return original.apply(this, arguments);
    }
    const method = String(init?.method ?? input?.method ?? 'GET').toUpperCase();
    if (url.origin !== location.origin || !CAPTURE.has(url.pathname) || method !== 'POST') {
      return original.apply(this, arguments);
    }
    if (bundle) return abort();
    const headers = new Headers(init?.headers ?? input?.headers);
    const chatreq = headers.get('OpenAI-Sentinel-Chat-Requirements-Token');
    const turnstile = headers.get('OpenAI-Sentinel-Turnstile-Token');
    const proof = headers.get('OpenAI-Sentinel-Proof-Token');
    const auth = headers.get('Authorization');
    if (!chatreq || !turnstile || !proof || !auth) {
      status.textContent = 'Unexpected request (missing tokens). Reload, run the bookmarklet again, and send another message.';
      status.style.color = '#f07178';
      return abort();
    }
    let cookie = '';
    try { cookie = document.cookie; } catch {}
    bundle = {
      issued_at: Date.now() / 1000,
      chatreq, turnstile, proof, auth, cookie,
      cookie_scope: 'javascript-visible; HttpOnly cookies omitted',
      headers: {}
    };
    for (const [field, header] of Object.entries({
      device: 'OAI-Device-Id', session: 'OAI-Session-Id',
      version: 'OAI-Client-Version', build: 'OAI-Client-Build-Number',
      lang: 'OAI-Language', echo: 'OAI-Echo-Logs', telemetry: 'OAI-Telemetry',
      genui: 'oai-genui-client-actions', account: 'chatgpt-account-id'
    })) {
      if (headers.has(header)) bundle[field] = headers.get(header);
    }
    for (const name of ['X-OAI-IS-Pending-Updates', 'X-OAI-IS-Client-Observation']) {
      if (headers.has(name)) bundle.headers[name] = headers.get(name);
    }
    clearTimeout(timer);
    copy.style.background = '#59c2ff';
    copy.style.color = '#0b0e14';
    status.style.color = '#7fd962';
    status.textContent = 'Captured! JSON below. Paste Cookie if you have it, then Copy JSON. Reload ChatGPT when done.';
    showJson();
    return abort();
  }

  copy.onclick = async () => {
    if (!bundle) {
      status.style.color = '#ffb454';
      status.textContent = 'Not yet. Send a message in the CHAT BOX (footer), not here.';
      return;
    }
    showJson();
    try {
      await navigator.clipboard.writeText(textarea.value);
      status.textContent = 'Copied! Paste on localhost (8765) → Save.';
      status.style.color = '#7fd962';
    } catch {
      status.textContent = 'Auto-copy failed: select the JSON below and Ctrl+C.';
      status.style.color = '#ffb454';
    }
  };

  cookieInput.addEventListener('input', () => {
    if (bundle) showJson();
  });

  close.onclick = stop;
  window[key] = { panel, focus: () => { panel.scrollIntoView(); copy.focus(); } };
  window.fetch = intercept;
  const timer = setTimeout(() => {
    if (!bundle) {
      status.style.color = '#f07178';
      status.textContent = '2 minutes with no capture. Reload, run bookmarklet again, send a chat message.';
    }
  }, 120000);
})();