"""A secção «A minha rig»: provedor à parte, que se liga e desliga, com esforço de raciocínio e voz."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import rig


class Reply:
    def __init__(self, status=200, data=None):
        self.status_code, self.data = status, data

    def json(self):
        if self.data is None:
            raise ValueError('sem JSON')
        return self.data


PROPS = dict(model_alias='qwen3.8-27b', default_generation_settings=dict(n_ctx=32768))


class RigModuleTests(unittest.TestCase):
    def test_perf_summary_converts_server_timings(self):
        import chat_messages
        # Dados reais da rig (2.ª corrida: cache a funcionar): prompt 53 = 49 da cache + 4 processados.
        perf = chat_messages.perf_summary(dict(prompt_n=4, predicted_n=8, prompt_ms=960.0, predicted_ms=200.0, cache_n=49, draft_n=5, draft_n_accepted=5))
        self.assertEqual(perf['eval_tps'], 40.0)                 # 8 tokens / 0,2 s
        self.assertEqual(perf['cache_hit'], round(49 / 53, 3))   # 49 de 53 vieram da cache
        self.assertEqual(perf['mtp_accept'], 1.0)                # 5 de 5 aceites
        self.assertEqual(chat_messages.perf_summary({}), {}, 'sem dados não inventa nada')
        self.assertEqual(chat_messages.perf_summary(dict(predicted_n=100, predicted_ms=2000)), {'prompt_n': 0, 'predicted_n': 100, 'eval_tps': 50.0}, 'só geração, sem cache nem MTP')

    def test_address_accepts_the_v1_suffix_and_refuses_anything_odd(self):
        self.assertEqual(rig.origin(' http://192.168.0.10:8081/v1/ '), 'http://192.168.0.10:8081')
        self.assertEqual(rig.origin('https://ia.exemplo.pt'), 'https://ia.exemplo.pt')
        self.assertEqual((rig.origin(''), rig.origin(None)), ('', ''))
        for bad in ('192.168.0.10:8081', 'http://u:p@rig:1', 'http://rig:1/outra', 'http://rig:1?x=1', 'ftp://rig'):
            with self.assertRaises(rig.RigError, msg=bad):
                rig.origin(bad)
        self.assertEqual(rig.whisper_address('http://192.168.0.10:8081'), 'http://192.168.0.10:8089')
        self.assertEqual(rig.whisper_address('https://rig.exemplo.pt', gateway=True), 'https://rig.exemplo.pt', 'pelo porteiro a voz usa a mesma porta')

    def test_probe_reads_model_and_context_and_explains_failures(self):
        import requests
        calls = []

        def get(url, **kwargs):
            calls.append((url, kwargs['headers']))
            return replies.pop(0)
        replies = [Reply(data=PROPS), Reply(401), Reply(503), Reply(500), Reply(200), Reply(data=dict(model_alias=''))]
        with patch.object(requests, 'get', side_effect=get):
            self.assertEqual(rig.probe('http://rig:8081', 'segredo'), dict(model='qwen3.8-27b', context=32768))
            for expected in ('recusou a chave', 'a carregar', 'erro 500', 'formato', 'que modelo'):
                with self.assertRaises(rig.RigError) as raised:
                    rig.probe('http://rig:8081')
                self.assertIn(expected, str(raised.exception))
        self.assertEqual(calls[0], ('http://rig:8081/props', {'Authorization': 'Bearer segredo'}))
        self.assertEqual(calls[1][1], {}, 'sem chave não se manda cabeçalho')
        with patch.object(requests, 'get', side_effect=requests.ConnectionError('fora')):
            with self.assertRaises(rig.RigError) as raised:
                rig.probe('http://rig:8081')
        self.assertIn('não respondeu', str(raised.exception))

    def test_every_model_on_the_rig_is_listed_with_its_own_server(self):
        import requests
        from providers import multi
        served = {'http://192.168.0.10:8081/props': dict(model_alias='qwen3.8-27b', default_generation_settings=dict(n_ctx=32768)),
                  'http://192.168.0.10:8082/props': dict(model_alias='qwen3.8-27b-uncensored', default_generation_settings=dict(n_ctx=16384)),
                  'http://192.168.0.10:8084/props': dict(model_alias='qwen3.8-27b', default_generation_settings=dict(n_ctx=8192))}

        def get(url, **kwargs):
            if url not in served:
                raise requests.ConnectionError('porta fechada')
            return Reply(data=served[url])
        with patch.object(requests, 'get', side_effect=get):
            found = rig.probe_all('http://192.168.0.10:8081', 'segredo')
        self.assertEqual(found, [dict(model='qwen3.8-27b', context=32768, base='http://192.168.0.10:8081'),
                                 dict(model='qwen3.8-27b-uncensored', context=16384, base='http://192.168.0.10:8082')], 'pela ordem das portas, sem repetir nomes')
        with patch.object(requests, 'get', side_effect=requests.ConnectionError('fora')):
            with self.assertRaises(rig.RigError):
                rig.probe_all('http://192.168.0.10:8081')  # a porta indicada tem de responder

        # Porteiro: uma porta única responde por todos os modelos (é assim que se entra de fora, por HTTPS)
        asked = []

        def gate(url, **kwargs):
            asked.append((url, kwargs['headers']))
            return Reply(data=listing) if url.endswith('/v1/models') else Reply(404)
        listing = dict(object='list', porteiro=1, papel='amigo', whisper=True, data=[dict(id='qwen3.8-27b', context=32768), dict(id='outro'), dict(id='')])
        with patch.object(requests, 'get', side_effect=gate):
            found = rig.probe_all('https://rig.exemplo.pt', 'chave-amigo')
            self.assertEqual(found, [dict(model='qwen3.8-27b', context=32768, base='https://rig.exemplo.pt', gateway=True),
                                     dict(model='outro', context=0, base='https://rig.exemplo.pt', gateway=True)])
            self.assertEqual(asked, [('https://rig.exemplo.pt/v1/models', {'Authorization': 'Bearer chave-amigo'})], 'não se anda à procura de portas')
            listing = dict(object='list', porteiro=1, data=[])
            with self.assertRaises(rig.RigError) as raised:
                rig.probe_all('https://rig.exemplo.pt', 'chave-amigo')
            self.assertIn('nenhum modelo', str(raised.exception))
            with patch.object(requests, 'get', return_value=Reply(401)), self.assertRaises(rig.RigError) as raised:
                rig.probe_all('https://rig.exemplo.pt', 'errada')
            self.assertIn('recusou a chave', str(raised.exception))
            listing = dict(object='list', data=[dict(id='qwen3.8-27b')])  # um servidor llama.cpp também tem /v1/models: não é porteiro
            self.assertIsNone(rig.gateway('http://192.168.0.10:8081', ''))

        mine = dict(rig=True, kind='openai-compatible', base_url='http://192.168.0.10:8081/v1', api_key='segredo')
        second = dict(id='qwen3.8-27b-uncensored', base_url='http://192.168.0.10:8082/v1')
        self.assertEqual(rig.routed(mine, second)['base_url'], 'http://192.168.0.10:8082/v1')
        self.assertIs(rig.routed(mine, dict(id='x')), mine)
        self.assertEqual(rig.routed(dict(kind='openrouter', base_url='a'), second)['base_url'], 'a', 'só a rig tem um servidor por modelo')
        urls = []

        def post(method, url, **kwargs):
            urls.append(url)
            return Reply(data={'choices': [{'message': {'content': 'ok'}, 'finish_reason': 'stop'}]})

        class Context(Reply):
            ok = True
            headers = {'Content-Type': 'application/json'}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

        def request(method, url, **kwargs):
            urls.append(url)
            return Context(data={'choices': [{'message': {'content': 'ok'}, 'finish_reason': 'stop'}]})
        with patch.object(multi.requests, 'request', side_effect=request):
            multi.compatible(mine, second, [dict(role='user', content='olá')])
            multi.compatible(mine, dict(id='qwen3.8-27b'), [dict(role='user', content='olá')])
        self.assertEqual(urls, ['http://192.168.0.10:8082/v1/chat/completions', 'http://192.168.0.10:8081/v1/chat/completions'])

    def test_reasoning_follows_the_chosen_effort_only_on_the_rig(self):
        mine = dict(rig=True, effort='pesado')
        self.assertEqual(rig.reasoning(mine), {'reasoning_effort': 'high'})
        self.assertEqual(rig.reasoning(dict(rig=True, effort='moderado')), {'reasoning_effort': 'medium'})
        self.assertEqual(rig.reasoning(dict(rig=True)), {'reasoning_effort': 'low'}, 'sem escolha é o leve')
        self.assertEqual(rig.reasoning(mine, voice=True), {'reasoning_effort': 'none'}, 'na conversa por voz não se raciocina')
        self.assertEqual(rig.reasoning(dict(kind='openrouter')), {}, 'os outros provedores ficam como estavam')


class RigBridgeTests(unittest.TestCase):
    def setUp(self):
        import api
        import config
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        (home / 'settings').mkdir()
        self.patches = [patch('config.config_dir', return_value=home / 'settings'), patch('config.application_root', return_value=home / 'app')]
        for item in self.patches:
            item.start()
        cfg = config.default_config()
        cfg['providers'].append(dict(id='router', name='OpenRouter', kind='openrouter', api_key='sk-nuvem', models=[dict(id='deepseek', name='DeepSeek', type='chat')]))
        cfg['chat'] = dict(provider_id='router', model_id='deepseek')
        config.save_config(cfg)
        self.config = config
        self.app = api.Api()

    def tearDown(self):
        self.app._lsp.close()
        self.app._mcp.close()
        self.app._folder_tools.close()
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def test_without_a_chat_model_nothing_is_chosen_for_the_user(self):
        import requests
        with patch.object(requests, 'get', side_effect=lambda url, **kwargs: Reply(data=PROPS)):
            self.assertTrue(self.app.set_rig(dict(enabled=True, address='http://192.168.0.10:8081'))['rig']['enabled'])
        cfg = self.config.load_config()
        rig.find(cfg)['previous'] = {}  # quem só usava a rig para conversar não tem modelo online para onde voltar
        self.config.save_config(cfg)
        state = self.app.set_rig(dict(enabled=False))
        self.assertEqual((state['rig']['enabled'], state['selections']['chat']), (False, {}))

        with patch.object(requests, 'get', side_effect=AssertionError('a app não se liga à rig por iniciativa própria')), \
                patch('providers.get_chat_adapter', side_effect=AssertionError('nem escolhe um modelo de conversa pelo utilizador')):
            answer = self.app.chat('gera um áudio com o riso do Pai Natal')
        self.assertFalse(answer['ok'])
        self.assertIn('«💬 Conversa»', answer['error'])
        self.assertIn('«Provedor local»', answer['error'], 'com a rig configurada, lembra-se o caminho para ela')
        state = self.app.get_state()
        self.assertEqual((state['rig']['enabled'], state['selections']['chat']), (False, {}), 'nada foi escolhido pela app')

    def test_a_rig_model_that_cannot_see_does_not_get_the_generated_images(self):
        """Visto a 24/11/2026: depois de gerar uma imagem, o pedido seguinte à rig levou-a em base64 e o servidor, sem leitura de
        imagens, contou-a como 110 mil tokens de texto («exceeds the available context size»)."""
        import base64
        import requests

        import chat_messages
        import providers
        self.assertFalse(chat_messages._accepts_images(dict(), dict(id='x', accepts_images=False)))
        self.assertTrue(chat_messages._accepts_images(dict(), dict(id='x', accepts_images=True)))
        blind = dict(PROPS, modalities=dict(vision=False, audio=False))
        with patch.object(requests, 'get', side_effect=lambda url, **kwargs: Reply(data=blind) if url.endswith(':8081/props') else Reply(404)):
            self.assertEqual(rig.probe('http://192.168.0.10:8081'), dict(model='qwen3.8-27b', context=32768, vision=False))
            self.assertTrue(self.app.set_rig(dict(enabled=True, address='http://192.168.0.10:8081'))['rig']['enabled'])
        stored = rig.find(self.config.load_config())
        self.assertIs(stored['models'][0]['accepts_images'], False)
        listing = dict(object='list', porteiro=1, data=[dict(id='a', context=1, vision=True), dict(id='b', context=1, vision=False), dict(id='c', context=1)])
        with patch.object(requests, 'get', return_value=Reply(data=listing)):
            self.assertEqual([m.get('vision') for m in rig.gateway('https://rig.exemplo.pt', 'k')], [True, False, None], 'sem dizer, não se sabe')

        picture = Path(self.tmp.name) / 'gerada.png'
        picture.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='))
        seen = []

        def adapter(provider, model, messages, tools=None, params=None):
            has_image = any(isinstance(m.get('content'), list) and any(p.get('type') == 'image_url' for p in m['content']) for m in messages)
            seen.append(has_image)
            if has_image:
                raise providers.ProviderError('Erro HTTP 400: {"error":{"code":400,"message":"request (110388 tokens) exceeds the available context size (65536 tokens), try increasing it","type":"exceed_context_size_error"}}')
            return {'content': 'Vi a nota da imagem.', 'tool_calls': []}

        def talk(text):
            with patch('providers.get_chat_adapter', return_value=adapter), patch.object(chat_messages, '_media_list', side_effect=lambda m: [dict(type='image', path=str(picture))] if m.get('role') == 'assistant' and m.get('media') else []):
                return self.app.chat(text)
        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: {'content': 'Aqui está o logótipo.', 'tool_calls': []}):
            self.assertTrue(self.app.chat('faz um logótipo')['ok'])
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        conv = api._load_conversation(meta_dir)
        conv[-1]['media'] = [dict(path=str(picture), type='image')]
        api._save_conversation(conv, meta_dir)

        self.assertTrue(talk('gostas?')['ok'])
        self.assertEqual(seen, [False], 'o modelo da rig não lê imagens: nem se tenta')

        # servidor que não disse se lê imagens: tenta-se, o contexto rebenta por causa delas, repete-se sem elas
        cfg = self.config.load_config()
        rig.find(cfg)['models'][0].pop('accepts_images')
        self.config.save_config(cfg)
        seen.clear()
        answer = talk('e agora?')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(seen, [True, False])

    def test_voice_turn_leaves_out_the_code_context_to_answer_fast(self):
        """Visto a 24/11/2026: na conversa por voz o agente demorava uma eternidade — o código do projeto ia no prompt a
        cada pergunta e obrigava a rig a reprocessar tudo. No modo voz esse bloco não é enviado."""
        seen = []

        def adapter(provider, model, messages, tools=None, params=None):
            seen.append('\n'.join(m.get('content') for m in messages if isinstance(m.get('content'), str)))
            return {'content': 'Olá.', 'tool_calls': []}

        def fake_attach(ctx, meta, query, refresh=False):
            ctx['_continuity'] = ''
            ctx['_code_context'] = 'MARCA_CONTEXTO_DE_CODIGO'
            return refresh

        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_attach_project_context', side_effect=fake_attach):
            self.app._voice_reply = True
            self.assertTrue(self.app.chat('que horas são')['ok'])
            self.assertNotIn('MARCA_CONTEXTO_DE_CODIGO', seen[-1], 'por voz, o código do projeto não vai no prompt')
            self.app._voice_reply = False
            self.assertTrue(self.app.chat('e agora')['ok'])
            self.assertIn('MARCA_CONTEXTO_DE_CODIGO', seen[-1], 'em texto, continua a ir')
        self.app._voice_reply = False

    def test_the_code_model_is_chosen_apart_and_the_chat_model_hands_the_work_over(self):
        """Pedido do user (24/11/2026): um campo «Código» à parte do da conversa; quem conversa interpreta e passa o trabalho."""
        import api_helpers
        cfg = self.config.load_config()
        cfg['providers'][-1]['models'] += [dict(id='coder', name='Coder', type='chat', categories=['code']), dict(id='flux', name='Flux', type='image')]
        self.config.save_config(cfg)
        self.assertEqual(self.app.get_state()['selections']['code'], {}, 'nada é escolhido pela app')
        self.assertFalse(self.app.set_model('code', 'router', 'flux')['ok'], 'um modelo de imagem não serve para código')
        calls = []

        def adapter(provider, model, messages, tools=None, params=None):
            names = [t['function']['name'] for t in tools or []]
            calls.append((model['id'], 'usar_modelo_codigo' in names))
            if model['id'] == 'deepseek' and 'usar_modelo_codigo' in names:
                call = dict(id='c1', name='usar_modelo_codigo', arguments=dict(tarefa='Cria uma calculadora em Python.'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id='c1', type='function', function=dict(name='usar_modelo_codigo', arguments='{}'))], _native='resto')
                return dict(content='', tool_calls=[call], raw_message=raw)
            if model['id'] == 'coder':
                self.assertFalse(any('_native' in m for m in messages))
                self.assertIn('Cria uma calculadora', messages[-1]['content'])
            return dict(content='Feito por ' + model['id'] + '.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter):
            self.assertTrue(self.app.chat('olá')['ok'])
            self.assertEqual(calls, [('deepseek', False)], 'sem modelo de código escolhido, programa o da conversa')
            self.assertEqual(self.app.set_model('code', 'router', 'deepseek')['selections']['code'], dict(provider_id='router', model_id='deepseek'))
            calls.clear()
            self.assertTrue(self.app.chat('olá outra vez')['ok'])
            self.assertEqual(calls, [('deepseek', False)], 'o mesmo modelo nos dois campos: não há a quem passar')
            self.assertTrue(self.app.set_model('code', 'router', 'coder')['ok'])
            calls.clear()
            self.assertTrue(self.app.chat('usa o teu modelo de código e faz uma calculadora')['ok'])
        self.assertEqual(calls, [('deepseek', True), ('coder', False)], 'o da conversa interpreta, o de código faz — e já não pode passar a outro')
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        import api
        last = api._load_conversation(meta_dir)[-1]
        self.assertEqual((last['text'], last['model']), ('Feito por coder.', dict(provider_id='router', model_id='coder')))
        self.assertEqual([step['title'] for step in last['steps']], ['usar_modelo_codigo'])
        self.assertEqual(self.app.set_model('chat', 'router', 'coder')['selections']['chat']['model_id'], 'coder')

        # «Provedor local»: os modelos online deixam de contar, mesmo que estejam escolhidos
        cfg = self.config.load_config()
        cfg['image'] = dict(provider_id='router', model_id='flux')
        self.assertEqual(api_helpers._resolve_model(cfg, 'image')[1]['id'], 'flux')
        self.assertEqual(api_helpers._resolve_model(cfg, 'code')[1]['id'], 'coder')
        cfg['providers'].append(dict(id='a-minha-rig', rig=True, enabled=True, kind='openai-compatible', models=[dict(id='qwen', type='chat', categories=['code'])]))
        self.assertEqual((api_helpers._resolve_model(cfg, 'image'), api_helpers._resolve_model(cfg, 'code')), ((None, None), (None, None)))
        # em modo local há um só modelo: mesmo com «Código» preenchido com um modelo da rig, não há passagem de trabalho
        # (a rig carrega um modelo de cada vez; trocar a meio de um pedido custava minutos) — decisão do user, 30/11/2026
        cfg['code'] = dict(provider_id='a-minha-rig', model_id='qwen')
        self.assertEqual(api_helpers._resolve_model(cfg, 'code'), (None, None))
        cfg['chat'] = dict(provider_id='a-minha-rig', model_id='qwen')
        self.assertEqual(api_helpers._resolve_model(cfg, 'chat')[1]['id'], 'qwen', 'o modelo escolhido é o que faz tudo')
        with self.assertRaises(Exception) as raised:
            self.app._run_configured(cfg, 'image', 'um gato', meta_dir, meta_dir)
        self.assertIn('Provedor local', str(raised.exception))

    def test_old_tool_results_are_cut_before_the_request_overflows_the_window(self):
        """Visto a 24/11/2026: um agente despejou um executável descompilado na conversa e o pedido morreu com
        «request (66514 tokens) exceeds the available context size (65536 tokens)»."""
        import chat_messages
        import providers
        note = chat_messages.TRIM_NOTE
        big = [dict(role='system', content='s'), dict(role='user', content='descompila')]
        for index in range(4):
            big += [dict(role='assistant', content=None, tool_calls=[dict(id=str(index))]), dict(role='tool', tool_call_id=str(index), content=str(index) * 30000)]
        untouched = [dict(m) for m in big]
        self.assertEqual(chat_messages._fit_context(big, 0), 0, 'sem janela conhecida não se corta nada')
        self.assertEqual(chat_messages._fit_context(big, 200000), 0, 'longe do limite não se corta nada')
        self.assertEqual(big, untouched)
        self.assertEqual(chat_messages._fit_context(big, 30000), 2)
        results = [m['content'] for m in big if m['role'] == 'tool']
        self.assertEqual([r.endswith(note) for r in results], [True, True, False, False], 'primeiro os mais antigos; os dois últimos ficam inteiros')
        self.assertTrue(results[0].startswith('0' * 300 + chr(10)))
        self.assertLessEqual(chat_messages._context_tokens(big), 24000)
        self.assertEqual(chat_messages._fit_context(big, 9000), 2, 'em último caso também os recentes, com mais texto guardado')
        self.assertEqual(chat_messages._fit_context(big, 9000), 0, 'o que já foi cortado não se corta outra vez')
        system = chat_messages._build_model_messages([dict(role='user', text='olá')], None, [dict(type='function', function=dict(name='x', description='', parameters={}))])[0]['content']
        self.assertIn('JANELA DE CONTEXTO', system, 'as regras de trabalho vão sozinhas quando há ferramentas')
        self.assertNotIn('JANELA DE CONTEXTO', chat_messages._build_model_messages([dict(role='user', text='olá')], None, [])[0]['content'])

        def run(window):
            cfg = self.config.load_config()
            cfg['providers'][-1]['models'][0]['defaults'] = dict(context_window=window) if window else {}
            self.config.save_config(cfg)
            seen = []

            def adapter(provider, model, messages, tools=None, params=None):
                results = [m['content'] for m in messages if m.get('role') == 'tool']
                seen.append([r.endswith(note) for r in results])
                if not window and len(results) == 3 and not any(seen[-1]):
                    raise providers.ProviderError('Erro HTTP 400: {"error":{"code":400,"message":"request (66514 tokens) exceeds the available context size (40000 tokens), try increasing it","type":"exceed_context_size_error"}}')
                if len(results) < 3:
                    call = dict(id='c%d' % len(results), name='ler_ficheiro', arguments=dict(caminho='parte%d.txt' % len(results)))
                    return dict(content='', tool_calls=[call], raw_message=dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
                return dict(content='Analisado.', tool_calls=[])
            with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: tc['id'][-1] * 30000):
                answer = self.app.chat('descompila o programa')
            self.assertTrue(answer['ok'], answer)
            import api
            meta_dir, _ = self.config.resolve_context(self.config.load_config())
            return seen, [step['title'] for step in api._load_conversation(meta_dir)[-1]['steps']]

        seen, steps = run(38000)
        self.assertEqual(seen[-1], [True, False, False], 'com a janela do modelo conhecida, corta-se antes de pedir')
        self.assertIn('janela de contexto', steps)
        seen, steps = run(0)
        # Sem a janela conhecida, o servidor recusa e corta-se e repete-se UMA vez. Quantos
        # resultados são aparados depende do tamanho do prompt (nº de ferramentas oferecidas):
        # com o catálogo atual, o recurso apara os três para caber (antes da excel_analisar
        # eram dois). O que importa é: a 1.ª ida vai inteira, a seguir corta-se de uma vez.
        # Desde a prova_definir (0.7.76) o recurso pode ir mais longe e deixar só um resultado, que o modelo volta a pedir.
        self.assertIn([False, False, False], seen, 'a 1.ª ida vai inteira; o servidor é que recusa')
        corte = seen[seen.index([False, False, False]) + 1]
        self.assertTrue(corte[0], 'na repetição corta-se para caber, a começar pelos mais antigos')
        self.assertEqual(corte, sorted(corte, reverse=True), 'os aparados são sempre os mais antigos (sem buracos)')
        self.assertIn('janela de contexto', steps)

    def test_when_the_overflow_is_the_conversation_it_compacts_and_continues(self):
        """Pedido do user (28/11/2026): um trabalho longo não pode parar ao exceder o contexto. Quando o inchaço é a
        própria conversa (e não resultados de ferramentas para cortar), a app resume o histórico e repete o pedido."""
        import api
        import providers
        # estabelece a conversa ativa e depois enche-a de histórico (só conversa, sem resultados de ferramentas para cortar)
        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: dict(content='pronto', tool_calls=[])):
            self.app.chat('arranca')
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        historia = api._load_conversation(meta_dir)
        for i in range(18):
            historia.append(dict(role='user', text='pergunta %d' % i, created_at='t', media=[], files=[]))
            historia.append(dict(role='assistant', text='resposta %d' % i, created_at='t', steps=[]))
        api._save_conversation(historia, meta_dir)
        cfg = self.config.load_config()
        cfg['providers'][-1]['models'][0]['defaults'] = {}  # janela desconhecida (limite 0): sem corte preventivo
        self.config.save_config(cfg)
        calls = []

        def adapter(provider, model, messages, tools=None, params=None):
            if messages and 'Resume o histórico' in (messages[0].get('content') or ''):
                return dict(content='Resumo factual do trabalho até aqui.', tool_calls=[])  # a chamada de compactação
            calls.append(len(messages))
            if len(calls) == 1:
                raise providers.ProviderError('Erro HTTP 400: {"error":{"code":400,"message":"request (66514 tokens) '
                                              'exceeds the available context size (40000 tokens)","type":"exceed_context_size_error"}}')
            return dict(content='Continuei o trabalho.', tool_calls=[])
        with patch('providers.get_chat_adapter', return_value=adapter):
            answer = self.app.chat('continua a pesquisa')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(len(calls), 2, 'rebentou uma vez, compactou e repetiu — não parou')
        conv = api._load_conversation(meta_dir)
        self.assertTrue(any(m.get('role') == 'summary' for m in conv), 'a conversa foi compactada (ficou um resumo)')
        self.assertIn('janela de contexto', [s['title'] for s in conv[-1].get('steps', [])])

    def test_the_injected_project_context_is_dropped_to_fit_a_small_window(self):
        """Erro visto a 03/12/2026 num modelo da rig de janela 32768: «request (32892 tokens) exceeds the available context
        size». À primeira pergunta ainda não há resultados de ferramentas para cortar; larga-se o contexto do projeto injetado."""
        import chat_messages
        msgs = [dict(role='system', content='regras'),
                dict(role='user', content=chat_messages.INJECTED_CONTEXT_LEAD + 'X' * 60000),
                dict(role='user', content='a minha pergunta')]
        untouched = [dict(m) for m in msgs]
        self.assertEqual(chat_messages._fit_context(msgs, 0), 0, 'sem janela conhecida não se larga nada')
        self.assertEqual(msgs, untouched)
        self.assertEqual(chat_messages._fit_context(msgs, 8000), 1, 'perto do limite e sem resultados para cortar, larga o contexto do projeto')
        self.assertFalse(any(isinstance(m.get('content'), str) and m['content'].startswith(chat_messages.INJECTED_CONTEXT_LEAD) for m in msgs),
                         'o contexto do projeto injetado foi largado')
        self.assertTrue(any(m.get('content') == 'a minha pergunta' for m in msgs), 'a pergunta do utilizador fica sempre')
        self.assertEqual(chat_messages._fit_context(msgs, 8000), 0, 'já largado, não há mais o que largar')

    def test_first_question_overflow_recovers_by_dropping_the_context_without_stopping(self):
        """Pedido do user (03/12/2026): à primeira pergunta num modelo de janela pequena o pedido rebentava o contexto e parava.
        Não há histórico para compactar; recupera-se largando o contexto do projeto injetado e repetindo, sem parar."""
        import api, chat_messages, providers

        def fake_attach(ctx, meta, query, refresh=False):
            ctx['_continuity'] = ''
            ctx['_code_context'] = 'BLOCO_DE_CODIGO_GRANDE ' * 4000  # contexto pesado, como o índice de um projeto grande
            return refresh

        calls = []

        def adapter(provider, model, messages, tools=None, params=None):
            calls.append(any(isinstance(m.get('content'), str) and m['content'].startswith(chat_messages.INJECTED_CONTEXT_LEAD) for m in messages))
            if len(calls) == 1:
                raise providers.ProviderError('Erro HTTP 400: {"error":{"code":400,"message":"request (40100 tokens) '
                                              'exceeds the available context size (40000 tokens)","type":"exceed_context_size_error"}}')
            return dict(content='Respondido.', tool_calls=[])

        cfg = self.config.load_config()
        cfg['providers'][-1]['models'][0]['defaults'] = {}  # janela desconhecida: só reage à recusa do servidor
        self.config.save_config(cfg)
        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_attach_project_context', side_effect=fake_attach):
            answer = self.app.chat('a primeira pergunta')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(len(calls), 2, 'rebentou uma vez, largou o contexto e repetiu — não parou')
        self.assertTrue(calls[0], 'a 1.ª ida leva o contexto do projeto')
        self.assertFalse(calls[1], 'na repetição o contexto do projeto foi largado')
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        conv = api._load_conversation(meta_dir)
        self.assertFalse(any(m.get('role') == 'summary' for m in conv), 'à primeira pergunta não há o que compactar; recupera-se largando o contexto')
        self.assertIn('janela de contexto', [s['title'] for s in conv[-1].get('steps', [])])

    def test_a_short_conversation_with_one_huge_turn_still_fits_after_continue(self):
        """Visto a 03/12/2026: «Continuar» depois de um turno de 70 ações dava «request (34037 tokens) exceeds the available
        context size (32768 tokens)» e, na repetição, 33 454 — o erro ia cru para a conversa. Os passos antigos vão dentro
        do texto do assistente: não há resultados de ferramentas para cortar nem mensagens que cheguem para compactar."""
        import api, chat_messages, providers
        msgs = [dict(role='system', content='regras ' * 2000), dict(role='user', content='pedido'),
                dict(role='assistant', content='INICIO ' + 'passo ' * 20000 + ' FIM'), dict(role='user', content='continua')]
        self.assertGreater(chat_messages._fit_context(msgs, 12000), 0)
        self.assertLessEqual(chat_messages._context_tokens(msgs), 12000 * 0.8)
        self.assertEqual(msgs[0]['content'], 'regras ' * 2000, 'as instruções não se cortam')
        self.assertTrue(msgs[2]['content'].startswith('INICIO') and msgs[2]['content'].endswith('FIM') and chat_messages.MIDDLE_NOTE in msgs[2]['content'])
        self.assertEqual(msgs[3]['content'], 'continua')

        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: dict(content='pronto', tool_calls=[])):
            self.app.chat('arranca')
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        historia = api._load_conversation(meta_dir)
        historia.append(dict(role='assistant', text='relatório ' * 30000, created_at='t', steps=[]))
        api._save_conversation(historia, meta_dir)
        cfg = self.config.load_config()
        cfg['providers'][-1]['models'][0]['defaults'] = {}
        self.config.save_config(cfg)
        sizes = []

        def adapter(provider, model, messages, tools=None, params=None):
            sizes.append(chat_messages._context_tokens(messages, tools))
            if len(sizes) <= 2:   # recusa a primeira ida e também a primeira repetição
                raise providers.ProviderError('Erro HTTP 400: {"error":{"code":400,"message":"request (%d tokens) exceeds the available '
                                              'context size (32768 tokens), try increasing it","type":"exceed_context_size_error"}}' % (34037 - 500 * len(sizes)))
            return dict(content='Continuei.', tool_calls=[], usage=dict(prompt_tokens=sizes[-1] * 2, completion_tokens=5))
        with patch('providers.get_chat_adapter', return_value=adapter):
            answer = self.app.chat('Continua o trabalho a partir de onde ficaste.')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(len(sizes), 3, 'duas recusas seguidas não param o pedido')
        self.assertLess(sizes[2], sizes[1])
        self.assertLessEqual(sizes[1], sizes[0])
        self.assertGreaterEqual(self.app._token_factor[cfg['providers'][-1]['models'][0]['id']], 1.6,   # era 1.9: o valor desce um pouco a cada ferramenta nova do catálogo (1.85 com as de binários, 0.7.40; 1.72 com as de assets, 0.7.44)
                                'a conta do servidor (o dobro da estimativa) ficou medida pela resposta, sem precisar de recusa')

    def test_agent_is_pushed_on_when_it_stops_midway_or_echoes_old_tool_logs(self):
        """Visto a 04/12/2026 («parou de funcionar o agente e não continuou»): um modelo local acabou a ronda sem chamar
        ferramentas, com um texto que copiava os registos de turnos antigos («[ok] janela de contexto: …»), e a lista de
        tarefas ficou em 0/5."""
        import api
        from code_context import Continuity

        def tool(n):
            call = dict(id='c%d' % n, name='ler_ficheiro', arguments=dict(caminho='p%d.txt' % n))
            return dict(content='', tool_calls=[call], raw_message=dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))

        def run(replies, tasks):
            seen = []
            meta_dir, _ = self.config.resolve_context(self.config.load_config())
            Continuity(meta_dir).set_tasks(tasks)

            def adapter(provider, model, messages, tools=None, params=None):
                seen.append(messages[-1].get('content') if messages[-1].get('role') == 'user' else '')
                return replies.pop(0)
            with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: 'resultado'):
                self.assertTrue(self.app.chat('faz o jogo')['ok'])
            return seen, api._load_conversation(meta_dir)[-1]

        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: dict(content='pronto', tool_calls=[])):
            self.app.chat('arranca')   # estabelece a conversa ativa
        echo = '[ok] janela de contexto: O contexto foi encurtado (1 bloco(s)).\n[ok] repetição detetada: O modelo repetiu a mesma chamada.'
        seen, last = run([tool(1), dict(content=echo, tool_calls=[]), tool(2), dict(content='Feito.', tool_calls=[])], [])
        self.assertIn('copiou registos', seen[2], 'a cópia de registos antigos é recusada e o modelo é avisado')
        self.assertEqual(last['text'], 'Feito.', 'a cópia não fica na conversa')
        self.assertIn('agente retomado', [s['title'] for s in last['steps']])

        open_tasks = [dict(text='Analisar', state='done'), dict(text='Implementar carretéis', state='open')]
        seen, last = run([tool(1), dict(content='Vou continuar depois.', tool_calls=[]), tool(2), dict(content='Parei.', tool_calls=[]),
                          dict(content='Parei mesmo.', tool_calls=[]), dict(content='Fim.', tool_calls=[])], open_tasks)
        self.assertIn('Implementar carretéis', seen[2], 'parar com tarefas por concluir leva um aviso com o que falta')
        self.assertNotIn('Analisar', seen[2])
        self.assertEqual(len(seen), 6, 'dois avisos seguidos sem resultado e o pedido acaba — não fica em ciclo')
        self.assertTrue(last['text'].endswith('Fim.'))
        seen, last = run([dict(content='Olá!', tool_calls=[])], open_tasks)
        self.assertEqual(len(seen), 1, 'uma resposta simples, sem trabalho neste pedido, não é empurrada por uma lista antiga')

    def test_agent_remembers_what_it_already_read_and_stops_rereading(self):
        """Registo do user de 04/12/2026: o agente releu os mesmos ficheiros até 18 vezes e recomeçou 19 vezes, porque as
        conclusões se perdiam nos cortes de contexto. A lista de leituras vive fora do contexto e trava as releituras."""
        import api
        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: dict(content='pronto', tool_calls=[])):
            self.app.chat('arranca')
        body = 'conteudo do jquery ' * 40

        def tool(n, text=''):
            call = dict(id='c%d' % n, name='ler_ficheiro', arguments=dict(caminho='codigo/jquery.min.js'))
            return dict(content=text, tool_calls=[call], raw_message=dict(role='assistant', content=text or None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))

        def run(replies):
            seen, first = [], []

            def adapter(provider, model, messages, tools=None, params=None):
                if not seen:first.extend(m.get('content') for m in messages if m.get('role') == 'user' and isinstance(m.get('content'), str))
                seen.append(messages[-1].get('content') if messages[-1].get('role') == 'tool' else '')
                return replies.pop(0)
            with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: body):
                self.assertTrue(self.app.chat('analisa')['ok'])
            meta_dir, _ = self.config.resolve_context(self.config.load_config())
            return seen, first, api._load_conversation(meta_dir)[-1]

        seen, first, last = run([tool(1), tool(2, 'Este ficheiro é o jQuery 3.7.0, não é do jogo.'), tool(3), tool(4), tool(5), dict(content='Fim.', tool_calls=[])])
        self.assertEqual(seen[1], body, 'a 1.ª leitura vai inteira')
        self.assertTrue(seen[2].startswith(body) and '2.ª vez' in seen[2] and 'jQuery 3.7.0' in seen[2], 'a 2.ª vai inteira com a nota e a conclusão anterior')
        self.assertTrue(seen[3].startswith('[Nota da app]') and 'jQuery 3.7.0' in seen[3] and body not in seen[3], 'à 3.ª recebe a conclusão em vez do conteúdo')
        self.assertTrue(seen[4].startswith(body), 'se insistir logo a seguir, o conteúdo passa (pode precisar mesmo dele)')
        self.assertTrue(seen[5].startswith('[Nota da app]'))
        self.assertIn('releitura evitada', [s['title'] for s in last['steps']])
        self.assertFalse(any('Notas da app' in text for text in first), 'no 1.º pedido ainda não há nada para lembrar')
        seen, first, last = run([dict(content='Já sei.', tool_calls=[])])
        notes = [text for text in first if text.startswith('Notas da app')]
        self.assertEqual(len(notes), 1, 'no pedido seguinte o modelo recebe a lista do que já leu')
        self.assertIn('codigo/jquery.min.js', notes[0])
        self.assertIn('jQuery 3.7.0', notes[0])

    def test_hundreds_of_small_tool_rounds_are_dropped_from_the_oldest(self):
        """Visto a 04/12/2026: «O modelo escolhido só tem janela de contexto para 32768 tokens e este pedido não cabe, mesmo
        depois de encurtado». O pedido tinha centenas de rondas pequenas: nenhum resultado grande para encurtar, nenhuma
        mensagem grande para cortar ao meio, nada na conversa para compactar."""
        import chat_messages as c
        msgs = [dict(role='system', content='regras'), dict(role='user', content='faz o jogo')]
        for n in range(300):
            msgs.append(dict(role='assistant', content='Vou ver %d' % n, tool_calls=[dict(id='c%d' % n, type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
            msgs.append(dict(role='tool', tool_call_id='c%d' % n, content='resultado curto %d ' % n * 8))
        self.assertGreater(c._fit_context(msgs, 8000), 0)
        self.assertLessEqual(c._context_tokens(msgs), 8000 * 0.8)
        self.assertEqual(msgs[1]['content'], 'faz o jogo', 'o pedido do utilizador fica')
        self.assertTrue(msgs[2]['content'].startswith(c.ROUNDS_NOTE), 'no lugar das rondas tiradas fica uma nota')
        self.assertEqual(sum(1 for m in msgs if str(m.get('content')).startswith(c.ROUNDS_NOTE)), 1)
        calls = [m['tool_calls'][0]['id'] for m in msgs if m.get('tool_calls')]
        self.assertEqual(calls, [m['tool_call_id'] for m in msgs if m['role'] == 'tool'], 'cada chamada que fica mantém a sua resposta')
        self.assertEqual(calls[-1], 'c299', 'ficam as rondas mais recentes')
        self.assertEqual(c._fit_context(msgs, 8000), 0, 'tira com folga: a ronda seguinte não volta a cortar')
        for n in range(300, 303):
            msgs.append(dict(role='assistant', content='Vou ver', tool_calls=[dict(id='c%d' % n, type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
            msgs.append(dict(role='tool', tool_call_id='c%d' % n, content='resultado'))
        self.assertEqual(c._fit_context(msgs, 8000), 0, 'e mais umas rondas ainda cabem sem novo corte')

    def test_small_windows_get_a_slim_send_and_the_request_stays_in_front(self):
        """04/12/2026: medido na rig, instruções + ferramentas gastavam ~14 mil tokens de uma janela de 32 768 (as descrições
        iam em duplicado) e, em trabalhos longos, o modelo perdia de vista o pedido."""
        import chat_messages as c
        import tool_catalog as t
        every = [*t.BROWSER_TOOLS.values(), *t.LOCAL_TOOLS.values(), *t.RIG_TOOLS.values(), *t.CODING_TOOLS.values(), *t.AGENT_TOOLS.values(), *t._AGENT_TOOLS.values()]
        slim, hidden = t.slim_tools(every, 'corrige o erro no jogo')
        names = {x['function']['name'] for x in slim}
        self.assertTrue({'ler_ficheiro', 'escrever_ficheiro', 'executar_comando', 'aplicar_patch', 'ler_codigo', 'tarefas_definir', 'git_consultar'} <= names, 'o núcleo vai sempre')
        self.assertFalse(names & {'browser_abrir', 'rig_executar', 'sqlite_consultar', 'excel_analisar', 'agente_delegar', 'ferramenta_instalar'})
        self.assertEqual(len(hidden), 10)   # 0.7.77: mais o grupo da cibersegurança
        self.assertLess(len(json.dumps(slim)), len(json.dumps(every)) * 0.6)
        self.assertIn('browser_abrir', {x['function']['name'] for x in t.slim_tools(every, 'procura na internet o preço')[0]}, 'o pedido fala disso: o grupo entra')
        self.assertIn('rig_executar', {x['function']['name'] for x in t.slim_tools(every, 'continua', {'rig_temp_listar'})[0]}, 'já usado nesta conversa: o grupo fica')
        extra = t.tool('ghidra_analisar', 'Ferramenta da pasta.')
        self.assertIn(extra, t.slim_tools([*every, extra], 'olá')[0], 'ferramentas da pasta e de MCP nunca saem')
        full = c._build_model_messages([dict(role='user', text='olá')], dict(on=False), every)[0]['content']
        brief = c._build_model_messages([dict(role='user', text='olá')], dict(on=False, _brief_tools=True, _hidden_tools=hidden), slim)[0]['content']
        self.assertIn('- aplicar_patch: Aplica', full, 'janela grande ou desconhecida: tudo como antes')
        self.assertNotIn('- aplicar_patch: Aplica', brief)
        self.assertIn('aplicar_patch', brief)
        self.assertIn('ficaram de fora', brief)
        self.assertLess(len(brief), len(full) * 0.5)

        long_ask = 'Faz o jogo de slots com cinco carretéis, ' + 'tabela de prémios e ecrã de bónus com rodadas grátis, ' * 4
        self.assertIn('cinco carretéis', c._pinned_request([dict(role='user', text=long_ask), dict(role='assistant', text='ok'), dict(role='user', text='sim, faz')]))
        self.assertIn('«sim, faz»', c._pinned_request([dict(role='user', text=long_ask), dict(role='user', text='sim, faz')]))
        self.assertEqual(c._pinned_request([]), '')
        self.assertLess(len(c._pinned_request([dict(role='user', text='x' * 50000)])), 2000)

        def run(window):
            cfg = self.config.load_config()
            cfg['providers'][-1]['models'][0]['defaults'] = dict(context_window=window)
            self.config.save_config(cfg)
            seen = []

            def adapter(provider, model, messages, tools=None, params=None):
                seen.append((messages[0]['content'], [x['function']['name'] for x in tools or []], messages[-1]))
                if len(seen) <= 7:
                    call = dict(id='c%d' % len(seen), name='ler_ficheiro', arguments=dict(caminho='p%d.txt' % len(seen)))
                    return dict(content='', tool_calls=[call], raw_message=dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
                return dict(content='Feito.', tool_calls=[])
            with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: 'resultado %s' % tc['id']):
                self.assertTrue(self.app.chat(long_ask)['ok'])
            return seen

        seen = run(32768)
        self.assertIn('a descrição de cada uma está na definição', seen[0][0])
        self.assertNotIn('excel_analisar', seen[0][1])
        self.assertNotEqual(seen[5][2].get('role'), 'user', 'nas primeiras rondas o pedido ainda está à vista: sem lembrete')
        self.assertTrue(seen[6][2]['content'].startswith(c.PIN_LEAD), 'à 7.ª ronda o pedido vai repetido no fim')
        self.assertIn('cinco carretéis', seen[7][2]['content'])
        self.assertEqual(sum(1 for m in [seen[7][2]] if m['content'].startswith(c.PIN_LEAD)), 1)
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        self.assertNotIn(c.PIN_LEAD, json.dumps(__import__('api')._load_conversation(meta_dir), ensure_ascii=False), 'o lembrete não fica na conversa')
        seen = run(200000)
        self.assertIn('Ferramentas realmente disponíveis neste turno:\n- ', seen[0][0], 'janela grande: lista completa, como antes')
        self.assertIn('excel_analisar', seen[0][1])

    def test_overflow_measures_how_far_the_estimate_is_from_the_servers_count(self):
        """Visto a 03/12/2026: a app estimava ~15 mil tokens e a rig contou 32 892 — com a estimativa a dizer que cabia, nada
        era cortado. A recusa do servidor traz a conta dele: mede-se a razão e corta-se por ela (e fica para os pedidos seguintes)."""
        import chat_messages
        import providers
        cfg = self.config.load_config()
        cfg['providers'][-1]['models'][0]['defaults'] = {}
        model_id = cfg['providers'][-1]['models'][0]['id']
        self.config.save_config(cfg)
        seen = []

        def adapter(provider, model, messages, tools=None, params=None):
            results = [m['content'] for m in messages if m.get('role') == 'tool']
            seen.append([r.endswith(chat_messages.TRIM_NOTE) for r in results])
            if len(results) < 3:
                call = dict(id='c%d' % len(results), name='ler_ficheiro', arguments=dict(caminho='parte%d.txt' % len(results)))
                return dict(content='', tool_calls=[call], raw_message=dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
            if not any(seen[-1]):
                counted = chat_messages._context_tokens(messages, tools) * 3  # o servidor conta o triplo da estimativa da app
                raise providers.ProviderError('Erro HTTP 400: {"error":{"code":400,"message":"request (%d tokens) exceeds the available '
                                              'context size (%d tokens), try increasing it","type":"exceed_context_size_error"}}' % (counted, counted - 100))
            return dict(content='Analisado.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: tc['id'][-1] * 30000):
            answer = self.app.chat('descompila o programa')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(seen[-2], [False, False, False], 'a estimativa dizia que cabia; foi o servidor que recusou')
        self.assertTrue(seen[-1][0], 'na repetição cortou-se pela conta do servidor')
        self.assertGreater(self.app._token_factor[model_id], 2.5, 'a razão real/estimada fica medida para os pedidos seguintes')

    def test_a_long_request_is_stopped_by_the_users_limits_not_by_a_hidden_ceiling(self):
        """Pedido do user (24/11/2026): sai o teto fixo de 25 rondas; mandam os limites dele. Desde a 0.7.14 (03/12/2026, «não há
        maneira de nos livrarmos disto») tempo, tokens e chamadas vêm a 0 = sem limite, e os tetos guardados antes limpam-se uma vez."""
        import execution_limits
        self.assertEqual({k: execution_limits.DEFAULTS[k] for k in ('seconds', 'tokens', 'tool_calls')}, dict(seconds=0, tokens=0, tool_calls=0))
        self.assertEqual(self.app.get_execution_limits()['limits']['tool_calls'], 0)
        cfg = self.config.load_config()
        cfg['preferences'].pop('limits_no_ceiling', None)   # como uma instalação anterior à 0.7.14, com os tetos antigos guardados
        cfg['preferences']['execution_limits'] = dict(seconds=1800, tokens=4000000, tool_calls=100, cost=2, input_per_million=0, output_per_million=0)
        self.config.save_config(cfg)
        self.assertEqual(self.app.get_execution_limits()['limits'], dict(seconds=0, tokens=0, tool_calls=0, cost=2, input_per_million=0, output_per_million=0),
                         'os tetos antigos guardados saem à primeira leitura; o custo máximo fica')
        cfg = self.config.load_config()
        cfg['preferences']['execution_limits'] = dict(seconds=900, tokens=200000, tool_calls=50, cost=0, input_per_million=0, output_per_million=0)
        self.config.save_config(cfg)
        self.assertEqual(self.app.get_execution_limits()['limits'], dict(seconds=900, tokens=4000000, tool_calls=50, cost=0, input_per_million=0, output_per_million=0),
                         'quem tinha guardado o valor antigo por omissão passa para o novo; o resto fica como estava')
        cfg['preferences']['execution_limits']['tokens'] = 500000
        self.config.save_config(cfg)
        self.assertEqual(self.app.get_execution_limits()['limits']['tokens'], 500000, 'um valor escolhido pelo utilizador não é mexido')
        cfg['preferences'].pop('execution_limits')
        self.config.save_config(cfg)

        def run(rounds):
            count = [0]

            def adapter(provider, model, messages, tools=None, params=None):
                count[0] += 1
                if count[0] > rounds:
                    return dict(content='Acabei.', tool_calls=[])
                call = dict(id='c%d' % count[0], name='ler_ficheiro', arguments=dict(caminho='parte%d.txt' % count[0]))
                return dict(content='', tool_calls=[call], raw_message=dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
            with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: 'resultado ' + tc['id']):
                self.assertTrue(self.app.chat('trabalho longo')['ok'])
            import api
            meta_dir, _ = self.config.resolve_context(self.config.load_config())
            self.last = api._load_conversation(meta_dir)[-1]
            return count[0], self.last['text']

        self.assertEqual(run(40), (41, 'Acabei.'), '40 rondas de ferramentas já não são cortadas às 25')
        self.assertTrue(self.app.set_execution_limits(dict(seconds=1800, tokens=4000000, tool_calls=10, cost=0, input_per_million=0, output_per_million=0))['ok'])
        calls, text = run(40)
        self.assertEqual(calls, 11, '10 rondas com ferramentas + 1 ronda de fecho (o ponto de situação ao bater no limite, desde 03/12/2026)')
        self.assertIn('Limite de chamadas de ferramentas atingido', text)
        self.assertEqual((self.last['turn_state'], self.last['stop_reason']), ('limited', 'Limite de chamadas de ferramentas atingido.'), 'a interface diz no fim porque parou')
        self.assertTrue(self.app.set_execution_limits(dict(seconds=1800, tokens=4000000, tool_calls=100, cost=0, input_per_million=0, output_per_million=0))['ok'])
        run(2)
        self.assertNotIn('stop_reason', self.last, 'um pedido que acabou bem não leva aviso')
        silent = iter([dict(content='Vou ler.', tool_calls=[dict(id='s1', name='ler_ficheiro', arguments=dict(caminho='a.txt'))], raw_message=dict(role='assistant', content='Vou ler.')), dict(content='', tool_calls=[])])
        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: next(silent)), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, generated, steps, *rest: steps.append(dict(kind='tool', title='ler_ficheiro', body='', ok=True)) or 'conteúdo'):
            self.assertTrue(self.app.chat('lê e diz-me')['ok'])
        import api
        last = api._load_conversation(self.config.resolve_context(self.config.load_config())[0])[-1]
        self.assertEqual(last.get('stop_reason'), 'O modelo terminou sem escrever uma resposta final.')

    def test_repeated_text_is_not_duplicated_and_length_cuts_continue_on_their_own(self):
        """Pedido do user (03/12/2026): o modelo deixa de encher a conversa com a mesma frase, e um corte por tamanho retoma sozinho."""
        import api
        meta_dir = lambda: self.config.resolve_context(self.config.load_config())[0]
        # (a) mesma frase ronda após ronda (a ler ficheiros diferentes) não aparece duplicada na conversa guardada
        seq = iter([
            dict(content='Vou verificar os ficheiros.', tool_calls=[dict(id='r1', name='ler_ficheiro', arguments=dict(caminho='a.txt'))], raw_message=dict(role='assistant', content='Vou verificar os ficheiros.')),
            dict(content='Vou verificar os ficheiros.', tool_calls=[dict(id='r2', name='ler_ficheiro', arguments=dict(caminho='b.txt'))], raw_message=dict(role='assistant', content='Vou verificar os ficheiros.')),
            dict(content='Pronto, está tudo verificado.', tool_calls=[]),
        ])
        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: next(seq)), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: 'conteúdo ' + tc['id']):
            self.assertTrue(self.app.chat('verifica os ficheiros')['ok'])
        text = api._load_conversation(meta_dir())[-1]['text']
        self.assertEqual(text.count('Vou verificar os ficheiros.'), 1, 'a frase repetida só aparece uma vez')
        self.assertIn('Pronto, está tudo verificado.', text)
        # (b) resposta cortada por «length» retoma sozinha, sem o user carregar em «Continuar», e o pedido conclui
        cut = iter([
            dict(content='Comecei a extração', tool_calls=[], finish_reason='length'),
            dict(content='e terminei a extração.', tool_calls=[]),
        ])
        with patch('providers.get_chat_adapter', return_value=lambda *a, **k: next(cut)), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: 'x'):
            self.assertTrue(self.app.chat('extrai os assets')['ok'])
        last = api._load_conversation(meta_dir())[-1]
        self.assertNotIn('stop_reason', last, 'o corte por tamanho não deixa o pedido por terminar')
        self.assertIn('e terminei a extração.', last['text'])
        self.assertIn('resposta cortada', [s['title'] for s in last.get('steps', [])])

    def test_hitting_a_limit_ends_with_a_status_summary_not_a_hard_stop(self):
        """Pedido do user (03/12/2026, ideia do OpenCode): ao bater num limite, o modelo ainda deixa o ponto de situação."""
        import api
        self.assertTrue(self.app.set_execution_limits(dict(seconds=1800, tokens=4000000, tool_calls=2, cost=0, input_per_million=0, output_per_million=0))['ok'])

        def adapter(provider, model, messages, tools=None, params=None):
            if not tools:  # ronda de fecho, sem ferramentas: o modelo resume o que fez
                return dict(content='Ponto de situação: fiz X, falta Y, a seguir Z.', tool_calls=[])
            return dict(content='', tool_calls=[dict(id='c', name='ler_ficheiro', arguments=dict(caminho='a.txt'))],
                        raw_message=dict(role='assistant', content=None, tool_calls=[dict(id='c', type='function', function=dict(name='ler_ficheiro', arguments='{}'))]))
        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_handle_tool', side_effect=lambda cfg, tc, *rest: 'ok'):
            self.assertTrue(self.app.chat('trabalho longo')['ok'])
        last = api._load_conversation(self.config.resolve_context(self.config.load_config())[0])[-1]
        self.assertIn('Ponto de situação', last['text'], 'o pedido acaba com um resumo do modelo, não a seco')
        self.assertIn('limite atingido', [s['title'] for s in last.get('steps', [])])
        self.assertEqual(last['turn_state'], 'limited')

    def test_turning_local_mode_on_shows_the_model_the_rig_has_loaded(self):
        """Visto no portátil do user (07/12/2026): ao ligar o modo local sem escolha válida, a app ia para o 1.º da lista
        (qwen3.8-27b) com o heretic carregado na rig — troca de modelo de minutos e imagens recusadas. Teoria dele: «devia
        verificar o modelo carregado e mostrar o modelo que está»."""
        import requests
        listing = dict(object='list', porteiro=1, data=[dict(id='qwen3.8-27b', context=32768), dict(id='visao', context=8192), dict(id='heretic', context=131072)])
        status = dict(carregados=['heretic'], quentes=['heretic'], a_carregar=None, uso=dict(ultimo=dict(modelo='heretic')))

        def gate(url, **kwargs):
            if url.endswith('/v1/models'):
                return Reply(data=listing)
            return Reply(data=status) if url.endswith('/status') and status is not None else Reply(404)
        turn_on = dict(enabled=True, address='https://rig.exemplo.pt', api_key='mr-dono')
        with patch.object(requests, 'get', side_effect=gate):
            state = self.app.set_rig(turn_on)
            self.assertEqual(state['selections']['chat']['model_id'], 'heretic', 'o que a rig tem carregado, não o primeiro da lista')
            self.assertTrue(self.app.set_model('chat', state['selections']['chat']['provider_id'], 'visao')['ok'])
            self.assertEqual(self.app.set_rig(dict(enabled=True, effort='leve'))['selections']['chat']['model_id'], 'visao', 'a escolha do utilizador mantém-se')
            self.app.set_rig(dict(enabled=False))
            status = dict(carregados=[], quentes=[], a_carregar=None)
            self.assertEqual(self.app.set_rig(turn_on)['selections']['chat']['model_id'], 'visao', 'nada carregado: volta ao último usado nesta app')
            self.app.set_rig(dict(enabled=False))
            status = dict(carregados=['qwen3.8-27b', 'heretic'], uso=dict(ultimo=dict(modelo='desconhecido')))
            self.assertEqual(self.app.set_rig(turn_on)['selections']['chat']['model_id'], 'heretic', 'o carregado mais recente')
            self.app.set_rig(dict(enabled=False))
            cfg = self.config.load_config()
            rig.find(cfg).pop('last_chat', None)
            self.config.save_config(cfg)
            status = None
            self.assertEqual(self.app.set_rig(turn_on)['selections']['chat']['model_id'], 'qwen3.8-27b', 'sem /status nem histórico: o primeiro, como antes')
        with patch.object(requests, 'get', side_effect=requests.ConnectionError('fora')):
            self.assertEqual(rig.current_model('https://rig.exemplo.pt', 'x', ['a']), '', 'sem rede não rebenta')

    def test_through_the_gateway_models_and_voice_share_one_address(self):
        import requests
        listing = dict(object='list', porteiro=1, papel='amigo', whisper=True, data=[dict(id='qwen3.8-27b', context=32768), dict(id='qwen3.8-27b-uncensored', context=16384)])
        with patch.object(requests, 'get', side_effect=lambda url, **kwargs: Reply(data=listing) if url == 'https://rig.exemplo.pt/v1/models' else Reply(404)):
            state = self.app.set_rig(dict(enabled=True, address='https://rig.exemplo.pt', api_key='mr-amigo', whisper=True))
        self.assertNotIn('rig_error', state)
        self.assertEqual((state['rig']['enabled'], state['rig']['gateway'], state['rig']['models']), (True, True, ['qwen3.8-27b', 'qwen3.8-27b-uncensored']))
        self.assertEqual(state['preferences']['voice_server'], 'https://rig.exemplo.pt', 'a voz entra pela mesma porta')
        stored = rig.find(self.config.load_config())
        self.assertEqual([(m['base_url'], m['defaults']) for m in stored['models']],
                         [('https://rig.exemplo.pt/v1', {'context_window': 32768}), ('https://rig.exemplo.pt/v1', {'context_window': 16384})])
        self.assertNotIn('mr-amigo', repr(state))
        # voltar a um endereço com um servidor por porta desfaz a marca do porteiro
        with patch.object(requests, 'get', side_effect=lambda url, **kwargs: Reply(data=PROPS) if url.endswith(':8081/props') else Reply(404)):
            state = self.app.set_rig(dict(enabled=True, address='http://192.168.0.10:8081', whisper=True))
        self.assertEqual((state['rig']['gateway'], state['preferences']['voice_server']), (False, 'http://192.168.0.10:8089'))

    def test_online_and_local_are_two_separate_modes(self):
        import requests
        online = dict(provider_id='router', model_id='deepseek')
        self.assertTrue(self.app.set_agent_model('explore', 'router', 'deepseek')['ok'])
        state = self.app.get_state()
        self.assertEqual((state['rig']['enabled'], [p['id'] for p in state['providers']]), (False, ['router']))
        self.assertFalse(self.app.set_rig(dict(enabled=True, address=''))['ok'], 'local sem endereço')
        self.assertFalse(self.app.set_rig(dict(enabled=True, address='http://rig:8081/outra'))['ok'])
        self.assertFalse(self.app.set_rig(dict(enabled=False, address='http://rig:8081', effort='brutal'))['ok'])

        with patch.object(requests, 'get', side_effect=requests.ConnectionError('fora')):
            state = self.app.set_rig(dict(enabled=True, address='http://192.168.0.10:8081', api_key='chave-rig', effort='moderado', whisper=True))
        self.assertTrue(state['ok'])
        self.assertIn('não respondeu', state['rig_error'])
        self.assertEqual((state['rig']['enabled'], state['rig']['address'], state['rig']['has_key'], state['rig']['effort']),
                         (False, 'http://192.168.0.10:8081', True, 'moderado'), 'fica guardado, mas continua-se online')
        self.assertEqual(([p['id'] for p in state['providers']], state['selections']['chat'], state['preferences']['voice_server']), (['router'], online, ''))

        seen = []

        def get(url, **kwargs):
            seen.append(kwargs['headers'])
            return Reply(data=PROPS)
        with patch.object(requests, 'get', side_effect=get):
            state = self.app.set_rig(dict(enabled=True, address='http://192.168.0.10:8081/v1', api_key='', effort='pesado', whisper=True))
            again = self.app.set_rig(dict(enabled=True, effort='leve', whisper=True))  # mudar o esforço já em modo local
        self.assertNotIn('rig_error', state)
        self.assertEqual(seen[0], {'Authorization': 'Bearer chave-rig'}, 'chave vazia mantém a guardada')
        self.assertEqual(state['rig'], dict(enabled=True, address='http://192.168.0.10:8081', has_key=True, admin=False, rig_lan='', effort='pesado', whisper=True, gateway=False, model='qwen3.8-27b', models=['qwen3.8-27b'], context=32768))
        mine = next(p for p in state['providers'] if p['rig'])
        self.assertEqual((mine['name'], mine['kind'], mine['models'][0]['id'], mine['models'][0]['defaults'], mine['models'][0]['categories']),
                         ('Meister Chat', 'openai-compatible', 'qwen3.8-27b', {'context_window': 32768}, ['code']))
        self.assertEqual(state['selections']['chat'], dict(provider_id=mine['id'], model_id='qwen3.8-27b'), 'em modo local a conversa é da rig')
        self.assertEqual(state['preferences']['agent_models'], {}, 'e os subagentes também')
        self.assertEqual(state['preferences']['voice_server'], 'http://192.168.0.10:8089')
        self.assertNotIn('chave-rig', repr(state), 'a chave nunca vai para a interface')
        self.assertEqual((again['rig']['effort'], again['rig']['enabled']), ('leve', True))
        stored = rig.find(self.config.load_config())
        self.assertEqual(rig.reasoning(stored), {'reasoning_effort': 'low'})
        self.assertEqual(stored['previous']['chat'], online, 'mexer no esforço não apaga o que estava guardado do modo online')

        # Já em modo local, uma falha passageira da rig (ao mudar o esforço, por exemplo) não tira a app do modo local
        with patch.object(requests, 'get', side_effect=requests.ConnectionError('fora')):
            hiccup = self.app.set_rig(dict(enabled=True, effort='moderado', whisper=True))
        self.assertIn('não respondeu', hiccup['rig_error'])
        self.assertEqual((hiccup['rig']['enabled'], hiccup['rig']['effort'], hiccup['rig']['models'], hiccup['selections']['chat']),
                         (True, 'moderado', ['qwen3.8-27b'], dict(provider_id=mine['id'], model_id='qwen3.8-27b')), 'continua local, com o modelo escolhido')
        self.assertEqual(rig.find(self.config.load_config())['previous']['chat'], online, 'e o que estava guardado do modo online não se perde')
        with patch.object(requests, 'get', side_effect=get):
            self.assertEqual(self.app.set_rig(dict(enabled=True, effort='leve', whisper=True))['rig']['effort'], 'leve')
        # …mas trocar a chave por uma que a rig recusa volta a pôr a app online, como ao ligar pela primeira vez
        with patch.object(requests, 'get', return_value=Reply(401)):
            refused = self.app.set_rig(dict(enabled=True, api_key='chave-errada', whisper=True))
        self.assertEqual((refused['rig']['enabled'], refused['selections']['chat']), (False, online))
        with patch.object(requests, 'get', side_effect=get):
            self.assertTrue(self.app.set_rig(dict(enabled=True, api_key='chave-rig', effort='leve', whisper=True))['rig']['enabled'])

        state = self.app.set_rig(dict(enabled=False))
        self.assertEqual((state['rig']['enabled'], state['rig']['address'], state['rig']['effort'], state['rig']['whisper']), (False, 'http://192.168.0.10:8081', 'leve', False))
        self.assertEqual(([p['id'] for p in state['providers']], state['selections']['chat'], state['preferences']['agent_models'], state['preferences']['voice_server']),
                         (['router'], online, dict(explore=online), ''), 'voltar a online repõe as escolhas que lá estavam')
        stored = rig.find(self.config.load_config())
        self.assertTrue(stored['api_key'], 'a chave continua guardada')
        self.assertNotIn('previous', stored)

    def test_going_back_online_does_not_restore_a_model_that_is_gone(self):
        import requests
        with patch.object(requests, 'get', return_value=Reply(data=PROPS)):
            self.app.set_rig(dict(enabled=True, address='http://rig:8081'))
        self.assertTrue(self.app.remove_model('router', 'deepseek')['ok'])
        state = self.app.set_rig(dict(enabled=False))
        self.assertEqual(state['selections']['chat'], {})
        self.assertEqual(state['rig']['effort'], 'leve')


if __name__ == '__main__':
    unittest.main()
