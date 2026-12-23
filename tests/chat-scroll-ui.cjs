// Scroll da conversa: abre no fim, não puxa para baixo quem subiu para ler, e tem o botão «ir para o fim».
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), path = require('node:path'), {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1100, height: 700}}), errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.addInitScript(() => {
      const long = (n) => Array.from({length: 40}, (_, i) => 'Linha ' + i + ' da mensagem ' + n).join('\n\n');
      const state = window.fake = {messages: Array.from({length: 12}, (_, n) => ({role: n % 2 ? 'assistant' : 'user', text: long(n)})), release: null};
      window.pywebview = {api: {
        get_state: async () => ({ok: true, providers: [], projects: [], conversations: []}),
        get_conversation: async () => ({ok: true, messages: state.messages}),
        chat: async (text) => { state.messages.push({role: 'user', text}); await new Promise((done) => { state.release = done; });
          state.messages.push({role: 'assistant', text: 'RESPOSTA FINAL\n\n' + long(99)}); return {ok: true}; },
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    // em modo de automação a gaveta fica aberta no fluxo da página e esmaga a conversa; aqui interessa a disposição verdadeira
    await page.addStyleTag({content: '.shell-drawer{display:none!important}'});
    const gap = () => page.evaluate(() => { const c = document.querySelector('#chat'); return Math.round(c.scrollHeight - c.scrollTop - c.clientHeight); });
    const hidden = () => page.evaluate(() => document.querySelector('#chat-to-end').classList.contains('hidden'));
    // o utilizador a subir: roda do rato por cima da conversa (um scroll feito por código não conta como gesto)
    const wheelUp = async (pixels) => { const b = await page.locator('#chat').boundingBox(); await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.wheel(0, -pixels); };
    const settle = () => page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
    await page.waitForFunction(() => document.querySelectorAll('#chat .msg').length === 12);
    await settle();
    // 1) abrir uma conversa comprida começa no fim, sem botão — mesmo que o conteúdo cresça depois de desenhado
    await page.evaluate(() => { const extra = document.createElement('div'); extra.style.height = '400px'; document.querySelector('#chat .msg:last-child').append(extra); });
    await settle();
    assert.ok(await gap() < 5, 'abre no fim');
    assert.ok(await hidden(), 'no fim não há botão');
    // 2) subir para ler mostra o botão; o botão volta ao fim e esconde-se
    await wheelUp(3000);
    await page.waitForFunction(() => !document.querySelector('#chat-to-end').classList.contains('hidden'));
    assert.equal(await page.evaluate(() => document.querySelector('#chat').dataset.follow), 'off');
    const box = await page.locator('#chat-to-end').boundingBox(), chatBox = await page.locator('#chat').boundingBox();
    assert.ok(Math.abs((box.x + box.width / 2) - (chatBox.x + chatBox.width / 2)) < 30, 'botão ao centro da conversa');
    assert.ok(box.y + box.height <= chatBox.y + chatBox.height + 1 && box.y > chatBox.y + chatBox.height - 80, 'botão junto ao fundo, por cima da caixa de mensagem');
    await page.click('#chat-to-end');
    await settle();
    assert.ok(await gap() < 5, 'o botão leva ao fim');
    assert.ok(await hidden());
    // 3) enviar uma mensagem; enquanto o agente escreve e o utilizador está no fim, a conversa acompanha
    await page.fill('#composer', 'pedido novo');
    await page.press('#composer', 'Enter');
    await page.waitForFunction(() => window.fake.release);
    await page.evaluate(() => { window.startStream(); for (let i = 0; i < 60; i++) window.appendStream('a escrever linha ' + i + '\n'); });
    await settle();
    assert.ok(await gap() < 5, 'no fim, acompanha o que o agente escreve');
    // 4) o utilizador sobe para ler: o agente continua a escrever e a posição não mexe
    await wheelUp(2500);
    await page.waitForFunction(() => document.querySelector('#chat').dataset.follow === 'off');
    await page.waitForTimeout(1300);  // o gesto já passou: o que vier a seguir é o agente a escrever
    const reading = await page.evaluate(() => document.querySelector('#chat').scrollTop);
    const before = await page.evaluate(() => document.querySelector('#chat').scrollHeight);
    await page.evaluate(() => { for (let i = 0; i < 80; i++) window.appendStream('mais texto ' + i + '\n'); });
    await settle();
    assert.equal(await page.evaluate(() => document.querySelector('#chat').scrollTop), reading, 'a ler lá em cima, não é puxado para baixo');
    assert.ok(await page.evaluate(() => document.querySelector('#chat').scrollHeight) > before, 'o agente continuou a escrever');
    assert.ok(!(await hidden()), 'o botão fica à vista enquanto se lê em cima');
    // 5) o agente acaba e a conversa é redesenhada: quem estava a ler fica onde estava
    await page.evaluate(() => { window.endStream(); window.fake.release(); });
    await page.waitForFunction(() => document.querySelector('#chat').textContent.includes('RESPOSTA FINAL'));
    await settle();
    assert.equal(await page.evaluate(() => document.querySelector('#chat').scrollTop), reading, 'o fim do pedido não tira a posição de leitura');
    await page.click('#chat-to-end');
    await settle();
    assert.ok(await gap() < 5);
    // 6) com a conversa vazia não há botão
    await page.evaluate(() => { document.querySelector('#chat').innerHTML = ''; });
    await settle();
    assert.ok(await hidden(), 'conversa vazia: sem botão');
    assert.deepEqual(errors, []);
    console.log('PASS: chat scroll — abre no fim, respeita quem sobe para ler, botão «ir para o fim», sem erros de JS');
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exit(1); });
