"use strict";
// Conversa por voz: o microfone fica aberto, a app percebe sozinha quando acabaste de falar, transcreve (Whisper local),
// envia a mensagem e lê a resposta em voz alta frase a frase (Piper local). Falar por cima interrompe a resposta:
// primeiro a voz só pára para te ouvir; se disseste alguma coisa que se perceba, a resposta em curso é cancelada e a tua
// frase segue como mensagem nova; se foi ruído (ou o eco das colunas), a resposta continua de onde ia.
// Se houver um nome definido (Configurações → Aparência → «Só responder quando o chamo pelo nome»), o agente só responde quando é
// chamado por ele no início da frase («Zé, verifica isto»); o resto do que ouve é ignorado, para não se baralhar com
// outras pessoas a falar à volta. Sem nome, responde a tudo (como antes). Se só disseres o nome e fizeres uma pausa,
// fica à escuta uns segundos (Configurações → «Escuta após o nome») à espera da pergunta — a frase seguinte conta como
// pergunta sem teres de repetir o nome.
// Com «Só responder à minha voz» (Configurações → Aparência), cada frase é primeiro comparada com a voz que ensinaste
// (modelo local): se não for a tua, é ignorada sem ser transcrita e sem interromper a resposta. O nome passa a ser opcional.
// Nada sai do PC além do texto que já ia para o modelo de chat. Tudo dentro de uma função: não acrescenta nomes globais.
(() => {
  const button = document.querySelector('#btn-voice-chat');
  const composer = document.querySelector('#composer');
  const dictation = document.querySelector('#btn-voice');
  if (!button || !composer) return;
  const RATE = 16000, FRAME = 2048;
  const QUIET_END = 0.9;      // segundos de silêncio que fecham a frase (quando não se sabe mais nada)
  // Fim de fala adaptável (ideia do RealtimeVoiceChat, 30/12): ao fim de QUIET_EARLY de silêncio a frase começa já a ser
  // transcrita. Se continuares calado, a transcrição está adiantada (ou pronta) quando a frase fecha; e o texto diz
  // quanto esperar — frase que parece acabada fecha mais cedo, frase a meio («…o ficheiro de») espera mais por ti.
  const QUIET_EARLY = 0.45, QUIET_DONE = 0.7, QUIET_OPEN = 2.0;
  const MIN_SPEECH = 0.35;    // menos do que isto é um estalido, não fala
  const MAX_SPEECH = 90;
  const IDLE = 'Conversa por voz: falas e a app responde em voz alta (tudo local, o áudio não sai do PC)';
  const LABELS = {
    listening: 'À escuta… fala quando quiseres.', hearing: 'A ouvir-te…', understanding: 'A perceber o que disseste…',
    thinking: 'A pensar…', speaking: 'A falar… fala por cima para interromper.',
  };
  let mode = 'off';
  let mic = null;
  let frameSeconds = FRAME / RATE;
  let noise = 0.004, loudRun = 0, quiet = 0, spoken = 0;
  let recent = [], taken = [];
  let generation = 0;         // muda a cada interrupção: o que era da resposta anterior é deitado fora
  let pending = '', inCode = false;
  let synth = Promise.resolve(), player = Promise.resolve(), waiting = 0, current = null, turns = 0, warned = false;
  let held = false, interrupting = false, muted = false, resumers = [];
  let awakeUntil = 0;   // enquanto > agora, a próxima frase conta como pergunta mesmo sem o nome (chamaste há pouco)
  let awakeTimer = null;
  const capturing = () => mode === 'hearing' && spoken > 0;   // há uma frase a ser apanhada agora: não se lhe mexe no estado
  const useName = () => !(state.preferences && state.preferences.voice_use_name === false);
  let early = null, listenRun = 0;   // transcrição antecipada da frase que está a ser ouvida
  let transcribing = false, queued = null;   // uma transcrição de cada vez; a frase seguinte espera em vez de se perder
  let owner = null, ownerWarned = false;      // estado do reconhecimento da voz do dono (get_voice_input().owner)
  const ownerGate = () => !!(state.preferences && state.preferences.voice_owner_only && owner && owner.ready && owner.enrolled);

  const language = () => { try { return localStorage.getItem('voiceLanguage') || 'pt'; } catch (e) { return 'pt'; } };
  // Segundos que o agente fica à escuta depois de ser chamado pelo nome (Configurações → «Escuta após o nome»).
  const listenWindowMs = () => { const s = Number(state.preferences && state.preferences.voice_listen_seconds); return (s >= 2 ? s : 12) * 1000; };

  function paint(next) {
    mode = next;
    const on = next !== 'off';
    button.classList.toggle('active', on);
    button.classList.toggle('hearing', next === 'hearing');
    button.classList.toggle('speaking', next === 'speaking');
    button.setAttribute('aria-pressed', on ? 'true' : 'false');
    button.dataset.mode = next;
    button.title = on ? 'Terminar a conversa por voz' : IDLE;
    if (dictation) dictation.disabled = on;
    if (on) { el.status.className = 'status'; el.status.textContent = LABELS[next] || ''; }
  }

  /* ---------- falar ---------- */
  function stopSpeech() {
    generation++;
    clearTimeout(fillerTimer);
    pending = ''; inCode = false; waiting = 0; held = false;
    const sound = current;
    current = null;
    if (sound) { try { sound.pause(); } catch (e) { /* já parado */ } if (sound.finish) sound.finish(); }
    for (const go of resumers.splice(0)) go();
  }

  // Interrupção por confirmar: a voz pára onde está, sem deitar nada fora.
  function hold() {
    held = true;
    if (current) { try { current.pause(); } catch (e) { /* já parado */ } }
  }

  // Afinal não era contigo: continua a dizer de onde ia.
  function release() {
    held = false;
    for (const go of resumers.splice(0)) go();
    if (current) current.play().catch(() => {});
  }

  function play(audio, mine, mime) {
    return new Promise(async (resolve) => {
      if (held) await new Promise((go) => resumers.push(go));   // à espera de saber se foste tu a interromper
      if (mine !== generation || mode === 'off') return resolve();
      const sound = new Audio('data:' + (mime || 'audio/wav') + ';base64,' + audio);
      current = sound;
      let over = false;
      const done = () => { if (over) return; over = true; if (current === sound) current = null; resolve(); };
      sound.onended = done; sound.onerror = done; sound.finish = done;
      sound.onpause = () => { if (!(held && current === sound)) done(); };   // em pausa por interrupção: fica à espera
      if (mode === 'thinking' || mode === 'listening') paint('speaking');
      sound.play().catch(() => {
        if (!warned) { warned = true; showError('A janela não deixou tocar o som da resposta.'); }
        done();
      });
    });
  }

  // Antes de o Piper ler, normaliza para soar bem: horas (20h30 → "20 horas e 30 minutos"), unidades e símbolos.
  function forSpeech(text) {
    return text
      .replace(/(\d{1,2})\s*h\s*(\d{2})\s*m?\b/gi, "$1 horas e $2 minutos")
      .replace(/(\d{1,2})\s*h(?![\wáéíóúâêôãõ])/gi, "$1 horas")
      .replace(/(\d{1,3})\s*min\b/gi, "$1 minutos")
      .replace(/(\d{1,3})\s*%/g, "$1 por cento")
      .replace(/(\d+)\s*(?:º|°)\s*C\b/gi, "$1 graus")
      .replace(/(\d+)\s*km\/h\b/gi, "$1 quilómetros por hora")
      .replace(/(\d+)\s*km\b/gi, "$1 quilómetros")
      .replace(/(\d+)\s*kg\b/gi, "$1 quilos")
      .replace(/(\d+)\s*€/g, "$1 euros")
      .replace(/€\s*(\d+)/g, "$1 euros");
  }

  function say(text) {
    const mine = generation;
    waiting++;
    const audio = synth.then(async () => {
      if (mine !== generation || mode === 'off') return null;
      const result = await call('speak_text', forSpeech(text));
      if (!result.ok) { if (!warned) { warned = true; showError(result.error); } return null; }
      return result.audio ? { audio: result.audio, mime: result.mime || 'audio/wav' } : null;
    }).catch(() => null);
    synth = audio;
    player = player.then(async () => {
      const data = await audio;
      if (data) await play(data.audio, mine, data.mime);
      if (mine === generation) { waiting = Math.max(0, waiting - 1); settle(); }
    });
  }

  // Corta o texto que vai chegando em frases; o que está dentro de um bloco de código não se lê.
  function feed(text, flush) {
    if (mode === 'off') return;
    pending += text;
    for (;;) {
      const match = /^([\s\S]*?(?:[.!?…:;](?=\s)|\n))/.exec(pending);
      let piece;
      // Voz parada e ainda sem frase completa: começa já pela primeira oração (até à vírgula), para não ficar calado
      // à espera do ponto final. Só quando não há nada a tocar nem em fila, para não picar as frases a meio da resposta.
      const clause = !match && !flush && !inCode && waiting === 0 && !current ? /^([^`\n]{28,}?,(?=\s))/.exec(pending) : null;
      if (match && (match[1].trim().length >= 12 || match[1].includes('\n'))) piece = match[1];
      else if (clause) piece = clause[1];
      else if (flush && pending) piece = pending;
      else if (!flush && pending.length > 320) piece = pending.slice(0, pending.lastIndexOf(' ', 320) + 1 || 320);
      else break;
      pending = pending.slice(piece.length);
      const fences = (piece.match(/```/g) || []).length;
      const skip = inCode || fences > 0;
      if (fences % 2) inCode = !inCode;
      if (!skip && /[\p{L}\p{N}]/u.test(piece)) { answered = true; say(piece.trim()); }
    }
  }

  function settle() {
    if (mode === 'off' || mode === 'hearing' || mode === 'understanding') return;
    if (waiting > 0 || current) { if (mode !== 'speaking' && current) paint('speaking'); return; }
    paint(turns > 0 || chatBusy ? 'thinking' : 'listening');
  }

  /* ---------- ouvir ---------- */
  function wavBase64(samples) {
    const bytes = new Uint8Array(44 + samples.length * 2), view = new DataView(bytes.buffer);
    const text = (at, value) => { for (let i = 0; i < value.length; i++) bytes[at + i] = value.charCodeAt(i); };
    text(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); text(8, 'WAVE'); text(12, 'fmt ');
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, RATE, true);
    view.setUint32(28, RATE * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, 'data'); view.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i++) {
      const value = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(44 + i * 2, value < 0 ? value * 32768 : value * 32767, true);
    }
    let binary = '';
    for (let i = 0; i < bytes.length; i += 32768) binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
    return btoa(binary);
  }

  function resample(samples, from) {
    if (from === RATE) return samples;
    const out = new Float32Array(Math.floor(samples.length * RATE / from)), step = from / RATE;
    for (let i = 0; i < out.length; i++) {
      const at = i * step, low = Math.floor(at), high = Math.min(low + 1, samples.length - 1);
      out[i] = samples[low] + (samples[high] - samples[low]) * (at - low);
    }
    return out;
  }

  function onFrame(frame) {
    if (mode === 'off') return;   // durante a transcrição (understanding) continua a ouvir, para não perder a frase a seguir ao nome
    let sum = 0;
    for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
    const level = Math.sqrt(sum / frame.length);
    // enquanto a app fala, o limiar sobe: o eco das colunas não deve contar como interrupção
    const threshold = Math.max(0.012, noise * 3.5) * (mode === 'speaking' ? 2.5 : 1);
    const loud = level > threshold;
    if (mode !== 'hearing') {
      if (!loud) noise = noise * 0.95 + level * 0.05;
      recent.push(frame);
      if (recent.length > 4) recent.shift();
      loudRun = loud ? loudRun + 1 : 0;
      const needed = mode === 'listening' ? 2 : 3;   // interromper pede um pouco mais de certeza
      if (loudRun >= needed) {
        if (mode !== 'listening' && mode !== 'understanding') { interrupting = true; hold(); }   // a falar durante uma transcrição não é interrupção, é a frase a seguir ao nome
        taken = recent.slice(); taken.at = Date.now(); recent = []; quiet = 0; spoken = loudRun * frameSeconds; loudRun = 0;
        paint('hearing');
      }
      return;
    }
    taken.push(frame);
    if (loud) { quiet = 0; spoken += frameSeconds; dropEarly(); } else quiet += frameSeconds;   // voltaste a falar: a antecipada já não serve
    if (!early && !transcribing && quiet >= QUIET_EARLY && spoken >= MIN_SPEECH) startEarly();
    const limit = early && early.verdict === 'open' ? QUIET_OPEN : early && early.verdict === 'done' ? QUIET_DONE : QUIET_END;
    if (quiet >= limit || taken.length * frameSeconds >= MAX_SPEECH) finishUtterance();
  }

  // O que se ouviu não era uma frase: se a app estava a responder, continua; senão volta a escutar.
  function carryOn() {
    if (capturing()) return;   // já estás a dizer a frase seguinte: repintar aqui deitava fora o início dela
    if (interrupting) { interrupting = false; release(); }
    paint(current || waiting > 0 ? 'speaking' : chatBusy || turns > 0 ? 'thinking' : 'listening');
  }

  // Tira acentos e pontuação para comparar o que se ouviu com o nome, à prova dos tremidos da transcrição.
  const bare = (word) => word.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
  // Dist\u00e2ncia de edi\u00e7\u00e3o at\u00e9 1 (barata): true se 'a' e 'b' diferem por \u22641 inser\u00e7\u00e3o/remo\u00e7\u00e3o/troca de letra.
  function near(a, b) {
    if (a === b) return true;
    const la = a.length, lb = b.length;
    if (Math.abs(la - lb) > 1) return false;
    let i = 0;
    while (i < la && i < lb && a[i] === b[i]) i++;
    if (la === lb) return a.slice(i + 1) === b.slice(i + 1);                      // troca de uma letra
    return la > lb ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);  // uma letra a mais/menos
  }
  // Uma palavra ouvida corresponde a um peda\u00e7o do nome? Tolera os tremidos do Whisper sem abrir a porta a falsos positivos.
  function tokenMatch(heard, want) {
    if (!heard) return false;
    if (heard === want) return true;
    if (want.length <= 3 || heard.length < 3) return false;              // nomes/palavras curtas: s\u00f3 exato
    if (heard.startsWith(want) || want.startsWith(heard)) return true;   // miro/mirou, tugao/tugaozinho
    return near(heard, want);                                           // uma letra trocada
  }
  // Decide o que fazer com o que se ouviu: {send} para enviar como mensagem, {wait} para abrir a janela de escuta
  // (chamaste só pelo nome), ou null para ignorar (não é contigo).
  function addressed(text, at) {
    const name = ((state.preferences && state.preferences.agent_name) || "").trim();
    if (!name || !useName()) return { send: text };
    const wanted = name.split(/\s+/).map(bare).filter(Boolean);
    if (!wanted.length) return { send: text };
    const tokens = text.trim().split(/\s+/), low = tokens.map(bare);
    for (let start = 0; start < Math.min(3, tokens.length); start++) {   // o nome pode vir até à 3.ª palavra (fillers/tremidos)
      if (wanted.every((w, k) => tokenMatch(low[start + k], w))) {
        const rest = tokens.slice(start + wanted.length).join(" ").replace(/^[\s,.:;!?…-]+/, "").trim();
        if (rest) return { send: rest };            // nome e pergunta na mesma frase
        openWindow();   // só disseste o nome: fica à escuta da pergunta
        return { wait: true };
      }
    }
    // Chamaste pelo nome há pouco: conta a hora a que COMEÇASTE a frase, não a hora a que a transcrição acabou
    // (uma pergunta comprida ou uma transcrição lenta não podem fechar a janela a meio).
    if (awakeUntil > 0 && (at || Date.now()) < awakeUntil) return { send: text };
    return null;
  }
  // Abre a janela de escuta e, quando ela acabar sem pergunta, tira o «Sim?» do estado.
  function openWindow() {
    const ms = listenWindowMs();
    awakeUntil = Date.now() + ms;
    clearTimeout(awakeTimer);
    awakeTimer = setTimeout(() => {
      if (!awakeUntil || Date.now() < awakeUntil) return;
      if (capturing() || transcribing) { awakeTimer = setTimeout(() => { awakeUntil = 0; if (mode === 'listening') el.status.textContent = LABELS.listening; }, 4000); return; }
      awakeUntil = 0;
      if (mode === 'listening') el.status.textContent = LABELS.listening;
    }, ms + 50);
  }

  // Agradecimentos, saudações e respostas curtas sociais não levam o «vou já tratar disso» — respondem-se logo
  // (senão dizia primeiro «vou já tratar disso» e só depois «de nada»).
  function smallTalk(text) {
    const t = text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z\s]/g, " ").trim();
    if (!t || t.split(/\s+/).length > 4) return false;   // frase com alguma dimensão é um pedido, não conversa de circunstância
    return /\b(obrigad[oa]|obrigadao|de nada|adeus|ate (logo|ja|amanha|depois)|bom dia|boa (tarde|noite)|ola|oi|tudo bem|otim[oa]|boa|fixe|perfeito|esta bem|okay|ok|sim|nao|claro|combinado|valeu|boa noite)\b/.test(t);
  }

  // A confirmação dita logo a seguir ao pedido (útil quando estás longe do PC). Pedido do user (30/12): em vez de
  // «vou ver e já te digo» para tudo, responder como uma pessoa — pegando no verbo do pedido («verifica…» → «Vou
  // verificar»), com uma frase leve para as perguntas, e sem repetir a mesma duas vezes seguidas. Tudo local e
  // imediato: não se pergunta nada ao modelo.
  const VERBS = {   // imperativo (como se diz) → infinitivo (como se confirma); sem acentos
    ve: 'ver', verifica: 'verificar', confirma: 'confirmar', procura: 'procurar', pesquisa: 'pesquisar', encontra: 'procurar',
    abre: 'abrir', fecha: 'fechar', cria: 'criar', faz: 'fazer', mostra: 'mostrar', explica: 'explicar', le: 'ler',
    escreve: 'escrever', corrige: 'corrigir', arranja: 'arranjar', resolve: 'resolver', instala: 'instalar', testa: 'testar',
    corre: 'correr', executa: 'executar', analisa: 'analisar', compila: 'compilar', apaga: 'apagar', remove: 'remover',
    envia: 'enviar', manda: 'mandar', guarda: 'guardar', grava: 'gravar', liga: 'ligar', desliga: 'desligar', muda: 'mudar',
    altera: 'alterar', adiciona: 'adicionar', acrescenta: 'acrescentar', resume: 'resumir', traduz: 'traduzir',
    lista: 'listar', compara: 'comparar', calcula: 'calcular', conta: 'contar', mede: 'medir', atualiza: 'atualizar',
    descarrega: 'descarregar', prepara: 'preparar', organiza: 'organizar', limpa: 'limpar', revê: 'rever', reve: 'rever',
    gera: 'gerar', desenha: 'desenhar', constroi: 'construir', publica: 'publicar', copia: 'copiar', move: 'mover',
    renomeia: 'renomear', melhora: 'melhorar', simplifica: 'simplificar', otimiza: 'otimizar', investiga: 'investigar',
    descobre: 'descobrir', experimenta: 'experimentar', tenta: 'tentar', continua: 'continuar', acaba: 'acabar', termina: 'terminar',
    reinicia: 'reiniciar', inicia: 'iniciar', arranca: 'arrancar', para: null,
  };
  const WITH_VERB = ['Vou {v}, um instante.', 'Certo, vou {v}.', 'Ok, vou já {v}.', 'Deixa-me {v}, já te digo.', 'Vou {v} e já te digo.'];
  const QUESTION = ['Deixa ver.', 'Um instante.', 'Hmm, deixa-me ver.', 'Só um momento.', 'Estou a ver isso.'];
  let lastAck = '';
  let fillerTimer = null, answered = false;   // «um instante» só se a resposta demorar; answered = já se disse algo desta resposta
  const FILLER_AFTER = 3500;                  // ms sem resposta falada até se dizer que se está a tratar do assunto
  const pick = (pool) => { const choices = pool.filter((p) => p !== lastAck); lastAck = choices[Math.floor(Math.random() * choices.length)]; return lastAck; };
  // Devolve {now} para dizer já (pedido de ação, com o verbo) ou {later} para dizer só se a resposta demorar (perguntas e
  // conversa: uma pessoa responde logo, não diz «deixa comigo» a «estás a ouvir-me?» — reparo do user, 30/12).
  function ack(command) {
    if (smallTalk(command)) return {};
    const plain = command.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    let words = plain.replace(/[^a-z\s-]/g, ' ').trim().split(/\s+/).filter(Boolean);
    while (words.length > 1 && /^(olha|entao|agora|ora|bem|ok|e|o|por|favor|se|faz|fazes|amigo|ja)$/.test(words[0]) && !(words[0] === 'faz' && words[1] !== 'favor')) words.shift();
    let verb = null;
    const clean = (w) => (w || '').replace(/-(me|te|lhe|nos|o|a|os|as|mo|ma)$/, '');
    if (/^(podes|pode|consegues|podias|poderias|da|queres|vais|tenta)$/.test(words[0])) {   // «podes verificar…», «consegues abrir…»
      const next = clean(words[1] === 'me' || words[1] === 'la' ? words[2] : words[1]);
      if (/^[a-z]{2,}(ar|er|ir|or)$/.test(next) && !/^(por|favor|ser|ter|estar|ir|haver|dizer|dar|saber|ouvir|escutar|perceber|entender|compreender|falar|responder|ajudar|ver)$/.test(next)) verb = next;
    } else {
      const found = VERBS[clean(words[0])];
      if (found) verb = found;
    }
    if (verb) return { now: pick(WITH_VERB.map((t) => t.replace('{v}', verb))) };
    return { later: pick(QUESTION) };
  }
  window.voiceAck = ack;   // para o ensaio de interface

  // Uma transcrição de cada vez (o servidor não aceita duas). A frase ouvida enquanto outra transcreve fica em «queued» e
  // transcreve-se logo a seguir — assim a pergunta dita depois do nome não se perde no tempo da transcrição. O tratamento
  // (responder/interromper) corre à parte, para não travar a interrupção da resposta.
  // Reconhece uma frase: confirma a voz (se «só a minha voz» estiver ligado) e transcreve. Não mexe no estado da
  // conversa: devolve {other} (voz de outra pessoa, não transcrita) ou {result, nameOnly}.
  async function recognise(frames) {
    const all = new Float32Array(frames.reduce((sum, frame) => sum + frame.length, 0));
    let at = 0;
    for (const frame of frames) { all.set(frame, at); at += frame.length; }
    const wav = wavBase64(resample(all, mic ? mic.context.sampleRate : RATE));
    let result, nameOnly = false;
    // Só a tua voz: compara-se antes de transcrever. Se o reconhecimento falhar (não se a voz for de outro), segue-se
    // sem ele e avisa-se uma vez — é melhor responder do que ficar surdo.
    if (ownerGate()) {
      let mine;
      try { mine = await call('verify_owner_voice', wav); }
      catch (error) { mine = { ok: false, error: String(error && error.message || error) }; }
      // Uma frase muito curta (o nome sozinho) tem pouca voz para comparar e falha muitas vezes mesmo sendo tua. Com o
      // nome em uso, transcreve-se na mesma e só vale se for SÓ o nome: abre a janela, e a pergunta a seguir é que é
      // comparada com a tua voz. Outra pessoa a dizer o nome não consegue mais do que isso.
      const named = useName() && !!((state.preferences && state.preferences.agent_name) || '').trim();
      if (mine.ok && !mine.match && named && mine.short) nameOnly = true;
      else if (mine.ok && !mine.match) return { other: mine };
      if (!mine.ok && !ownerWarned) { ownerWarned = true; showError('Reconhecimento da tua voz indisponível, respondo a tudo: ' + mine.error); }
    }
    try { result = await call('transcribe_voice', wav, language(), true); }
    catch (error) { result = { ok: false, error: String(error && error.message || error) }; }
    // Arranque a frio: a 1.ª transcrição às vezes falha enquanto o Whisper acorda. Em vez de perder a frase e exigir
    // uma 2.ª tentativa tua, repete-se aqui o mesmo áudio uma vez (não quando apenas não se percebeu ou está ocupado).
    if (!result.ok && !/Não percebi|Não ouvi|demasiado curta|Já há uma transcrição/.test(result.error || '')) {
      try { result = await call('transcribe_voice', wav, language(), true); }
      catch (error) { result = { ok: false, error: String(error && error.message || error) }; }
    }
    return { result, nameOnly };
  }

  // A frase parece acabada? 'open' = ficou a meio (acaba em vírgula, reticências ou numa palavra de ligação),
  // 'done' = acabou; '' = não se sabe (não se percebeu nada).
  const LINKS = /^(e|que|de|do|da|dos|das|para|pra|com|sem|mas|ou|se|porque|o|a|os|as|um|uma|no|na|nos|nas|em|por|como|quando|entao|tipo|ao|aos|pelo|pela|sobre|ate|nem|tambem|depois|ainda|o que)$/;
  function looksFinished(text) {
    const t = (text || '').trim();
    if (!t) return '';
    if (/(,|…|\.\.\.|-)$/.test(t)) return 'open';
    const last = bare(t.split(/\s+/).pop() || '');
    return LINKS.test(last) ? 'open' : 'done';
  }
  window.voiceLooksFinished = looksFinished;   // para o ensaio de interface

  // Começa a transcrever a frase antes de ela fechar. Ocupa o lugar da transcrição única até ser usada ou posta de parte.
  function startEarly() {
    const item = { stale: false, done: false, verdict: '', run: listenRun, out: null };
    early = item;
    transcribing = true;
    const frames = taken.slice(); frames.at = taken.at;
    item.promise = recognise(frames).then((out) => out, (error) => ({ result: { ok: false, error: String(error && error.message || error) } })).then((out) => {
      item.out = out; item.done = true;
      if (item.stale) { if (item.run === listenRun) freeTranscriber(); return out; }
      // só o nome fecha logo (a pergunta vem a seguir); voz de outro ou nada percebido não mudam a espera
      if (out.result && out.result.ok && out.result.text) item.verdict = looksFinished(out.result.text);
      return out;
    });
  }
  // Voltaste a falar (ou a frase não valia): a antecipada é posta de parte. Se ainda está a correr, liberta o lugar ao acabar.
  function dropEarly() {
    if (!early) return;
    const item = early; early = null; item.stale = true;
    if (item.done) freeTranscriber();
  }
  function freeTranscriber() {
    transcribing = false;
    if (queued && mode !== 'off') { const next = queued; queued = null; finishUtterance(next); }
  }

  // Uma transcrição de cada vez (o servidor não aceita duas). A frase ouvida enquanto outra transcreve fica em «queued» e
  // transcreve-se logo a seguir — assim a pergunta dita depois do nome não se perde no tempo da transcrição. O tratamento
  // (responder/interromper) corre à parte, para não travar a interrupção da resposta.
  async function finishUtterance(preset) {
    let frames, said, ahead = null;
    if (preset) { frames = preset; said = Infinity; }
    else { frames = taken; said = spoken; ahead = early; early = null; taken = []; spoken = 0; quiet = 0; }
    if (said < MIN_SPEECH) { if (ahead) { early = ahead; dropEarly(); } if (!transcribing) carryOn(); return; }
    let out;
    if (ahead) {   // já estava a ser transcrita (ou já está): aproveita-se, sem transcrever outra vez
      paint('understanding');
      out = await ahead.promise;
    } else {
      // Outra transcrição a correr: esta frase espera. O estado sai de «a ouvir» para a frase seguinte começar do zero
      // (ficava preso em «a ouvir» sem frase nenhuma, e o que se dissesse a seguir perdia o início).
      if (transcribing) { queued = frames; if (mode === 'hearing') paint('understanding'); return; }
      transcribing = true;
      paint('understanding');
      out = await recognise(frames);
    }
    if (ahead && ahead.run !== listenRun) return;   // a conversa foi desligada e ligada entretanto
    if (out.other) {
      transcribing = false;
      if (queued && mode !== 'off') { const next = queued; queued = null; finishUtterance(next); return; }
      if (mode === 'off') return;
      carryOn();
      if (mode === 'listening') el.status.textContent = 'Outra voz (semelhança ' + String(out.other.score).replace('.', ',') + ') — ignorada. À escuta…';
      return;
    }
    const result = out.result, nameOnly = out.nameOnly;
    transcribing = false;
    if (queued && mode !== 'off') { const next = queued; queued = null; finishUtterance(next); }   // a frase ouvida durante a transcrição trata-se já
    if (mode === 'off') return;
    if (!result.ok || !result.text) {
      // ruído ou fala que não se percebeu: volta a escutar sem incomodar (os erros a sério mostram-se)
      if (!result.ok && !/Não percebi|Não ouvi|demasiado curta|Já há uma transcrição/.test(result.error || '')) showError(result.error);
      return carryOn();
    }
    // Só se há um nome definido e foste tu a chamar por ele (ou dentro da janela de escuta): senão, ignora-se.
    const decided = addressed(result.text, frames.at);
    if (nameOnly && !(decided && decided.wait)) {   // a voz não foi reconhecida e não era só o nome: ignora-se
      carryOn();
      if (mode === 'listening') el.status.textContent = 'Outra voz — ignorada. À escuta…';
      return;
    }
    if (!decided) return carryOn();
    if (decided.wait) {   // chamaste só pelo nome: cala-se se estava a falar e fica à escuta da pergunta
      if (interrupting) {
        interrupting = false; muted = true;
        stopSpeech();
        if (chatBusy && el.btnStop) el.btnStop.click();
        for (let i = 0; chatBusy && i < 150; i++) await new Promise((resolve) => setTimeout(resolve, 100));
        muted = false;
      }
      if (mode === 'off' || capturing()) return;   // se já estás a dizer a pergunta, não se mexe no estado
      paint('listening');
      el.status.textContent = 'Sim? Diz a tua pergunta…';
      return;
    }
    const command = decided.send;
    awakeUntil = 0; clearTimeout(awakeTimer);   // janela de escuta consumida (se estava aberta)
    if (interrupting) {   // interrompeste mesmo: cala-se, cancela o que estava a gerar e responde ao que disseste
      interrupting = false; muted = true;
      stopSpeech();
      if (chatBusy && el.btnStop) el.btnStop.click();
    }
    for (let i = 0; chatBusy && i < 150; i++) await new Promise((resolve) => setTimeout(resolve, 100));  // a resposta interrompida ainda a fechar
    if (mode === 'off') return;
    if (chatBusy) { muted = false; showError('A resposta anterior ainda não parou; repete quando terminar.'); return paint('thinking'); }
    muted = false;
    composer.value = (composer.value.trim() ? composer.value.trim() + ' ' : '') + command;
    // confirma logo, de forma natural e sem repetir o pedido à letra (útil quando estás longe do PC); varia para não soar a robô
    const first = ack(command);   // agradecimentos/sociais respondem-se logo, sem confirmação
    clearTimeout(fillerTimer); answered = false;
    if (first.now) say(first.now);
    else if (first.later) {
      const mine = generation;
      // se o modelo já começou a escrever, a resposta vem aí: não se diz «um instante» por cima
      fillerTimer = setTimeout(() => { if (mine === generation && mode !== 'off' && !answered && !pending.trim() && (chatBusy || turns > 0)) say(first.later); }, FILLER_AFTER);
    }
    turns++;
    paint('thinking');
    try { await send(); } finally { turns--; clearTimeout(fillerTimer); feed('', true); settle(); }
  }

  // Arranque a frio: um disparo curto e silencioso ao Whisper deixa-o quente, para a 1.ª transcrição real não falhar.
  async function warmWhisper() {
    if (transcribing || mode === 'off' || !mic) return;
    transcribing = true;
    try { await call('transcribe_voice', wavBase64(new Float32Array(Math.round(RATE * 0.4))), language(), true); } catch (e) { /* ignora */ }
    transcribing = false;
    if (queued) { const q = queued; queued = null; finishUtterance(q); }
  }

  /* ---------- ligar e desligar ---------- */
  async function start() {
    const status = await call('get_voice_input');
    if (!status.ok) throw new Error(status.error);
    if (!status.ready) throw new Error(status.reason);
    if (!status.speech || !status.speech.ready) throw new Error((status.speech && status.speech.reason) || 'Falta a voz (Piper).');
    owner = status.owner || null; ownerWarned = false;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error('Esta janela não tem acesso ao microfone.');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch (error) {
      throw new Error(error && error.name === 'NotFoundError' ? 'Não encontrei nenhum microfone.'
        : 'Sem acesso ao microfone: autoriza-o quando a app perguntar e confirma, nas definições de privacidade do Windows, que as aplicações podem usar o microfone.');
    }
    const Context = window.AudioContext || window.webkitAudioContext;
    let context;
    try { context = new Context({ sampleRate: RATE }); } catch (e) { context = new Context(); }
    const source = context.createMediaStreamSource(stream), node = context.createScriptProcessor(FRAME, 1, 1), mute = context.createGain();
    mute.gain.value = 0;
    frameSeconds = FRAME / context.sampleRate;
    node.onaudioprocess = (event) => onFrame(new Float32Array(event.inputBuffer.getChannelData(0)));
    source.connect(node); node.connect(mute); mute.connect(context.destination);
    mic = { stream, context, node, source };
    noise = 0.004; loudRun = 0; recent = []; taken = []; warned = false; interrupting = false; muted = false; awakeUntil = 0; transcribing = false; queued = null; early = null; listenRun++;
    call('set_preference', 'voice_reply', true);   // o modelo passa a responder curto e sem formatação
    paint('listening');
    warmWhisper();   // aquece já o Whisper para a 1.ª pergunta não falhar
    mic.warmTimer = setInterval(() => { if (mode !== 'off') warmWhisper(); }, 90000);   // mantém-no quente enquanto está parado
  }

  async function stop() {
    const opened = mic;
    mic = null;
    if (opened && opened.warmTimer) clearInterval(opened.warmTimer);
    const was = mode;
    stopSpeech();
    paint('off');
    el.status.textContent = '';
    if (was !== 'off') call('set_preference', 'voice_reply', false);
    if (!opened) return;
    opened.node.onaudioprocess = null;
    opened.stream.getTracks().forEach((track) => track.stop());
    try { opened.source.disconnect(); opened.node.disconnect(); await opened.context.close(); } catch (e) { /* já fechado */ }
  }

  let switching = false;
  button.onclick = async () => {
    if (switching) return;
    switching = true;
    try {
      if (mode === 'off') await start(); else await stop();
    } catch (error) {
      await stop();
      showError(error.message);
    } finally { switching = false; }
  };

  // Voz e tom (Configurações → Aparência): guarda a escolha e diz uma frase para se ouvir a diferença.
  const tone = document.querySelector('#voice-tone-select'), picker = document.querySelector('#voice-name-select');
  async function sampleVoice() {
    const sample = await call('speak_text', 'Esta é a voz que vais ouvir na conversa.');
    if (!sample.ok) return showError(sample.error);
    if (sample.audio) new Audio('data:' + (sample.mime || 'audio/wav') + ';base64,' + sample.audio).play().catch(() => {});
  }
  async function choose(key, value) {
    const saved = await call('set_preference', key, value);
    if (!saved.ok) return showError(saved.error);
    applyState(saved);
    sampleVoice();
  }
  // O seletor junta as vozes Piper (locais) e as do Edge (naturais, mas online): a escolha define o motor da voz.
  async function chooseVoice(value) {
    let r;
    if (value.indexOf('edge:') === 0) { r = await call('set_preference', 'voice_engine', 'edge'); if (r.ok) r = await call('set_preference', 'edge_voice', value.slice(5)); }
    else { r = await call('set_preference', 'voice_engine', 'piper'); if (r.ok) r = await call('set_preference', 'voice_name', value); }
    if (!r.ok) return showError(r.error);
    applyState(r);
    sampleVoice();
  }
  if (tone) tone.onchange = () => choose('voice_tone', tone.value);
  if (picker) picker.onchange = () => chooseVoice(picker.value);
  // a lista de vozes vem do que está instalado; atualiza-se ao abrir as Configurações
  async function listVoices() {
    if (!picker) return;
    const status = await call('get_voice_input');
    const voices = (status.ok && status.speech && status.speech.voices) || [];
    picker.replaceChildren(...(voices.length ? voices : ['']).map((name) => new Option(name ? name.replace(/^pt_PT-/, '').replace(/-medium$|-low$|-high$/, '') + (name.startsWith('pt_PT') ? ' (Portugal)' : '') : '(por instalar)', name)));
    picker.add(new Option('🌐 Raquel — natural, online (vai à Microsoft)', 'edge:pt-PT-RaquelNeural'));
    picker.add(new Option('🌐 Duarte — natural, online (vai à Microsoft)', 'edge:pt-PT-DuarteNeural'));
    const prefs = state.preferences || {};
    if (prefs.voice_engine === 'edge') picker.value = 'edge:' + (prefs.edge_voice || 'pt-PT-RaquelNeural');
    else picker.value = (status.ok && status.speech && status.speech.voice) || '';
    picker.disabled = false;
  }
  /* ---------- a minha voz: ensinar, esquecer, rigor ---------- */
  const TEACH_SECONDS = 22;
  const TEACH_TEXT = 'Lê em voz normal: «Hoje vou ensinar a minha voz ao computador, para ele saber quando sou eu a falar. '
    + 'Preciso de abrir o projeto, rever o código e correr os testes antes do fim do dia. Se houver mais alguém na sala a conversar, '
    + 'ele deve ignorar e continuar o trabalho. Quando eu disser para parar, pára; quando eu pedir ajuda, responde com calma e em poucas palavras.»';
  const ownerOnly = document.querySelector('#owner-voice-only'), teach = document.querySelector('#btn-owner-voice-teach');
  const forget = document.querySelector('#btn-owner-voice-forget'), level = document.querySelector('#owner-voice-level');
  const ownerNote = document.querySelector('#owner-voice-status'), ownerRead = document.querySelector('#owner-voice-read');
  let teaching = false;
  function paintOwner(note) {
    if (!ownerOnly) return;
    const prefs = state.preferences || {}, ready = !!(owner && owner.ready), known = !!(owner && owner.enrolled);
    ownerOnly.disabled = !ready || !known || teaching;
    ownerOnly.checked = !!prefs.voice_owner_only && ready && known;
    if (level) { level.value = prefs.voice_owner_level || 'normal'; level.disabled = teaching; }
    if (teach) { teach.disabled = !ready || teaching; teach.textContent = known ? '🎙 Ensinar outra vez' : '🎙 Ensinar a minha voz'; }
    if (forget) { forget.hidden = !(owner && (owner.enrolled || owner.stale)); forget.disabled = teaching; }
    if (ownerNote) ownerNote.textContent = note || (!owner ? '' : !ready ? owner.reason
      : owner.stale ? 'O modelo de reconhecimento mudou: ensina a tua voz outra vez.'
      : known ? 'Voz ensinada a ' + owner.when + ' (' + String(owner.seconds).replace('.', ',') + ' s de fala).'
      : 'Ainda não ensinaste a tua voz.');
  }
  async function refreshOwner() {
    const status = await call('get_voice_input');
    if (status.ok) owner = status.owner || null;
    paintOwner();
  }
  // Grava o microfone durante uns segundos (fora da conversa por voz) e devolve o WAV em base64.
  async function record(seconds, tick) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error('Esta janela não tem acesso ao microfone.');
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); }
    catch (error) { throw new Error(error && error.name === 'NotFoundError' ? 'Não encontrei nenhum microfone.' : 'Sem acesso ao microfone: autoriza-o quando a app perguntar.'); }
    const Context = window.AudioContext || window.webkitAudioContext;
    let context;
    try { context = new Context({ sampleRate: RATE }); } catch (e) { context = new Context(); }
    const source = context.createMediaStreamSource(stream), node = context.createScriptProcessor(FRAME, 1, 1), mute = context.createGain();
    mute.gain.value = 0;
    const frames = [];
    node.onaudioprocess = (event) => frames.push(new Float32Array(event.inputBuffer.getChannelData(0)));
    source.connect(node); node.connect(mute); mute.connect(context.destination);
    try {
      for (let left = seconds; left > 0; left--) { tick(left); await new Promise((resolve) => setTimeout(resolve, 1000)); }
    } finally {
      node.onaudioprocess = null;
      stream.getTracks().forEach((track) => track.stop());
      try { source.disconnect(); node.disconnect(); } catch (e) { /* já desligado */ }
    }
    const all = new Float32Array(frames.reduce((sum, frame) => sum + frame.length, 0));
    let at = 0;
    for (const frame of frames) { all.set(frame, at); at += frame.length; }
    const wav = wavBase64(resample(all, context.sampleRate));
    try { await context.close(); } catch (e) { /* já fechado */ }
    return wav;
  }
  if (teach) teach.onclick = async () => {
    if (teaching) return;
    if (mode !== 'off') return showError('Termina primeiro a conversa por voz (botão 🎧).');
    teaching = true;
    if (ownerRead) { ownerRead.textContent = TEACH_TEXT; ownerRead.hidden = false; }
    paintOwner('A preparar o microfone…');
    try {
      const wav = await record(TEACH_SECONDS, (left) => { if (ownerNote) ownerNote.textContent = '🔴 A gravar… lê o texto acima (' + left + ' s)'; });
      if (ownerNote) ownerNote.textContent = 'A aprender a tua voz…';
      const result = await call('enroll_owner_voice', wav);
      teaching = false;
      if (!result.ok) { paintOwner(); return showError(result.error); }
      owner = result.owner || owner;
      applyState(result);
      paintOwner();
    } catch (error) {
      teaching = false; paintOwner(); showError(error.message);
    } finally {
      teaching = false;
      if (ownerRead) ownerRead.hidden = true;
    }
  };
  if (forget) forget.onclick = async () => {
    const result = await call('forget_owner_voice');
    if (!result.ok) return showError(result.error);
    owner = result.owner || null;
    applyState(result);
    paintOwner();
  };
  if (ownerOnly) ownerOnly.onchange = async () => {
    const result = await call('set_preference', 'voice_owner_only', ownerOnly.checked);
    if (!result.ok) { paintOwner(); return showError(result.error); }
    applyState(result);
    paintOwner();
  };
  if (level) level.onchange = async () => {
    const result = await call('set_preference', 'voice_owner_level', level.value);
    if (!result.ok) { paintOwner(); return showError(result.error); }
    applyState(result);
    paintOwner();
  };

  const settings = document.querySelector('#btn-settings');
  if (settings) settings.addEventListener('click', () => { listVoices().catch(() => {}); refreshOwner().catch(() => {}); });

  // A resposta chega aos bocados por estas funções da interface; ouve-se à passagem, sem as alterar.
  const append = window.appendStream, end = window.endStream;
  // (enquanto te ouve, o texto continua a entrar na fila — a voz é que está em pausa; depois de uma interrupção
  // confirmada, o que ainda chegar da resposta cancelada não se diz)
  window.appendStream = function (text) { append.apply(this, arguments); if (mode !== 'off' && !muted) feed(String(text || ''), false); };
  window.endStream = function () { end.apply(this, arguments); if (mode !== 'off' && !muted) feed('', true); };

  paint('off');
})();
