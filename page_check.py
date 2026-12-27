"""Abre uma página num Edge/Chrome invisível e confere-a (0.7.76): carrega, faz os passos pedidos, lê o texto e os erros da consola.

Serve a prova de que o trabalho acabou (work_proof.py). Usa um perfil temporário e vazio, por isso não mexe no browser que a pessoa
tem aberto nem herda sessões; fala com ele pelo protocolo de depuração (CDP), com um cliente WebSocket mínimo para não trazer mais uma
dependência. Só abre ficheiros locais e servidores deste PC.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "::1")
ACTIONS = ("clicar", "escrever", "tecla", "recarregar", "esperar")
_KEYS = {"enter": ("Enter", 13, "\r"), "escape": ("Escape", 27, ""), "tab": ("Tab", 9, ""), "espaco": (" ", 32, " "), "espaço": (" ", 32, " "), "backspace": ("Backspace", 8, ""), "delete": ("Delete", 46, ""),
         "cima": ("ArrowUp", 38, ""), "baixo": ("ArrowDown", 40, ""), "esquerda": ("ArrowLeft", 37, ""), "direita": ("ArrowRight", 39, "")}
_FIND = """(q)=>{let e=null;try{e=document.querySelector(q)}catch(_){}
if(!e){const t=q.trim().toLowerCase();e=[...document.querySelectorAll('button,a,[role=button],input[type=submit],input[type=button],label,summary')].find(x=>(x.innerText||x.value||'').trim().toLowerCase()===t)}return e}"""
_TEXT = "(()=>{const b=document.body;if(!b)return '';return b.innerText+'\\n'+[...document.querySelectorAll('input,textarea,select')].filter(e=>e.type!=='password').map(e=>e.value).join('\\n')})()"


class PageError(Exception):
    """A página não passou; a mensagem é para o modelo e para a pessoa."""


def browser_path():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            if base and (Path(base) / tail).is_file():
                return str(Path(base) / tail)
    return shutil.which("microsoft-edge") or shutil.which("google-chrome") or shutil.which("chromium")


def address(target, root):
    """O endereço a abrir: um ficheiro dentro do projecto ou um servidor deste PC. Recusa o resto."""
    target = str(target or "").strip()
    if "://" in target and not target.lower().startswith("file:"):
        parts = urlsplit(target)
        if parts.scheme not in ("http", "https") or (parts.hostname or "") not in LOCAL_HOSTS:
            raise ValueError("A página tem de ser um ficheiro do projecto ou um servidor deste PC (http://localhost:…).")
        return target
    if target.lower().startswith("file:"):
        raise ValueError("Indica o caminho do ficheiro, sem file://.")
    path = (Path(root) / target.split("?")[0].split("#")[0]).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError("A página tem de estar dentro da pasta do projecto.")
    return path.as_uri()


class _Socket:
    """WebSocket de cliente, só o necessário para o CDP: texto, fragmentos e ping."""

    def __init__(self, url, timeout):
        parts = urlsplit(url)
        self.sock = socket.create_connection((parts.hostname, parts.port), timeout)
        self.buffer = b""
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (parts.path, parts.netloc, key)).encode())
        while b"\r\n\r\n" not in self.buffer:
            self._more()
        head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] + b" ":
            raise OSError("O browser recusou a ligação.")

    def _more(self):
        data = self.sock.recv(65536)
        if not data:
            raise OSError("O browser fechou a ligação.")
        self.buffer += data

    def send(self, text, opcode=1):
        data = text.encode() if isinstance(text, str) else text
        size = len(data)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | size]) if size < 126 else bytes([0xFE]) + struct.pack(">H", size) if size < 65536 else bytes([0xFF]) + struct.pack(">Q", size))
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _frame(self):
        """Uma trama inteira que já esteja no buffer, ou None. Só consome quando está completa: um timeout a meio não estraga nada."""
        b = self.buffer
        if len(b) < 2:
            return None
        size, at = b[1] & 0x7F, 2
        if size == 126:
            if len(b) < 4:
                return None
            size, at = struct.unpack(">H", b[2:4])[0], 4
        elif size == 127:
            if len(b) < 10:
                return None
            size, at = struct.unpack(">Q", b[2:10])[0], 10
        if len(b) < at + size:
            return None
        self.buffer = b[at + size:]
        return b[0], b[at:at + size]

    def receive(self, timeout):
        """Uma mensagem de texto, ou None se não chegou nada a tempo."""
        message, until = b"", time.monotonic() + timeout
        while True:
            frame = self._frame()
            if frame is None:
                left = until - time.monotonic()
                if left <= 0 and not message:
                    return None
                self.sock.settimeout(max(0.01, left if not message else 5))
                try:
                    self._more()
                except TimeoutError:
                    if message:
                        raise OSError("O browser deixou uma mensagem a meio.") from None
                    return None
                continue
            first, data = frame
            opcode = first & 0x0F
            if opcode == 9:
                self.send(data, 10)
            elif opcode == 8:
                raise OSError("O browser fechou a ligação.")
            elif opcode in (0, 1):
                message += data
                if first & 0x80:
                    return message.decode("utf-8", "replace")


class _Page:
    def __init__(self, url, cancel):
        self.socket, self.last, self.errors, self.dialogs, self.loaded, self.cancel = _Socket(url, 10), 0, [], [], False, cancel

    def _event(self, data):
        name, params = data.get("method"), data.get("params") or {}
        if name == "Runtime.exceptionThrown":
            details = params.get("exceptionDetails") or {}
            text = (details.get("exception") or {}).get("description") or details.get("text") or "erro"
            self.errors.append("%s (linha %s)" % (text.splitlines()[0], details.get("lineNumber", 0) + 1))
        elif name == "Runtime.consoleAPICalled" and params.get("type") in ("error", "assert"):
            self.errors.append("console.error: " + " ".join(str(a.get("value", a.get("description", ""))) for a in params.get("args") or []))
        elif name == "Log.entryAdded":
            entry = params.get("entry") or {}
            if entry.get("level") == "error" and "favicon.ico" not in str(entry.get("url")):
                self.errors.append("%s %s" % (entry.get("text", ""), entry.get("url", "")))
        elif name == "Page.loadEventFired":
            self.loaded = True
        elif name == "Page.javascriptDialogOpening":   # alert/confirm/prompt parariam a página: aceita-se e o texto conta como visto
            self.dialogs.append(str(params.get("message") or ""))
            self._post("Page.handleJavaScriptDialog", dict(accept=True, promptText=params.get("defaultPrompt") or ""))

    def _post(self, method, params=None):
        self.last += 1
        self.socket.send(json.dumps(dict(id=self.last, method=method, params=params or {})))
        return self.last

    def pump(self, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if self.cancel is not None and self.cancel.is_set():
                raise PageError("Interrompido.")
            text = self.socket.receive(min(0.1, max(0.01, until - time.monotonic())))
            if text:
                self._event(json.loads(text))

    def call(self, method, params=None, timeout=10):
        key, until = self._post(method, params), time.monotonic() + timeout
        while time.monotonic() < until:
            text = self.socket.receive(0.2)
            data = json.loads(text) if text else {}
            if data.get("id") == key:
                if data.get("error"):
                    raise PageError(str(data["error"].get("message")))
                return data.get("result") or {}
            if data.get("method"):
                self._event(data)
            if self.cancel is not None and self.cancel.is_set():
                raise PageError("Interrompido.")
        raise PageError("A página deixou de responder (ficou presa num ciclo?).")

    def evaluate(self, code):
        result = self.call("Runtime.evaluate", dict(expression=code, returnByValue=True, awaitPromise=True, userGesture=True))
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            raise PageError(((details.get("exception") or {}).get("description") or details.get("text") or "erro").splitlines()[0])
        return (result.get("result") or {}).get("value")

    def wait_load(self, seconds=15):
        until = time.monotonic() + seconds
        while not self.loaded:
            if time.monotonic() > until:
                raise PageError("A página não acabou de carregar em %d s." % seconds)
            self.pump(0.1)

    def text(self):
        return "\n".join([str(self.evaluate(_TEXT) or ""), *self.dialogs])

    def step(self, step):
        action, target, value = step["acao"], str(step.get("alvo") or ""), str(step.get("valor") or "")
        if action == "esperar":
            return self.pump(max(0.1, min(10.0, float(value or 1))))
        if action == "recarregar":
            self.loaded = False
            self.call("Page.reload")
            self.wait_load()
            return self.pump(0.3)
        if action == "tecla":
            key, code, text = _KEYS.get(value.lower(), (value, ord(value.upper()) if len(value) == 1 else 0, value if len(value) == 1 else ""))
            params = dict(key=key, windowsVirtualKeyCode=code, code=key if len(key) > 1 else "Space" if key == " " else "Key" + key.upper() if key.isalpha() else "Digit" + key)
            self.call("Input.dispatchKeyEvent", dict(params, type="keyDown", **({"text": text} if text else {})))
            self.call("Input.dispatchKeyEvent", dict(params, type="keyUp"))
            return self.pump(0.2)
        until = time.monotonic() + 3
        while not self.evaluate("!!(%s)(%s)" % (_FIND, json.dumps(target))):   # pode aparecer só depois de um pedido
            if time.monotonic() > until:
                raise PageError("não existe na página nada com «%s»." % target)
            self.pump(0.2)
        if action == "clicar":
            state = self.evaluate("(()=>{const e=(%s)(%s);if(e.disabled)return 'desativado';const r=e.getBoundingClientRect();if(!r.width||!r.height)return 'invisível';setTimeout(()=>e.click(),0);return ''})()" % (_FIND, json.dumps(target)))
            if state:
                raise PageError("«%s» está %s: não se consegue carregar." % (target, state))
        else:
            self.evaluate("(()=>{const e=(%s)(%s),v=%s;e.focus();if(e.type==='checkbox'||e.type==='radio'){if(e.checked!==(v!=='false'))e.click();return}"
                          "const p=Object.getPrototypeOf(e),d=Object.getOwnPropertyDescriptor(p,'value');if(d&&d.set)d.set.call(e,v);else e.textContent=v;"
                          "e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))})()" % (_FIND, json.dumps(target), json.dumps(value)))
        self.pump(0.3)


def check(target, root, steps=(), expect="", condition="", matches=None, cancel=None) -> str:
    """Confere a página e devolve uma frase com o que se viu. Levanta PageError com a razão se não passar."""
    url, program = address(target, root), browser_path()
    if url.startswith("file:") and not (Path(root) / str(target).split("?")[0].split("#")[0]).is_file():
        raise PageError("o ficheiro %s não existe." % target)
    if not program:
        raise RuntimeError("Não há Edge nem Chrome neste PC para abrir a página.")
    matches = matches or (lambda wanted, text: wanted in text)
    for old in Path(tempfile.gettempdir()).glob("meister-pagina-*"):   # restos de uma vez em que o PC estava demasiado ocupado
        try:
            if time.time() - old.stat().st_mtime > 3600:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            continue
    profile = tempfile.mkdtemp(prefix="meister-pagina-")
    process = page = None
    try:
        process = subprocess.Popen([program, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profile, "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
                                    "--mute-audio", "--window-size=1280,800", "about:blank"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        port_file, until, tabs = Path(profile) / "DevToolsActivePort", time.monotonic() + 20, []
        while not tabs:
            if time.monotonic() > until:
                raise RuntimeError("O browser invisível não arrancou.")
            time.sleep(0.1)
            try:
                port = int(port_file.read_text().split()[0])
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/json" % port, timeout=3) as answer:
                    tabs = [t for t in json.load(answer) if t.get("type") == "page"]
            except (OSError, ValueError, IndexError):
                continue
        page = _Page(tabs[0]["webSocketDebuggerUrl"], cancel)
        for domain in ("Page", "Runtime", "Log"):
            page.call(domain + ".enable")
        page.pump(0.1)
        page.loaded, page.errors = False, []
        moved = page.call("Page.navigate", dict(url=url))
        if moved.get("errorText"):
            raise PageError("a página não abriu (%s)." % moved["errorText"])
        page.wait_load()
        page.pump(0.5)
        for number, step in enumerate(steps, 1):
            try:
                page.step(step)
            except PageError as exc:
                raise PageError("passo %d (%s): %s" % (number, step["acao"], exc) + _console(page)) from None
        until = time.monotonic() + 4
        while True:   # o que se espera pode demorar um pouco a aparecer
            text = page.text()
            seen = not expect or matches(expect, text)
            try:
                held = not condition or bool(page.evaluate(condition))
            except PageError as exc:
                raise PageError("a condição «%s» deu erro: %s" % (condition[:200], exc) + _console(page)) from None
            if (seen and held) or time.monotonic() > until:
                break
            page.pump(0.2)
        if not seen:
            raise PageError("não aparece «%s». Na página lê-se: «%s»" % (expect[:200], " ".join(text.split())[:600] or "(nada)") + _console(page))
        if not held:
            raise PageError("a condição «%s» não é verdade." % condition[:200] + _console(page))
        if page.errors:
            raise PageError("a página dá erros." + _console(page))
        return "abriu sem erros" + (", %d passo(s) feitos" % len(steps) if steps else "") + (", aparece «%s»" % expect[:80] if expect else "") + (", condição verdadeira" if condition else "")
    except OSError as exc:
        raise RuntimeError("O browser invisível falhou: %s" % exc) from None
    finally:
        if page is not None:
            page.socket.sock.close()
        if process is not None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                process.kill()
            process.wait(10)
        for _ in range(50):   # o Edge demora um instante a largar os ficheiros do perfil
            shutil.rmtree(profile, ignore_errors=True)
            if not Path(profile).exists():
                break
            time.sleep(0.1)


def _console(page):
    return " Consola: " + " | ".join(e[:300] for e in page.errors[:5]) if page.errors else ""
