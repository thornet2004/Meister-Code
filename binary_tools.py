"""Ler e alterar ficheiros binários por intervalos (ferramentas `binario_ver` e `binario_alterar`, 0.7.40).

Para reversing no Windows sem depender de xxd/readelf/strings (que a skill «trabalhar-com-binarios» mandava usar e que
só existem em Linux): cabeçalho e secções (PE e ELF), vista hexadecimal de um intervalo, textos, procura de bytes e
desmontagem de um intervalo em assembly (Capstone, 0.7.62). Nunca se lê o ficheiro inteiro para a conversa.
A descompilação (pseudo-C) fica com a ferramenta REA (Ghidra).
"""
from __future__ import annotations

import hashlib
import re
import shutil
import struct
from pathlib import Path

MAX_HEX = 1024           # bytes mostrados de cada vez
MAX_ROWS = 200           # textos ou ocorrências devolvidos de cada vez
MAX_PATCH = 4096         # bytes alterados de cada vez
CHUNK = 4 * 2**20
MAGIC = [(b"MZ", "executável Windows (PE)"), (b"\x7fELF", "ELF (Linux/Android/firmware)"), (b"PK\x03\x04", "ZIP (também APK, JAR, DOCX)"),
         (b"\xcf\xfa\xed\xfe", "Mach-O 64 bits"), (b"\xca\xfe\xba\xbe", "Mach-O universal ou classe Java"), (b"\x89PNG", "imagem PNG"),
         (b"%PDF", "PDF"), (b"SQLite format 3", "base de dados SQLite"), (b"dex\n", "Dalvik DEX (Android)"), (b"\x1f\x8b", "gzip"), (b"7z\xbc\xaf", "7-Zip"),
         (b"\x00asm", "WebAssembly"), (b"UPX!", "empacotado com UPX")]
MACHINES = {0x14c: "x86 (32 bits)", 0x8664: "x64", 0xaa64: "ARM64", 0x1c0: "ARM", 0x1c4: "ARM Thumb-2"}
ELF_MACHINES = {3: "x86", 62: "x64", 40: "ARM", 183: "ARM64", 8: "MIPS", 243: "RISC-V"}


def number(value, default=0) -> int:
    """Aceita 1234, "1234" e "0x4D2"."""
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(str(value).strip(), 0)
    except ValueError:
        raise ValueError("Número inválido: %r (usa decimal ou 0x…)." % value) from None


def parse_hex(text) -> bytes:
    clean = re.sub(r"0x|[\s,:\-]", "", str(text or ""), flags=re.I)
    if not clean or len(clean) % 2 or re.search(r"[^0-9a-fA-F]", clean):
        raise ValueError("Bytes inválidos: escreve em hexadecimal, por exemplo «74 05 90».")
    return bytes.fromhex(clean)


def _pe(handle, size) -> dict:
    handle.seek(0x3c)
    start = struct.unpack("<I", handle.read(4))[0]
    handle.seek(start)
    head = handle.read(24)
    if len(head) < 24 or head[:4] != b"PE\0\0":
        return {}
    machine, count, _stamp, _symbols, _nsym, optional, flags = struct.unpack("<HHIIIHH", head[4:24])
    opt = handle.read(optional)
    plus = len(opt) >= 2 and struct.unpack("<H", opt[:2])[0] == 0x20b
    out = dict(arquitetura=MACHINES.get(machine, hex(machine)), tipo="DLL" if flags & 0x2000 else "EXE", bits=64 if plus else 32)
    if len(opt) >= 32:
        out["entrada_rva"] = hex(struct.unpack("<I", opt[16:20])[0])
        base = struct.unpack("<Q", opt[24:32])[0] if plus else struct.unpack("<I", opt[28:32])[0]
        out["base"] = hex(base)
        directory = 96 + 16 * 14 + (16 if plus else 0)   # entrada 14 da tabela de diretórios: cabeçalho .NET
        if len(opt) >= directory + 8 and struct.unpack("<I", opt[directory:directory + 4])[0]:
            out["dotnet"] = True
    sections = []
    for _ in range(min(count, 40)):
        raw = handle.read(40)
        if len(raw) < 40:
            break
        vsize, vaddr, rsize, roffset = struct.unpack("<IIII", raw[8:24])
        sections.append(dict(nome=raw[:8].rstrip(b"\0").decode("latin-1"), rva=hex(vaddr), tamanho_virtual=vsize, offset=hex(roffset), tamanho=rsize))
    out["seccoes"] = sections
    return out


def _elf(handle, size) -> dict:
    handle.seek(0)
    ident = handle.read(64)
    if len(ident) < 52:
        return {}
    wide, little = ident[4] == 2, ident[5] != 2
    order = "<" if little else ">"
    kind, machine = struct.unpack(order + "HH", ident[16:20])
    out = dict(bits=64 if wide else 32, ordem="little-endian" if little else "big-endian", arquitetura=ELF_MACHINES.get(machine, hex(machine)),
               tipo={1: "objeto", 2: "executável", 3: "biblioteca ou executável PIE", 4: "core"}.get(kind, str(kind)))
    entry = struct.unpack(order + ("Q" if wide else "I"), ident[24:32] if wide else ident[24:28])[0]
    out["entrada"] = hex(entry)
    if wide:
        shoff, = struct.unpack(order + "Q", ident[40:48])
        shentsize, shnum, shstrndx = struct.unpack(order + "HHH", ident[58:64])
    else:
        shoff, = struct.unpack(order + "I", ident[32:36])
        shentsize, shnum, shstrndx = struct.unpack(order + "HHH", ident[46:52])
    if not shoff or not shnum or shoff + shentsize * shnum > size or shnum > 400:
        return out
    handle.seek(shoff)
    table = handle.read(shentsize * shnum)
    rows = []
    for index in range(shnum):
        raw = table[index * shentsize:(index + 1) * shentsize]
        if wide:
            name, _type, _flags, addr, offset, length = struct.unpack(order + "IIQQQQ", raw[:40])
        else:
            name, _type, _flags, addr, offset, length = struct.unpack(order + "IIIIII", raw[:24])
        rows.append((name, addr, offset, length))
    names = b""
    if shstrndx < len(rows):
        handle.seek(rows[shstrndx][2])
        names = handle.read(min(rows[shstrndx][3], 65536))
    out["seccoes"] = [dict(nome=names[name:names.find(b"\0", name)].decode("latin-1") if names else str(name), endereco=hex(addr), offset=hex(offset), tamanho=length)
                      for name, addr, offset, length in rows[:60] if length]
    return out


def info(path) -> dict:
    path = Path(path)
    size = path.stat().st_size
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        head = handle.read(64)
        handle.seek(0)
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
        kind = next((label for magic, label in MAGIC if head.startswith(magic)), "desconhecido")
        out = dict(tamanho=size, sha256=digest.hexdigest(), formato=kind)
        try:
            if head.startswith(b"MZ"):
                out.update(_pe(handle, size))
            elif head.startswith(b"\x7fELF"):
                out.update(_elf(handle, size))
        except (struct.error, OSError):
            out["nota"] = "Cabeçalho incompleto ou danificado: não consegui ler as secções."
    return out


def hexdump(path, offset=0, length=256) -> dict:
    path = Path(path)
    size = path.stat().st_size
    offset, length = number(offset), max(1, min(MAX_HEX, number(length, 256)))
    if not 0 <= offset < max(size, 1):
        raise ValueError("Offset fora do ficheiro (tem %d bytes, 0x%X)." % (size, size))
    with open(path, "rb") as handle:
        handle.seek(offset)
        data = handle.read(length)
    lines = []
    for start in range(0, len(data), 16):
        row = data[start:start + 16]
        lines.append("%08X  %-47s  %s" % (offset + start, " ".join("%02X" % b for b in row), "".join(chr(b) if 32 <= b < 127 else "." for b in row)))
    return dict(offset=hex(offset), bytes=len(data), tamanho_do_ficheiro=size, seguinte=hex(offset + len(data)) if offset + len(data) < size else None, hex="\n".join(lines))


def _scan(path, pattern, start, limit, group=0):
    """Ocorrências de uma expressão regular de bytes, lendo por blocos com sobreposição."""
    found, overlap = [], 4096
    with open(path, "rb") as handle:
        handle.seek(start)
        position, tail = start, b""
        while len(found) < limit:
            block = handle.read(CHUNK)
            if not block:
                break
            data = tail + block
            base = position - len(tail)
            for match in pattern.finditer(data):
                if match.end() == len(data) and len(block) == CHUNK:
                    continue   # pode continuar no bloco seguinte: apanha-se lá, pela sobreposição
                where = base + match.start(group)
                if where >= start and (not found or where > found[-1][0]):
                    found.append((where, match.group(group)))
                    if len(found) >= limit:
                        break
            position += len(block)
            tail = data[-overlap:]
    return found


def strings(path, minimum=5, contains="", offset=0, limit=100) -> dict:
    minimum, limit, offset = max(3, min(64, number(minimum, 5))), max(1, min(MAX_ROWS, number(limit, 100))), number(offset)
    wanted = str(contains or "").lower()
    ascii_rx = re.compile(rb"[\x20-\x7e]{%d,400}" % minimum)
    wide_rx = re.compile(rb"(?:[\x20-\x7e]\x00){%d,400}" % minimum)
    rows = [(where, raw.decode("ascii"), "ascii") for where, raw in _scan(path, ascii_rx, offset, 20000 if wanted else limit + 1)]
    rows += [(where, raw.decode("utf-16-le"), "utf-16") for where, raw in _scan(path, wide_rx, offset, 20000 if wanted else limit + 1)]
    rows = sorted(row for row in rows if not wanted or wanted in row[1].lower())
    more = len(rows) > limit
    rows = rows[:limit]
    return dict(total=len(rows), textos=[dict(offset=hex(where), texto=text[:200], tipo=kind) for where, text, kind in rows],
                seguinte=hex(rows[-1][0] + 1) if more and rows else None)


def find(path, hex_bytes="", text="", offset=0, limit=50) -> dict:
    limit, offset = max(1, min(MAX_ROWS, number(limit, 50))), number(offset)
    if hex_bytes:
        needles = [("bytes", parse_hex(hex_bytes))]
    elif text:
        needles = [("ascii", str(text).encode("utf-8")), ("utf-16", str(text).encode("utf-16-le"))]
    else:
        raise ValueError("Indica «hex» (bytes) ou «texto» a procurar.")
    rows = []
    for kind, needle in needles:
        rows += [(where, kind) for where, _raw in _scan(path, re.compile(re.escape(needle), re.I if kind != "bytes" else 0), offset, limit + 1)]
    rows.sort()
    return dict(total=min(len(rows), limit), ocorrencias=[dict(offset=hex(where), tipo=kind) for where, kind in rows[:limit]],
                seguinte=hex(rows[limit][0]) if len(rows) > limit else None)


# ---- desmontagem (0.7.62): bytes → assembly, sem arrancar o Ghidra (Capstone, Python puro)
CS_NAMES = {"x86 (32 bits)": ("x86", 32), "x64": ("x64", 64), "ARM": ("arm", 32),
            "ARM Thumb-2": ("arm", 32), "ARM64": ("arm64", 64), "MIPS": ("mips", 32), "RISC-V": ("riscv", 0)}


def _header_arch(path, size) -> dict:
    """Arquitetura/bits/ordem só pelo cabeçalho, sem ler o ficheiro inteiro (ao contrário de info)."""
    with open(path, "rb") as handle:
        head = handle.read(64)
        handle.seek(0)
        try:
            if head.startswith(b"MZ"):
                return _pe(handle, size)
            if head.startswith(b"\x7fELF"):
                return _elf(handle, size)
        except (struct.error, OSError):
            pass
    return {}


def disassemble(path, offset=0, length=128, arch="", bits=0, thumb=False, count=64) -> dict:
    """Desmonta um intervalo em assembly com o Capstone. A arquitetura vem do cabeçalho (PE/ELF) ou de «arch»."""
    try:
        import capstone
    except ImportError:
        raise ValueError("A desmontagem precisa da biblioteca «capstone» (não está instalada).")
    path = Path(path)
    size = path.stat().st_size
    offset, length = number(offset), max(1, min(MAX_HEX, number(length, 128)))
    count = max(1, min(400, number(count, 64)))
    if not 0 <= offset < max(size, 1):
        raise ValueError("Offset fora do ficheiro (tem %d bytes, 0x%X)." % (size, size))
    meta = _header_arch(path, size)
    big = "big" in str(meta.get("ordem", "little"))
    name = (arch or "").strip().lower()
    if name in ("thumb", "arm-thumb", "armt"):   # firmware Cortex-M é sempre Thumb, e o .bin cru não tem cabeçalho
        name, thumb = "arm", True
    if not name:
        name, _ = CS_NAMES.get(meta.get("arquitetura", ""), ("", 0))
        bits = bits or (64 if meta.get("bits") == 64 else 32)
        thumb = thumb or meta.get("arquitetura") == "ARM Thumb-2"
        if not name:
            raise ValueError("Não reconheci a arquitetura pelo cabeçalho; indica «arch»: x86, x64, arm, thumb, arm64, mips ou riscv.")
    else:
        bits = bits or (64 if name in ("x64", "arm64") else 32)
    table = {
        "x86": (capstone.CS_ARCH_X86, capstone.CS_MODE_64 if bits == 64 else capstone.CS_MODE_32),
        "x64": (capstone.CS_ARCH_X86, capstone.CS_MODE_64),
        "arm": (capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB if thumb else capstone.CS_MODE_ARM),
        "arm64": (capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM),
        "mips": (capstone.CS_ARCH_MIPS, (capstone.CS_MODE_64 if bits == 64 else capstone.CS_MODE_32) | (capstone.CS_MODE_BIG_ENDIAN if big else capstone.CS_MODE_LITTLE_ENDIAN)),
        "riscv": (getattr(capstone, "CS_ARCH_RISCV", None), getattr(capstone, "CS_MODE_RISCV64" if bits == 64 else "CS_MODE_RISCV32", 0)),
    }
    if name not in table or table[name][0] is None:
        raise ValueError("Arquitetura não suportada: %r (usa x86, x64, arm, thumb, arm64, mips, riscv)." % name)
    with open(path, "rb") as handle:
        handle.seek(offset)
        data = handle.read(length)
    md = capstone.Cs(*table[name])
    rows, last = [], offset
    for insn in md.disasm(data, offset):   # endereço = offset no ficheiro, não o endereço virtual
        rows.append(dict(offset=hex(insn.address), bytes=insn.bytes.hex(" ").upper(),
                         instrucao=("%s %s" % (insn.mnemonic, insn.op_str)).strip()))
        last = insn.address + insn.size
        if len(rows) >= count:
            break
    return dict(arquitetura=name, bits=bits, offset=hex(offset), total=len(rows), instrucoes=rows,
                nota="endereço = offset no ficheiro, não o endereço virtual",
                seguinte=hex(last) if offset < last < size else None)


# ---- caderno de análise (0.7.41): o que se descobriu num binário fica guardado no projecto, de uma conversa para a outra
MAX_NOTES = 200
MAX_NOTE = 600


def _book(meta_dir, path) -> Path:
    return Path(meta_dir) / "binarios" / (hashlib.sha1(str(Path(path).resolve()).lower().encode("utf-8")).hexdigest()[:16] + ".json")


def notebook(meta_dir, path) -> dict:
    import json
    target = _book(meta_dir, path)
    try:
        book = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    except (OSError, ValueError):
        book = {}
    return dict(ficheiro=str(path), notas=list(book.get("notas") or []), alteracoes=list(book.get("alteracoes") or []))


def _store(meta_dir, path, book):
    import json
    target = _book(meta_dir, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(target)


def summary(book, notes=60, patches=30) -> dict:
    return dict(total_de_notas=len(book["notas"]), notas=book["notas"][-notes:], alteracoes_feitas=book["alteracoes"][-patches:])


def annotate(meta_dir, path, note="", offset=None, name="", remove="") -> dict:
    """Junta uma nota (com offset e nome opcionais) ao caderno do binário, ou apaga uma pelo id."""
    import time
    book = notebook(meta_dir, path)
    if remove:
        kept = [row for row in book["notas"] if str(row.get("id")) != str(remove)]
        if len(kept) == len(book["notas"]):
            raise ValueError("Não há nenhuma nota com esse id.")
        book["notas"] = kept
    else:
        note, name = " ".join(str(note or "").split()), " ".join(str(name or "").split())[:80]
        if not note:
            raise ValueError("Escreve a nota: o que descobriste nesse sítio.")
        if len(note) > MAX_NOTE:
            raise ValueError("A nota tem no máximo %d caracteres." % MAX_NOTE)
        if len(book["notas"]) >= MAX_NOTES:
            raise ValueError("O caderno está cheio (%d notas): apaga as que já não servem." % MAX_NOTES)
        where = hex(number(offset)) if offset not in (None, "") else ""
        number_id = max([int(row.get("id", 0)) for row in book["notas"]] or [0]) + 1
        book["notas"].append({key: value for key, value in dict(id=number_id, offset=where, nome=name, nota=note, quando=time.strftime("%Y-%m-%d")).items() if value != ""})
    _store(meta_dir, path, book)
    return summary(book)


def log_patch(meta_dir, path, done) -> None:
    import time
    if not done.get("alterado"):
        return
    book = notebook(meta_dir, path)
    book["alteracoes"].append(dict(offset=done["offset"], antes=done["antes"][:120], depois=done["depois"][:120], quando=time.strftime("%Y-%m-%d %H:%M")))
    book["alteracoes"] = book["alteracoes"][-200:]
    _store(meta_dir, path, book)


def patch(path, offset, new_hex, expected_hex) -> dict:
    """Troca bytes no sítio (mesmo tamanho). Exige os bytes atuais (`expected_hex`), para não alterar o sítio errado, e
    guarda uma cópia do original em `<ficheiro>.orig` na primeira alteração."""
    path = Path(path)
    new, expected, offset = parse_hex(new_hex), parse_hex(expected_hex), number(offset)
    if len(new) != len(expected):
        raise ValueError("Os bytes novos (%d) e os esperados (%d) têm de ter o mesmo tamanho: esta ferramenta não insere nem apaga bytes." % (len(new), len(expected)))
    if len(new) > MAX_PATCH:
        raise ValueError("No máximo %d bytes de cada vez." % MAX_PATCH)
    size = path.stat().st_size
    if offset < 0 or offset + len(new) > size:
        raise ValueError("O intervalo sai do ficheiro (tem %d bytes)." % size)
    with open(path, "rb") as handle:
        handle.seek(offset)
        current = handle.read(len(new))
    if current != expected:
        raise ValueError("Os bytes nesse offset não são os esperados: estão lá «%s». Relê o intervalo com binario_ver antes de alterar." % current.hex(" ").upper())
    if current == new:
        return dict(alterado=False, nota="Os bytes já são esses.")
    backup = path.with_name(path.name + ".orig")
    if not backup.exists():
        shutil.copy2(path, backup)
    with open(path, "r+b") as handle:
        handle.seek(offset)
        handle.write(new)
    return dict(alterado=True, offset=hex(offset), antes=current.hex(" ").upper(), depois=new.hex(" ").upper(), copia_do_original=backup.name)
