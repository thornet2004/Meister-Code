"""«Abrir com o Windows»: uma entrada do utilizador na chave ``Run`` do registo (HKCU), que não pede administrador.

Só existe na app instalada (executável): em desenvolvimento não há um comando estável para arrancar.
A entrada é posta e tirada só a pedido do utilizador (painel «Acesso remoto»).
"""
from __future__ import annotations

import sys

try:
    import winreg
except ImportError:  # fora do Windows
    winreg = None

RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME = 'MeisterCode'


def command() -> str:
    """O comando que o Windows corre ao iniciar sessão; vazio quando não há executável instalado."""
    if winreg is None or not getattr(sys, 'frozen', False):
        return ''
    return '"%s"' % sys.executable


def _read() -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            return str(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return ''


def status() -> dict:
    """``available``: dá para ligar aqui; ``on``: a entrada existe e aponta para este executável."""
    wanted = command()
    if not wanted:
        return dict(available=False, on=False)
    return dict(available=True, on=_read().strip().lower() == wanted.lower())


def set_on(on: bool) -> dict:
    wanted = command()
    if not wanted:
        raise OSError('Só a app instalada pode abrir com o Windows.')
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, wanted)
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
    return status()
