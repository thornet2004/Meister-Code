"""Browser integrado: abas e «ver a página» (captura + clique por coordenadas), 0.7.33. O WebView2 verdadeiro ensaia-se
à parte com `python tests/browser_native_smoke.py`; aqui confere-se a ligação às ferramentas do agente com um browser falso."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import browser_view
from tool_catalog import BROWSER_TOOLS, slim_tools

JPEG = b'\xff\xd8\xff' + b'x' * 40


class FakeBrowser:
    def __init__(self):
        self.tabs = [dict(id='1', url='http://jogo.test/', title='Jogo')]
        self.active = '1'
        self.calls = []
        self.log = []

    def open(self, url=''):
        self.calls.append(('open', url))

    def read(self):
        return dict(url='http://jogo.test/', title='Jogo', text='', elements=[])

    def capture(self, grid=True, zone=None):
        if zone is not None:
            if float(zone[2]) < 20:
                raise ValueError('Zona demasiado pequena: no mínimo 20×20 píxeis.')
            self.calls.append(('zone', tuple(zone)))
            return dict(data=JPEG, width=1280, height=640, url='http://jogo.test/', title='Jogo', zoom=3.2)
        self.calls.append(('capture', grid))
        return dict(data=JPEG, width=900, height=640, url='http://jogo.test/', title='Jogo')

    def click_point(self, x, y, x2=None, y2=None, button='left', double=False):
        if x is None or float(x) > 900:
            raise ValueError('Ponto fora da captura (900×640).')
        self.calls.append(('click', x, y, x2, y2) + ((button, double) if (button, double) != ('left', False) else ()))

    def wheel(self, x, y, down=0, right=0):
        self.calls.append(('wheel', x, y, down, right))

    def interact(self, action, ref='', text='', key='', amount=600, button='left', double=False):
        self.calls.append((action, ref, amount, button, double))
        return self.read()

    def console(self, clear=False, only_errors=False):
        rows = [row for row in self.log if not only_errors or row['tipo'] in ('erro', 'excecao', 'rede')]
        if clear:
            self.log = []
        return rows

    def error_count(self):
        return len(self.console(only_errors=True))

    def type_text(self, text, ref=''):
        self.calls.append(('type', text, ref))

    def evaluate(self, code):
        self.calls.append(('js', code))
        if 'partir' in code:
            raise RuntimeError('Erro de JavaScript: ReferenceError: partir is not defined')
        return '42'

    def emulate(self, width=0, height=0, mobile=False):
        self.calls.append(('screen', width, height, mobile))
        return (int(width), int(height)) if width else (900, 640)

    def frames(self, count=4, interval=0.3):
        import io as _io
        from PIL import Image
        out = []
        for index in range(int(count)):
            data = _io.BytesIO()
            Image.new('RGB', (900, 640), (40 * index, 0, 0)).save(data, 'JPEG')
            out.append((index * float(interval), dict(data=data.getvalue(), width=900, height=640, url='http://jogo.test/', title='Jogo')))
        return out

    def tab_list(self):
        return [dict(id=t['id'], url=t['url'], title=t['title'], active=t['id'] == self.active, loading=False) for t in self.tabs]

    def new_tab(self, url=''):
        self.tabs.append(dict(id=str(len(self.tabs) + 1), url=url or 'about:blank', title=''))
        self.active = self.tabs[-1]['id']

    def select_tab(self, tab_id):
        if tab_id not in [t['id'] for t in self.tabs]:
            raise ValueError('Aba desconhecida: ' + tab_id)
        self.active = tab_id

    def close_tab(self, tab_id=''):
        self.tabs = [t for t in self.tabs if t['id'] != (tab_id or self.active)]
        self.active = self.tabs[-1]['id']

    def state(self):
        return dict(url='http://jogo.test/', title='Jogo', back=False, forward=False, loading=False, error='', tabs=self.tab_list())


class FakeWindow:
    def evaluate_js(self, script):
        return True


class ViewTests(unittest.TestCase):
    def test_only_the_latest_captures_stay_in_the_context(self):
        shot = dict(data=JPEG, width=900, height=640, url='http://x', title='Jogo')
        messages = [dict(role='user', content='olá')] + [browser_view.message(shot) for _ in range(5)] + [dict(role='user', content=[dict(type='text', text='outra imagem'), dict(type='image_url', image_url=dict(url='data:x'))])]
        browser_view.prune(messages)
        kinds = ['img' if isinstance(m['content'], list) else m['content'][:9] for m in messages]
        self.assertEqual(kinds, ['olá', '[Captura ', '[Captura ', '[Captura ', 'img', 'img', 'img'], 'ficam as 2 últimas capturas; imagens de outra origem não se tocam')
        self.assertTrue(messages[-2]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,/9j/'))
        self.assertIn('grelha', browser_view.describe(shot, True))
        self.assertNotIn('grelha', browser_view.describe(shot, False))

    def test_the_new_tools_are_in_the_catalogue_and_come_with_browser_words(self):
        for name in ('browser_ver', 'browser_clicar_ponto', 'browser_abas'):
            self.assertIn(name, BROWSER_TOOLS)
        self.assertIn('Space', BROWSER_TOOLS['browser_tecla']['function']['parameters']['properties']['tecla']['enum'])
        kept, _hidden = slim_tools(list(BROWSER_TOOLS.values()), 'abre o jogo no browser e clica no botão do canvas', [])
        self.assertIn('browser_ver', [t['function']['name'] for t in kept])


class ToolTests(unittest.TestCase):
    def setUp(self):
        import api
        import config
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        (home / 'settings').mkdir()
        self.patches = [patch('config.config_dir', return_value=home / 'settings'), patch('config.application_root', return_value=home / 'app'),
                        patch('sys.platform', 'win32')]
        for item in self.patches:
            item.start()
        cfg = config.default_config()
        cfg['providers'].append(dict(id='router', name='OpenRouter', kind='openrouter', api_key='sk-nuvem', models=[dict(id='olhos', name='Olhos', type='chat')]))
        cfg['chat'] = dict(provider_id='router', model_id='olhos')
        cfg.setdefault('preferences', {})['approval'] = 'auto'
        config.save_config(cfg)
        self.config = config
        self.app = api.Api()
        self.app._window = FakeWindow()
        self.app._browser = self.browser = FakeBrowser()

    def tearDown(self):
        self.app._window = None
        self.app._lsp.close()
        self.app._mcp.close()
        self.app._folder_tools.close()
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def run_tool(self, name, args, ctx=None):
        steps = []
        ctx = dict(_vision=True) if ctx is None else ctx
        return json.loads(self.app._dispatch_browser_tool(name, args, steps, ctx)), steps, ctx

    def test_seeing_and_clicking_by_coordinates(self):
        result, steps, ctx = self.run_tool('browser_ver', {})
        self.assertIn('900×640', result['resultado'])
        self.assertEqual((len(ctx['_browser_shots']), steps[0]['ok'], self.browser.calls[-1]), (1, True, ('capture', True)))
        self.assertNotIn('data', result, 'a imagem nunca vai no texto do resultado')
        result, steps, ctx = self.run_tool('browser_clicar_ponto', dict(x=300, y=200, grelha=False), ctx)
        self.assertIn('Clicado em (300, 200)', result['resultado'])
        self.assertEqual(self.browser.calls[-2:], [('click', 300, 200, None, None), ('capture', False)], 'depois do clique vê-se outra vez a página')
        self.assertEqual(len(ctx['_browser_shots']), 2)
        result, _, _ = self.run_tool('browser_clicar_ponto', dict(x=10, y=10, x2=50, y2=60))
        self.assertIn('Arrastado de (10, 10) a (50, 60)', result['resultado'])
        result, steps, _ = self.run_tool('browser_clicar_ponto', dict(x=5000, y=1))
        self.assertIn('fora da captura', result['error'])
        self.assertFalse(steps[0]['ok'])
        result, steps, ctx = self.run_tool('browser_ver', {}, dict(_vision=False))
        self.assertIn('não lê imagens', result['error'])
        self.assertFalse(ctx.get('_browser_shots'), 'um modelo só de texto não gasta uma captura')

    def test_right_click_double_click_and_wheel(self):
        """0.7.34: pedido do user — «clique direito de rato e scroll»."""
        result, _, ctx = self.run_tool('browser_clicar_ponto', dict(x=300, y=200, botao='direito'))
        self.assertIn('Clique direito em (300, 200)', result['resultado'])
        self.assertEqual(self.browser.calls[-2], ('click', 300, 200, None, None, 'right', False))
        result, _, _ = self.run_tool('browser_clicar_ponto', dict(x=1, y=2, duplo=True))
        self.assertIn('Clicado duas vezes em (1, 2)', result['resultado'])
        self.assertEqual(self.browser.calls[-2], ('click', 1, 2, None, None, 'left', True))
        self.assertIn('Botão inválido', self.run_tool('browser_clicar_ponto', dict(x=1, y=2, botao='quarto'))[0]['error'])
        result, _, ctx = self.run_tool('browser_deslocar', dict(pixels=-300, x=450, y=320, horizontal=40))
        self.assertIn('Roda do rato em (450, 320): -300 píxeis', result['resultado'])
        self.assertEqual((self.browser.calls[-2:], len(ctx['_browser_shots'])), ([('wheel', 450, 320, -300, 40), ('capture', True)], 1), 'a roda num ponto mostra a página depois')
        self.assertIn('não lê imagens', self.run_tool('browser_deslocar', dict(pixels=100, x=1, y=1), dict(_vision=False))[0]['error'])
        self.run_tool('browser_deslocar', dict(pixels=500), dict(_vision=False))
        self.assertEqual(self.browser.calls[-1], ('scroll', '', 500, 'left', False), 'sem ponto continua a ser o deslocamento da página, que não precisa de visão')
        self.run_tool('browser_clicar', dict(ref='e3', botao='direito', duplo=True))
        self.assertEqual(self.browser.calls[-1], ('click', 'e3', 600, 'right', True))
        props = BROWSER_TOOLS['browser_clicar_ponto']['function']['parameters']['properties']
        self.assertEqual(props['botao']['enum'], ['esquerdo', 'direito', 'meio'])

    def test_console_typing_and_waiting(self):
        """0.7.35: o modelo lê a consola (erros, pedidos falhados), escreve texto pelo teclado e espera pela página."""
        result, _, _ = self.run_tool('browser_consola', {})
        self.assertEqual((result['total'], 'vazia' in result['nota']), (0, True))
        self.browser.log = [dict(tipo='log', texto='a carregar', origem='jogo.js:3'), dict(tipo='excecao', texto='TypeError: x is undefined', origem='jogo.js:40'),
                            dict(tipo='rede', texto='Failed to load resource: 404 — http://jogo.test/sprite.png', origem='')]
        result, _, _ = self.run_tool('browser_ler', {})
        self.assertIn('2 erro(s) na consola', result['erros_na_consola'], 'qualquer ação no browser avisa que há erros por ver')
        result, _, _ = self.run_tool('browser_consola', dict(so_erros=True, limpar=True))
        self.assertEqual([row['tipo'] for row in result['mensagens']], ['excecao', 'rede'])
        self.assertNotIn('erros_na_consola', result)
        self.assertEqual(self.browser.log, [], 'limpar esvazia a consola')
        self.assertNotIn('erros_na_consola', self.run_tool('browser_ler', {})[0])
        self.run_tool('browser_tecla', dict(texto='ola mundo', ref='e2'))
        self.assertEqual(self.browser.calls[-1], ('type', 'ola mundo', 'e2'))
        self.run_tool('browser_tecla', dict(texto='nome', tecla='Enter'))
        self.assertEqual(self.browser.calls[-2:], [('type', 'nome', ''), ('key', '', 600, 'left', False)], 'texto e depois a tecla')
        result, _, ctx = self.run_tool('browser_esperar', dict(segundos=0.2))
        self.assertEqual((len(ctx['_browser_shots']), '900×640' in result['resultado']), (1, True), 'com visão, esperar devolve a página como imagem')
        result, _, ctx = self.run_tool('browser_esperar', dict(segundos=0.2), dict(_vision=False))
        self.assertEqual((result['title'], ctx.get('_browser_shots')), ('Jogo', None), 'sem visão devolve a leitura')
        from embedded_browser import console_entry
        self.assertEqual(console_entry('Runtime.consoleAPICalled', dict(type='error', args=[dict(type='string', value='partiu'), dict(type='number', value=3)],
                                                                        stackTrace=dict(callFrames=[dict(url='http://x/js/jogo.js', lineNumber=9)]))),
                         dict(tipo='erro', texto='partiu 3', origem='jogo.js:10'))
        self.assertEqual(console_entry('Log.entryAdded', dict(entry=dict(level='error', source='network', text='Failed to load resource', url='http://x/a.png')))['tipo'], 'rede')
        self.assertIsNone(console_entry('Log.entryAdded', dict(entry=dict(level='info', source='other', text='nada'))))
        self.assertEqual(console_entry('Runtime.exceptionThrown', dict(exceptionDetails=dict(text='Uncaught', exception=dict(description='ReferenceError: y'), url='http://x/', lineNumber=0)))['texto'], 'ReferenceError: y')

    def test_seeing_a_project_image_and_the_final_review(self):
        """0.7.35: ver_imagem mostra ao modelo uma imagem da pasta; e, depois de alterar ficheiros, o modelo relê o que fez uma vez."""
        from PIL import Image
        cfg = self.config.load_config()
        project = Path(self.tmp.name).resolve() / 'jogo'
        project.mkdir()
        cfg['preferences']['agent'] = dict(enabled=True, scope='project', approval='auto', prove=False)
        cfg['projects'] = [dict(id='p1', name='Jogo', path=str(project))]
        cfg['active_project_id'] = 'p1'
        self.config.save_config(cfg)
        Image.new('RGBA', (16, 16), (255, 0, 0, 128)).save(project / 'sprite.png')
        Image.new('RGB', (4000, 2000), (0, 80, 160)).save(project / 'fundo.jpg')
        (project / 'notas.txt').write_text('ola', encoding='utf-8')
        import project_images
        small, big = project_images.load(project / 'sprite.png'), project_images.load(project / 'fundo.jpg')
        self.assertEqual((small['mime'], small['original'], small['width']), ('image/png', (16, 16), 192), 'sprite pequeno ampliado, com transparência')
        self.assertEqual((big['mime'], big['original'], big['width'], big['height']), ('image/jpeg', (4000, 2000), 1280, 640))
        self.assertIn('reduzida', project_images.describe(big, 'fundo.jpg'))
        with self.assertRaises(ValueError):
            project_images.load(project / 'notas.txt')
        seen = []

        def call(key, name, args):
            return dict(content='', tool_calls=[dict(id=key, name=name, arguments=args)], raw_message=dict(role='assistant', content=None, tool_calls=[dict(id=key, type='function', function=dict(name=name, arguments=json.dumps(args)))]))

        def adapter(provider, model, messages, tools, params):
            seen.append(list(messages))
            if len(seen) == 1:
                return call('v1', 'ver_imagem', dict(caminho='sprite.png'))
            if len(seen) == 2:
                return call('v2', 'ver_imagem', dict(caminho='../fora.png'))
            if len(seen) == 3:
                return call('w1', 'escrever_ficheiro', dict(caminho='jogo.js', conteudo='const sprite = "sprite.png";\n'))
            return dict(content='Feito.' if len(seen) == 4 else 'Revi o jogo.js: está certo.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter):
            result = self.app.chat('usa o sprite no jogo')
        self.assertTrue(result['ok'], result)

        def images(messages):
            return [m['content'][0]['text'] for m in messages if isinstance(m.get('content'), list) and any(p.get('type') == 'image_url' for p in m['content'])]
        self.assertEqual(images(seen[0]), [])
        self.assertEqual(images(seen[1]), ['Imagem do projecto: sprite.png (16×16 píxeis no ficheiro)'])
        self.assertEqual(len(images(seen[2])), 1, 'um caminho fora do projecto não mostra nada')
        self.assertTrue(any(m.get('role') == 'tool' and 'Erro em ver_imagem' in str(m.get('content')) for m in seen[2]))
        self.assertEqual(len(seen), 5, 'depois do «Feito.» há uma ronda de revisão, e só uma')
        import api_chat
        self.assertEqual(seen[4][-1], dict(role='user', content=api_chat.FINAL_REVIEW))
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        last = api._load_conversation(meta_dir)[-1]
        self.assertIn('revisão final', [s['title'] for s in last['steps']])
        self.assertNotIn('iVBOR', json.dumps(last), 'a imagem não fica na conversa guardada')
        # desligada nas definições, não há ronda extra
        self.assertTrue(self.app.set_agent_settings(dict(final_review=False))['ok'])
        self.assertFalse(self.config.load_config()['preferences']['agent']['final_review'])
        seen.clear()
        with patch('providers.get_chat_adapter', return_value=adapter):
            self.assertTrue(self.app.chat('outra vez')['ok'])
        self.assertEqual(len(seen), 4)

    def test_javascript_screen_sizes_and_frame_sequences(self):
        """0.7.36: o modelo pergunta à página (JavaScript), simula outros ecrãs e vê movimento numa folha de capturas."""
        result, steps, _ = self.run_tool('browser_executar_js', dict(codigo='jogo.pontos'))
        self.assertEqual((result['resultado'], self.browser.calls[-1], steps[0]['ok']), ('42', ('js', 'jogo.pontos'), True))
        result, steps, _ = self.run_tool('browser_executar_js', dict(codigo='partir()'))
        self.assertIn('ReferenceError', result['error'])
        cfg = self.config.load_config()
        cfg['providers'].append(dict(id='rig', name='Rig', kind='rig', gateway=True, rig_lan='192.168.7.7:8080', models=[]))
        self.config.save_config(cfg)
        import rig
        with patch.object(rig, 'find', return_value=dict(rig_lan='192.168.7.7:8080')):
            self.assertTrue(self.app._is_rig_admin('http://192.168.7.7:8080/admin'))
            self.assertTrue(self.app._is_rig_admin('http://192.168.7.7:8080/admin/amigos'))
            self.assertFalse(self.app._is_rig_admin('http://192.168.7.7:8080/chat'))
            self.assertFalse(self.app._is_rig_admin('http://jogo.test/admin'))
            with patch.object(self.browser, 'state', return_value=dict(url='http://192.168.7.7:8080/admin', title='Admin', tabs=[])):
                before = len(self.browser.calls)
                self.assertIn('administração da rig', self.run_tool('browser_executar_js', dict(codigo='document.cookie'))[0]['error'])
                self.assertEqual(len([c for c in self.browser.calls[before:] if c[0] == 'js']), 0, 'na página de administração da rig o código nem chega a correr')
        result, _, ctx = self.run_tool('browser_ecra', dict(tamanho='telemovel'))
        self.assertIn('390×844', result['resultado'])
        self.assertEqual((self.browser.calls[-2], len(ctx['_browser_shots'])), (('screen', 390, 844, True), 1))
        self.run_tool('browser_ecra', dict(largura=1024, altura=600))
        self.assertEqual(self.browser.calls[-2], ('screen', 1024, 600, False))
        result, _, _ = self.run_tool('browser_ecra', dict(tamanho='normal'))
        self.assertIn('tamanho do painel', result['resultado'])
        self.assertEqual(self.browser.calls[-2], ('screen', 0, 0, False))
        self.assertIn('desconhecido', self.run_tool('browser_ecra', dict(tamanho='relogio'))[0]['error'])
        result, _, ctx = self.run_tool('browser_ecra', dict(tamanho='tablet'), dict(_vision=False))
        self.assertEqual((result['title'], ctx.get('_browser_shots')), ('Jogo', None), 'sem visão devolve a leitura da página')
        result, _, ctx = self.run_tool('browser_sequencia', dict(capturas=5, intervalo=0.2))
        self.assertIn('5 capturas', result['resultado'])
        self.assertIn('0.0, 0.2, 0.4, 0.6, 0.8', result['resultado'])
        sheet = ctx['_browser_shots'][0]
        self.assertEqual((sheet['data'][:3], sheet['width'] > 1200, sheet['height'] > 600), (b'\xff\xd8\xff', True, True), 'três colunas, duas filas')
        self.assertIn('não lê imagens', self.run_tool('browser_sequencia', {}, dict(_vision=False))[0]['error'])

    def test_web_search_and_seeing_the_window_of_a_started_program(self):
        """0.7.37: pesquisa na web sem chave e sem browser; e ver a janela de um programa lançado com processo_iniciar."""
        import web_search
        page = ('<div><a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.pygame.org%2Fdocs%2F&amp;rut=x">Pygame <b>docs</b></a>'
                '<a class="result__snippet" href="x">A <b>documentação</b> oficial &amp; exemplos</a></div>'
                '<div><a class="result__a" href="https://duckduckgo.com/y.js?ad=1">Anúncio</a></div>'
                '<div><a class="result__a" href="https://exemplo.test/jogo">Outro</a></div>')
        self.assertEqual(web_search.parse(page), [dict(titulo='Pygame docs', excerto='A documentação oficial & exemplos', url='https://www.pygame.org/docs/'),
                                                  dict(titulo='Outro', excerto='', url='https://exemplo.test/jogo')])
        self.assertEqual(len(web_search.parse(page, 1)), 1)
        sent = []

        class Answer:
            status_code, text = 200, page

        def post(url, data=None, headers=None, timeout=None):
            sent.append((url, data))
            return Answer()
        steps = []
        with patch('requests.post', post):
            result = json.loads(self.app._dispatch_local_tool('pesquisar_web', dict(consulta='pygame docs', resultados=1), steps, dict(on=True), '', self.tmp.name))
        self.assertEqual((result['resultados'][0]['url'], steps[0]['ok'], sent[0][1]['q']), ('https://www.pygame.org/docs/', True, 'pygame docs'))
        Answer.status_code = 503

        class Empty:
            status_code, text = 200, '<html></html>'
        with patch('requests.post', post), patch('requests.get', lambda *a, **k: Empty()):   # 0.7.99: o segundo motor também sem nada
            self.assertIn('503', json.loads(self.app._dispatch_local_tool('pesquisar_web', dict(consulta='x'), steps, dict(on=True), '', self.tmp.name))['error'])
        self.assertIn('Falta a consulta', json.loads(self.app._dispatch_local_tool('pesquisar_web', {}, steps, dict(on=True), '', self.tmp.name))['error'])
        from tool_catalog import CODING_TOOLS, LOCAL_TOOLS
        self.assertIn('pesquisar_web', LOCAL_TOOLS)
        self.assertIn('ver_janela', CODING_TOOLS)
        kept, _hidden = slim_tools(list(LOCAL_TOOLS.values()), 'procura na internet como se faz', [])
        self.assertIn('pesquisar_web', [t['function']['name'] for t in kept])

        # ver_janela: só janelas da família dos processos lançados pela app
        from PIL import Image
        import window_view
        jobs = [dict(id='a1', pid=111, state='running'), dict(id='b2', pid=222, state='exited')]
        asked = []

        def family(pids):
            asked.append(list(pids))
            return {111: 'powershell.exe', 333: 'python.exe'}
        rows = [dict(hwnd=7, title='Jogo', pid=333, width=800, height=600), dict(hwnd=8, title='Consola de erros', pid=333, width=300, height=200)]
        ctx, steps = dict(on=True, _vision=True), []
        with patch('api_chat.list_commands', return_value=jobs), patch('api_chat.load_command', side_effect=lambda meta, key: next(j for j in jobs if j['id'] == key)), \
                patch.object(window_view, 'family', family), patch.object(window_view, 'windows', return_value=rows), \
                patch.object(window_view, 'grab', side_effect=lambda hwnd: Image.new('RGB', (800, 600) if hwnd == 7 else (300, 200), (10, 20, 30))):
            text = self.app._view_window({}, ctx, 'meta', steps)
            self.assertIn('janela «Jogo»', text)
            self.assertIn('«Consola de erros»', text)
            self.assertEqual((asked[-1], steps[-1]['ok'], ctx['_seen_images'][0][0]['original'], ctx['_seen_images'][0][1:]), ([111], True, (800, 600), ('janela «Jogo»', '')))
            self.assertEqual(browser_view.image_message(*ctx['_seen_images'][0])['content'][0]['text'], 'Imagem do projecto: janela «Jogo» (800×600 píxeis)')
            self.assertIn('janela «Consola de erros»', self.app._view_window(dict(id='a1', janela='erros'), ctx, 'meta', steps))
            self.assertIn('Nenhuma janela com esse título', self.app._view_window(dict(janela='menu'), ctx, 'meta', steps))
            self.assertIn('já não está a correr', self.app._view_window(dict(id='b2'), ctx, 'meta', steps))
            self.assertIn('não lê imagens', self.app._view_window({}, dict(on=True, _vision=False), 'meta', steps))
            self.assertIn('Modo agente desativado', self.app._view_window({}, dict(on=False), 'meta', steps))
        with patch('api_chat.list_commands', return_value=[]):
            self.assertIn('Não há nenhum processo teu a correr', self.app._view_window({}, ctx, 'meta', steps))
        with patch('api_chat.list_commands', return_value=jobs), patch.object(window_view, 'family', family), patch.object(window_view, 'windows', return_value=[]):
            self.assertIn('ainda não tem nenhuma janela', self.app._view_window({}, ctx, 'meta', steps))

    def test_zooming_borrowed_eyes_and_documents(self):
        """0.7.38: ampliar uma zona da captura; um modelo de visão descreve as imagens a um modelo só de texto; ler PDF e Word."""
        result, steps, ctx = self.run_tool('browser_ver', dict(x=100, y=50, largura=400, altura=200))
        self.assertEqual((self.browser.calls[-1], len(ctx['_browser_shots']), steps[0]['ok']), (('zone', (100, 50, 400, 200)), 1, True))
        self.assertIn('retângulo de (100, 50) com 400×200', result['resultado'])
        self.assertIn('3.2 vezes maior', result['resultado'])
        self.assertIn('indica x, y, largura e altura', self.run_tool('browser_ver', dict(largura=400))[0]['error'])
        self.assertIn('demasiado pequena', self.run_tool('browser_ver', dict(x=0, y=0, largura=5, altura=5))[0]['error'])
        self.assertEqual(self.run_tool('browser_ver', {})[2]['_browser_shots'][0]['width'], 900, 'sem zona continua a ser a página inteira')

        # olhos emprestados: sem visão e sem leitor recusa; com leitor as ferramentas de ver funcionam
        self.assertIn('não lê imagens', self.run_tool('browser_ver', {}, dict(_vision=False))[0]['error'])
        reader = dict(id='olhos', name='Olhos', accepts_images=True)
        result, _steps, ctx = self.run_tool('browser_ver', {}, dict(_vision=False, _reader=reader))
        self.assertEqual((len(ctx['_browser_shots']), 'error' in result), (1, False))
        asked = []

        def eyes(provider, model, messages, tools, params):
            asked.append((model['id'], messages, tools))
            return dict(content='Um botão vermelho «JOGAR» com o centro em (300, 200).')
        steps = []
        told = self.app._borrowed_look(eyes, dict(id='rig'), reader, browser_view.message(ctx['_browser_shots'][0]), steps)
        self.assertEqual((told['role'], sorted(told), steps[0]['ok'], asked[0][0], asked[0][2]), ('user', ['content', 'role'], True, 'olhos', []))
        self.assertIn('«JOGAR» com o centro em (300, 200)', told['content'])
        self.assertIn('Captura do browser integrado', told['content'])
        self.assertIn('Olhos', told['content'])
        self.assertEqual([part['type'] for part in asked[0][1][0]['content']], ['text', 'image_url'])

        def blind(provider, model, messages, tools, params):
            raise RuntimeError('sem placas livres')
        failed = self.app._borrowed_look(blind, dict(id='rig'), reader, browser_view.message(ctx['_browser_shots'][0]), steps)
        self.assertEqual((steps[-1]['ok'], 'sem placas livres' in failed['content'], 'Não assumas' in failed['content']), (False, True, True))

        # no ciclo da conversa: o modelo de texto recebe a descrição, nunca a imagem
        import config
        cfg = config.load_config()
        cfg['providers'][-1]['models'] = [dict(id='texto', name='Texto', type='chat', accepts_images=False), dict(id='olhos', name='Olhos', type='chat', accepts_images=True)]
        cfg['chat'] = dict(provider_id='router', model_id='texto')
        config.save_config(cfg)
        seen = []

        def adapter(provider, model, messages, tools, params):
            if model['id'] == 'olhos':
                return dict(content='Um botão vermelho «JOGAR».')
            seen.append(list(messages))
            if len(seen) == 1:
                raw = dict(role='assistant', content=None, tool_calls=[dict(id='v1', type='function', function=dict(name='browser_ver', arguments='{}'))])
                return dict(content='', tool_calls=[dict(id='v1', name='browser_ver', arguments={})], raw_message=raw)
            return dict(content='Vi o botão.', tool_calls=[])
        with patch('providers.get_chat_adapter', return_value=adapter):
            self.assertTrue(self.app.chat('abre o jogo no browser e diz o que vês na página')['ok'])
        self.assertEqual(len(seen), 2)
        self.assertFalse(any(isinstance(m.get('content'), list) for m in seen[1]), 'o modelo de texto nunca recebe a imagem')
        self.assertTrue(any(isinstance(m.get('content'), str) and 'Um botão vermelho «JOGAR».' in m['content'] for m in seen[1]))

        # documentos
        import zipfile
        import document_reader
        home = Path(self.tmp.name)
        word = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Regras do jogo</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>O jogador tem </w:t></w:r><w:r><w:t>três vidas.</w:t></w:r></w:p>'
                '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Nível</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Inimigos</w:t></w:r></w:p></w:tc></w:tr>'
                '<w:tr><w:tc><w:p><w:r><w:t>1</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>5</w:t></w:r></w:p></w:tc></w:tr></w:tbl>' +
                ''.join('<w:p><w:r><w:t>Parágrafo %d %s</w:t></w:r></w:p>' % (n, 'x' * 400) for n in range(80)) + '</w:body></w:document>')
        with zipfile.ZipFile(home / 'regras.docx', 'w') as archive:
            archive.writestr('word/document.xml', word)
        doc = document_reader.read(home / 'regras.docx')
        self.assertTrue(doc['texto'].startswith('--- parte 1 ---\n# Regras do jogo\nO jogador tem três vidas.\nNível | Inimigos\n1 | 5'), doc['texto'][:120])
        self.assertEqual((doc['tipo'], doc['de'], doc['seguinte'] is not None and doc['seguinte'] > 2, doc['paginas'] > doc['ate']), ('Word', 1, True, True))
        last = document_reader.read(home / 'regras.docx', doc['paginas'])
        self.assertEqual((last['seguinte'], 'Parágrafo 79' in last['texto']), (None, True))

        def pdf(pages):
            objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [%s] /Count %d >>' % (' '.join('%d 0 R' % (4 + 2 * n) for n in range(len(pages))), len(pages)),
                       '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
            for n, text in enumerate(pages):
                stream = 'BT /F1 12 Tf 50 700 Td (%s) Tj ET' % text if text else ''
                objects += ['<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>' % (5 + 2 * n),
                            '<< /Length %d >>\nstream\n%s\nendstream' % (len(stream), stream)]
            out, offsets = b'%PDF-1.4\n', []
            for n, body in enumerate(objects):
                offsets.append(len(out))
                out += ('%d 0 obj\n%s\nendobj\n' % (n + 1, body)).encode('latin-1')
            xref = len(out)
            out += ('xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)).encode() + b''.join(b'%010d 00000 n \n' % o for o in offsets)
            return out + ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, xref)).encode()
        (home / 'manual.pdf').write_bytes(pdf(['Manual do jogo', '', 'Carrega em ESPACO para saltar']))
        doc = document_reader.read(home / 'manual.pdf')
        self.assertEqual((doc['tipo'], doc['paginas'], doc['vazias'], doc['seguinte']), ('PDF', 3, 1, None))
        self.assertIn('--- página 1 ---\nManual do jogo', doc['texto'])
        self.assertIn('--- página 3 ---\nCarrega em ESPACO para saltar', doc['texto'])
        (home / 'vazio.pdf').write_bytes(pdf(['']))
        for name, page, problem in (('vazio.pdf', 1, 'digitalizado'), ('manual.pdf', 9, 'Página 9 não existe'), ('regras.txt', 1, 'Só leio PDF e Word')):
            (home / 'regras.txt').write_text('x', encoding='utf-8')
            with self.assertRaises(ValueError) as caught:
                document_reader.read(home / name, page)
            self.assertIn(problem, str(caught.exception))
        (home / 'falso.docx').write_text('isto não é um zip', encoding='utf-8')
        ctx, steps = dict(on=True, base=str(home), roots=[str(home)]), []
        with patch('api_code._resolve_in_scope', side_effect=lambda path, _ctx: (str(home / path), None)), patch('api_code._rel', side_effect=lambda target, _ctx: Path(target).name):
            text = self.app._agent_read_document('manual.pdf', 3, ctx, steps)
            self.assertTrue(text.startswith('Texto de manual.pdf (PDF, páginas 3 a 3 de 3):'), text[:80])
            self.assertIn('[Fim do documento.]', text)
            self.assertNotIn('não têm texto', text)
            self.assertIn('[Destas, 1 páginas não têm texto', self.app._agent_read_document('manual.pdf', 1, ctx, steps))
            self.assertIn('[Continua: chama ler_documento com pagina=', self.app._agent_read_document('regras.docx', 1, ctx, steps))
            self.assertIn('não é um documento Word', self.app._agent_read_document('falso.docx', 1, ctx, steps))
        self.assertEqual([step['ok'] for step in steps], [True, True, True, False])
        from agent_runtime import CHILD_TOOLS, READ_TOOLS
        from tool_catalog import _AGENT_TOOLS
        self.assertIn('ler_documento', _AGENT_TOOLS)
        self.assertIn('ler_documento', READ_TOOLS & CHILD_TOOLS)

    def test_writing_to_the_model_while_it_works(self):
        """0.7.39: uma mensagem escrita com o pedido a decorrer entra entre rondas, sem parar o modelo."""
        self.assertIn('já não está a trabalhar', self.app.chat_interject('olá')['error'])
        self.assertIn('Escreve a mensagem', self.app.chat_interject('   ')['error'])
        seen, answers = [], []

        def tool_round(name='browser_ver'):
            raw = dict(role='assistant', content=None, tool_calls=[dict(id='c%d' % len(seen), type='function', function=dict(name=name, arguments='{}'))])
            return dict(content='', tool_calls=[dict(id='c%d' % len(seen), name=name, arguments={})], raw_message=raw)

        def adapter(provider, model, messages, tools, params):
            seen.append(list(messages))
            if len(seen) == 1:   # o utilizador escreve enquanto a primeira ronda decorre
                answers.append(self.app.chat_interject('afinal o botão é azul, não vermelho'))
                return tool_round()
            if len(seen) == 2:   # e outra vez quando o modelo já ia dar o trabalho por acabado
                answers.append(self.app.chat_interject('e muda também o título'))
                return dict(content='Botão azul feito.', tool_calls=[])
            return dict(content='Título mudado.', tool_calls=[])
        with patch('providers.get_chat_adapter', return_value=adapter):
            result = self.app.chat('abre o jogo no browser e põe o botão vermelho')
        self.assertTrue(result['ok'])
        self.assertNotIn('unread', result)
        self.assertEqual((len(seen), [a['ok'] for a in answers], answers[0]['queued']), (3, [True, True], 1))

        def users(messages):
            return [m['content'] for m in messages if m.get('role') == 'user' and isinstance(m.get('content'), str)]
        self.assertFalse(any('botão é azul' in text for text in users(seen[0])))
        self.assertTrue(any('escrita enquanto trabalhavas' in text and text.endswith('afinal o botão é azul, não vermelho') for text in users(seen[1])))
        self.assertTrue(any(text.endswith('e muda também o título') for text in users(seen[2])), 'o pedido não acaba com uma mensagem por ler')
        self.assertEqual(seen[2][-2].get('content'), 'Botão azul feito.', 'a resposta que ia fechar o pedido fica antes da mensagem nova')
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        last = api._load_conversation(meta_dir)[-1]
        self.assertIn('> 💬 **Mensagem tua a meio do trabalho:** afinal o botão é azul, não vermelho', last['text'])
        self.assertTrue(last['text'].rstrip().endswith('Título mudado.'))
        self.assertEqual([s['body'] for s in last['steps'] if s['title'] == 'mensagem a meio'], ['afinal o botão é azul, não vermelho', 'e muda também o título'])
        self.assertIn('já não está a trabalhar', self.app.chat_interject('tarde demais')['error'])

        # pedido parado antes de o modelo ler: a mensagem volta para a caixa em vez de se perder
        def stopped(provider, model, messages, tools, params):
            for index in range(7):
                answers.append(self.app.chat_interject('nota %d' % index))
            self.app.cancel_chat()
            return dict(content='', tool_calls=[], cancelled=True)
        with patch('providers.get_chat_adapter', return_value=stopped):
            result = self.app.chat('faz outra coisa no browser')
        self.assertEqual(result.get('unread'), ['nota %d' % index for index in range(5)])
        self.assertIn('à espera de serem lidas', answers[-1]['error'])
        self.assertEqual(len(self.app._interjections), 0)

    def test_tabs_for_the_agent_and_for_the_panel(self):
        result, _, _ = self.run_tool('browser_abas', dict(acao='listar'))
        self.assertEqual((result['aba_atual'], len(result['abas'])), ('1', 1))
        result, _, _ = self.run_tool('browser_abas', dict(acao='nova', url='docs.test/guia'))
        self.assertEqual((result['aba_atual'], result['abas'][1]['url']), ('2', 'https://docs.test/guia'))
        result, _, _ = self.run_tool('browser_abas', dict(acao='mudar', aba='1'))
        self.assertEqual([row['atual'] for row in result['abas']], [True, False])
        self.assertIn('Aba desconhecida', self.run_tool('browser_abas', dict(acao='mudar', aba='9'))[0]['error'])
        self.assertIn('inválida', self.run_tool('browser_abas', dict(acao='explodir'))[0]['error'])
        self.assertIn('válido', self.run_tool('browser_abas', dict(acao='nova', url='file:///c:/segredo'))[0]['error'])
        result, _, _ = self.run_tool('browser_abas', dict(acao='fechar', aba='2'))
        self.assertEqual(len(result['abas']), 1)
        # a mesma coisa pela ponte da interface
        state = self.app.browser_tab('new', 'localhost:8000')
        self.assertEqual([(t['url'], t['active']) for t in state['tabs']][-1], ('http://localhost:8000', True))
        self.assertTrue(self.app.browser_tab('select', '1')['tabs'][0]['active'])
        self.assertEqual(len(self.app.browser_tab('close', '2')['tabs']), 1)
        self.assertFalse(self.app.browser_tab('select', '77')['ok'])
        self.assertFalse(self.app.browser_tab('apagar', '1')['ok'])
        self.assertFalse(self.app.browser_tab('new', 'javascript:alert(1)')['ok'])

    def test_the_capture_reaches_the_model_as_an_image_and_stays_out_of_the_saved_conversation(self):
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append(list(messages))  # fotografia: a lista é alterada nas rondas seguintes
            if len(seen) <= 4:
                name = 'browser_ver' if len(seen) == 1 else 'browser_clicar_ponto'
                call = dict(id='b%d' % len(seen), name=name, arguments=dict(x=100 * len(seen), y=50) if len(seen) > 1 else {})
                raw = dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name=name, arguments='{}'))])
                return dict(content='', tool_calls=[call], raw_message=raw)
            return dict(content='Cliquei no botão.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter):
            self.assertTrue(self.app.chat('abre o jogo no browser e clica no botão do canvas')['ok'])

        def images(messages):
            return sum(1 for m in messages if isinstance(m.get('content'), list) and any(p.get('type') == 'image_url' for p in m['content']))
        self.assertEqual([images(m) for m in seen], [0, 1, 2, 2, 2], 'no máximo duas capturas à vista do modelo')
        self.assertTrue(any(m.get('content') == browser_view.OLD for m in seen[-1]))
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        last = api._load_conversation(meta_dir)[-1]
        self.assertEqual((last['text'], last['media']), ('Cliquei no botão.', []), 'as capturas não vão para a galeria nem para a conversa guardada')
        self.assertEqual([s['title'] for s in last['steps'] if s['kind'] == 'browser'], ['browser_ver'] + ['browser_clicar_ponto'] * 3)
        self.assertNotIn('/9j/', json.dumps(last))


if __name__ == '__main__':
    unittest.main()
