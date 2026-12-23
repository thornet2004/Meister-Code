"""Lições aprendidas (0.7.41): o que falhou e o que resultou, guardado em poucas linhas e lembrado em pedidos parecidos.

O modelo guarda uma lição com a ferramenta `licao_guardar` (a app sugere-o na revisão final quando houve passos falhados).
Ficam na pasta de definições da app, valem para todos os projectos, e o utilizador vê-as e apaga-as em Configurações → Agente.
No início de cada pedido, as que têm palavras em comum com o pedido seguem para o modelo (no máximo três).
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path

MAX_LESSONS = 150
MAX_TEXT = 300
RELEVANT = 3
LEAD = "Lições de trabalhos anteriores (guardadas por ti; são ajuda, o pedido atual tem precedência):"
HINT = (" Neste pedido houve passos que falharam antes de acertares. Se aprendeste algo que sirva noutros trabalhos (e não só neste projecto), "
        "guarda-o com licao_guardar: a situação numa frase e o que resulta noutra. Se não há nada de geral a aprender, não guardes nada.")
LOOP_HINT = (" Neste pedido ficaste a repetir a mesma coisa sem progresso: se percebeste o que te prendeu e o que te tirou de lá, é uma boa lição para guardar.")
_LOCK = threading.Lock()
_STOP = set("para como quando onde esta este esse essa isso isto mais menos muito pouco fazer faz feito com sem por que nao sim uma uns umas dos das nos nas "
            "ficheiro ficheiros projecto projeto codigo erro erros usar usa deve tem ter ser foi sao the and for with that this".split())


def _path() -> Path:
    import config
    return Path(config.config_dir()) / "licoes.json"


def _words(text) -> set:
    plain = unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode()
    return {word for word in re.findall(r"[a-z0-9_.+#-]{3,}", plain) if word not in _STOP}


def all_lessons() -> list:
    path = _path()
    try:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except (OSError, ValueError):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("id") and row.get("licao")]


def _save(rows):
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def add(situation, lesson) -> dict:
    situation, lesson = " ".join(str(situation or "").split()), " ".join(str(lesson or "").split())
    if len(situation) < 8 or len(lesson) < 8:
        raise ValueError("Indica a situação e a lição, cada uma numa frase.")
    if len(situation) > MAX_TEXT or len(lesson) > MAX_TEXT:
        raise ValueError("Cada frase tem no máximo %d caracteres: guarda só o essencial." % MAX_TEXT)
    with _LOCK:
        rows = all_lessons()
        words = _words(situation + " " + lesson)
        for row in rows:   # quase igual a uma que já existe: atualiza-a em vez de acumular
            other = _words(row.get("situacao", "") + " " + row["licao"])
            if words and other and len(words & other) / len(words | other) >= 0.7:
                row.update(situacao=situation, licao=lesson, quando=time.strftime("%Y-%m-%d"))
                _save(rows)
                return dict(guardada=True, atualizada=True, id=row["id"], total=len(rows))
        row = dict(id=uuid.uuid4().hex[:10], situacao=situation, licao=lesson, quando=time.strftime("%Y-%m-%d"))
        rows.append(row)
        rows = rows[-MAX_LESSONS:]
        _save(rows)
        return dict(guardada=True, id=row["id"], total=len(rows))


def forget(lesson_id) -> bool:
    with _LOCK:
        rows = all_lessons()
        kept = [row for row in rows if row["id"] != lesson_id]
        if len(kept) == len(rows):
            return False
        _save(kept)
        return True


def relevant(text, limit=RELEVANT) -> list:
    """As lições cuja SITUAÇÃO tem pelo menos duas palavras em comum com o pedido, as mais parecidas primeiro."""
    asked = _words(text)
    scored = []
    for index, row in enumerate(all_lessons()):
        common = asked & _words(row.get("situacao", ""))
        if len(common) >= 2:
            scored.append((len(common), index, row))
    return [row for _score, _index, row in sorted(scored, key=lambda item: (-item[0], -item[1]))[:limit]]


def prompt(text) -> str:
    rows = relevant(text)
    return "\n".join([LEAD, *("- Situação: %s → %s" % (row.get("situacao", ""), row["licao"]) for row in rows)]) if rows else ""
