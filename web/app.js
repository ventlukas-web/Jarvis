// Oberfläche: WebSocket zum Agenten, Spracherkennung (Wake-Wort „Toast“), Sprachausgabe.
(() => {
  const $ = id => document.getElementById(id);
  const log = $('log'), input = $('input'), statusEl = $('status'), interimEl = $('interim');

  // ---------------- Einstellungen (localStorage kann fehlen → try/catch)
  const store = {
    get(k, d) { try { const v = localStorage.getItem('jarvis.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem('jarvis.' + k, JSON.stringify(v)); } catch {} },
  };
  const settings = {
    voice: store.get('voice', ''), rate: store.get('rate', 1.05),
    speak: store.get('speak', true), wake: store.get('wake', true), mic: store.get('mic', true),
  };

  // ---------------- Zustand / Anzeige
  const LABEL = { idle: 'SAG „TOAST“', listening: 'ICH HÖRE', thinking: 'DENKE NACH', working: 'ARBEITE', speaking: 'SPRECHE' };
  let serverState = 'idle';
  let info = {}, switching = false;
  let live = null, liveText = '';
  function setState(s) {
    document.body.dataset.state = s;
    document.body.className = s;
    statusEl.textContent = (s === 'idle' && !settings.wake) ? 'ICH HÖRE' : LABEL[s] || s.toUpperCase();
  }
  setState('idle');

  function esc(t) { return t.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
  function linkify(t) { return esc(t).replace(/(https?:\/\/[^\s<]+|file:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>'); }
  function add(kind, text) {
    const d = document.createElement('div');
    d.className = 'msg ' + kind;
    d.innerHTML = linkify(text);
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }

  // ---------------- WebSocket
  let ws, retry = 0;
  function connect() {
    ws = new WebSocket(`ws://${location.host}/ws`);
    ws.onopen = () => { retry = 0; serverState = 'idle'; setState('idle'); };
    ws.onclose = () => { setTimeout(connect, Math.min(5000, 500 * ++retry)); $('meta').textContent = 'getrennt – verbinde neu …'; serverState = 'idle'; };
    ws.onmessage = ev => handle(JSON.parse(ev.data));
  }
  const send = obj => ws && ws.readyState === 1 && ws.send(JSON.stringify(obj));

  function handle(m) {
    switch (m.type) {
      case 'hello': {
        info = m;
        const where = m.provider === 'ollama' ? 'lokal' : 'Claude';
        $('meta').textContent = `v${m.version} · ${m.model} (${where})`;
        fillModels();
        if (m.provider === 'ollama' && !m.ollama_running)
          add('error', 'Ollama läuft nicht oder hat kein Modell. Starte die Ollama-App und lade ein Modell (z. B. ollama run gemma4:12b).');
        else if (m.provider === 'claude' && !m.has_key)
          add('error', 'Kein Claude API-Key in .env – oder stell im Zahnrad auf „Lokal (Ollama)“ um.');
        else if (!log.children.length || switching) add('jarvis', `Bereit, ${m.user}. Ich laufe mit ${m.model}.`);
        switching = false;
        break;
      }
      case 'status':
        serverState = m.state;
        if (!speaking) setState(m.state);
        break;
      case 'tool': add('tool', m.text); break;
      case 'delta':
        if (!live) { live = add('jarvis', ''); liveText = ''; }
        liveText += m.text;
        live.innerHTML = linkify(liveText);
        log.scrollTop = log.scrollHeight;
        break;
      case 'speak_chunk':
        sayQueued(m.text);
        break;
      case 'assistant':
        if (m.streamed && live) {
          live.innerHTML = linkify(m.text);
          live = null;
          if (m.speak) say(m.text);
          break;
        }
        live = null;
        if (m.speak) { add('jarvis', m.text); say(m.text); }
        else if (!m.streamed) add('jarvis partial', m.text);
        break;
      case 'error': add('error', m.text); break;
      case 'confirm': showConfirm(m); break;
      case 'queued': renderQueue(m.items); break;
      case 'queue': renderQueue(m.items); break;
      case 'dequeued': add('user', m.text); renderQueue(m.items); break;
      case 'stats': updateHud(m.data); break;
    }
  }

  // Warteschlange: während Jarvis arbeitet geschriebene Nachrichten
  function renderQueue(items) {
    const box = $('queue');
    box.innerHTML = '';
    (items || []).forEach((t, i) => {
      const chip = document.createElement('div');
      chip.className = 'qchip';
      const span = document.createElement('span');
      span.textContent = t;
      const x = document.createElement('button');
      x.textContent = '✕'; x.title = 'Aus der Warteschlange entfernen';
      x.onclick = () => send({ type: 'unqueue', index: i });
      chip.append(span, x);
      box.appendChild(chip);
    });
    box.style.display = (items && items.length) ? 'flex' : 'none';
  }

  // ---- Command-Center HUD ----
  const hist = { cpu: [], ram: [], gpu: [], net: [] };
  const HN = 48;
  function drawSpark(canvas, data, max) {
    const dpr = devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w) return;
    canvas.width = w * dpr; canvas.height = h * dpr;
    const g = canvas.getContext('2d'); g.scale(dpr, dpr);
    g.clearRect(0, 0, w, h);
    if (data.length < 2) return;
    const cs = getComputedStyle(document.documentElement);
    const a1 = cs.getPropertyValue('--accent').trim() || '#b57bff';
    const a2 = cs.getPropertyValue('--accent2').trim() || '#ff6bd6';
    const grad = g.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, a1); grad.addColorStop(1, a2);
    g.beginPath();
    data.forEach((v, i) => {
      const x = i / (HN - 1) * w, y = h - Math.min(1, v / max) * (h - 2) - 1;
      i ? g.lineTo(x, y) : g.moveTo(x, y);
    });
    g.strokeStyle = grad; g.lineWidth = 1.8; g.lineJoin = 'round'; g.stroke();
    g.lineTo(w, h); g.lineTo(0, h); g.closePath();
    g.globalAlpha = .12; g.fillStyle = a1; g.fill(); g.globalAlpha = 1;
  }
  function push(key, v) { const a = hist[key]; a.push(v); if (a.length > HN) a.shift(); }
  function set(key, label) {
    const el = document.querySelector(`.gauge[data-k="${key}"]`);
    if (el) el.querySelector('.gv').textContent = label;
  }
  function updateHud(d) {
    if (d.cpu != null) { push('cpu', d.cpu); set('cpu', Math.round(d.cpu) + '%'); drawSpark(document.querySelector('.gauge[data-k="cpu"] .spark'), hist.cpu, 100); }
    if (d.ram != null) { push('ram', d.ram); set('ram', `${d.ram_used}/${d.ram_total} GB`); drawSpark(document.querySelector('.gauge[data-k="ram"] .spark'), hist.ram, 100); }
    const gEl = document.querySelector('.gauge[data-k="gpu"]');
    if (d.gpu != null) { push('gpu', d.gpu); set('gpu', Math.round(d.gpu) + '%' + (d.gpu_temp ? ' · ' + Math.round(d.gpu_temp) + '°' : '')); drawSpark(gEl.querySelector('.spark'), hist.gpu, 100); gEl.style.display = ''; }
    else if (gEl && !hist.gpu.length) gEl.style.display = 'none';
    if (d.net_down != null) { push('net', d.net_down); set('net', d.net_down.toFixed(1) + ' MB/s'); drawSpark(document.querySelector('.gauge[data-k="net"] .spark'), hist.net, Math.max(1, ...hist.net)); }
  }

  document.querySelectorAll('.qa').forEach(b => b.onclick = () => userSays(b.dataset.p));

  // ---- Anhänge: Datei/Foto hochladen ----
  let pending = [];  // {path,name,is_image,url}
  function renderAttach() {
    const box = $('attachments');
    box.innerHTML = '';
    pending.forEach((a, i) => {
      const chip = document.createElement('div');
      chip.className = 'achip' + (a.uploading ? ' up' : '');
      if (a.is_image && a.url) { const im = document.createElement('img'); im.src = a.url; chip.appendChild(im); }
      const s = document.createElement('span'); s.textContent = a.name; chip.appendChild(s);
      if (!a.uploading) { const x = document.createElement('button'); x.textContent = '✕'; x.onclick = () => { pending.splice(i, 1); renderAttach(); }; chip.appendChild(x); }
      box.appendChild(chip);
    });
    box.style.display = pending.length ? 'flex' : 'none';
  }
  async function uploadFiles(files) {
    for (const f of files) {
      const entry = { name: f.name, uploading: true, is_image: f.type.startsWith('image/'), url: f.type.startsWith('image/') ? URL.createObjectURL(f) : null };
      pending.push(entry); renderAttach();
      try {
        let d;
        const fd = new FormData(); fd.append('file', f);
        const r = await fetch('/upload', { method: 'POST', body: fd });
        if (r.ok) { d = await r.json(); }
        else {
          // Fallback ohne python-multipart: als Base64 schicken
          const data_b64 = await new Promise(res => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(f); });
          const r2 = await fetch('/upload_b64', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: f.name, data_b64 }) });
          d = await r2.json();
        }
        entry.path = d.path; entry.name = d.name; entry.is_image = d.is_image; entry.uploading = false;
      } catch (e) { entry.name += ' (Fehler)'; entry.uploading = false; }
      renderAttach();
    }
  }
  $('attachBtn').onclick = () => $('fileInput').click();
  $('fileInput').onchange = e => { uploadFiles([...e.target.files]); e.target.value = ''; };
  // Drag & Drop auf die Seitenleiste
  const panel = document.getElementById('panel');
  ['dragenter', 'dragover'].forEach(ev => panel.addEventListener(ev, e => { e.preventDefault(); panel.classList.add('dragging'); }));
  ['dragleave', 'drop'].forEach(ev => panel.addEventListener(ev, e => { e.preventDefault(); if (ev === 'drop' || e.target === panel) panel.classList.remove('dragging'); }));
  panel.addEventListener('drop', e => { if (e.dataTransfer.files.length) uploadFiles([...e.dataTransfer.files]); });
  // Bild aus der Zwischenablage einfügen
  addEventListener('paste', e => {
    const imgs = [...(e.clipboardData?.items || [])].filter(it => it.type.startsWith('image/')).map(it => it.getAsFile()).filter(Boolean);
    if (imgs.length) uploadFiles(imgs);
  });

  function userSays(text) {
    text = (text || '').trim();
    const ready = pending.filter(a => !a.uploading && a.path);
    if (!text && !ready.length) return;
    const attachments = ready.map(a => ({ path: a.path, name: a.name, is_image: a.is_image }));
    pending = []; renderAttach();
    // Nicht verbunden? Text zeigen und Bescheid geben, statt ihn verschwinden zu lassen.
    if (!ws || ws.readyState !== 1) {
      add('user', text);
      add('error', 'Nicht mit Jarvis verbunden. Läuft das schwarze Fenster (start.bat)?');
      return;
    }
    // Arbeitet Jarvis noch? Dann nur anstellen (Blase kommt, wenn er startet).
    if (serverState !== 'idle') {
      send({ type: 'user', text: text || '(Anhang)', attachments });
      return;
    }
    stopSpeaking();
    add('user', text + (attachments.length ? (text ? ' ' : '') + '📎 ' + attachments.map(a => a.name).join(', ') : ''));
    send({ type: 'user', text: text || 'Schau dir den Anhang an.', attachments });
  }

  $('bar').addEventListener('submit', e => { e.preventDefault(); userSays(input.value); input.value = ''; });
  function hardStop() {
    stopSpeaking(); send({ type: 'stop' });
    serverState = 'idle'; setState('idle');   // UI sofort entsperren, nicht auf Server warten
    renderQueue([]);
  }
  $('stopBtn').onclick = hardStop;

  // ---------------- Bestätigungs-Dialog
  let confirmId = null;
  function showConfirm(m) {
    confirmId = m.id;
    $('mTitle').textContent = m.title;
    $('mDetail').textContent = m.detail;
    $('modal').hidden = false;
    say(m.title === 'Toast fragt' ? m.detail : m.title, true);
  }
  function answer(ok) {
    if (!confirmId) return;
    send({ type: 'confirm_reply', id: confirmId, ok });
    confirmId = null;
    $('modal').hidden = true;
  }
  $('mYes').onclick = () => answer(true);
  $('mNo').onclick = () => answer(false);

  // ---------------- Sprachausgabe
  let speaking = false, voices = [];
  function loadVoices() {
    voices = speechSynthesis.getVoices().filter(v => v.lang.toLowerCase().startsWith('de'));
    const sel = $('voiceSel');
    sel.innerHTML = '';
    for (const v of voices) {
      const o = document.createElement('option');
      o.value = v.name; o.textContent = `${v.name} (${v.lang})`;
      sel.appendChild(o);
    }
    if (!settings.voice) {
      const pref = voices.find(v => /Conrad|Stefan|Markus|Yannick|Killian|Jonas|Florian/i.test(v.name))
        || voices.find(v => /Google/i.test(v.name)) || voices[0];
      if (pref) settings.voice = pref.name;
    }
    sel.value = settings.voice;
  }
  if ('speechSynthesis' in window) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }

  function say(text, force = false) {
    if ((!settings.speak && !force) || !('speechSynthesis' in window) || !text.trim()) return;
    speechSynthesis.cancel();
    // Chrome bricht lange Texte ab → in Sätze teilen
    const clean = text.replace(/https?:\/\/\S+|file:\/\/\S+/g, 'der Link').replace(/[*#_`>]/g, '');
    const parts = clean.match(/[^.!?\n]+[.!?]?/g) || [clean];
    const voice = voices.find(v => v.name === settings.voice);
    parts.forEach((p, i) => {
      if (!p.trim()) return;
      const u = new SpeechSynthesisUtterance(p.trim());
      u.lang = 'de-DE'; u.rate = settings.rate;
      if (voice) u.voice = voice;
      u.onstart = () => { speaking = true; setState('speaking'); };
      u.onboundary = () => { window.jarvisPulse = 1; };
      if (i === parts.length - 1) u.onend = u.onerror = () => { setTimeout(() => { speaking = false; setState(serverState); }, 400); };
      speechSynthesis.speak(u);
    });
  }
  // Satzweise vorlesen, ohne laufende Sätze abzubrechen (für Streaming)
  function sayQueued(text) {
    if (!settings.speak || !('speechSynthesis' in window) || !text.trim()) return;
    const clean = text.replace(/https?:\/\/\S+|file:\/\/\S+/g, 'der Link').replace(/[*#_`>]/g, '');
    const u = new SpeechSynthesisUtterance(clean.trim());
    const voice = voices.find(v => v.name === settings.voice);
    u.lang = 'de-DE'; u.rate = settings.rate;
    if (voice) u.voice = voice;
    u.onstart = () => { speaking = true; setState('speaking'); };
    u.onboundary = () => { window.jarvisPulse = 1; };
    u.onend = u.onerror = () => {
      setTimeout(() => { if (!speechSynthesis.speaking && !speechSynthesis.pending) { speaking = false; setState(serverState); } }, 400);
    };
    speechSynthesis.speak(u);
  }

  function stopSpeaking() {
    if ('speechSynthesis' in window) speechSynthesis.cancel();
    speaking = false;
    setState(serverState);
  }

  // ---------------- Spracherkennung
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const WAKE = /\b(toast|toasty|toasti|tost|jarvis|javis|jarwis|jervis)\b[,.!?\s]*/i;
  let rec = null, micOn = false, awakeUntil = 0;

  function micUI() { $('micBtn').classList.toggle('on', micOn); }

  function startMic() {
    if (!SR) {
      add('error', 'Spracherkennung geht nur in Chrome oder Edge. Tippen funktioniert überall.');
      return;
    }
    rec = new SR();
    rec.lang = 'de-DE';
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = e => {
      let interim = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) onHeard(r[0].transcript);
        else interim += r[0].transcript;
      }
      interimEl.textContent = interim;
      if (interim && WAKE.test(interim) && !speaking) setState('listening');
    };
    rec.onerror = e => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        add('error', 'Mikrofon blockiert – erlaube es oben in der Adressleiste.');
        micOn = false; micUI();
      }
    };
    rec.onend = () => { if (micOn) setTimeout(() => { try { rec.start(); } catch {} }, 250); };
    try { rec.start(); micOn = true; } catch {}
    micUI();
  }
  function stopMic() { micOn = false; try { rec && rec.abort(); } catch {} micUI(); interimEl.textContent = ''; }

  function onHeard(raw) {
    interimEl.textContent = '';
    const text = raw.trim();
    if (!text) return;
    const low = text.toLowerCase();

    // Während Jarvis spricht: nur „Stopp“ zählt (sonst hört er sich selbst)
    if (speaking) {
      if (/\b(stopp?|halt|ruhe|still)\b/.test(low)) stopSpeaking();
      return;
    }
    if (/^(jarvis[,\s]*)?(stopp?|abbrechen|halt)[.!]?$/i.test(text)) {
      hardStop(); add('tool', 'Stopp'); return;
    }
    if (!settings.wake) { userSays(text); return; }

    if (Date.now() < awakeUntil) { awakeUntil = 0; userSays(text); return; }
    const m = text.match(WAKE);
    if (!m) { if (serverState === 'idle') setState('idle'); return; }
    const rest = text.slice(m.index + m[0].length).trim();
    if (rest.length > 2) userSays(rest);
    else { awakeUntil = Date.now() + 8000; setState('listening'); beep(); }
  }

  function beep() {
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)();
      const o = ac.createOscillator(), g = ac.createGain();
      o.frequency.value = 880; g.gain.value = 0.06;
      o.connect(g); g.connect(ac.destination);
      o.start(); g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + 0.25); o.stop(ac.currentTime + 0.26);
    } catch {}
  }

  $('micBtn').onclick = () => { micOn ? stopMic() : startMic(); settings.mic = micOn; store.set('mic', micOn); };

  // ---------------- Einstellungs-Dialog
  function fillModels() {
    const sel = $('modelSel');
    sel.innerHTML = '';
    for (const name of (info.ollama_models || [])) {
      const o = document.createElement('option');
      o.value = o.textContent = name;
      sel.appendChild(o);
    }
    if (info.provider === 'ollama') sel.value = info.model;
    $('providerSel').value = info.provider || 'ollama';
    $('modelRow').style.display = $('providerSel').value === 'ollama' ? '' : 'none';
  }
  $('providerSel').onchange = () => { $('modelRow').style.display = $('providerSel').value === 'ollama' ? '' : 'none'; };

  $('settingsBtn').onclick = () => {
    $('rateIn').value = settings.rate; $('speakIn').checked = settings.speak; $('wakeIn').checked = settings.wake;
    $('confirmIn').checked = info.confirm !== false;
    $('settings').hidden = false;
  };
  $('closeSettings').onclick = () => {
    settings.voice = $('voiceSel').value; settings.rate = +$('rateIn').value;
    settings.speak = $('speakIn').checked; settings.wake = $('wakeIn').checked;
    for (const k of ['voice', 'rate', 'speak', 'wake']) store.set(k, settings[k]);
    $('settings').hidden = true; setState(serverState);
    const confirm = $('confirmIn').checked;
    if (confirm !== (info.confirm !== false)) { info.confirm = confirm; send({ type: 'set_confirm', confirm }); }
    const p = $('providerSel').value, mdl = $('modelSel').value;
    if (p !== info.provider || (p === 'ollama' && mdl && mdl !== info.model)) {
      switching = true;
      send({ type: 'set_provider', provider: p, ollama_model: mdl });
    }
  };
  $('resetBtn').onclick = () => { send({ type: 'reset' }); log.innerHTML = ''; $('settings').hidden = true; };

  document.addEventListener('keydown', e => {
    if (!$('modal').hidden) { if (e.key === 'Enter') answer(true); if (e.key === 'Escape') answer(false); }
    else if (e.key === 'Escape') { hardStop(); }
  });

  // ---- Akzentfarbe ----
  function applyAccent(a, b) {
    document.documentElement.style.setProperty('--accent', a);
    document.documentElement.style.setProperty('--accent2', b || a);
    document.documentElement.style.setProperty('--warn', b || a);
    store.set('accentA', a); store.set('accentB', b || a);
    if ($('customColor')) $('customColor').value = a;
    try { dispatchEvent(new Event('jarvis-accent')); } catch (e) {}
  }
  document.querySelectorAll('.sw').forEach(s => s.onclick = () => applyAccent(s.dataset.a, s.dataset.b));
  if ($('customColor')) $('customColor').oninput = e => applyAccent(e.target.value, e.target.value);
  const savedA = store.get('accentA', ''); if (savedA) applyAccent(savedA, store.get('accentB', savedA));

  connect();
  if (settings.mic) startMic();
})();
