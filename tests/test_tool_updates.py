"""Procurar versões novas no GitHub e preparar a atualização (``tool_updates.py``), sem rede:
a API do GitHub e os downloads são substituídos por dados locais."""
import json
import unittest
from unittest.mock import patch

import tool_installer
import tool_updates
from test_tool_installer import Base, make_zip, sha, tool
from tool_installer import Installer, tool_status, with_extra
from tool_requests import NotFound

OLD, NEW = 'a' * 40, 'b' * 40


class UpdatesTests(Base):
    def setUp(self):
        super().setUp()
        self.api = {}
        tool_updates._CACHE.clear()
        self.asked = []
        self.token = ''
        for target, value in ((tool_updates, self.get), ):
            item = patch.object(target, '_get', side_effect=value)
            item.start()
            self.addCleanup(item.stop)
        item = patch.object(tool_installer, 'github_token', side_effect=lambda: self.token)
        item.start()
        self.addCleanup(item.stop)

    def get(self, path):
        self.asked.append(path)
        if path not in self.api:
            raise NotFound('404 ' + path)
        if isinstance(self.api[path], Exception):
            raise self.api[path]
        return self.api[path]

    # ------------------------------------------------------------------ ajudas
    def release_step(self, repo, tag, name, data, **extra):
        url = 'https://github.com/%s/releases/download/%s/%s' % (repo, tag, name)
        self.served[url] = data
        return dict(dict(action='copy', what='programa ' + tag, url=url, sha256=sha(data), bytes=len(data), file=name, to=extra.pop('to', 'app/tool.exe')), **extra)

    def source_step(self, repo, commit, data):
        url = 'https://codeload.github.com/%s/zip/%s' % (repo, commit)
        self.served[url] = data
        return dict(action='source', what='código-fonte (commit %s, 2026-01-01)' % commit[:8], url=url, sha256=sha(data), bytes=len(data), file=commit + '.zip',
                    to='source', strip=1, check='source/f.txt', repository=repo, commit=commit)

    def publish(self, repo, tag, assets, digest=True):
        rows = []
        for name, data in assets.items():
            url = 'https://github.com/%s/releases/download/%s/%s' % (repo, tag, name)
            self.served[url] = data
            rows.append(dict(name=name, size=len(data), browser_download_url=url, digest='sha256:' + sha(data) if digest else None))
        self.api['/repos/%s/releases/latest' % repo] = dict(tag_name=tag, published_at='2026-12-20T10:00:00Z', assets=rows)

    def head(self, repo, commit, ref='HEAD'):
        self.api['/repos/%s/commits/%s' % (repo, ref)] = dict(sha=commit, commit=dict(committer=dict(date='2026-12-21T08:00:00Z')))

    def catalog(self, *tools):
        return self.manifest(*tools)

    # ------------------------------------------------------------------ procurar
    def test_check_finds_new_releases_and_commits_and_says_what_cannot_update_alone(self):
        base = self.catalog(
            tool('Rel', [self.release_step('x/rel', 'v1.0.0', 'rel-1.0.0-win64.exe', b'um')], version='1.0.0'),
            tool('Igual', [self.release_step('x/igual', 'v3', 'igual.exe', b'tres')]),
            tool('SemFicheiro', [self.release_step('x/outro', 'v1.0.0', 'outro-x64.exe', b'x')]),
            tool('Fonte', [self.source_step('x/fonte', OLD, make_zip({'r/f.txt': b'v1'}))]),
            tool('Presa', [self.source_step('x/presa', OLD, make_zip({'r/f.txt': b'v1'})), dict(action='run', kind='npm-ci', what='dependências', check='node_modules')]),
            tool('Nucleo', [self.release_step('x/nucleo', 'v1.0.0', 'n-1.0.0.exe', b'n')], group='N'),
            tool('Privada', [dict(action='source-privado', what='privada', repository='x/priv', ref=OLD, file='p.tar.gz', format='tar', strip=1, merge=True, to='.', check='f.txt')], group='A'),
            tool('Fora', [dict(action='copy', what='outro sítio', url='https://example.test/f.exe', sha256=sha(b'f'), bytes=1, file='f.exe', to='app/f.exe')]))
        self.publish('x/rel', 'v1.2', {'rel-1.2-win64.exe': b'dois', 'rel-1.2-linux.tar.gz': b'l'})
        self.publish('x/igual', 'v3', {'igual.exe': b'tres'})
        self.publish('x/outro', 'v2.0.0', {'outro-arm64.exe': b'y', 'outro-amd64.exe': b'z'})
        self.publish('x/nucleo', 'v2.0.0', {'n-2.0.0.exe': b'n2'})
        self.head('x/fonte', NEW)
        self.head('x/presa', NEW)
        found = tool_updates.check(base)
        rows = {row['key']: row for row in found['tools']}
        self.assertFalse(found['limite'])
        self.assertEqual({key: row['estado'] for key, row in rows.items()},
                         dict(Rel='nova', Igual='atual', SemFicheiro='nova', Fonte='nova', Presa='nova', Nucleo='nova', Privada='erro', Fora='sem-verificacao'))
        self.assertEqual((rows['Rel']['atual'], rows['Rel']['nova'], rows['Rel']['pode']), ('v1.0.0', 'v1.2', True))
        self.assertEqual((rows['Fonte']['atual'], rows['Fonte']['nova'], rows['Fonte']['pode']), ('aaaaaaaa', 'bbbbbbbb (2026-12-21)', True))
        self.assertFalse(rows['SemFicheiro']['pode'])
        self.assertIn('escolhe qual', rows['SemFicheiro']['motivo'])
        self.assertEqual(rows['SemFicheiro']['escolher'], [dict(passo=0, ficheiro='outro-x64.exe', opcoes=['outro-amd64.exe', 'outro-arm64.exe'])])
        self.assertEqual((rows['Presa']['pode'], rows['Presa']['corre']), (True, ['npm-ci']), 'atualiza-se, mas avisa que corre programas')
        self.assertEqual((rows['Fonte']['corre'], rows['Nucleo']['corre'], rows['Nucleo']['escolher']), ([], [], []))
        self.assertIn('núcleo', rows['Nucleo']['motivo'])
        self.assertIn('token', rows['Privada']['motivo'])
        self.assertFalse(any('x/priv' in path for path in self.asked), 'sem token não se consulta o repositório privado')
        self.assertFalse(any('example.test' in path for path in self.asked))

    def test_rate_limit_is_reported_and_does_not_break_the_rest(self):
        base = self.catalog(tool('Rel', [self.release_step('x/rel', 'v1', 'rel.exe', b'um')]), tool('Outra', [self.release_step('x/outra', 'v1', 'o.exe', b'o')]))
        self.api['/repos/x/rel/releases/latest'] = tool_updates.RateLimited('limite')
        self.publish('x/outra', 'v1', {'o.exe': b'o'})
        found = tool_updates.check(base)
        self.assertTrue(found['limite'])
        self.assertEqual({row['key']: row['estado'] for row in found['tools']}, dict(Rel='erro', Outra='atual'))

    def test_private_repository_follows_its_head_with_the_token(self):
        self.token = 'segredo'
        priv = tool('Privada', [dict(action='source-privado', what='privada', repository='x/priv', ref=OLD, file='p.tar.gz', format='tar', strip=1, merge=True, to='.', check='f.txt')], version=OLD)
        base = self.catalog(priv)
        self.head('x/priv', NEW)
        row = tool_updates.check(base)['tools'][0]
        self.assertEqual((row['estado'], row['pode']), ('nova', True))
        new = tool_updates.prepare(self.root, None, base, row)
        self.assertEqual((new['steps'][0]['ref'], new['version']), (NEW, NEW))
        self.assertNotIn('segredo', (self.root / tool_installer.UPDATES_NAME).read_text(encoding='utf-8'))

    def test_asking_again_soon_does_not_spend_github_requests(self):
        base = self.catalog(tool('Rel', [self.release_step('x/rel', 'v1', 'rel.exe', b'um')]))
        self.publish('x/rel', 'v2', {'rel.exe': b'dois'})
        first = tool_updates.check(base)['tools'][0]
        again = tool_updates.check(base)['tools'][0]
        self.assertEqual((first['nova'], again['nova'], len(self.asked)), ('v2', 'v2', 1))
        # uma falha (limite, rede) não fica guardada
        tool_updates._CACHE.clear()
        self.api['/repos/x/rel/releases/latest'] = tool_updates.RateLimited('limite')
        self.assertTrue(tool_updates.check(base)['limite'])
        self.publish('x/rel', 'v2', {'rel.exe': b'dois'})
        self.assertEqual(tool_updates.check(base)['tools'][0]['estado'], 'nova')

    # ------------------------------------------------------------------ preparar e instalar
    def test_prepare_then_install_updates_release_and_source_tools(self):
        base = self.catalog(
            tool('Rel', [self.release_step('x/rel', 'v1.0.0', 'rel-1.0.0-win64.exe', b'um', check='app/tool.exe')], version='1.0.0', present='Rel/app/tool.exe'),
            tool('Antiga', [self.release_step('x/antiga', 'v1', 'antiga.exe', b'a1')], version='1'),
            tool('Fonte', [self.source_step('x/fonte', OLD, make_zip({'r/f.txt': b'v1'}))], version='3.0'))
        Installer(self.root, base).run(['Rel', 'Antiga', 'Fonte'])
        self.publish('x/rel', 'v1.2', {'rel-1.2-win64.exe': b'dois'})
        self.publish('x/antiga', 'v2', {'antiga.exe': b'a2'}, digest=False)   # release sem SHA publicado: fixa-se o do ficheiro descarregado
        self.head('x/fonte', NEW)
        self.served['https://codeload.github.com/x/fonte/zip/' + NEW] = make_zip({'r/f.txt': b'v2'})
        found = {row['key']: row for row in tool_updates.check(base)['tools']}
        for key in ('Rel', 'Antiga', 'Fonte'):
            tool_updates.prepare(self.root, None, base, found[key])
        merged = with_extra(base, self.root)
        by_key = {item['key']: item for item in merged['tools']}
        self.assertEqual(merged['extra_errors'], [])
        self.assertEqual((by_key['Rel']['version'], by_key['Rel']['steps'][0]['file'], by_key['Rel']['steps'][0]['publisher_digest']), ('1.2', 'rel-1.2-win64.exe', True))
        self.assertEqual((by_key['Antiga']['steps'][0]['sha256'], by_key['Antiga']['steps'][0]['publisher_digest']), (sha(b'a2'), False))
        self.assertEqual((by_key['Fonte']['version'], by_key['Fonte']['steps'][0]['commit']), ('3.0+bbbbbbbb', NEW))
        self.assertEqual(by_key['Rel']['updated_to'], 'v1.2')
        self.assertEqual({key: tool_status(self.root, by_key[key]) for key in by_key}, dict(Rel='outdated', Antiga='outdated', Fonte='outdated'))
        self.assertEqual((self.root / 'Rel/app/tool.exe').read_bytes(), b'um', 'preparar não toca no que está instalado')
        installer = Installer(self.root, base)
        job = installer.run(['Rel', 'Antiga', 'Fonte'])
        self.assertEqual({row['key']: row['status'] for row in job['results']}, dict(Rel='installed', Antiga='installed', Fonte='installed'))
        self.assertEqual((self.root / 'Rel/app/tool.exe').read_bytes(), b'dois')
        self.assertEqual((self.root / 'Antiga/app/tool.exe').read_bytes(), b'a2')
        self.assertEqual((self.root / 'Fonte/source/f.txt').read_bytes(), b'v2')
        self.assertEqual({key: tool_status(self.root, by_key[key]) for key in by_key}, dict(Rel='installed', Antiga='installed', Fonte='installed'))
        # voltar à versão do catálogo
        self.assertTrue(tool_updates.discard(self.root, 'Rel'))
        self.assertFalse(tool_updates.discard(self.root, 'Rel'))
        self.assertNotIn('updated_to', {item['key']: item for item in with_extra(base, self.root)['tools']}['Rel'])

    def test_a_file_with_another_hash_than_github_published_is_rejected(self):
        base = self.catalog(tool('Rel', [self.release_step('x/rel', 'v1', 'rel.exe', b'um')], present='Rel/app/tool.exe'))
        Installer(self.root, base).run(['Rel'])
        self.publish('x/rel', 'v2', {'rel.exe': b'dois'})
        tool_updates.prepare(self.root, None, base, tool_updates.check(base)['tools'][0])
        self.served['https://github.com/x/rel/releases/download/v2/rel.exe'] = b'trocado'
        job = Installer(self.root, base).run(['Rel'])
        self.assertEqual(job['results'][0]['status'], 'failed')
        self.assertEqual((self.root / 'Rel/app/tool.exe').read_bytes(), b'um', 'a instalação anterior fica')

    # ------------------------------------------------------------------ escolher o ficheiro; passos de instalação
    def test_the_user_picks_the_file_when_its_name_changed(self):
        base = self.catalog(tool('Rel', [self.release_step('x/rel', 'v1', 'bin-x64.zip', make_zip({'a.txt': b'um'}), action='extract', format='zip', to='app', check='app/a.txt')]))
        Installer(self.root, base).run(['Rel'])
        self.publish('x/rel', 'v2', {'bin-win64.zip': make_zip({'a.txt': b'dois'}), 'bin-arm.zip': make_zip({'a.txt': b'arm'}), 'notas.txt': b'n'})
        row = tool_updates.check(base)['tools'][0]
        self.assertEqual((row['pode'], row['escolher'][0]['opcoes']), (False, ['bin-arm.zip', 'bin-win64.zip']))
        for wrong in (None, {'0': 'notas.txt'}, {'0': 'inventado.zip'}):
            with self.assertRaises(tool_installer.InstallError):
                tool_updates.prepare(self.root, None, base, row, choices=wrong)
        tool_updates.prepare(self.root, None, base, row, choices={'0': 'bin-win64.zip'})
        self.assertEqual(Installer(self.root, base).run(['Rel'])['results'][0]['status'], 'installed')
        self.assertEqual((self.root / 'Rel/app/a.txt').read_bytes(), b'dois')

    def test_install_steps_follow_the_new_version_and_run_again(self):
        def source(commit, text):
            url = 'https://codeload.github.com/x/fonte/zip/' + commit
            self.served[url] = make_zip({'fonte-%s/plugin.py' % commit: text})
            return url
        old = make_zip({'fonte-%s/plugin.py' % OLD: b'v1'})
        steps = [dict(action='source', what='código-fonte', url=source(OLD, b'v1'), sha256=sha(old), bytes=len(old), file=OLD + '.zip', to='source',
                      check='source/fonte-%s/plugin.py' % OLD, repository='x/fonte', commit=OLD),
                 dict(action='run', kind='copy-file', what='instalar o plugin', **{'from': 'source/*/plugin.py'}, to='perfil/plugin.py', check='perfil/plugin.py')]
        entry = tool('Fonte', steps, present='Fonte/source/fonte-%s/plugin.py' % OLD)
        base = self.catalog(entry)
        Installer(self.root, base).run(['Fonte'])
        self.assertEqual((self.root / 'Fonte/perfil/plugin.py').read_bytes(), b'v1')
        self.head('x/fonte', NEW)
        source(NEW, b'v2')
        row = tool_updates.check(base)['tools'][0]
        new = tool_updates.prepare(self.root, None, base, row)
        self.assertEqual((new['steps'][0]['check'], new['present']), ('source/fonte-%s/plugin.py' % NEW, 'Fonte/source/fonte-%s/plugin.py' % NEW))
        self.assertEqual(Installer(self.root, base).run(['Fonte'])['results'][0]['status'], 'installed')
        self.assertEqual((self.root / 'Fonte/perfil/plugin.py').read_bytes(), b'v2', 'o passo de instalação repete-se sobre o código novo')
        # os caminhos de um passo que corre programas seguem o commit novo; o resto do passo não muda
        run = dict(action='run', kind='npm-ci', what='dependências', dir='source/fonte-' + OLD, check='source/fonte-%s/node_modules' % OLD, lock_from='installer/x')
        built = tool_updates.build(self.root, dict(entry, steps=[steps[0], run]), dict(row, _changes=row['_changes']))
        self.assertEqual(built['steps'][1], dict(run, dir='source/fonte-' + NEW, check='source/fonte-%s/node_modules' % NEW))
        self.assertTrue(tool_installer._update_allowed(dict(entry, steps=[steps[0], run]), built))
        self.assertFalse(tool_installer._update_allowed(dict(entry, steps=[steps[0], run]), dict(built, steps=[built['steps'][0], dict(built['steps'][1], lock_from='installer/outro')])))

    # ------------------------------------------------------------------ outras origens: PyPI, go.dev, Hugging Face
    def wheel(self, name, version, tags, data, python='>=3.8'):
        file = '%s-%s-%s.whl' % (name, version, tags)
        url = 'https://files.pythonhosted.org/packages/ab/cd/' + file
        self.served[url] = data
        return dict(filename=file, url=url, size=len(data), digests=dict(sha256=sha(data)), packagetype='bdist_wheel', yanked=False, requires_python=python)

    def wheel_step(self, name, version, tags, data):
        item = self.wheel(name, version, tags, data)
        return dict(action='copy', what='pacote ' + name, url=item['url'], sha256=sha(data), bytes=len(data), file=item['filename'], to='wheels/' + item['filename'])

    def test_python_packages_follow_pypi_within_what_the_other_packages_accept(self):
        base = self.catalog(tool('Pacotes', [self.wheel_step('aaa', '1.0', 'py3-none-any', b'a1'), self.wheel_step('bbb', '1.0', 'cp313-cp313-win_amd64', b'b1'),
                                             self.wheel_step('ccc', '1.0', 'py3-none-any', b'c1')], version='1.0'))
        Installer(self.root, base).run(['Pacotes'])
        self.api['https://pypi.org/pypi/aaa/json'] = dict(info=dict(version='2.0', requires_dist=['bbb>=2,<3', 'zzz>=9; extra == "dev"', 'ccc; sys_platform == "nenhum"']), releases={
            '1.0': [self.wheel('aaa', '1.0', 'py3-none-any', b'a1')], '2.0': [self.wheel('aaa', '2.0', 'py3-none-any', b'a2')], '3.0rc1': [self.wheel('aaa', '3.0rc1', 'py3-none-any', b'a3')]})
        self.api['https://pypi.org/pypi/bbb/json'] = dict(info=dict(version='3.0', requires_dist=[]), releases={
            '2.5': [self.wheel('bbb', '2.5', 'cp313-cp313-win_amd64', b'b25'), self.wheel('bbb', '2.5', 'cp312-cp312-win_amd64', b'outro')],
            '2.6': [dict(self.wheel('bbb', '2.6', 'cp313-cp313-win_amd64', b'b26'), yanked=True)], '3.0': [self.wheel('bbb', '3.0', 'cp313-cp313-win_amd64', b'b3')]})
        self.api['https://pypi.org/pypi/bbb/2.5/json'] = dict(info=dict(version='2.5', requires_dist=['aaa>=2']))
        self.api['https://pypi.org/pypi/ccc/json'] = dict(info=dict(version='2.0', requires_dist=[]), releases={
            '2.0': [self.wheel('ccc', '2.0', 'py3-none-any', b'c2', python='<3.0')], '1.5': [self.wheel('ccc', '1.5', 'cp39-abi3-win_amd64', b'c15')]})
        row = tool_updates.check(base)['tools'][0]
        self.assertEqual((row['estado'], row['pode'], row['nova']), ('nova', True, 'aaa 2.0 + bbb 2.5'))
        self.assertEqual(row['atual'], 'aaa 1.0 + bbb 1.0 + ccc 1.0')
        new = tool_updates.prepare(self.root, None, base, row)
        self.assertEqual([step['file'] for step in new['steps']], ['aaa-2.0-py3-none-any.whl', 'bbb-2.5-cp313-cp313-win_amd64.whl', 'ccc-1.0-py3-none-any.whl'])
        self.assertEqual((new['steps'][1]['to'], new['steps'][1]['sha256'], new['steps'][1]['publisher_digest']), ('wheels/bbb-2.5-cp313-cp313-win_amd64.whl', sha(b'b25'), True))
        self.assertEqual(new['version'], '1.0', 'a versão da ferramenta só muda quando é a de um só pacote')
        self.assertEqual(Installer(self.root, base).run(['Pacotes'])['results'][0]['status'], 'installed')
        self.assertEqual((self.root / 'Pacotes/wheels/bbb-2.5-cp313-cp313-win_amd64.whl').read_bytes(), b'b25')
        # pacotes que não batem entre si não se atualizam
        tool_updates._CACHE.clear()
        self.api['https://pypi.org/pypi/bbb/2.5/json'] = dict(info=dict(version='2.5', requires_dist=['aaa<2']))
        row = tool_updates.check(base)['tools'][0]
        self.assertEqual(row['estado'], 'erro')
        self.assertIn('não batem entre si', row['motivo'])

    def test_go_follows_the_newest_stable_release(self):
        old, fresh = make_zip({'go/bin/go.exe': b'1.2.9'}), make_zip({'go/bin/go.exe': b'1.10.0'})
        self.served['https://go.dev/dl/go1.2.9.windows-amd64.zip'] = old
        self.served['https://go.dev/dl/go1.10.0.windows-amd64.zip'] = fresh
        step = dict(action='extract', format='zip', what='Go', url='https://go.dev/dl/go1.2.9.windows-amd64.zip', sha256=sha(old), bytes=len(old), file='go1.2.9.windows-amd64.zip', to='app')
        base = self.catalog(tool('Go', [step], version='1.2.9', present='Go/app/go/bin/go.exe'))
        Installer(self.root, base).run(['Go'])
        self.api['https://go.dev/dl/?mode=json'] = [
            dict(version='go1.11rc1', stable=False, files=[]), dict(version='go1.9.4', stable=True, files=[]),
            dict(version='go1.10.0', stable=True, files=[dict(filename='go1.10.0.linux-amd64.tar.gz', sha256='0' * 64, size=1), dict(filename='go1.10.0.windows-amd64.zip', sha256=sha(fresh), size=len(fresh))])]
        row = tool_updates.check(base)['tools'][0]
        self.assertEqual((row['atual'], row['nova'], row['pode']), ('go1.2.9', 'go1.10.0', True), '1.10 é mais recente do que 1.9')
        new = tool_updates.prepare(self.root, None, base, row)
        self.assertEqual((new['version'], new['steps'][0]['url']), ('1.10.0', 'https://go.dev/dl/go1.10.0.windows-amd64.zip'))
        self.assertEqual(Installer(self.root, base).run(['Go'])['results'][0]['status'], 'installed')
        self.assertEqual((self.root / 'Go/app/go/bin/go.exe').read_bytes(), b'1.10.0')

    def test_a_model_is_new_only_when_the_file_the_tool_uses_changed(self):
        def step(name, data, commit=OLD):
            url = 'https://huggingface.co/o/m/resolve/%s/pt/vo%%C3%%A7/%s' % (commit, name)
            self.served[url] = data
            return dict(action='copy', what='modelo', url=url, sha256=sha(data), bytes=len(data), file=name, to='voices/' + name)
        base = self.catalog(tool('Voz', [step('a.onnx', b'a1'), step('a.json', b'j1'), step('b.onnx', b'b1')], version='1.8.0'))
        Installer(self.root, base).run(['Voz'])
        tree = lambda a, j: [dict(type='file', path='pt/voç/a.onnx', oid='g1', size=130, lfs=dict(oid=sha(a), size=len(a))), dict(type='file', path='pt/voç/a.json', oid=j, size=2),  # noqa: E731
                             dict(type='file', path='pt/voç/b.onnx', oid='g3', size=130, lfs=dict(oid=sha(b'b1'), size=2)), dict(type='directory', path='pt/voç/x')]
        self.api['https://huggingface.co/api/models/o/m'] = dict(sha=NEW)
        self.api['https://huggingface.co/api/models/o/m/tree/%s/pt/vo%%C3%%A7' % OLD] = tree(b'a1', 'git-1')
        self.api['https://huggingface.co/api/models/o/m/tree/%s/pt/vo%%C3%%A7' % NEW] = tree(b'a1', 'git-1')
        self.assertEqual(tool_updates.check(base)['tools'][0]['estado'], 'atual', 'o repositório mexeu, os ficheiros usados não')
        tool_updates._CACHE.clear()
        self.api['https://huggingface.co/api/models/o/m/tree/%s/pt/vo%%C3%%A7' % NEW] = tree(b'a2', 'git-2')
        step('a.onnx', b'a2', NEW)
        step('a.json', b'j2', NEW)
        row = tool_updates.check(base)['tools'][0]
        self.assertEqual((row['estado'], row['pode'], row['nova']), ('nova', True, 'modelo bbbbbbbb'))
        new = tool_updates.prepare(self.root, None, base, row)
        self.assertEqual([(item['url'].split('/')[6][:1], item['sha256'], item.get('publisher_digest')) for item in new['steps']],
                         [('b', sha(b'a2'), True), ('b', sha(b'j2'), False), ('a', sha(b'b1'), None)], 'só mudam os ficheiros que mudaram; o pequeno fixa-se ao descarregar')
        self.assertEqual(new['version'], '1.8.0+bbbbbbbb')
        self.assertEqual(Installer(self.root, base).run(['Voz'])['results'][0]['status'], 'installed')
        self.assertEqual(((self.root / 'Voz/voices/a.onnx').read_bytes(), (self.root / 'Voz/voices/a.json').read_bytes()), (b'a2', b'j2'))

    # ------------------------------------------------------------------ o ficheiro de atualizações não manda mais do que a versão
    def test_prepared_update_is_ignored_when_stale_or_when_it_changes_more_than_the_version(self):
        entry = tool('Rel', [self.release_step('x/rel', 'v1', 'rel.exe', b'um')])
        base = self.catalog(entry, tool('Outra', [self.release_step('x/outra', 'v1', 'o.exe', b'o')]))
        good = dict(entry, version='2', steps=[dict(entry['steps'][0], url='https://github.com/x/rel/releases/download/v2/rel.exe', sha256=sha(b'dois'))])

        def load(new, fingerprint=None):
            rows = dict(Rel=dict(base=fingerprint or tool_installer.fingerprint(entry), tool=new, de='v1', para='v2'))
            self.root.mkdir(parents=True, exist_ok=True)
            (self.root / tool_installer.UPDATES_NAME).write_text(json.dumps(dict(version=1, tools=rows)), encoding='utf-8')
            merged = with_extra(base, self.root)
            return merged['tools'][0], merged['extra_errors']

        self.assertEqual(load(good)[0]['version'], '2')
        # o catálogo mudou desde que foi preparada: vale o catálogo, sem aviso
        self.assertEqual(load(good, fingerprint=['outro'])[0], entry)
        for bad in (dict(good, steps=good['steps'] + [dict(action='run', kind='setup-exe', what='x', check='y')]),                 # acrescenta um programa a correr
                    dict(good, steps=[dict(good['steps'][0], url='https://example.test/rel.exe')]),                                  # descarrega de outro sítio
                    dict(good, steps=[dict(good['steps'][0], url='https://github.com/outro/rel/releases/download/v2/rel.exe')]),     # descarrega de outro repositório
                    dict(good, steps=[dict(good['steps'][0], to='outra/tool.exe')]),                                                # muda de pasta dentro da ferramenta
                    dict(good, steps=[dict(good['steps'][0], strip=2)]),                                                           # muda o modo de instalar
                    dict(good, steps=[dict(good['steps'][0], to='../fora.exe')]),                                                  # escreve noutro sítio
                    dict(good, folder='Outra'), dict(good, key='Outra'), dict(good, group='N')):
            found, errors = load(bad)
            self.assertEqual(found, entry, bad)
            self.assertEqual(len(errors), 1, bad)
        (self.root / tool_installer.UPDATES_NAME).write_text('{estragado', encoding='utf-8')
        self.assertEqual(with_extra(base, self.root)['tools'][0], entry)

    def test_names_and_versions_follow_the_new_release(self):
        assets = [dict(name=name, bytes=1, url='u', sha256='') for name in ('ghidra_12.2_PUBLIC_20261201.zip', 'jdk_x64_windows_21.0.13.1_2.zip', 'jdk_aarch64_windows_21.0.13.1_2.zip')]
        self.assertEqual(tool_updates.match_asset('ghidra_12.1.4_PUBLIC_20260921.zip', [], assets)['name'], 'ghidra_12.2_PUBLIC_20261201.zip')
        self.assertEqual(tool_updates.match_asset('jdk_x64_windows_21.0.13_9.zip', [], assets)['name'], 'jdk_x64_windows_21.0.13.1_2.zip')
        self.assertIsNone(tool_updates.match_asset('whisper-bin-x64.zip', [], assets))
        self.assertEqual(tool_updates.new_version('Ghidra_12.1.4_build', 'Ghidra_12.2_build', '12.1.4'), '12.2')
        self.assertEqual(tool_updates.new_version('v8.0.0', 'v8.1.0', '8.0.0'), '8.1.0')
        self.assertEqual(tool_updates.new_version('2026-11-16', '2026-12-28', '2026-11-16'), '2026-12-28')


if __name__ == '__main__':
    unittest.main()
