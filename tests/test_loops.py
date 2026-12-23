"""Repetições do modelo (0.7.43): deteção mais larga, avisos que sobem de tom e corte do texto repetido."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import execution_limits
from test_capacitar import run, scripted, texts
from execution_limits import ExecutionLimits, repeated_tail


def call(name, **arguments):
    return dict(name=name, arguments=arguments)


class DetectionTests(unittest.TestCase):
    def test_same_call_with_only_the_time_changing_is_a_repetition(self):
        guard = ExecutionLimits()
        results = ['2 falharam em 1.20s às 10:15:01', '2 falharam em 0.98s às 10:15:09', '2 falharam em 1.31 s às 10:16:44']
        notes = [guard.observe(call('powershell', comando='pytest  -q'), text) for text in results[:2]]
        notes.append(guard.observe(call('powershell', comando=' pytest -q '), results[2]))   # espaços a mais não fazem outra chamada
        self.assertEqual(notes[:2], ['', ''])
        self.assertIn('3 vezes', notes[2])
        self.assertEqual(guard.kind, 'same')

    def test_progress_in_the_numbers_is_not_a_repetition(self):
        guard = ExecutionLimits()
        for left in (5, 3, 1, 0):
            self.assertEqual(guard.observe(call('powershell', comando='pytest -q'), '%d falharam em 1.2s' % left), '')
        for page in range(40):   # ler coisas diferentes, por muito que seja, não é repetição
            self.assertEqual(guard.observe(call('ler_ficheiro', caminho='a.py', inicio=page * 100), 'linhas %d' % page), '')
        self.assertEqual(guard.nudges, 0)

    def test_same_error_with_different_arguments(self):
        guard = ExecutionLimits()
        notes = [guard.observe(call('aplicar_patch', caminho='a.py', antigo='tentativa %d' % n), 'Erro: o texto a substituir não foi encontrado em a.py.') for n in range(4)]
        self.assertEqual(notes[:3], ['', '', ''])
        self.assertIn('falhou 4 vezes seguidas com o mesmo erro', notes[3])
        self.assertEqual(guard.kind, 'error')
        # um sucesso pelo meio recomeça a contagem
        guard = ExecutionLimits()
        for n in range(3):
            guard.observe(call('aplicar_patch', antigo=str(n)), 'Erro: não encontrado.')
        guard.observe(call('aplicar_patch', antigo='certo'), 'Alterado.')
        for n in range(3):
            self.assertEqual(guard.observe(call('aplicar_patch', antigo='x%d' % n), 'Erro: não encontrado.'), '')

    def test_cycle_of_different_calls(self):
        guard = ExecutionLimits()
        notes = []
        for lap in range(3):   # o resultado muda de volta para volta: a regra da chamada igual não apanha, a do ciclo sim
            notes.append(guard.observe(call('escrever_ficheiro', caminho='a.py', conteudo='x = 1'), 'Escrito (%d bytes livres).' % lap))
            notes.append(guard.observe(call('powershell', comando='python a.py'), 'falhou na volta %d' % lap))
        self.assertEqual(notes[:5], [''] * 5)
        self.assertIn('ciclo de 2 chamadas (escrever_ficheiro → powershell)', notes[5])
        self.assertEqual(guard.kind, 'cycle')
        # editar coisas DIFERENTES e testar a seguir é trabalho normal
        guard = ExecutionLimits()
        for lap in range(10):
            self.assertEqual(guard.observe(call('escrever_ficheiro', caminho='a.py', conteudo='x = %d' % lap), 'Escrito.%d' % lap), '')
            self.assertEqual(guard.observe(call('powershell', comando='python a.py'), 'saída %d' % lap), '')

    def test_polling_keeps_its_long_leash(self):
        guard = ExecutionLimits()
        notes = [guard.observe(call('processo_resultado', id='p1'), 'a correr') for _ in range(12)]
        self.assertEqual(notes[:11], [''] * 11)
        self.assertTrue(notes[11])


class EscalationTests(unittest.TestCase):
    def loop(self, guard, times, name='powershell'):
        return [guard.observe(call(name, comando='dir'), 'igual') for _ in range(times)]

    def test_second_warning_asks_for_reflection_and_third_suspends_the_tool(self):
        guard = ExecutionLimits()
        first = self.loop(guard, 3)[-1]
        self.assertIn('Muda de abordagem', first)
        self.assertEqual((guard.level, guard.take_reflect(), guard.refusal(call('powershell'))), (1, False, ''))
        second = self.loop(guard, 3)[-1]
        self.assertIn('segundo aviso', second)
        self.assertTrue(guard.take_reflect())
        self.assertFalse(guard.take_reflect(), 'o ponto de situação pede-se uma vez')
        third = self.loop(guard, 3)[-1]
        self.assertIn('suspensa nas próximas 3 rondas', third)
        self.assertIn('suspensa por mais 3 ronda', guard.refusal(call('powershell', comando='outra coisa')))
        self.assertEqual(guard.refusal(call('ler_ficheiro')), '', 'só a ferramenta repetida fica suspensa')
        for left in (2, 1):
            guard.new_round()
            self.assertIn('mais %d ronda' % left, guard.refusal(call('powershell')))
        guard.new_round()
        self.assertEqual(guard.refusal(call('powershell')), '', 'ao fim de três rondas volta a poder ser usada')
        self.assertEqual((guard.nudges, guard.reason()), (3, ''), 'a repetição nunca interrompe o pedido')

    def test_waiting_tools_and_the_task_list_are_never_suspended(self):
        guard = ExecutionLimits()
        guard.level = 5
        for _ in range(3):
            guard.observe(call('tarefas_definir', tarefas=['a']), 'ok')
        self.assertEqual(guard.suspended, {})

    def test_calm_work_puts_the_warnings_back_at_the_start(self):
        guard = ExecutionLimits()
        self.loop(guard, 6)
        self.assertEqual(guard.level, 2)
        for n in range(execution_limits.CALM):
            guard.observe(call('ler_ficheiro', caminho='f%d.py' % n), 'conteúdo %d' % n)
        self.assertEqual(guard.level, 0)
        self.assertNotIn('suspensa', self.loop(guard, 3)[-1])
        self.assertEqual(guard.nudges, 3, 'o total de avisos do pedido não volta atrás')


class TextLoopTests(unittest.TestCase):
    def test_repeated_block_is_cut_keeping_one_copy(self):
        start = 'Vou começar por ler o ficheiro principal e ver como está montado.\n'
        block = 'Agora vou verificar se o ficheiro existe e depois continuo com o passo seguinte.\n'
        text = start + block * 30
        cut = repeated_tail(text)
        self.assertEqual(text[:cut], start + block, 'fica o princípio e uma cópia do bloco repetido')
        long_block = ('Passo %d: ' * 6 % tuple(range(6))) + 'x' * 700 + '\n'
        self.assertEqual(repeated_tail(start + long_block * 3), len(start + long_block))
        # um bloco apanhado a meio também conta
        self.assertTrue(repeated_tail(text + block[:30]))

    def test_normal_text_is_left_alone(self):
        self.assertEqual(repeated_tail(''), 0)
        self.assertEqual(repeated_tail('linha repetida\n' * 20), 0, 'pouco texto: não chega para ser um loop')
        prose = ''.join('Parágrafo %d: cada linha diz uma coisa diferente sobre o trabalho feito.\n' % n for n in range(80))
        self.assertEqual(repeated_tail(prose), 0)
        table = '| ficheiro | linhas |\n|---|---|\n' + ''.join('| modulo_%d.py | %d |\n' % (n, n * 7) for n in range(120))
        self.assertEqual(repeated_tail(table), 0)
        self.assertEqual(repeated_tail('texto ' + ' ' * 3000), 0, 'espaços em branco não são um bloco')
        self.assertEqual(repeated_tail(prose + 'ok\n' * 300), 0, 'blocos minúsculos (menos de 20 caracteres) ficam de fora')


class WholeRequestTests(unittest.TestCase):
    """O pedido inteiro, com um modelo de ensaio que insiste na mesma chamada."""

    def test_warnings_grow_and_the_request_never_stops(self):
        same = ('pesquisar_ficheiros', dict(pasta='.', padrao='*.txt'))
        seen = []
        row = run('procura os ficheiros de texto', {'a.txt': 'ola'}, scripted([same] * 10, seen, last='Não encontro outro caminho.'))
        self.assertEqual(row['erro'], '')
        self.assertEqual(len(seen), 11, 'as dez chamadas e a resposta final: o pedido nunca parou por repetição')
        results = texts(seen[-1]['messages'], 'tool')
        warned = [n for n, text in enumerate(results) if 'AVISO DO SISTEMA' in text]
        self.assertEqual(warned, [2, 5, 8])
        self.assertIn('segundo aviso', results[5])
        self.assertIn('suspensa nas próximas 3 rondas', results[8])
        self.assertTrue(results[9].startswith('Não executada: a ferramenta «pesquisar_ficheiros» está suspensa'), results[9][:120])
        # o pedido de ponto de situação chega uma vez, logo a seguir ao segundo aviso
        asked = [n for n, round_ in enumerate(seen) if execution_limits.REFLECT in texts(round_['messages'], 'user')]
        self.assertEqual(asked, list(range(6, 11)))
        self.assertEqual(texts(seen[-1]['messages'], 'user').count(execution_limits.REFLECT), 1)

    def test_text_loop_is_cut_and_the_model_is_told(self):
        block = 'Agora vou verificar se o ficheiro existe e depois continuo com o passo seguinte.\n'
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append([dict(m) for m in messages])
            if len(seen) > 1:
                return dict(content='Feito: o ficheiro existe.', tool_calls=[])
            text = 'Vou começar.\n'
            for _ in range(200):          # como um servidor a enviar texto: pára quando a app manda parar
                text += block
                params['_on_delta'](text)
                if params['_cancel'].is_set():
                    return dict(content=text, tool_calls=[], cancelled=True)
            return dict(content=text, tool_calls=[])

        row = run('vê se o ficheiro existe', {'a.txt': 'ola'}, adapter)
        self.assertEqual(row['erro'], '')
        self.assertEqual(len(seen), 2, 'cortado o texto, o pedido continuou')
        cut = texts(seen[1], 'assistant')[-1]
        self.assertEqual(cut, 'Vou começar.\n' + block.rstrip(), 'fica uma só cópia do bloco repetido')
        self.assertEqual(texts(seen[1], 'user')[-1], execution_limits.TEXT_LOOP)

    def test_text_loop_three_times_ends_the_request_with_an_explanation(self):
        seen = []

        def adapter(provider, model, messages, tools, params):
            seen.append(1)
            return dict(content='Começo.\n' + 'A mesma frase outra vez, sem acrescentar nada de novo ao trabalho.\n' * 40, tool_calls=[])

        row = run('faz qualquer coisa', {}, adapter)
        self.assertEqual(len(seen), execution_limits.MAX_TEXT_LOOPS + 1)
        self.assertEqual(row['erro'], '')


if __name__ == '__main__':
    unittest.main()
