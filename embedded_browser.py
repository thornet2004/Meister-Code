"""Browser integrado: vistas WebView2 (uma por aba) alojadas no painel direito da janela principal.

Desde a 0.7.33 há abas (pedido do user, 09/12/2026): cada aba é um WebView2 próprio, só a aba atual está visível,
e o agente pode ver a página (captura) e clicar por coordenadas — para jogos em canvas, onde não há elementos a ler.
"""
from urllib.parse import urlsplit
import base64
import collections
import json
import sys
import time
from pathlib import Path

MAX_TABS = 8
SHOT_SIDE = 1280       # maior lado da captura entregue ao modelo, em píxeis
SHOT_QUALITY = 72      # JPEG
MIN_ZONE = 20           # lado mínimo da zona a ampliar, em píxeis da captura
MAX_ZOOM = 4.0          # ampliação máxima de uma zona (píxeis da imagem por píxel da página)
GRID_STEP = 100        # espaço entre as linhas da grelha de coordenadas desenhada por cima da captura
BUTTONS = {"left": 1, "right": 2, "middle": 4}   # botão do rato → máscara do CDP
LOG_SIZE = 200         # mensagens da consola guardadas por aba
LOG_EVENTS = ("Runtime.consoleAPICalled", "Runtime.exceptionThrown", "Log.entryAdded")
MAX_TYPED = 500        # caracteres escritos de uma vez pelo teclado
SCREENS = {"telemovel": (390, 844, True), "tablet": (820, 1180, True), "portatil": (1366, 768, False)}   # largura, altura, é móvel
MAX_JS_RESULT = 6000   # caracteres do resultado de JavaScript devolvidos ao modelo


class EmbeddedBrowser:
    def __init__(self, window):
        self.window = window
        self.tabs = []          # dict(id, control, pending_url, loading, error)
        self.current = None     # a aba à vista
        self.rect = None        # último retângulo pedido pela interface
        self.counter = 0
        self.shot = None        # escala e tamanho da última captura, para converter as coordenadas do modelo
        self.hooked = False

    # A maior parte do código fala com «a aba atual»; estas propriedades mantêm-no simples.
    @property
    def control(self):
        return self.current["control"] if self.current else None

    @property
    def loading(self):
        return bool(self.current and self.current["loading"])

    @property
    def error(self):
        return self.current["error"] if self.current else ""

    def _ui(self, action):
        from System import Action
        result = []
        def run():
            result.append(action())
        self.window.native.Invoke(Action(run))
        return result[0]

    # ------------------------------------------------------------------ abas
    def _new_tab(self, url="about:blank"):
        """Cria a vista de uma aba nova e torna-a a atual. Corre na thread da interface."""
        from Microsoft.Web.WebView2.WinForms import WebView2
        from System.Drawing import Color
        from System.Windows.Forms import DockStyle
        self.counter += 1
        tab = dict(id=str(self.counter), control=WebView2(), pending_url=url or "about:blank", loading=False, error="", mute_menu=0.0, log=collections.deque(maxlen=LOG_SIZE))
        control = tab["control"]
        control.DefaultBackgroundColor = Color.FromArgb(24, 24, 24)
        control.Dock = getattr(DockStyle, "None")
        control.Visible = False
        self.window.native.Controls.Add(control)
        if not self.hooked:
            self.window.native.FormClosing += self._closing
            self.hooked = True
        # cada aba tem os seus próprios tratadores, para saber de que aba vem o evento
        tab["handlers"] = dict(ready=lambda sender, event: self._ready(tab, event), starting=lambda sender, event: self._starting(tab, event),
                               completed=lambda sender, event: self._completed(tab, event), popup=lambda sender, event: self._popup(tab, event), menu=lambda sender, event: self._menu(tab, event))
        control.CoreWebView2InitializationCompleted += tab["handlers"]["ready"]
        control.NavigationStarting += tab["handlers"]["starting"]
        control.NavigationCompleted += tab["handlers"]["completed"]
        control.EnsureCoreWebView2Async(self.window.native.webview.CoreWebView2.Environment)
        self.tabs.append(tab)
        self._show(tab)
        return tab

    def _show(self, tab):
        """Põe uma aba à vista (e esconde as outras), no retângulo que a interface pediu."""
        self.current = tab
        self.shot = None
        visible = bool(self.rect and self.rect.get("visible"))
        for other in self.tabs:
            other["control"].Visible = visible and other is tab
        if visible:
            self._place(tab)

    def _place(self, tab):
        from System.Drawing import Rectangle
        rect = self.rect
        scale = self.window.native.ClientSize.Width / max(1, float(rect["viewport"]))
        values = [int(float(rect[key]) * scale) for key in ("x", "y", "width", "height")]
        tab["control"].Bounds = Rectangle(values[0], values[1], max(1, values[2]), max(1, values[3]))
        tab["control"].BringToFront()

    def _find(self, tab_id):
        wanted = str(tab_id or "").strip()
        for tab in self.tabs:
            if tab["id"] == wanted:
                return tab
        raise ValueError("Aba desconhecida: " + (wanted or "(vazio)") + ". Abas abertas: " + ", ".join(tab["id"] for tab in self.tabs))

    def new_tab(self, url=""):
        def run():
            if len(self.tabs) >= MAX_TABS:
                raise ValueError("Já há %d abas abertas (o máximo). Fecha uma primeiro." % MAX_TABS)
            return self._new_tab(url or "about:blank")["id"]
        return self._guarded(run)

    def select_tab(self, tab_id):
        def run():
            self._show(self._find(tab_id))
            return self.current["id"]
        return self._guarded(run)

    def close_tab(self, tab_id=""):
        def run():
            tab = self._find(tab_id) if tab_id else self.current
            if tab is None:
                return ""
            position = self.tabs.index(tab)
            self.tabs.remove(tab)
            self.window.native.Controls.Remove(tab["control"])
            tab["control"].Dispose()
            if not self.tabs:          # nunca fica sem aba: a última dá lugar a uma em branco
                self.current = None
                self._new_tab()
            elif tab is self.current:
                self._show(self.tabs[min(position, len(self.tabs) - 1)])
            return self.current["id"]
        return self._guarded(run)

    def _guarded(self, action):
        """Corre na thread da interface e traz as exceções para quem chamou (o Invoke engole-as de outra forma)."""
        def run():
            try:
                return ("ok", action())
            except Exception as exc:  # noqa: BLE001
                return ("error", exc)
        kind, value = self._ui(run)
        if kind == "error":
            raise value
        return value

    def tab_list(self):
        def run():
            rows = []
            for tab in self.tabs:
                core = tab["control"].CoreWebView2
                rows.append({"id": tab["id"], "url": str(core.Source) if core else tab["pending_url"], "title": str(core.DocumentTitle) if core else "",
                             "active": tab is self.current, "loading": tab["loading"]})
            return rows
        return self._ui(run)

    # ------------------------------------------------------------------ navegação
    def open(self, url=""):
        def run():
            if not self.tabs:
                self._new_tab(url or "about:blank")
                return
            if url:
                tab = self.current
                tab["pending_url"] = url
                if tab["control"].CoreWebView2:
                    tab["control"].CoreWebView2.Navigate(url)
        self._ui(run)

    def _closing(self, sender, event):
        for tab in self.tabs:
            tab["control"].Dispose()

    def _ready(self, tab, event):
        if not event.IsSuccess:
            tab["error"] = str(event.InitializationException)
            return
        # Nenhum js_api ou host object é instalado neste WebView.
        tab["control"].CoreWebView2.NewWindowRequested += tab["handlers"]["popup"]
        tab["control"].CoreWebView2.ContextMenuRequested += tab["handlers"]["menu"]
        self._listen(tab)
        tab["control"].CoreWebView2.Navigate(tab["pending_url"])

    def _popup(self, tab, event):
        """Uma página pediu uma janela nova: abre numa aba nova (ou na mesma, se já não couberem mais)."""
        event.Handled = True
        if urlsplit(event.Uri).scheme not in ("http", "https"):
            return
        if len(self.tabs) < MAX_TABS:
            self._new_tab(str(event.Uri))
        else:
            tab["control"].CoreWebView2.Navigate(event.Uri)

    def _listen(self, tab):
        """Passa a guardar o que a página escreve na consola, as exceções e os pedidos falhados (0.7.35): é onde está a causa
        de quase tudo quando um jogo ou site «não faz nada». Se falhar, o browser funciona na mesma, só sem consola."""
        try:
            core = tab["control"].CoreWebView2
            tab["receivers"] = []
            for name in LOG_EVENTS:
                handler = (lambda kind: lambda sender, event: self._logged(tab, kind, event))(name)
                receiver = core.GetDevToolsProtocolEventReceiver(name)
                receiver.DevToolsProtocolEventReceived += handler
                tab["receivers"].append((receiver, handler))   # guardados para não serem recolhidos
            core.CallDevToolsProtocolMethodAsync("Runtime.enable", "{}")
            core.CallDevToolsProtocolMethodAsync("Log.enable", "{}")
        except Exception as exc:  # noqa: BLE001
            tab["log"].append(dict(tipo="aviso", texto="A consola desta aba não pôde ser escutada: " + str(exc)[:200]))

    def _logged(self, tab, kind, event):
        try:
            entry = console_entry(kind, json.loads(event.ParameterObjectAsJson))
            if entry:
                tab["log"].append(entry)
        except Exception:  # noqa: BLE001  (uma mensagem mal formada não pode partir o browser)
            pass

    def console(self, clear=False, only_errors=False):
        """Mensagens da consola da aba atual, da mais antiga para a mais recente. Limpam-se a cada navegação."""
        def run():
            rows = list(self.current["log"]) if self.current else []
            if clear and self.current:
                self.current["log"].clear()
            return rows
        rows = self._ui(run)
        return [row for row in rows if row["tipo"] in ERROR_KINDS] if only_errors else rows

    def error_count(self):
        return self._ui(lambda: sum(1 for row in (self.current["log"] if self.current else ()) if row["tipo"] in ERROR_KINDS))

    def _menu(self, tab, event):
        """O clique direito do agente não abre o menu nativo do browser (ficava por cima da página, sem ninguém para o fechar).
        O do utilizador continua a abrir."""
        if time.monotonic() < tab["mute_menu"]:
            event.Handled = True

    def _starting(self, tab, event):
        if event.Uri != "about:blank" and urlsplit(event.Uri).scheme not in ("http", "https"):
            event.Cancel = True
            return
        tab["loading"] = True
        tab["error"] = ""
        tab["log"].clear()   # página nova, consola nova

    def _completed(self, tab, event):
        tab["loading"] = False
        tab["error"] = "" if event.IsSuccess else str(event.WebErrorStatus)

    def layout(self, rect):
        def run():
            self.rect = dict(rect)
            if not self.tabs:
                return
            visible = bool(rect.get("visible"))
            for tab in self.tabs:
                tab["control"].Visible = visible and tab is self.current
            if visible:
                self._place(self.current)
        self._ui(run)

    def action(self, action):
        def run():
            core = self.control.CoreWebView2 if self.control else None
            if core is None:
                return
            if action == "back" and core.CanGoBack:
                core.GoBack()
            elif action == "forward" and core.CanGoForward:
                core.GoForward()
            elif action == "reload":
                core.Reload()
        self._ui(run)

    def state(self):
        def run():
            core = self.control.CoreWebView2 if self.control else None
            return {"url": str(core.Source) if core else "", "title": str(core.DocumentTitle) if core else "",
                    "back": bool(core and core.CanGoBack), "forward": bool(core and core.CanGoForward),
                    "loading": self.loading, "error": self.error}
        state = self._ui(run)
        state["tabs"] = self.tab_list()
        return state

    def _wait_loaded(self, timeout, message):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            ready = self._ui(lambda: self.control is not None and self.control.CoreWebView2 is not None)
            if ready and not self.loading:
                return
            if self.error:
                raise RuntimeError(self.error)
            time.sleep(0.1)
        raise TimeoutError(message)

    def run_after_load(self, script, timeout=20):
        """Espera a página acabar de carregar e corre um script nela (ex.: semear a chave de admin)."""
        self._wait_loaded(timeout, "A página demorou demasiado a carregar.")
        return self._script(script)

    def _script(self, script):
        task = self._ui(lambda: self.control.CoreWebView2.ExecuteScriptAsync(script))
        if not task.Wait(10000):
            raise TimeoutError("O browser não respondeu ao comando em 10 segundos.")
        result = json.loads(task.Result)
        if isinstance(result, dict) and result.get("studio_error"):
            raise RuntimeError(result["studio_error"])
        return result

    def _protocol(self, method, arguments):
        task = self._ui(lambda: self.control.CoreWebView2.CallDevToolsProtocolMethodAsync(method, json.dumps(arguments)))
        if not task.Wait(10000):
            raise TimeoutError("A interação com o browser excedeu 10 segundos.")
        return task.Result

    def read(self):
        self._wait_loaded(20, "A página ainda está a carregar. Tenta ler novamente.")
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        self._script((root / "web" / "browser-agent.js").read_text(encoding="utf-8"))
        result = self._script("window.__studioBrowserAgent.read()")
        if isinstance(result, dict) and len(self.tabs) > 1:
            result["aba"] = self.current["id"]
            result["abas"] = len(self.tabs)
        return result

    # ------------------------------------------------------------------ ver e clicar por coordenadas
    def capture(self, grid=True, zone=None):
        """Captura a parte visível da página (canvas incluído). Devolve dict(data=JPEG, width, height, url, title).

        A imagem vem reduzida a SHOT_SIDE no maior lado; guarda-se a escala para converter os pontos que o modelo
        indicar (em píxeis da imagem) em píxeis da página. Com `grid`, desenha-se por cima uma grelha numerada de
        GRID_STEP em GRID_STEP píxeis da imagem — os modelos acertam melhor a ler números do que a adivinhar píxeis.
        Com `zone` = (x, y, largura, altura) em píxeis da ÚLTIMA captura, entrega só esse retângulo, ampliado (texto
        pequeno e detalhes finos perdem-se na captura inteira reduzida); sem grelha. As coordenadas seguintes passam a
        ser as da imagem ampliada.
        """
        self._wait_loaded(20, "A página ainda está a carregar. Tenta outra vez.")
        size = self._script("({w: window.innerWidth, h: window.innerHeight, d: window.devicePixelRatio || 1})")
        width, height, ratio = max(1, int(size["w"])), max(1, int(size["h"])), float(size["d"]) or 1.0
        scale = min(1.0, SHOT_SIDE / max(width, height))   # píxeis da imagem por píxel da página
        left = top = 0.0
        if zone is not None:
            try:
                zx, zy, zw, zh = (float(value) for value in zone)
            except (TypeError, ValueError):
                raise ValueError("Zona inválida: indica x, y, largura e altura em píxeis da última captura.") from None
            if zw < MIN_ZONE or zh < MIN_ZONE:
                raise ValueError("Zona demasiado pequena: no mínimo %d×%d píxeis." % (MIN_ZONE, MIN_ZONE))
            start = self._page_point(zx, zy)
            end = self._page_point(min(zx + zw, self.shot["width"]), min(zy + zh, self.shot["height"]))
            left, top, width, height = start["x"], start["y"], max(1.0, end["x"] - start["x"]), max(1.0, end["y"] - start["y"])
            scale, grid = min(MAX_ZOOM, SHOT_SIDE / max(width, height)), False
        if grid:
            self._script(_GRID_SCRIPT % dict(step=GRID_STEP / scale, label=GRID_STEP))
            time.sleep(0.08)
        try:
            raw = self._protocol("Page.captureScreenshot", {"format": "jpeg", "quality": SHOT_QUALITY, "captureBeyondViewport": False,
                                                            "clip": {"x": left, "y": top, "width": width, "height": height, "scale": scale / ratio}})
        finally:
            if grid:
                self._script("(() => {const g = document.getElementById('__studio_grid'); if (g) g.remove(); return true;})()")
        data = base64.b64decode(json.loads(raw)["data"])
        self.shot = dict(scale=scale, width=int(round(width * scale)), height=int(round(height * scale)), tab=self.current["id"], left=left, top=top)
        page = self._ui(lambda: (str(self.control.CoreWebView2.Source), str(self.control.CoreWebView2.DocumentTitle)))
        return dict(data=data, width=self.shot["width"], height=self.shot["height"], url=page[0], title=page[1], zoom=round(scale, 2))

    def evaluate(self, code):
        """Corre uma expressão de JavaScript na página e devolve o valor (texto JSON, cortado). As promessas são esperadas."""
        code = str(code or "").strip()
        if not code:
            raise ValueError("Falta o código JavaScript.")
        self._wait_loaded(20, "A página ainda está a carregar. Tenta outra vez.")
        data = json.loads(self._protocol("Runtime.evaluate", {"expression": code, "awaitPromise": True, "timeout": 8000, "userGesture": True}))
        if data.get("exceptionDetails"):
            detail = data["exceptionDetails"]
            raise RuntimeError("Erro de JavaScript: " + str((detail.get("exception") or {}).get("description") or detail.get("text") or "desconhecido")[:900])
        result = data.get("result") or {}
        if result.get("objectId"):   # objeto: descreve-se na própria página (elemento → HTML, função → nome, o resto → JSON)
            told = json.loads(self._protocol("Runtime.callFunctionOn", {"objectId": result["objectId"], "returnByValue": True, "functionDeclaration": _DESCRIBE}))
            text = str((told.get("result") or {}).get("value") or result.get("description") or "objeto")
        elif "value" in result:
            text = json.dumps(result["value"], ensure_ascii=False)
        else:
            text = str(result.get("unserializableValue") or result.get("type") or "undefined")
        return text if len(text) <= MAX_JS_RESULT else text[:MAX_JS_RESULT] + "… (cortado; pede só a parte de que precisas)"

    def emulate(self, width=0, height=0, mobile=False):
        """Põe a página da aba atual com o tamanho de outro ecrã (telemóvel, tablet…); sem largura, volta ao tamanho do painel.
        O ecrã simulado é encolhido para caber no painel, se for maior. Devolve (largura, altura) em vigor."""
        self._wait_loaded(20, "A página ainda está a carregar. Tenta outra vez.")
        self._protocol("Emulation.clearDeviceMetricsOverride", {})
        self.shot = None
        self.current["screen"] = None
        self.current["zoom"] = 1.0
        time.sleep(0.15)
        size = self._script("({w: window.innerWidth, h: window.innerHeight})")
        if not width:
            return int(size["w"]), int(size["h"])
        width, height = max(240, min(3840, int(width))), max(240, min(3840, int(height or width * 16 // 9)))
        scale = min(1.0, float(size["w"]) / width, float(size["h"]) / height)
        self._protocol("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 0, "mobile": bool(mobile), "scale": scale})
        self.current["screen"] = (width, height)
        self.current["zoom"] = scale
        time.sleep(0.3)
        return width, height

    def frames(self, count=4, interval=0.3):
        """Várias capturas seguidas (sem grelha), para ver movimento. Devolve [(segundos desde a primeira, captura), …]."""
        count, interval = max(2, min(6, int(count))), max(0.05, min(2.0, float(interval)))
        start, out = time.monotonic(), []
        for index in range(count):
            wait = start + index * interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            moment = time.monotonic() - start
            out.append((moment, self.capture(grid=False)))
        self.shot = None   # as coordenadas de uma folha de capturas não servem para clicar
        return out

    def _page_point(self, x, y):
        """Ponto da última captura (píxeis da imagem) → ponto da página."""
        if not self.shot or self.shot["tab"] != self.current["id"]:
            raise ValueError("Vê primeiro a página com browser_ver: as coordenadas são as da última captura desta aba.")
        x, y = float(x), float(y)
        if not (0 <= x <= self.shot["width"] and 0 <= y <= self.shot["height"]):
            raise ValueError("Ponto fora da captura (%d×%d)." % (self.shot["width"], self.shot["height"]))
        return {"x": round(x / self.shot["scale"] + self.shot.get("left", 0.0), 1), "y": round(y / self.shot["scale"] + self.shot.get("top", 0.0), 1)}

    def _on_screen(self, point):
        """Ponto da página → ponto para o rato. Só difere com um ecrã simulado encolhido para caber no painel (emulate):
        aí o CDP quer as coordenadas já encolhidas (visto no ensaio nativo de 10/12/2026: sem isto o clique caía ao lado)."""
        zoom = float((self.current or {}).get("zoom") or 1.0)
        return point if point is None or zoom == 1.0 else {"x": round(point["x"] * zoom, 1), "y": round(point["y"] * zoom, 1)}

    def _press(self, start, button="left", double=False, end=None):
        """Carrega e larga um botão do rato num ponto da página; com `end` arrasta até lá; `double` é o duplo clique."""
        if button not in BUTTONS:
            raise ValueError("Botão desconhecido: usa esquerdo, direito ou meio.")
        if button == "right":   # o menu de contexto do próprio browser taparia a página; o da página (HTML) aparece na mesma
            self.current["mute_menu"] = time.monotonic() + 1.5
        mask = BUTTONS[button]
        start, end = self._on_screen(start), self._on_screen(end)
        self._protocol("Input.dispatchMouseEvent", {"type": "mouseMoved", **start})
        time.sleep(0.05)
        for count in ((1, 2) if double and not end else (1,)):
            self._protocol("Input.dispatchMouseEvent", {"type": "mousePressed", **start, "button": button, "buttons": mask, "clickCount": count})
            if end:
                for step in range(1, 9):   # arrasto em passos, para as páginas que seguem o movimento
                    point = {"x": start["x"] + (end["x"] - start["x"]) * step / 8, "y": start["y"] + (end["y"] - start["y"]) * step / 8}
                    self._protocol("Input.dispatchMouseEvent", {"type": "mouseMoved", **point, "button": button, "buttons": mask})
                    time.sleep(0.02)
            self._protocol("Input.dispatchMouseEvent", {"type": "mouseReleased", **(end or start), "button": button, "buttons": 0, "clickCount": count})
            time.sleep(0.04)

    def click_point(self, x, y, x2=None, y2=None, button="left", double=False):
        """Clica num ponto da última captura (botão esquerdo, direito ou do meio; simples ou duplo); com (x2, y2) arrasta."""
        start = self._page_point(x, y)
        end = self._page_point(x2, y2) if x2 is not None and y2 is not None else None
        self._press(start, button, double, end)
        time.sleep(0.45)

    def wheel(self, x, y, down=0, right=0):
        """Roda a roda do rato num ponto da última captura: desloca o que estiver debaixo do ponteiro (painel, lista, zoom de um canvas)."""
        point = self._on_screen(self._page_point(x, y))
        limit = lambda value: max(-10000, min(10000, int(value or 0)))  # noqa: E731
        zoom = float(self.current.get("zoom") or 1.0)   # com o ecrã simulado encolhido, o CDP também encolhe a distância da roda
        self._protocol("Input.dispatchMouseEvent", {"type": "mouseMoved", **point})
        time.sleep(0.05)
        self._protocol("Input.dispatchMouseEvent", {"type": "mouseWheel", **point, "deltaX": round(limit(right) * zoom, 1), "deltaY": round(limit(down) * zoom, 1)})
        time.sleep(0.45)

    def type_text(self, text, ref=""):
        """Escreve texto pelo teclado, tecla a tecla (keydown/keyup), no elemento focado — ou no `ref`, se vier. Serve para
        jogos e páginas que ouvem as teclas; para preencher um campo de formulário, `fill` é mais seguro."""
        text = str(text or "")
        if not text:
            raise ValueError("Falta o texto a escrever.")
        if len(text) > MAX_TYPED:
            raise ValueError("Texto demasiado longo para o teclado (máximo %d caracteres)." % MAX_TYPED)
        if ref:
            self._agent_script("focus", ref)
        for char in text:
            if char == "\n":
                key = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "text": "\r"}
            else:
                key = {"key": char, "text": char, "unmodifiedText": char}
                if char.isascii() and char.isalnum():
                    key.update(code=("Key" + char.upper()) if char.isalpha() else ("Digit" + char), windowsVirtualKeyCode=ord(char.upper()))
                elif char == " ":
                    key.update(code="Space", windowsVirtualKeyCode=32)
            self._protocol("Input.dispatchKeyEvent", {"type": "keyDown", **key})
            self._protocol("Input.dispatchKeyEvent", {"type": "keyUp", **{k: v for k, v in key.items() if k not in ("text", "unmodifiedText")}})
        time.sleep(0.35)

    def interact(self, action, ref="", text="", key="", amount=600, button="left", double=False):
        if action == "click":
            self._press(self._agent_script("locate", ref), button, double)
        elif action == "fill":
            self._agent_script("fill", ref, text)
        elif action == "key":
            if ref:
                self._agent_script("focus", ref)
            keys = {"Enter":13,"Tab":9,"Escape":27,"Backspace":8,"Delete":46,"ArrowUp":38,"ArrowDown":40,"ArrowLeft":37,"ArrowRight":39,"Home":36,"End":35,"Space":32,"PageUp":33,"PageDown":34}
            if key not in keys:
                raise ValueError("Tecla não suportada: " + key)
            for event in ("keyDown", "keyUp"):
                self._protocol("Input.dispatchKeyEvent", {"type":event,"key":" " if key=="Space" else key,"code":key,"windowsVirtualKeyCode":keys[key],"text":("\r" if key=="Enter" else " " if key=="Space" else "") if event=="keyDown" else ""})
        elif action == "scroll":
            self._agent_script("scroll", max(-10000,min(10000,int(amount))))
        else:
            raise ValueError("Ação desconhecida: " + action)
        time.sleep(0.35)
        return self.read()

    def _agent_script(self, method, *args):
        values = ",".join(json.dumps(arg, ensure_ascii=True) for arg in args)
        return self._script("(() => {try {return window.__studioBrowserAgent." + method + "(" + values + ");} catch(e) {return {studio_error:String(e.message || e)};}})()")


# Corre na página, com `this` = o objeto devolvido pelo código do agente.
_DESCRIBE = """function() {
  if (this instanceof Node) return (this.outerHTML || this.nodeName).slice(0, 1500);
  if (typeof this === 'function') return 'function ' + (this.name || '(anónima)');
  const seen = new WeakSet();
  try {
    return JSON.stringify(this, (key, value) => {
      if (value instanceof Node) return '<' + value.nodeName.toLowerCase() + '>';
      if (typeof value === 'function') return 'function';
      if (value && typeof value === 'object') { if (seen.has(value)) return '(ciclo)'; seen.add(value); }
      return value;
    }).slice(0, 8000);
  } catch (e) { return String(this); }
}"""


ERROR_KINDS = ("erro", "excecao", "rede")


def console_entry(kind, data):
    """Evento do CDP → dict(tipo, texto, origem) curto, ou None se não interessa. Tipos: log, aviso, erro, excecao, rede."""
    def where(url, line):
        return ("%s:%s" % (str(url).rsplit("/", 1)[-1][:80] or url, int(line) + 1)) if url else ""
    if kind == "Runtime.consoleAPICalled":
        level = data.get("type", "log")
        if level in ("debug", "startGroup", "startGroupCollapsed", "endGroup", "clear", "table", "dir", "count", "timeEnd"):
            return None
        text = " ".join(str(arg.get("value", arg.get("description", arg.get("type", "")))) for arg in data.get("args", []))
        frame = ((data.get("stackTrace") or {}).get("callFrames") or [{}])[0]
        return dict(tipo={"error": "erro", "assert": "erro", "warning": "aviso"}.get(level, "log"), texto=text[:600], origem=where(frame.get("url"), frame.get("lineNumber", 0)))
    if kind == "Runtime.exceptionThrown":
        detail = data.get("exceptionDetails") or {}
        text = (detail.get("exception") or {}).get("description") or detail.get("text") or "Erro de JavaScript"
        return dict(tipo="excecao", texto=str(text)[:900], origem=where(detail.get("url"), detail.get("lineNumber", 0)))
    if kind == "Log.entryAdded":
        entry = data.get("entry") or {}
        level, source = entry.get("level"), entry.get("source")
        if level not in ("error", "warning"):
            return None
        text = str(entry.get("text") or "")[:500] + ((" — " + str(entry["url"])[:200]) if entry.get("url") and source == "network" else "")
        return dict(tipo="rede" if source == "network" and level == "error" else "erro" if level == "error" else "aviso", texto=text,
                    origem="" if source == "network" else where(entry.get("url"), entry.get("lineNumber", 0)))
    return None


# Grelha de coordenadas por cima da página, só durante a captura: linhas finas e números nas margens de cima e da esquerda.
# `step` vem em píxeis da página e `label` em píxeis da imagem (o que o modelo deve escrever).
_GRID_SCRIPT = """(() => {
  const old = document.getElementById('__studio_grid'); if (old) old.remove();
  const step = %(step)f, label = %(label)d, g = document.createElement('div');
  g.id = '__studio_grid';
  g.style.cssText = 'position:fixed;inset:0;z-index:2147483647;pointer-events:none;font:bold 11px/1 Arial,sans-serif;';
  const line = (css) => { const d = document.createElement('div'); d.style.cssText = 'position:absolute;background:rgba(255,0,170,.55);' + css; g.appendChild(d); };
  const tag = (text, css) => { const d = document.createElement('div'); d.textContent = text;
    d.style.cssText = 'position:absolute;background:#000;color:#fff;padding:1px 3px;border-radius:2px;' + css; g.appendChild(d); };
  for (let i = 1; i * step < window.innerWidth; i++) { line('top:0;bottom:0;width:1px;left:' + (i * step) + 'px'); tag(String(i * label), 'top:0;left:' + (i * step + 2) + 'px'); }
  for (let i = 1; i * step < window.innerHeight; i++) { line('left:0;right:0;height:1px;top:' + (i * step) + 'px'); tag(String(i * label), 'left:0;top:' + (i * step + 2) + 'px'); }
  (document.body || document.documentElement).appendChild(g);
  return true;
})()"""
