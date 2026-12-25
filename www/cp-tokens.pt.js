/* gpty — captura local. Só chatgpt.com. Não envia dados pra lugar nenhum. */
(() => {
  const OK = ['https://chatgpt.com', 'https://www.chatgpt.com'];
  if (!OK.includes(location.origin)) {
    alert('Abra https://chatgpt.com (aba do ChatGPT). Este favorito não roda em localhost.');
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
  title.textContent = 'gpty — capturar login';
  title.style.fontSize = '16px';
  const hint = document.createElement('p');
  hint.style.cssText = 'background:#2a2210;border:1px solid #ffb454;border-radius:8px;padding:10px;margin:10px 0;color:#ffe8b0';
  hint.innerHTML = '<b>AGORA:</b> vá na <b>caixa de mensagem do ChatGPT</b> (embaixo da página), digite <code>oi</code> e clique <b>Enviar</b> (Enter).<br><small>Não digite nada neste painel cinza.</small>';
  const status = document.createElement('p');
  status.textContent = 'Aguardando você enviar uma mensagem no chat…';
  const copy = document.createElement('button');
  copy.textContent = 'Copiar JSON';
  copy.title = 'Só funciona depois de enviar mensagem no chat';
  const close = document.createElement('button');
  close.textContent = 'Cancelar';
  const textarea = document.createElement('textarea');
  textarea.readOnly = true;
  textarea.setAttribute('aria-label', 'JSON capturado');
  textarea.placeholder = 'O JSON aparece aqui depois que você enviar uma mensagem no chat.';
  textarea.style.cssText = 'display:block;width:100%;height:180px;margin-top:12px;color:#fff;background:#252b35;border:1px solid #697386;border-radius:6px;padding:8px;font:12px monospace';
  const cookieLabel = document.createElement('label');
  cookieLabel.innerHTML = '<b>Recomendado:</b> F12 → Rede → clique num pedido <code>conversation</code> → cabeçalhos → copie <code>Cookie:</code> inteiro e cole abaixo (senão o terminal pode falhar).';
  cookieLabel.style.cssText = 'display:block;margin-top:12px;font-size:12px;line-height:1.4';
  const cookieInput = document.createElement('textarea');
  cookieInput.setAttribute('placeholder', 'Cole aqui o valor do header Cookie (opcional mas recomendado)');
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

  const abort = () => Promise.reject(new DOMException('Pausado para exportar tokens', 'AbortError'));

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
      status.textContent = 'Pedido estranho (sem tokens). F5 na página, clique o favorito de novo e tente outra mensagem.';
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
    status.textContent = 'Capturou! JSON abaixo. Cole Cookie se tiver, Ctrl+C ou Copiar JSON. Depois F5 no ChatGPT.';
    showJson();
    return abort();
  }

  copy.onclick = async () => {
    if (!bundle) {
      status.style.color = '#ffb454';
      status.textContent = 'Ainda não. Envie uma mensagem na CAIXA DO CHAT (rodapé), não aqui.';
      return;
    }
    showJson();
    try {
      await navigator.clipboard.writeText(textarea.value);
      status.textContent = 'Copiado! Cole na página localhost (8765) → Salvar no WSL.';
      status.style.color = '#7fd962';
    } catch {
      status.textContent = 'Não copiou automaticamente: selecione o JSON abaixo e Ctrl+C.';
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
      status.textContent = '2 min sem captura. F5, favorito de novo, envie mensagem no chat.';
    }
  }, 120000);
})();