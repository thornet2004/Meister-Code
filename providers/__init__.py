"""Registo de adaptadores de provedores por `kind` (família).

Cada família de provedor oferece a conversa:
  - "chat":  chat(provider, model, messages, tools, params) -> dict normalizado

A geração de imagem, vídeo e áudio saiu na 0.7.97; com ela saíram as famílias que só serviam para isso
(Replicate, fal.ai, Kie.ai).

Acrescentar um provedor do mesmo tipo é só config (pela UI). Uma família nova
é um módulo com `chat` registado aqui — o resto da app não muda.
"""

from __future__ import annotations

from typing import Callable

from . import openrouter
from . import multi
from .base import ProviderError

__all__ = [
    "ProviderError",
    "get_adapter",
    "get_chat_adapter",
    "available_kinds",
    "family_caps",
    "CAP_FUNCS",
    "known",
]

# capacidade -> nome da função no módulo da família
CAP_FUNCS = {
    "chat": "chat",
}

# família -> capacidades
_FAMILIES: dict[str, dict] = {
    "openrouter": {
        "label": "OpenRouter",
        "chat": openrouter.chat,
    },
    'openai':{'label':'OpenAI','chat':multi.openai},
    'anthropic':{'label':'Anthropic','chat':multi.anthropic},
    'google':{'label':'Google Gemini','chat':multi.google},
    'ollama':{'label':'Ollama','chat':multi.compatible},
    'lmstudio':{'label':'LM Studio','chat':multi.compatible},
    'together':{'label':'Together AI','chat':multi.compatible},
    'fireworks':{'label':'Fireworks AI','chat':multi.compatible},
    'deepinfra':{'label':'DeepInfra','chat':multi.compatible},
    'cometapi':{'label':'CometAPI','chat':multi.compatible},
    'apimart':{'label':'APIMart','chat':multi.compatible},
    'openai-compatible':{'label':'OpenAI compatível','chat':multi.compatible},
}

# kinds antigos/alternativos -> família
_ALIASES: dict[str, str] = {
    "openrouter-image": "openrouter",
    "openrouter-chat": "openrouter",
}


def _family(kind: str) -> dict:
    key = _ALIASES.get(kind, kind)
    fam = _FAMILIES.get(key)
    if fam is None:
        disponiveis = ", ".join(sorted(_FAMILIES)) or "(nenhum)"
        raise ProviderError(
            f"Tipo de provedor desconhecido: '{kind}'. "
            f"Disponíveis: {disponiveis}."
        )
    return fam


_CAP_LABEL = {
    "chat": "suporta chat de texto",
}


def get_adapter(kind: str, capability: str) -> Callable:
    """Devolve a função de uma capacidade (só há 'chat')."""
    fn = _family(kind).get(capability)
    if fn is None:
        raise ProviderError(f"O provedor '{kind}' não {_CAP_LABEL.get(capability, capability)}.")
    return fn


def get_chat_adapter(kind: str) -> Callable:
    adapter=get_adapter(kind, "chat")
    def safe(provider,*args,**kwargs):
        try:return adapter(provider,*args,**kwargs)
        except Exception as exc:
            secret=provider.get('api_key','');message=str(exc)
            if secret:message=message.replace(secret,'[credencial oculta]')
            raise ProviderError(message) from None
    return safe


def available_kinds() -> list[str]:
    return sorted(_FAMILIES)


def family_caps(kind: str) -> dict:
    """Diz que capacidades a família suporta."""
    fam = _family(kind)
    return {cap: cap in fam for cap in CAP_FUNCS}

def known(kind: str) -> bool:
    """Se a app ainda sabe falar com este tipo de provedor."""
    return _ALIASES.get(kind, kind) in _FAMILIES


def provider_presets():return dict(multi.PRESETS)

def list_models(provider):return multi.models(provider)

def interruption(result):
    """Known terminal conditions must not become successful task completions."""
    reason=str(result.get('finish_reason') or '').lower()
    if reason in ('length','max_tokens','max_output_tokens','incomplete','pause_turn'):
        return dict(state='limited',reason=reason,message='O provedor interrompeu a resposta ('+reason+'). O trabalho ficou guardado e pode ser retomado.')
    if reason in ('content_filter','safety','recitation','blocklist','prohibited_content','refusal','error','malformed_function_call','unexpected_tool_call'):
        return dict(state='error',reason=reason,message='O provedor terminou a resposta ('+reason+'). O trabalho não foi marcado como concluído.')
    return None
