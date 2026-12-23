"""0.7.44: catálogo de assets do projecto e «ver antes de dar por feito»."""
import io
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import api_chat  # noqa: E402
import asset_catalog  # noqa: E402
import config  # noqa: E402
from test_capacitar import run, scripted, texts  # noqa: E402


def png(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def sheet(columns, rows, cell=32, margin=4):
    """Folha de sprites com fundo transparente e um quadrado desenhado no meio de cada célula."""
    image = Image.new("RGBA", (columns * cell, rows * cell), (0, 0, 0, 0))
    for row in range(rows):
        for column in range(columns):
            image.paste((200, 30 + 20 * column, 30, 255), (column * cell + margin, row * cell + margin, (column + 1) * cell - margin, (row + 1) * cell - margin))
    return image


def beep(seconds=0.5):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(8000)
        sound.writeframes(b"\0\0" * int(8000 * seconds))
    return buffer.getvalue()


class MeasureTests(unittest.TestCase):
    def test_sprite_sheet_grid_from_the_transparent_gaps(self):
        self.assertEqual(asset_catalog.sheet_guess(sheet(8, 1)), dict(colunas=8, linhas=1, largura=32, altura=32, como="pelos intervalos transparentes"))
        self.assertEqual(asset_catalog.sheet_guess(sheet(4, 3, cell=48)), dict(colunas=4, linhas=3, largura=48, altura=48, como="pelos intervalos transparentes"))
        self.assertIsNone(asset_catalog.sheet_guess(sheet(1, 1, cell=64)), "um só desenho não é uma folha")

    def test_without_gaps_the_grid_is_a_guess_and_says_so(self):
        strip = Image.new("RGB", (256, 32), (10, 10, 10))
        self.assertEqual(asset_catalog.sheet_guess(strip)["como"], "palpite pela proporção")
        self.assertEqual(asset_catalog.sheet_guess(strip)["colunas"], 8)
        self.assertIsNone(asset_catalog.sheet_guess(Image.new("RGB", (800, 600), (0, 0, 0))), "um fundo normal não é uma folha")

    def test_irregular_drawings_are_not_called_a_grid(self):
        image = Image.new("RGBA", (300, 50), (0, 0, 0, 0))
        for left, right in ((5, 20), (40, 140), (150, 160), (250, 290)):
            image.paste((255, 0, 0, 255), (left, 10, right, 40))
        self.assertIsNone(asset_catalog.sheet_guess(image))


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "jogo"
        files = {"sprites/heroi.png": png(sheet(8, 1)), "sprites/fundo.png": png(Image.new("RGB", (800, 600), (20, 40, 90))), "sons/salto.wav": beep(),
                 "fontes/pixel.ttf": b"fonte", "main.py": b"print(1)", "node_modules/x/logo.png": png(sheet(2, 1)), "sprites/partido.png": b"isto nao e um png"}
        for relative, data in files.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        self.catalog = asset_catalog.Catalog(Path(self.tmp.name) / "meta", self.root)

    def test_refresh_measures_and_search_finds(self):
        self.assertEqual(self.catalog.hint(), "")
        report = self.catalog.refresh()
        self.assertEqual((report["total"], report["novos"]), (5, 5), "código e node_modules ficam de fora")
        files = self.catalog.load()["ficheiros"]
        self.assertEqual(files["sprites/heroi.png"]["folha"]["colunas"], 8)
        self.assertTrue(files["sprites/heroi.png"]["transparente"])
        self.assertEqual((files["sons/salto.wav"]["segundos"], files["sons/salto.wav"]["hz"]), (0.5, 8000))
        self.assertIn("problema", files["sprites/partido.png"])
        self.assertEqual(self.catalog.pending(), ["sprites/fundo.png", "sprites/heroi.png"], "só as imagens que abrem esperam descrição")
        self.catalog.describe("sprites/heroi.png", "Cavaleiro azul a correr,\n oito quadros.")
        self.assertEqual(self.catalog.pending(), ["sprites/fundo.png"])
        found = self.catalog.search("cavaleiro")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0], "sprites/heroi.png [imagem] 256×32, folha 8×1 de 32×32 (pelos intervalos transparentes), com transparência — Cavaleiro azul a correr, oito quadros.")
        self.assertEqual(len(self.catalog.search("", kind="som")), 1)
        self.assertEqual(len(self.catalog.search("SPRITES fundo")), 1, "todas as palavras, sem maiúsculas nem acentos a contar")
        self.assertEqual(self.catalog.search("dragão"), [])
        self.assertIn("assets_procurar", self.catalog.hint())
        self.assertIn("3 imagens, 1 sons, 1 fontes; 1 imagens descritas", self.catalog.hint())

    def test_changed_file_loses_its_description_and_deleted_file_leaves(self):
        self.catalog.refresh()
        self.catalog.describe("sprites/heroi.png", "Cavaleiro azul.")
        self.assertEqual(self.catalog.refresh()["novos"], 0)
        self.assertEqual(self.catalog.load()["ficheiros"]["sprites/heroi.png"]["descricao"], "Cavaleiro azul.", "sem mudanças a descrição fica")
        (self.root / "sprites/heroi.png").write_bytes(png(sheet(4, 1)))
        (self.root / "sons/salto.wav").unlink()
        report = self.catalog.refresh()
        self.assertEqual((report["mudados"], report["retirados"], report["total"]), (1, 1, 4))
        entry = self.catalog.load()["ficheiros"]["sprites/heroi.png"]
        self.assertEqual((entry["folha"]["colunas"], entry.get("descricao")), (4, None))

    def test_folder_outside_the_project_is_refused(self):
        with self.assertRaises(ValueError):
            self.catalog.refresh("../")


class RequestTests(unittest.TestCase):
    FILES = {"sprites/heroi.png": png(sheet(8, 1)), "sprites/fundo.png": png(Image.new("RGB", (800, 600), (20, 40, 90))), "sons/salto.wav": beep()}

    def test_model_catalogues_then_finds_the_asset_by_what_it_shows(self):
        seen, described = [], []
        model = scripted([("assets_procurar", dict(texto="heroi")), ("assets_catalogar", {}), ("assets_procurar", dict(texto="cavaleiro"))], seen)

        def adapter(provider, chosen, messages, tools, params):
            content = messages[0].get("content")
            if not tools and isinstance(content, list) and any(part.get("type") == "image_url" for part in content):
                described.append(content[0]["text"])   # é o pedido de descrição de um asset, não a conversa
                return dict(content="Cavaleiro azul a correr, oito quadros." if "heroi" in content[0]["text"] else "Céu azul escuro, fundo do nível.", tool_calls=[])
            return model(provider, chosen, messages, tools, params)

        with patch("api_chat._accepts_images", return_value=True):
            row = run("monta o jogo com os assets da pasta sprites", self.FILES, adapter)
        self.assertEqual(row["erro"], "")
        results = texts(seen[-1]["messages"], "tool")
        self.assertIn("Ainda não há catálogo", results[0])
        self.assertIn("3 ficheiros (2 imagens, 1 sons, 0 fontes)", results[1])
        self.assertIn("Imagens descritas agora: 2; por descrever: 0", results[1])
        self.assertEqual(len(described), 2)
        self.assertIn("256×32", described[1] if "heroi" in described[1] else described[0], "o modelo que descreve recebe o que já se mediu")
        self.assertIn("sprites/heroi.png [imagem] 256×32, folha 8×1 de 32×32", results[2])
        self.assertIn("Cavaleiro azul a correr", results[2])
        self.assertNotIn("fundo.png", results[2])

    def test_without_a_model_that_sees_the_catalogue_still_measures(self):
        seen = []
        with patch("api_chat._accepts_images", return_value=False), patch("api_chat._vision_model", return_value=None):
            run("cataloga os assets", self.FILES, scripted([("assets_catalogar", {}), ("assets_procurar", dict(tipo="imagem"))], seen))
        results = texts(seen[-1]["messages"], "tool")
        self.assertIn("Sem descrições", results[0])
        self.assertIn("folha 8×1 de 32×32", results[1])

    def test_next_request_is_told_the_catalogue_exists(self):
        root = Path(tempfile.mkdtemp())
        meta = root / "meta"
        (root / "p").mkdir()
        (root / "p" / "heroi.png").write_bytes(self.FILES["sprites/heroi.png"])
        asset_catalog.Catalog(meta, root / "p").refresh()
        import api
        ctx = dict(on=True, base=str(root / "p"))
        api.Api._attach_project_context(api.Api.__new__(api.Api), ctx, meta, "faz o jogo")
        self.assertIn("catálogo de assets (1 imagens", ctx["_continuity"])


class LookFirstTests(unittest.TestCase):
    PAGE = ("escrever_ficheiro", dict(caminho="index.html", conteudo="<h1>Jogo</h1>"))

    def asked(self, seen):
        return [n for n, round_ in enumerate(seen) if any("ainda não viste o resultado a correr" in text for text in texts(round_["messages"], "user"))]

    def test_visual_change_without_looking_is_sent_back_once(self):
        seen = []
        with patch("api_chat._accepts_images", return_value=True):
            row = run("faz a página do jogo com janela no browser", {}, scripted([self.PAGE], seen), look=True)
        self.assertEqual(row["erro"], "")
        self.assertEqual(self.asked(seen), [2], "o modelo ia acabar na ronda 1; a ronda 2 já leva o pedido para correr e olhar, e não há terceira")
        self.assertIn("«index.html»", texts(seen[2]["messages"], "user")[-1])

    def test_not_asked_when_off_when_blind_or_when_nothing_visual_changed(self):
        cases = [(dict(look=False), True, self.PAGE), (dict(look=True), False, self.PAGE), (dict(look=True), True, ("escrever_ficheiro", dict(caminho="contas.py", conteudo="print(2 + 2)")))]
        for options, sees, write in cases:
            seen = []
            with patch("api_chat._accepts_images", return_value=sees), patch("api_chat._vision_model", return_value=None):
                run("faz a página do jogo com janela no browser", {}, scripted([write], seen), **options)
            self.assertEqual(self.asked(seen), [], (options, sees, write[1]["caminho"]))

    def test_what_counts_as_visual(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "projeto"  # uma pasta abaixo: a função olha para a pasta de cima, e a temporária do sistema pode ter HTML de outros
            (root / "web").mkdir(parents=True)
            (root / "web" / "index.html").write_text("<p>")
            (root / "web" / "jogo.js").write_text("let x")
            (root / "servidor.js").write_text("require('http')")
            (root / "jogo.py").write_text("import pygame\npygame.init()")
            (root / "contas.py").write_text("# fala de pygame num comentário\nprint(1)")
            for name, visual in {"web/index.html": True, "web/jogo.js": True, "servidor.js": False, "jogo.py": True, "contas.py": False, "nivel.lua": True, "dados.json": False}.items():
                self.assertEqual(api_chat._visual_file(root / name), visual, name)

    def test_option_is_on_by_default_and_can_be_turned_off(self):
        self.assertTrue(config.normalize_agent({})["look_first"])
        self.assertFalse(config.normalize_agent(dict(agent=dict(look_first=False)))["look_first"])
        self.assertEqual(json.loads(json.dumps(config.default_config()))["preferences"]["agent"]["look_first"], True)


if __name__ == "__main__":
    unittest.main()
