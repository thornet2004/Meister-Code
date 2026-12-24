"""Novidades no catálogo: ferramentas e integrações MCP que surgiram desde a última vez.

A app guarda em ``config`` as chaves já vistas (``catalog_seen``). Só assinala o
que é NOVO — apareceu depois de a app já conhecer o catálogo. Na PRIMEIRA vez
(``catalog_seen_initialized`` ainda não marcado) marca tudo o que já existe como
visto e não avisa nada, para não chatear com o catálogo inteiro numa atualização.

Lógica pura e testável: lê e escreve só o dicionário de configuração que recebe;
quem o grava é a ponte.
"""
from __future__ import annotations

SEEN_KEY = "catalog_seen"
INIT_KEY = "catalog_seen_initialized"


def seen_sets(cfg) -> tuple:
    data = cfg.get(SEEN_KEY) or {}
    return set(data.get("tools") or []), set(data.get("presets") or [])


def selectable_tool(row) -> bool:
    """Uma ferramenta que a app sabe instalar sozinha e que ainda não está instalada."""
    return bool(row.get("automatic")) and row.get("status") != "installed"


def selectable_preset(row) -> bool:
    """Uma integração MCP ainda sem servidor criado (por ativar/configurar)."""
    return not row.get("server_id")


def all_keys(tool_rows, preset_rows) -> tuple:
    return [row["key"] for row in tool_rows], [row["kind"] for row in preset_rows]


def new_items(cfg, tool_rows, preset_rows) -> dict:
    """``{initialized, tools, presets}``.

    Quando ``initialized`` é ``False``, ainda não houve primeira marcação: a ponte
    deve marcar tudo como visto e não mostrar aviso. Caso contrário, ``tools`` e
    ``presets`` são as novidades por instalar/ativar."""
    if not cfg.get(INIT_KEY):
        return {"initialized": False, "tools": [], "presets": []}
    seen_tools, seen_presets = seen_sets(cfg)
    tools = [row for row in tool_rows if row.get("key") not in seen_tools and selectable_tool(row)]
    presets = [row for row in preset_rows if row.get("kind") not in seen_presets and selectable_preset(row)]
    return {"initialized": True, "tools": tools, "presets": presets}


def with_seen(cfg, tool_keys, preset_kinds) -> dict:
    """Marca estas chaves como vistas (e inicializa). Devolve o mesmo ``cfg``, alterado."""
    seen_tools, seen_presets = seen_sets(cfg)
    seen_tools.update(k for k in tool_keys if isinstance(k, str))
    seen_presets.update(k for k in preset_kinds if isinstance(k, str))
    cfg[SEEN_KEY] = {"tools": sorted(seen_tools), "presets": sorted(seen_presets)}
    cfg[INIT_KEY] = True
    return cfg
