"""Ponte ``Api``: biblioteca de projectos de referência (painel «Biblioteca»).

Classe-base de ``api.Api``. O utilizador acrescenta pastas de projectos (dele ou feitos por outros modelos) e o agente
consulta-as em qualquer conversa pelas ferramentas ``biblioteca_procurar`` e ``biblioteca_ler``. A lista e os índices
ficam em ``<pasta de dados>/biblioteca``; as pastas dos projectos só são lidas. Ver ``project_library.py``.
"""
from __future__ import annotations

import copy

import config
import conversation_import
from api_helpers import _err, _ok
from project_library import ProjectLibrary

LIBRARY_TOOL_NAMES = ('biblioteca_procurar', 'biblioteca_ler')


class LibraryApi:
    def _library(self) -> ProjectLibrary:
        return ProjectLibrary(config.config_dir() / 'biblioteca')

    def get_library(self) -> dict:
        try:
            return _ok(projects=self._library().list())
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def add_library_project(self, path: str, name: str = "", note: str = "") -> dict:
        try:
            return _ok(project=self._library().add(path, name, note))
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def remove_library_project(self, project_id: str) -> dict:
        try:
            return _ok(**self._library().remove(project_id))
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def refresh_library_project(self, project_id: str) -> dict:
        try:
            return _ok(project=self._library().refresh(project_id))
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def search_library(self, query: str, limit: int = 8) -> dict:
        try:
            return _ok(**self._library().search(query, limit))
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def discover_conversations(self) -> dict:
        """Conversas guardadas de outros programas (Codex, Claude Code) que se podem importar para a biblioteca."""
        try:
            return _ok(sources=conversation_import.discover())
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def import_conversations(self, kind: str) -> dict:
        try:
            return _ok(**self._library().import_conversations(kind))
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def _library_filter_tools(self, tools):
        """Sem projectos na biblioteca as duas ferramentas saem da lista (não gastam janela). Com projectos, a descrição
        de ``biblioteca_procurar`` passa a dizer quais são, para o modelo saber quando vale a pena procurar."""
        if not any(tool['function']['name'] in LIBRARY_TOOL_NAMES for tool in tools):
            return tools
        try:
            names = self._library().names()
        except Exception:  # noqa: BLE001
            names = []
        if not names:
            return [tool for tool in tools if tool['function']['name'] not in LIBRARY_TOOL_NAMES]
        listing = '; '.join(item['name'] + (' (' + item['note'][:80] + ')' if item['note'] else '') for item in names[:25])
        result = []
        for tool in tools:
            if tool['function']['name'] == 'biblioteca_procurar':
                tool = copy.deepcopy(tool)
                tool['function']['description'] += ' Projectos na biblioteca agora: ' + listing + '.'
            result.append(tool)
        return result
