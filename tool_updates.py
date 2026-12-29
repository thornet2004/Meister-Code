"""Procurar no GitHub versões novas das ferramentas e preparar a atualização.

O catálogo da app fixa, para cada ferramenta, o endereço e o SHA-256 do que se descarrega. Aqui pergunta-se ao
GitHub de cada ferramenta se há uma release ou um commit mais recente e, quando há, prepara-se uma entrada nova
(mesmos passos, endereço e SHA-256 da versão nova), guardada na pasta de dados (``atualizacoes.json``). Quem
instala continua a ser o ``tool_installer``, com as mesmas verificações.

De onde vem a confiança na versão nova: é descarregada por HTTPS do repositório que o catálogo já indicava; o
SHA-256 é o que o GitHub publica para o ficheiro da release (quando publica) ou o do ficheiro descarregado ao
preparar — e fica fixo a partir daí. Não é uma versão revista por quem fez o catálogo.
"""
import datetime
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote

import tool_installer
import tool_requests
from tool_installer import InstallError
from tool_requests import NotFound

RELEASE_URL = re.compile(r'^https://github\.com/([^/]+)/([^/]+)/releases/download/([^/]+)/([^/]+)$')
SOURCE_URL = re.compile(r'^https://codeload\.github\.com/([^/]+)/([^/]+)/(zip|tar\.gz)/([0-9a-f]{40})$')
DIGEST = re.compile(r'^sha256:([0-9a-f]{64})$')
SAFE_RUNS = frozenset({'pip-wheels'})   # passos de execução que não dependem da versão do que se descarrega
SKIP_GROUPS = frozenset({'N'})          # o núcleo (Python, Node, 7-Zip) muda com a app, não sozinho
WORKERS = 6


class RateLimited(InstallError):
    pass


def _get(path: str):
    """Consulta a API do GitHub; com o token do dono (se houver) o limite sobe de 60 para 5000 por hora
    e os repositórios privados dele ficam visíveis. Substituído nos testes."""
    import requests
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'MeisterCode-tool-installer'}
    token = tool_installer.github_token()
    if token:
        headers['Authorization'] = 'Bearer ' + token
    response = requests.get(tool_requests.API + path, timeout=30, headers=headers)
    if response.status_code == 404:
        raise NotFound('O GitHub não encontrou: ' + path)
    if response.status_code in (403, 429):
        raise RateLimited('O GitHub recusou o pedido (limite de consultas; sem token são 60 por hora).')
    if response.status_code == 401:
        raise InstallError('O GitHub recusou o token.')
    if response.status_code != 200:
        raise InstallError('O GitHub respondeu com o código %d.' % response.status_code)
    return response.json()


_CACHE = {}          # caminho da API -> (hora, resposta): repetir a procura não gasta consultas
CACHE_SECONDS = 20 * 60


def _ask(path: str):
    now = time.monotonic()
    kept = _CACHE.get(path)
    if kept and now - kept[0] < CACHE_SECONDS:
        return kept[1]
    data = _get(path)
    _CACHE[path] = (now, data)
    return data


# ---------------------------------------------------------------------- o que cada ferramenta segue
def track(tool: dict) -> dict:
    """Os passos de uma ferramenta que vêm do GitHub: por release, por commit ou de um repositório privado."""
    releases, sources, private = {}, {}, {}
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
    return dict(releases=releases, sources=sources, private=private)


def blocked(tool: dict) -> str:
    """Porque é que esta ferramenta não se atualiza sozinha ('' se pode)."""
    if tool.get('group') in SKIP_GROUPS:
        return 'faz parte do núcleo: atualiza com a app'
    if not tool.get('automatic'):
        return 'não se instala sozinha'
    kinds = sorted({step.get('kind', '') for step in tool.get('steps', []) if step.get('action') == 'run'} - SAFE_RUNS)
    if kinds:
        return 'a instalação tem passos presos a esta versão (%s): atualiza com a app' % ', '.join(kinds)
    return ''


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


# ---------------------------------------------------------------------- procurar
def check_tool(tool: dict, cache: dict) -> dict:
    """O que há de novo no GitHub para uma ferramenta. Só lê."""
    result = dict(key=tool['key'], name=tool.get('name', tool['key']), estado='sem-verificacao', atual='', nova='', data='', pode=False, motivo='')
    tracked = track(tool)
    if not (tracked['releases'] or tracked['sources'] or tracked['private']):
        result['motivo'] = 'não vem do GitHub por release nem por commit'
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
    except RateLimited:
        raise
    except InstallError as exc:
        return dict(result, estado='erro', atual=' + '.join(current), motivo=str(exc)[:200])
    result['atual'] = ' + '.join(current)
    if not changes:
        return dict(result, estado='atual')
    result.update(estado='nova', nova=' + '.join(labels), _changes=changes)
    reason = blocked(tool)
    if not reason:
        for change in changes:
            if change['kind'] != 'release':
                continue
            pairs = _pairs(change['old'], change['new'], tool.get('version', ''), new_version(change['old'], change['new'], tool.get('version', '')))
            for index in change['steps']:
                if match_asset(tool['steps'][index]['file'], pairs, change['assets']) is None:
                    reason = 'a release nova não tem um ficheiro com o nome esperado (%s)' % tool['steps'][index]['file']
    result.update(pode=not reason, motivo=reason)
    return result


def check(manifest: dict) -> dict:
    """Procura versões novas para todas as ferramentas do manifesto. Devolve {'tools': [...], 'limite': bool}."""
    cache, rows, limited = {}, [], False

    def one(tool):
        try:
            return check_tool(tool, cache)
        except RateLimited as exc:
            return dict(key=tool['key'], name=tool.get('name', tool['key']), estado='erro', atual='', nova='', data='', pode=False, motivo=str(exc), _limit=True)
        except Exception as exc:  # noqa: BLE001  (rede)
            return dict(key=tool['key'], name=tool.get('name', tool['key']), estado='erro', atual='', nova='', data='', pode=False, motivo='sem ligação ao GitHub: ' + str(exc)[:160])

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for row in pool.map(one, manifest['tools']):
            limited = limited or bool(row.pop('_limit', False))
            rows.append(row)
    return dict(tools=rows, limite=limited)


# ---------------------------------------------------------------------- preparar
def build(root, tool: dict, result: dict, stop=None, progress=None) -> dict:
    """A entrada nova de uma ferramenta, com os endereços e os SHA-256 da versão encontrada por ``check_tool``."""
    if result.get('estado') != 'nova' or not result.get('pode') or not result.get('_changes'):
        raise InstallError('Não há uma atualização que se possa preparar para %s.' % tool['key'])
    new = dict(tool, steps=[dict(step) for step in tool['steps']])
    for field in ('updated_from', 'updated_to'):
        new.pop(field, None)
    folder = tool_installer.tool_folder(root, tool)

    def pin(step, url, name, expected):
        digest, size = tool_requests._fetch(url, folder / 'downloads' / name, expected, stop=stop, progress=progress)
        step.update(sha256=digest, bytes=size, publisher_digest=False)

    for change in result['_changes']:
        if change['kind'] == 'release':
            version = new_version(change['old'], change['new'], tool.get('version', ''))
            pairs = _pairs(change['old'], change['new'], tool.get('version', ''), version)
            for index in change['steps']:
                step = new['steps'][index]
                asset = match_asset(step['file'], pairs, change['assets'])
                if asset is None:
                    raise InstallError('A release nova não tem o ficheiro esperado: ' + step['file'])
                step.update(url=asset['url'], file=asset['name'], bytes=asset['bytes'], what=_swap(step.get('what', ''), pairs))
                for field in ('check', 'only_top'):
                    if isinstance(step.get(field), str):
                        step[field] = _swap(step[field], pairs)
                if asset['sha256']:
                    step.update(sha256=asset['sha256'], publisher_digest=True)   # o SHA-256 que o GitHub publica para o ficheiro
                else:
                    pin(step, asset['url'], asset['name'], asset['bytes'])
            if tool.get('version'):
                new['version'] = version
            present = tool.get('present')
            if present:
                new['present'] = _swap(present, pairs) if isinstance(present, str) else [_swap(item, pairs) for item in present]
        elif change['kind'] == 'source':
            pairs = [(change['old'], change['new']), (change['old'][:8], change['new'][:8]), (change['old'][:7], change['new'][:7])]
            for index in change['steps']:
                step = new['steps'][index]
                url = step['url'][:-40] + change['new']
                name = _swap(step['file'], pairs)
                step.update(url=url, file=name, commit=change['new'], what='código-fonte (commit %s, %s)' % (change['new'][:8], change.get('date', '')))
                pin(step, url, name, 0)
            if tool.get('version') == change['old']:
                new['version'] = change['new']
            elif tool.get('version') and not any(item['kind'] == 'release' for item in result['_changes']):
                new['version'] = '%s+%s' % (tool['version'].split('+')[0], change['new'][:8])   # a versão do catálogo, mais o commit novo
        else:
            for index in change['steps']:
                new['steps'][index].update(ref=change['new'])
            if tool.get('version') == change['old']:
                new['version'] = change['new']
    return new


def prepare(root, manifest: dict, base: dict, result: dict, stop=None, progress=None) -> dict:
    """Prepara e guarda a atualização de uma ferramenta. ``base`` é o manifesto sem atualizações preparadas."""
    key = result['key']
    tool = next((item for item in base['tools'] if item['key'] == key), None)
    if tool is None:
        raise InstallError('Ferramenta desconhecida: %s' % key)
    new = build(root, tool, result, stop=stop, progress=progress)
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
