"""0.7.49: «ligar sozinho quando a app abre» no acesso remoto — a preferência guarda-se, só liga quem a marcou, e nada disto abre portas na rede durante o ensaio."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import api_system  # noqa: E402
import config  # noqa: E402
import keep_awake  # noqa: E402
from remote_control_fake import build  # noqa: E402


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {"preferences": {}}
        for name, value in (("load_config", lambda: self.cfg), ("save_config", lambda cfg: setattr(self, "saved", cfg))):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        _fake, self.remote = build()
        real = self.remote.start
        self.remote.start = lambda: real(0, "127.0.0.1")  # nunca 0.0.0.0 num ensaio
        self.addCleanup(self.remote.stop)
        self.api = api_system.SystemApi.__new__(api_system.SystemApi)
        self.api._remote_control = self.remote
        self.api._keep_awake = keep_awake.KeepAwake(lambda flags: 0)  # nada é pedido ao Windows verdadeiro
        self.addCleanup(self.api._keep_awake.set, False)

    def test_off_by_default_and_app_start_opens_nothing(self):
        state = self.api.get_remote_control()
        self.assertEqual((state["ok"], state["running"], state["autostart"]), (True, False, False))
        self.assertFalse(self.api._remote_autostart())
        self.assertFalse(self.remote.running())

    def test_choice_is_saved_without_switching_anything_now(self):
        state = self.api.set_remote_autostart(True)
        self.assertEqual((state["ok"], state["autostart"], state["running"]), (True, True, False))
        self.assertIs(self.saved["preferences"]["remote_autostart"], True)
        self.assertIs(self.api.set_remote_autostart(0)["autostart"], False)
        self.assertIs(self.saved["preferences"]["remote_autostart"], False)

    def test_marked_then_the_next_app_start_turns_it_on(self):
        self.api.set_remote_autostart(True)
        self.assertTrue(self.api._remote_autostart())
        state = self.api.get_remote_control()
        self.assertEqual((state["running"], state["autostart"], bool(state["code"])), (True, True, True))
        # desligar à mão nesta sessão não mexe na escolha guardada
        stopped = self.api.stop_remote_control()
        self.assertEqual((stopped["running"], stopped["autostart"]), (False, True))

    def test_a_port_that_cannot_open_never_breaks_the_app_start(self):
        self.cfg["preferences"]["remote_autostart"] = True

        def broken():
            raise OSError("sem porta")
        self.remote.start = broken
        self.assertFalse(self.api._remote_autostart())

    def test_unreadable_settings_never_break_the_app_start(self):
        with patch.object(config, "load_config", side_effect=ValueError("config estragada")):
            self.assertFalse(self.api._remote_autostart())


if __name__ == "__main__":
    unittest.main()
