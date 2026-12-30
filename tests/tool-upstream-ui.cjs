// Painel «Atualizar ferramentas»: procurar versões novas na origem instala-as logo, sem passo de preparar nem perguntas;
// escolher o ficheiro quando o nome mudou; voltar à versão do catálogo.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), path = require('node:path'), {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1300, height: 950}}), errors = [], dialogs = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('dialog', async (dialog) => { dialogs.push(dialog.message()); await dialog.dismiss(); });
    await page.addInitScript(() => {
      const tool = (key, status, extra = {}) => ({key, name: 'Nome ' + key, group: 'A', version: '1.0', repo: 'https://github.com/x/' + key, automatic: true, pending: '', status,
        requires: [], download_bytes: 3 * 1048576, installed_mb: 10, note: '', integrated: true, license: '', updated_from: '', updated_to: '', ...extra});
      const idle = {state: 'idle', current: '', message: '', done_bytes: 0, total_bytes: 0, results: []};
      window.news = {Velha: 'v2.0', Corre: 'abcd1234', Escolhe: 'v9'};
      window.updates = {calls: [], job: idle, tools: ['Velha', 'Presa', 'Atual', 'Falhou', 'Fora', 'Corre', 'Escolhe'].map((key) => tool(key, 'installed'))};
      // o trabalho de instalação acaba: o que estava preparado fica instalado
      window.finish = () => {
        window.updates.tools = window.updates.tools.map((t) => t.status === 'outdated' ? {...t, status: 'installed'} : t);
        window.updates.job = {state: 'done', current: '', message: 'instalada(s).', done_bytes: 1, total_bytes: 9, results: []};
      };
      const row = (key, estado, extra = {}) => ({key, name: 'Nome ' + key, estado, atual: 'v1.0', nova: '', data: '', pode: false, motivo: '', preparada: false, escolher: [], corre: [], ...extra});
      window.pywebview = {api: {
        get_state: async () => ({ok: true, providers: [], projects: [], conversations: []}),
        get_conversation: async () => ({ok: true, messages: []}),
        get_tools_inventory: async () => ({ok: true, bench: [], folder_tools: [], mcp_servers: [], language_servers: [], tools: []}),
        get_tool_updates: async () => ({ok: true, tools: window.updates.tools, groups: {A: 'Arquivos portáteis'}, job: window.updates.job,
          root: 'C:/app/Ferramentas', free_bytes: 50 * 1024 ** 3, reviewed: '', extra_errors: [], github_token_set: false}),
        check_tool_updates: async () => { window.updates.calls.push(['check']); return {ok: true, limite: false, github_token_set: false, tools: [
          row('Velha', 'nova', {nova: window.news.Velha, pode: true}), row('Presa', 'nova', {nova: 'v3.0 <b>x</b>', motivo: 'faz parte do núcleo: atualiza com a app'}),
          row('Corre', 'nova', {nova: window.news.Corre, pode: true, corre: ['npm-ci', 'npm-run']}),
          row('Escolhe', 'nova', {nova: window.news.Escolhe, motivo: 'o nome do ficheiro mudou: escolhe qual é o da versão nova', escolher: [{passo: 0, ficheiro: 'bin-x64.zip', opcoes: ['bin-arm.zip', 'bin-win64.zip']}]}),
          row('Atual', 'atual'), row('Falhou', 'erro', {motivo: 'sem ligação ao GitHub'}), row('Fora', 'sem-verificacao', {atual: ''})]}; },
        prepare_tool_updates: async (keys, choices) => { window.updates.calls.push(choices ? ['prepare', keys, choices] : ['prepare', keys]);
          window.updates.tools = window.updates.tools.map((t) => keys.includes(t.key) ? {...t, status: 'outdated', updated_from: t.updated_to || 'v1.0', updated_to: window.news[t.key]} : t);
          return {ok: true, preparadas: keys, falhadas: []}; },
        start_tool_updates: async (keys) => { window.updates.calls.push(['start', keys]);
          window.updates.job = {state: 'running', current: keys[0], message: 'A descarregar…', done_bytes: 1, total_bytes: 9, results: []};
          return {ok: true, job: window.updates.job}; },
        discard_tool_update: async (key) => { window.updates.calls.push(['discard', key]);
          window.updates.tools = window.updates.tools.map((t) => t.key === key ? {...t, status: 'outdated', updated_from: '', updated_to: ''} : t);
          return {ok: true, removida: true}; },
      }};
    });
    const calls = () => page.evaluate(() => window.updates.calls.splice(0));
    const note = () => page.textContent('#tool-updates-upstream');
    const done = async () => { await page.evaluate(() => window.finish()); await page.waitForFunction(() => /^Concluído/.test(document.querySelector('#tool-updates-message').textContent)); };
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.click('#btn-tools');
    await page.click('#tools-update');
    await page.waitForSelector('#tool-updates-list .tool-update');
    assert.equal(await page.isVisible('#tool-updates-upstream'), false, 'sem procurar, nada se diz da origem');
    assert.equal(await page.locator('.tool-upstream').count(), 0);
    assert.equal(await page.textContent('#tool-updates-check'), 'Procurar e instalar atualizações');
    assert.equal(await page.locator('#tool-updates-prepare').count(), 0, 'já não há passo de preparar');
    // procurar: o que se pode atualizar aqui segue logo para instalação, sem perguntar nada (nem às que correm npm)
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /^A instalar 2 atualizações…/.test(document.querySelector('#tool-updates-upstream').textContent));
    assert.deepEqual(await calls(), [['check'], ['prepare', ['Velha', 'Corre']], ['start', ['Velha', 'Corre']]]);
    assert.equal(dialogs.length, 0);
    assert.equal(await page.isDisabled('#tool-updates-check'), true, 'a meio da instalação não se procura outra vez');
    assert.match(await page.textContent('[data-tool-key="Presa"] .tool-upstream'), /v3\.0 <b>x<\/b> .*Não se atualiza por aqui: faz parte do núcleo/, 'o que vem da origem é tratado como texto');
    assert.equal(await page.locator('[data-tool-key="Presa"] .tool-upstream button').count(), 0);
    assert.match(await page.textContent('[data-tool-key="Atual"] .tool-upstream'), /está na versão mais recente \(v1\.0\)/);
    assert.match(await page.textContent('[data-tool-key="Falhou"] .tool-upstream'), /não consegui verificar — sem ligação ao GitHub/);
    assert.equal(await page.locator('[data-tool-key="Fora"] .tool-upstream').count(), 0);
    // acabou: o resumo diz o que ficou feito e o que ainda depende de ti
    await done();
    assert.equal(await note(), 'Está tudo em dia · 1 a pedir que escolhas o ficheiro · 2 já atualizadas por aqui · 1 com versão nova que só mudam com a app · 1 que não consegui verificar');
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /^Atualizada a partir da origem: v1\.0 → v2\.0\. Voltar à versão do catálogo$/);
    assert.match(await page.textContent('[data-tool-key="Corre"] .tool-upstream'), /^Atualizada a partir da origem: v1\.0 → abcd1234\./);
    // o nome do ficheiro mudou: escolhe-se qual é o da versão nova, e instala logo
    assert.match(await page.textContent('[data-tool-key="Escolhe"] .tool-upstream'), /O ficheiro bin-x64\.zip mudou de nome; o novo é: /);
    assert.deepEqual(await page.$$eval('[data-tool-key="Escolhe"] .tool-upstream-pick option', (n) => n.map((x) => x.value)), ['bin-arm.zip', 'bin-win64.zip']);
    await page.selectOption('[data-tool-key="Escolhe"] .tool-upstream-pick', 'bin-win64.zip');
    await page.click('[data-tool-key="Escolhe"] .tool-upstream button');
    await page.waitForFunction(() => /^A instalar 1 atualização…/.test(document.querySelector('#tool-updates-upstream').textContent));
    assert.deepEqual(await calls(), [['prepare', ['Escolhe'], {Escolhe: {0: 'bin-win64.zip'}}], ['start', ['Escolhe']]]);
    await done();
    // procurar outra vez: o que já foi atualizado não volta a aparecer como novidade, e nada se instala
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /3 já atualizadas por aqui/.test(document.querySelector('#tool-updates-upstream').textContent));
    assert.match(await note(), /^Está tudo em dia · 3 já atualizadas por aqui · 1 com versão nova que só mudam com a app/);
    assert.deepEqual(await calls(), [['check']]);
    await page.screenshot({path: 'tests/tool-upstream-ui.png'});
    // a origem voltou a mexer: aí sim, atualiza outra vez
    await page.evaluate(() => { window.news.Velha = 'v2.1'; });
    await page.click('#tool-updates-check');
    await page.waitForFunction(() => /^A instalar 1 atualização…/.test(document.querySelector('#tool-updates-upstream').textContent));
    assert.deepEqual(await calls(), [['check'], ['prepare', ['Velha']], ['start', ['Velha']]]);
    await done();
    assert.match(await page.textContent('[data-tool-key="Velha"] .tool-upstream'), /^Atualizada a partir da origem: v2\.0 → v2\.1\./);
    // voltar à versão do catálogo
    await page.click('[data-tool-key="Corre"] .tool-upstream button');
    await page.waitForFunction(() => !document.querySelector('[data-tool-key="Corre"] .tool-upstream') || !/^Atualizada/.test(document.querySelector('[data-tool-key="Corre"] .tool-upstream').textContent));
    assert.deepEqual(await calls(), [['discard', 'Corre']]);
    assert.match(await page.textContent('[data-tool-key="Corre"] .tool-upstream'), /Versão nova na origem: abcd1234 \(catálogo: v1\.0\)\. Atualizar Corre programas sobre o código novo: npm-ci, npm-run\./);
    assert.equal(dialogs.length, 0);
    assert.deepEqual(errors, []);
    console.log('tool-upstream-ui: ok');
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exit(1); });
