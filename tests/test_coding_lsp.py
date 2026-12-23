"""Tabela de servidores LSP: que servidor trata cada ficheiro e o que se responde quando não há servidor.

Não arranca servidores verdadeiros; isso é o ``tests/lsp_languages_real_smoke.py``.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coding_lsp
from coding_lsp import SERVERS, LanguageServers, kind_for


class FakeProcess:
    def poll(self):
        return None


class FakeClient:
    created = []

    def __init__(self, command, workspace, kind, extra_env=None):
        self.command, self.workspace, self.kind, self.process, self.closed, self.extra_env = command, workspace, kind, FakeProcess(), False, extra_env
        FakeClient.created.append(self)

    def diagnose(self, path, timeout):
        return dict(path=str(path), server=self.kind, status='complete', diagnostics=[])

    def navigate(self, path, action, line, column):
        return dict(status='complete', server=self.kind, action=action, results=[])

    def close(self):
        self.closed = True


class ServerTableTests(unittest.TestCase):
    def test_every_extension_has_one_server_and_a_language_id(self):
        seen = {}
        for kind, server in SERVERS.items():
            self.assertTrue(('node' in server) != ('path' in server), kind)
            self.assertTrue(server['label'] and isinstance(server['args'], list), kind)
            for ext, language in server['languages'].items():
                self.assertEqual(ext, ext.lower())
                self.assertNotIn(ext, seen, 'a extensão %s está em dois servidores' % ext)
                seen[ext] = kind
                self.assertTrue(language)
        cases = {'a.py': 'python', 'a.PYI': 'python', 'a.tsx': 'typescript', 'a.cjs': 'typescript', 'index.HTML': 'html', 'a.scss': 'css', 'package.json': 'json',
                 'run.sh': 'bash', 'ci.yml': 'yaml', 'a.php': 'php', 'lib.rs': 'rust', 'a.hpp': 'cpp', 'a.c': 'cpp',
                 'jogo.lua': 'lua', 'LEIA-ME.md': 'markdown', 'pyproject.toml': 'toml', 'Program.cs': 'csharp', 'Jogo.java': 'java', 'main.go': 'go',
                 'Dockerfile': 'docker', 'containerfile': 'docker', 'api.dockerfile': 'docker'}
        for name, kind in cases.items():
            self.assertEqual(kind_for(name), kind, name)
        for name in ('notas.txt', 'Makefile', 'foto.png', 'a.kt', 'Dockerfile.txt'):
            self.assertIsNone(kind_for(name), name)
        self.assertEqual(coding_lsp.LANGUAGE_IDS['.h'], 'c')
        self.assertEqual(coding_lsp.LANGUAGE_IDS['.sh'], 'shellscript')

    def test_original_two_servers_keep_their_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node = root / 'Ferramentas/REA/runtime/node-v24.22.1-win-x64/node.exe'
            node.parent.mkdir(parents=True)
            node.write_bytes(b'')
            modules = root / 'Ferramentas/_Runtime/lsp/node_modules'
            for rel in ('pyright/langserver.index.js', 'typescript-language-server/lib/cli.mjs'):
                (modules / rel).parent.mkdir(parents=True)
                (modules / rel).write_text('')
            with patch('config.application_root', return_value=root), patch('shutil.which', return_value=None):
                servers = LanguageServers()
                self.assertEqual(servers.command('python'), [str(node), str(modules / 'pyright/langserver.index.js'), '--stdio'])
                self.assertEqual(servers.command('typescript'), [str(node), str(modules / 'typescript-language-server/lib/cli.mjs'), '--stdio'])
                self.assertIsNone(servers.command('html'), 'pacote por instalar')
                self.assertIsNone(servers.command('rust'))
                self.assertEqual(servers.installed_extensions(), {'.py', '.pyi', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'})
                status = {row['name']: row for row in servers.status()}
                self.assertEqual(list(status), list(SERVERS))
                self.assertTrue(status['python']['installed'] and not status['python']['connected'])
                self.assertEqual((status['php']['installed'], status['php']['source']), (False, 'bundled'))
                self.assertEqual((status['rust']['installed'], status['rust']['source'], status['rust']['executable']), (False, 'path', 'rust-analyzer'))

    def test_path_servers_are_used_only_when_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / 'lib.rs'
            source.write_text('fn main() {}\n')
            FakeClient.created = []
            with patch('config.application_root', return_value=root / 'app'), patch.object(coding_lsp, 'Client', FakeClient):
                servers = LanguageServers()
                with patch('shutil.which', return_value=None):
                    missing = servers.diagnose(root, source)
                    self.assertEqual(missing['status'], 'unavailable')
                    self.assertIn('rust-analyzer', missing['message'])
                    self.assertIn('PATH', missing['message'])
                    self.assertEqual(FakeClient.created, [])
                    self.assertEqual(servers.installed_extensions(), set())
                found = lambda name: 'C:/rust/bin/rust-analyzer.exe' if name == 'rust-analyzer' else None  # noqa: E731
                with patch('shutil.which', side_effect=found):
                    self.assertEqual(servers.diagnose(root, source)['server'], 'rust')
                    self.assertEqual(FakeClient.created[0].command, ['C:/rust/bin/rust-analyzer.exe'])
                    self.assertEqual(servers.navigate(root, source, 'symbols')['server'], 'rust')
                    self.assertEqual(len(FakeClient.created), 1, 'o mesmo workspace e linguagem reutilizam o processo')
                    self.assertEqual(servers.installed_extensions(), {'.rs'})
                    self.assertTrue(next(row for row in servers.status() if row['name'] == 'rust')['connected'])
                servers.close()
                self.assertTrue(FakeClient.created[0].closed)

    def test_unsupported_outside_workspace_and_missing_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'projeto').mkdir()
            with patch('config.application_root', return_value=root / 'app'), patch('shutil.which', return_value=None):
                servers = LanguageServers()
                other = servers.diagnose(root / 'projeto', root / 'projeto' / 'notas.txt')
                self.assertEqual(other['status'], 'unsupported')
                for word in ('Python', 'HTML', 'CSS', 'JSON', 'Bash', 'YAML', 'PHP', 'Dockerfile', 'C/C++', 'Rust', 'Lua', 'Markdown', 'TOML', 'C#', 'Java', 'Go'):
                    self.assertIn(word, other['message'])
                self.assertEqual(servers.diagnose(root / 'projeto', root / 'projeto' / 'a.css'), dict(path=str(root / 'projeto' / 'a.css'), status='unavailable', diagnostics=[], message='Servidor LSP não instalado.'))
                with self.assertRaises(ValueError):
                    servers.diagnose(root / 'projeto', root / 'fora.css')

    def test_results_say_what_the_server_does_not_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            which = {'shellcheck': None}
            found = lambda name: which.get(name, 'C:/bin/' + name)  # noqa: E731
            with patch('config.application_root', return_value=root / 'app'), patch.object(coding_lsp, 'Client', FakeClient), \
                    patch.object(LanguageServers, 'command', return_value=['servidor']), patch('shutil.which', side_effect=found):
                servers = LanguageServers()
                bash = servers.diagnose(root, root / 'run.sh')
                self.assertIn('shellcheck', bash['limits'])
                self.assertIn('NÃO significa', bash['limits'])
                which['shellcheck'] = 'C:/bin/shellcheck.exe'
                self.assertNotIn('limits', servers.diagnose(root, root / 'run.sh'))
                self.assertIn('estrutura do HTML', servers.diagnose(root, root / 'a.html')['limits'])
                self.assertIn('não são descarregados', servers.diagnose(root, root / 'a.json')['limits'])
                self.assertIn('esquema', servers.diagnose(root, root / 'a.yml')['limits'])
                for name in ('a.py', 'a.ts', 'a.css', 'a.php'):
                    self.assertNotIn('limits', servers.diagnose(root, root / name), name)
                self.assertNotIn('limits', servers.navigate(root, root / 'run.sh', 'symbols'))
                servers.close()

    def test_no_more_than_six_servers_stay_alive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            FakeClient.created = []
            with patch('config.application_root', return_value=root / 'app'), patch.object(coding_lsp, 'Client', FakeClient), \
                    patch.object(LanguageServers, 'command', return_value=['servidor']), patch('shutil.which', return_value='x'):
                servers = LanguageServers()
                for name in ('a.py', 'a.ts', 'a.html', 'a.css', 'a.json', 'a.sh', 'a.yaml', 'a.php'):
                    servers.diagnose(root, root / name)
                self.assertEqual(len(servers.clients), 6)
                self.assertEqual([client.kind for client in FakeClient.created if client.closed], ['python', 'typescript'])
                servers.close()

    def test_settings_keep_network_and_telemetry_off(self):
        settings = coding_lsp.Client.settings(None)
        self.assertIs(settings['intelephense']['telemetry']['enabled'], False)
        self.assertIs(settings['yaml']['schemaStore']['enable'], False)
        self.assertEqual(settings['telemetry']['telemetryLevel'], 'off')
        self.assertEqual(settings['python']['analysis']['typeCheckingMode'], 'basic', 'o que já existia não mudou')


class MoreLanguagesTests(unittest.TestCase):
    """Servidores da 0.7.42: instalados pela lista de ferramentas em Ferramentas/<pasta>/app, mais o que cada um precisa no PC."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        coding_lsp._FOUND.clear()
        coding_lsp._JAVA.clear()
        self.addCleanup(coding_lsp._FOUND.clear)
        self.addCleanup(coding_lsp._JAVA.clear)

    def put(self, relative):
        target = self.root / 'Ferramentas' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'')
        coding_lsp._FOUND.clear()
        return str(target)

    def test_tool_servers_are_found_in_their_folder_without_the_path(self):
        lua, marksman, taplo = self.put('LuaLS/app/bin/lua-language-server.exe'), self.put('Marksman/app/marksman.exe'), self.put('Taplo/app/taplo.exe')
        with patch('config.application_root', return_value=self.root), patch('shutil.which', return_value=None):
            servers = LanguageServers()
            self.assertEqual(servers.command('lua'), [lua])
            self.assertEqual(servers.command('markdown'), [marksman, 'server'])
            self.assertEqual(servers.command('toml'), [taplo, 'lsp', 'stdio'])
            # o Markdown não entra nos diagnósticos automáticos depois de cada edição: seria ruído em cada nota escrita
            self.assertEqual(servers.installed_extensions(), {'.lua', '.toml'})
            self.assertTrue({row['name']: row['installed'] for row in servers.status()}['markdown'])

    def test_missing_server_says_what_to_install_and_what_the_pc_needs(self):
        (self.root / 'p').mkdir()
        with patch('config.application_root', return_value=self.root), patch('shutil.which', return_value=None), patch.dict('os.environ', {'JAVA_HOME': ''}):
            servers = LanguageServers()
            for name, words in {'a.lua': ('lua-language-server', 'Lua'), 'A.cs': ('OmniSharp', '.NET SDK'), 'A.java': ('Eclipse JDT', 'Java 21'), 'a.go': ('gopls', 'Go')}.items():
                result = servers.diagnose(self.root / 'p', self.root / 'p' / name)
                self.assertEqual(result['status'], 'unavailable', name)
                for word in words:
                    self.assertIn(word, result['message'], name)

    def test_csharp_and_go_need_more_than_the_server(self):
        omni, gopls = self.put('OmniSharp/app/OmniSharp.exe'), self.put('Gopls/app/gopls.exe')
        with patch('config.application_root', return_value=self.root):
            servers = LanguageServers()
            with patch('shutil.which', return_value=None):
                self.assertIsNone(servers.command('csharp'), 'sem o dotnet o OmniSharp não analisa nada')
                self.assertIsNone(servers.command('go'), 'sem o go o gopls não analisa nada')
                self.assertEqual(servers.extra_env('go'), {})
            with patch('shutil.which', side_effect=lambda name: 'C:/dotnet/dotnet.exe' if name == 'dotnet' else None):
                self.assertEqual(servers.command('csharp'), [omni, '-lsp', '--encoding', 'utf-8'])
                self.assertEqual(servers.extra_env('csharp')['DOTNET_CLI_TELEMETRY_OPTOUT'], '1')
            go = self.put('Go/app/go/bin/go.exe')
            with patch('shutil.which', return_value=None):
                self.assertEqual(servers.command('go'), [gopls])
                env = servers.extra_env('go')
                self.assertEqual(env['PATH'], str(Path(go).parent))
                # o gopls não vai à Internet buscar módulos nem outra versão do Go
                self.assertEqual((env['GOPROXY'], env['GOTOOLCHAIN'], env['GOTELEMETRY']), ('off', 'local', 'off'))

    def test_java_runs_with_a_recent_java_and_writes_only_to_the_temp_folder(self):
        jar = self.put('JDTLS/app/plugins/org.eclipse.equinox.launcher_1.8.0.v1.jar')
        self.put('JDTLS/app/config_win/config.ini')
        java = self.put('ClassRevive/runtime/jdk/bin/java.exe')
        answers = {'25': 'openjdk version "25.0.4" 2026-07-21', '17': 'openjdk version "17.0.9"', '8': 'java version "1.8.0_292"'}
        for version, expected in (('8', None), ('17', None), ('25', java)):
            coding_lsp._JAVA.clear()
            done = type('Done', (), dict(stderr=answers[version], stdout=''))()
            with patch('config.application_root', return_value=self.root), patch('shutil.which', return_value=None), patch.dict('os.environ', {'JAVA_HOME': ''}), \
                    patch.object(coding_lsp.subprocess, 'run', return_value=done):
                self.assertEqual(coding_lsp.java_version(java), int(version))
                command = LanguageServers().command('java', self.root / 'projecto')
            if not expected:
                self.assertIsNone(command, 'Java %s é antigo para o Eclipse JDT' % version)
                continue
            self.assertEqual(command[0], java)
            self.assertEqual(command[command.index('-jar') + 1], jar)
            self.assertIn('-Dosgi.sharedConfiguration.area=' + str(Path(jar).parent.parent / 'config_win'), command)
            self.assertIn('-Dosgi.sharedConfiguration.area.readOnly=true', command)
            temp = Path(tempfile.gettempdir()) / 'meistercode-lsp' / 'jdtls'
            for flag in ('-configuration', '-data'):
                self.assertTrue(Path(command[command.index(flag) + 1]).is_relative_to(temp), flag + ' fora da pasta temporária')

    def test_bash_warning_goes_away_with_the_shellcheck_tool(self):
        with patch('config.application_root', return_value=self.root), patch('shutil.which', return_value=None):
            self.assertIn('shellcheck', coding_lsp.limits('bash'))
            found = self.put('ShellCheck/app/shellcheck.exe')
            self.assertEqual(coding_lsp.shellcheck(), found)
            self.assertFalse(coding_lsp.limits('bash'))
            self.assertIn('.marksman.toml', coding_lsp.limits('markdown'))

    def test_dockerfile_is_recognised_by_name(self):
        node = self.root / 'node.exe'
        node.write_bytes(b'')
        modules = self.root / 'Ferramentas/_Runtime/lsp/node_modules'
        entry = modules / SERVERS['docker']['node']
        entry.parent.mkdir(parents=True)
        entry.write_text('')
        with patch('config.application_root', return_value=self.root), patch('folder_tools.node_runtime', return_value=node):
            servers = LanguageServers()
            self.assertEqual(servers.command('docker'), [str(node), str(entry), '--stdio'])
            self.assertEqual(servers.installed_names(), {'dockerfile', 'containerfile'})
        self.assertEqual(coding_lsp.language_id('C:/p/Dockerfile'), 'dockerfile')
        self.assertEqual(coding_lsp.language_id('C:/p/a.lua'), 'lua')
        self.assertEqual(coding_lsp.language_id('C:/p/notas.txt'), 'plaintext')

    def test_no_server_sends_telemetry_and_slow_ones_get_more_time(self):
        settings = coding_lsp.Client.settings(type('C', (), {})())
        self.assertFalse(settings['Lua']['telemetry']['enable'])
        self.assertFalse(settings['java']['telemetry']['enabled'])
        self.assertFalse(settings['evenBetterToml']['schema']['enabled'])
        # o taplo pede o catálogo de esquemas antes de ler a configuração: o pedido é desviado para uma porta local fechada
        toml = LanguageServers().extra_env('toml')
        self.assertEqual({toml[name] for name in ('HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY')}, {'http://127.0.0.1:9'})
        self.assertGreaterEqual(SERVERS['java']['start'], 60)
        self.assertGreaterEqual(SERVERS['csharp']['start'], 60)
        self.assertTrue(SERVERS['csharp']['unversioned'], 'o OmniSharp publica sempre a versão 0')
        self.assertFalse(SERVERS['markdown']['auto'])


if __name__ == '__main__':
    unittest.main()
