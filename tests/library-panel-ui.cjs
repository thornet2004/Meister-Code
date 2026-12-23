// Interface do painel «Biblioteca» (projectos de referência), com a ponte simulada.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), path = require('node:path'), {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 900}}), errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.addInitScript(() => {
      const lib = window.lib = {projects: [], seq: 0, calls: [], pick: 'C:\\Projectos\\Loja'};
      window.pywebview = {api: {
        get_state: async () => ({ok: true, providers: [], projects: [], conversations: []}),
        get_conversation: async () => ({ok: true, messages: [{role: 'assistant', text: 'Conversa de ensaio.'}]}),
        choose_project_folder: async () => ({ok: true, path: lib.pick}),
        get_library: async () => ({ok: true, projects: lib.projects.map((p) => ({...p}))}),
        add_library_project: async (folder, name, note) => {
          lib.calls.push(['add', folder, name, note]);
          if (lib.projects.some((p) => p.path === folder)) return {ok: false, error: 'Essa pasta já está na biblioteca.'};
          const p = {id: 'id' + (++lib.seq), name: name || folder.split('\\').pop(), path: folder, note, exists: true, indexed: 12, refreshed_at: 1780000000, truncated: false};
          lib.projects.push(p); return {ok: true, project: {...p}};
        },
        refresh_library_project: async (id) => { lib.calls.push(['refresh', id]); const p = lib.projects.find((x) => x.id === id); p.indexed = 15; return {ok: true, project: {...p}}; },
        remove_library_project: async (id) => { lib.calls.push(['remove', id]); lib.projects = lib.projects.filter((x) => x.id !== id); return {ok: true, removed: true}; },
        discover_conversations: async () => ({ok: true, sources: [{kind: 'codex', label: 'Conversas Codex', count: 13, size: 54525952}, {kind: 'claude', label: 'Conversas Claude Code', count: 0, size: 0}]}),
        import_conversations: async (kind) => {
          lib.calls.push(['import', kind]);
          const p = {id: 'conv', name: 'Conversas Codex', path: 'C:\\dados\\biblioteca\\conversas\\codex', note: '', exists: true, indexed: 44, refreshed_at: 1780000000, truncated: false, generated: kind};
          lib.projects = lib.projects.filter((x) => x.id !== 'conv').concat([p]);
          return {ok: true, report: {kind, found: 13, converted: 11, unchanged: 0, empty: 2, failed: [], files: 44}, project: {...p}};
        },
        search_library: async (query, _limit) => { lib.calls.push(['search', query]); return {ok: true, results: query === 'portes' ? [{projecto: 'Loja', path: 'src/carrinho.py', line: 1, excerpt: 'def calcular_portes(peso):'}] : [], projectos: ['Loja'], indisponiveis: []}; },
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.click('#btn-library');
    await page.waitForFunction(() => document.querySelector('#lib-list').textContent.includes('A biblioteca está vazia'));
    // acrescentar: escolhe a pasta, usa o nome e a nota escritos e mostra o cartão
    await page.fill('#lib-name', 'Loja');
    await page.fill('#lib-note', 'feita pelo ChatGPT');
    await page.click('#library-modal button:has-text("Escolher pasta e acrescentar")');
    await page.waitForFunction(() => document.querySelectorAll('#lib-list article').length === 1);
    assert.match(await page.textContent('#lib-list'), /Loja/);
    assert.match(await page.textContent('#lib-list'), /12 ficheiros indexados/);
    assert.match(await page.textContent('#lib-list'), /feita pelo ChatGPT/);
    assert.equal(await page.inputValue('#lib-name'), '', 'os campos limpam-se depois de acrescentar');
    // a mesma pasta outra vez: o erro da ponte aparece e a lista não muda
    await page.click('#library-modal button:has-text("Escolher pasta e acrescentar")');
    await page.waitForFunction(() => document.querySelector('#library-status').textContent.includes('já está na biblioteca'));
    assert.equal(await page.locator('#lib-list article').count(), 1);
    // atualizar o índice
    await page.click('#lib-list button:has-text("Atualizar índice")');
    await page.waitForFunction(() => document.querySelector('#lib-list').textContent.includes('15 ficheiros indexados'));
    // experimentar a procura: com e sem resultados
    await page.fill('#lib-query', 'portes');
    await page.press('#lib-query', 'Enter');
    await page.waitForFunction(() => document.querySelectorAll('#lib-results article').length === 1);
    assert.match(await page.textContent('#lib-results'), /Loja — src\/carrinho\.py:1/);
    assert.match(await page.textContent('#lib-results pre'), /calcular_portes/);
    await page.fill('#lib-query', 'inexistente');
    await page.click('#library-modal button:has-text("Procurar")');
    await page.waitForFunction(() => document.querySelector('#lib-results').textContent.includes('Nada encontrado'));
    // remover
    await page.click('#lib-list button:has-text("Remover da biblioteca")');
    await page.waitForFunction(() => document.querySelector('#lib-list').textContent.includes('A biblioteca está vazia'));
    assert.match(await page.textContent('#library-status'), /não foi tocada/);
    // conversas de outros programas: só há botão para a origem com conversas; importar mostra o resumo e o cartão
    assert.equal(await page.locator('#lib-sources button').count(), 1);
    assert.match(await page.textContent('#lib-sources'), /Importar Conversas Codex \(13, 52 MB\)/);
    assert.match(await page.textContent('#lib-sources'), /Conversas Claude Code: nenhuma conversa encontrada/);
    await page.click('#lib-sources button');
    await page.waitForFunction(() => document.querySelector('#library-status').textContent.includes('11 convertidas'));
    assert.match(await page.textContent('#library-status'), /2 vazias; 44 ficheiros indexados/);
    assert.match(await page.textContent('#lib-list'), /Conversas importadas/);
    await page.click('#lib-list button:has-text("Remover da biblioteca")');
    await page.waitForFunction(() => document.querySelector('#library-status').textContent.includes('conversas de origem não foram tocadas'));
    const calls = await page.evaluate(() => window.lib.calls);
    assert.deepEqual(calls.filter((c) => c[0] === 'import'), [['import', 'codex']]);
    assert.deepEqual(calls.filter((c) => c[0] === 'add')[0], ['add', 'C:\\Projectos\\Loja', 'Loja', 'feita pelo ChatGPT']);
    assert.ok(calls.some((c) => c[0] === 'refresh') && calls.some((c) => c[0] === 'remove'));
    // fecha com Escape
    await page.keyboard.press('Escape');
    assert.ok(await page.evaluate(() => document.querySelector('#library-modal').classList.contains('hidden')));
    assert.deepEqual(errors, []);
    console.log('PASS: library panel — acrescentar/duplicado/atualizar/procurar/remover/importar conversas, sem erros de JS');
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exit(1); });
