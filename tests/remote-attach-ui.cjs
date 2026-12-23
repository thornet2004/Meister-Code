// Anexos na página do telemóvel (0.7.51), contra o servidor verdadeiro com a Api de faz-de-conta:
// escolher ficheiros, ver e tirar as etiquetas, a foto grande sai reduzida, e o que chega à app é o que foi escolhido.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), {spawn} = require('node:child_process'), readline = require('node:readline');
(async () => {
  const server = spawn('python', ['tests/remote_control_fake.py'], {stdio: ['pipe', 'pipe', 'inherit'], env: {...process.env, PYTHONUTF8: '1'}});
  const lines = readline.createInterface({input: server.stdout})[Symbol.asyncIterator]();
  const next = async () => JSON.parse((await lines.next()).value);
  const received = async () => { server.stdin.write('anexos\n'); return (await next()).files; };
  const {url, code} = await next();
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const context = await browser.newContext({viewport: {width: 390, height: 780}, isMobile: true, hasTouch: true});
    const page = await context.newPage(), errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(url);
    await page.fill('#code', code);
    await page.click('#pair-ok');
    await page.waitForSelector('#pair', {state: 'hidden'});
    await page.waitForFunction(() => document.querySelectorAll('#messages .msg').length === 2);

    // uma fotografia grande (ruído, para pesar mais de 1 MB em PNG) feita no próprio browser
    const photo = await page.evaluate(async () => {
      const canvas = document.createElement('canvas');
      canvas.width = 3000; canvas.height = 1500;
      const draw = canvas.getContext('2d'), image = draw.createImageData(3000, 1500);
      for (let i = 0; i < image.data.length; i += 4) { image.data[i] = (i * 7) % 251; image.data[i + 1] = (i * 13) % 241; image.data[i + 2] = Math.random() * 255; image.data[i + 3] = 255; }
      draw.putImageData(image, 0, 0);
      const blob = await new Promise((done) => canvas.toBlob(done, 'image/png'));
      return {size: blob.size, bytes: [...new Uint8Array(await blob.arrayBuffer())]};
    });
    assert(photo.size > 1024 * 1024, 'a foto de ensaio tem de pesar mais de 1 MB: ' + photo.size);
    const files = [
      {name: 'foto do erro.png', mimeType: 'image/png', buffer: Buffer.from(photo.bytes)},
      {name: 'notas.txt', mimeType: 'text/plain', buffer: Buffer.from('linha um\nlinha dois')},
      {name: 'a mais.txt', mimeType: 'text/plain', buffer: Buffer.from('fica de fora?')},
    ];
    await page.setInputFiles('#file', files);
    await page.waitForFunction(() => document.querySelectorAll('#pending .chip').length === 3);
    const chips = await page.$$eval('#pending .chip span', (nodes) => nodes.map((n) => n.textContent));
    assert.match(chips[0], /^foto do erro\.jpg · /, 'a foto grande passou a JPEG reduzido: ' + chips[0]);
    assert.match(chips[1], /^notas\.txt · 1 KB$/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, 'as etiquetas cabem no ecrã');
    await page.screenshot({path: 'tests/remote-attach-ui.png'});
    // tirar um anexo antes de enviar
    await page.getByRole('button', {name: 'Tirar a mais.txt', exact: true}).click();
    assert.equal(await page.locator('#pending .chip').count(), 2);
    // enviar só com anexos, sem texto
    await page.click('#send');
    await page.waitForSelector('#stop:not(.hidden)');
    assert.equal(await page.locator('#pending .chip').count(), 0, 'as etiquetas saem depois de enviar');
    assert.match(await page.locator('#messages .msg.user').last().textContent(), /\[anexo: foto do erro\.jpg\]\n\[anexo: notas\.txt\]/);
    assert.equal(await page.isDisabled('#attach'), true, 'não se anexa a meio de uma resposta');
    await page.waitForSelector('#send:not(.hidden)', {timeout: 15000});
    const got = await received();
    assert.deepEqual(got.map((item) => item.slice(0, 2)), [['foto do erro.jpg', 'image/jpeg'], ['notas.txt', 'text/plain']]);
    assert(got[0][2] < photo.size / 2, `a foto chegou reduzida: ${got[0][2]} de ${photo.size}`);
    assert.equal(got[1][2], 19);
    // depois de recarregar, a conversa guardada mostra os anexos pelo nome
    await page.waitForFunction(() => /\[anexo: notas\.txt\]/.test([...document.querySelectorAll('#messages .msg.user')].pop().textContent));

    // demasiados e grandes demais: ficam de fora com uma explicação, e nada é enviado sozinho
    await page.setInputFiles('#file', [1, 2, 3, 4, 5].map((n) => ({name: `f${n}.txt`, mimeType: 'text/plain', buffer: Buffer.from('x')})));
    await page.waitForFunction(() => document.querySelector('#status').textContent.includes('no máximo 4 anexos'));
    assert.equal(await page.locator('#pending .chip').count(), 4);
    for (let n = 0; n < 4; n++) await page.locator('#pending .chip button').first().click();
    await page.setInputFiles('#file', [{name: 'enorme.bin', mimeType: 'application/octet-stream', buffer: Buffer.alloc(8 * 1024 * 1024 + 1, 1)}, {name: 'vazio.txt', mimeType: 'text/plain', buffer: Buffer.alloc(0)}]);
    await page.waitForFunction(() => /enorme\.bin é grande demais.*vazio\.txt está vazio/.test(document.querySelector('#status').textContent));
    assert.equal(await page.locator('#pending .chip').count(), 0);
    // texto com um anexo
    await page.setInputFiles('#file', [{name: 'log.txt', mimeType: 'text/plain', buffer: Buffer.from('erro na linha 3')}]);
    await page.waitForFunction(() => document.querySelectorAll('#pending .chip').length === 1);
    await page.fill('#text', 'vê este registo');
    await page.click('#send');
    await page.waitForSelector('#stop:not(.hidden)');
    await page.waitForSelector('#send:not(.hidden)', {timeout: 15000});
    assert.deepEqual(await received(), [['log.txt', 'text/plain', 15]]);
    // imagens da conversa (0.7.52): a que existe vê-se, reduzida; a que já não existe fica só anunciada; nada do disco aparece
    server.stdin.write('imagem\n'); await next();
    await page.waitForFunction(() => { const img = document.querySelector('#messages .msg.assistant a.shot img'); return img && img.complete && img.naturalWidth > 0; }, null, {timeout: 15000});
    const shot = await page.$eval('#messages .msg.assistant a.shot img', (img) => ({wide: img.naturalWidth, high: img.naturalHeight, fits: img.getBoundingClientRect().right <= window.innerWidth, src: img.getAttribute('src'), text: img.closest('.msg').textContent}));
    assert.deepEqual([shot.wide, shot.high, shot.fits], [1600, 800, true]);
    assert.match(shot.src, /^\/api\/media\?id=[0-9a-f]{32}$/);
    assert.match(shot.text, /^Aqui está a captura\.\n\[image gerado: vê no PC\]$/, 'só a imagem em falta fica anunciada: ' + JSON.stringify(shot.text));
    assert.equal((await page.content()).includes('captura do jogo'), false, 'o nome do ficheiro no PC não chega à página');
    assert.equal(await page.locator('#messages a.shot').count(), 1);
    await page.locator('#messages .msg.assistant').last().scrollIntoViewIfNeeded();
    await page.screenshot({path: 'tests/remote-images-ui.png'});
    assert.deepEqual(errors, []);
    console.log('remote-attach-ui: OK');
  } finally {
    await browser.close();
    server.stdin.write('fim\n');
    server.kill();
  }
})().catch((e) => { console.error(e); process.exit(1); });
