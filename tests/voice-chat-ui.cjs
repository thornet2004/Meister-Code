// Conversa por voz: com um microfone simulado (um tom que o ensaio liga e desliga), a app percebe sozinha o fim da fala,
// transcreve em modo rápido, envia a mensagem sem carregar em nada e manda dizer a resposta frase a frase, sem ler código.
// A ponte é simulada: nem o Whisper nem o Piper verdadeiros correm aqui.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict'), path = require('node:path'), {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true, args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required']});
  try {
    const context = await browser.newContext({viewport: {width: 1300, height: 900}});
    const page = await context.newPage(), errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.addInitScript(() => {
      // WAV mínimo e válido (0,05 s de silêncio a 8 kHz) para a resposta falada
      const quiet = (n) => {
        const bytes = new Uint8Array(44 + n * 2), view = new DataView(bytes.buffer), text = (at, v) => { for (let i = 0; i < v.length; i++) bytes[at + i] = v.charCodeAt(i); };
        text(0, 'RIFF'); view.setUint32(4, 36 + n * 2, true); text(8, 'WAVE'); text(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
        view.setUint32(24, 8000, true); view.setUint32(28, 16000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, 'data'); view.setUint32(40, n * 2, true);
        let binary = '';
        for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
        return btoa(binary);
      };
      const silence = quiet(400), long = quiet(8000);   // 0,05 s e 1 s
      window.voice = {owner: {ready: true, reason: '', model: 'm', enrolled: false, stale: false, when: '', seconds: 0}, mine: false, chosen: 'pt_PT-miro-medium', speech: false, heard: [], chats: [], said: [], prefs: [], cancelled: 0, tone: null, slow: false, replies: []};
      // microfone de ensaio: um tom com volume comandado pelo ensaio (o do browser apita sem parar e a fala nunca acabaria)
      navigator.mediaDevices.getUserMedia = async () => {
        const audio = new AudioContext(), source = audio.createOscillator(), volume = audio.createGain(), out = audio.createMediaStreamDestination();
        volume.gain.value = 0; source.frequency.value = 300; source.connect(volume); volume.connect(out); source.start();
        window.voice.tone = volume.gain;
        return out.stream;
      };
      window.pywebview = {api: {
        get_state: async () => ({ok: true, providers: [], projects: [], conversations: []}),
        get_conversation: async () => ({ok: true, messages: []}),
        get_context_usage: async () => ({ok: true, used: 0, limit: 128000, percent: 0, parts: {}, total_messages: 0, older: 0, history_window: 40}),
        get_voice_input: async () => ({ok: true, ready: true, reason: '', model: 'ggml-small-q5_1.bin', max_seconds: 300, sample_rate: 16000,
          owner: window.voice.owner,
          speech: window.voice.speech ? {ready: true, reason: '', voice: window.voice.chosen, voices: ['pt_PT-miro-medium', 'pt_PT-tugao-medium']} : {ready: false, reason: 'Falta a voz: instala «Piper (texto para voz, local)» em Ferramentas.'}}),
        set_preference: async (key, value) => { window.voice.prefs.push([key, value]); if (key === 'voice_name') window.voice.chosen = value; if (key === 'voice_use_name') window.voice.named = value; return {ok: true, providers: [], projects: [], conversations: [], preferences: {voice_name: window.voice.chosen, voice_use_name: window.voice.named !== false}}; },
        transcribe_voice: async (audio, language, fast) => {
          // aquecimento do Whisper ao ligar a voz (0,4 s de silêncio, desde 26/11): conta-se à parte, não é uma frase ouvida
          if (audio.length < 20000) { window.voice.warm = (window.voice.warm || 0) + 1; return {ok: true, text: '', duration: 0.4, seconds: 0.05}; }
          window.voice.heard.push({size: audio.length, language, fast}); const reply = window.voice.replies.shift() || {ok: true, text: 'Que horas são?', duration: 1, seconds: 0.2};
          if (reply.delay) await new Promise((r) => setTimeout(r, reply.delay));   // transcrição lenta, como a do nome sozinho no PC
          return reply; },
        chat: async (text) => {
          window.voice.chats.push(text);
          window.startStream();
          if (window.voice.slow) {   // resposta comprida, que pára quando é cancelada
            const turn = window.voice.chats.length, cancelled = window.voice.cancelled;
            for (let k = 1; k <= 5 && window.voice.cancelled === cancelled; k++) { window.appendStream('Resposta ' + turn + ' frase ' + k + '. '); await new Promise((r) => setTimeout(r, 450)); }
            window.endStream();
            return {ok: true};
          }
          for (const piece of window.voice.pieces || ['São três da tar', 'de. Queres que eu veja mais alguma coisa?\n```js\nconsole.log(1)\n```\nDiz', '-me quando quiseres']) { window.appendStream(piece); await new Promise((r) => setTimeout(r, window.voice.gap || 30)); }
          window.endStream();
          return {ok: true};
        },
        speak_text: async (text) => { window.voice.said.push(text); return {ok: true, audio: window.voice.slow ? long : silence, text, seconds: 0.1, voice: 'pt_PT-tugao-medium'}; },
        enroll_owner_voice: async (audio) => { window.voice.taught = audio.length; window.voice.owner = {ready: true, reason: '', model: 'm', enrolled: true, stale: false, when: '30/12/2026 12:00', seconds: 18.5};
          return {ok: true, providers: [], projects: [], conversations: [], preferences: {voice_owner_only: true, voice_owner_level: 'normal'}, owner: window.voice.owner}; },
        verify_owner_voice: async (audio) => { window.voice.checked = (window.voice.checked || 0) + 1; return window.voice.mine ? {ok: true, match: true, score: 0.81, threshold: 0.46} : {ok: true, match: false, score: 0.12, threshold: 0.46, short: !!window.voice.short}; },
        forget_owner_voice: async () => { window.voice.owner = {ready: true, reason: '', model: 'm', enrolled: false, stale: false, when: '', seconds: 0};
          return {ok: true, providers: [], projects: [], conversations: [], preferences: {voice_owner_only: false}, owner: window.voice.owner}; },
        cancel_chat: async () => { window.voice.cancelled++; return {ok: true}; },
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.waitForFunction(() => document.querySelector('#context-label').textContent !== '—');
    const button = page.locator('#btn-voice-chat');
    assert.match(await button.getAttribute('title'), /Conversa por voz/);

    // sem a voz instalada: diz o que falta e não liga o microfone
    await button.click();
    await page.waitForSelector('#error-box:not(.hidden)');
    assert.match(await page.textContent('#error-box'), /Falta a voz/);
    assert.equal(await button.getAttribute('aria-pressed'), 'false');
    await page.evaluate(() => { document.querySelector('#error-box').classList.add('hidden'); window.voice.speech = true; });

    // ligada: escuta; um segundo de «fala» seguido de silêncio conta como uma frase que acaba sozinha
    await button.click();
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').getAttribute('aria-pressed') === 'true');
    assert.equal(await page.locator('#btn-voice').isDisabled(), true, 'o ditado fica desligado durante a conversa');
    assert.deepEqual(await page.evaluate(() => window.voice.prefs[0]), ['voice_reply', true]);
    assert.equal(await button.getAttribute('data-mode'), 'listening');
    await page.waitForTimeout(600);
    assert.equal(await page.evaluate(() => window.voice.heard.length), 0, 'em silêncio não transcreve nada');
    assert.equal(await page.evaluate(() => window.voice.warm), 1, 'ao ligar, aquece o Whisper uma vez');
    await page.evaluate(() => { window.voice.tone.value = 0.5; });
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'hearing');
    await page.waitForTimeout(900);
    assert.equal(await page.evaluate(() => window.voice.heard.length), 0, 'enquanto falas não corta a frase');
    await page.evaluate(() => { window.voice.tone.value = 0; });
    await page.waitForFunction(() => window.voice.chats.length >= 1, null, {timeout: 20000});
    const heard = await page.evaluate(() => window.voice.heard[0]);
    assert.equal(heard.fast, true, 'a conversa usa a transcrição rápida');
    assert.equal(heard.language, 'pt');
    assert.ok(heard.size > 2000, 'chegou áudio');
    assert.equal(await page.evaluate(() => window.voice.chats[0]), 'Que horas são?', 'a frase é enviada sem carregar em nada');

    // confirma logo de forma natural (sem repetir o pedido à letra), e a seguir diz a resposta frase a frase, pela ordem, sem ler o bloco de código
    await page.waitForFunction(() => window.voice.said.length >= 3, null, {timeout: 20000});
    const said = [''].concat(await page.evaluate(() => window.voice.said.slice(0, 3)));
    assert.doesNotMatch(said[1], /deixa|instante|momento|comigo/i, 'a uma pergunta respondida depressa responde-se logo, sem «um instante» antes: ' + said[1]);
    // a confirmação pega no verbo do pedido, trata as perguntas de forma leve e não se repete duas vezes seguidas
    const acks = await page.evaluate(() => ['Verifica se o servidor está ligado', 'podes abrir-me o ficheiro de configuração', 'Olha, procura o erro no registo', 'Que horas são?', 'O projeto da rig', 'obrigado', 'Para tudo', 'Estás a ouvir-me', 'Consegues ouvir-me bem?'].map((t) => window.voiceAck(t)));
    assert.match(acks[0].now, /verificar/); assert.match(acks[1].now, /abrir/); assert.match(acks[2].now, /procurar/);
    // perguntas e conversa: nada na hora; só uma frase leve se a resposta demorar (o user ouviu «ok, deixa comigo» a «estás a ouvir-me?»)
    for (const k of [3, 4, 6, 7, 8]) { assert.equal(acks[k].now, undefined, 'sem confirmação imediata: ' + JSON.stringify(acks[k])); assert.match(acks[k].later, /deixa ver|um instante|deixa-me ver|momento|a ver isso/i); }
    assert.deepEqual(acks[5], {}, 'agradecimentos não levam confirmação nenhuma');
    const many = await page.evaluate(() => Array.from({length: 30}, () => window.voiceAck('verifica isto').now));
    assert.ok(many.every((p, i) => i === 0 || p !== many[i - 1]), 'nunca a mesma confirmação duas vezes seguidas');
    assert.ok(new Set(many).size >= 4, 'e varia');
    assert.deepEqual(said.slice(1), ['São três da tarde.', 'Queres que eu veja mais alguma coisa?', 'Diz-me quando quiseres']);

    // --- falar por cima da resposta ---
    const mode = () => page.evaluate(() => document.querySelector('#btn-voice-chat').dataset.mode);
    const speak = async (ms) => { await page.evaluate(() => { window.voice.tone.value = 0.5; }); await page.waitForTimeout(ms); await page.evaluate(() => { window.voice.tone.value = 0; }); };
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, {timeout: 20000});
    await page.evaluate(() => { window.voice.slow = true; });

    // 1) ruído por cima (não se percebe frase nenhuma): a voz pára para ouvir e depois continua; nada é cancelado
    await page.evaluate(() => { window.voice.replies = [{ok: true, text: 'Conta-me uma história.'}, {ok: false, error: 'Não percebi fala nenhuma na gravação.'}]; });
    let turn = await page.evaluate(() => window.voice.chats.length) + 1;
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length === n, turn, {timeout: 20000});
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'speaking', null, {timeout: 20000});
    await speak(700);
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'speaking' && window.voice.heard.length >= 3, null, {timeout: 20000});
    assert.equal(await page.evaluate(() => window.voice.cancelled), 0, 'ruído não cancela a resposta');
    assert.equal(await page.evaluate(() => window.voice.chats.length), turn, 'nem envia mensagem nenhuma');
    await page.waitForFunction((n) => window.voice.said.filter((text) => text.startsWith('Resposta ' + n + ' ')).length === 5, turn, {timeout: 20000});
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, {timeout: 30000});

    // 2) interrupção a sério (percebe-se a frase): cala-se, cancela o que estava a gerar e responde ao que foi dito
    await page.evaluate(() => { window.voice.replies = [{ok: true, text: 'Outra história.'}, {ok: true, text: 'Espera, muda de assunto.'}]; });
    turn = await page.evaluate(() => window.voice.chats.length) + 1;
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length === n, turn, {timeout: 20000});
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'speaking', null, {timeout: 20000});
    await speak(700);
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, turn, {timeout: 20000});
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'Espera, muda de assunto.', 'a tua frase segue como mensagem nova');
    assert.equal(await page.evaluate(() => window.voice.cancelled), 1, 'a resposta que estava a ser gerada foi cancelada');
    assert.ok(await page.evaluate((n) => window.voice.said.filter((text) => text.startsWith('Resposta ' + n + ' ')).length, turn) < 5, 'a resposta interrompida não é lida até ao fim');
    await page.waitForFunction((n) => window.voice.said.filter((text) => text.startsWith('Resposta ' + (n + 1) + ' ')).length === 5, turn, {timeout: 20000});
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, {timeout: 30000});
    assert.equal(await mode(), 'listening');
    await page.evaluate(() => { window.voice.slow = false; });

    // --- só responde quando é chamado pelo nome (Configurações → «Nome na conversa por voz») ---
    await page.evaluate(() => { state.preferences = Object.assign(state.preferences || {}, { agent_name: 'Zé' }); });
    // alguém a falar à volta, sem o nome: ouve-se, mas não se envia nada
    await page.evaluate(() => { window.voice.replies = [{ ok: true, text: 'o jantar está pronto' }]; });
    let kept = await page.evaluate(() => window.voice.chats.length);
    let heardBefore = await page.evaluate(() => window.voice.heard.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.heard.length > n, heardBefore, { timeout: 20000 });
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.length), kept, 'sem o nome, o que se ouve é ignorado');
    // chamado pelo nome (sem acento nem vírgula): responde, e a mensagem vai sem o nome
    await page.evaluate(() => { window.voice.replies = [{ ok: true, text: 'ze que horas sao' }]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'que horas sao', 'o nome é tirado antes de enviar');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // chamado só pelo nome e com pausa: fica à escuta e a frase seguinte (já sem o nome) conta como pergunta
    await page.evaluate(() => { state.preferences.voice_listen_seconds = 8; window.voice.replies = [{ ok: true, text: 'ze' }, { ok: true, text: 'estou a ouvir musica' }]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    heardBefore = await page.evaluate(() => window.voice.heard.length);
    await speak(900);   // só «Zé»
    await page.waitForFunction((n) => window.voice.heard.length > n, heardBefore, { timeout: 20000 });
    await page.waitForFunction(() => document.querySelector('#chat-status').textContent.includes('Diz a tua pergunta'), null, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.length), kept, 'só o nome não envia nada; fica à escuta');
    await speak(900);   // a pergunta, sem repetir o nome
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'estou a ouvir musica', 'dentro da janela de escuta, a pergunta é enviada sem o nome');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // a pergunta dita enquanto o nome ainda está a ser transcrito (pausa de ~2 s do user, 30/12): não se perde nem fica cortada
    await page.evaluate(() => { window.voice.replies = [{ ok: true, text: 'ze', delay: 2600 }, { ok: true, text: 'liga a luz da sala' }]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    heardBefore = await page.evaluate(() => window.voice.heard.length);
    const whole = await page.evaluate(() => window.voice.heard.at(-1).size);   // tamanho de uma frase de 900 ms apanhada inteira
    await speak(900);   // só «Zé»
    await page.waitForFunction((n) => window.voice.heard.length > n, heardBefore, { timeout: 20000 });   // a transcrição do nome começou (e demora)
    await page.waitForTimeout(800);   // a frase do nome fecha (0,9 s de silêncio) e a transcrição dela ainda corre
    await speak(900);   // a pergunta, a meio da transcrição do nome
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'liga a luz da sala', 'a pergunta dita durante a transcrição do nome é enviada');
    assert.ok(await page.evaluate(() => window.voice.heard.at(-1).size) > whole * 0.8, 'e chega inteira, sem o início cortado');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // nome desligado nas Configurações (o nome fica guardado): responde sem ser chamado
    await page.evaluate(() => { state.preferences.voice_use_name = false; window.voice.replies = [{ ok: true, text: 'que dia é hoje' }]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'que dia é hoje', 'com o nome desligado, responde sem ser chamado');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    await page.evaluate(() => { state.preferences.agent_name = ''; delete state.preferences.voice_use_name; });

    // --- fim de fala adaptável: a frase começa a ser transcrita antes de fechar, e o texto diz quanto esperar ---
    assert.deepEqual(await page.evaluate(() => ['Verifica o servidor.', 'verifica o ficheiro de.', 'Abre a pasta e', 'Quero ver isto,', 'Que horas são?', ''].map(window.voiceLooksFinished)), ['done', 'open', 'open', 'open', 'done', '']);
    // uma frase normal: transcreve-se UMA vez (a antecipada é aproveitada) e envia-se
    await page.evaluate(() => { window.voice.replies = [{ ok: true, text: 'Mostra o estado do servidor.' }]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    heardBefore = await page.evaluate(() => window.voice.heard.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.heard.length), heardBefore + 1, 'a frase é transcrita uma só vez');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // frase que ficou a meio («…o ficheiro de»): espera por ti em vez de enviar; continuas e vai tudo junto, num só pedido
    await page.evaluate(() => { window.voice.replies = [{ ok: true, text: 'Verifica o ficheiro de.' }, { ok: true, text: 'Verifica o ficheiro de configuração da rig.' }]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    await speak(900);
    await page.waitForTimeout(1300);   // mais do que os 0,9 s de antes: dantes já tinha sido enviada cortada
    assert.equal(await page.evaluate(() => window.voice.chats.length), kept, 'frase a meio não é enviada ao fim de 0,9 s');
    assert.equal(await mode(), 'hearing', 'continua a ouvir-te');
    await speak(900);   // o resto da frase
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, { timeout: 20000 });
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'Verifica o ficheiro de configuração da rig.', 'a frase vai inteira, num só pedido');
    await page.waitForTimeout(2500);
    assert.equal(await page.evaluate(() => window.voice.chats.length), kept + 1, 'e não há um segundo envio');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // pedido de ação: confirma logo com o verbo; pergunta com resposta demorada: só ao fim de uns segundos diz «um instante»
    await page.evaluate(() => { window.voice.pieces = [' ', 'O servidor está ligado. ']; window.voice.gap = 300; window.voice.replies = [{ ok: true, text: 'Verifica se o servidor está ligado' }]; });
    let mark = await page.evaluate(() => window.voice.said.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.said.length >= n + 2, mark, { timeout: 20000 });
    assert.match(await page.evaluate((n) => window.voice.said[n], mark), /verificar/, 'pedido de ação leva a confirmação com o verbo, logo');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    await page.evaluate(() => { window.voice.pieces = [' ', 'Estou sim, a ouvir-te bem. ']; window.voice.gap = 5000; window.voice.replies = [{ ok: true, text: 'Estás a ouvir-me' }]; });
    mark = await page.evaluate(() => window.voice.said.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length > 0 && window.voice.chats.at(-1) === 'Estás a ouvir-me', mark, { timeout: 20000 });
    await page.waitForTimeout(2500);
    assert.equal(await page.evaluate(() => window.voice.said.length), mark, 'nos primeiros segundos não diz nada: espera pela resposta');
    await page.waitForFunction((n) => window.voice.said.length >= n + 2, mark, { timeout: 20000 });
    const slowSaid = await page.evaluate((n) => window.voice.said.slice(n), mark);
    assert.match(slowSaid[0], /deixa ver|um instante|deixa-me ver|momento|a ver isso/i, 'a resposta demorou: avisa que está a tratar');
    assert.equal(slowSaid[1], 'Estou sim, a ouvir-te bem.');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // o modelo já começou a escrever (ainda sem frase completa): a resposta vem aí, não se diz «um instante» por cima
    await page.evaluate(() => { window.voice.pieces = ['Estou sim', ', a ouvir-te muito bem. ']; window.voice.gap = 4500; window.voice.replies = [{ ok: true, text: 'Consegues ouvir-me' }]; });
    mark = await page.evaluate(() => window.voice.said.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.said.length >= n + 1, mark, { timeout: 20000 });
    await page.waitForTimeout(600);
    assert.deepEqual(await page.evaluate((n) => window.voice.said.slice(n), mark), ['Estou sim, a ouvir-te muito bem.'], 'com texto do modelo a chegar, só se ouve a resposta');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });
    // resposta que demora a chegar ao ponto final: com a voz parada, diz-se logo a primeira oração (até à vírgula)
    await page.evaluate(() => { window.voice.pieces = ['Depois de ver com calma o registo do servidor, ', 'encontrei o erro na linha doze. ']; window.voice.gap = 900; window.voice.replies = [{ ok: true, text: 'obrigado' }]; });
    const saidBefore = await page.evaluate(() => window.voice.said.length);
    await speak(900);
    await page.waitForFunction((n) => window.voice.said.length >= n + 2, saidBefore, { timeout: 20000 });
    assert.deepEqual(await page.evaluate((n) => window.voice.said.slice(n), saidBefore), ['Depois de ver com calma o registo do servidor,', 'encontrei o erro na linha doze.'], 'a primeira oração é dita sem esperar pelo ponto final');
    await page.evaluate(() => { delete window.voice.pieces; delete window.voice.gap; });
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, { timeout: 20000 });

    // desligar: liberta o microfone e o modelo deixa de estar em modo voz
    await button.click();
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').getAttribute('aria-pressed') === 'false');
    assert.equal(await page.locator('#btn-voice').isDisabled(), false);
    assert.deepEqual(await page.evaluate(() => window.voice.prefs.at(-1)), ['voice_reply', false]);
    const chats = await page.evaluate(() => window.voice.chats.length);
    await page.evaluate(() => { window.voice.tone.value = 0.5; });
    await page.waitForTimeout(2000);
    assert.equal(await page.evaluate(() => window.voice.chats.length), chats, 'desligada, não envia mais nada');
    // Configurações: escolher a voz entre as instaladas diz uma frase de exemplo com a voz nova
    await page.click('#btn-settings');
    // (desde 26/11 o seletor junta às vozes Piper instaladas as duas vozes naturais do Edge, que são online)
    await page.waitForFunction(() => document.querySelectorAll('#voice-name-select option').length === 4);
    assert.deepEqual((await page.locator('#voice-name-select option').allTextContents()).slice(0, 2), ['miro (Portugal)', 'tugao (Portugal)']);
    assert.deepEqual(await page.locator('#voice-name-select option').evaluateAll((nodes) => nodes.slice(2).map((n) => n.value)), ['edge:pt-PT-RaquelNeural', 'edge:pt-PT-DuarteNeural']);
    assert.equal(await page.inputValue('#voice-name-select'), 'pt_PT-miro-medium');
    const before = await page.evaluate(() => window.voice.said.length);
    await page.selectOption('#voice-name-select', 'pt_PT-tugao-medium');
    await page.waitForFunction((count) => window.voice.said.length > count, before);
    assert.deepEqual(await page.evaluate(() => window.voice.prefs.at(-1)), ['voice_name', 'pt_PT-tugao-medium']);
    assert.match(await page.evaluate(() => window.voice.said.at(-1)), /Esta é a voz/);
    await page.selectOption('#voice-tone-select', 'profunda');
    await page.waitForFunction(() => window.voice.prefs.at(-1)[0] === 'voice_tone');
    // desligar o nome: guarda a preferência e os campos do nome ficam inativos
    assert.equal(await page.locator('#voice-use-name').isChecked(), true, 'por omissão o nome está em uso');
    await page.uncheck('#voice-use-name');
    await page.waitForFunction(() => window.voice.prefs.at(-1)[0] === 'voice_use_name');
    assert.deepEqual(await page.evaluate(() => window.voice.prefs.at(-1)), ['voice_use_name', false]);
    assert.equal(await page.locator('#agent-name-input').isDisabled(), true, 'com o nome desligado, o campo do nome fica inativo');
    await page.check('#voice-use-name');
    await page.waitForFunction(() => window.voice.prefs.at(-1)[1] === true);

    // --- só a minha voz: ensinar nas Configurações, e depois a conversa ignora as outras vozes sem as transcrever ---
    assert.equal(await page.locator('#owner-voice-only').isDisabled(), true, 'sem voz ensinada, a opção não se pode ligar');
    assert.match(await page.textContent('#owner-voice-status'), /Ainda não ensinaste/);
    await page.click('#btn-owner-voice-teach');
    await page.waitForFunction(() => /A gravar/.test(document.querySelector('#owner-voice-status').textContent), null, {timeout: 10000});
    assert.equal(await page.locator('#owner-voice-read').isVisible(), true, 'mostra o texto para ler');
    await page.waitForFunction(() => window.voice.taught > 0, null, {timeout: 40000});
    await page.waitForFunction(() => /Voz ensinada a 30\/12\/2026/.test(document.querySelector('#owner-voice-status').textContent));
    assert.ok(await page.evaluate(() => window.voice.taught) > 300000, 'seguiu a gravação inteira (uns 20 s)');
    assert.equal(await page.locator('#owner-voice-only').isChecked(), true, 'ensinar liga «só a minha voz»');
    assert.equal(await page.locator('#btn-owner-voice-forget').isVisible(), true);
    await page.selectOption('#owner-voice-level', 'exigente');
    await page.waitForFunction(() => window.voice.prefs.at(-1)[0] === 'voice_owner_level');
    await page.evaluate(() => { state.preferences = Object.assign(state.preferences || {}, {voice_owner_only: true, voice_owner_level: 'exigente'}); });
    await page.click('#settings-close');
    await button.click();
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening');
    await page.evaluate(() => { window.voice.tone.value = 0; });
    await page.waitForTimeout(1500);   // o ruído de fundo assenta depois do tom que ficou ligado
    kept = await page.evaluate(() => window.voice.chats.length);
    heardBefore = await page.evaluate(() => window.voice.heard.length);
    await speak(900);   // outra pessoa
    await page.waitForFunction(() => window.voice.checked === 1, null, {timeout: 20000});
    await page.waitForFunction(() => /Outra voz \(semelhança 0,12\)/.test(document.querySelector('#chat-status').textContent), null, {timeout: 20000});
    assert.equal(await page.evaluate(() => window.voice.heard.length), heardBefore, 'a voz de outra pessoa nem chega a ser transcrita');
    assert.equal(await page.evaluate(() => window.voice.chats.length), kept, 'nem é enviada');
    await page.evaluate(() => { window.voice.mine = true; window.voice.replies = [{ok: true, text: 'Sou eu, que horas são?'}]; });
    await speak(900);   // a minha voz, sem nome nenhum
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, {timeout: 20000});
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'Sou eu, que horas são?', 'a minha voz é transcrita e enviada sem precisar de nome');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, {timeout: 20000});
    // com nome e «só a minha voz»: o nome sozinho é curto demais para reconhecer a voz — abre a escuta na mesma,
    // e é a pergunta a seguir que é comparada; uma frase curta que não seja o nome continua ignorada
    await page.evaluate(() => { state.preferences.agent_name = 'Zé'; window.voice.mine = false; window.voice.short = true; window.voice.replies = [{ok: true, text: 'olá'}]; });
    kept = await page.evaluate(() => window.voice.chats.length);
    await speak(900);
    await page.waitForFunction(() => /Outra voz — ignorada/.test(document.querySelector('#chat-status').textContent), null, {timeout: 20000});
    assert.equal(await page.evaluate(() => window.voice.chats.length), kept, 'frase curta de voz não reconhecida que não é o nome: ignorada');
    await page.evaluate(() => { window.voice.replies = [{ok: true, text: 'Zé.'}]; });
    await speak(900);
    await page.waitForFunction(() => document.querySelector('#chat-status').textContent.includes('Diz a tua pergunta'), null, {timeout: 20000});
    await page.evaluate(() => { window.voice.mine = true; window.voice.short = false; window.voice.replies = [{ok: true, text: 'acende a luz'}]; });
    await speak(900);
    await page.waitForFunction((n) => window.voice.chats.length === n + 1, kept, {timeout: 20000});
    assert.equal(await page.evaluate(() => window.voice.chats.at(-1)), 'acende a luz', 'o nome sozinho abre a escuta mesmo sem voz reconhecida; a pergunta é que é verificada');
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').dataset.mode === 'listening', null, {timeout: 20000});
    await page.evaluate(() => { state.preferences.agent_name = ''; });
    await button.click();
    await page.waitForFunction(() => document.querySelector('#btn-voice-chat').getAttribute('aria-pressed') === 'false');
    await page.click('#btn-settings');
    await page.click('#btn-owner-voice-forget');
    await page.waitForFunction(() => /Ainda não ensinaste/.test(document.querySelector('#owner-voice-status').textContent));
    assert.equal(await page.locator('#owner-voice-only').isChecked(), false);
    assert.deepEqual(errors, []);
    console.log('PASS: voice chat — owner voice (teach, ignore other voices untranscribed, answer mine, forget), missing voice, hands-free turn, fast transcription, sentence-by-sentence speech without code, noise does not cancel the answer, a real interruption cancels and answers, wake word, listening window after the name, stop, voice and tone pickers');
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exit(1); });
