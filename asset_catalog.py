"""Catálogo de assets de um projecto (0.7.44): imagens, sons e fontes, com o que cada um é.

Pedido do user (11/12/2026): o modelo local falha a montar um jogo a partir de assets porque escolhe os ficheiros pelo
nome. Aqui a app mede cada ficheiro (tamanho, transparência, se parece uma folha de sprites e de quantos quadros) e o
modelo que vê imagens descreve cada um UMA vez; fica tudo em `<meta>/assets.json`, e o modelo de conversa consulta o
catálogo em vez de adivinhar.

O que é medido é um facto; a grelha de uma folha de sprites é um palpite e diz que o é; a descrição é de um modelo e
pode estar errada. Nada sai do PC além das imagens enviadas ao modelo de visão do provedor que o utilizador já usa.
"""
import json
import os
import threading
import time
import wave
from pathlib import Path

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
SOUNDS = {".wav", ".ogg", ".mp3", ".flac", ".m4a", ".opus"}
FONTS = {".ttf", ".otf", ".woff", ".woff2", ".fnt"}
KINDS = {"imagem": IMAGES, "som": SOUNDS, "fonte": FONTS}
SKIP = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", ".meister", ".idea", ".vscode", "Ferramentas", "site-packages", ".godot", ".import"}
MAX_FILES = 3000          # ficheiros no catálogo
MAX_PIXELS = 4096 * 4096  # acima disto não se procura a grelha
DESCRIBE_MAX = 240
DESCRIBE = ("Isto é um ficheiro de um projecto (provavelmente um jogo ou uma app). Diz numa só frase curta, em português, o que é e para que serve: "
            "personagem, inimigo, fundo, tile de chão, botão, ícone, efeito, letra, etc.; o estilo e as cores principais; e, se for uma folha de sprites, "
            "quantos quadros tem e o que mostram (andar, saltar, explosão…). Não comeces por «A imagem mostra». Sem listas, sem mais de 200 caracteres.")
_LOCK = threading.Lock()


def kind_of(path) -> str:
    suffix = Path(path).suffix.lower()
    return next((kind for kind, group in KINDS.items() if suffix in group), "")


def scan(root, folder=".") -> list:
    """Caminhos relativos (com /) dos assets debaixo de `folder`, por ordem; pára em MAX_FILES."""
    root = Path(root).resolve()
    start = (root / folder).resolve()
    if not start.is_dir() or (start != root and root not in start.parents):
        raise ValueError("A pasta não existe dentro do projecto: " + str(folder))
    found = []
    for base, dirs, files in os.walk(start):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for name in sorted(files):
            if kind_of(name):
                found.append((Path(base) / name).relative_to(root).as_posix())
                if len(found) >= MAX_FILES:
                    return found
    return found


def _runs(flags) -> list:
    """[(início, fim)] de cada troço seguido de colunas (ou linhas) com alguma coisa desenhada."""
    runs, start = [], None
    for position, used in enumerate(flags):
        if used and start is None:
            start = position
        elif not used and start is not None:
            runs.append((start, position))
            start = None
    if start is not None:
        runs.append((start, len(flags)))
    return runs


def _cells(runs, total) -> int:
    """Quantas células iguais há num eixo, se os troços desenhados forem regulares; 0 se não der para dizer."""
    count = len(runs)
    if count < 2:
        return 0
    starts = [run[0] for run in runs]
    steps = [b - a for a, b in zip(starts, starts[1:])]
    if max(steps) - min(steps) > max(2, 0.2 * max(steps)):
        return 0
    step = sum(steps) / len(steps)
    guess = round(total / step) if step else 0
    return guess if guess >= count and abs(guess * step - total) <= step * 0.6 else count


def sheet_guess(image):
    """Palpite da grelha de uma folha de sprites: dict(colunas, linhas, largura, altura, como) ou None.
    Primeiro pelos intervalos transparentes entre quadros; se não houver, pela proporção (largura múltipla da altura)."""
    width, height = image.size
    if width * height > MAX_PIXELS or max(width, height) < 16:
        return None
    columns = rows = 0
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        from PIL import Image
        alpha = image.convert("RGBA").getchannel("A").point(lambda value: 255 if value > 8 else 0).convert("F")
        from array import array
        column_runs = _runs([value > 0 for value in array("f", alpha.resize((width, 1), Image.BOX).tobytes())])
        row_runs = _runs([value > 0 for value in array("f", alpha.resize((1, height), Image.BOX).tobytes())])
        columns, rows = _cells(column_runs, width), _cells(row_runs, height)
        if not columns and not rows and (len(column_runs) > 1 or len(row_runs) > 1):
            return None   # vários desenhos soltos, de tamanhos diferentes: não é uma grelha, e a proporção aqui só enganava
    if columns >= 2 or rows >= 2:
        columns, rows = max(columns, 1), max(rows, 1)
        return dict(colunas=columns, linhas=rows, largura=round(width / columns), altura=round(height / rows), como="pelos intervalos transparentes")
    if height and width % height == 0 and 2 <= width // height <= 64:
        return dict(colunas=width // height, linhas=1, largura=height, altura=height, como="palpite pela proporção")
    if width and height % width == 0 and 2 <= height // width <= 64:
        return dict(colunas=1, linhas=height // width, largura=width, altura=width, como="palpite pela proporção")
    return None


def facts(path) -> dict:
    """O que se mede no ficheiro, sem modelo nenhum."""
    path = Path(path)
    kind = kind_of(path)
    entry = dict(tipo=kind, bytes=path.stat().st_size)
    if kind == "imagem":
        try:
            from PIL import Image
            with Image.open(path) as image:
                entry.update(largura=image.size[0], altura=image.size[1])
                frames = int(getattr(image, "n_frames", 1) or 1)
                if frames > 1:
                    entry["fotogramas"] = frames
                if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
                    entry["transparente"] = True
                sheet = sheet_guess(image) if frames == 1 else None
                if sheet:
                    entry["folha"] = sheet
        except Exception as exc:  # noqa: BLE001  (ficheiro estragado ou formato que o Pillow não abre: fica só o tamanho)
            entry["problema"] = str(exc)[:120]
    elif kind == "som" and path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as sound:
                rate = sound.getframerate() or 1
                entry.update(segundos=round(sound.getnframes() / rate, 2), canais=sound.getnchannels(), hz=rate)
        except Exception as exc:  # noqa: BLE001
            entry["problema"] = str(exc)[:120]
    return entry


def line(relative, entry) -> str:
    """Uma linha do catálogo, curta, para o modelo ler."""
    parts = []
    if entry.get("largura"):
        parts.append("%d×%d" % (entry["largura"], entry["altura"]))
    if entry.get("fotogramas"):
        parts.append("animada, %d fotogramas" % entry["fotogramas"])
    if entry.get("folha"):
        sheet = entry["folha"]
        parts.append("folha %d×%d de %d×%d (%s)" % (sheet["colunas"], sheet["linhas"], sheet["largura"], sheet["altura"], sheet["como"]))
    if entry.get("transparente"):
        parts.append("com transparência")
    if entry.get("segundos") is not None:
        parts.append("%.2f s" % entry["segundos"])
    if not parts:
        size = entry.get("bytes", 0)
        parts.append("%.1f MB" % (size / 2**20) if size >= 2**20 else "%d KB" % max(1, size // 1024))
    if entry.get("problema"):
        parts.append("não abre: " + entry["problema"])
    text = "%s [%s] %s" % (relative, entry.get("tipo", "?"), ", ".join(parts))
    return text + (" — " + entry["descricao"] if entry.get("descricao") else "")


class Catalog:
    def __init__(self, meta_dir, root):
        self.path = Path(meta_dir) / "assets.json"
        self.root = Path(root).resolve()

    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data.get("ficheiros"), dict) else dict(ficheiros={})
        except (OSError, ValueError, AttributeError):
            return dict(ficheiros={})

    def save(self, data) -> None:
        with _LOCK:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temp, self.path)

    def refresh(self, folder=".") -> dict:
        """Mede o que é novo ou mudou debaixo de `folder` e tira o que desapareceu. Devolve dict(total, novos, mudados, retirados)."""
        data = self.load()
        files = data["ficheiros"]
        present = scan(self.root, folder)
        prefix = "" if Path(folder).as_posix() in (".", "") else (self.root / folder).resolve().relative_to(self.root).as_posix() + "/"
        new = changed = 0
        for relative in present:
            stat = (self.root / relative).stat()
            mark = [stat.st_size, stat.st_mtime_ns]
            old = files.get(relative)
            if old and old.get("marca") == mark:
                continue
            entry = facts(self.root / relative)
            entry["marca"] = mark   # ficheiro alterado: a descrição antiga já não vale
            files[relative] = entry
            new, changed = new + (old is None), changed + (old is not None)
        gone = [relative for relative in files if relative.startswith(prefix) and relative not in set(present)]
        for relative in gone:
            del files[relative]
        data["atualizado"] = time.strftime("%Y-%m-%d %H:%M")
        self.save(data)
        return dict(total=len(files), novos=new, mudados=changed, retirados=len(gone), cheio=len(present) >= MAX_FILES)

    def pending(self, folder=".") -> list:
        """Imagens ainda sem descrição (as que abrem), por ordem."""
        prefix = "" if Path(folder).as_posix() in (".", "") else Path(folder).as_posix().strip("/") + "/"
        return [relative for relative, entry in sorted(self.load()["ficheiros"].items())
                if entry.get("tipo") == "imagem" and not entry.get("descricao") and not entry.get("problema") and relative.startswith(prefix)]

    def describe(self, relative, text) -> None:
        data = self.load()
        if relative in data["ficheiros"]:
            data["ficheiros"][relative]["descricao"] = " ".join(str(text).split())[:DESCRIBE_MAX]
            self.save(data)

    def counts(self) -> dict:
        files = self.load()["ficheiros"].values()
        return dict(total=len(files), imagens=sum(1 for e in files if e.get("tipo") == "imagem"), sons=sum(1 for e in files if e.get("tipo") == "som"),
                    fontes=sum(1 for e in files if e.get("tipo") == "fonte"), descritas=sum(1 for e in files if e.get("descricao")))

    def search(self, text="", kind="", folder="", limit=40) -> list:
        """Linhas do catálogo que têm TODAS as palavras pedidas (no caminho ou na descrição), as mais certeiras primeiro."""
        import unicodedata

        def plain(value):
            return "".join(c for c in unicodedata.normalize("NFD", str(value).lower()) if unicodedata.category(c) != "Mn")
        words = [word for word in plain(text).replace(",", " ").split() if len(word) > 1]
        prefix = Path(folder).as_posix().strip("/") + "/" if folder and Path(folder).as_posix() not in (".", "") else ""
        hits = []
        for relative, entry in sorted(self.load()["ficheiros"].items()):
            if (kind and entry.get("tipo") != kind) or not relative.startswith(prefix):
                continue
            name, description = plain(relative), plain(entry.get("descricao", ""))
            if all(word in name or word in description for word in words):
                hits.append((-sum(2 if word in name else 1 for word in words), relative, entry))
        return [line(relative, entry) for _score, relative, entry in sorted(hits, key=lambda hit: hit[:2])[:max(1, min(int(limit or 40), 200))]]

    def hint(self) -> str:
        """Uma linha para o contexto do projecto, se houver catálogo."""
        counts = self.counts()
        if not counts["total"]:
            return ""
        return ("Este projecto tem um catálogo de assets (%d imagens, %d sons, %d fontes; %d imagens descritas). Antes de escolheres uma imagem ou um som, "
                "procura-o com assets_procurar: diz o tamanho, se é folha de sprites e o que mostra. Não escolhas pelo nome do ficheiro."
                % (counts["imagens"], counts["sons"], counts["fontes"], counts["descritas"]))
