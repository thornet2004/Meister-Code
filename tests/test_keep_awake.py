"""0.7.52: «não deixar o PC suspender enquanto o acesso remoto está ligado» — sem pedir nada ao Windows verdadeiro."""
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import api_system  # noqa: E402
import config  # noqa: E402
import keep_awake  # noqa: E402
import windows_startup  # noqa: E402
from remote_control_fake import build  # noqa: E402

HOLD, FREE = keep_awake.ES_CONTINUOUS | keep_awake.ES_SYSTEM_REQUIRED, keep_awake.ES_CONTINUOUS


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, flags):
        self.calls.append((flags, threading.current_thread().name))
        return 0


class KeepAwakeTests(unittest.TestCase):
    def test_asks_once_and_gives_back_on_the_same_thread(self):
        seen = Recorder()
        keeper = keep_awake.KeepAwake(seen)
        self.assertEqual((keeper.available(), keeper.active()), (True, False))
        self.assertTrue(keeper.set(True))
        self.assertTrue(keeper.set(True))  # pedir duas vezes não cria outra thread
        self.assertEqual([flags for flags, _ in seen.calls], [HOLD])
        self.assertFalse(keeper.set(False))
        self.assertFalse(keeper.set(False))
        self.assertEqual([flags for flags, _ in seen.calls], [HOLD, FREE])
        self.assertEqual(len({name for _, name in seen.calls}), 1, 'o pedido e a devolução têm de sair da mesma thread')
        self.assertNotEqual(seen.calls[0][1], threading.current_thread().name)
        self.assertTrue(keeper.set(True))  # e pode voltar a ligar
        keeper.set(False)

    def test_outside_windows_it_just_stays_off(self):
        with patch.object(keep_awake, '_system_setter', return_value=None):
            keeper = keep_awake.KeepAwake()
        self.assertEqual((keeper.available(), keeper.set(True), keeper.active()), (False, False, False))


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {'preferences': {}}
        for target, name, value in ((config, 'load_config', lambda: self.cfg), (config, 'save_config', lambda cfg: None), (windows_startup, 'winreg', None)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        _fake, self.remote = build()
        real = self.remote.start
        self.remote.start = lambda: real(0, '127.0.0.1')
        self.addCleanup(self.remote.stop)
        self.seen = Recorder()
        self.api = api_system.SystemApi.__new__(api_system.SystemApi)
        self.api._remote_control = self.remote
        self.api._keep_awake = keep_awake.KeepAwake(self.seen)
        self.addCleanup(self.api._keep_awake.set, False)

    def flags(self):
        return [flags for flags, _ in self.seen.calls]

    def test_follows_the_remote_access_on_and_off(self):
        state = self.api.get_remote_control()
        self.assertEqual((state['keep_awake'], state['awake'], self.flags()), (True, False, []), 'desligado: não pede nada ao Windows')
        self.assertTrue(self.api.start_remote_control()['awake'])
        self.assertEqual(self.flags(), [HOLD])
        self.assertTrue(self.api.get_remote_control()['awake'])
        self.assertFalse(self.api.stop_remote_control()['awake'])
        self.assertEqual(self.flags(), [HOLD, FREE])

    def test_unticking_releases_at_once_and_is_remembered(self):
        self.api.start_remote_control()
        state = self.api.set_remote_keep_awake(False)
        self.assertEqual((state['keep_awake'], state['awake'], self.cfg['preferences']['remote_keep_awake']), (False, False, False))
        self.assertEqual(self.flags(), [HOLD, FREE])
        self.api.stop_remote_control()
        self.assertFalse(self.api.start_remote_control()['awake'])
        self.assertTrue(self.api.set_remote_keep_awake(True)['awake'])

    def test_autostart_also_asks(self):
        self.cfg['preferences']['remote_autostart'] = True
        self.assertTrue(self.api._remote_autostart())
        self.assertEqual(self.flags(), [HOLD])


if __name__ == '__main__':
    unittest.main()
