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
        self.assertIn('nome esperado', rows['SemFicheiro']['motivo'])
        self.assertIn('npm-ci', rows['Presa']['motivo'])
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
