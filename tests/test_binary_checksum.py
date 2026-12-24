"""0.7.64: campo de verificação de um binário — achar a fórmula (checksum_solve) e recalculá-la (checksum_fix)."""
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import avaliar_modelos as bench  # noqa: E402
import binary_tools  # noqa: E402
import tool_catalog  # noqa: E402


def _files(**blobs):
    folder = Path(tempfile.mkdtemp())
    for name, data in blobs.items():
        (folder / name).write_bytes(data)
    return folder


class ChecksumTests(unittest.TestCase):
    def test_the_bench_firmware_formula_is_found_and_reapplied(self):
        folder = _files(v1=bench._firmware(1, b"NORMAL"), v2=bench._firmware(2, b"SEGURO"), v3=bench._firmware(3, b"NORMAL"))
        out = binary_tools.checksum_solve(folder / "v3", [folder / "v1", folder / "v2"])
        self.assertEqual(out["formulas"][0]["formula"], "soma-compl:2:-2:antes:0:little")
        self.assertIn("boa", out["formulas"][0]["confianca"])
        self.assertIn("últimos 2 bytes", out["formulas"][0]["descricao"])
        new = folder / "novo"
        new.write_bytes((folder / "v3").read_bytes().replace(b"MODO=NORMAL", b"MODO=TURBO_"))
        done = binary_tools.checksum_fix(new, out["formulas"][0]["formula"])
        self.assertTrue(done["alterado"])
        self.assertEqual(new.read_bytes(), bench._firmware(3, b"TURBO_"))
        self.assertFalse(binary_tools.checksum_fix(new, out["formulas"][0]["formula"])["alterado"])   # já está certo

    def test_crc32_at_the_end_and_crc16_at_the_start(self):
        body = bytes(range(200)) * 3
        folder = _files(a=body + zlib.crc32(body).to_bytes(4, "big"),
                        b=binary_tools._crc(16, 0xA001, 0xFFFF, True)(body).to_bytes(2, "little") + body)
        self.assertIn("crc32:4:-4:antes:0:big", [f["formula"] for f in binary_tools.checksum_solve(folder / "a")["formulas"]])
        self.assertIn("crc16-modbus:2:0:depois:0:little", [f["formula"] for f in binary_tools.checksum_solve(folder / "b")["formulas"]])

    def test_known_crc_check_values(self):   # «123456789»: valores de referência dos catálogos de CRC
        data = b"123456789"
        algos = binary_tools._check_algorithms()
        for name, want in (("crc16-ccitt-false", 0x29B1), ("crc16-xmodem", 0x31C3), ("crc16-arc", 0xBB3D), ("crc16-modbus", 0x4B37),
                           ("crc16-kermit", 0x2189), ("crc16-x25", 0x906E), ("crc8", 0xF4), ("crc32-mpeg2", 0x0376E6E7)):
            self.assertEqual(algos[name][1](data, algos[name][0][0]), want, name)

    def test_a_field_in_the_middle_needs_the_offset_and_examples_filter_coincidences(self):
        head, tail = b"HDR!" + bytes(40), bytes(range(90))
        blob = head + (sum(head + tail) % 65536).to_bytes(2, "little") + tail
        folder = _files(a=blob, outro=b"nada a ver com o formato" * 9)
        self.assertNotIn("soma:2:44:resto:0:little", [f["formula"] for f in binary_tools.checksum_solve(folder / "a")["formulas"]])
        self.assertIn("soma:2:44:resto:0:little", [f["formula"] for f in binary_tools.checksum_solve(folder / "a", offset="0x2C", limit=40)["formulas"]])
        out = binary_tools.checksum_solve(folder / "a", [folder / "outro"], offset=44)
        self.assertEqual(out["formulas"], [])
        self.assertIn("Nenhuma fórmula", out["nota"])

    def test_bad_formulas_are_refused(self):
        folder = _files(a=bytes(64))
        for bad in ("", "soma", "nada:2:-2:antes:0:little", "soma:2:-2:antes:0:meio", "soma:2:900:antes:0:little"):
            with self.assertRaises(ValueError):
                binary_tools.checksum_fix(folder / "a", bad)

    def test_the_tool_is_declared(self):
        tools = {name: item["function"] for name, item in tool_catalog.CODING_TOOLS.items()}
        self.assertIn("verificacao", tools["binario_ver"]["parameters"]["properties"]["acao"]["enum"])
        self.assertIn("verificacao", tools["binario_alterar"]["parameters"]["properties"])
        self.assertEqual(tools["binario_alterar"]["parameters"]["required"], ["caminho"])


class LengthFieldTests(unittest.TestCase):
    def test_the_bench_size_field_is_found_and_reapplied(self):
        # o rev-firmware-tamanho: trocar NOME=SALA por um texto mais comprido obriga a reajustar o campo do tamanho e o CRC
        folder = _files(a1=bench._firmware2(1, b"SALA"), a2=bench._firmware2(2, b"COZINHA"), a3=bench._firmware2(3, b"SALA"))
        out = binary_tools.length_solve(folder / "a3", [folder / "a1", folder / "a2"])
        self.assertEqual(out["campos"][0]["formula"], "2:6:10:big")
        self.assertIn("boa", out["campos"][0]["confianca"])
        self.assertIn("offset 0x6", out["campos"][0]["descricao"])
        new = folder / "novo"
        new.write_bytes((folder / "a3").read_bytes().replace(b"NOME=SALA;", b"NOME=GARAGEM-NORTE;"))
        done = binary_tools.length_fix(new, out["campos"][0]["formula"])   # primeiro o tamanho…
        self.assertTrue(done["alterado"])
        csum = binary_tools.checksum_solve(folder / "a3", [folder / "a1", folder / "a2"])
        binary_tools.checksum_fix(new, csum["formulas"][0]["formula"])      # …depois o CRC, que cobre o campo do tamanho
        self.assertEqual(new.read_bytes(), bench._firmware2(3, b"GARAGEM-NORTE"))
        self.assertFalse(binary_tools.length_fix(new, out["campos"][0]["formula"])["alterado"])   # já está certo

    def test_total_size_little_endian_and_examples_filter_coincidences(self):
        def blob(payload):   # campo de 2 bytes LE no início = tamanho TOTAL do ficheiro (excesso 0)
            return (len(payload) + 2).to_bytes(2, "little") + payload
        folder = _files(a=blob(bytes(range(60))), b=blob(bytes(range(130))), ruido=b"x" * 300)
        campos = binary_tools.length_solve(folder / "a", [folder / "b"])["campos"]
        self.assertEqual(campos[0]["formula"], "2:0:0:little")
        self.assertIn("tamanho total", campos[0]["descricao"])
        self.assertEqual(binary_tools.length_solve(folder / "a", [folder / "ruido"])["campos"], [])

    def test_bad_formulas_are_refused(self):
        folder = _files(a=bytes(64))
        for bad in ("", "2", "9:0:0:little", "2:0:0:meio", "2:0:-1:big"):
            with self.assertRaises(ValueError):
                binary_tools.length_fix(folder / "a", bad)

    def test_the_tool_is_declared(self):
        tools = {name: item["function"] for name, item in tool_catalog.CODING_TOOLS.items()}
        self.assertIn("tamanho", tools["binario_ver"]["parameters"]["properties"]["acao"]["enum"])
        self.assertIn("tamanho", tools["binario_alterar"]["parameters"]["properties"])
