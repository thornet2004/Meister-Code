"""Adaptador da OpenRouter: conversa (``chat``), com ou sem resposta a chegar aos poucos.

A geração de imagem, vídeo e áudio saiu na 0.7.97.
"""

from __future__ import annotations

import json
import time

import requests

from .base import ProviderError

CHAT_TIMEOUT = 300
VIDEO_POLL_INTERVAL = 6     # segundos entre verificações do estado
VIDEO_MAX_WAIT = 480        # tempo máximo à espera de um vídeo


def _headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        # Recomendados pela OpenRouter para identificar a app (opcionais).
        "HTTP-Referer": "https://localhost/gerador-imagens",
        "X-Title": "MeisterCode",
    }


def _resumo(obj, limite: int = 1500) -> str:
    try:
        texto = json.dumps(obj, ensure_ascii=False)[:limite]
    except (TypeError, ValueError):
        texto = str(obj)[:limite]
    return texto


# ====================================================================== #
# Chat de texto (modelos de texto/multimodais via /chat/completions)
# ====================================================================== #
def _chat_post(url,**kwargs):
    for attempt in range(3):
        try:response=requests.post(url,**kwargs)
        except requests.ConnectTimeout:
            if attempt==2:raise
            time.sleep(.4*(attempt+1));continue
        if response.status_code in (429,502,503,504) and attempt<2:
            response.close();time.sleep(.4*(attempt+1));continue
        return response

def chat(provider: dict, model: dict, messages: list, tools=None, params=None):
    """Chama o endpoint de chat da OpenRouter.

    `messages` segue o formato OpenAI (role/content; content pode ser string
    ou lista de partes text/image_url). `tools` é a lista de ferramentas no
    formato OpenAI (ou None). Devolve um dicionário normalizado:

        {
          "content": "<texto do assistente ou ''>",
          "tool_calls": [ {"id", "name", "arguments": dict} ],
          "raw_message": <mensagem crua do assistente, para reenviar no loop>
        }
    """
    params = params or {}
    api_key = (provider.get("api_key") or "").strip()
    if not api_key:
        raise ProviderError(
            "Este provedor não tem chave de API definida. "
            "Edita o provedor e adiciona a chave."
        )

    base_url = (provider.get("base_url") or "https://openrouter.ai/api/v1").rstrip("/")
    url = f"{base_url}/chat/completions"

    body = {"model": model.get("id", ""), "messages": messages}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    if "temperature" in params:
        body["temperature"] = params["temperature"]
    max_tokens=params.get('max_tokens',(model.get('defaults') or {}).get('max_tokens'))
    if max_tokens:body['max_tokens']=int(max_tokens)
    on_delta = params.get("_on_delta")
    if callable(on_delta):
        return _chat_stream(url, _headers(api_key), body, on_delta, params.get("_cancel"))

    try:
        resp = _chat_post(url, json=body, headers=_headers(api_key), timeout=CHAT_TIMEOUT)
    except requests.Timeout:
        raise ProviderError(f"Tempo esgotado ({CHAT_TIMEOUT}s) ao contactar {url}.")
    except requests.RequestException as exc:
        raise ProviderError(f"Falha de ligação a {url}: {exc}")

    if not resp.ok:
        corpo = resp.text or "(sem corpo)"
        if len(corpo) > 2000:
            corpo = corpo[:2000] + "… (truncado)"
        raise ProviderError(f"Erro HTTP {resp.status_code} de {url}:\n{corpo}")

    try:
        payload = resp.json()
    except ValueError:
        raise ProviderError(
            "A resposta não é JSON válido:\n" + (resp.text or "(vazio)")[:2000]
        )

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ProviderError("Resposta de chat sem 'choices':\n" + _resumo(payload))

    msg = choices[0].get("message") or {}
    text = _content_to_text(msg.get("content"))
    if choices[0].get('finish_reason') in ('length','content_filter'):
        return {'content':text+'\n[Resposta incompleta.]','tool_calls':[],'raw_message':{'role':'assistant','content':text},'usage':payload.get('usage'),'timings':payload.get('timings'),'finish_reason':choices[0].get('finish_reason')}

    tool_calls = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except ValueError:
                raise ProviderError('Argumentos de ferramenta inválidos; nenhuma chamada executada.') from None
        elif not isinstance(args, dict):
            args = {}
        tool_calls.append(
            {"id": tc.get("id", ""), "name": fn.get("name", ""), "arguments": args}
        )

    return {"content": text, "tool_calls": tool_calls, "raw_message": msg, "usage": payload.get("usage"),"timings":payload.get("timings"),'finish_reason':choices[0].get('finish_reason')}


def _chat_stream(url, headers, body, on_delta, cancel=None):
    """Chat com streaming SSE; acumula texto e tool_calls fragmentados."""
    body = dict(body)
    body["stream"] = True
    # Pedir o uso no streaming: sem isto os servidores compatíveis com a OpenAI (a rig/llama.cpp incluída) não mandam
    # `usage`/`timings` no stream, e a app ficava com 0 tokens (e sem conta de custo nem medição de velocidade/cache).
    body.setdefault("stream_options", {"include_usage": True})
    try:
        response = _chat_post(url, json=body, headers=headers, timeout=CHAT_TIMEOUT, stream=True)
    except requests.Timeout:
        raise ProviderError(f"Tempo esgotado ({CHAT_TIMEOUT}s) ao contactar {url}.")
    except requests.RequestException as exc:
        raise ProviderError(f"Falha de ligação a {url}: {exc}")
    with response:
        if not response.ok:
            corpo = response.text or "(sem corpo)"
            raise ProviderError(f"Erro HTTP {response.status_code} de {url}:\n{corpo[:2000]}")
        if "text/event-stream" not in response.headers.get("Content-Type", ""):
            payload = _json(response)
            choices = payload.get("choices") or []
            message = (choices[0].get("message") if choices else {}) or {}
            text = _content_to_text(message.get("content"))
            if choices and choices[0].get('finish_reason') in ('length','content_filter'):
                text+='\n[Resposta incompleta.]';on_delta(text)
                return {'content':text,'tool_calls':[],'raw_message':{'role':'assistant','content':text},'usage':payload.get('usage'),'timings':payload.get('timings'),'finish_reason':choices[0].get('finish_reason')}
            if text:
                on_delta(text)
            tool_calls = []
            for tc in message.get("tool_calls") or []:
                fn = tc.get("function") or {}
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args) if args.strip() else {}
                    except ValueError:
                        raise ProviderError('Argumentos de ferramenta inválidos; nenhuma chamada executada.') from None
                tool_calls.append({"id": tc.get("id", ""), "name": fn.get("name", ""), "arguments": args if isinstance(args, dict) else {}})
            return {"content": text, "tool_calls": tool_calls, "raw_message": message, "usage": payload.get("usage"),"timings":payload.get("timings"),'finish_reason':choices[0].get('finish_reason') if choices else None}
        parts = []
        tools = {}
        usage = None
        timings = None   # tempos da llama.cpp (tok/s, cache, aceitação do MTP), quando o servidor os manda
        cancelled = False
        completed=False;finish_reason=None
        for raw_line in response.iter_lines(chunk_size=1, decode_unicode=False):
            if cancel is not None and cancel.is_set():
                cancelled = True
                break
            if raw_line is None:
                continue
            line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else raw_line
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if not data or data == "[DONE]":
                if data == "[DONE]":
                    completed=True
                    break
                continue
            try:
                payload = json.loads(data)
            except ValueError:
                continue
            if payload.get('error'):raise ProviderError('O provedor interrompeu a resposta: '+_resumo(payload['error']))
            if payload.get("usage"):
                usage = payload["usage"]
            if payload.get("timings"):
                timings = payload["timings"]
            choices = payload.get("choices") or []
            if not choices:
                continue
            choice = choices[0] or {}
            if choice.get('finish_reason'):finish_reason=choice['finish_reason']
            delta = choice.get("delta") or {}
            text = delta.get("content")
            if text:
                parts.append(text)
                on_delta(text)
            for tc in delta.get("tool_calls") or []:
                index = tc.get("index", 0)
                entry = tools.setdefault(index, {"id": "", "name": "", "arguments": ""})
                if tc.get("id"):
                    entry["id"] = tc["id"]
                function = tc.get("function") or {}
                if function.get("name"):
                    entry["name"] += function["name"]
                if function.get("arguments"):
                    entry["arguments"] += function["arguments"]
        content = "".join(parts)
        if cancelled:return {'content':content,'tool_calls':[],'raw_message':{'role':'assistant','content':content},'usage':usage,'timings':timings,'cancelled':True}
        if not completed and not finish_reason:raise ProviderError('A ligação terminou antes de concluir a resposta; ferramentas não executadas.')
        if finish_reason in ('length','content_filter'):tools={};content+='\n[Resposta incompleta: '+finish_reason+']'
        normalized = []
        raw_calls = []
        for index in sorted(tools):
            entry = tools[index]
            arguments = entry["arguments"]
            try:
                parsed = json.loads(arguments) if arguments.strip() else {}
            except ValueError:
                raise ProviderError('Argumentos de ferramenta incompletos; nenhuma chamada executada.') from None
            if not isinstance(parsed,dict):raise ProviderError('Os argumentos de ferramentas têm de ser objetos JSON.')
            normalized.append({"id": entry["id"], "name": entry["name"], "arguments": parsed})
            raw_calls.append({
                "id": entry["id"],
                "type": "function",
                "function": {"name": entry["name"], "arguments": arguments},
            })
        raw_message = {"role": "assistant", "content": content or None}
        if raw_calls:
            raw_message["tool_calls"] = raw_calls
        return {
            "content": content,
            "tool_calls": normalized,
            "raw_message": raw_message,
            "usage": usage,
            "timings": timings,
            "cancelled": cancelled,
            "finish_reason":finish_reason,
        }


def _content_to_text(content) -> str:
    """Normaliza `content` (string ou lista de partes) para texto simples."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                partes.append(part.get("text", ""))
            elif isinstance(part, str):
                partes.append(part)
        return "".join(partes)
    return str(content)


# ====================================================================== #
# Geração de vídeo (assíncrona: submeter -> poll -> descarregar)
# ====================================================================== #
def _http_erro(contexto: str, resp) -> str:
    corpo = resp.text or "(sem corpo)"
    if len(corpo) > 2000:
        corpo = corpo[:2000] + "… (truncado)"
    return f"Erro HTTP {resp.status_code} em {contexto}:\n{corpo}"


def _json(resp):
    try:
        return resp.json()
    except ValueError:
        raise ProviderError("Resposta não é JSON válido:\n" + (resp.text or "(vazio)")[:2000])
