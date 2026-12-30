"""Reconhecer a voz do dono, local: diz se uma frase ouvida na conversa por voz foi dita pelo utilizador.

Serve para o agente não responder (nem se interromper) quando são outras pessoas a falar na sala.
NÃO é segurança: uma gravação ou uma voz parecida pode passar — é só para não se baralhar.

Como funciona: um modelo pequeno de «impressão de voz» (``Ferramentas/SpeakerID/models/*.onnx``,
formato dos modelos WeSpeaker/3D-Speaker exportados pelo sherpa-onnx) transforma um bocado de fala
num vetor. O utilizador ensina a voz uma vez (uns 20 s a ler); guarda-se a média desses vetores na
pasta de dados dele (fora do projeto e do git). Cada frase nova é comparada com essa média (cosseno).

O modelo corre com o ``onnxruntime`` e o ``numpy`` do núcleo das ferramentas, num processo à parte
com o Python das ferramentas (como o Piper), que fica aberto enquanto a conversa por voz está ligada.
O áudio não sai do computador nem fica no disco (ficheiro temporário apagado logo).
"""
from __future__ import annotations

import json
import math
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import voice_input

TOOL_KEY = 'SpeakerID'
START_SECONDS = 60
EMBED_SECONDS = 30
MIN_ENROLL_SECONDS = 8     # de fala a sério, depois de tirar os silêncios
MIN_PIECES = 3
PIECE_SECONDS = 3.0
SHORT_SECONDS = 1.5        # frases mais curtas do que isto têm pouca voz para comparar: pede-se um pouco menos
SHORT_SLACK = 0.08
VERY_SHORT_SECONDS = 0.8   # uma palavra («pára», «sim»): ainda menos voz
VERY_SHORT_SLACK = 0.14
# Rigor: semelhança mínima (cosseno, 0–1) para aceitar a frase como do dono.
LEVELS = {'tolerante': 0.38, 'normal': 0.46, 'exigente': 0.55}
PROFILE_FILE = 'voz-do-dono.json'
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
BUSY = threading.Lock()
_ENVIRONMENT = ('PATH', 'PATHEXT', 'SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'COMSPEC', 'TEMP', 'TMP', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE')
MISSING = 'Falta o reconhecimento da voz: instala «Reconhecer a minha voz (local)» em Ferramentas → ⬇ Atualizar ferramentas (cerca de 30 MB).'
MISSING_CORE = 'O reconhecimento da voz precisa do núcleo das ferramentas (Python e pacotes partilhados): instala-o em Ferramentas → ⬇ Atualizar ferramentas.'

# Corre no Python das ferramentas. Calcula as características (fbank de 80 bandas, igual ao do Kaldi: janelas de
# 25 ms a cada 10 ms, pré-ênfase 0,97, janela «povey», sem ruído acrescentado), tira-lhes a média ao longo do tempo
# e passa-as pelo modelo. Um pedido JSON por linha: {"wav": caminho, "pieces": segundos|0}.
WORKER = r'''
import json, sys, wave
sys.path[:0] = [sys.argv[2]]
def say(reply):
    sys.stdout.write(json.dumps(reply) + "\n"); sys.stdout.flush()
try:
    import numpy as np
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.log_severity_level = 3
    session = ort.InferenceSession(sys.argv[1], options, providers=["CPUExecutionProvider"])
    meta = session.get_modelmeta().custom_metadata_map or {}
    feed = session.get_inputs()[0].name
    scale = 1.0 if str(meta.get("normalize_samples", "0")) == "1" else 32768.0
except Exception as error:
    say({"ready": False, "error": (type(error).__name__ + ": " + str(error))[:400]}); raise SystemExit(1)

RATE, LENGTH, SHIFT, FFT, BANDS = 16000, 400, 160, 512, 80
WINDOW = np.power(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(LENGTH) / (LENGTH - 1)), 0.85)
def mel(hz):
    return 1127.0 * np.log(1.0 + hz / 700.0)
def bank():
    edges = np.linspace(mel(20.0), mel(RATE / 2.0), BANDS + 2)
    points = mel(np.arange(FFT // 2) * RATE / FFT)
    out = np.zeros((BANDS, FFT // 2 + 1))
    for band in range(BANDS):
        left, centre, right = edges[band], edges[band + 1], edges[band + 2]
        up, down = (points - left) / (centre - left), (right - points) / (right - centre)
        out[band, :FFT // 2] = np.maximum(0.0, np.minimum(up, down))
    return out
BANK = bank()
def features(samples):
    count = 1 + (len(samples) - LENGTH) // SHIFT
    index = np.arange(LENGTH)[None, :] + SHIFT * np.arange(count)[:, None]
    frames = samples[index].astype(np.float64)
    frames -= frames.mean(axis=1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1) * WINDOW
    power = np.abs(np.fft.rfft(frames, FFT, axis=1)) ** 2
    logs = np.log(np.maximum(power @ BANK.T, 1.1920929e-07))
    return (logs - logs.mean(axis=0, keepdims=True)).astype(np.float32)
def embed(samples):
    vector = session.run(None, {feed: features(samples * scale)[None, :, :]})[0][0].astype(np.float64)
    norm = float(np.linalg.norm(vector))
    return (vector / norm).tolist() if norm > 0 else None
def voiced(samples):
    """Só os bocados com fala: tira os silêncios, para a média não levar ruído de fundo."""
    size = 480
    blocks = samples[:len(samples) // size * size].reshape(-1, size)
    if not len(blocks):
        return samples
    level = np.sqrt((blocks ** 2).mean(axis=1))
    keep = level > max(0.004, float(np.percentile(level, 95)) * 0.12)
    keep = np.convolve(keep.astype(float), np.ones(7), "same") > 0   # não corta as pausas curtas dentro das palavras
    return blocks[keep].reshape(-1)
say({"ready": True, "meta": {key: str(value)[:80] for key, value in meta.items()}})
for line in sys.stdin.buffer:
    try:
        job = json.loads(line.decode("utf-8"))
        with wave.open(job["wav"], "rb") as audio:
            raw = audio.readframes(audio.getnframes())
        samples = voiced(np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0)
        seconds = len(samples) / RATE
        if seconds < 0.4:
            say({"ok": False, "error": "curto", "voiced": seconds}); continue
        size = int(float(job.get("pieces") or 0) * RATE)
        parts = [samples[at:at + size] for at in range(0, len(samples) - size + 1, size)] if size else [samples]
        vectors = [vector for vector in (embed(part) for part in parts) if vector]
        say({"ok": True, "vectors": vectors, "voiced": seconds})
    except Exception as error:
        say({"ok": False, "error": (type(error).__name__ + ": " + str(error))[:400]})
'''
_worker = None  # dict(process, lines, key) do processo aberto


class OwnerError(Exception):
    """Falha do reconhecimento da voz com mensagem para o utilizador."""


def engine(tools_root) -> dict:
    """Onde estão o modelo e o Python das ferramentas; ``ready`` só com tudo."""
    root = Path(tools_root).resolve()
    folder = root / TOOL_KEY / 'models'
    models = sorted(folder.glob('*.onnx')) if folder.is_dir() else []
    pythons = sorted((root / '_Runtime' / 'python').glob('*/python.exe')) if (root / '_Runtime' / 'python').is_dir() else []
    shared = root / '_Runtime' / 'site-packages'
    core = bool(pythons) and (shared / 'onnxruntime').is_dir() and (shared / 'numpy').is_dir()
    ready = bool(models) and core
    return dict(ready=ready, python=str(pythons[0]) if pythons else '', shared=str(shared), model=str(models[0]) if models else '',
                model_name=models[0].stem if models else '', reason='' if ready else MISSING if not models else MISSING_CORE)


def profile_path(data_dir) -> Path:
    return Path(data_dir) / PROFILE_FILE


def load_profile(data_dir) -> dict | None:
    """A impressão de voz guardada, ou ``None`` se não houver (ou estiver estragada)."""
    try:
        saved = json.loads(profile_path(data_dir).read_text(encoding='utf-8'))
        vector = saved['vector']
        if isinstance(vector, list) and len(vector) >= 32 and all(isinstance(item, (int, float)) for item in vector):
            return saved
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def forget(data_dir) -> None:
    try:
        profile_path(data_dir).unlink()
    except FileNotFoundError:
        pass


def status(tools_root, data_dir) -> dict:
    """O que a interface precisa de saber. Só lê."""
    found = engine(tools_root)
    saved = load_profile(data_dir)
    stale = bool(saved and found['model_name'] and saved.get('model') != found['model_name'])  # modelo trocado: os vetores já não se comparam
    return dict(ready=found['ready'], reason=found['reason'], model=found['model_name'], enrolled=bool(saved) and not stale,
                stale=stale, when=(saved or {}).get('when', ''), seconds=(saved or {}).get('seconds', 0), levels=list(LEVELS))


def cosine(a, b) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def mean(vectors) -> list:
    """A média dos vetores, com comprimento 1."""
    total = [sum(column) for column in zip(*vectors)]
    norm = math.sqrt(sum(value * value for value in total))
    return [value / norm for value in total] if norm else total


def close() -> None:
    """Fecha o processo do modelo (ao desligar a conversa por voz ou ao sair)."""
    global _worker
    current, _worker = _worker, None
    if current is None:
        return
    process = current['process']
    try:
        process.stdin.close()
    except OSError:
        pass
    if process.poll() is None:
        process.kill()
        try:
            process.wait(10)
        except Exception:  # noqa: BLE001
            pass


def _answer(current, seconds) -> dict:
    limit = time.monotonic() + seconds
    while True:
        try:
            line = current['lines'].get(timeout=0.05)
        except queue.Empty:
            if time.monotonic() > limit:
                raise OwnerError('O reconhecimento da voz demorou demasiado.') from None
            continue
        if line is None:
            raise OwnerError('O reconhecimento da voz fechou sem responder (código %s).' % (current['process'].poll(),))
        try:
            reply = json.loads(line)
        except ValueError:
            continue  # avisos das bibliotecas na saída
        if isinstance(reply, dict):
            return reply


def _start(found) -> dict:
    global _worker
    key = (found['python'], found['model'])
    if _worker is not None and _worker['key'] == key and _worker['process'].poll() is None:
        return _worker
    close()
    environment = {name: value for name, value in os.environ.items() if name.upper() in _ENVIRONMENT}
    environment['PYTHONUTF8'] = '1'
    command = [found['python'], '-I', '-c', WORKER, found['model'], found['shared']]
    with voice_input.quiet_errors():
        process = subprocess.Popen(command, cwd=str(Path(found['model']).parent), env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    lines = queue.Queue()

    def read():
        try:
            for raw in iter(process.stdout.readline, b''):
                lines.put(raw.decode('utf-8', errors='replace'))
        finally:
            lines.put(None)

    threading.Thread(target=read, name='voz-dono', daemon=True).start()
    _worker = dict(process=process, lines=lines, key=key)
    try:
        ready = _answer(_worker, START_SECONDS)
    except OwnerError:
        close()
        raise
    if not ready.get('ready'):
        close()
        raise OwnerError('O modelo de reconhecimento da voz não carregou. %s' % ready.get('error', ''))
    return _worker


def warm(tools_root) -> bool:
    """Abre já o processo e carrega o modelo, para a primeira frase não esperar por isso."""
    found = engine(tools_root)
    if not found['ready']:
        return False
    with BUSY:
        try:
            _start(found)
            return True
        except OwnerError:
            return False


def _vectors(tools_root, data: bytes, pieces=0.0) -> dict:
    """Os vetores da fala em ``data`` (um só, ou um por bocado de ``pieces`` segundos) e quanta fala havia."""
    found = engine(tools_root)
    if not found['ready']:
        raise OwnerError(found['reason'])
    try:
        voice_input.check_wav(data)
    except voice_input.VoiceError as error:
        raise OwnerError(str(error)) from None
    work = Path(tempfile.mkdtemp(prefix='meistercode-dono-'))
    try:
        target = work / 'fala.wav'
        target.write_bytes(bytes(data))
        with BUSY:
            current = _start(found)
            try:
                current['process'].stdin.write((json.dumps(dict(wav=str(target), pieces=pieces)) + '\n').encode('utf-8'))
                current['process'].stdin.flush()
                reply = _answer(current, EMBED_SECONDS)
            except (OSError, OwnerError) as error:
                close()  # o processo ficou num estado desconhecido: o próximo pedido abre outro
                raise OwnerError(str(error)) from None
        reply['model'] = found['model_name']
        return reply
    finally:
        shutil.rmtree(work, ignore_errors=True)  # o áudio não fica no disco


def enroll(tools_root, data_dir, data: bytes) -> dict:
    """Aprende a voz do dono a partir de uma gravação a ler (uns 20 s) e guarda a impressão de voz."""
    reply = _vectors(tools_root, data, PIECE_SECONDS)
    vectors = reply.get('vectors') or []
    spoken = float(reply.get('voiced') or 0)
    if not reply.get('ok') or spoken < MIN_ENROLL_SECONDS or len(vectors) < MIN_PIECES:
        raise OwnerError('Ouvi pouca fala (%.0f s): lê o texto todo em voz normal, perto do microfone, e tenta outra vez.' % spoken)
    centre = mean(vectors)
    scores = sorted(cosine(vector, centre) for vector in vectors)
    if scores[len(scores) // 2] < 0.6:  # os bocados não se parecem uns com os outros: ruído, música ou várias pessoas
        raise OwnerError('A gravação não ficou consistente (muito ruído ou mais de uma pessoa a falar). Tenta outra vez num sítio sossegado.')
    saved = dict(vector=[round(value, 6) for value in centre], model=reply['model'], when=time.strftime('%d/%m/%Y %H:%M'),
                 seconds=round(spoken, 1), pieces=len(vectors), consistency=round(scores[0], 3))
    path = profile_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix('.tmp')
    draft.write_text(json.dumps(saved), encoding='utf-8')
    os.replace(draft, path)
    return dict(when=saved['when'], seconds=saved['seconds'], pieces=saved['pieces'], consistency=saved['consistency'])


def verify(tools_root, data_dir, data: bytes, level='normal') -> dict:
    """Se ``data`` foi dito pelo dono: ``match``, ``score`` (0–1) e ``threshold`` usado."""
    saved = load_profile(data_dir)
    if saved is None:
        raise OwnerError('Ainda não ensinaste a tua voz (Configurações → Aparência → «Ensinar a minha voz»).')
    reply = _vectors(tools_root, data)
    if saved.get('model') != reply['model']:
        raise OwnerError('O modelo de reconhecimento mudou: ensina a tua voz outra vez.')
    threshold = LEVELS.get(level, LEVELS['normal'])
    spoken = float(reply.get('voiced') or 0)
    if not reply.get('ok') or not reply.get('vectors'):
        if reply.get('error') == 'curto':  # quase sem fala: não dá para saber de quem é
            return dict(match=False, score=0.0, threshold=threshold, voiced=round(spoken, 2), short=True)
        raise OwnerError('Não consegui comparar a voz. %s' % reply.get('error', ''))
    if spoken < SHORT_SECONDS:
        threshold -= VERY_SHORT_SLACK if spoken < VERY_SHORT_SECONDS else SHORT_SLACK
    score = cosine(reply['vectors'][0], saved['vector'])
    return dict(match=score >= threshold, score=round(score, 3), threshold=round(threshold, 3), voiced=round(spoken, 2), short=spoken < SHORT_SECONDS)
