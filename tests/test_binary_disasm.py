"""0.7.62: desmontagem de binários em assembly (binary_tools.disassemble, Capstone)."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import binary_tools  # noqa: E402

try:
    import capstone  # noqa: F401
    HAS_CAPSTONE = True
except ImportError:
    HAS_CAPSTONE = False

CODE_X64 = bytes.fromhex("554889e5c3")   # push rbp; mov rbp, rsp; ret
CODE_THUMB = bytes.fromhex("80b500af40f22a00bde88040")   # firmware ARM Cortex-M (Thumb-2): push {r7, lr}; add r7, sp, #0; movw r0, #0x2a; pop.w


def _write(data):
    path = Path(tempfile.mkdtemp()) / "amostra.bin"
    path.write_bytes(data)
    return path


@unittest.skipUnless(HAS_CAPSTONE, "capstone não está instalado")
class DisassembleTests(unittest.TestCase):
    def test_x64_with_explicit_arch(self):
        out = binary_tools.disassemble(_write(CODE_X64), arch="x64")
        self.assertEqual(out["arquitetura"], "x64")
        self.assertEqual([i["instrucao"].split()[0] for i in out["instrucoes"]], ["push", "mov", "ret"])
        self.assertEqual(out["instrucoes"][1]["instrucao"], "mov rbp, rsp")
        self.assertEqual(out["instrucoes"][0]["bytes"], "55")

    def test_architecture_is_read_from_the_elf_header(self):
        header = bytearray(64)
        header[0:4] = b"\x7fELF"
        header[4] = 2                              # classe: 64 bits
        header[5] = 1                              # dados: little-endian
        struct.pack_into("<H", header, 18, 62)     # e_machine = x86-64
        path = _write(bytes(header) + CODE_X64)
        out = binary_tools.disassemble(path, offset=64)   # sem «arch»: deduz do cabeçalho
        self.assertEqual((out["arquitetura"], out["bits"]), ("x64", 64))
        self.assertEqual([i["instrucao"].split()[0] for i in out["instrucoes"]], ["push", "mov", "ret"])
        self.assertEqual(out["instrucoes"][0]["offset"], "0x40")

    def test_thumb_firmware_via_arch(self):
        out = binary_tools.disassemble(_write(CODE_THUMB), arch="thumb")   # .bin cru de firmware Cortex-M
        self.assertEqual((out["arquitetura"], out["bits"]), ("arm", 32))
        self.assertEqual(out["instrucoes"][0]["instrucao"], "push {r7, lr}")
        self.assertEqual(out["instrucoes"][2]["instrucao"], "movw r0, #0x2a")

    def test_raw_mips_firmware_in_both_byte_orders(self):
        be = bytes.fromhex("27bdffe0afbf001c03e0000827bd0020")   # addiu sp,-32; sw ra,28(sp); jr ra; addiu sp,32
        le = b"".join(be[i:i + 4][::-1] for i in range(0, len(be), 4))
        want = ["addiu $sp, $sp, -0x20", "sw $ra, 0x1c($sp)", "jr $ra", "addiu $sp, $sp, 0x20"]
        for data, arch in ((be, "mipsbe"), (le, "mips"), (le, "mipsel")):
            out = binary_tools.disassemble(_write(data), arch=arch)
            self.assertEqual((out["arquitetura"], out["bits"]), ("mips", 32))
            self.assertEqual([i["instrucao"] for i in out["instrucoes"]], want, arch)
        self.assertEqual(binary_tools.disassemble(_write(be), arch="mips64be")["bits"], 64)

    def test_unknown_architecture_without_header_asks_for_arch(self):
        with self.assertRaises(ValueError):
            binary_tools.disassemble(_write(CODE_X64))   # sem cabeçalho reconhecível e sem «arch»

    def test_offset_out_of_range(self):
        with self.assertRaises(ValueError):
            binary_tools.disassemble(_write(CODE_X64), offset=999, arch="x64")
