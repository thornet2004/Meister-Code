"use strict";
// Página do acesso remoto (telemóvel). Fala só com o servidor da app, na mesma origem.
// Todo o texto que vem do servidor é posto com textContent: nunca como HTML.
(() => {
  const $ = (id) => document.getElementById(id);
  const messages = $('messages'), text = $('text'), status = $('status');
  let last = 0, busy = false, streamEl = null, state = null, approvalId = '', stopped = false, polling = false;

  async function api(path, body) {
    const options = body === undefined ? { credentials: 'same-origin' }
      : { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-MeisterCode': '1' }, body: JSON.stringify(body) };
    let response;
    try { response = await fetch(path, options); } catch (error) { throw new Error('Sem ligação ao PC.'); }
    let data = null;
    try { data = await response.json(); } catch (error) { data = null; }
    if (response.status === 401) { showPair(); throw new Error('Emparelha este dispositivo.'); }
    if (response.status === 503) { stopped = true; throw new Error('O acesso remoto foi desligado no PC.'); }
    if (!data) throw new Error('Resposta inesperada do PC.');
    if (!data.ok) throw new Error(data.error || 'Falhou.');
    return data;
  }

  const say = (message, bad) => { status.textContent = message || ''; status.classList.toggle('bad', !!bad); };
  const atBottom = () => messages.scrollHeight - messages.scrollTop - messages.clientHeight < 80;
  const toBottom = () => { messages.scrollTop = messages.scrollHeight; };

  function bubble(message) {
    const node = document.createElement('div');
    node.className = 'msg ' + (message.role === 'user' ? 'user' : 'assistant') + (message.error ? ' error' : '');
    node.textContent = message.text || '';
    // imagens da conversa (0.7.52): cópias reduzidas servidas pelo PC; o que não é imagem, ou já não existe lá, fica só anunciado
    const images = (message.images || []).filter((id) => /^[0-9a-f]{32}$/.test(id));
    let shown = images.length;
    const unseen = (message.media || []).filter((kind) => !(kind === 'image' && shown-- > 0));
    // os anexos que são imagens já se veem acima: não se repetem pelo nome
    const names = (message.files || []).filter(Boolean).filter((name) => !(images.length && message.role === 'user' && /\.(png|jpe?g|webp|gif|bmp)$/i.test(name)));
    const extras = [...unseen.map((kind) => '[' + kind + (message.role === 'user' ? ' anexado' : ' gerado') + ': vê no PC]'), ...names.map((name) => '[anexo: ' + name + ']')];
    if (extras.length) node.append(document.createTextNode((message.text ? '\n' : '') + extras.join('\n')));
    for (const id of images) {
      const link = document.createElement('a'), picture = document.createElement('img');
      link.className = 'shot';
      const address = '/api/media?id=' + id;
      link.href = address;
      link.target = '_blank';
      link.rel = 'noopener';
      picture.src = address;
      picture.alt = 'Imagem da conversa';
      picture.loading = 'lazy';
      picture.onerror = () => { link.replaceWith(document.createTextNode('\n[imagem: vê no PC]')); };
      link.append(picture);
      node.append(link);
    }
    if ((message.steps || []).length) {
      // os passos do agente ficam recolhidos atrás de um botão (0.7.53): no telemóvel o que interessa é a resposta
      const steps = document.createElement('details'), label = document.createElement('summary');
      steps.className = 'steps';
      const failed = message.steps.filter((step) => !step.ok).length;
      label.textContent = message.steps.length + (message.steps.length === 1 ? ' passo' : ' passos');
      if (failed) {
        const mark = document.createElement('span');
        mark.className = 'bad';
        mark.textContent = ' · ' + failed + (failed === 1 ? ' falhou' : ' falharam');
        label.append(mark);
      }
      steps.append(label);
      for (const step of message.steps) {
        const line = document.createElement('div');
        line.textContent = (step.ok ? '✓ ' : '✕ ') + step.title;
        if (!step.ok) line.className = 'bad';
        steps.append(line);
      }
      node.append(steps);
    }
    return node;
  }

  // Aviso quando o pedido acaba ou a app pede uma aprovação (0.7.46): vibração, som e o título do separador.
  // Tudo dentro desta página — a página é HTTP na rede de casa, por isso o browser não deixa mostrar notificações do
  // sistema, e nada disto passa por serviços de fora. Só funciona com a página aberta (com o ecrã desligado o telemóvel
  // suspende-a). O som só toca depois de um toque na página: é regra dos browsers.
  const TITLE = document.title;
  let alertOn = true, audio = null;
  try { alertOn = localStorage.getItem('aviso') !== 'off'; } catch (error) { /* sem armazenamento: fica ligado */ }
  function paintAlert() {
    $('alert').textContent = alertOn ? '🔔' : '🔕';
    $('alert').setAttribute('aria-pressed', String(alertOn));
  }
  function unlockSound() {
    try {
      const Kind = window.AudioContext || window.webkitAudioContext;
      if (!audio && Kind) audio = new Kind();
      if (audio && audio.state === 'suspended') audio.resume();
    } catch (error) { audio = null; }
  }
  function beep(tones) {
    if (!audio || audio.state !== 'running') return false;
    tones.forEach(([hertz, at]) => {
      const tone = audio.createOscillator(), volume = audio.createGain(), begin = audio.currentTime + at;
      tone.frequency.value = hertz;
      volume.gain.setValueAtTime(0.0001, begin);
      volume.gain.exponentialRampToValueAtTime(0.25, begin + 0.02);
      volume.gain.exponentialRampToValueAtTime(0.0001, begin + 0.22);
      tone.connect(volume).connect(audio.destination);
      tone.start(begin);
      tone.stop(begin + 0.25);
    });
    return true;
  }
  function alertUser(kind) {
    window.lastAlert = kind;   // para o ensaio da página
    if (!alertOn) return;
    const asks = kind === 'approval';
    try { if (navigator.vibrate) navigator.vibrate(asks ? [300, 120, 300, 120, 300] : [200, 100, 200]); } catch (error) { /* sem vibração */ }
    try { beep(asks ? [[880, 0], [880, 0.3], [880, 0.6]] : [[660, 0], [880, 0.25]]); } catch (error) { /* sem som */ }
    if (document.hidden || !document.hasFocus()) document.title = (asks ? '❓ Pede aprovação' : kind === 'failed' ? '✕ Falhou' : '✔ Acabou') + ' · ' + TITLE;
  }
  const clearAlert = () => { if (!document.hidden) document.title = TITLE; };

  // Anexos (0.7.51): fotos e ficheiros escolhidos no telemóvel seguem com a mensagem, até 4 e 12 MB no total (os limites
  // verdadeiros são os do servidor). As fotos grandes são reduzidas aqui antes de sair, para caberem e chegarem depressa.
  const MAX_FILES = 4, MAX_FILE = 8 * 1024 * 1024, MAX_TOTAL = 12 * 1024 * 1024, SHRINK_OVER = 1024 * 1024, MAX_SIDE = 2048;
  let pending = [];
  const megas = (bytes) => bytes < 1048576 ? Math.max(1, Math.round(bytes / 1024)) + ' KB' : (bytes / 1048576).toFixed(1).replace('.', ',') + ' MB';
  function paintPending() {
    const box = $('pending');
    box.replaceChildren();
    pending.forEach((file, index) => {
      const chip = document.createElement('span'), name = document.createElement('span'), drop = document.createElement('button');
      chip.className = 'chip';
      name.textContent = file.name + ' · ' + megas(file.size);
      drop.textContent = '✕';
      drop.setAttribute('aria-label', 'Tirar ' + file.name);
      drop.onclick = () => { pending.splice(index, 1); paintPending(); };
      chip.append(name, drop);
      box.append(chip);
    });
  }
  async function shrink(file) {
    if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size <= SHRINK_OVER || !window.createImageBitmap) return file;
    try {
      const picture = await createImageBitmap(file);
      const scale = Math.min(1, MAX_SIDE / Math.max(picture.width, picture.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(picture.width * scale));
      canvas.height = Math.max(1, Math.round(picture.height * scale));
      canvas.getContext('2d').drawImage(picture, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.85));
      if (!blob || blob.size >= file.size) return file;
      return new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' });
    } catch (error) { return file; }   // não deu para reduzir: segue a original
  }
  const encoded = (file) => new Promise((done, fail) => {
    const reader = new FileReader();
    reader.onload = () => done(String(reader.result).split(',', 2)[1] || '');
    reader.onerror = () => fail(new Error('Não consegui ler ' + file.name + '.'));
    reader.readAsDataURL(file);
  });
  async function addFiles(chosen) {
    const skipped = [];
    for (const original of chosen) {
      if (pending.length >= MAX_FILES) { skipped.push('no máximo ' + MAX_FILES + ' anexos por mensagem'); break; }
      const file = await shrink(original);
      const total = pending.reduce((sum, item) => sum + item.size, 0) + file.size;
      if (!file.size) skipped.push(file.name + ' está vazio');
      else if (file.size > MAX_FILE || total > MAX_TOTAL) skipped.push(file.name + ' é grande demais (' + megas(file.size) + '; até 8 MB cada e 12 MB no total)');
      else pending.push(file);
    }
    paintPending();
    say(skipped.length ? 'Ficou de fora: ' + skipped.join('; ') + '.' : '', skipped.length > 0);
  }

  function setBusy(value) {
    busy = value;
    $('attach').disabled = busy;
    $('send').classList.toggle('hidden', busy);
    $('stop').classList.toggle('hidden', !busy);
    $('context').disabled = busy;
    $('new').disabled = busy;
  }

  function renderContext() {
    const select = $('context');
    select.replaceChildren();
    const group = (label, rows, prefix, name, active) => {
      if (!rows.length) return;
      const box = document.createElement('optgroup');
      box.label = label;
      for (const row of rows) {
        const option = document.createElement('option');
        option.value = prefix + ':' + row.id;
        option.textContent = row[name] || row.id;
        option.selected = row.id === active;
        box.append(option);
      }
      select.append(box);
    };
    group('Projetos', state.projects || [], 'project', 'name', state.active_project_id);
    group('Conversas', state.conversations || [], 'conversation', 'title', state.active_project_id ? '' : state.active_conversation_id);
  }

  async function loadConversation() {
    const data = await api('/api/conversation');
    messages.replaceChildren();
    streamEl = null;
    if (!data.messages.length) { const empty = document.createElement('p'); empty.className = 'empty'; empty.textContent = 'Conversa vazia.'; messages.append(empty); }
    for (const message of data.messages) messages.append(bubble(message));
    toBottom();
  }

  function appendStream(piece) {
    const stick = atBottom();
    if (!streamEl) { streamEl = bubble({ role: 'assistant', text: '' }); messages.querySelector('.empty')?.remove(); messages.append(streamEl); }
    streamEl.textContent += piece;
    if (stick) toBottom();
  }

  function showApproval(request) {
    approvalId = request ? request.id : '';
    $('approval').classList.toggle('hidden', !request);
    if (!request) return;
    $('approval-summary').textContent = request.summary || 'Ação do agente';
    $('approval-category').textContent = { dangerous: 'perigoso', command: 'comando', write: 'escrita', instalar: 'instalar ferramenta', publicar: 'enviar para fora' }[request.category] || request.category || '';
    $('approval-detail').textContent = request.detail || '';
  }

  async function loadAll() {
    state = await api('/api/state');
    last = state.last || 0;
    renderContext();
    setBusy(!!state.busy);
    await loadConversation();
    if (state.stream) appendStream(state.stream);
    showApproval(state.approval);
    say(state.busy ? 'A responder…' : '');
  }

  async function handle(event) {
    if (event.kind === 'stream_start') { streamEl = null; say('A responder…'); }
    else if (event.kind === 'stream') appendStream(event.data || '');
    else if (event.kind === 'stream_end') { /* a mensagem completa chega com «done» */ }
    else if (event.kind === 'busy') { setBusy(true); say('A responder…'); }
    else if (event.kind === 'done') { const was = busy; setBusy(false); await loadConversation(); say(event.data ? 'Falhou: ' + event.data : '', !!event.data); if (was) alertUser(event.data ? 'failed' : 'done'); }
    else if (event.kind === 'changed') await loadAll();
    else if (event.kind === 'approval') { showApproval(event.data); if (event.data) alertUser('approval'); }
    else if (event.kind === 'approval_done') { if (event.data === approvalId) showApproval(null); }
    else if (event.kind === 'stopped') { stopped = true; say('O acesso remoto foi desligado no PC.', true); }
  }

  async function poll() {
    if (polling) return;
    polling = true;
    while (!stopped) {
      try {
        const data = await api('/api/events?after=' + last);
        if (data.reload) { await loadAll(); continue; }
        for (const event of data.events) { last = event.seq; await handle(event); }
        last = Math.max(last, data.last || 0);
      } catch (error) {
        if (!$('pair').classList.contains('hidden')) break;  // à espera do código; recomeça depois de emparelhar
        say(error.message, true);
        await new Promise((resolve) => setTimeout(resolve, 3000));
      }
    }
    polling = false;
  }

  function showPair() {
    $('pair').classList.remove('hidden');
    $('code').focus();
  }

  async function start() {
    try { await loadAll(); } catch (error) { if ($('pair').classList.contains('hidden')) say(error.message, true); return; }
    poll();
  }

  async function act(run) {
    try { await run(); } catch (error) { say(error.message, true); }
  }

  $('pair-ok').onclick = async () => {
    $('pair-error').textContent = '';
    try {
      await api('/api/pair', { code: $('code').value });
      $('pair').classList.add('hidden');
      $('code').value = '';
      await start();
    } catch (error) { $('pair-error').textContent = error.message; }
  };
  $('code').addEventListener('keydown', (event) => { if (event.key === 'Enter') $('pair-ok').click(); });
  $('send').onclick = () => act(async () => {
    const value = text.value.trim();
    if ((!value && !pending.length) || busy) return;
    const sending = pending.slice();
    $('send').disabled = true;
    try {
      if (sending.length) say('A enviar ' + sending.length + (sending.length === 1 ? ' anexo…' : ' anexos…'));
      const files = [];
      for (const file of sending) files.push({ name: file.name, mime: file.type || '', b64: await encoded(file) });
      await api('/api/chat', files.length ? { text: value, files } : { text: value });
    } finally { $('send').disabled = false; }
    pending = [];
    paintPending();
    text.value = '';
    text.style.height = '';
    messages.querySelector('.empty')?.remove();
    messages.append(bubble({ role: 'user', text: value, files: sending.map((file) => file.name) }));
    streamEl = null;
    setBusy(true);
    say('A responder…');
    toBottom();
  });
  $('attach').onclick = () => $('file').click();
  $('file').onchange = () => act(async () => { const chosen = [...$('file').files]; $('file').value = ''; await addFiles(chosen); });
  $('stop').onclick = () => act(() => api('/api/stop', {}));
  $('new').onclick = () => act(() => api('/api/new', {}));
  $('context').onchange = () => act(async () => { const [kind, ...rest] = $('context').value.split(':'); await api('/api/select', { kind, id: rest.join(':') }); });
  $('approval-allow').onclick = () => act(async () => { const id = approvalId; await api('/api/approval', { id, decision: 'allow' }); showApproval(null); });
  $('approval-deny').onclick = () => act(async () => { const id = approvalId; await api('/api/approval', { id, decision: 'deny' }); showApproval(null); });
  text.addEventListener('input', () => { text.style.height = ''; text.style.height = Math.min(text.scrollHeight, window.innerHeight * 0.4) + 'px'; });
  $('alert').onclick = () => {
    alertOn = !alertOn;
    try { localStorage.setItem('aviso', alertOn ? 'on' : 'off'); } catch (error) { /* fica só nesta visita */ }
    paintAlert();
    say(alertOn ? 'Aviso ligado: vibra e toca quando o pedido acabar, com esta página aberta.' : 'Aviso desligado.');
    if (alertOn) { unlockSound(); beep([[880, 0]]); }
  };
  paintAlert();
  document.addEventListener('pointerdown', unlockSound, { passive: true });
  window.addEventListener('focus', clearAlert);
  document.addEventListener('visibilitychange', clearAlert);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !stopped && $('pair').classList.contains('hidden')) start(); });
  start();
})();
