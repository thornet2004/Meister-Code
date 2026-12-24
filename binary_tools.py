"""Ler e alterar ficheiros binários por intervalos (ferramentas `binario_ver` e `binario_alterar`, 0.7.40).

Para reversing no Windows sem depender de xxd/readelf/strings (que a skill «trabalhar-com-binarios» mandava usar e que
só existem em Linux): cabeçalho e secções (PE e ELF), vista hexadecimal de um intervalo, textos, procura de bytes e
desmontagem de um intervalo em assembly (Capstone, 0.7.62), descoberta/recálculo do campo de verificação (0.7.64) e do campo de tamanho (0.7.69). Nunca se lê o ficheiro inteiro para a conversa.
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
    if name in ("mipsbe", "mipseb", "mipsel", "mips64", "mips64be", "mips64el"):   # routers: firmware MIPS cru, muitas vezes big-endian
        big, bits, name = name.endswith(("be", "eb")), bits or (64 if "64" in name else 32), "mips"
    if not name:
        name, _ = CS_NAMES.get(meta.get("arquitetura", ""), ("", 0))
        bits = bits or (64 if meta.get("bits") == 64 else 32)
        thumb = thumb or meta.get("arquitetura") == "ARM Thumb-2"
        if not name:
            raise ValueError("Não reconheci a arquitetura pelo cabeçalho; indica «arch»: x86, x64, arm, thumb, arm64, mips, mipsbe ou riscv.")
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
        raise ValueError("Arquitetura não suportada: %r (usa x86, x64, arm, thumb, arm64, mips, mipsbe, mips64, mips64be, riscv)." % name)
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


# ---- campo de verificação (0.7.64): em vez de o modelo adivinhar o checksum, experimentam-se aqui todas as fórmulas comuns
MAX_CHECK = 16 * 1024 * 1024     # ficheiros maiores não se analisam
SLOW_CHECK = 2 * 1024 * 1024     # acima disto saltam-se os algoritmos feitos em Python puro (CRC-8/16, Fletcher)


def _crc_table(width, poly, reflect):
    top, mask, table = 1 << (width - 1), (1 << width) - 1, []
    for n in range(256):
        if reflect:
            c = n
            for _ in range(8):
                c = (c >> 1) ^ poly if c & 1 else c >> 1
        else:
            c = n << (width - 8)
            for _ in range(8):
                c = ((c << 1) ^ poly) & mask if c & top else (c << 1) & mask
        table.append(c)
    return table


def _crc(width, poly, init, reflect, xorout=0):
    """CRC por tabela; `poly` já vem refletido quando `reflect`."""
    table, mask, shift = _crc_table(width, poly, reflect), (1 << width) - 1, width - 8

    def run(data):
        c = init
        if reflect:
            for b in data:
                c = (c >> 8) ^ table[(c ^ b) & 0xFF]
        else:
            for b in data:
                c = ((c << 8) & mask) ^ table[((c >> shift) ^ b) & 0xFF]
        return c ^ xorout
    return run


def _fletcher16(data):
    a = b = 0
    for byte in data:
        a = (a + byte) % 255
        b = (b + a) % 255
    return (b << 8) | a


def _xor8(data):
    out = 0
    for byte in data:
        out ^= byte
    return out


def _check_algorithms():
    """nome → (larguras, função(dados, largura) → inteiro ou bytes, descrição com «{r}» = intervalo, lento)."""
    import zlib
    algos = {
        "soma": ((1, 2, 4), lambda d, w: sum(d) % (1 << 8 * w), "soma dos bytes {r}", False),
        "soma-compl": ((1, 2, 4), lambda d, w: (1 << 8 * w) - 1 - sum(d) % (1 << 8 * w), "{max} − soma dos bytes {r}", False),
        "soma-neg": ((1, 2, 4), lambda d, w: -sum(d) % (1 << 8 * w), "complemento para dois (0 − soma) dos bytes {r}", False),
        "xor": ((1,), lambda d, w: _xor8(d), "XOR dos bytes {r}", True),
        "crc8": ((1,), lambda d, w, f=_crc(8, 0x07, 0, False): f(d), "CRC-8 (poly 0x07) dos bytes {r}", True),
        "crc16-ccitt-false": ((2,), lambda d, w, f=_crc(16, 0x1021, 0xFFFF, False): f(d), "CRC-16/CCITT-FALSE dos bytes {r}", True),
        "crc16-xmodem": ((2,), lambda d, w, f=_crc(16, 0x1021, 0, False): f(d), "CRC-16/XMODEM dos bytes {r}", True),
        "crc16-arc": ((2,), lambda d, w, f=_crc(16, 0xA001, 0, True): f(d), "CRC-16/ARC dos bytes {r}", True),
        "crc16-modbus": ((2,), lambda d, w, f=_crc(16, 0xA001, 0xFFFF, True): f(d), "CRC-16/MODBUS dos bytes {r}", True),
        "crc16-kermit": ((2,), lambda d, w, f=_crc(16, 0x8408, 0, True): f(d), "CRC-16/KERMIT dos bytes {r}", True),
        "crc16-x25": ((2,), lambda d, w, f=_crc(16, 0x8408, 0xFFFF, True, 0xFFFF): f(d), "CRC-16/X-25 dos bytes {r}", True),
        "fletcher16": ((2,), lambda d, w: _fletcher16(d), "Fletcher-16 dos bytes {r}", True),
        "crc32": ((4,), lambda d, w: zlib.crc32(d) & 0xFFFFFFFF, "CRC-32 (o do zip/zlib) dos bytes {r}", False),
        "crc32-mpeg2": ((4,), lambda d, w, f=_crc(32, 0x04C11DB7, 0xFFFFFFFF, False): f(d), "CRC-32/MPEG-2 dos bytes {r}", True),
        "adler32": ((4,), lambda d, w: zlib.adler32(d) & 0xFFFFFFFF, "Adler-32 dos bytes {r}", False),
        "md5": ((16,), lambda d, w: hashlib.md5(d).digest(), "MD5 dos bytes {r}", False),
        "sha1": ((20,), lambda d, w: hashlib.sha1(d).digest(), "SHA-1 dos bytes {r}", False),
        "sha256": ((32,), lambda d, w: hashlib.sha256(d).digest(), "SHA-256 dos bytes {r}", False),
    }
    return algos


def _check_region(data, pos, width, area, start):
    """Bytes cobertos pela verificação: «antes» do campo (a partir de start), «depois» dele, ou o «resto» (tudo menos o campo)."""
    if area == "antes":
        return data[start:pos]
    if area == "depois":
        return data[pos + width:]
    return data[start:pos] + data[pos + width:]


def _check_value(algos, data, name, width, pos, area, start, order):
    """Os bytes que a fórmula dá para este ficheiro (pos negativo = a contar do fim)."""
    at = len(data) + pos if pos < 0 else pos
    if name not in algos or width not in algos[name][0] or at < 0 or at + width > len(data) or area not in ("antes", "depois", "resto"):
        raise ValueError("Fórmula de verificação inválida para este ficheiro.")
    value = algos[name][1](_check_region(data, at, width, area, start), width)
    return at, value if isinstance(value, bytes) else value.to_bytes(width, order)


def _formula(text):
    parts = str(text or "").strip().split(":")
    try:
        name, width, pos, area, start, order = parts[0], int(parts[1]), int(parts[2]), parts[3], int(parts[4]), parts[5]
    except (IndexError, ValueError):
        raise ValueError("Fórmula de verificação mal escrita: usa a que o binario_ver acao=verificacao devolveu.") from None
    if order not in ("little", "big") or start < 0:
        raise ValueError("Fórmula de verificação mal escrita: usa a que o binario_ver acao=verificacao devolveu.")
    return name, width, pos, area, start, order


def _check_text(algos, name, width, pos, area, start, order):
    where = "os últimos %d bytes" % width if pos < 0 else "os %d bytes no offset 0x%X" % (width, pos)
    span = dict(antes="desde 0x%X até ao campo" % start, depois="a seguir ao campo, até ao fim", resto="do ficheiro todo menos o campo")[area]
    return "%s%s = %s" % (where, " (%s-endian)" % order if 1 < width <= 4 else "", algos[name][2].format(r=span, max="0x" + "FF" * width))


def checksum_solve(path, examples=(), offset=None, limit=12) -> dict:
    """Procura a fórmula do campo de verificação: experimenta os algoritmos comuns, com o campo no fim, no início ou em
    `offset`, e fica só com as fórmulas que reproduzem os bytes guardados em TODOS os ficheiros (o próprio e os exemplos)."""
    files = [Path(path)] + [Path(p) for p in examples or ()]
    blobs = []
    for item in files:
        if item.stat().st_size > MAX_CHECK:
            raise ValueError("%s é grande de mais para esta análise (máx. %d MB)." % (item.name, MAX_CHECK >> 20))
        blobs.append(item.read_bytes())
    data, algos = blobs[0], _check_algorithms()
    size = len(data)
    if size < 3:
        raise ValueError("Ficheiro pequeno de mais para ter um campo de verificação.")
    slow_ok = max(len(b) for b in blobs) <= SLOW_CHECK
    starts = list(range(0, min(65, size))) if size <= 65536 else [0, 4, 8, 12, 16, 20, 24, 32, 48, 64]
    explicit = None if offset in (None, "") else number(offset)
    found = []
    for name, (widths, fn, _text, slow) in algos.items():
        if slow and not slow_ok:
            continue
        for width in widths:
            if width >= size:
                continue
            spots = [(-width, "antes"), (0, "depois")]
            if explicit is not None and 0 < explicit < size - width:
                spots += [(explicit, "antes"), (explicit, "depois"), (explicit, "resto")]
            for pos, area in spots:
                at = size + pos if pos < 0 else pos
                stored = data[at:at + width]
                for start in (starts if area != "depois" and width <= 4 else [0]):
                    if area != "depois" and start >= at:
                        break
                    region = _check_region(data, at, width, area, start)
                    if not region:
                        continue
                    value = fn(region, width)
                    for order in (("little",) if isinstance(value, bytes) or width == 1 else ("little", "big")):
                        if (value if isinstance(value, bytes) else value.to_bytes(width, order)) == stored:
                            found.append((name, width, pos, area, start, order))
    kept = []
    for formula in found:   # só fica a fórmula que bate em todos os exemplos
        try:
            if all(blob[at:at + formula[1]] == value for blob in blobs[1:] for at, value in [_check_value(algos, blob, *formula)]):
                kept.append(formula)
        except ValueError:
            continue
    kept.sort(key=lambda f: (-f[1], f[4], f[0]))
    weak = len(blobs) == 1
    rows = [dict(formula=":".join(map(str, f)), descricao=_check_text(algos, *f),
                 confianca="fraca (1 byte bate por acaso 1 vez em 256)" if weak and f[1] == 1 else "razoável (só um ficheiro)" if weak else "boa (bate em %d ficheiros)" % len(blobs))
            for f in kept[:max(1, min(40, number(limit, 12)))]]
    out = dict(ficheiros=[f.name for f in files], formulas=rows, total=len(kept))
    if rows:
        out["nota"] = "Depois de alterares bytes, recalcula o campo com binario_alterar e «verificacao» = a fórmula." + (" Com um só ficheiro pode ser coincidência: passa outros em «exemplos»." if weak else "")
    else:
        out["nota"] = ("Nenhuma fórmula comum reproduz o campo (no fim ou no início). Se sabes onde ele está, indica «offset»; "
                       "pode também ser um algoritmo com chave/sal, ou o ficheiro estar cifrado.")
    return out


def checksum_fix(path, formula) -> dict:
    """Recalcula o campo de verificação com a fórmula achada por checksum_solve e escreve-o (com cópia do original)."""
    path = Path(path)
    if path.stat().st_size > MAX_CHECK:
        raise ValueError("Ficheiro grande de mais (máx. %d MB)." % (MAX_CHECK >> 20))
    data = path.read_bytes()
    at, value = _check_value(_check_algorithms(), data, *_formula(formula))
    done = patch(path, at, value.hex(), data[at:at + len(value)].hex())
    done["verificacao"] = value.hex(" ").upper()
    if not done.get("alterado"):
        done["nota"] = "O campo de verificação já estava certo."
    return done


# ---- campo de tamanho (0.7.69): o campo que guarda o comprimento, para o reajustar depois de uma edição que mude o tamanho.
# Em vez de o modelo adivinhar onde está e o que conta, inferem-se aqui pela regra «valor = tamanho do ficheiro − um excesso fixo
# (cabeçalho/fim)»: como o excesso é constante entre versões do mesmo formato, descobre-se com os ficheiros-exemplo e recalcula-se
# depois de editar. Falha o rev-firmware-tamanho vinha daqui: os modelos reconstroem o payload mas esquecem este campo.
def _len_text(width, pos, over, order):
    where = "os últimos %d bytes" % width if pos < 0 else "os %d bytes no offset 0x%X" % (width, pos)
    endian = " (%s-endian)" % order if width > 1 else ""
    what = "o tamanho total do ficheiro" if over == 0 else "o tamanho do ficheiro menos %d bytes (cabeçalho/fim fixos)" % over
    return "%s%s = %s" % (where, endian, what)


def length_solve(path, examples=(), offset=None, limit=12) -> dict:
    """Procura o campo que guarda o tamanho: um campo de 1/2/4 bytes (LE/BE) cujo valor é o comprimento do ficheiro menos um
    excesso fixo. Fica só com os campos que cumprem a regra em TODOS os ficheiros (o próprio e os de `examples`); com vários
    exemplos de tamanhos diferentes, o excesso certo fica preso e as coincidências caem."""
    files = [Path(path)] + [Path(p) for p in examples or ()]
    blobs = []
    for item in files:
        if item.stat().st_size > MAX_CHECK:
            raise ValueError("%s é grande de mais para esta análise (máx. %d MB)." % (item.name, MAX_CHECK >> 20))
        blobs.append(item.read_bytes())
    data = blobs[0]
    size = len(data)
    if size < 2:
        raise ValueError("Ficheiro pequeno de mais para ter um campo de tamanho.")
    explicit = None if offset in (None, "") else number(offset)
    found = []
    for width in (1, 2, 4):
        if width >= size:
            continue
        positions = [explicit] if explicit is not None else list(range(0, min(64, size - width + 1)))
        for pos in positions:
            for order in (("little",) if width == 1 else ("little", "big")):
                overheads, stored_vals, ok = set(), [], True
                for blob in blobs:
                    at = len(blob) + pos if pos < 0 else pos
                    if at < 0 or at + width > len(blob):
                        ok = False
                        break
                    stored = int.from_bytes(blob[at:at + width], order)
                    over = len(blob) - stored
                    if over < 0:
                        ok = False
                        break
                    overheads.add(over)
                    stored_vals.append(stored)
                if ok and len(overheads) == 1:
                    found.append((width, pos, overheads.pop(), order, len(set(stored_vals)) > 1))
    found.sort(key=lambda f: (not f[4], -f[0], f[1]))
    weak = len(blobs) == 1
    seen, rows = set(), []
    for width, pos, over, order, varies in found:
        key = (width, pos, over, order)
        if key in seen:
            continue
        seen.add(key)
        confianca = ("fraca (um só byte pode bater por acaso)" if weak and width == 1 else "razoável (só um ficheiro)" if weak
                     else "boa (bate em %d ficheiros e acompanha o tamanho)" % len(blobs) if varies
                     else "razoável (bate em %d ficheiros, mas o valor não varia)" % len(blobs))
        rows.append(dict(formula="%d:%d:%d:%s" % (width, pos, over, order), descricao=_len_text(width, pos, over, order), confianca=confianca))
        if len(rows) >= max(1, min(40, number(limit, 12))):
            break
    out = dict(ficheiros=[f.name for f in files], campos=rows, total=len(seen))
    if rows:
        out["nota"] = ("Depois de alterares o tamanho do ficheiro, recalcula este campo com binario_alterar «tamanho» = a fórmula, "
                       "ANTES do campo de verificação (o CRC costuma cobrir este campo)." + (" Com um só ficheiro pode ser coincidência: passa outros em «exemplos»." if weak else ""))
    else:
        out["nota"] = ("Nenhum campo comum guarda o tamanho por esta regra (valor = tamanho − excesso fixo). Se sabes onde está, indica «offset»; "
                       "o comprimento pode ser contado em palavras/blocos, ou só de uma parte do ficheiro.")
    return out


def _len_formula(text):
    parts = str(text or "").strip().split(":")
    try:
        width, pos, over, order = int(parts[0]), int(parts[1]), int(parts[2]), parts[3]
    except (IndexError, ValueError):
        raise ValueError("Fórmula de tamanho mal escrita: usa a que o binario_ver acao=tamanho devolveu.") from None
    if width not in (1, 2, 4) or order not in ("little", "big") or over < 0:
        raise ValueError("Fórmula de tamanho mal escrita: usa a que o binario_ver acao=tamanho devolveu.")
    return width, pos, over, order


def length_fix(path, formula) -> dict:
    """Recalcula o campo de tamanho com a fórmula achada por length_solve e escreve-o (com cópia do original)."""
    path = Path(path)
    if path.stat().st_size > MAX_CHECK:
        raise ValueError("Ficheiro grande de mais (máx. %d MB)." % (MAX_CHECK >> 20))
    data = path.read_bytes()
    width, pos, over, order = _len_formula(formula)
    size = len(data)
    at = size + pos if pos < 0 else pos
    if at < 0 or at + width > size:
        raise ValueError("O campo de tamanho sai do ficheiro (tem %d bytes)." % size)
    value = size - over
    if not 0 <= value < (1 << (8 * width)):
        raise ValueError("O tamanho (%d) não cabe em %d byte(s)." % (value, width))
    done = patch(path, at, value.to_bytes(width, order).hex(), data[at:at + width].hex())
    done["tamanho"] = value
    if not done.get("alterado"):
        done["nota"] = "O campo de tamanho já estava certo."
    return done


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
