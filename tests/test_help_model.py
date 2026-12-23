"""Modelo de ajuda: o modelo da conversa pede apoio a outro (online) quando fica bloqueado (pedido do user, 07/12/2026)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import help_model
from local_tools import scoped_path


def cfg_with(**extra):
    return dict(providers=[
        dict(id='a-minha-rig', rig=True, enabled=True, kind='openai-compatible', models=[dict(id='qwen', type='chat')]),
        dict(id='router', name='OpenRouter', kind='openrouter', api_key='sk-nuvem',
             models=[dict(id='deepseek', name='DeepSeek', type='chat'), dict(id='flux', type='image')]),
    ], **extra)


class ResolveTests(unittest.TestCase):
    def test_nothing_chosen_means_no_help(self):
        self.assertEqual(help_model.resolve(cfg_with()), (None, None))

    def test_works_in_local_mode_with_an_online_model(self):
        provider, model = help_model.resolve(cfg_with(help=dict(provider_id='router', model_id='deepseek')), ('a-minha-rig', 'qwen'))
        self.assertEqual((provider['id'], model['id']), ('router', 'deepseek'))

    def test_the_conversation_model_the_rig_and_non_chat_models_do_not_count(self):
        chosen = dict(provider_id='router', model_id='deepseek')
        self.assertEqual(help_model.resolve(cfg_with(help=chosen), ('router', 'deepseek')), (None, None), 'pedir ajuda a si próprio não adianta')
        self.assertEqual(help_model.resolve(cfg_with(help=dict(provider_id='a-minha-rig', model_id='qwen'))), (None, None))
        self.assertEqual(help_model.resolve(cfg_with(help=dict(provider_id='router', model_id='flux'))), (None, None))
        self.assertEqual(help_model.resolve(cfg_with(help=dict(provider_id='apagado', model_id='x'))), (None, None))


class AskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve() / 'projecto'
        self.base.mkdir()
        (self.base / 'jogo.js').write_text('const MARCAJOGO = 1;\n', encoding='utf-8')
        (self.base / '.env').write_text('CHAVE=MARCASEGREDO\n', encoding='utf-8')
        (self.base / 'sprite.png').write_bytes(b'\x89PNG\x00\x00binario')
        (self.base.parent / 'fora.txt').write_text('MARCAFORA', encoding='utf-8')
        self.resolve = lambda path: scoped_path(path, dict(base=str(self.base)))

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_text_files_of_the_workspace_without_secrets_are_sent(self):
        blocks, sent, notes = help_model.gather(['jogo.js', '.env', 'sprite.png', '../fora.txt', 'nao-existe.js'], self.resolve)
        text = '\n'.join(blocks)
        self.assertEqual(sent, ['jogo.js'])
        self.assertIn('MARCAJOGO', text)
        for hidden in ('MARCASEGREDO', 'MARCAFORA', 'binario'):
            self.assertNotIn(hidden, text)
        self.assertEqual(len(notes), 4, notes)

    def test_big_files_are_cut_and_the_count_is_limited(self):
        (self.base / 'grande.txt').write_text('x' * (help_model.MAX_FILE_CHARS + 500), encoding='utf-8')
        blocks, sent, notes = help_model.gather(['grande.txt'] + ['jogo.js'] * 20, self.resolve)
        self.assertEqual(len(sent), help_model.MAX_FILES)
        self.assertLess(len(blocks[0]), help_model.MAX_FILE_CHARS + 200)
        self.assertTrue(any('cortado' in note for note in notes) and any('primeiros' in note for note in notes), notes)

    def test_the_question_goes_out_without_tools_and_the_answer_comes_back(self):
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append((provider['id'], model['id'], messages, tools))
            return dict(content=' Usa um atlas. ', tool_calls=[], usage=dict(prompt_tokens=10, completion_tokens=5, total_tokens=15))
        provider, model = help_model.resolve(cfg_with(help=dict(provider_id='router', model_id='deepseek')))
        with patch('providers.get_chat_adapter', return_value=adapter):
            result = help_model.ask(provider, model, dict(pergunta='Como monto os sprites?', contexto='Tentei X.', ficheiros=['jogo.js', '.env']), self.resolve, request='Monta o jogo.')
            empty = help_model.ask(provider, model, dict(pergunta='  '), self.resolve)
        self.assertEqual((result['ok'], result['texto'], result['enviados'], result['usage']['total_tokens']), (True, 'Usa um atlas.', ['jogo.js'], 15))
        self.assertEqual(len(seen), 1, 'sem pergunta nada sai')
        self.assertFalse(empty['ok'])
        sent = seen[0][2][-1]['content']
        self.assertEqual((seen[0][0], seen[0][1], seen[0][3]), ('router', 'deepseek', []))
        for part in ('Monta o jogo.', 'Como monto os sprites?', 'Tentei X.', 'MARCAJOGO'):
            self.assertIn(part, sent)
        self.assertNotIn('MARCASEGREDO', sent)
        self.assertNotIn('sk-nuvem', str(seen[0][2]), 'a chave nunca vai no texto')


class ChatTests(unittest.TestCase):
    """A conversa inteira: o modelo local pede ajuda, a resposta volta-lhe e fica registada nos passos."""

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
        cfg['providers'].append(dict(id='router', name='OpenRouter', kind='openrouter', api_key='sk-nuvem',
                                     models=[dict(id='local', name='Local', type='chat'), dict(id='deepseek', name='DeepSeek', type='chat')]))
        cfg['providers'].append(dict(id='a-minha-rig', rig=True, enabled=False, kind='openai-compatible', models=[dict(id='qwen', type='chat')]))
        cfg['chat'] = dict(provider_id='router', model_id='local')
        cfg.setdefault('preferences', {})['approval'] = 'auto'
        cfg['preferences']['help_mode'] = 'advice'  # os testes de baixo são os do conselho em texto; o modo «toma conta» tem os seus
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

    def test_second_opinion_is_sent_only_when_asked_and_only_the_diffs(self):
        """0.7.47: «modelo de ajuda só a pedido» (user, 11/12/2026) — o botão do painel Alterações."""
        files = [dict(path='C:/p/jogo.py', kind='modified', diff='-vidas = 3\n+vidas = "três"', conflict=False),
                 dict(path='C:/p/.env', kind='modified', diff='+CHAVE=MARCASEGREDO', conflict=False),
                 dict(path='C:/p/sprite.png', kind='created', diff='', conflict=False)]

        class Store:
            def __init__(self, meta):
                pass

            def preview(self, key):
                if key != 'abc':
                    raise ValueError('Checkpoint inválido.')
                return dict(id='abc', title='põe o jogo com três vidas', state='applied', files=files)
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append((provider['id'], model['id'], messages, tools))
            return dict(content='1) jogo.py: «vidas» passou a texto; as contas com vidas vão rebentar.', usage=dict(total_tokens=321))
        with patch('api_code.Checkpoints', Store), patch('providers.get_chat_adapter', return_value=adapter):
            self.assertEqual(self.app.get_code_changes.__name__, 'get_code_changes')
            refused = self.app.review_code_checkpoint('abc')
            self.assertFalse(refused['ok'])
            self.assertIn('Escolhe primeiro um modelo de ajuda', refused['error'])
            self.assertEqual(seen, [], 'sem modelo de ajuda escolhido nada sai do PC')
            self.app.set_model('help', 'router', 'deepseek')
            self.assertEqual(self.app._review_model(self.config.load_config())[2], 'DeepSeek · OpenRouter')
            done = self.app.review_code_checkpoint('abc')
            self.assertTrue(done['ok'], done)
            self.assertEqual((done['model'], done['sent'], done['tokens']), ('DeepSeek · OpenRouter', ['jogo.py'], 321))
            self.assertEqual(done['left'], ['.env (parece guardar segredos)', 'sprite.png (sem diferenças de texto)'])
            self.assertIn('passou a texto', done['text'])
            provider, model, messages, tools = seen[0]
            self.assertEqual((provider, model, tools), ('router', 'deepseek', []))
            sent = messages[1]['content']
            self.assertIn('põe o jogo com três vidas', sent)
            self.assertIn('+vidas = "três"', sent)
            self.assertNotIn('MARCASEGREDO', sent, 'o diff de um ficheiro de segredos nunca sai')
            self.assertIn('.env (parece guardar segredos)', sent, 'mas o modelo fica a saber que há ficheiros que não vê')
            self.assertFalse(self.app.review_code_checkpoint('zzz')['ok'])
            self.assertEqual(len(seen), 1)

    def test_second_opinion_cuts_what_does_not_fit_and_reports_failures(self):
        big = [dict(path='a.py', kind='modified', diff='+x\n' * 30_000), dict(path='b.py', kind='created', diff='+y\n' * 20_000), dict(path='c.py', kind='deleted', diff='-z\n' * 20_000)]
        text, sent, left = help_model.review_text('', big)
        self.assertEqual((sent, left), (['a.py', 'b.py'], ['c.py (já não coube)']))
        self.assertIn('[diff cortado', text)
        self.assertIn('(não ficou registado)', text)
        self.assertIn('b.py (ficheiro novo)', text)
        self.assertLess(len(text), help_model.REVIEW_MAX_CHARS + 2000)
        provider, model = dict(id='router', kind='openrouter'), dict(id='deepseek')
        with patch('providers.get_chat_adapter', return_value=lambda *args: dict(content='')):
            self.assertEqual(help_model.review(provider, model, 't', big[:1])['texto'], 'O modelo de ajuda não devolveu resposta.')
        with patch('providers.get_chat_adapter', side_effect=AssertionError('não devia chamar o provedor')):
            self.assertEqual(help_model.review(provider, model, 't', [dict(path='x.png', diff='')])['texto'], 'Não há diferenças de texto para enviar.')

    def test_the_help_field_refuses_rig_and_non_chat_models(self):
        self.assertEqual(self.app.get_state()['selections']['help'], {}, 'nada é escolhido pela app')
        self.assertFalse(self.app.set_model('help', 'a-minha-rig', 'qwen')['ok'])
        self.assertEqual(self.app.set_model('help', 'router', 'deepseek')['selections']['help'], dict(provider_id='router', model_id='deepseek'))
        self.assertEqual(self.app.set_model('help', '', '')['selections']['help'], {})

    def test_the_user_chooses_how_many_requests_and_may_lift_the_limit(self):
        """Pedido do user (07/12/2026): «coloca um campo para ser eu a escolher e coloca também a dizer sem limite»."""
        self.assertEqual(help_model.limit(self.config.load_config()), help_model.MAX_CALLS, 'sem escolha: 6')
        for bad in (7, -1, 'muitos', None):
            self.assertFalse(self.app.set_preference('help_max_calls', bad)['ok'], bad)
        self.assertTrue(self.app.set_preference('help_max_calls', 3)['ok'])
        self.assertEqual(help_model.limit(self.config.load_config()), 3)
        self.assertIn('no máximo 3 por pedido', help_model.help_tool('M', 3)['function']['description'])
        self.assertEqual(self.app.set_preference('help_max_calls', '0')['preferences']['help_max_calls'], 0)
        self.assertEqual(help_model.limit(self.config.load_config()), 0)
        self.assertNotIn('no máximo', help_model.help_tool('M', 0)['function']['description'])
        self.assertEqual([help_model.spent(5, 6), help_model.spent(6, 6), help_model.spent(999, 0)], [False, True, False])
        cfg = self.config.load_config()
        cfg['help'] = dict(provider_id='router', model_id='deepseek')
        provider, model = help_model.resolve(cfg, ('router', 'local'))
        steps, out = [], Path(self.tmp.name)
        answer = lambda *a: dict(content='ok', tool_calls=[])  # noqa: E731
        with patch.object(self.app, '_approve', return_value=True), patch('providers.get_chat_adapter', return_value=answer):
            self.assertIn('Limite', self.app._ask_help_model(provider, model, dict(pergunta='P'), 4, steps, {}, out, '', 3)[0])
            self.assertIn('pedido 500)', self.app._ask_help_model(provider, model, dict(pergunta='P'), 500, steps, {}, out, '', 0)[0], 'sem limite, nunca é recusado')
        self.assertEqual([s['ok'] for s in steps], [False, True])

    def test_the_stuck_model_asks_and_gets_the_answer_back(self):
        calls, offered = [], []

        def adapter(provider, model, messages, tools, params):
            names = [t['function']['name'] for t in tools]
            calls.append(model['id'])
            if model['id'] == 'deepseek':
                self.assertEqual(tools, [])
                self.assertIn('Como saio disto?', messages[-1]['content'])
                return dict(content='Faz assim: PASSO_DA_AJUDA.', tool_calls=[], usage=dict(prompt_tokens=7, completion_tokens=3, total_tokens=10))
            offered.append(help_model.HELP_TOOL in names)
            if len(calls) == 1 and offered[-1]:
                call = dict(id='h1', name=help_model.HELP_TOOL, arguments=dict(pergunta='Como saio disto?'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id='h1', type='function', function=dict(name=help_model.HELP_TOOL, arguments='{}'))])
                return dict(content='', tool_calls=[call], raw_message=raw)
            if offered[-1]:
                self.assertIn('PASSO_DA_AJUDA', messages[-1]['content'])
            return dict(content='Resolvido.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter):
            self.assertTrue(self.app.chat('olá')['ok'])
            self.assertEqual((calls, offered), (['local'], [False]), 'sem modelo de ajuda escolhido a ferramenta nem aparece')
            self.assertTrue(self.app.set_model('help', 'router', 'deepseek')['ok'])
            calls.clear()
            offered.clear()
            with patch.object(self.app, '_approve', return_value=True) as approve:
                self.assertTrue(self.app.chat('monta lá isto')['ok'])
            self.assertEqual(approve.call_args[0][0], 'help', 'o envio para fora passa pela aprovação')
        self.assertEqual(calls, ['local', 'deepseek', 'local'])
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        last = api._load_conversation(meta_dir)[-1]
        self.assertEqual(last['text'], 'Resolvido.')
        step = [s for s in last['steps'] if s['title'] == help_model.HELP_TOOL][0]
        self.assertTrue(step['ok'])
        self.assertIn('PASSO_DA_AJUDA', step['body'])
        self.assertNotIn('sk-nuvem', str(last))

    def test_a_model_that_only_writes_about_asking_is_told_to_really_call_the_tool(self):
        """Visto no portátil do user (07/12/2026): «vou usar pedir_ajuda… pedido enviado», sem chamada nenhuma."""
        self.assertTrue(self.app.set_model('help', 'router', 'deepseek')['ok'])
        calls = []

        def adapter(provider, model, messages, tools, params):
            calls.append(model['id'])
            if model['id'] == 'deepseek':
                return dict(content='RESPOSTA_VERDADEIRA', tool_calls=[])
            if len(calls) == 1:
                return dict(content='Tenho a ferramenta `pedir_ajuda` - vou usá-la agora. Pedido enviado.', tool_calls=[])
            if len(calls) == 2:
                self.assertIn('NÃO a chamaste', messages[-1]['content'])
                call = dict(id='h1', name=help_model.HELP_TOOL, arguments=dict(pergunta='E agora?'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id='h1', type='function', function=dict(name=help_model.HELP_TOOL, arguments='{}'))])
                return dict(content='', tool_calls=[call], raw_message=raw)
            return dict(content='Feito com a ajuda.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_approve', return_value=True):
            self.assertTrue(self.app.chat('desbloqueia isto')['ok'])
        self.assertEqual(calls, ['local', 'local', 'deepseek', 'local'])
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        titles = [s['title'] for s in api._load_conversation(meta_dir)[-1]['steps']]
        self.assertEqual(titles[:2], ['agente retomado', help_model.HELP_TOOL])

    def takeover(self):
        self.assertEqual(help_model.mode({}), 'takeover', 'sem escolha, o modelo de ajuda toma conta do pedido')
        self.assertFalse(self.app.set_preference('help_mode', 'outro')['ok'])
        self.assertEqual(self.app.set_preference('help_mode', 'takeover')['preferences']['help_mode'], 'takeover')
        self.assertTrue(self.app.set_model('help', 'router', 'deepseek')['ok'])

    def last(self):
        import api
        meta_dir, _ = self.config.resolve_context(self.config.load_config())
        return api._load_conversation(meta_dir)[-1]

    def test_the_help_model_takes_over_with_the_tools_when_asked(self):
        """Pedido do user (09/12/2026): em texto «não está a ser muito útil»; o modelo de ajuda tem de ter os ficheiros e tomar conta."""
        self.takeover()
        seen = []

        def adapter(provider, model, messages, tools, params):
            names = [t['function']['name'] for t in tools]
            seen.append((model['id'], help_model.HELP_TOOL in names, len(names)))
            if model['id'] == 'local':
                self.assertIn('TOMA CONTA', next(t for t in tools if t['function']['name'] == help_model.HELP_TOOL)['function']['description'])
                call = dict(id='h1', name=help_model.HELP_TOOL, arguments=dict(problema='A barra fica presa nos 10%.'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id='h1', type='function', function=dict(name=help_model.HELP_TOOL, arguments='{}'))], _native='resto')
                return dict(content='', tool_calls=[call], raw_message=raw)
            self.assertFalse(any('_native' in m for m in messages))
            handed = ' '.join(str(m.get('content')) for m in messages if m.get('role') == 'tool')
            self.assertIn('quem responde és TU', handed)
            self.assertIn('A barra fica presa', handed)
            if len(seen) == 2:  # o modelo de ajuda trabalha com as ferramentas do projecto
                call = dict(id='l1', name='listar_pasta', arguments=dict(caminho='.'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id='l1', type='function', function=dict(name='listar_pasta', arguments='{}'))])
                return dict(content='', tool_calls=[call], raw_message=raw)
            return dict(content='Resolvido pelo modelo de ajuda.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_approve', return_value=True) as approve:
            self.assertTrue(self.app.chat('monta o jogo')['ok'])
        self.assertIn('help', [c[0][0] for c in approve.call_args_list], 'a passagem para fora passa pela aprovação')
        self.assertEqual([s[0] for s in seen], ['local', 'deepseek', 'deepseek'])
        self.assertEqual([s[1] for s in seen], [True, False, False], 'depois de tomar conta já não há a quem passar')
        self.assertGreater(seen[1][2], 5, 'o modelo de ajuda fica com as ferramentas todas')
        last = self.last()
        self.assertEqual((last['text'], last['model']), ('Resolvido pelo modelo de ajuda.', dict(provider_id='router', model_id='deepseek')))
        self.assertEqual([s['title'] for s in last['steps']][0], help_model.HELP_TOOL)
        self.assertNotIn('sk-nuvem', str(last))

    def test_a_looping_model_is_replaced_by_the_help_model_on_the_second_warning(self):
        self.takeover()
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append(model['id'])
            if model['id'] == 'local':  # sempre a mesma chamada, sem progresso
                call = dict(id='c%d' % len(seen), name='listar_pasta', arguments=dict(caminho='nao-existe'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='listar_pasta', arguments='{}'))])
                return dict(content='', tool_calls=[call], raw_message=raw)
            self.assertIn('entrou em repetição', ' '.join(str(m.get('content')) for m in messages if m.get('role') == 'tool'))
            return dict(content='Feito pelo modelo de ajuda.', tool_calls=[])

        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_approve', return_value=True):
            self.assertTrue(self.app.chat('arruma isto')['ok'])
        self.assertEqual(seen, ['local'] * 6 + ['deepseek'], 'três repetições = 1.º aviso; mais três = passa sozinho')
        last = self.last()
        self.assertEqual(last['model']['model_id'], 'deepseek')
        titles = [s['title'] for s in last['steps']]
        self.assertEqual((titles.count('repetição detetada'), titles.count(help_model.HELP_TOOL)), (2, 1))

    def test_a_refused_takeover_leaves_the_local_model_working_and_is_not_asked_again(self):
        self.takeover()
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append(model['id'])
            if len(seen) <= 9:
                call = dict(id='c%d' % len(seen), name='listar_pasta', arguments=dict(caminho='nao-existe'))
                raw = dict(role='assistant', content=None, tool_calls=[dict(id=call['id'], type='function', function=dict(name='listar_pasta', arguments='{}'))])
                return dict(content='', tool_calls=[call], raw_message=raw)
            return dict(content='Fiquei por aqui.', tool_calls=[])

        def approve(category, *rest):
            return category != 'help'
        with patch('providers.get_chat_adapter', return_value=adapter), patch.object(self.app, '_approve', side_effect=approve) as asked:
            self.assertTrue(self.app.chat('arruma isto')['ok'])
        self.assertEqual(set(seen), {'local'})
        self.assertEqual([c[0][0] for c in asked.call_args_list].count('help'), 1, 'recusado uma vez, não volta a perguntar neste pedido')

    def test_a_refused_or_failed_request_lets_the_model_carry_on(self):
        self.assertTrue(self.app.set_model('help', 'router', 'deepseek')['ok'])
        steps = []
        cfg = self.config.load_config()
        provider, model = help_model.resolve(cfg, ('router', 'local'))
        out = Path(self.tmp.name)
        with patch.object(self.app, '_approve', return_value=False):
            text, usage = self.app._ask_help_model(provider, model, dict(pergunta='P'), 1, steps, {}, out)
        self.assertIn('recusou', text)
        with patch.object(self.app, '_approve', return_value=True), patch('providers.get_chat_adapter', return_value=lambda *a: (_ for _ in ()).throw(RuntimeError('sem créditos'))):
            text, usage = self.app._ask_help_model(provider, model, dict(pergunta='P'), 2, steps, {}, out)
        self.assertIn('falhou', text)
        text, usage = self.app._ask_help_model(provider, model, dict(pergunta='P'), help_model.MAX_CALLS + 1, steps, {}, out)
        self.assertIn('Limite', text)
        self.assertEqual([s['ok'] for s in steps], [False, False, False])


if __name__ == '__main__':
    unittest.main()
