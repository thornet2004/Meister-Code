"""Registo automático dos trabalhos que o modelo não conseguiu acabar (0.7.73).

Quem decide e escreve é a app, não o modelo: o modelo que falhou também pode falhar a contar o que lhe aconteceu. O registo vive na
base da rig (rota /v1/falhas do porteiro), para não se perder se o PC for formatado (pedido do user, 26/12/2026). O falhas.sqlite deste
PC é só a fila do que ainda não chegou lá: entregue o registo, sai daqui. Sem rig, com a partilha desligada ou com uma chave que não é
de dono nem de administrador, fica na fila. Vai limpo de segredos e dados pessoais. À parte, se a falha foi do modelo da rig, segue
também uma ficha para a base partilhada (work_reports.py), com até três tentativas. Um erro aqui nunca estraga o pedido.
"""
from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path

LOCAL, PENDING, SENT = 0, 1, 2
MAX_ROWS = 500
MAX_TRIES = 3
ROUTE = "/v1/falhas"
_FIELDS = ("ref", "quando", "modelo", "estado", "motivo", "tarefa", "resumo")
_SENDING = threading.Lock()
WHY = {"limited": "O pedido atingiu um limite.", "validation_failed": "As verificações do projeto não passaram.", "error": "O pedido acabou com um erro.",
       "handed_over": "O modelo ficou bloqueado e o pedido passou para o modelo de ajuda."}


def reason(state, stop_reason="", unfinished=0, struggled=False) -> str:
    """Porque é que o trabalho conta como falhado, ou '' se não conta."""
    if state == "completed":
        return stop_reason or ("O modelo deu o trabalho por acabado com %d tarefa(s) por concluir." % unfinished if unfinished else "")
    if state == "cancelled":   # carregar em Parar só é uma falha do modelo se ele já andava às voltas
        return "A pessoa interrompeu o pedido depois de o modelo falhar várias vezes." if struggled else ""
    if state == "needs_resolution":   # está à espera da pessoa, não falhou
        return ""
    return stop_reason or WHY.get(state, "O pedido não chegou ao fim.")


def path() -> Path:
    import config
    return Path(config.config_dir()) / "falhas.sqlite"


def _open(where):
    base = sqlite3.connect(str(where), timeout=3)
    base.row_factory = sqlite3.Row
    base.execute("CREATE TABLE IF NOT EXISTS falhas (id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT, quando TEXT, modelo TEXT, estado TEXT, motivo TEXT, "
                 "tarefa TEXT, resumo TEXT, envio INTEGER, tentativas INTEGER DEFAULT 0, entregue INTEGER DEFAULT 0)")
    return base


def _tidy(base):
    """Sai da fila o que já está na rig e não tem ficha à espera."""
    base.execute("DELETE FROM falhas WHERE entregue=1 AND envio<>?", (PENDING,))


def add(where, *, model_id, state, why, task, summary, share) -> int:
    """Guarda a falha e devolve o número dela (0 se não conseguiu)."""
    try:
        with closing(_open(where)) as base, base:
            key = base.execute("INSERT INTO falhas (ref, quando, modelo, estado, motivo, tarefa, resumo, envio) VALUES (?,?,?,?,?,?,?,?)",
                               (uuid.uuid4().hex, time.strftime("%Y-%m-%d %H:%M"), str(model_id or "")[:80], state, why[:600], task[:300], summary, PENDING if share else LOCAL)).lastrowid
            base.execute("DELETE FROM falhas WHERE id <= ?", (key - MAX_ROWS,))
            return key
    except (sqlite3.Error, OSError):
        return 0


def settle(where, key, sent) -> None:
    """Depois de uma tentativa de envio: enviada, ou mais uma tentativa gasta (à terceira fica só neste PC)."""
    try:
        with closing(_open(where)) as base, base:
            if sent:
                base.execute("UPDATE falhas SET envio=? WHERE id=?", (SENT, key))
            else:
                base.execute("UPDATE falhas SET tentativas=tentativas+1, envio=CASE WHEN tentativas+1>=? THEN ? ELSE envio END WHERE id=?", (MAX_TRIES, LOCAL, key))
            _tidy(base)
    except (sqlite3.Error, OSError):
        pass


def pending(where, model_id):
    """A falha mais antiga deste modelo que ainda não chegou à rig, ou None."""
    if not Path(where).exists():
        return None
    try:
        with closing(_open(where)) as base:
            row = base.execute("SELECT * FROM falhas WHERE envio=? AND modelo=? ORDER BY id LIMIT 1", (PENDING, str(model_id or "")[:80])).fetchone()
            return dict(row) if row else None
    except (sqlite3.Error, OSError):
        return None


def _waiting(where, limit) -> list:
    if not Path(where).exists():
        return []
    try:
        with closing(_open(where)) as base:
            return [dict(row) for row in base.execute("SELECT * FROM falhas WHERE entregue=0 ORDER BY id DESC LIMIT ?", (limit,))]
    except (sqlite3.Error, OSError):
        return []


def deliver(target):
    """Em segundo plano: entrega à rig o que está na fila. Devolve o fio, ou None se não há nada a fazer. Repetir não duplica (ref)."""
    where = path()
    if not target or not _waiting(where, 1):
        return None

    def work():
        import work_reports
        with _SENDING:
            for row in reversed(_waiting(where, MAX_ROWS)):
                if not (work_reports.ask(target, "POST", ROUTE, {k: row[k] for k in _FIELDS}) or {}).get("ok"):
                    return
                try:
                    with closing(_open(where)) as base, base:
                        base.execute("UPDATE falhas SET entregue=1 WHERE id=?", (row["id"],))
                        _tidy(base)
                except (sqlite3.Error, OSError):
                    return
    thread = threading.Thread(target=work, name="falhas-para-a-rig", daemon=True)
    thread.start()
    return thread


def rows(target=None, limit=200) -> dict:
    """O que está na rig mais o que ainda espera neste PC, do mais recente para o mais antigo. `rig`: se a rig respondeu."""
    import work_reports
    stored = (work_reports.ask(target, "GET", ROUTE) or {}).get("falhas") if target else None
    shown = ("ref", "quando", "modelo", "estado", "motivo", "tarefa")
    there = [dict({k: str(row.get(k) or "") for k in shown}, na_rig=True) for row in stored if isinstance(row, dict)] if isinstance(stored, list) else []
    known = {row["ref"] for row in there}
    here = [dict({k: row[k] for k in shown}, na_rig=False) for row in _waiting(path(), limit) if row["ref"] not in known]
    return dict(falhas=sorted([*there, *here], key=lambda row: row["quando"], reverse=True)[:limit], rig=isinstance(stored, list))


def clear(target=None) -> bool:
    """Apaga o registo todo, na rig e neste PC. Se a rig não confirmar, não apaga nada e devolve False."""
    import work_reports
    with _SENDING:
        if target and not (work_reports.ask(target, "DELETE", ROUTE) or {}).get("ok"):
            return False
        where = path()
        if where.exists():
            with closing(_open(where)) as base:
                with base:
                    base.execute("DELETE FROM falhas")
                base.execute("VACUUM")
    return True
