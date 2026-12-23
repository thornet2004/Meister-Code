"""0.7.50: «Verificar ligação» do acesso remoto e «Abrir com o Windows» — sem tocar na firewall, na rede nem no registo verdadeiros."""
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import api_system  # noqa: E402
import config  # noqa: E402
import keep_awake  # noqa: E402
import remote_diagnosis  # noqa: E402
import windows_startup  # noqa: E402
from remote_control_fake import build  # noqa: E402

URL = 'http://192.0.2.10:8765/'
ON = dict(running=True, port=8765, urls=[URL])


def system(category='Private', rules=(), firewall_on=True):
    return dict(networks=[dict(name='Casa', category=category)],
                firewall=[dict(name=name, enabled=str(firewall_on)) for name in ('Domain', 'Private', 'Public')],
                rules=[dict(name='MeisterCode', enabled='True', action=action, profile=profile) for action, profile in rules])


def levels(checks):
    return [item['level'] for item in checks]


class AssessTests(unittest.TestCase):
    def check(self, facts, status=ON):
        return remote_diagnosis.assess(status, facts)

    def test_switched_off_is_the_first_and_only_thing_said(self):
        checks = self.check(dict(reach={}, system=system()), dict(running=False, port=0, urls=[]))
        self.assertEqual(levels(checks), ['bad'])
        self.assertIn('Ligar sozinho quando a app abre', checks[0]['text'])

    def test_no_network_address(self):
        checks = self.check(dict(reach={}, system=system()), dict(running=True, port=8765, urls=[]))
        self.assertEqual(levels(checks), ['ok', 'bad'])

    def test_all_fine_on_a_private_network_points_to_the_phone_side(self):
        checks = self.check(dict(reach={URL: True}, system=system(rules=[('Allow', 'Private')])))
        self.assertEqual(levels(checks), ['ok', 'ok', 'ok', 'ok'])
        self.assertIn('rede de convidados', checks[-1]['text'])

    def test_rule_for_another_kind_of_network_does_not_count(self):
        checks = self.check(dict(reach={URL: True}, system=system(category='Public', rules=[('Allow', 'Domain, Private')])))
        self.assertEqual(levels(checks), ['ok', 'ok', 'bad', 'warn'])
        self.assertIn('não tem nenhuma regra', checks[2]['text'])
        self.assertIn('Pública', checks[2]['text'])

    def test_block_rule_wins_over_an_allow_rule(self):
        checks = self.check(dict(reach={URL: True}, system=system(rules=[('Allow', 'Any'), ('Block', 'Private')])))
        self.assertEqual(levels(checks)[2], 'bad')
        self.assertIn('BLOQUEAR', checks[2]['text'])

    def test_disabled_rules_are_ignored_and_firewall_off_is_fine(self):
        facts = system()
        facts['rules'] = [dict(name='x', enabled='False', action='Allow', profile='Any')]
        self.assertEqual(levels(self.check(dict(reach={URL: True}, system=facts)))[2], 'bad')
        self.assertEqual(levels(self.check(dict(reach={URL: True}, system=system(firewall_on=False)))), ['ok', 'ok', 'ok', 'ok'])

    def test_public_network_is_flagged_even_when_it_works(self):
        checks = self.check(dict(reach={URL: True}, system=system(category='Public', rules=[('Allow', 'Public')])))
        self.assertEqual(levels(checks), ['ok', 'ok', 'ok', 'warn', 'ok'])

    def test_app_not_answering_and_unreadable_system(self):
        checks = self.check(dict(reach={URL: False}, system=None))
        self.assertEqual(levels(checks), ['ok', 'bad', 'warn'])


class CollectTests(unittest.TestCase):
    def test_powershell_single_items_become_lists_and_the_program_goes_by_environment(self):
        seen = {}

        def run(command, **options):
            seen.update(command=command, env=options['env'])
            return types.SimpleNamespace(stdout=json.dumps(dict(networks=dict(name='Casa', category='Private'), firewall=[], rules=None)))
        with patch.object(remote_diagnosis.shutil, 'which', return_value='powershell.exe'):
            facts = remote_diagnosis.system_facts(run)
        self.assertEqual(facts, dict(networks=[dict(name='Casa', category='Private')], firewall=[], rules=[]))
        self.assertEqual(seen['env']['MEISTERCODE_PROGRAM'], sys.executable)
        self.assertNotIn(sys.executable, ' '.join(seen['command']))

    def test_rubbish_or_failure_reads_as_unknown(self):
        def rubbish(*_a, **_k):
            return types.SimpleNamespace(stdout='isto não é JSON')

        def broken(*_a, **_k):
            raise OSError('sem powershell')
        with patch.object(remote_diagnosis.shutil, 'which', return_value='powershell.exe'):
            self.assertIsNone(remote_diagnosis.system_facts(rubbish))
            self.assertIsNone(remote_diagnosis.system_facts(broken))

    def test_reach_asks_the_real_server_on_this_machine(self):
        _api, remote = build()
        port = remote.start(0, '127.0.0.1')['port']
        self.addCleanup(remote.stop)
        good, bad = 'http://127.0.0.1:%d/' % port, 'http://127.0.0.1:9/'
        self.assertEqual(remote_diagnosis.reach([good, bad], timeout=2), {good: True, bad: False})


class FakeRegistry:
    """O bocadinho do ``winreg`` que o módulo usa, em memória."""
    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ = 'HKCU', 1, 2, 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def OpenKey(self, *_a):
        return self._Key()

    CreateKeyEx = OpenKey

    def QueryValueEx(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], 1

    def SetValueEx(self, _key, name, _zero, _kind, value):
        self.values[name] = value

    def DeleteValue(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRegistry()
        patcher = patch.object(windows_startup, 'winreg', self.registry)
        patcher.start()
        self.addCleanup(patcher.stop)

    def installed(self, path=r'C:\Program Files\Meister IA IDE\Studio de Media.exe'):
        return patch.multiple(windows_startup.sys, frozen=True, executable=path, create=True)

    def test_in_development_it_is_not_offered_and_refuses(self):
        self.assertEqual(windows_startup.status(), dict(available=False, on=False))
        with self.assertRaises(OSError):
            windows_startup.set_on(True)
        self.assertEqual(self.registry.values, {})

    def test_installed_app_goes_in_and_out_of_the_run_key(self):
        with self.installed():
            self.assertEqual(windows_startup.status(), dict(available=True, on=False))
            self.assertEqual(windows_startup.set_on(True), dict(available=True, on=True))
            self.assertEqual(self.registry.values, {'MeisterCode': r'"C:\Program Files\Meister IA IDE\Studio de Media.exe"'})
            self.assertEqual(windows_startup.set_on(False), dict(available=True, on=False))
            self.assertEqual(windows_startup.set_on(False), dict(available=True, on=False))  # tirar duas vezes não falha
            self.assertEqual(self.registry.values, {})

    def test_an_entry_for_another_copy_of_the_app_does_not_count_as_on(self):
        self.registry.values['MeisterCode'] = r'"D:\antiga\Studio de Media.exe"'
        with self.installed():
            self.assertFalse(windows_startup.status()['on'])
            self.assertTrue(windows_startup.set_on(True)['on'])


class BridgeTests(unittest.TestCase):
    def setUp(self):
        for name, value in (('load_config', lambda: {'preferences': {}}), ('save_config', lambda cfg: None)):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        registry = patch.object(windows_startup, 'winreg', FakeRegistry())
        registry.start()
        self.addCleanup(registry.stop)
        _fake, self.remote = build()
        self.addCleanup(self.remote.stop)
        self.api = api_system.SystemApi.__new__(api_system.SystemApi)
        self.api._remote_control = self.remote
        self.api._keep_awake = keep_awake.KeepAwake(lambda flags: 0)  # nada é pedido ao Windows verdadeiro

    def test_state_says_whether_startup_is_possible_and_setting_it_fails_cleanly_in_development(self):
        self.assertEqual(self.api.get_remote_control()['startup'], dict(available=False, on=False))
        answer = self.api.set_windows_startup(True)
        self.assertEqual((answer['ok'], 'instalada' in answer['error']), (False, True))

    def test_diagnosis_runs_with_the_server_state_and_reports_checks(self):
        with patch.object(remote_diagnosis, 'collect', return_value=dict(reach={}, system=None)) as collect:
            answer = self.api.diagnose_remote_control()
        self.assertEqual((answer['ok'], levels(answer['checks'])), (True, ['bad']))
        self.assertFalse(collect.call_args[0][0]['running'])


if __name__ == '__main__':
    unittest.main()
