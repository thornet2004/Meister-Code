"""Pesquisa na web sem chave (ferramenta `pesquisar_web`, 0.7.37).

Lê a página de resultados do DuckDuckGo (versão HTML) e devolve título, excerto e endereço de cada resultado; se ele
recusar ou vier vazio, pergunta ao Bing (0.7.99: o DuckDuckGo recusou este endereço durante horas, resposta 202). Antes
disto o modelo tinha de abrir o motor de busca no browser integrado e ler a página inteira: mais lento e mais contexto.
A integração `web_search` (Brave, com chave) continua a existir à parte. Só a consulta sai do PC.
"""
from __future__ import annotations

import base64
import html
import re
import urllib.parse

import requests

URL = "https://html.duckduckgo.com/html/"
BING_URL = "https://www.bing.com/search"
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0"
MAX_RESULTS = 10


def _plain(fragment) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def parse(page: str, limit: int = 6) -> list:
    """Resultados de uma página HTML do DuckDuckGo: [dict(titulo, excerto, url), …], sem os anúncios."""
    out = []
    for block in page.split('class="result__a"')[1:]:
        link = re.search(r'href="([^"]+)"', block)
        title = re.search(r">(.*?)</a>", block, re.S)
        snippet = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', block, re.S)
        url = (link.group(1) if link else "").replace("&amp;", "&")
        real = re.search(r"[?&]uddg=([^&]+)", url)   # o DuckDuckGo embrulha o endereço verdadeiro
        url = urllib.parse.unquote(real.group(1)) if real else ("https:" + url if url.startswith("//") else url)
        if not url.startswith("http") or "duckduckgo.com/y.js" in url:
            continue
        out.append(dict(titulo=_plain(title.group(1) if title else "")[:200], excerto=_plain(snippet.group(1) if snippet else "")[:400], url=url))
        if len(out) >= limit:
            break
    return out


def parse_bing(page: str, limit: int = 6) -> list:
    """Resultados de uma página do Bing, no mesmo formato de parse()."""
    out = []
    for block in page.split('class="b_algo"')[1:]:
        head = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not head:
            continue
        url = head.group(1).replace("&amp;", "&")
        real = re.search(r"[?&]u=a1([A-Za-z0-9_-]+)", url)   # o Bing embrulha o endereço verdadeiro em base64
        if real:
            try:
                url = base64.urlsafe_b64decode(real.group(1) + "=" * (-len(real.group(1)) % 4)).decode("utf-8", "replace")
            except ValueError:
                continue
        if not url.startswith("http") or "bing.com/" in url:
            continue
        snippet = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        out.append(dict(titulo=_plain(head.group(2))[:200], excerto=_plain(snippet.group(1) if snippet else "")[:400], url=url))
        if len(out) >= limit:
            break
    return out


def _duckduckgo(query, limit) -> list:
    try:
        answer = requests.post(URL, data={"q": query[:400], "kl": "pt-pt"}, headers={"User-Agent": AGENT}, timeout=20)
    except requests.RequestException as exc:
        raise RuntimeError("A pesquisa não chegou ao motor de busca: " + type(exc).__name__) from exc
    if answer.status_code != 200:   # depois de muitas pesquisas seguidas responde 202 com uma página de verificação
        raise RuntimeError("O motor de busca respondeu %d. Tenta mais tarde, ou usa o browser (browser_abrir)." % answer.status_code)
    return parse(answer.text[:800000], limit)


def _bing(query, limit) -> list:
    try:
        answer = requests.get(BING_URL, params={"q": query[:400], "setlang": "pt-PT", "cc": "PT"},
                              headers={"User-Agent": AGENT, "Accept-Language": "pt-PT,pt;q=0.9"}, timeout=20)
    except requests.RequestException as exc:
        raise RuntimeError("A pesquisa não chegou ao segundo motor de busca: " + type(exc).__name__) from exc
    return parse_bing(answer.text[:900000], limit)


def search(query, limit=6) -> list:
    query = str(query or "").strip()
    if not query:
        raise ValueError("Falta a consulta a pesquisar.")
    limit = max(1, min(MAX_RESULTS, int(limit or 6)))
    refused = None
    try:
        found = _duckduckgo(query, limit)
    except RuntimeError as exc:
        found, refused = [], exc
    if not found:   # recusado ou vazio: pergunta-se ao segundo motor; se nenhum trouxer nada, diz-se a recusa do primeiro
        try:
            found = _bing(query, limit)
        except RuntimeError as exc:
            refused = refused or exc
    if not found and refused:
        raise refused
    return found
