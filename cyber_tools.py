"""Consulta local ao MITRE D3FEND 1.6.0: ataques (ATT&CK T…), defesas (D3-…) e fraquezas de código (CWE-…). 0.7.77.

Os dados vão com a app (`ciber/d3fend.json.gz`, feito por `installer/compactar_d3fend.py`) e não saem do PC. Serve para o
modelo citar códigos que existem e as defesas que lhes correspondem, em vez de os dizer de memória. Diz QUE TIPO de defesa há;
não diz como se corrige uma linha de código, e a resposta avisa disso. Licença: third-party-licenses/MITRE-D3FEND.md."""
from __future__ import annotations

import gzip
import json
import re
import sys
import threading
import unicodedata
from pathlib import Path

TOOL = "ciber_consultar"
MAX_CODES = 6
MAX_LINKS = 12
TACTICS = {"Harden": "Reforçar", "Detect": "Detetar", "Isolate": "Isolar", "Deceive": "Enganar", "Evict": "Expulsar", "Restore": "Repor", "Model": "Conhecer"}
CODE = re.compile(r"\b(?:T\d{4}(?:\.\d{3})?|D3-[A-Z0-9]+|CWE-\d+)\b", re.I)
# os dados estão em inglês: as expressões portuguesas mais comuns levam ao termo que lá está
TERMS = [
    (r"injec?cao (?:de )?sql|\bsqli\b", "sql injection"), (r"injec?cao de comandos?", "command injection"), (r"forca bruta", "brute force"),
    (r"(?:palavras?.passe|senhas?|passwords?) (?:fixas?|no codigo|escritas? no codigo)", "hard-coded password"), (r"credenciais (?:fixas?|no codigo)", "hard-coded credentials"),
    (r"palavras?.passe|senhas?", "password"), (r"autenticacao (?:multifator|de dois fatores|em dois passos)|dois fatores", "multi-factor authentication"),
    (r"autenticacao", "authentication"), (r"travessia de (?:pastas?|diretorios?|caminhos?)|directory traversal", "path traversal"),
    (r"desserializacao", "deserialization"), (r"\b(?:insegur[ao]s?|insecure|unsafe|frac[ao]s?)\b", " "), (r"(?:execucao|injecao) de codigo", "code injection"), (r"carregamento de ficheiros|envio de ficheiros", "file upload"),
    (r"programas? de resgate|sequestro de (?:dados|ficheiros)", "data encrypted for impact"), (r"ransomware", "data encrypted for impact"),
    (r"copias? de seguranca|backups?", "restore"), (r"falsificacao de pedidos entre sites|csrf", "cross-site request forgery"), (r"\bxss\b", "cross-site scripting"),
    (r"\bssrf\b", "server-side request forgery"), (r"\bxxe\b", "xml external entity"), (r"cifra fraca|criptografia fraca|hash fraco", "broken or risky cryptographic"),
    (r"permissoes", "permissions"), (r"firewall|filtrar? (?:o )?trafego", "network traffic filtering"), (r"trafego", "traffic"), (r"\brede\b", "network"),
    (r"registos?|\blogs?\b", "logging"), (r"certificados?", "certificate"), (r"correio|e-?mails?", "email"), (r"ficheiros?", "file"), (r"processos?", "process"),
]
# nomes por que se procura e que não estão no título oficial: estes códigos vêm primeiro
ALIASES = {"sql injection": ["CWE-89"], "command injection": ["CWE-78", "CWE-77"], "cross-site scripting": ["CWE-79"], "path traversal": ["CWE-22"], "brute force": ["CWE-307", "T1110"],
           "rate limit": ["CWE-307", "CWE-770"], "deserialization": ["CWE-502"], "hard-coded password": ["CWE-259", "CWE-798"], "hard-coded credentials": ["CWE-798"],
           "data encrypted for impact": ["T1486"], "phishing": ["T1566"], "server-side request forgery": ["CWE-918"], "cross-site request forgery": ["CWE-352"], "xml external entity": ["CWE-611"],
           "open redirect": ["CWE-601"], "file upload": ["CWE-434"], "missing authentication": ["CWE-306"], "code injection": ["CWE-94"], "multi-factor authentication": ["D3-MFA"]}
_STOP = {"de", "da", "do", "das", "dos", "em", "no", "na", "para", "com", "por", "um", "uma", "os", "as", "the", "of", "in", "to", "and", "or", "for", "a", "o", "e"}
_data = None
_lock = threading.Lock()


def load():
    global _data
    with _lock:
        if _data is None:
            folder = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent)
            _data = json.loads(gzip.decompress((folder / "ciber" / "d3fend.json.gz").read_bytes()))
    return _data


def plain(text):
    text = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def translate(text):
    text = plain(text)
    for pattern, term in TERMS:
        text = re.sub(pattern, " %s " % term, text)
    return re.sub(r"\s+", " ", text).strip()


def cut(text, size):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= size else text[:size].rsplit(" ", 1)[0] + "…"


def links(code):
    """Defesas de um ataque: as dele, as das subtécnicas (se for a técnica-mãe) ou as da técnica-mãe. Devolve (ligações, de onde)."""
    attacks = load()["ataques"]
    if attacks[code]["x"]:
        return attacks[code]["x"], ""
    if "." in code:
        parent = code.split(".")[0]
        return (attacks[parent]["x"], parent) if attacks.get(parent, {}).get("x") else ([], "")
    best = {}
    for other, item in attacks.items():
        if other.startswith(code + "."):
            for row in item["x"]:
                if row[0] not in best or row[1] < best[row[0]][1]:
                    best[row[0]] = row
    return sorted(best.values(), key=lambda r: (r[1], r[0])), "subtécnicas" if best else ""


def niche(item):
    """Técnicas de sistemas industriais e de telemóveis: ficam depois das de computadores e servidores."""
    return " - ATTACK " in item["n"]


def record(code):
    data = load()
    if code in data["ataques"]:
        item = data["ataques"][code]
        rows, source = links(code)
        out = ["%s — %s (ataque; ATT&CK%s)" % (code, item["n"], ": " + ", ".join(item["t"]) if item["t"] else ""), cut(item["d"], 420)]
        subs = [c for c in data["ataques"] if c.startswith(code + ".")]
        if subs:
            out.append("Subtécnicas: " + "; ".join("%s %s" % (c, data["ataques"][c]["n"]) for c in subs[:12]))
        if not rows:
            return "\n".join(out + ["O D3FEND não liga este ataque a nenhuma defesa. Diz isso, em vez de inventares um código D3-."])
        direct = [r for r in rows if r[1] == 0]
        out.append("Defesas ligadas%s:" % (" (vêm de %s)" % source if source else ""))
        for defence, _rank, why in direct[:MAX_LINKS]:
            d = data["defesas"][defence]
            defends, attacks = why.split("; ")
            out.append("- %s %s [%s] — a defesa: %s; o ataque: %s" % (defence, d["n"], TACTICS.get(d["t"], d["t"]), defends, attacks))
        groups = {}
        for defence, _rank, _why in [*direct[MAX_LINKS:], *(r for r in rows if r[1])]:
            d = data["defesas"][defence]
            groups.setdefault(TACTICS.get(d["t"], d["t"]), []).append("%s %s" % (defence, d["n"]))
        out += ["- %s, mais gerais: %s" % (name, "; ".join(items)) for name, items in groups.items()]
        return "\n".join(out)
    if code in data["defesas"]:
        item = data["defesas"][code]
        used = [(a, r[1]) for a, v in data["ataques"].items() for r in v["x"] if r[0] == code]
        used = [a for a, _rank in sorted(used, key=lambda r: (niche(data["ataques"][r[0]]), r[1], r[0]))]
        out = ["%s — %s (defesa: %s)" % (code, item["n"], TACTICS.get(item["t"], item["t"])), cut(item["d"], 420)]
        if item["h"]:
            out.append("Como funciona: " + cut(item["h"], 700))
        if item["c"]:
            out.append("A ter em conta: " + cut(item["c"], 500))
        if used:
            out.append("Responde a %d ataques, por exemplo: %s" % (len(used), "; ".join("%s %s" % (a, data["ataques"][a]["n"]) for a in used[:10])))
        return "\n".join(out)
    if code in data["fraquezas"]:
        item = data["fraquezas"][code]
        out = ["%s — %s (fraqueza de código)" % (code, item["n"]), cut(item["d"], 600)]
        if item["s"]:
            out.append("Também chamada: " + ", ".join(item["s"][:5]))
        for parent in item["p"][:2]:
            if parent in data["fraquezas"]:
                out.append("Caso particular de %s %s" % (parent, data["fraquezas"][parent]["n"]))
        return "\n".join(out + ["O D3FEND não liga fraquezas de código a defesas: a correção é no código, no sítio onde o defeito está."])
    return "%s não existe no D3FEND %s. Não o uses na resposta." % (code, data["versao"])


def search(text, each=5):
    data = load()
    phrase = translate(text)
    words = [w for w in re.findall(r"[a-z0-9][a-z0-9.+#-]*", phrase) if w not in _STOP]
    if not words:
        return ""
    out = []
    first = [c for name, codes in ALIASES.items() if name in phrase for c in codes]
    for label, group in (("Fraquezas de código", "fraquezas"), ("Ataques", "ataques"), ("Defesas", "defesas")):
        found = []
        for code, item in data[group].items():
            title = plain(item["n"] + " " + " ".join(item.get("s") or []))
            body = plain(item["d"])
            hits = [3 if re.search(r"(?<![a-z0-9])" + re.escape(w), title) else 1 if w in body else 0 for w in words]
            covered = sum(bool(h) for h in hits)
            if code not in first and covered < max(1, -(-len(words) * 2 // 3)):
                continue
            score = sum(hits) / len(words) + 3 * (covered == len(words)) + 4 * (phrase in title) + 2 * (phrase in [plain(s) for s in [item["n"], *(item.get("s") or [])]])
            score += 40 - 5 * first.index(code) if code in first else -3 if niche(item) else 0
            found.append((-score, len(title), code, item))
        found.sort(key=lambda r: r[:3])
        best = max((-r[0] for r in found if r[2] not in first), default=0)
        top = [r for r in found[:each] if r[2] in first or -r[0] >= best / 2]
        if top:
            out.append(label + ":\n" + "\n".join("- %s %s — %s" % (code, item["n"], cut(item["d"], 150)) for _s, _l, code, item in top))
    return "\n".join(out)


def consult(text):
    text = str(text or "").strip()[:300]
    if not text:
        raise ValueError("Falta o que procurar: um código (T1110, D3-MFA, CWE-89) ou palavras em inglês.")
    codes = list(dict.fromkeys(c.upper() for c in CODE.findall(text)))
    if codes:
        out = "\n\n".join(record(c) for c in codes[:MAX_CODES])
        if len(codes) > MAX_CODES:
            out += "\n\nSó vão %d códigos por chamada; ficaram por ver: %s" % (MAX_CODES, ", ".join(codes[MAX_CODES:]))
    else:
        out = search(text)
        if not out:
            return "Nada no D3FEND %s com «%s». Tenta o termo em inglês, ou menos palavras. Não inventes códigos." % (load()["versao"], text)
        out += "\nPede um código para veres o pormenor e, num ataque, as defesas."
    return out + "\n[MITRE D3FEND %s, 31/08/2026: diz que tipo de defesa existe, não prova que o problema existe aqui nem como se corrige neste projecto]" % load()["versao"]


def unknown_codes(text):
    """Códigos citados num texto que não existem nos dados (usado nos ensaios, para contar os inventados)."""
    data = load()
    known = {**data["ataques"], **data["defesas"], **data["fraquezas"]}
    return sorted({c.upper() for c in CODE.findall(str(text or ""))} - set(known))
