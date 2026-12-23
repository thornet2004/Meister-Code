"""Pesquisa na web sem chave (ferramenta `pesquisar_web`, 0.7.37).

Lê a página de resultados do DuckDuckGo (versão HTML) e devolve título, excerto e endereço de cada resultado. Antes
disto o modelo tinha de abrir o motor de busca no browser integrado e ler a página inteira: mais lento e mais contexto.
A integração `web_search` (Brave, com chave) continua a existir à parte. Só a consulta sai do PC.
"""
from __future__ import annotations

import html
import re
import urllib.parse

import requests

URL = "https://html.duckduckgo.com/html/"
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


def search(query, limit=6) -> list:
    query = str(query or "").strip()
    if not query:
        raise ValueError("Falta a consulta a pesquisar.")
    limit = max(1, min(MAX_RESULTS, int(limit or 6)))
    try:
        answer = requests.post(URL, data={"q": query[:400], "kl": "pt-pt"}, headers={"User-Agent": AGENT}, timeout=20)
    except requests.RequestException as exc:
        raise RuntimeError("A pesquisa não chegou ao motor de busca: " + type(exc).__name__) from exc
    if answer.status_code != 200:
        raise RuntimeError("O motor de busca respondeu %d. Tenta mais tarde, ou usa o browser (browser_abrir)." % answer.status_code)
    return parse(answer.text[:800000], limit)
