"""Ponte ``Api``: média — histórico e galeria dos ficheiros que a app guardou (a geração saiu na 0.7.97).

Classe-base de ``api.Api`` (extraída de ``api.py`` sem alterações ao código).
Os métodos sem ``_`` inicial são chamados pela interface através da ponte do
pywebview. Usa atributos criados em ``Api.__init__`` e outros métodos da
instância através de ``self``.
"""

from __future__ import annotations

import config
import storage
from api_helpers import _err, _fmt_exc, _media_allowed, _ok


class MediaApi:
    # ------------------------------------------------------------------ #
    # Histórico / galeria (do contexto ativo)
    # ------------------------------------------------------------------ #
    def get_history(self, limit: int = 200) -> dict:
        try:
            cfg = config.load_config()
            if self._ensure_context(cfg):
                config.save_config(cfg)
            meta_dir, _out = config.resolve_context(cfg)
            return _ok(history=storage.load_history(meta_dir, limit=limit))
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def get_media(self, path: str) -> dict:
        try:
            cfg = config.load_config()
            if not _media_allowed(cfg, path):
                return _err("Ficheiro fora das pastas geridas pela aplicação.")
            b64 = storage.read_media_b64(path)
            if b64 is None:
                return _err("Ficheiro não encontrado no disco.")
            media, mime = storage.media_info(path)
            return _ok(b64=b64, mime=mime, media=media)
        except ValueError as exc:
            return _err(str(exc))
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def get_image(self, path: str) -> dict:
        return self.get_media(path)
