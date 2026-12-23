"""Captura da janela de um programa que o agente lançou (ferramenta `ver_janela`, 0.7.37).

Para jogos e apps que não são web (Python, executáveis): o agente vê a janela do programa que pôs a correr com
`processo_iniciar`. Só VER — sem rato nem teclado no Windows (decisão do user, 10/12/2026) — e só janelas de processos
descendentes dos que a app lançou, nunca outras janelas do utilizador.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

MIN_SIDE = 40   # janelas mais pequenas do que isto não interessam (janelas-fantasma, dicas)


class _Entry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


class _Header(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def _need_windows():
    if sys.platform != "win32":
        raise RuntimeError("Ver janelas só funciona no Windows.")


def family(pids) -> dict:
    """Os processos indicados e todos os seus descendentes: {pid: nome do executável}."""
    _need_windows()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        raise RuntimeError("Não consegui listar os processos do Windows.")
    parents, names, entry = {}, {}, _Entry()
    entry.dwSize = ctypes.sizeof(_Entry)
    try:
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            parents[entry.th32ProcessID], names[entry.th32ProcessID] = entry.th32ParentProcessID, entry.szExeFile
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    found = {int(pid) for pid in pids if int(pid) in parents}
    grew = True
    while grew:
        grew = False
        for pid, parent in parents.items():
            if parent in found and pid not in found:
                found.add(pid)
                grew = True
    return {pid: names.get(pid, "") for pid in found}


def windows(pids) -> list:
    """Janelas visíveis de topo desses processos: [dict(hwnd, title, pid, width, height), …], a maior primeiro."""
    _need_windows()
    user = ctypes.WinDLL("user32", use_last_error=True)
    wanted, rows = set(pids), []
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _param):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in wanted and user.IsWindowVisible(hwnd) and not user.IsIconic(hwnd):
            rect = wintypes.RECT()
            user.GetWindowRect(hwnd, ctypes.byref(rect))
            width, height = rect.right - rect.left, rect.bottom - rect.top
            if width >= MIN_SIDE and height >= MIN_SIDE:
                title = ctypes.create_unicode_buffer(300)
                user.GetWindowTextW(hwnd, title, 300)
                rows.append(dict(hwnd=int(hwnd), title=title.value, pid=pid.value, width=width, height=height))
        return True
    user.EnumWindows(callback(each), 0)
    return sorted(rows, key=lambda row: row["width"] * row["height"], reverse=True)


def grab(hwnd):
    """Imagem (Pillow) da janela, mesmo que esteja tapada por outras. ValueError se a janela já não existir."""
    _need_windows()
    from PIL import Image
    user, gdi = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32", use_last_error=True)
    for function in (user.GetWindowDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
        function.restype = wintypes.HANDLE
    user.GetWindowDC.argtypes, user.ReleaseDC.argtypes = [wintypes.HWND], [wintypes.HWND, wintypes.HANDLE]
    user.PrintWindow.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.UINT]
    gdi.CreateCompatibleDC.argtypes, gdi.DeleteDC.argtypes, gdi.DeleteObject.argtypes = [wintypes.HANDLE], [wintypes.HANDLE], [wintypes.HANDLE]
    gdi.CreateCompatibleBitmap.argtypes, gdi.SelectObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_int], [wintypes.HANDLE, wintypes.HANDLE]
    gdi.GetDIBits.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    rect = wintypes.RECT()
    if not user.IsWindow(hwnd) or not user.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ValueError("A janela já não existe.")
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 1 or height < 1:
        raise ValueError("A janela não tem tamanho para capturar.")
    window_dc = user.GetWindowDC(hwnd)
    memory_dc = gdi.CreateCompatibleDC(window_dc)
    bitmap = gdi.CreateCompatibleBitmap(window_dc, width, height)
    previous = gdi.SelectObject(memory_dc, bitmap)
    try:
        user.PrintWindow(hwnd, memory_dc, 2)   # 2 = PW_RENDERFULLCONTENT: também o que é desenhado pela placa gráfica
        header = _Header(biSize=ctypes.sizeof(_Header), biWidth=width, biHeight=-height, biPlanes=1, biBitCount=32, biCompression=0)
        pixels = ctypes.create_string_buffer(width * height * 4)
        gdi.SelectObject(memory_dc, previous)
        if not gdi.GetDIBits(memory_dc, bitmap, 0, height, pixels, ctypes.byref(header), 0):
            raise ValueError("O Windows não devolveu a imagem da janela.")
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory_dc)
        user.ReleaseDC(hwnd, window_dc)
    image = Image.frombuffer("RGB", (width, height), pixels.raw, "raw", "BGRX", 0, 1)
    if image.getbbox() is None:   # tudo preto: algumas janelas não respondem ao PrintWindow; tenta-se o que está no ecrã
        from PIL import ImageGrab
        image = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom), all_screens=True).convert("RGB")
    return image
