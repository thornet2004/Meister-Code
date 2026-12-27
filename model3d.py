"""Ferramenta ``gerar_modelo_3d``: pede à rig uma peça 3D (STL) para imprimir, a partir de uma descrição ou de uma imagem.

Quem gera é o porteiro da rig (``/modelo3d``), em dois passos porque uma peça leva minutos: pede-se, pergunta-se como vai e
no fim traz-se o STL e uma imagem de pré-visualização. Aqui só se fala com ele; quem grava e pede licença é a conversa.
"""
from __future__ import annotations

import base64
import re
import time

MAX_IMAGE = 12 * 1024 * 1024
MAX_STL = 200 * 1024 * 1024
WAIT = 25 * 60   # fila incluída: três peças pedidas por texto podem levar uns 12 minutos
EVERY = 3


class Model3dError(Exception):
    """Falha a gerar a peça, com mensagem para o modelo e para o utilizador."""


def _message(response) -> str:
    try:
        error = response.json().get('error')
        return str(error.get('message') if isinstance(error, dict) else error or '')[:300]
    except (ValueError, AttributeError):
        return ''


def _call(where, method, path, timeout, **options):
    import requests
    try:
        return requests.request(method, where[0] + path, headers={'Authorization': 'Bearer ' + where[1]}, timeout=timeout, **options)
    except requests.RequestException:
        raise Model3dError('A rig não respondeu. Confirma que está ligada.') from None


def file_name(name, fallback='') -> str:
    """Nome de ficheiro simples (sem pastas nem caracteres que o Windows recusa), sem a extensão."""
    clean = re.sub(r'\.stl$', '', re.split(r'[\\/]', str(name or '').strip())[-1], flags=re.I) or str(fallback or '')
    clean = re.sub(r'[^\w-]+', '-', clean).strip('-_')[:50].strip('-_')
    return 'peca-' + clean if re.fullmatch(r'(?i)con|prn|aux|nul|com\d|lpt\d', clean) else clean or 'peca'


def free_path(folder, name):
    """Um caminho .stl que ainda não existe: nunca se escreve por cima de uma peça anterior."""
    path, number = folder / (name + '.stl'), 2
    while path.exists():
        path, number = folder / ('%s-%d.stl' % (name, number)), number + 1
    return path


def generate(where, description='', image=None, height=100.0, cancelled=lambda: False) -> tuple:
    """``(stl, pré-visualização ou None, informação da peça)``. ``where``: (endereço, chave) do porteiro."""
    payload = dict(altura=height)
    if image is not None:
        payload['imagem'] = base64.b64encode(image).decode('ascii')
    else:
        payload['descricao'] = description
    response = _call(where, 'POST', '/modelo3d', (5, 90), json=payload)
    if response.status_code == 404:
        raise Model3dError('Esta rig ainda não sabe gerar modelos 3D (falta atualizar o porteiro).')
    if response.status_code != 202:
        raise Model3dError(_message(response) or 'A rig recusou o pedido (erro %d).' % response.status_code)
    try:
        ident = str(response.json()['id'])
    except (ValueError, KeyError, TypeError):
        ident = ''
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', ident):
        raise Model3dError('A rig respondeu num formato que não conheço.')
    limit, misses = time.monotonic() + WAIT, 0
    while True:
        if cancelled():
            raise Model3dError('Parado pelo utilizador.')
        if time.monotonic() > limit:
            raise Model3dError('A rig demorou demasiado a gerar a peça.')
        try:
            response = _call(where, 'GET', '/modelo3d/' + ident, (5, 30))
            misses = 0
        except Model3dError:   # uma falha de rede de passagem não deita fora minutos de trabalho
            misses += 1
            if misses > 5:
                raise
            time.sleep(EVERY)
            continue
        if response.status_code == 200:
            break
        if response.status_code != 202:
            raise Model3dError(_message(response) or 'A rig não conseguiu gerar a peça (erro %d).' % response.status_code)
        time.sleep(EVERY)
    try:
        info = response.json().get('info') or {}
    except (ValueError, AttributeError):
        info = {}
    piece = _call(where, 'GET', '/modelo3d/%s/stl' % ident, (5, 300))
    data = piece.content
    # STL binário: 80 bytes de cabeçalho, o número de triângulos e 50 bytes por cada um. Se não bate certo, veio cortado.
    if piece.status_code != 200 or len(data) > MAX_STL or len(data) < 134 or len(data) != 84 + 50 * int.from_bytes(data[80:84], 'little'):
        raise Model3dError('O ficheiro da peça não chegou inteiro.')
    try:
        view = _call(where, 'GET', '/modelo3d/%s/vista' % ident, (5, 60))
        preview = view.content if view.status_code == 200 and view.content.startswith(b'\x89PNG\r\n\x1a\n') else None
    except Model3dError:
        preview = None
    return data, preview, info if isinstance(info, dict) else {}


MARK = b'MeisterCode: peca do .scad com o mesmo nome'   # cabeçalho do STL: diz que é nosso e se pode refazer
MAX_SCAD = 60000


def _fetch(where, ident, what, limit):
    try:
        response = _call(where, 'GET', '/modelo3d/%s/%s' % (ident, what), (5, limit))
    except Model3dError:
        return b''
    return response.content if response.status_code == 200 else b''


def compile_scad(where, code, size=None, holes=None) -> tuple:
    """Compila e mede um ``.scad`` na oficina da rig: ``(resposta, stl ou None, pré-visualização ou None)``."""
    response = _call(where, 'POST', '/peca', (5, 420), json=dict(scad=code, medidas=size, furos=holes))
    if response.status_code == 404:
        raise Model3dError('Esta rig ainda não tem a oficina de peças (falta atualizar o porteiro). Entrega o .scad: abre-se no OpenSCAD e exporta-se o STL.')
    if response.status_code != 200:
        raise Model3dError(_message(response) or 'A rig recusou a peça (erro %d).' % response.status_code)
    try:
        answer = response.json()
        ident, report = str(answer.get('id') or ''), str(answer['relatorio'])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Model3dError('A rig respondeu num formato que não conheço.') from None
    if not answer.get('ok'):
        return dict(ok=False, relatorio=report), None, None
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', ident):
        raise Model3dError('A rig respondeu num formato que não conheço.')
    data = _fetch(where, ident, 'stl', 300)
    if not 134 <= len(data) <= MAX_STL or len(data) != 84 + 50 * int.from_bytes(data[80:84], 'little'):
        raise Model3dError('O ficheiro da peça não chegou inteiro.')
    view = _fetch(where, ident, 'vista', 60)
    return dict(ok=True, relatorio=report), MARK.ljust(80) + data[80:], view if view.startswith(b'\x89PNG\r\n\x1a\n') else None


def built_path(source):
    """O STL ao lado do .scad. Só se refaz um que tenha saído daqui; se lá estiver outro, fica quieto e usa-se outro nome."""
    path = source.with_suffix('.stl')
    if path.exists():
        with path.open('rb') as handle:
            if not handle.read(80).startswith(MARK):
                return free_path(source.parent, source.stem + '-peca')
    return path


def summary(info) -> dict:
    """O que interessa de uma peça, com os avisos já escritos para o modelo os passar ao utilizador."""
    result = {}
    size = info.get('mm')
    if isinstance(size, (list, tuple)) and len(size) == 3:
        result['medidas_mm'] = [round(float(v), 1) for v in size]
    for key, name in (('cm3', 'volume_cm3'), ('triangulos', 'triangulos'), ('segundos', 'segundos')):
        if isinstance(info.get(key), (int, float)):
            result[name] = info[key]
    warnings = []
    if info.get('fechada') is False:
        warnings.append('A malha não ficou totalmente fechada: o fatiador pode precisar de a reparar.')
    if info.get('oca'):
        warnings.append('A peça ficou OCA por dentro (paredes finas): convém ver no fatiador se as paredes chegam.')
    result['avisos'] = warnings
    return result
