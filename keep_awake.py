"""Pede ao Windows para não suspender o PC enquanto for preciso (acesso remoto ligado). O ecrã pode apagar na mesma.

``SetThreadExecutionState`` vale para a thread que o chama e desfaz-se quando ela acaba; por isso há uma thread própria,
que faz o pedido, espera, e o retira ao sair. Não muda nenhuma definição de energia do Windows: fechar a app repõe tudo.
Não impede a suspensão por fechar a tampa nem por o utilizador a pedir.
"""
from __future__ import annotations

import threading

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _system_setter():
    try:
        import ctypes
        call = ctypes.windll.kernel32.SetThreadExecutionState
    except (ImportError, AttributeError, OSError):  # fora do Windows
        return None
    call.argtypes = [ctypes.c_uint]
    call.restype = ctypes.c_uint
    return call


class KeepAwake:
    def __init__(self, setter=None):
        self.setter = setter if setter is not None else _system_setter()
        self.lock = threading.Lock()
        self.release = None
        self.thread = None

    def available(self) -> bool:
        return self.setter is not None

    def active(self) -> bool:
        return self.thread is not None

    def set(self, on: bool) -> bool:
        """Liga ou desliga o pedido; devolve o estado em que ficou."""
        with self.lock:
            if on and self.setter is not None and self.thread is None:
                self.release = threading.Event()
                ready = threading.Event()
                self.thread = threading.Thread(target=self._hold, args=(self.release, ready), daemon=True)
                self.thread.start()
                ready.wait(5)
            elif not on and self.thread is not None:
                self.release.set()
                self.thread.join(5)
                self.thread = self.release = None
            return self.thread is not None

    def _hold(self, release, ready):
        try:
            self.setter(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        finally:
            ready.set()
        release.wait()
        self.setter(ES_CONTINUOUS)
