"""0.7.45: cortar uma folha de sprites em quadros e juntar quadros numa folha."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import avaliar_modelos as bench  # noqa: E402
import sprite_tools  # noqa: E402
from test_assets import png, sheet  # noqa: E402
from test_capacitar import PROVIDER, scripted, texts  # noqa: E402


def look(path):
    """A imagem já lida e com o ficheiro fechado."""
    with Image.open(path) as image:
        return image.copy()


class SpriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, image):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, "PNG")
        return path

    def test_cut_with_the_guessed_grid_and_with_a_given_one(self):
        source = self.write("heroi.png", sheet(8, 1))
        done = sprite_tools.cut(source, self.root / "quadros")
        self.assertEqual((done["columns"], done["rows"], done["width"], done["height"], len(done["files"])), (8, 1, 32, 32, 8))
        self.assertEqual([item.name for item in done["files"][:2]], ["heroi_00.png", "heroi_01.png"])
        self.assertEqual(look(done["files"][3]).size, (32, 32))
        self.assertEqual(look(done["files"][3]).getpixel((16, 16)), sheet(8, 1).getpixel((3 * 32 + 16, 16)), "o quadro 3 é a quarta célula")
        by_size = sprite_tools.cut(source, self.root / "metades", width=64, height=32)
        self.assertEqual((by_size["columns"], len(by_size["files"])), (4, 4))
        by_count = sprite_tools.cut(self.write("grelha.png", sheet(4, 3, cell=48)), self.root / "grelha", columns=4, rows=3)
        self.assertEqual((by_count["width"], by_count["height"], len(by_count["files"])), (48, 48, 12))

    def test_empty_cells_are_skipped_and_leftover_pixels_are_reported(self):
        image = sheet(4, 2)
        image.paste((0, 0, 0, 0), (64, 32, 128, 64))   # as duas últimas células ficam vazias
        done = sprite_tools.cut(self.write("explosao.png", image), self.root / "q", columns=4, rows=2)
        self.assertEqual((len(done["files"]), done["empty"]), (6, 2))
        self.assertEqual(done["files"][-1].name, "explosao_05.png", "a numeração é a da célula, mesmo saltando as vazias")
        odd = sprite_tools.cut(self.write("torta.png", Image.new("RGBA", (100, 32), (9, 9, 9, 255))), self.root / "t", width=32, height=32)
        self.assertEqual((odd["columns"], odd["leftover"]), (3, (4, 0)))

    def test_refuses_what_it_cannot_do_safely(self):
        source = self.write("heroi.png", sheet(8, 1))
        sprite_tools.cut(source, self.root / "q")
        with self.assertRaisesRegex(ValueError, "Já há quadros"):
            sprite_tools.cut(source, self.root / "q")
        sprite_tools.cut(source, self.root / "q", replace=True)
        with self.assertRaisesRegex(ValueError, "adivinhar a grelha"):
            sprite_tools.cut(self.write("fundo.png", Image.new("RGB", (800, 600), (1, 2, 3))), self.root / "f")
        with self.assertRaisesRegex(ValueError, "máximo"):
            sprite_tools.cut(source, self.root / "m", width=1, height=1)
        with self.assertRaisesRegex(ValueError, "não cabem"):
            sprite_tools.cut(source, self.root / "g", width=999, height=999)
        (self.root / "nota.txt").write_text("x")
        with self.assertRaisesRegex(ValueError, "imagem suportada"):
            sprite_tools.cut(self.root / "nota.txt", self.root / "n", columns=1, rows=1)
        with self.assertRaisesRegex(ValueError, "Já existe"):
            sprite_tools.join([source], source)
        with self.assertRaisesRegex(ValueError, ".png"):
            sprite_tools.join([source], self.root / "folha.jpg")

    def test_join_makes_equal_cells_and_cut_gives_the_frames_back(self):
        frames = sprite_tools.cut(self.write("heroi.png", sheet(6, 1)), self.root / "q")["files"]
        done = sprite_tools.join(frames, self.root / "nova" / "folha.png", columns=3)
        self.assertEqual((done["columns"], done["rows"], done["width"], done["height"], done["sheet"], done["uneven"]), (3, 2, 32, 32, (96, 64), False))
        again = sprite_tools.cut(done["file"], self.root / "volta")
        self.assertEqual(len(again["files"]), 6)
        self.assertEqual(look(again["files"][4]).tobytes(), look(frames[4]).tobytes(), "juntar e cortar devolve os mesmos píxeis")

    def test_join_of_different_sizes_aligns_inside_the_cell(self):
        small = self.write("a.png", Image.new("RGBA", (10, 10), (255, 0, 0, 255)))
        big = self.write("b.png", Image.new("RGBA", (30, 40), (0, 255, 0, 255)))
        centre = sprite_tools.join([small, big], self.root / "centro.png")
        self.assertEqual((centre["width"], centre["height"], centre["uneven"]), (30, 40, True))
        image = look(centre["file"])
        self.assertEqual((image.getpixel((15, 20))[3], image.getpixel((15, 38))[3]), (255, 0), "ao centro: os pés ficam no ar")
        bottom = look(sprite_tools.join([small, big], self.root / "baixo.png", align="baixo")["file"])
        self.assertEqual((bottom.getpixel((15, 38))[3], bottom.getpixel((15, 20))[3]), (255, 0), "em baixo: todos assentam no chão")


class RequestTests(unittest.TestCase):
    def ask(self, calls, files, **prefs):
        seen, left = [], {}

        def check(folder):
            left.update({item.relative_to(folder).as_posix(): item for item in folder.rglob("*") if item.is_file()})
            left["_sizes"] = {name: look(path).size for name, path in left.items() if name.endswith(".png")}
            return True, ""
        row = bench.run_task("ensaio", dict(prompt="corta a folha do herói e monta a animação", files=files, check=check), PROVIDER, PROVIDER["models"][0], 2, False, scripted(calls, seen), **prefs)
        return row, texts(seen[-1]["messages"], "tool"), left

    def test_model_cuts_a_sheet_and_joins_the_frames_again(self):
        calls = [("sprites_cortar", dict(caminho="sprites/heroi.png")),
                 ("sprites_juntar", dict(pasta="sprites/heroi_quadros", saida="sprites/heroi_2x4.png", colunas=4)),
                 ("sprites_cortar", dict(caminho="../fora.png")), ("sprites_cortar", dict(caminho="sprites/heroi.png"))]
        row, results, left = self.ask(calls, {"sprites/heroi.png": png(sheet(8, 1))})
        self.assertEqual(row["erro"], "")
        self.assertIn("cortada em 8×1: 8 quadro(s) de 32×32 píxeis em sprites/heroi_quadros, de heroi_00.png a heroi_07.png", results[0])
        self.assertIn("Folha sprites/heroi_2x4.png criada: 8 quadros em 4×2, cada célula com 32×32 píxeis (folha de 128×64)", results[1])
        self.assertTrue(results[2].startswith("Erro em sprites_cortar"), "fora do projecto não se corta: " + results[2][:120])
        self.assertIn("Já há quadros", results[3])
        self.assertEqual(left["_sizes"]["sprites/heroi_2x4.png"], (128, 64))
        self.assertEqual(len([name for name in left if name.startswith("sprites/heroi_quadros/")]), 8)
        self.assertEqual(left["_sizes"]["sprites/heroi.png"], (256, 32), "a folha original fica como estava")

    def test_tools_are_offered_to_the_writer_but_not_to_read_only_agents(self):
        import agent_runtime
        import tool_catalog
        names = set(tool_catalog.CODING_TOOLS)
        self.assertTrue({"sprites_cortar", "sprites_juntar"} <= names)
        self.assertFalse({"sprites_cortar", "sprites_juntar"} & set(agent_runtime.READ_TOOLS))
        self.assertFalse({"sprites_cortar", "sprites_juntar"} & set(agent_runtime.CHILD_TOOLS))


if __name__ == "__main__":
    unittest.main()
