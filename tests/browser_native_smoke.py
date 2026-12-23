"""Ensaio MANUAL do browser integrado verdadeiro (WebView2): abas, captura da página e clique por coordenadas.

Não entra na suite (abre uma janela durante uns segundos). Correr na raiz do projecto:
    python tests/browser_native_smoke.py [pasta-para-guardar-as-capturas]
Serve uma página local com um canvas que regista os cliques no título, e confere tudo com o EmbeddedBrowser.
"""
import http.server
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PAGE = b"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ensaio</title>
<body style="margin:0;background:#123"><canvas id=c width=600 height=400 style="display:block"></canvas>
<a id=nova href="/outra" target="_blank" style="color:#fff;font-size:30px">abrir noutra aba</a>
<script>
const c = document.getElementById('c'), g = c.getContext('2d');
g.fillStyle = '#e33'; g.fillRect(200, 150, 200, 100); g.fillStyle = '#fff'; g.font = '30px Arial'; g.fillText('JOGAR', 250, 210);
c.addEventListener('mousedown', e => { document.title = 'baixo ' + Math.round(e.offsetX) + ',' + Math.round(e.offsetY); });
c.addEventListener('mouseup', e => { document.title += ' cima ' + Math.round(e.offsetX) + ',' + Math.round(e.offsetY); });
window.log = []; window.keys = [];
console.log('ola', 42); console.warn('cuidado'); console.error('partiu', {a: 1});
document.addEventListener('keydown', e => window.keys.push(e.key + '/' + e.code));
new Image().src = '/nao-existe.png';
setTimeout(() => { variavelQueNaoExiste.x = 1; }, 50);
c.addEventListener('contextmenu', e => { window.log.push('menu ' + e.button + ' ' + Math.round(e.offsetX) + ',' + Math.round(e.offsetY)); });
c.addEventListener('dblclick', e => { window.log.push('duplo ' + Math.round(e.offsetX) + ',' + Math.round(e.offsetY)); });
c.addEventListener('auxclick', e => { window.log.push('aux ' + e.button); });
c.addEventListener('wheel', e => { window.log.push('roda ' + Math.round(e.deltaY) + ' ' + Math.round(e.deltaX) + ' ' + Math.round(e.offsetX) + ',' + Math.round(e.offsetY)); });
</script>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE if self.path == '/' else b'<!doctype html><title>outra</title><h1>outra pagina</h1>'
        self.send_response(404 if 'nao-existe' in self.path else 200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    import webview

    from embedded_browser import EmbeddedBrowser
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d/' % server.server_address[1]
    window = webview.create_window('Ensaio do browser', html='<body style="background:#222;color:#ddd">ensaio</body>', width=1100, height=760)
    report = []

    def wait(check, what, seconds=15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = check()
            if value:
                return value
            time.sleep(0.15)
        raise TimeoutError(what)

    def run():
        try:
            assert window.events.loaded.wait(30), 'a janela de ensaio nao abriu'
            time.sleep(0.5)
            browser = EmbeddedBrowser(window)
            browser.layout(dict(visible=True, x=20, y=20, width=900, height=640, viewport=window.native.ClientSize.Width))
            browser.open(base)
            wait(lambda: browser.state()['title'] == 'ensaio', 'a pagina nao carregou')
            rows = wait(lambda: len(browser.console()) >= 5 and browser.console(), 'consola incompleta: ' + str(browser.console()))
            kinds = sorted(row['tipo'] for row in rows)
            assert kinds == ['aviso', 'erro', 'excecao', 'log', 'rede'], rows
            assert any('variavelQueNaoExiste' in row['texto'] for row in rows) and any('nao-existe.png' in row['texto'] for row in rows), rows
            assert browser.error_count() == 3 and len(browser.console(only_errors=True)) == 3
            report.append('consola: ' + ' | '.join('%s %s %s' % (row['tipo'], row['texto'][:50], row.get('origem', '')) for row in rows))
            browser.type_text('Ola 7!')
            keys = browser._script('window.keys')
            assert keys == ['O/KeyO', 'l/KeyL', 'a/KeyA', ' /Space', '7/Digit7', '!/'], keys
            report.append('teclado: ' + str(keys))
            shot = browser.capture(grid=True)
            assert shot['data'][:3] == b'\xff\xd8\xff' and shot['width'] <= 1280, shot['width']
            if out:
                (out / 'captura-com-grelha.jpg').write_bytes(shot['data'])
                (out / 'captura-sem-grelha.jpg').write_bytes(browser.capture(grid=False)['data'])
            report.append('captura %dx%d, %d bytes' % (shot['width'], shot['height'], len(shot['data'])))
            scale = browser.shot['scale']
            browser.click_point(300 * scale, 200 * scale)   # o meio do botao desenhado no canvas
            title = wait(lambda: browser.state()['title'].startswith('baixo') and browser.state()['title'], 'o clique nao chegou ao canvas')
            assert title == 'baixo 300,200 cima 300,200', title
            report.append('clique por coordenadas: ' + title)
            browser.click_point(100 * scale, 100 * scale, 400 * scale, 300 * scale)
            title = wait(lambda: 'cima 400,300' in browser.state()['title'] and browser.state()['title'], 'o arrasto nao chegou')
            assert title == 'baixo 100,100 cima 400,300', title
            report.append('arrasto: ' + title)
            assert not browser._script("!!document.getElementById('__studio_grid')"), 'a grelha ficou na pagina'
            browser.click_point(300 * scale, 200 * scale, button='right')
            browser.click_point(310 * scale, 210 * scale, double=True)
            browser.click_point(320 * scale, 220 * scale, button='middle')
            browser.wheel(330 * scale, 230 * scale, 240, -60)
            log = wait(lambda: len(browser._script('window.log')) >= 5 and browser._script('window.log'), 'faltam eventos: ' + str(browser._script('window.log')))
            assert log == ['aux 2', 'menu 2 300,200', 'duplo 310,210', 'aux 1', 'roda 240 -60 330,230'], log
            report.append('clique direito, duplo, do meio e roda: ' + str(log))
            read = browser.interact('click', ref=next(e for e in browser.read()['elements'] if 'abrir noutra aba' in (e.get('label') or ''))['ref'], button='right')
            assert len(browser.tab_list()) == 1, 'o clique direito numa ligacao nao a deve abrir'
            assert browser.evaluate('1 + 2') == '3' and browser.evaluate('({a: [1, "x"], f() {}, n: document.body})') == '{"a":[1,"x"],"f":"function","n":"<body>"}', browser.evaluate('({a: [1, "x"], f() {}, n: document.body})')
            assert browser.evaluate('new Promise(ok => setTimeout(() => ok(document.title.length > 0), 50))') == 'true'
            assert browser.evaluate('window.naoExiste') == 'undefined' and browser.evaluate('document.getElementById("c")').startswith('<canvas id="c"'), browser.evaluate('document.getElementById("c")')
            try:
                browser.evaluate('funcaoQueNaoExiste()')
                raise AssertionError('devia dar erro')
            except RuntimeError as exc:
                assert 'funcaoQueNaoExiste' in str(exc), exc
            report.append('javascript na pagina: valores, promessas e erros')
            assert browser.emulate(390, 844, False) == (390, 844)
            assert browser.evaluate('[innerWidth, innerHeight]') == '[390,844]', browser.evaluate('[innerWidth, innerHeight]')
            phone = browser.capture(grid=True)
            assert (phone['width'], phone['height']) == (390, 844), (phone['width'], phone['height'])
            if out:
                (out / 'telemovel.jpg').write_bytes(phone['data'])
            browser.click_point(150, 180)
            title = wait(lambda: 'cima 150,180' in browser.state()['title'] and browser.state()['title'], 'o clique no ecra simulado falhou: ' + browser.state()['title'])
            browser.wheel(160, 190, 120)
            assert browser._script('window.log')[-1] == 'roda 120 0 160,190', browser._script('window.log')[-1]
            normal = browser.emulate()
            assert browser.evaluate('[innerWidth, innerHeight]') == '[%d,%d]' % normal and normal[0] > 390, normal
            browser.capture(grid=True)
            scale = browser.shot['scale']
            zoomed = browser.capture(zone=(250 * scale, 150 * scale, 100 * scale, 100 * scale))   # 0.7.38: ampliar uma zona
            assert (zoomed['width'], zoomed['height'], zoomed['zoom']) == (400, 400, 4.0), (zoomed['width'], zoomed['height'], zoomed['zoom'])
            if out:
                (out / 'zona-ampliada.jpg').write_bytes(zoomed['data'])
            assert not browser._script("!!document.getElementById('__studio_grid')"), 'a zona ampliada nao leva grelha'
            browser.click_point(240, 160)   # na imagem ampliada 4x a partir de (250, 150): (310, 190) na pagina
            title = wait(lambda: browser.state()['title'] == 'baixo 310,190 cima 310,190' and browser.state()['title'], 'o clique na zona ampliada caiu ao lado: ' + browser.state()['title'])
            try:
                browser.capture(zone=(0, 0, 5, 5))
                raise AssertionError('uma zona minuscula devia ser recusada')
            except ValueError as exc:
                assert 'pequena' in str(exc), exc
            print('zona ampliada 400x400 (4x) e clique certo nela')
            report.append('ecra de telemovel 390x844, clique certo (%s), e de volta a %dx%d' % (title, normal[0], normal[1]))
            import browser_view
            browser.evaluate('setInterval(() => { document.body.style.background = "#" + Math.floor(Math.random() * 16777215).toString(16).padStart(6, "0"); }, 40); 1')
            frames = browser.frames(4, 0.25)
            sheet = browser_view.contact_sheet(frames)
            assert len(frames) == 4 and len({shot['data'] for _m, shot in frames}) > 1 and 0.7 <= frames[-1][0] <= 1.6, [m for m, _s in frames]
            assert sheet['data'][:3] == b'\xff\xd8\xff' and browser.shot is None
            if out:
                (out / 'sequencia.jpg').write_bytes(sheet['data'])
            report.append('sequencia: 4 capturas em %s s, folha %dx%d' % (', '.join('%.2f' % m for m, _s in frames), sheet['width'], sheet['height']))
            first = browser.tabs[0]['id']
            second = browser.new_tab(base + 'outra')
            wait(lambda: browser.state()['title'] == 'outra', 'a aba nova nao carregou')
            rows = browser.tab_list()
            assert [(r['id'], r['active']) for r in rows] == [(first, False), (second, True)], rows
            try:
                browser.click_point(10, 10)
                raise AssertionError('clicou com a captura de outra aba')
            except ValueError:
                pass
            browser.select_tab(first)
            assert browser.state()['title'].startswith('baixo'), 'a primeira aba perdeu o estado'
            read = browser.read()
            assert read.get('abas') == 2 and read.get('aba') == first, {k: read.get(k) for k in ('aba', 'abas')}
            link = next(e for e in read['elements'] if 'abrir noutra aba' in (e.get('label') or ''))
            browser.interact('click', ref=link['ref'])
            wait(lambda: len(browser.tab_list()) == 3, 'o target=_blank nao abriu aba nova')
            report.append('abas: nova, mudar, popup em aba nova -> ' + str([(r['id'], r['title'], r['active']) for r in browser.tab_list()]))
            for _ in range(3):
                browser.close_tab()
            rows = browser.tab_list()
            assert len(rows) == 1 and rows[0]['active'], rows
            report.append('fechar todas deixa uma aba em branco: ' + str(rows[0]['url']))
            report.append('TUDO OK')
        except Exception as exc:  # noqa: BLE001
            import traceback
            report.append('FALHOU: ' + ''.join(traceback.format_exception(exc))[-1500:])
        finally:
            window.destroy()

    webview.start(run)
    print('\n'.join(report))
    return 0 if report and report[-1] == 'TUDO OK' else 1


if __name__ == '__main__':
    raise SystemExit(main())
