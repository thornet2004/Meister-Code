"""Reconhecer a voz do dono (``voice_owner.py`` e os métodos da ponte), sem o modelo verdadeiro.

O processo do modelo é substituído por um que responde como o verdadeiro (uma linha JSON por pedido)
com vetores escolhidos pelo teste. O modelo verdadeiro foi medido à parte (ver ``memory/conversa-por-voz.md``).
"""
import base64
import json
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import api
import config
import voice_owner
from test_voice_input import wav
from voice_owner import OwnerError

ME = [1.0] + [0.0] * 63
OTHER = [0.0, 1.0] + [0.0] * 62
NEAR_ME = [0.8, 0.6] + [0.0] * 62  # semelhança 0,8 com ME


class FakeModel:
    """Faz de ``subprocess.Popen`` para o processo que fica aberto: lê pedidos da entrada, responde na saída."""

    def __init__(self, vector=ME, voiced=18.0, ready=True, pieces=6):
        self.vector, self.voiced, self.ready, self.pieces, self.jobs, self.started, self.killed = vector, voiced, ready, pieces, [], 0, 0
        self.stdin, self.stdout = self, self

    def __call__(self, command, **kwargs):
        self.command = command
        self.started += 1
        self.alive = True
        self.lines = queue.Queue()
        self.lines.put(json.dumps({'ready': True, 'meta': {}} if self.ready else {'ready': False, 'error': 'modelo estragado'}) + '\n')
        if not self.ready:
            self.lines.put('')
        return self

    def write(self, data):
        job = json.loads(data.decode('utf-8'))
        self.jobs.append(job)
        self.seen = Path(job['wav']).read_bytes()[:4]
        if self.voiced < 0.4:
            self.lines.put(json.dumps({'ok': False, 'error': 'curto', 'voiced': self.voiced}) + '\n')
            return
        self.lines.put('aviso de uma biblioteca, não é JSON\n')
        self.lines.put(json.dumps({'ok': True, 'vectors': [self.vector] * (self.pieces if job.get('pieces') else 1), 'voiced': self.voiced}) + '\n')

    def flush(self):
        pass

    def close(self):
        pass

    def readline(self):
        return self.lines.get().encode('utf-8')

    def poll(self):
        return None if self.alive else 1

    def kill(self):
        self.killed += 1
        self.alive = False
        self.lines.put('')

    def wait(self, timeout=None):
        return 1


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(voice_owner.close)
        home = Path(self.tmp.name).resolve()
        self.root, self.data = home / 'Ferramentas', home / 'dados'
        self.data.mkdir()

    def install(self, name='modelo-a'):
        for folder in ('SpeakerID/models', '_Runtime/python/cpython/', '_Runtime/site-packages/onnxruntime', '_Runtime/site-packages/numpy'):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        for old in (self.root / 'SpeakerID/models').glob('*.onnx'):
            old.unlink()
        (self.root / 'SpeakerID/models' / (name + '.onnx')).write_bytes(b'onnx')
        (self.root / '_Runtime/python/cpython/python.exe').write_bytes(b'')

    def run_with(self, fake):
        return patch.object(voice_owner.subprocess, 'Popen', side_effect=fake)


class EngineTests(Base):
    def test_status_says_what_is_missing(self):
        self.assertEqual(voice_owner.status(self.root, self.data)['reason'], voice_owner.MISSING)
        (self.root / 'SpeakerID/models').mkdir(parents=True)
        (self.root / 'SpeakerID/models/modelo-a.onnx').write_bytes(b'onnx')
        self.assertEqual(voice_owner.status(self.root, self.data)['reason'], voice_owner.MISSING_CORE)
        self.install()
        status = voice_owner.status(self.root, self.data)
        self.assertEqual((status['ready'], status['enrolled'], status['model']), (True, False, 'modelo-a'))

    def test_enroll_saves_only_numbers_and_verify_tells_voices_apart(self):
        self.install()
        fake = FakeModel()
        with self.run_with(fake):
            learned = voice_owner.enroll(self.root, self.data, wav(20))
            self.assertEqual((learned['pieces'], learned['seconds']), (6, 18.0))
            self.assertEqual(fake.seen, b'RIFF')
            self.assertFalse(Path(fake.jobs[0]['wav']).exists(), 'o áudio não fica no disco')
            saved = json.loads((self.data / voice_owner.PROFILE_FILE).read_text(encoding='utf-8'))
            self.assertEqual(sorted(saved), ['consistency', 'model', 'pieces', 'seconds', 'vector', 'when'])
            self.assertEqual(list(self.data.iterdir()), [self.data / voice_owner.PROFILE_FILE])
            fake.voiced = 3.0
            mine = voice_owner.verify(self.root, self.data, wav(3))
            self.assertEqual((mine['match'], mine['score'], mine['threshold']), (True, 1.0, voice_owner.LEVELS['normal']))
            fake.vector = OTHER
            self.assertEqual(voice_owner.verify(self.root, self.data, wav(3))['match'], False)
            fake.vector = NEAR_ME
            self.assertEqual(voice_owner.verify(self.root, self.data, wav(3), 'exigente')['score'], 0.8)
        self.assertEqual(fake.started, 1, 'o processo fica aberto entre pedidos')
        self.assertEqual(fake.command[1], '-I')
        voice_owner.close()
        self.assertEqual(fake.killed, 1)

    def test_short_phrases_ask_a_little_less(self):
        self.install()
        fake = FakeModel()
        with self.run_with(fake):
            voice_owner.enroll(self.root, self.data, wav(20))
            fake.vector = [0.4, (1 - 0.16) ** 0.5] + [0.0] * 62  # semelhança 0,40
            fake.voiced = 3.0
            self.assertFalse(voice_owner.verify(self.root, self.data, wav(3))['match'])
            fake.voiced = 1.2
            short = voice_owner.verify(self.root, self.data, wav(1.2))
            self.assertEqual((short['match'], short['short']), (True, True))
            fake.voiced = 0.2
            none = voice_owner.verify(self.root, self.data, wav(0.5))
            self.assertEqual((none['match'], none['score']), (False, 0.0))

    def test_enroll_refuses_little_or_inconsistent_speech(self):
        self.install()
        with self.run_with(FakeModel(voiced=4.0)), self.assertRaisesRegex(OwnerError, 'pouca fala'):
            voice_owner.enroll(self.root, self.data, wav(6))
        self.assertIsNone(voice_owner.load_profile(self.data))
        with self.assertRaisesRegex(OwnerError, 'Não ouvi nada'):
            voice_owner.enroll(self.root, self.data, wav(6, amplitude=10))

    def test_verify_needs_a_taught_voice_and_the_same_model(self):
        self.install()
        with self.assertRaisesRegex(OwnerError, 'não ensinaste'):
            voice_owner.verify(self.root, self.data, wav(2))
        with self.run_with(FakeModel()):
            voice_owner.enroll(self.root, self.data, wav(20))
        voice_owner.close()
        self.install('modelo-b')
        status = voice_owner.status(self.root, self.data)
        self.assertEqual((status['enrolled'], status['stale']), (False, True))
        with self.run_with(FakeModel()), self.assertRaisesRegex(OwnerError, 'mudou'):
            voice_owner.verify(self.root, self.data, wav(2))
        voice_owner.forget(self.data)
        voice_owner.forget(self.data)
        self.assertFalse(voice_owner.status(self.root, self.data)['stale'])

    def test_model_that_does_not_load_is_reported(self):
        self.install()
        with self.run_with(FakeModel(ready=False)), self.assertRaisesRegex(OwnerError, 'não carregou'):
            voice_owner.enroll(self.root, self.data, wav(20))

    def test_broken_profile_counts_as_none(self):
        (self.data / voice_owner.PROFILE_FILE).write_text('{"vector": "x"}', encoding='utf-8')
        self.assertIsNone(voice_owner.load_profile(self.data))


class BridgeTests(Base):
    def setUp(self):
        super().setUp()
        home = Path(self.tmp.name).resolve()
        (home / 'settings').mkdir()
        self.root = home / 'app' / 'Ferramentas'
        self.patches = [patch('config.config_dir', return_value=home / 'settings'), patch('config.application_root', return_value=home / 'app')]
        for item in self.patches:
            item.start()
        config.save_config(config.default_config())
        self.app = api.Api()

    def tearDown(self):
        self.app._lsp.close()
        self.app._mcp.close()
        self.app._folder_tools.close()
        for item in reversed(self.patches):
            item.stop()
        super().tearDown()

    def test_bridge_teaches_checks_and_forgets_the_voice(self):
        audio = base64.b64encode(wav(20)).decode('ascii')
        self.assertEqual(self.app.get_voice_input()['owner']['reason'], voice_owner.MISSING)
        self.assertEqual(self.app.enroll_owner_voice(audio), dict(ok=False, error=voice_owner.MISSING))
        self.assertFalse(self.app.enroll_owner_voice('não é base64!')['ok'])
        self.install()
        fake = FakeModel()
        with self.run_with(fake):
            taught = self.app.enroll_owner_voice(audio)
            self.assertTrue(taught['ok'], taught)
            self.assertTrue(taught['owner']['enrolled'])
            self.assertTrue(taught['preferences']['voice_owner_only'], 'ensinar liga «só a minha voz»')
            fake.voiced = 2.5
            self.assertEqual(self.app.verify_owner_voice(audio)['match'], True)
            fake.vector = OTHER
            other = self.app.verify_owner_voice(audio)
            self.assertEqual((other['ok'], other['match']), (True, False))
            self.assertTrue(self.app.set_preference('voice_owner_level', 'exigente')['ok'])
            self.assertFalse(self.app.set_preference('voice_owner_level', 'máximo')['ok'])
            fake.vector = [0.5, 0.75 ** 0.5] + [0.0] * 62  # 0,50: passa no normal, não no exigente
            self.assertEqual(self.app.verify_owner_voice(audio)['match'], False)
            self.app.set_preference('voice_reply', False)
            self.assertEqual(fake.killed, 1, 'desligar a conversa fecha o modelo')
        gone = self.app.forget_owner_voice()
        self.assertEqual((gone['ok'], gone['owner']['enrolled'], gone['preferences']['voice_owner_only']), (True, False, False))
        self.assertFalse(self.app.verify_owner_voice(audio)['ok'])


if __name__ == '__main__':
    unittest.main()
