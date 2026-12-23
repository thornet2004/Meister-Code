"""Biblioteca de projectos de referência: lista, índice, procura, leitura e ligação ao agente."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import api
from agent_runtime import READ_TOOLS
from project_library import ProjectLibrary
from tool_catalog import LOCAL_TOOLS, describe_tools, slim_tools


class ProjectLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.base = Path(self.temp.name).resolve()
        self.loja = self.base / "loja"
        (self.loja / "src").mkdir(parents=True)
        (self.loja / "src" / "carrinho.py").write_text("def calcular_portes(peso):\n    return 3.5 if peso < 2 else 7.0\n", encoding="utf-8")
        (self.loja / ".env").write_text("CHAVE=segredo-da-loja\n", encoding="utf-8")
        self.jogo = self.base / "jogo"
        self.jogo.mkdir()
        (self.jogo / "rolos.js").write_text("function girar_rolos(aposta) {\n  return aposta * 2;\n}\n", encoding="utf-8")
        self.lib = ProjectLibrary(self.base / "dados" / "biblioteca")

    def tearDown(self):
        self.temp.cleanup()

    def test_add_list_search_across_projects(self):
        a = self.lib.add(str(self.loja), note="loja em Python")
        self.lib.add(str(self.jogo), name="Slot")
        self.assertEqual(a["name"], "loja")
        self.assertEqual(a["indexed"], 1, "o .env não é indexado")
        self.assertEqual([p["name"] for p in self.lib.list()], ["loja", "Slot"])
        found = self.lib.search("calcular_portes")
        self.assertEqual(found["results"][0]["projecto"], "loja")
        self.assertEqual(found["results"][0]["path"], "src/carrinho.py")
        self.assertIn("calcular_portes", found["results"][0]["excerpt"])
        self.assertEqual(self.lib.search("girar_rolos")["results"][0]["projecto"], "Slot")
        self.assertEqual(self.lib.search("girar_rolos", project="loja")["results"], [])
        self.assertEqual(self.lib.search("segredo-da-loja")["results"], [], "o conteúdo do .env nunca aparece")

    def test_index_lives_outside_the_project_folder(self):
        before = sorted(p.name for p in self.loja.rglob("*"))
        self.lib.add(str(self.loja))
        self.lib.search("portes")
        self.assertEqual(sorted(p.name for p in self.loja.rglob("*")), before, "a pasta do utilizador só é lida")

    def test_search_sees_changes_made_after_indexing(self):
        self.lib.add(str(self.loja))
        (self.loja / "src" / "carrinho.py").write_text("def aplicar_desconto(total):\n    return total * 0.9\n", encoding="utf-8")
        self.assertEqual(self.lib.search("calcular_portes")["results"], [], "o texto antigo não é mostrado, mesmo com o índice recente")
        with patch("project_library.REFRESH_AFTER", -1):  # passado o intervalo, a procura volta a percorrer a pasta
            found = self.lib.search("aplicar_desconto")
        self.assertTrue(found["results"], "ficheiro alterado volta a ser lido")

    def test_read_is_confined_and_refuses_secrets(self):
        self.lib.add(str(self.loja))
        got = self.lib.read("loja", "src/carrinho.py", 2, 1)
        self.assertEqual(got["text"].strip(), "return 3.5 if peso < 2 else 7.0")
        self.assertEqual(got["total_lines"], 2)
        with self.assertRaises(ValueError):
            self.lib.read("loja", "../jogo/rolos.js")
        with self.assertRaises(ValueError):
            self.lib.read("loja", str(self.jogo / "rolos.js"))
        with self.assertRaises(ValueError):
            self.lib.read("loja", ".env")
        with self.assertRaises(ValueError):
            self.lib.read("loja", "nao-existe.py")
        with self.assertRaises(ValueError):
            self.lib.read("outro", "src/carrinho.py")

    def test_secret_files_and_folders_stay_out_of_index_and_reads(self):
        from project_library import is_secret
        dados = self.base / "dados-de-programa"
        (dados / ".sandbox-secrets").mkdir(parents=True)
        (dados / "plugins").mkdir()
        (dados / "auth.json").write_text('{"refresh": "MARCAUNICAAUTH"}', encoding="utf-8")
        (dados / ".sandbox-secrets" / "x.json").write_text('{"v": "MARCAUNICASANDBOX"}', encoding="utf-8")
        (dados / "chave openrouter.txt").write_text("MARCAUNICACHAVE", encoding="utf-8")
        (dados / "servidor.pem").write_text("MARCAUNICAPEM", encoding="utf-8")
        (dados / "plugins" / "tokenizer.py").write_text("def partir_tokens(texto):\n    return texto.split()\n", encoding="utf-8")
        (dados / "config.toml").write_text('modelo = "MARCAUNICACONFIG"\n', encoding="utf-8")
        added = self.lib.add(str(dados))
        self.assertEqual(added["indexed"], 2, "só o código e a configuração normal")
        for word in ("AUTH", "SANDBOX", "CHAVE", "PEM"):
            self.assertEqual(self.lib.search("MARCAUNICA" + word)["results"], [], word)
        self.assertTrue(self.lib.search("partir_tokens")["results"], "código com «token» no nome continua a contar")
        self.assertTrue(self.lib.search("MARCAUNICACONFIG")["results"])
        for path in ("auth.json", ".sandbox-secrets/x.json", "chave openrouter.txt", "servidor.pem"):
            with self.assertRaises(ValueError, msg=path):
                self.lib.read("dados-de-programa", path)
        self.assertIn("partir_tokens", self.lib.read("dados-de-programa", "plugins/tokenizer.py")["text"])
        for rel in (".env.local", "x/.ssh/config", "Acesso servidor.txt", "id_ed25519", "api-key.yaml", "TOKENS.JSON", "certs/site.KEY"):
            self.assertTrue(is_secret(rel), rel)
        for rel in ("src/token_parser.js", "docs/readme.md", "package.json", "auth/login.php", "secretaria/agenda.py"):
            self.assertFalse(is_secret(rel), rel)

    def test_add_rejects_bad_and_duplicate_folders_and_renames_clashes(self):
        with self.assertRaises(ValueError):
            self.lib.add("")
        with self.assertRaises(ValueError):
            self.lib.add(str(self.base / "nao-existe"))
        with self.assertRaises(ValueError):
            self.lib.add(self.loja.anchor)
        self.lib.add(str(self.loja))
        with self.assertRaises(ValueError):
            self.lib.add(str(self.loja))
        self.assertEqual(self.lib.add(str(self.jogo), name="loja")["name"], "loja (2)")

    def test_remove_deletes_only_the_index(self):
        item = self.lib.add(str(self.loja))
        index_dir = self.lib.root / item["id"]
        self.assertTrue(index_dir.is_dir())
        self.assertTrue(self.lib.remove(item["id"])["removed"])
        self.assertFalse(index_dir.exists())
        self.assertTrue((self.loja / "src" / "carrinho.py").is_file())
        self.assertEqual(self.lib.list(), [])
        with self.assertRaises(ValueError):
            self.lib.search("portes", project="loja")

    def test_missing_folder_is_reported_not_fatal(self):
        self.lib.add(str(self.loja))
        self.lib.add(str(self.jogo))
        import shutil
        shutil.rmtree(self.jogo)
        found = self.lib.search("calcular_portes")
        self.assertEqual(found["indisponiveis"], ["jogo"])
        self.assertEqual(found["results"][0]["projecto"], "loja")
        self.assertFalse([p for p in self.lib.list() if p["name"] == "jogo"][0]["exists"])

    def test_tools_registered_read_only_and_slim_group(self):
        for name in ("biblioteca_procurar", "biblioteca_ler"):
            self.assertIn(name, LOCAL_TOOLS)
            self.assertIn(name, READ_TOOLS)
        tools = [LOCAL_TOOLS["biblioteca_procurar"], LOCAL_TOOLS["biblioteca_ler"]]
        self.assertIn("BIBLIOTECA", describe_tools(tools))
        self.assertNotIn("BIBLIOTECA", describe_tools([LOCAL_TOOLS["git_consultar"]]))
        kept, hidden = slim_tools(tools, "corrige este erro")
        self.assertEqual(kept, [])
        self.assertEqual(hidden, ["biblioteca de projectos"])
        kept, hidden = slim_tools(tools, "faz como fiz no outro projecto")
        self.assertEqual(len(kept), 2)

    def test_bridge_filter_and_dispatch(self):
        settings = self.base / "settings"
        settings.mkdir()
        with patch("config.config_dir", return_value=settings), patch("config.application_root", return_value=self.base / "app"):
            app = api.Api()
            app._window = MagicMock()
            tools = [LOCAL_TOOLS["git_consultar"], LOCAL_TOOLS["biblioteca_procurar"], LOCAL_TOOLS["biblioteca_ler"]]
            self.assertEqual([t["function"]["name"] for t in app._library_filter_tools(tools)], ["git_consultar"], "biblioteca vazia: sem ferramentas")
            self.assertFalse(app.add_library_project(str(self.base / "nao-existe"))["ok"])
            added = app.add_library_project(str(self.loja), "Loja", "feita pelo ChatGPT")
            self.assertTrue(added["ok"], added)
            self.assertEqual(app.get_library()["projects"][0]["name"], "Loja")
            shown = app._library_filter_tools(tools)
            self.assertEqual(len(shown), 3)
            self.assertIn("Loja (feita pelo ChatGPT)", shown[1]["function"]["description"])
            self.assertNotIn("Loja", LOCAL_TOOLS["biblioteca_procurar"]["function"]["description"], "o catálogo não é alterado")
            self.assertTrue(app.search_library("calcular_portes")["results"])
            ctx = {"base": str(self.base), "scope": "project", "on": True}
            steps = []
            found = json.loads(app._dispatch_local_tool("biblioteca_procurar", {"pesquisa": "calcular_portes"}, steps, ctx, str(self.base), str(self.base)))
            self.assertEqual(found["results"][0]["projecto"], "Loja")
            text = json.loads(app._dispatch_local_tool("biblioteca_ler", {"projecto": "Loja", "caminho": "src/carrinho.py"}, steps, ctx, str(self.base), str(self.base)))
            self.assertIn("calcular_portes", text["text"])
            denied = json.loads(app._dispatch_local_tool("biblioteca_ler", {"projecto": "Loja", "caminho": ".env"}, steps, ctx, str(self.base), str(self.base)))
            self.assertIn("error", denied)
            self.assertEqual([s["ok"] for s in steps], [True, True, False])
            self.assertTrue(app.refresh_library_project(added["project"]["id"])["ok"])
            self.assertTrue(app.remove_library_project(added["project"]["id"])["ok"])
            self.assertEqual(app.get_library()["projects"], [])


if __name__ == "__main__":
    unittest.main()
