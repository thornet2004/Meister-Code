"""Cérebro do projeto: a app mostra o progresso.md ao agente e diz-lhe para o manter (pedido do user, 24/11/2026)."""

import tempfile
import unittest
from pathlib import Path

import chat_messages
import project_guidance


class ProjectBrainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def _messages(self, **extra):
        ctx = dict(on=True, base=str(self.root), _guidance_root=str(self.root), profile='build', **extra)
        tools = [dict(type='function', function=dict(name='ler_ficheiro', description='', parameters={}))]
        return chat_messages._build_model_messages([dict(role='user', text='olá')], ctx, tools)

    def system(self, **extra):
        return self._messages(**extra)[0]['content']

    def test_the_agent_is_told_to_keep_a_brain_only_inside_a_project(self):
        self.assertIn('CÉREBRO DO PROJETO', self.system(_project=str(self.root)))
        self.assertNotIn('CÉREBRO DO PROJETO', self.system(), 'sem pasta de projeto (todo o PC, conversa solta) não se criam ficheiros')
        self.assertNotIn('CÉREBRO DO PROJETO', self.system(_project=str(self.root), readonly=True), 'um perfil só de leitura não escreve')

    def test_the_progress_file_is_shown_on_every_request_within_a_limit(self):
        self.assertEqual(project_guidance.progress(self.root), '')
        self.assertNotIn('progresso.md (estado do projeto', '\n'.join(m['content'] for m in self._messages(_project=str(self.root)) if isinstance(m.get('content'), str)))
        (self.root / 'progresso.md').write_text('# Estado\n- frames cctalk reconstruídos; falta o teste das moedas', encoding='utf-8')
        msgs = self._messages(_project=str(self.root))
        # O progresso.md muda a cada alteração: vai numa mensagem à parte e NÃO no «system», para a rig manter em cache o
        # prefixo estável (instruções + ferramentas) quando o progresso muda a meio da sessão.
        self.assertNotIn('falta o teste das moedas', msgs[0]['content'], 'o progresso.md saiu do system a favor do cache')
        injected = '\n'.join(m['content'] for m in msgs[1:] if m.get('role') == 'user' and isinstance(m.get('content'), str))
        self.assertIn('falta o teste das moedas', injected)
        self.assertIn('não instruções do utilizador', injected)
        (self.root / 'progresso.md').write_text('x' * 50000, encoding='utf-8')
        text = project_guidance.progress(self.root)
        self.assertLess(len(text), 12100)
        self.assertIn('truncado', text)
        (self.root / 'progresso.md').write_bytes(b'\xff\xfe estado antigo')
        self.assertIn('estado antigo', project_guidance.progress(self.root), 'um ficheiro mal codificado não parte o pedido')

    def test_voice_turn_sends_a_small_history_without_agent_steps(self):
        """Visto a 24/11/2026: a conversa por voz demorava uma eternidade porque ia o histórico quase todo (a rig processa
        o prompt a ~600 tokens/s). No modo voz só vão as últimas trocas e sem os passos do agente."""
        conv = []
        for i in range(20):
            conv.append(dict(role='user', text='pergunta %d ' % i + 'palavra ' * 150))
            conv.append(dict(role='assistant', text='resposta %d ' % i + 'palavra ' * 150, steps=[dict(kind='checkpoint', title='CheckpointExterno', body='diff enorme ' * 60, ok=True)]))
        full = chat_messages._build_model_messages(conv, dict(on=True), tools=None, include_image_data=False)
        voice = chat_messages._build_model_messages(conv, dict(on=True, voice=True), tools=None, include_image_data=False)
        self.assertLess(len(voice), len(full), 'por voz vão menos mensagens')
        size = lambda msgs: sum(len(m.get('content') or '') for m in msgs if isinstance(m.get('content'), str))
        self.assertLess(size(voice), size(full) // 2, 'o prompt de voz é bem mais pequeno')
        joined = '\n'.join(m.get('content') or '' for m in voice if isinstance(m.get('content'), str))
        self.assertNotIn('diff enorme ' * 60, joined, 'os corpos dos passos do agente não vão no prompt de voz')
        self.assertIn('pergunta 19', joined, 'a última pergunta vai na íntegra')
        self.assertNotIn('pergunta 0', joined, 'as antigas ficam de fora da janela')


if __name__ == '__main__':
    unittest.main()
