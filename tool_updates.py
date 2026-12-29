"""Procurar versões novas das ferramentas na origem de cada uma e preparar a atualização.

O catálogo da app fixa, para cada ferramenta, o endereço e o SHA-256 do que se descarrega. Aqui pergunta-se à
origem de cada ferramenta se há algo mais recente — release ou commit no GitHub, versão no PyPI, versão do Go em
go.dev, commit de um modelo no Hugging Face — e, quando há, prepara-se uma entrada nova (mesmos passos, endereço e
SHA-256 da versão nova), guardada na pasta de dados (``atualizacoes.json``). Quem instala continua a ser o
``tool_installer``, com as mesmas verificações.

De onde vem a confiança na versão nova: é descarregada por HTTPS da mesma origem que o catálogo já indicava; o
SHA-256 é o que essa origem publica para o ficheiro (quando publica) ou o do ficheiro descarregado ao preparar —
e fica fixo a partir daí. Não é uma versão revista por quem fez o catálogo.
"""
import datetime
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath
from urllib.parse import quote, unquote

import tool_installer
import tool_requests
from tool_installer import InstallError
from tool_requests import NotFound

RELEASE_URL = re.compile(r'^https://github\.com/([^/]+)/([^/]+)/releases/download/([^/]+)/([^/]+)$')
SOURCE_URL = re.compile(r'^https://codeload\.github\.com/([^/]+)/([^/]+)/(zip|tar\.gz)/([0-9a-f]{40})$')
PYPI_URL = re.compile(r'^https://files\.pythonhosted\.org/packages/.+/([^/]+\.whl)$')
GO_URL = re.compile(r'^https://go\.dev/dl/go(\d+(?:\.\d+)*)\.([a-z0-9]+-[a-z0-9]+)\.(zip|msi|tar\.gz)$')
HF_URL = re.compile(r'^https://huggingface\.co/([^/]+/[^/]+)/resolve/([0-9a-f]{40})/(.+)$')
WHEEL = re.compile(r'^([A-Za-z0-9_.]+)-([^-]+)-(.+)\.whl$')
DIGEST = re.compile(r'^sha256:([0-9a-f]{64})$')
HEX64 = re.compile(r'^[0-9a-f]{64}$')
QUIET_RUNS = frozenset({'pip-wheels', 'copy-file', 'msi-extract'})   # passos que só desempacotam ou copiam o que foi conferido
SKIP_GROUPS = frozenset({'N'})                                        # o núcleo (Python, Node, 7-Zip) muda com a app, não sozinho
RUN_FIELDS = ('dir', 'check', 'path', 'archive', 'scm_version')       # caminhos de um passo de instalação que levam a versão
MAX_OPTIONS = 60
WORKERS = 6


class RateLimited(InstallError):
    pass


def _get(path: str):
    """Consulta a API do GitHub (caminho) ou outra origem (endereço completo). O token do dono, se houver, só
    segue para o GitHub: o limite sobe de 60 para 5000 por hora e os repositórios privados dele ficam visíveis.
    Substituído nos testes."""
    import requests
    headers = {'Accept': 'application/json', 'User-Agent': 'MeisterCode-tool-installer'}
    github = not path.startswith('https://')
    if github:
        headers['Accept'] = 'application/vnd.github+json'
        token = tool_installer.github_token()
        if token:
            headers['Authorization'] = 'Bearer ' + token
    response = requests.get(tool_requests.API + path if github else path, timeout=30, headers=headers)
    where = 'O GitHub' if github else path.split('/')[2]
    if response.status_code == 404:
        raise NotFound('%s não encontrou: %s' % (where, path))
    if response.status_code == 429 or (github and response.status_code == 403):
        raise RateLimited('%s recusou o pedido (limite de consultas%s).' % (where, '; sem token são 60 por hora' if github else ''))
    if response.status_code == 401:
        raise InstallError('%s recusou o token.' % where)
    if response.status_code != 200:
        raise InstallError('%s respondeu com o código %d.' % (where, response.status_code))
    return response.json()


_CACHE = {}          # pedido -> (hora, resposta): repetir a procura não gasta consultas
CACHE_SECONDS = 20 * 60


def _ask(path: str):
    now = time.monotonic()
    kept = _CACHE.get(path)
    if kept and now - kept[0] < CACHE_SECONDS:
        return kept[1]
    data = _get(path)
    _CACHE[path] = (now, data)
    return data


def _normal(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


# ---------------------------------------------------------------------- o que cada ferramenta segue
def track(tool: dict) -> dict:
    """Os passos de uma ferramenta que têm uma origem onde se pode perguntar pela versão mais recente."""
    releases, sources, private, pypi, go, models = {}, {}, {}, {}, [], {}
    for index, step in enumerate(tool.get('steps', [])):
        action = step.get('action')
        if action == 'source-privado':
            private.setdefault(step['repository'], dict(commit=step['ref'], steps=[]))['steps'].append(index)
            continue
        if action == 'run':
            continue
        url = step.get('url', '')
        found = RELEASE_URL.match(url)
        if found:
            repo = '%s/%s' % found.group(1, 2)
            releases.setdefault(repo, dict(tag=unquote(found.group(3)), steps=[]))['steps'].append(index)
            continue
        found = SOURCE_URL.match(url)
        if found:
            repo = '%s/%s' % found.group(1, 2)
            sources.setdefault(repo, dict(commit=found.group(4), steps=[]))['steps'].append(index)
            continue
        found = PYPI_URL.match(url)
        wheel = WHEEL.match(found.group(1)) if found else None
        if wheel:
            pypi[_normal(wheel.group(1))] = dict(version=wheel.group(2), tags=wheel.group(3), step=index, file=found.group(1))
            continue
        found = GO_URL.match(url)
        if found:
            go.append(dict(version=found.group(1), platform=found.group(2), kind=found.group(3), step=index))
            continue
        found = HF_URL.match(url)
        if found:
            models.setdefault(found.group(1), dict(commit=found.group(2), steps=[]))['steps'].append((index, found.group(3)))
    return dict(releases=releases, sources=sources, private=private, pypi=pypi, go=go, models=models)


def blocked(tool: dict) -> str:
    """Porque é que esta ferramenta não se atualiza sozinha ('' se pode)."""
    if tool.get('group') in SKIP_GROUPS:
        return 'faz parte do núcleo: atualiza com a app'
    if not tool.get('automatic'):
        return 'não se instala sozinha'
    return ''


def runs_after(tool: dict, changes: list) -> list:
    """Os programas que a instalação volta a correr sobre o que vem de novo (npm, pip, instaladores)."""
    first = min((index for change in changes for index in change['steps']), default=None)
    if first is None:
        return []
    return sorted({step['kind'] for step in tool['steps'][first:] if step.get('action') == 'run'} - QUIET_RUNS)


# ---------------------------------------------------------------------- GitHub
def _latest_release(repo: str):
    try:
        data = _ask('/repos/%s/releases/latest' % repo)
    except NotFound:
        return None
    tag = data.get('tag_name') if isinstance(data, dict) else None
    if not isinstance(tag, str) or not tool_requests.REF.fullmatch(tag):
        return None
    prefix = ('https://github.com/%s/releases/download/' % repo).lower()
    assets = []
    for item in (data.get('assets') or [])[:200]:
        name, size, url = item.get('name'), item.get('size'), item.get('browser_download_url')
        if isinstance(name, str) and tool_requests.NAME.fullmatch(name) and isinstance(size, int) and size > 0 and isinstance(url, str) and url.lower().startswith(prefix):
            digest = DIGEST.match(item.get('digest') or '')
            assets.append(dict(name=name, bytes=size, url=url, sha256=digest.group(1) if digest else ''))
    return dict(tag=tag, assets=assets, date=str(data.get('published_at') or '')[:10])


def _commit(repo: str, ref: str) -> dict:
    data = _ask('/repos/%s/commits/%s' % (repo, quote(ref, safe='')))
    sha = data.get('sha') if isinstance(data, dict) else None
    if not isinstance(sha, str) or not tool_requests.SHA.fullmatch(sha):
        raise InstallError('O GitHub não devolveu um commit válido para %s.' % repo)
    date = str(((data.get('commit') or {}).get('committer') or {}).get('date') or '')[:10]
    return dict(sha=sha, date=date)


def _pairs(old_tag: str, new_tag: str, old_version: str, new_version: str) -> list:
    """Textos da versão antiga e o que os substitui (os mais compridos primeiro)."""
    pairs = {old_tag: new_tag, old_tag.lstrip('vV'): new_tag.lstrip('vV')}
    if old_version:
        pairs[old_version] = new_version
    return sorted(((old, new) for old, new in pairs.items() if len(old) >= 3 and old != new), key=lambda pair: -len(pair[0]))


def _swap(text, pairs: list):
    if not isinstance(text, str):
        return text
    for old, new in pairs:
        text = text.replace(old, new)
    return text


def new_version(old_tag: str, new_tag: str, old_version: str) -> str:
    """A versão a mostrar depois de atualizar, no mesmo formato da que o catálogo mostrava."""
    if not old_version or old_version == old_tag:
        return new_tag
    if old_version in old_tag:
        prefix, _, suffix = old_tag.partition(old_version)
        if new_tag.startswith(prefix) and new_tag.endswith(suffix) and len(new_tag) > len(prefix) + len(suffix):
            return new_tag[len(prefix):len(new_tag) - len(suffix)]
    return new_tag.lstrip('vV')


def match_asset(old_name: str, pairs: list, assets: list):
    """O ficheiro da release nova que corresponde ao que o catálogo descarregava; None se não for claro qual é."""
    names = {item['name']: item for item in assets}
    direct = _swap(old_name, pairs)
    if direct in names:
        return names[direct]
    # o mesmo nome com outros números: «12.1.4» pode passar a «12.2»
    shape = re.compile(re.sub(r'\d+(?:\\\.\d+)*', lambda _m: r'\d+(?:\.\d+)*', re.escape(old_name)))
    same = [item for item in assets if shape.fullmatch(item['name'])]
    return same[0] if len(same) == 1 else None


def options(old_name: str, assets: list) -> list:
    """Os ficheiros da release nova entre os quais se pode escolher à mão: os do mesmo tipo do antigo."""
    lower = old_name.lower()
    suffix = next((ending for ending in ('.tar.gz', '.tar.xz', '.tar.zst') if lower.endswith(ending)), PurePosixPath(lower).suffix)
    return sorted(item['name'] for item in assets if suffix and item['name'].lower().endswith(suffix))[:MAX_OPTIONS]


# ---------------------------------------------------------------------- PyPI
def _wheel(files, tags: str):
    """O ficheiro de uma versão no PyPI com as mesmas etiquetas (Python, ABI, plataforma) do que o catálogo usa."""
    for item in files or []:
        name = item.get('filename', '')
        found = WHEEL.match(name)
        digest = (item.get('digests') or {}).get('sha256', '')
        if (found and found.group(3) == tags and item.get('packagetype') == 'bdist_wheel' and not item.get('yanked') and HEX64.match(digest)
                and isinstance(item.get('size'), int) and PYPI_URL.match(str(item.get('url', '')))):
            return dict(name=name, url=item['url'], bytes=item['size'], sha256=digest, python=item.get('requires_python') or '')
    return None


def _limits(requires, names) -> dict:
    """As exigências de um pacote sobre os outros pacotes da mesma ferramenta."""
    from packaging.requirements import InvalidRequirement, Requirement
    found = {}
    for line in requires or []:
        try:
            requirement = Requirement(line)
        except InvalidRequirement:
            continue
        name = _normal(requirement.name)
        if name in names and (requirement.marker is None or requirement.marker.evaluate({'extra': ''})):
            found.setdefault(name, []).append(requirement.specifier)
    return found


def _check_pypi(packages: dict) -> list:
    """Versões novas dos pacotes Python de uma ferramenta: a mais recente de cada um que tenha o mesmo tipo de
    ficheiro e que as exigências dos outros pacotes da ferramenta aceitem."""
    from packaging.specifiers import InvalidSpecifier, SpecifierSet
    from packaging.version import InvalidVersion, Version
    here = '%d.%d.%d' % sys.version_info[:3]
    known = {}
    for name, row in packages.items():
        data = _ask('https://pypi.org/pypi/%s/json' % name)
        candidates = {}
        for text, files in (data.get('releases') or {}).items():
            try:
                version = Version(text)
            except InvalidVersion:
                continue
            item = _wheel(files, row['tags'])
            if version.is_prerelease or version.is_devrelease or item is None:
                continue
            try:
                if item['python'] and not SpecifierSet(item['python']).contains(here, prereleases=True):
                    continue
            except InvalidSpecifier:
                continue
            candidates[version] = (text, item)
        info = data.get('info') or {}
        known[name] = dict(candidates=candidates, latest=str(info.get('version') or ''), requires=info.get('requires_dist') or [], old=Version(row['version']))

    def requires_of(name, text):
        if text == known[name]['latest']:
            return known[name]['requires']
        return (_ask('https://pypi.org/pypi/%s/%s/json' % (name, text)).get('info') or {}).get('requires_dist') or []

    limits = {name: [] for name in packages}
    for name in packages:
        for other, specifiers in _limits(known[name]['requires'], packages).items():
            limits[other] += specifiers
    chosen = {}
    for name, row in known.items():
        fits = [version for version in row['candidates'] if version >= row['old'] and all(spec.contains(version, prereleases=True) for spec in limits[name])]
        chosen[name] = max(fits) if fits else row['old']
    # as exigências usadas acima são as da versão mais recente de cada pacote: confirma-se com as das versões escolhidas
    for name in packages:
        if chosen[name] == known[name]['old']:
            continue
        for other, specifiers in _limits(requires_of(name, known[name]['candidates'][chosen[name]][0]), packages).items():
            if not all(spec.contains(chosen[other], prereleases=True) for spec in specifiers):
                raise InstallError('as versões novas dos pacotes Python não batem entre si (%s pede outro %s)' % (name, other))
    changes = []
    for name, row in packages.items():
        if chosen[name] != known[name]['old']:
            text, item = known[name]['candidates'][chosen[name]]
            changes.append(dict(kind='pypi', steps=[row['step']], name=name, old=row['version'], new=text, old_file=row['file'], file=item))
    return changes


# ---------------------------------------------------------------------- go.dev
def _check_go(rows: list) -> list:
    data = _ask('https://go.dev/dl/?mode=json')
    stable = []
    for release in data if isinstance(data, list) else []:
        text = str(release.get('version') or '')
        if release.get('stable') and re.fullmatch(r'go\d+(?:\.\d+)*', text):
            stable.append((tuple(int(part) for part in text[2:].split('.')), text[2:], release.get('files') or []))
    if not stable:
        raise InstallError('go.dev não devolveu versões estáveis')
    number, text, files = max(stable, key=lambda row: row[0])
    changes = []
    for row in rows:
        if tuple(int(part) for part in row['version'].split('.')) >= number:
            continue
        name = 'go%s.%s.%s' % (text, row['platform'], row['kind'])
        item = next((item for item in files if item.get('filename') == name and HEX64.match(str(item.get('sha256') or '')) and isinstance(item.get('size'), int)), None)
        if item is None:
            raise InstallError('go.dev não tem o ficheiro %s' % name)
        changes.append(dict(kind='go', steps=[row['step']], old=row['version'], new=text,
                            file=dict(name=name, url='https://go.dev/dl/' + name, bytes=item['size'], sha256=item['sha256'])))
    return changes


# ---------------------------------------------------------------------- Hugging Face
def _model_file(repo: str, revision: str, path: str):
    folder = str(PurePosixPath(path).parent)
    listing = _ask('https://huggingface.co/api/models/%s/tree/%s%s' % (repo, revision, '' if folder == '.' else '/' + quote(folder)))
    for item in listing if isinstance(listing, list) else []:
        if item.get('path') == path and item.get('type') == 'file':
            large = item.get('lfs') or {}
            digest = str(large.get('oid') or '')
            return dict(identity=digest or str(item.get('oid') or ''), sha256=digest if HEX64.match(digest) else '', bytes=int(large.get('size') or item.get('size') or 0))
    return None


def _check_models(models: dict) -> list:
    """Um modelo só conta como novo se o ficheiro que a ferramenta usa mudou — não basta o repositório ter mexido."""
    changes = []
    for repo, info in models.items():
        head = _ask('https://huggingface.co/api/models/%s' % repo).get('sha')
        if not isinstance(head, str) or not tool_requests.SHA.fullmatch(head):
            raise InstallError('O Hugging Face não devolveu um commit válido para %s' % repo)
        if head == info['commit']:
            continue
        files = {}
        for index, quoted in info['steps']:
            path = unquote(quoted)
            before, after = _model_file(repo, info['commit'], path), _model_file(repo, head, path)
            if after is None:
                raise InstallError('o ficheiro %s já não existe em %s' % (path, repo))
            if before is None or before['identity'] != after['identity']:
                files[index] = dict(after, url='https://huggingface.co/%s/resolve/%s/%s' % (repo, head, quoted))
        if files:
            changes.append(dict(kind='model', repo=repo, steps=sorted(files), old=info['commit'], new=head, files=files))
    return changes


# ---------------------------------------------------------------------- procurar
def check_tool(tool: dict, cache: dict) -> dict:
    """O que há de novo para uma ferramenta, na origem de cada passo. Só lê."""
    result = dict(key=tool['key'], name=tool.get('name', tool['key']), estado='sem-verificacao', atual='', nova='', data='', pode=False, motivo='', escolher=[], corre=[])
    tracked = track(tool)
    if not any(tracked.values()):
        result['motivo'] = 'a origem não diz qual é a versão mais recente'
        return result
    changes, labels, current = [], [], []

    def release_of(repo):
        if repo not in cache:
            cache[repo] = _latest_release(repo)
        return cache[repo]

    try:
        for repo, info in tracked['releases'].items():
            current.append(info['tag'])
            release = release_of(repo)
            if release is None or release['tag'] == info['tag']:
                continue
            labels.append(release['tag'])
            result['data'] = release['date']
            changes.append(dict(kind='release', repo=repo, steps=info['steps'], old=info['tag'], new=release['tag'], assets=release['assets']))
        for repo, info in tracked['sources'].items():
            tied = next((change for change in changes if change['kind'] == 'release' and change['repo'] == repo), None)
            if repo in tracked['releases'] and tied is None:
                continue  # o código-fonte acompanha a release do mesmo repositório, que não mudou
            head = _commit(repo, tied['new'] if tied else 'HEAD')
            if not tied:
                current.append(info['commit'][:8])
            if head['sha'] == info['commit']:
                continue
            if not tied:
                labels.append('%s (%s)' % (head['sha'][:8], head['date']))
                result['data'] = head['date']
            changes.append(dict(kind='source', repo=repo, steps=info['steps'], old=info['commit'], new=head['sha'], date=head['date']))
        for repo, info in tracked['private'].items():
            current.append(info['commit'][:8])
            if not tool_installer.github_token():
                raise InstallError('precisa do token do GitHub para consultar o repositório privado')
            head = _commit(repo, 'HEAD')
            if head['sha'] == info['commit']:
                continue
            labels.append('%s (%s)' % (head['sha'][:8], head['date']))
            result['data'] = head['date']
            changes.append(dict(kind='private', repo=repo, steps=info['steps'], old=info['commit'], new=head['sha'], date=head['date']))
        if tracked['pypi'] and tool.get('group') not in SKIP_GROUPS:   # os pacotes do núcleo são muitos e mudam com a app
            current += ['%s %s' % (name, row['version']) for name, row in tracked['pypi'].items()]
            for change in _check_pypi(tracked['pypi']):
                labels.append('%s %s' % (change['name'], change['new']))
                changes.append(change)
        if tracked['go']:
            current += ['go' + row['version'] for row in tracked['go']]
            for change in _check_go(tracked['go']):
                labels.append('go' + change['new'])
                changes.append(change)
        if tracked['models']:
            current += ['modelo ' + info['commit'][:8] for info in tracked['models'].values()]
            for change in _check_models(tracked['models']):
                labels.append('modelo ' + change['new'][:8])
                changes.append(change)
    except RateLimited:
        raise
    except InstallError as exc:
        return dict(result, estado='erro', atual=' + '.join(current), motivo=str(exc)[:200])
    result['atual'] = ' + '.join(current)
    if not changes:
        return dict(result, estado='atual')
    result.update(estado='nova', nova=' + '.join(labels), _changes=changes)
    reason = blocked(tool)
    hard, choose = bool(reason), []
    if not reason:
        for change in changes:
            if change['kind'] != 'release':
                continue
            pairs = _pairs(change['old'], change['new'], tool.get('version', ''), new_version(change['old'], change['new'], tool.get('version', '')))
            for index in change['steps']:
                name = tool['steps'][index]['file']
                if match_asset(name, pairs, change['assets']) is None:
                    found = options(name, change['assets'])
                    choose.append(dict(passo=index, ficheiro=name, opcoes=found))
                    if not found:
                        hard, reason = True, 'a release nova não tem nenhum ficheiro do tipo esperado (%s)' % name
        if choose and not hard:
            reason = 'o nome do ficheiro mudou: escolhe qual é o da versão nova'
    result.update(pode=not reason, motivo=reason, escolher=[] if hard else choose, corre=[] if hard else runs_after(tool, changes), _hard=hard)
    return result


def check(manifest: dict) -> dict:
    """Procura versões novas para todas as ferramentas do manifesto. Devolve {'tools': [...], 'limite': bool}."""
    cache, rows, limited = {}, [], False

    def failed(tool, reason, **extra):
        return dict(key=tool['key'], name=tool.get('name', tool['key']), estado='erro', atual='', nova='', data='', pode=False, motivo=reason, escolher=[], corre=[], **extra)

    def one(tool):
        try:
            return check_tool(tool, cache)
        except RateLimited as exc:
            return failed(tool, str(exc), _limit=True)
        except Exception as exc:  # noqa: BLE001  (rede)
            return failed(tool, 'sem ligação à origem: ' + str(exc)[:160])

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for row in pool.map(one, manifest['tools']):
            limited = limited or bool(row.pop('_limit', False))
            rows.append(row)
    return dict(tools=rows, limite=limited)


# ---------------------------------------------------------------------- preparar
def build(root, tool: dict, result: dict, choices=None, stop=None, progress=None) -> dict:
    """A entrada nova de uma ferramenta, com os endereços e os SHA-256 da versão encontrada por ``check_tool``.
    ``choices`` diz, para os passos em que o nome do ficheiro mudou, qual é o ficheiro da release nova."""
    if result.get('estado') != 'nova' or result.get('_hard', True) or not result.get('_changes'):
        raise InstallError('Não há uma atualização que se possa preparar para %s.' % tool['key'])
    choices = {str(index): name for index, name in (choices or {}).items()}
    new = dict(tool, steps=[dict(step) for step in tool['steps']])
    for field in ('updated_from', 'updated_to'):
        new.pop(field, None)
    folder = tool_installer.tool_folder(root, tool)
    every, versioned = [], False   # todos os textos de versão trocados; se a versão a mostrar já foi acertada
    alone = len(track(tool)['pypi']) == 1   # a versão da ferramenta só segue a de um pacote Python se for o único

    def pin(step, url, name, expected):
        digest, size = tool_requests._fetch(url, folder / 'downloads' / name, expected, stop=stop, progress=progress)
        step.update(sha256=digest, bytes=size, publisher_digest=False)

    def published(step, item):
        step.update(url=item['url'], file=item['name'], bytes=item['bytes'], sha256=item['sha256'], publisher_digest=True)

    for change in result['_changes']:
        kind = change['kind']
        if kind == 'release':
            version = new_version(change['old'], change['new'], tool.get('version', ''))
            pairs = _pairs(change['old'], change['new'], tool.get('version', ''), version)
            for index in change['steps']:
                step = new['steps'][index]
                asset = match_asset(step['file'], pairs, change['assets'])
                if asset is None:
                    allowed = options(step['file'], change['assets'])
                    asset = next((item for item in change['assets'] if item['name'] == choices.get(str(index)) and item['name'] in allowed), None)
                if asset is None:
                    raise InstallError('Falta escolher o ficheiro da versão nova que substitui ' + step['file'])
                step.update(url=asset['url'], file=asset['name'], bytes=asset['bytes'], what=_swap(step.get('what', ''), pairs))
                if asset['sha256']:
                    step.update(sha256=asset['sha256'], publisher_digest=True)   # o SHA-256 que o GitHub publica para o ficheiro
                else:
                    pin(step, asset['url'], asset['name'], asset['bytes'])
            every += pairs
            if tool.get('version'):
                new['version'], versioned = version, True
        elif kind == 'source':
            pairs = [(change['old'], change['new']), (change['old'][:8], change['new'][:8]), (change['old'][:7], change['new'][:7])]
            for index in change['steps']:
                step = new['steps'][index]
                url = step['url'][:-40] + change['new']
                name = _swap(step['file'], pairs)
                step.update(url=url, file=name, commit=change['new'], what='código-fonte (commit %s, %s)' % (change['new'][:8], change.get('date', '')))
                pin(step, url, name, 0)
            every += pairs
        elif kind == 'private':
            for index in change['steps']:
                new['steps'][index].update(ref=change['new'])
            every.append((change['old'], change['new']))
        elif kind == 'pypi':
            step = new['steps'][change['steps'][0]]
            published(step, change['file'])
            step['to'] = _swap(step['to'], [(change['old_file'], change['file']['name'])])
        elif kind == 'go':
            published(new['steps'][change['steps'][0]], change['file'])
        else:
            for index, item in change['files'].items():
                step = new['steps'][index]
                step['url'] = item['url']
                if item['sha256']:
                    step.update(sha256=item['sha256'], bytes=item['bytes'], publisher_digest=True)   # o SHA-256 que o Hugging Face guarda para o ficheiro
                else:
                    pin(step, item['url'], step['file'], item['bytes'])
        if kind in ('pypi', 'go', 'private', 'source') and tool.get('version') == change['old'] and (kind != 'pypi' or alone):
            new['version'], versioned = change['new'], True
    # os caminhos que levam a versão no nome (a pasta do código-fonte, o ficheiro a desempacotar) seguem a versão nova
    for step in new['steps']:
        for field in RUN_FIELDS if step.get('action') == 'run' else ('check',):
            if isinstance(step.get(field), str):
                step[field] = _swap(step[field], every)
    present = tool.get('present')
    if present:
        new['present'] = _swap(present, every) if isinstance(present, str) else [_swap(item, every) for item in present]
    commit = next((change['new'] for change in result['_changes'] if change['kind'] in ('source', 'model')), '')
    if tool.get('version') and not versioned and commit:
        new['version'] = '%s+%s' % (tool['version'].split('+')[0], commit[:8])   # a versão do catálogo, mais o commit novo
    return new


def prepare(root, manifest: dict, base: dict, result: dict, choices=None, stop=None, progress=None) -> dict:
    """Prepara e guarda a atualização de uma ferramenta. ``base`` é o manifesto sem atualizações preparadas."""
    key = result['key']
    tool = next((item for item in base['tools'] if item['key'] == key), None)
    if tool is None:
        raise InstallError('Ferramenta desconhecida: %s' % key)
    new = build(root, tool, result, choices=choices, stop=stop, progress=progress)
    if not tool_installer._update_allowed(tool, new):
        raise InstallError('A atualização de %s mudaria mais do que a versão.' % key)
    tool_installer.validate(dict(base, tools=[new if item['key'] == key else item for item in base['tools']]))
    rows = tool_installer.load_updates(root)
    rows[key] = dict(base=tool_installer.fingerprint(tool), tool=new, de=result.get('atual', ''), para=result.get('nova', ''),
                     quando=datetime.date.today().isoformat())
    tool_installer.save_updates(root, rows)
    return new


def discard(root, key: str) -> bool:
    """Deita fora a atualização preparada de uma ferramenta: volta a valer a versão do catálogo."""
    rows = tool_installer.load_updates(root)
    if key not in rows:
        return False
    del rows[key]
    tool_installer.save_updates(root, rows)
    return True
