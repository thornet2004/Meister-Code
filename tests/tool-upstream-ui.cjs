// Painel «Atualizar ferramentas»: procurar versões novas no GitHub, preparar a atualização e voltar à versão do catálogo.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), path = require('node:path'), {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1300, height: 950}}), errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.addInitScript(() => {
      const tool = (key, status, extra = {}) => ({key, name: 'Nome ' + key, group: 'A', version: '1.0', repo: 'https://github.com/x/' + key, automatic: true, pending: '', status,
        requires: [], download_bytes: 3 * 1048576, installed_mb: 10, note: '', integrated: true, license: '', updated_from: '', updated_to: '', ...extra});
      window.updates = {calls: [], tools: [tool('Velha', 'installed'), tool('Presa', 'installed'), tool('Atual', 'installed'), tool('Falhou', 'installed'), tool('Fora', 'installed')]};
      const row = (key, estado, extra = {}) => ({key, name: 'Nome ' + key, estado, atual: 'v1.0', nova: '', data: '', pode: false, motivo: '', preparada: false, ...extra});
      window.pywebview = {api: {
        get_state: async () => ({ok: true, providers: [], projects: [], conversations: []}),
        get_conversation: async () => ({ok: true, messages: []}),
        get_tools_inventory: async () => ({ok: true, bench: [], folder_tools: [], mcp_servers: [], language_servers: [], tools: []}),
        get_tool_updates: async () => ({ok: true, tools: window.updates.tools, groups: {A: 'Arquivos portáteis'}, job: {state: 'idle', current: '', message: '', done_bytes: 0, total_bytes: 0, results: []},
          root: 'C:/app/Ferramentas', free_bytes: 50 * 1024 ** 3, reviewed: '', extra_errors: [], github_token_set: false}),
        check_tool_updates: async () => { window.updates.calls.push(['check']); return {ok: true, limite: false, github_token_set: false, tools: [
          row('Velha', 'nova', {nova: 'v2.0', pode: true}), row('Presa', 'nova', {nova: 'v3.0 <b>x</b>', motivo: 'a instalação tem passos presos a esta versão (npm-ci): atualiza com a app'}),
          row('Atual', 'atual'), row('Falhou', 'erro', {motivo: 'sem ligação ao GitHub'}), row('Fora', 'sem-verificacao', {atual: ''})]}; },
        prepare_tool_updates: async (keys) => { window.updates.calls.push(['prepare', keys]);
          window.updates.tools = window.updates.tools.map((t) => keys.includes(t.key) ? {...t, status: 'outdated', version: '2.0', updated_from: 'v1.0', updated_to: 'v2.0'} : t);
          return {ok: true, preparadas: keys, falhadas: []}; },
        discard_tool_update: async (key) => { window.updates.calls.push(['discard', key]);
          window.updates.tools = window.updates.tools.map((t) => t.key === key ? {...t, status: 'installed', version: '1.0', updated_from: '', updated_to: ''} : t);
          return {ok: true, removida: true}; },
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.click('#btn-tools');
    await page.click('#tools-update');
    await page.waitForSelector('#tool-updates-list .tool-update');
    assert.equal(await page.isVisible('#tool-updates-upstream'), false, 'sem procurar, nada se diz do GitHub');
    assert.equal(await page.isVisible('#tool-updates-prepare'), false);
    assert.equal(await page.locator('.tool-upstream').count(), 0);
    // procurar: só consulta
    await page.click('#tool-updates-check');
    await page.waitForSelector('[data-tool-key="Velha"] .tool-upstream');
    assert.match(await page.textContent('#tool-updates-upstream'), /GitHub: 2 com versão nova \(1 podem atualizar-se aqui\)/);
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /Versão nova no GitHub: v2\.0 \(catálogo: v1\.0\)\. Preparar atualização/);
    assert.match(await page.textContent('[data-tool-key="Presa"] .tool-upstream'), /v3\.0 <b>x<\/b> .*Não se atualiza sozinha: a instalação tem passos presos/, 'o que vem do GitHub é tratado como texto');
    assert.equal(await page.locator('[data-tool-key="Presa"] .tool-upstream button').count(), 0);
    assert.match(await page.textContent('[data-tool-key="Atual"] .tool-upstream'), /está na versão mais recente \(v1\.0\)/);
    assert.match(await page.textContent('[data-tool-key="Falhou"] .tool-upstream'), /não consegui verificar — sem ligação ao GitHub/);
    assert.equal(await page.locator('[data-tool-key="Fora"] .tool-upstream').count(), 0);
    assert.equal(await page.textContent('#tool-updates-prepare'), 'Preparar as 1 atualizações');
    assert.equal(await page.isDisabled('#tool-updates-start'), true, 'procurar não seleciona nem instala nada');
    // preparar: a ferramenta passa a «Atualização disponível», fica selecionada, e instala-se pelo botão de sempre
    await page.click('[data-tool-key="Velha"] .tool-upstream button');
    await page.waitForSelector('[data-tool-key="Velha"].outdated');
    assert.equal(await page.textContent('[data-tool-key="Velha"] .badge'), 'Atualização disponível');
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /Atualização preparada a partir do GitHub: v1\.0 → v2\.0\. Voltar à versão do catálogo/);
    assert.equal(await page.isChecked('[data-tool-key="Velha"] input'), true);
    assert.equal(await page.isDisabled('#tool-updates-start'), false);
    assert.match(await page.textContent('#tool-updates-upstream'), /1 preparadas — carrega em «Instalar selecionadas»/);
    assert.equal(await page.isVisible('#tool-updates-prepare'), false, 'já não há nada por preparar');
    await page.screenshot({path: 'tests/tool-upstream-ui.png'});
    // voltar à versão do catálogo
    await page.click('[data-tool-key="Velha"] .tool-upstream button');
    await page.waitForSelector('[data-tool-key="Velha"].installed');
    assert.deepEqual(await page.evaluate(() => window.updates.calls), [['check'], ['prepare', ['Velha']], ['discard', 'Velha']]);
    assert.deepEqual(errors, []);
    console.log('tool-upstream-ui: ok');
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exit(1); });
