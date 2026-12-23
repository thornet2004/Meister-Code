"""0.7.54: encravado num erro, o modelo é lembrado de que pode pesquisar na internet — e recebe a ferramenta se o envio magro lha tinha tirado."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import avaliar_modelos as bench  # noqa: E402
import tool_catalog  # noqa: E402
from test_capacitar import PROVIDER, run, scripted, texts  # noqa: E402

HINT = 'pesquisa a mensagem de erro na internet com pesquisar_web'


def tool(name):
    return dict(type='function', function=dict(name=name))


def small(prompt, files, adapter):
    """O mesmo pedido de ensaio, com um modelo de janela pequena (envio magro)."""
    model = dict(PROVIDER['models'][0], defaults=dict(context_window=32768))
    return bench.run_task('ensaio', dict(prompt=prompt, files=files, check=lambda folder: (True, '')), dict(PROVIDER, models=[model]), model, 2, False, adapter)


class HelperTests(unittest.TestCase):
    def test_hidden_search_tools_come_back_with_the_warning(self):
        tools, available = [tool('ler_ficheiro')], [tool('ler_ficheiro'), tool('pesquisar_web'), tool('browser_abrir'), tool('browser_clicar')]
        back, hint = tool_catalog.search_when_stuck(tools, available)
        self.assertEqual([t['function']['name'] for t in back], ['ler_ficheiro', 'pesquisar_web', 'browser_abrir'], 'só a pesquisa e o abrir, não o browser todo')
        self.assertIn(HINT, hint)
        self.assertIn('browser_abrir', hint)
        self.assertEqual(len(tools), 1, 'a lista de quem chama não é alterada')
        back, hint = tool_catalog.search_when_stuck(tools, available[:2])
        self.assertEqual(([t['function']['name'] for t in back], HINT in hint, 'browser_abrir' in hint), (['ler_ficheiro', 'pesquisar_web'], True, False), 'sem browser, não se fala dele')

    def test_already_there_only_the_warning(self):
        tools = [tool('ler_ficheiro'), tool('pesquisar_web'), tool('browser_abrir')]
        back, hint = tool_catalog.search_when_stuck(tools, tools)
        self.assertEqual((back, bool(hint)), (tools, True))

    def test_no_web_search_for_this_request_means_no_promise(self):
        tools = [tool('ler_ficheiro')]
        for available in ([tool('ler_ficheiro'), tool('browser_abrir')], [], None):
            self.assertEqual(tool_catalog.search_when_stuck(tools, available), (tools, ''))
        self.assertEqual(tool_catalog.search_when_stuck(None, None), (None, ''))


class WholeRequestTests(unittest.TestCase):
    # o caso de todos os dias: o programa continua a falhar com o mesmo erro, por mais que o modelo o volte a correr
    FAILING = [('executar_comando', dict(comando='python nao_existe.py'))] * 5

    def test_small_model_gets_the_search_back_when_the_same_error_repeats(self):
        seen = []
        row = small('corrige o erro do programa', {'a.py': 'print(1)\n'}, scripted(self.FAILING, seen, last='Não consegui.'))
        self.assertEqual(row['erro'], '')
        self.assertNotIn('pesquisar_web', seen[0]['tools'], 'envio magro: o pedido não fala de internet, a pesquisa não vai')
        has = ['pesquisar_web' in round_['tools'] for round_ in seen]
        first = has.index(True)
        self.assertEqual(has, [False] * first + [True] * (len(seen) - first), 'depois de devolvida, fica até ao fim do pedido')
        results = texts(seen[first]['messages'], 'tool')
        self.assertIn('fizeste esta mesma chamada 3 vezes', results[-1])
        self.assertIn(HINT, results[-1], 'o aviso chega na mesma ronda em que a ferramenta aparece')
        self.assertNotIn('browser_clicar', seen[-1]['tools'], 'o resto do browser continua de fora')
        self.assertEqual(sum(HINT in text for text in texts(seen[-1]['messages'], 'tool')), 1, 'lembra uma vez por pedido')

    def test_big_model_already_has_it_and_is_reminded_too(self):
        seen = []
        run('corrige o erro do programa', {'a.py': 'print(1)\n'}, scripted(self.FAILING, seen, last='Não consegui.'))
        self.assertIn('pesquisar_web', seen[0]['tools'])
        self.assertEqual(sum(HINT in text for text in texts(seen[-1]['messages'], 'tool')), 1)

    def test_plain_repetition_of_a_call_that_works_is_not_told_to_search(self):
        same = ('pesquisar_ficheiros', dict(pasta='.', padrao='*.txt'))
        seen = []
        small('procura os ficheiros de texto', {'a.txt': 'ola'}, scripted([same] * 5, seen, last='Não encontro.'))
        self.assertTrue(any('AVISO DO SISTEMA' in text for text in texts(seen[-1]['messages'], 'tool')))
        self.assertFalse(any(HINT in text for text in texts(seen[-1]['messages'], 'tool')))
        self.assertNotIn('pesquisar_web', seen[-1]['tools'])


if __name__ == '__main__':
    unittest.main()
