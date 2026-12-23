"""Folhas de sprites (0.7.45): cortar uma folha em quadros e juntar quadros numa folha.

Complementa o catálogo de assets: o catálogo diz que grelha a folha parece ter; aqui corta-se a sério, e o resultado diz
o tamanho de cada quadro e quantos ficaram, que é o que o código do jogo precisa de saber. Só cria ficheiros novos:
recusa-se a escrever por cima do que já existe, a não ser que se peça.
"""
from pathlib import Path

MAX_FRAMES = 512
MAX_SIDE = 8192
FORMATS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def _open(path):
    from PIL import Image
    path = Path(path)
    if path.suffix.lower() not in FORMATS:
        raise ValueError("Não é uma imagem suportada: " + path.name)
    try:
        image = Image.open(path)
        image.load()
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Não consegui abrir %s: %s" % (path.name, str(exc)[:120])) from exc
    return image.convert("RGBA")


def _number(value, name):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError("«%s» tem de ser um número inteiro." % name) from None
    if number < 1:
        raise ValueError("«%s» tem de ser pelo menos 1." % name)
    return number


def grid(image, columns=None, rows=None, width=None, height=None) -> tuple:
    """(colunas, linhas, largura, altura) a partir do que foi dado; sem nada, o palpite do catálogo. ValueError se não der."""
    total_width, total_height = image.size
    if width or height:
        width = _number(width or height, "largura")
        height = _number(height or width, "altura")
        columns, rows = total_width // width, total_height // height
    elif columns or rows:
        columns, rows = _number(columns or 1, "colunas"), _number(rows or 1, "linhas")
        width, height = total_width // columns, total_height // rows
    else:
        import asset_catalog
        guess = asset_catalog.sheet_guess(image)
        if not guess:
            raise ValueError("Não consegui adivinhar a grelha desta folha (%d×%d píxeis). Indica «colunas» e «linhas», ou a «largura» e a «altura» de um quadro." % image.size)
        columns, rows, width, height = guess["colunas"], guess["linhas"], guess["largura"], guess["altura"]
    if not columns or not rows or not width or not height:
        raise ValueError("Com essa grelha os quadros não cabem na folha (%d×%d píxeis)." % image.size)
    if columns * rows > MAX_FRAMES:
        raise ValueError("São %d quadros; o máximo é %d. Confirma a grelha." % (columns * rows, MAX_FRAMES))
    return columns, rows, width, height


def cut(path, folder, columns=None, rows=None, width=None, height=None, replace=False) -> dict:
    """Corta a folha em quadros PNG numerados por linhas (esquerda → direita, cima → baixo). Quadros vazios não são escritos."""
    path, folder = Path(path), Path(folder)
    image = _open(path)
    columns, rows, width, height = grid(image, columns, rows, width, height)
    digits = max(2, len(str(columns * rows - 1)))
    names = [folder / ("%s_%0*d.png" % (path.stem, digits, index)) for index in range(columns * rows)]
    if not replace and any(name.exists() for name in names):
        raise ValueError("Já há quadros com estes nomes em %s. Escolhe outra «pasta» ou pede «substituir»." % folder.name)
    folder.mkdir(parents=True, exist_ok=True)
    written, empty = [], 0
    for index, name in enumerate(names):
        left, top = (index % columns) * width, (index // columns) * height
        frame = image.crop((left, top, left + width, top + height))
        if frame.getchannel("A").getextrema()[1] == 0:   # quadro todo transparente: é espaço vazio no fim da folha
            empty += 1
            continue
        frame.save(name, "PNG")
        written.append(name)
    leftover = (image.size[0] - columns * width, image.size[1] - rows * height)
    return dict(files=written, columns=columns, rows=rows, width=width, height=height, empty=empty, leftover=leftover, sheet=image.size)


def join(paths, output, columns=None, align="centro", replace=False) -> dict:
    """Junta imagens numa folha, pela ordem dada. Cada célula tem o tamanho do maior quadro; os menores ficam ao centro ou em baixo."""
    from PIL import Image
    paths, output = [Path(item) for item in paths], Path(output)
    if not paths:
        raise ValueError("Não há imagens para juntar.")
    if len(paths) > MAX_FRAMES:
        raise ValueError("São %d imagens; o máximo é %d." % (len(paths), MAX_FRAMES))
    if output.suffix.lower() != ".png":
        raise ValueError("A folha é escrita em PNG: o nome de saída tem de acabar em .png.")
    if output.exists() and not replace:
        raise ValueError("Já existe %s. Escolhe outro nome ou pede «substituir»." % output.name)
    if align not in ("centro", "baixo"):
        raise ValueError("«alinhar» é «centro» ou «baixo».")
    frames = [_open(item) for item in paths]
    width, height = max(frame.size[0] for frame in frames), max(frame.size[1] for frame in frames)
    columns = _number(columns, "colunas") if columns else len(frames)
    columns = min(columns, len(frames))
    rows = -(-len(frames) // columns)
    if columns * width > MAX_SIDE or rows * height > MAX_SIDE:
        raise ValueError("A folha ficava com %d×%d píxeis; o máximo é %d de lado. Usa mais ou menos colunas." % (columns * width, rows * height, MAX_SIDE))
    sheet = Image.new("RGBA", (columns * width, rows * height), (0, 0, 0, 0))
    for index, frame in enumerate(frames):
        left = (index % columns) * width + (width - frame.size[0]) // 2
        top = (index // columns) * height + ((height - frame.size[1]) if align == "baixo" else (height - frame.size[1]) // 2)
        sheet.paste(frame, (left, top))
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output, "PNG")
    return dict(file=output, columns=columns, rows=rows, width=width, height=height, frames=len(frames), sheet=sheet.size, uneven=len({frame.size for frame in frames}) > 1)
