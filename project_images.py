"""Imagens da pasta do projecto mostradas ao modelo (ferramenta `ver_imagem`, 0.7.35).

O modelo usava sprites, fundos e capturas que nunca tinha visto. Aqui lê-se o ficheiro, confere-se que é mesmo uma
imagem e reduz-se ao tamanho que um modelo aproveita; o resultado vai nas mensagens do pedido (como as capturas do
browser), nunca para a galeria nem para a conversa guardada.
"""
from __future__ import annotations

import io
from pathlib import Path

FORMATS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
MAX_FILE = 25 * 1024 * 1024   # ficheiro no disco
MAX_SIDE = 1280               # maior lado entregue ao modelo
MAX_RAW = 3 * 1024 * 1024     # sem o Pillow, só se entrega o ficheiro tal como está até este tamanho


MIN_ZONE = 8
ZOOM_SIDE = 512   # uma zona pequena é ampliada até ter este lado (no máximo 4×)


def load(path, zone=None) -> dict:
    """dict(data, mime, width, height, original=(w, h), frames). ValueError com a razão, se não der."""
    path = Path(path)
    if path.suffix.lower() not in FORMATS:
        raise ValueError("Não é um formato de imagem suportado (%s). Para texto usa ler_ficheiro." % ", ".join(sorted(FORMATS)))
    size = path.stat().st_size
    if size > MAX_FILE:
        raise ValueError("Imagem demasiado grande (%.1f MB; máximo %d MB)." % (size / 2**20, MAX_FILE // 2**20))
    raw = path.read_bytes()
    try:
        from PIL import Image
    except ImportError:
        return _plain(raw, path)
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except Exception as exc:  # noqa: BLE001
        raise ValueError("O ficheiro não é uma imagem válida: " + str(exc)[:160]) from exc
    frames = int(getattr(image, "n_frames", 1) or 1)
    if zone is None:
        return shape(image, frames)
    try:
        x, y, width, height = (int(value) for value in zone)
    except (TypeError, ValueError):
        raise ValueError("Para ampliar uma zona indica x, y, largura e altura em píxeis do ficheiro.") from None
    if width < MIN_ZONE or height < MIN_ZONE or x < 0 or y < 0 or x + width > image.size[0] or y + height > image.size[1]:
        raise ValueError("Zona inválida: a imagem tem %d×%d píxeis e a zona tem de caber nela, com pelo menos %d de lado." % (image.size[0], image.size[1], MIN_ZONE))
    piece = image.convert("RGBA" if image.mode in ("RGBA", "LA", "PA", "P") else "RGB").crop((x, y, x + width, y + height))
    factor = max(1, min(4, ZOOM_SIDE // max(piece.size)))
    if factor > 1:
        piece = piece.resize((piece.size[0] * factor, piece.size[1] * factor), Image.NEAREST if max(width, height) < 96 else Image.LANCZOS)
    shown = shape(piece, frames)
    shown.update(original=image.size, zone=(x, y, width, height))
    return shown


def shape(image, frames=1) -> dict:
    """Uma imagem do Pillow no tamanho e formato que se entrega ao modelo (o mesmo dict que `load`)."""
    import io
    from PIL import Image
    original = image.size
    alpha = image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if alpha else "RGB")
    if max(image.size) > MAX_SIDE:
        image.thumbnail((MAX_SIDE, MAX_SIDE))
    elif max(image.size) < 96:   # sprites minúsculos: ampliados sem suavizar, para o modelo distinguir os píxeis
        factor = max(2, 192 // max(image.size))
        image = image.resize((image.size[0] * factor, image.size[1] * factor), Image.NEAREST)
    out = io.BytesIO()
    if alpha:
        image.save(out, "PNG", optimize=True)
    else:
        image.save(out, "JPEG", quality=85)
    return dict(data=out.getvalue(), mime="image/png" if alpha else "image/jpeg", width=image.size[0], height=image.size[1], original=original, frames=frames)


def _plain(raw, path):
    kinds = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg", b"GIF8": "image/gif"}
    mime = next((value for magic, value in kinds.items() if raw.startswith(magic)), None)
    if not mime:
        raise ValueError("Sem a biblioteca de imagens só consigo mostrar PNG, JPEG e GIF.")
    if len(raw) > MAX_RAW:
        raise ValueError("Imagem demasiado grande para mostrar sem a reduzir (%.1f MB)." % (len(raw) / 2**20))
    width = height = 0
    if mime == "image/png":
        width, height = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    elif mime == "image/gif":
        width, height = int.from_bytes(raw[6:8], "little"), int.from_bytes(raw[8:10], "little")
    return dict(data=raw, mime=mime, width=width, height=height, original=(width, height), frames=1)


def describe(shown: dict, name: str) -> str:
    """O que acompanha a imagem no resultado da ferramenta."""
    original = shown["original"]
    if shown.get("zone"):
        return ("A zona pedida de %s (x=%d, y=%d, %d×%d píxeis do ficheiro, que tem %d×%d) segue ampliada na mensagem a seguir a este resultado (vês %d×%d)."
                % (name, *shown["zone"], original[0], original[1], shown["width"], shown["height"]))
    text = "A imagem %s segue na mensagem a seguir a este resultado. Tamanho no ficheiro: %d×%d píxeis" % (name, original[0], original[1])
    if (shown["width"], shown["height"]) != tuple(original):
        text += " (vês uma versão %s para %d×%d)" % ("ampliada" if shown["width"] > original[0] else "reduzida", shown["width"], shown["height"])
    if shown["frames"] > 1:
        text += "; é animada (%d fotogramas, vês o primeiro)" % shown["frames"]
    return text + "."
