"""Novidades no catálogo (ferramentas e integrações MCP) e o MCP de reverse engineering."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import api
import catalog_news
import config
import integration_catalog as ic


class NewItemsLogicTests(unittest.TestCase):
    """Lógica pura: o que conta como novidade, sem tocar na app."""

    def _tool(self, key, automatic=True, status="missing"):
        return {"key": key, "name": key, "automatic": automatic, "status": status}

    def _preset(self, kind, server_id=""):
        return {"kind": kind, "name": kind, "server_id": server_id}

    def test_first_run_is_quiet(self):
        cfg = {}  # sem catalog_seen_initialized
        result = catalog_news.new_items(cfg, [self._tool("a")], [self._preset("github")])
        self.assertFalse(result["initialized"])
        self.assertEqual(result["tools"], [])
        self.assertEqual(result["presets"], [])

    def test_only_unseen_installable_tools_count(self):
        cfg = catalog_news.with_seen({}, ["ja_vista"], [])
        tools = [self._tool("nova"), self._tool("ja_vista"),
                 self._tool("instalada", status="installed"), self._tool("manual", automatic=False)]
        result = catalog_news.new_items(cfg, tools, [])
        self.assertEqual([t["key"] for t in result["tools"]], ["nova"])

    def test_only_unseen_unconfigured_presets_count(self):
        cfg = catalog_news.with_seen({}, [], ["vista"])
        presets = [self._preset("nova"), self._preset("vista"), self._preset("ligada", server_id="srv1")]
        result = catalog_news.new_items(cfg, [], presets)
        self.assertEqual([p["kind"] for p in result["presets"]], ["nova"])

    def test_with_seen_accumulates_and_initializes(self):
        cfg = catalog_news.with_seen({}, ["a"], ["github"])
        self.assertTrue(cfg["catalog_seen_initialized"])
        cfg = catalog_news.with_seen(cfg, ["b"], [])
        self.assertEqual(cfg["catalog_seen"]["tools"], ["a", "b"])
        self.assertEqual(cfg["catalog_seen"]["presets"], ["github"])


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root = Path(self.temp.name).resolve()
        self.settings = self.root / "settings"
        self.app_root = self.root / "app"
        self.settings.mkdir()
        self.app_root.mkdir()
        self.patches = [
            patch("config.config_dir", return_value=self.settings),
            patch("config.application_root", return_value=self.app_root),
        ]
        for item in self.patches:
            item.start()
        config.save_config(config.default_config())
        self.app = api.Api()

    def tearDown(self):
        self.app._mcp.close()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    # ---- MCP de reverse engineering ----
    def test_ensure_reverse_engineered_creates_enabled_server_once(self):
        ic.ensure_reverse_engineered()
        servers = [s for s in config.load_config().get("mcp_servers", []) if s.get("preset") == "reverse_engineered"]
        self.assertEqual(len(servers), 1)
        server = servers[0]
        self.assertTrue(server["enabled"])
        self.assertEqual(server["approval"], "each")
        self.assertEqual(server["transport"], "stdio")
        self.assertTrue(any("re_mcp_server" in str(a) or a == "--reverse-engineered-mcp" for a in server["args"]))
        ic.ensure_reverse_engineered()  # idempotente
        servers = [s for s in config.load_config().get("mcp_servers", []) if s.get("preset") == "reverse_engineered"]
        self.assertEqual(len(servers), 1)

    def test_reverse_engineered_not_recreated_after_removal(self):
        ic.ensure_reverse_engineered()
        cfg = config.load_config()
        cfg["mcp_servers"] = [s for s in cfg["mcp_servers"] if s.get("preset") != "reverse_engineered"]
        config.save_config(cfg)
        ic.ensure_reverse_engineered()  # flag já marcada: respeita a remoção
        servers = [s for s in config.load_config().get("mcp_servers", []) if s.get("preset") == "reverse_engineered"]
        self.assertEqual(servers, [])

    # ---- Aviso de novidades ----
    def test_first_run_seeds_everything_and_is_quiet(self):
        result = self.app.get_catalog_news()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["first_run"])
        self.assertEqual(result["tools"], [])
        self.assertEqual(result["presets"], [])
        cfg = config.load_config()
        self.assertTrue(cfg["catalog_seen_initialized"])
        for kind in ic.CATALOG:
            self.assertIn(kind, cfg["catalog_seen"]["presets"])

    def test_new_preset_shows_after_first_run(self):
        self.app.get_catalog_news()  # semeia tudo
        cfg = config.load_config()
        cfg["catalog_seen"]["presets"] = [k for k in cfg["catalog_seen"]["presets"] if k != "github"]
        config.save_config(cfg)
        result = self.app.get_catalog_news()
        self.assertFalse(result["first_run"])
        self.assertIn("github", [p["kind"] for p in result["presets"]])

    def test_new_tool_shows_and_mark_seen_hides(self):
        self.app.get_catalog_news()  # semeia tudo
        updates = self.app.get_tool_updates()
        self.assertTrue(updates["ok"], updates)
        candidate = next((t for t in updates["tools"] if t["automatic"] and t["status"] != "installed"), None)
        if candidate is None:
            self.skipTest("Nenhuma ferramenta automática por instalar no manifesto.")
        cfg = config.load_config()
        cfg["catalog_seen"]["tools"] = [k for k in cfg["catalog_seen"]["tools"] if k != candidate["key"]]
        config.save_config(cfg)
        result = self.app.get_catalog_news()
        self.assertIn(candidate["key"], [t["key"] for t in result["tools"]])
        marked = self.app.mark_catalog_seen([candidate["key"]], [])
        self.assertTrue(marked["ok"], marked)
        result = self.app.get_catalog_news()
        self.assertNotIn(candidate["key"], [t["key"] for t in result["tools"]])


if __name__ == "__main__":
    unittest.main()
