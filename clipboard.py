"""Ler texto da área de transferência do Windows, para o «Colar» do menu de clique direito.

O WebView2 só deixa a página ler a área de transferência depois de um pedido de permissão
(apareceria um aviso a cada colar); por isso a leitura faz-se aqui, a pedido da interface.
Só texto, só leitura; nada é guardado nem registado.
"""
import sys
import time

MAX_CHARS = 1_000_000
CF_UNICODETEXT = 13


def read_text() -> str:
    """Texto que está na área de transferência ('' se não houver texto)."""
    if sys.platform != "win32":
        raise OSError("Colar pelo menu só está disponível no Windows; usa Ctrl+V.")
    import ctypes

    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    for _ in range(10):  # outro programa pode ter a área de transferência aberta por instantes
        if user32.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        raise OSError("A área de transferência está ocupada por outro programa. Tenta de novo.")
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)[:MAX_CHARS]
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
