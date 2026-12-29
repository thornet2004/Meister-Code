// Painel «Atualizar ferramentas»: procurar versões novas no GitHub, preparar a atualização e voltar à versão do catálogo.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), path = require('node:path'), {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1300, height: 950}}), errors = [], dialogs = [];
    let accept = false;
    page.on('dialog', async (dialog) => { dialogs.push(dialog.message()); if (accept) await dialog.accept(); else await dialog.dismiss(); });
    page.on('pageerror', (e) => errors.push(e.message));
    await page.addInitScript(() => {
      const tool = (key, status, extra = {}) => ({key, name: 'Nome ' + key, group: 'A', version: '1.0', repo: 'https://github.com/x/' + key, automatic: true, pending: '', status,
        requires: [], download_bytes: 3 * 1048576, installed_mb: 10, note: '', integrated: true, license: '', updated_from: '', updated_to: '', ...extra});
      window.updates = {calls: [], tools: [tool('Velha', 'installed'), tool('Presa', 'installed'), tool('Atual', 'installed'), tool('Falhou', 'installed'), tool('Fora', 'installed'), tool('Corre', 'installed'), tool('Escolhe', 'installed')]};
      const row = (key, estado, extra = {}) => ({key, name: 'Nome ' + key, estado, atual: 'v1.0', nova: '', data: '', pode: false, motivo: '', preparada: false, escolher: [], corre: [], ...extra});
      window.pywebview = {api: {
        get_state: async () => ({ok: true, providers: [], projects: [], conversations: []}),
        get_conversation: async () => ({ok: true, messages: []}),
        get_tools_inventory: async () => ({ok: true, bench: [], folder_tools: [], mcp_servers: [], language_servers: [], tools: []}),
        get_tool_updates: async () => ({ok: true, tools: window.updates.tools, groups: {A: 'Arquivos portáteis'}, job: {state: 'idle', current: '', message: '', done_bytes: 0, total_bytes: 0, results: []},
          root: 'C:/app/Ferramentas', free_bytes: 50 * 1024 ** 3, reviewed: '', extra_errors: [], github_token_set: false}),
        check_tool_updates: async () => { window.updates.calls.push(['check']); return {ok: true, limite: false, github_token_set: false, tools: [
          row('Velha', 'nova', {nova: window.novaVelha || 'v2.0', pode: true}), row('Presa', 'nova', {nova: 'v3.0 <b>x</b>', motivo: 'faz parte do núcleo: atualiza com a app'}),
          row('Corre', 'nova', {nova: 'abcd1234', pode: true, corre: ['npm-ci', 'npm-run']}),
          row('Escolhe', 'nova', {nova: 'v9', motivo: 'o nome do ficheiro mudou: escolhe qual é o da versão nova', escolher: [{passo: 0, ficheiro: 'bin-x64.zip', opcoes: ['bin-arm.zip', 'bin-win64.zip']}]}),
          row('Atual', 'atual'), row('Falhou', 'erro', {motivo: 'sem ligação ao GitHub'}), row('Fora', 'sem-verificacao', {atual: ''})]}; },
        prepare_tool_updates: async (keys, choices) => { window.updates.calls.push(choices ? ['prepare', keys, choices] : ['prepare', keys]);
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
    assert.match(await page.textContent('#tool-updates-upstream'), /^2 com versão nova por atualizar · 1 a pedir que escolhas o ficheiro · 1 com versão nova que só mudam com a app · 1 que não consegui verificar$/);
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /Versão nova na origem: v2\.0 \(catálogo: v1\.0\)\. Preparar atualização/);
    assert.match(await page.textContent('[data-tool-key="Presa"] .tool-upstream'), /v3\.0 <b>x<\/b> .*Não se atualiza por aqui: faz parte do núcleo/, 'o que vem da origem é tratado como texto');
    assert.equal(await page.locator('[data-tool-key="Presa"] .tool-upstream button').count(), 0);
    assert.match(await page.textContent('[data-tool-key="Atual"] .tool-upstream'), /está na versão mais recente \(v1\.0\)/);
    assert.match(await page.textContent('[data-tool-key="Falhou"] .tool-upstream'), /não consegui verificar — sem ligação ao GitHub/);
    assert.equal(await page.locator('[data-tool-key="Fora"] .tool-upstream').count(), 0);
    assert.equal(await page.textContent('#tool-updates-prepare'), 'Preparar as 1 atualizações', 'em bloco não vão as que correm programas nem as que pedem escolha');
    assert.equal(await page.isDisabled('#tool-updates-start'), true, 'procurar não seleciona nem instala nada');
    // preparar: a ferramenta passa a «Atualização disponível», fica selecionada, e instala-se pelo botão de sempre
    await page.click('[data-tool-key="Velha"] .tool-upstream button');
    await page.waitForSelector('[data-tool-key="Velha"].outdated');
    assert.equal(await page.textContent('[data-tool-key="Velha"] .badge'), 'Atualização disponível');
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /Atualização preparada a partir da origem: v1\.0 → v2\.0\. Falta instalar\. Voltar à versão do catálogo/);
    assert.equal(await page.isChecked('[data-tool-key="Velha"] input'), true);
    assert.equal(await page.isDisabled('#tool-updates-start'), false);
    assert.match(await page.textContent('#tool-updates-upstream'), /1 preparadas — carrega em «Instalar selecionadas»/);
    assert.equal(await page.isVisible('#tool-updates-prepare'), false, 'já não há nada por preparar');
    // procurar outra vez: o que já foi preparado não volta a aparecer como novidade
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /preparadas, falta instalar/.test(document.querySelector('#tool-updates-upstream').textContent));
    assert.match(await page.textContent('#tool-updates-upstream'), /^1 com versão nova por atualizar · 1 a pedir que escolhas o ficheiro · 1 preparadas, falta instalar · 1 com versão nova que só mudam com a app/);
    assert.equal(await page.isVisible('#tool-updates-prepare'), false);
    // depois de instalada: «já atualizada», e não há nada por fazer nela
    await page.evaluate(() => { window.updates.tools = window.updates.tools.map((t) => t.key === 'Velha' ? {...t, status: 'installed'} : t); });
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /já atualizadas por aqui/.test(document.querySelector('#tool-updates-upstream').textContent));
    assert.match(await page.textContent('#tool-updates-upstream'), /1 já atualizadas por aqui/);
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /^Atualizada a partir da origem: v1\.0 → v2\.0\. Voltar à versão do catálogo$/);
    // a origem voltou a mexer: aí sim, há versão nova outra vez
    await page.evaluate(() => { window.novaVelha = 'v2.1'; });
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /tens: v2\.0/.test(document.querySelector('[data-tool-key="Velha"] .tool-upstream').textContent));
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /Versão nova na origem: v2\.1 \(tens: v2\.0\)\. Preparar atualização/);
    await page.evaluate(() => { window.novaVelha = 'v2.0'; window.updates.calls.splice(2); });
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /^Atualizada a partir/.test(document.querySelector('[data-tool-key="Velha"] .tool-upstream').textContent));
    await page.screenshot({path: 'tests/tool-upstream-ui.png'});
    // voltar à versão do catálogo
    await page.click('[data-tool-key="Velha"] .tool-upstream button');
    await page.waitForSelector('[data-tool-key="Velha"].installed');
    // instalação que corre programas sobre código novo: só com confirmação
    assert.match(await page.textContent('[data-tool-key="Corre"] .tool-upstream'), /Corre programas sobre o código novo: npm-ci, npm-run\./);
    await page.click('[data-tool-key="Corre"] .tool-upstream button');
    assert.equal(dialogs.length, 1);
    assert.match(dialogs[0], /corre programas sobre código novo que não foi revisto:\n\nNome Corre — npm-ci, npm-run\n\nSe a instalação falhar, usa «Voltar à versão do catálogo»/);
    assert.equal(await page.evaluate(() => window.updates.calls.length), 4, 'recusar não prepara nada');
    accept = true;
    await page.click('[data-tool-key="Corre"] .tool-upstream button');
    await page.waitForSelector('[data-tool-key="Corre"].outdated');
    // o nome do ficheiro mudou: escolhe-se qual é o da versão nova
    assert.match(await page.textContent('[data-tool-key="Escolhe"] .tool-upstream'), /O ficheiro bin-x64\.zip mudou de nome; o novo é: /);
    assert.deepEqual(await page.$$eval('[data-tool-key="Escolhe"] .tool-upstream-pick option', (n) => n.map((x) => x.value)), ['bin-arm.zip', 'bin-win64.zip']);
    await page.selectOption('[data-tool-key="Escolhe"] .tool-upstream-pick', 'bin-win64.zip');
    await page.click('[data-tool-key="Escolhe"] .tool-upstream button');
    await page.waitForSelector('[data-tool-key="Escolhe"].outdated');
    assert.equal(dialogs.length, 2, 'escolher o ficheiro não pede confirmação');
    assert.deepEqual(await page.evaluate(() => window.updates.calls), [['check'], ['prepare', ['Velha']], ['check'], ['discard', 'Velha'], ['prepare', ['Corre']], ['prepare', ['Escolhe'], {Escolhe: {0: 'bin-win64.zip'}}]]);
    assert.deepEqual(errors, []);
    console.log('tool-upstream-ui: ok');
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exit(1); });
