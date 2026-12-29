"use strict";
// Painel «Atualizar ferramentas»: instala as ferramentas do tools_manifest.json, uma a uma, pela ponte.
// Tudo dentro de uma função: não acrescenta nomes globais.
(() => {
  const modal = document.querySelector('#tool-updates-modal');
  if (!modal) return;
  const $id = (id) => document.querySelector('#' + id);
  const list = $id('tool-updates-list');
  const selected = new Set();
  let data = { tools: [], groups: {}, job: { state: 'idle', results: [] }, root: '', free_bytes: 0 };
  let timer = null;
  let upstream = {};       // o que o GitHub disse de cada ferramenta (só depois de «Procurar atualizações»)
  let upstreamNote = '';
  let checking = false;
  const LABELS = { installed: 'Instalada', missing: 'Por instalar', partial: 'Incompleta', outdated: 'Atualização disponível', pending: 'Não automática' };
  const RESULT = { installed: 'instalada agora', already: 'já estava instalada', failed: 'falhou', cancelled: 'cancelada', pending: 'não automática' };

  const node = (tag, text, className) => { const n = document.createElement(tag); if (text) n.textContent = text; if (className) n.className = className; return n; };
  const megabytes = (bytes) => bytes >= 1048576 ? Math.round(bytes / 1048576) + ' MB' : bytes > 0 ? '< 1 MB' : 'tamanho não indicado';
  const running = () => data.job.state === 'running';
  const selectable = (tool) => tool.automatic && tool.status !== 'installed';

  async function checked(method, ...args) {
    const result = await call(method, ...args);
    if (!result.ok) throw new Error(result.error);
    return result;
  }

  // Campo para o token do GitHub (ferramentas privadas do grupo P). O token guarda-se no config.json
  // pela ponte; nunca é devolvido ao frontend — aqui só se sabe se está ou não definido.
  function tokenField() {
    const wrap = node('div', '', 'tool-token');
    wrap.append(node('p', data.github_token_set
      ? 'Token do GitHub: definido. Escreve um novo e guarda para o substituir.'
      : 'Precisa do teu token do GitHub (só de leitura, com acesso a este repositório privado) para descarregar.', 'hint'));
    const row = node('div', '', 'tool-token-row');
    const input = document.createElement('input');
    input.type = 'password';
    input.autocomplete = 'off';
    input.spellcheck = false;
    input.placeholder = data.github_token_set ? '•••••••• (definido) — novo token para substituir' : 'cola aqui o token do GitHub';
    const save = node('button', 'Guardar token', 'tool-token-save');
    save.onclick = guard(async () => {
      const value = input.value.trim();
      if (!value) { showError('Escreve o token antes de guardar.'); return; }
      await checked('set_github_token', value);
      input.value = '';
      setStatusMessage('Token do GitHub guardado.');
      await refresh();
    });
    row.append(input, save);
    wrap.append(row);
    return wrap;
  }

  function render() {
    const tools = data.tools || [];
    const results = Object.fromEntries((data.job.results || []).map((row) => [row.key, row]));
    for (const key of [...selected]) if (!tools.some((tool) => tool.key === key && selectable(tool))) selected.delete(key);
    list.replaceChildren();
    for (const [letter, title] of Object.entries(data.groups || {})) {
      const rows = tools.filter((tool) => tool.group === letter);
      if (!rows.length) continue;
      list.append(node('h4', title));
      for (const tool of rows) {
        const card = node('article', '', 'mcp-card tool-update ' + tool.status);
        card.dataset.toolKey = tool.key;
        const head = node('label', '', 'tools-card-head');
        const box = document.createElement('input');
        box.type = 'checkbox';
        box.checked = selected.has(tool.key);
        box.disabled = running() || !selectable(tool);
        box.onchange = () => { if (box.checked) selected.add(tool.key); else selected.delete(tool.key); summary(); };
        const title = node('span', '', 'tool-update-title');
        title.append(box, node('strong', tool.name + (tool.version ? ' · ' + tool.version : '')));
        head.append(title, node('span', LABELS[tool.status] || tool.status, 'badge ' + (tool.status === 'installed' ? 'tools-ready' : 'tools-pending')));
        card.append(head);
        if (tool.description) card.append(node('p', tool.description, 'tool-update-description'));
        if (tool.status === 'outdated') card.append(node('p', 'Já tens esta ferramenta, mas há uma versão mais recente. Instalar atualiza-a.', 'hint'));
        upstreamLine(card, tool);
        if (tool.status !== 'installed' && tool.automatic) card.append(node('p', 'Download: ' + megabytes(tool.download_bytes) + (tool.installed_mb ? ' · instalada ocupa cerca de ' + tool.installed_mb + ' MB' : ''), 'hint'));
        if (!tool.automatic && tool.pending) card.append(node('p', 'Ainda não se instala sozinha: ' + tool.pending + '.', 'hint'));
        if (tool.requires && tool.requires.length) card.append(node('p', 'Depende de: ' + tool.requires.join(', '), 'hint'));
        if (tool.integrated === false) card.append(node('p', 'Só é descarregada: a app ainda não a usa.', 'hint'));
        if (tool.license) card.append(node('p', 'Licença: ' + tool.license, 'hint'));
        if (tool.note) card.append(node('p', tool.note, 'hint'));
        if (tool.group === 'P') card.append(tokenField());
        const result = results[tool.key];
        if (result) card.append(node('p', (RESULT[result.status] || result.status) + ' — ' + result.message, 'notice ' + (result.status === 'failed' ? 'warn' : 'tool-update-result')));
        if (data.job.current === tool.key) card.classList.add('current');
        list.append(card);
      }
    }
    summary();
  }

  // Linha «no GitHub»: versão nova encontrada, preparar a atualização ou voltar à versão do catálogo.
  function upstreamLine(card, tool) {
    const busy = running();
    const seen = upstream[tool.key];
    // já está na versão que a origem tem (preparada por aqui): não é novidade outra vez
    if (tool.updated_to && !(seen && seen.estado === 'nova' && seen.nova !== tool.updated_to)) {
      const applied = tool.status === 'installed';
      const row = node('p', (applied ? 'Atualizada a partir da origem: ' : 'Atualização preparada a partir da origem: ') + (tool.updated_from || 'versão do catálogo') + ' → ' + tool.updated_to +
        (applied ? '. ' : '. Falta instalar. '), 'hint tool-upstream');
      const undo = node('button', 'Voltar à versão do catálogo', 'btn ghost small');
      undo.disabled = busy;
      undo.onclick = async () => { await act(() => checked('discard_tool_update', tool.key)); };
      row.append(undo);
      card.append(row);
      return;
    }
    if (!seen) return;
    if (seen.estado === 'atual') { card.append(node('p', 'Origem: está na versão mais recente (' + seen.atual + ').', 'hint tool-upstream')); return; }
    if (seen.estado === 'erro') { card.append(node('p', 'Origem: não consegui verificar — ' + seen.motivo, 'hint tool-upstream')); return; }
    if (seen.estado !== 'nova') return;
    const picks = seen.escolher || [];
    const row = node('p', 'Versão nova na origem: ' + seen.nova + ' (' + (tool.updated_to ? 'tens: ' + tool.updated_to : 'catálogo: ' + seen.atual) + '). ', (seen.pode || picks.length ? 'notice' : 'hint') + ' tool-upstream');
    if (seen.pode || picks.length) {
      // o nome do ficheiro mudou: escolhe-se à mão qual é o da versão nova
      const chosen = {};
      for (const pick of picks) {
        const select = document.createElement('select');
        select.className = 'tool-upstream-pick';
        select.setAttribute('aria-label', 'Ficheiro da versão nova que substitui ' + pick.ficheiro);
        for (const name of pick.opcoes) { const option = document.createElement('option'); option.value = name; option.textContent = name; select.append(option); }
        chosen[pick.passo] = select;
        row.append(node('span', 'O ficheiro ' + pick.ficheiro + ' mudou de nome; o novo é: '), select, ' ');
      }
      const go = node('button', picks.length ? 'Preparar com este ficheiro' : 'Preparar atualização', 'btn ghost small');
      go.disabled = busy;
      go.onclick = () => {
        if (!runsAccepted([seen])) return;
        prepare([tool.key], picks.length ? {[tool.key]: Object.fromEntries(Object.entries(chosen).map(([step, select]) => [step, select.value]))} : null);
      };
      row.append(go);
      if ((seen.corre || []).length) row.append(node('span', ' Corre programas sobre o código novo: ' + seen.corre.join(', ') + '.'));
    } else row.append(node('span', 'Não se atualiza por aqui: ' + seen.motivo + '.'));
    card.append(row);
  }

  // Atualizações cuja instalação corre programas (npm, pip, instaladores) sobre código que ninguém reviu: pede-se confirmação.
  function runsAccepted(rows) {
    const risky = rows.filter((row) => (row.corre || []).length);
    if (!risky.length) return true;
    return window.confirm('A instalação destas atualizações corre programas sobre código novo que não foi revisto:\n\n' +
      risky.map((row) => row.name + ' — ' + row.corre.join(', ')).join('\n') +
      '\n\nSe a instalação falhar, usa «Voltar à versão do catálogo» e instala de novo.\n\nPreparar mesmo assim?');
  }

  async function act(work) {
    try { await work(); } catch (error) { upstreamNote = 'Erro: ' + (error && error.message ? error.message : error); }
    await refresh();
  }

  // O resumo diz o que há por fazer — não repete como novidade o que já foi atualizado por aqui.
  function upstreamSummary(rows) {
    const tools = Object.fromEntries((data.tools || []).map((tool) => [tool.key, tool]));
    const fresh = rows.filter((row) => row.estado === 'nova');
    const same = (row) => tools[row.key] && tools[row.key].updated_to === row.nova;
    const done = fresh.filter((row) => same(row) && tools[row.key].status === 'installed');
    const waiting = fresh.filter((row) => same(row) && tools[row.key].status !== 'installed');
    const open = fresh.filter((row) => !same(row));
    const ready = open.filter((row) => row.pode);
    const pick = open.filter((row) => !row.pode && (row.escolher || []).length);
    const rest = open.length - ready.length - pick.length;
    const failed = rows.filter((row) => row.estado === 'erro').length;
    const parts = [ready.length ? `${ready.length} com versão nova por atualizar` : 'Nada para atualizar aqui'];
    if (pick.length) parts.push(`${pick.length} a pedir que escolhas o ficheiro`);
    if (waiting.length) parts.push(`${waiting.length} preparadas, falta instalar`);
    if (done.length) parts.push(`${done.length} já atualizadas por aqui`);
    if (rest) parts.push(`${rest} com versão nova que só mudam com a app`);
    if (failed) parts.push(`${failed} que não consegui verificar`);
    return parts.join(' · ');
  }

  async function checkUpstream() {
    checking = true;
    upstreamNote = 'A perguntar à origem de cada ferramenta por versões novas…';
    summary();
    try {
      const found = await checked('check_tool_updates');
      upstream = Object.fromEntries((found.tools || []).map((row) => [row.key, row]));
      data = await checked('get_tool_updates');   // o estado de agora: o resumo compara com o que está instalado
      upstreamNote = upstreamSummary(found.tools || []) + (found.limite ? ' · o GitHub limitou as consultas: põe o token do GitHub ou tenta daqui a uma hora' : '');
    } catch (error) { upstreamNote = 'Não consegui procurar atualizações: ' + (error && error.message ? error.message : error); }
    checking = false;
    await refresh();
  }

  async function prepare(keys, choices) {
    upstreamNote = 'A preparar ' + keys.length + (keys.length === 1 ? ' atualização' : ' atualizações') + ' (a fixar o SHA-256 da versão nova)…';
    summary();
    try {
      const done = await checked('prepare_tool_updates', keys, choices || null);
      for (const key of done.preparadas || []) selected.add(key);
      const failed = done.falhadas || [];
      upstreamNote = `${(done.preparadas || []).length} preparadas — carrega em «Instalar selecionadas» para as atualizar` +
        (failed.length ? ' · falharam: ' + failed.map((row) => row.key + ' (' + row.error + ')').join('; ') : '');
    } catch (error) { upstreamNote = 'Erro ao preparar: ' + (error && error.message ? error.message : error); }
    await refresh();
  }

  function summary() {
    const tools = data.tools || [];
    const count = (status) => tools.filter((tool) => tool.status === status).length;
    const chosen = tools.filter((tool) => selected.has(tool.key));
    const bytes = chosen.reduce((total, tool) => total + (tool.download_bytes || 0), 0);
    $id('tool-updates-summary').textContent = `${count('installed')} instaladas · ${count('missing') + count('partial')} por instalar · ${count('outdated')} a atualizar · ${count('pending')} não automáticas · ` +
      `pasta: ${data.root} · espaço livre: ${megabytes(data.free_bytes)}` + (chosen.length ? ` · selecionadas: ${chosen.length} (${megabytes(bytes)})` : '');
    const busy = running();
    const note = $id('tool-updates-upstream');
    note.textContent = upstreamNote;
    note.classList.toggle('hidden', !upstreamNote);
    // em bloco só vão as que não correm programas sobre código novo; essas preparam-se uma a uma, com confirmação
    const ready = tools.filter((tool) => upstream[tool.key] && upstream[tool.key].estado === 'nova' && upstream[tool.key].nova !== tool.updated_to && upstream[tool.key].pode && !(upstream[tool.key].corre || []).length);
    const all = $id('tool-updates-prepare');
    all.classList.toggle('hidden', !ready.length);
    all.disabled = busy;
    all.textContent = 'Preparar as ' + ready.length + ' atualizações';
    all.onclick = () => prepare(ready.map((tool) => tool.key));
    $id('tool-updates-check').disabled = busy || checking;
    $id('tool-updates-start').disabled = busy || !chosen.length;
    $id('tool-updates-select').disabled = busy;
    $id('tool-updates-cancel').classList.toggle('hidden', !busy);
    const progress = $id('tool-updates-progress');
    const job = data.job;
    progress.classList.toggle('hidden', job.state === 'idle');
    $id('tool-updates-message').textContent = job.message || '';
    $id('tool-updates-bar').style.width = (job.total_bytes ? Math.min(100, (job.done_bytes / job.total_bytes) * 100) : busy ? 5 : 100) + '%';
    progress.classList.toggle('failed', job.state === 'failed');
  }

  async function refresh() {
    data = await checked('get_tool_updates');
    render();
    if (running()) watch();
  }

  function watch() {
    if (timer) return;
    timer = setInterval(async () => {
      try {
        const was = running();
        data = await checked('get_tool_updates');
        render();
        if (!running()) {
          clearInterval(timer);
          timer = null;
          if (was) setStatusMessage('Ferramentas: ' + (data.job.message || 'concluído.'));
        }
      } catch (error) {
        clearInterval(timer);
        timer = null;
        showError(error.message);
      }
    }, 700);
  }

  async function start() {
    const chosen = (data.tools || []).filter((tool) => selected.has(tool.key));
    if (!chosen.length) return;
    // o instalador acrescenta sozinho aquilo de que as escolhidas dependem (núcleo incluído): o total mostrado tem de o contar
    const byKey = Object.fromEntries((data.tools || []).map((tool) => [tool.key, tool]));
    const plan = [];
    const visit = (key) => {
      if (!byKey[key] || plan.includes(key)) return;
      (byKey[key].requires || []).forEach(visit);
      plan.push(key);
    };
    chosen.forEach((tool) => visit(tool.key));
    const todo = plan.map((key) => byKey[key]).filter((tool) => tool.status !== 'installed');
    const extra = todo.filter((tool) => !selected.has(tool.key));
    const bytes = todo.reduce((total, tool) => total + (tool.download_bytes || 0), 0);
    const question = `Descarregar e instalar ${todo.length} ferramenta(s) (${megabytes(bytes)}) em\n${data.root}?\n\n` +
      (extra.length ? 'Inclui o que as escolhidas precisam: ' + extra.map((tool) => tool.name).join(', ') + '.\n\n' : '') +
      (todo.some((tool) => (tool.runs || []).includes('setup-exe')) ? 'Atenção: uma delas executa o instalador oficial do programa (modo silencioso, só para a tua conta).\n\n' : '') +
      'Os ficheiros vêm dos endereços fixos do manifesto e só são usados se o SHA-256 bater certo.';
    if (!window.confirm(question)) return;
    const result = await checked('start_tool_updates', chosen.map((tool) => tool.key));
    data.job = result.job;
    selected.clear();
    render();
    watch();
  }

  const guard = (fn) => () => fn().catch((error) => showError(error.message));
  // a janela «Ferramentas» fecha-se: duas janelas sobrepostas tapavam os cliques desta
  $id('tools-update').onclick = guard(async () => { $id('tools-modal').classList.add('hidden'); modal.classList.remove('hidden'); await refresh(); });
  $id('tool-updates-close').onclick = () => modal.classList.add('hidden');
  modal.addEventListener('click', (event) => { if (event.target === modal) modal.classList.add('hidden'); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !modal.classList.contains('hidden')) modal.classList.add('hidden'); });
  $id('tool-updates-check').onclick = checkUpstream;
  $id('tool-updates-select').onclick = () => { for (const tool of data.tools || []) if (selectable(tool)) selected.add(tool.key); render(); };
  $id('tool-updates-start').onclick = guard(start);
  $id('tool-updates-cancel').onclick = guard(async () => { data.job = (await checked('cancel_tool_updates')).job; summary(); });
})();
