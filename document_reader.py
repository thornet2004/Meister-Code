"""Texto de documentos PDF e Word da pasta do projecto (ferramenta `ler_documento`, 0.7.38).

Para manuais, enunciados e documentos de desenho: o `ler_ficheiro` só lê texto simples. O PDF lê-se com o pypdf; o
Word (.docx) é um zip com XML e lê-se sem dependências. Entrega-se por partes, para não encher a janela de contexto.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

FORMATS = {".pdf", ".docx"}
MAX_FILE = 60 * 2**20
MAX_CHARS = 24000      # texto entregue de cada vez
MAX_PAGES = 40         # páginas extraídas por pedido, no máximo (a extração de um PDF é lenta)
BLOCK = 3000           # tamanho de uma «página» de um Word, que não tem páginas no ficheiro
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _tidy(text) -> str:
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text or "")).strip()


class _Pdf:
    """Páginas de um PDF, extraídas só quando pedidas (um manual de centenas de páginas demora minutos a extrair todo)."""

    def __init__(self, path):
        try:
            import pypdf
        except ImportError as exc:
            raise ValueError("Falta a biblioteca que lê PDF (pypdf).") from exc
        import logging
        logging.getLogger("pypdf").setLevel(logging.ERROR)   # os avisos de PDF mal formados não interessam ao registo da app
        try:
            self.reader = pypdf.PdfReader(str(path))
            if self.reader.is_encrypted and not self.reader.decrypt(""):
                raise ValueError("O PDF está protegido por palavra-passe.")
            self.total = len(self.reader.pages)
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ValueError("Não consegui ler o PDF: " + str(exc)[:160]) from exc

    def __len__(self):
        return self.total

    def __getitem__(self, index):
        try:
            return _tidy(self.reader.pages[index].extract_text() or "")
        except Exception as exc:  # noqa: BLE001
            return "[não consegui extrair o texto desta página: %s]" % str(exc)[:100]


def _paragraph(node) -> str:
    out = []
    for item in node.iter():
        if item.tag == _W + "t":
            out.append(item.text or "")
        elif item.tag in (_W + "tab",):
            out.append("\t")
        elif item.tag in (_W + "br", _W + "cr"):
            out.append("\n")
    text = "".join(out).strip()
    style = node.find(_W + "pPr/" + _W + "pStyle")
    level = re.search(r"(?:Heading|Ttulo|Título|Titulo)\s*(\d)", (style.get(_W + "val") if style is not None else "") or "", re.I)
    return ("#" * int(level.group(1)) + " " + text) if level and text else text


def _docx(path) -> list:
    try:
        with zipfile.ZipFile(path) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise ValueError("O ficheiro não é um documento Word (.docx) válido.") from exc
    body = root.find(_W + "body")
    lines = []
    for node in (body if body is not None else []):
        if node.tag == _W + "p":
            lines.append(_paragraph(node))
        elif node.tag == _W + "tbl":
            for row in node.iter(_W + "tr"):
                lines.append(" | ".join(" ".join(filter(None, (_paragraph(p) for p in cell.iter(_W + "p")))) for cell in row.iter(_W + "tc")))
            lines.append("")
    blocks, current = [], ""
    for line in _tidy("\n".join(lines)).split("\n"):
        if current and len(current) + len(line) > BLOCK:
            blocks.append(current.rstrip())
            current = ""
        current += line + "\n"
    return blocks + ([current.rstrip()] if current.strip() else [])


def read(path, page=1) -> dict:
    """dict(texto, tipo, paginas, de, ate, seguinte, vazias). ValueError com a razão, se não der.
    `vazias` conta as páginas sem texto ENTRE as entregues (de…ate), não as do documento todo."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind not in FORMATS:
        raise ValueError("Só leio PDF e Word (.docx). Para texto usa ler_ficheiro; para imagens, ver_imagem; para Excel, excel_analisar.")
    if path.stat().st_size > MAX_FILE:
        raise ValueError("Documento demasiado grande (%.0f MB; máximo %d MB)." % (path.stat().st_size / 2**20, MAX_FILE // 2**20))
    units = _Pdf(path) if kind == ".pdf" else _docx(path)
    total = len(units)
    if not total:
        raise ValueError("O documento não tem texto.")
    try:
        first = int(page or 1)
    except (TypeError, ValueError):
        first = 1
    if not 1 <= first <= total:
        raise ValueError("Página %d não existe: o documento tem %d." % (first, total))
    parts, size, last, empty = [], 0, first - 1, 0
    for index in range(first, min(total, first + MAX_PAGES - 1) + 1):
        text = units[index - 1]
        if parts and size + len(text) > MAX_CHARS:
            break
        if text:
            parts.append("--- %s %d ---\n%s" % ("página" if kind == ".pdf" else "parte", index, text[:MAX_CHARS]))
        else:
            empty += 1
        size, last = size + len(text), index
    if not parts and last >= total and first == 1:
        raise ValueError("O PDF não tem texto: parece digitalizado (só imagens)." if kind == ".pdf" else "O documento não tem texto.")
    return dict(texto="\n\n".join(parts), tipo="PDF" if kind == ".pdf" else "Word", paginas=total, de=first, ate=last,
                seguinte=last + 1 if last < total else None, vazias=empty)
