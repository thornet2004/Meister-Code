"""Ferramenta ``peca_openscad``: a oficina da rig compila e mede uma peça escrita em OpenSCAD e devolve o STL para imprimir.

Quem compila é o porteiro da rig (``/peca``; o STL e a vista levantam-se em ``/modelo3d/<id>``). Aqui só se fala com ele; quem
grava e pede licença é a conversa. Gerar peças a partir de uma descrição ou de uma imagem saiu na 0.7.96 (a rig deixou de o fazer).
"""
from __future__ import annotations

import re

MAX_STL = 200 * 1024 * 1024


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


def free_path(folder, name):
    """Um caminho .stl que ainda não existe: nunca se escreve por cima de uma peça anterior."""
    path, number = folder / (name + '.stl'), 2
    while path.exists():
        path, number = folder / ('%s-%d.stl' % (name, number)), number + 1
    return path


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
