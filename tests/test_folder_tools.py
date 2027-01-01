import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import api
import config
import folder_tools
from mcp_bridge import redact

ROOT = Path(__file__).resolve().parents[1]


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root = Path(self.temp.name).resolve()
        self.patches = [patch("config.config_dir", return_value=self.root / "settings"), patch("config.application_root", return_value=self.root / "app")]
        for item in self.patches:
            item.start()
        config.save_config(config.default_config())
        self.app = api.Api()

    def tearDown(self):
        self.app._folder_tools.close()
        self.app._mcp.close()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def manifest(self, directory=None, name="Demo", approval="auto"):
        folder = (directory or folder_tools.root()) / name
        folder.mkdir(parents=True)
        data = {"version": 1, "name": name, "description": "Uma ferramenta de teste.", "enabled": True, "approval": approval,
                "server": {"transport": "stdio", "command": sys.executable, "args": ["-u", str(ROOT / "mcp_demo.py")], "cwd": "${workspace}", "env": {"TOKEN": "folder-secret-value"}}}
        path = folder / folder_tools.MANIFEST
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def row(self, name="Demo"):
        return next(r for r in folder_tools.scan(config.load_config()) if r["name"] == name)

    def test_folder_discovery_does_not_launch_and_redacts_secrets(self):
        self.manifest()
        with patch("subprocess.Popen", side_effect=AssertionError("Não deve executar ao listar")):
            result = self.app.get_tool_catalog()
        self.assertTrue(result["ok"], result)
        self.assertNotIn("folder-secret-value", json.dumps(result))
        self.assertEqual(len(result["folder_tools"]), 1)
        names = {t["name"] for t in result["tools"]}
        self.assertIn("ferramentas_pesquisar", names)
        self.assertIn("ferramentas_executar", names)

    def test_real_mcp_search_execute_and_disable(self):
        self.manifest()
        sid = self.row()["id"]
        tested = self.app.test_folder_tool(sid)
        self.assertTrue(tested["ok"], tested)
        self.assertEqual(tested["count"], 2)
        empty = self.app._folder_tools.search(config.load_config(), sid)
        self.assertEqual(empty["total"], 2)
        found = self.app._folder_tools.search(config.load_config(), sid, "demo_somar")
        self.assertEqual(found["tools"][0]["name"], "demo_somar")
        self.assertIn("a", found["tools"][0]["inputSchema"]["properties"])
        result = self.app._folder_tools.execute(config.load_config(), sid, "demo_somar", {"a": 20, "b": 22}, lambda *args: self.fail("auto não deve confirmar"))
        self.assertEqual(result["structuredContent"]["soma"], 42)
        process = self.app._folder_tools.manager.entries[sid]["client"].transport.process
        self.assertTrue(self.app.set_folder_tool(sid, False)["ok"])
        self.assertIsNotNone(process.poll())
        with self.assertRaises(ValueError):
            self.app._folder_tools.execute(config.load_config(), sid, "demo_somar", {}, lambda *args: True)
        self.assertEqual(len(folder_tools.tool_definitions(folder_tools.scan(config.load_config()))), 0)
        self.assertTrue((folder_tools.root() / "Demo").exists())

    def test_approval_refusal_and_config_change_prevent_execution(self):
        self.manifest(approval="each")
        sid = self.row()["id"]
        with self.assertRaises(PermissionError):
            self.app._folder_tools.execute(config.load_config(), sid, "demo_echo", {"texto": "hello"}, lambda *args: False)
        def disable(*args):
            self.app.set_folder_tool(sid, False)
            return True
        with self.assertRaises(ValueError):
            self.app._folder_tools.execute(config.load_config(), sid, "demo_echo", {"texto": "hello"}, disable)

    def test_project_tools_only_appear_in_active_project(self):
        self.manifest(name="Global")
        cfg = config.load_config()
        project = self.root / "project"
        project.mkdir()
        cfg.update(projects=[{"id": "p", "name": "Project", "path": str(project)}], active_project_id="p")
        config.save_config(cfg)
        self.manifest(project / "Ferramentas", "ProjectOnly")
        rows = folder_tools.scan(config.load_config())
        self.assertEqual({r["name"] for r in rows}, {"Global", "ProjectOnly"})
        project_row = next(r for r in rows if r["name"] == "ProjectOnly")
        self.assertEqual(project_row["scope"], "project")
        self.assertTrue(self.app.test_folder_tool(project_row["id"])["ok"])
        cfg = config.load_config()
        cfg["active_project_id"] = ""
        config.save_config(cfg)
        self.app.get_folder_tools()
        self.assertEqual([r["name"] for r in folder_tools.scan(config.load_config())], ["Global"])
        self.assertNotIn(project_row["id"], self.app._folder_tools.manager.entries)

    def test_invalid_manifest_is_reported_without_secret_contents(self):
        path = self.manifest()
        path.write_text('{"token":"folder-secret-value",', encoding="utf-8")
        result = self.app.get_folder_tools()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["tools"][0]["error"])
        self.assertNotIn("folder-secret-value", json.dumps(result))
        self.assertFalse(result["tools"][0]["enabled"])

    def test_relative_cwd_resolves_inside_tool_directory(self):
        path = self.manifest()
        (path.parent / "subfolder").mkdir()
        data = json.loads(path.read_text(encoding="utf-8"))
        data["server"]["cwd"] = "subfolder"
        path.write_text(json.dumps(data), encoding="utf-8")
        row = self.row()
        self.assertFalse(row["error"], row)
        self.assertEqual(row["server"]["cwd"], str(path.parent / "subfolder"))

    def test_large_catalog_search_does_not_drop_operations_after_direct_cap(self):
        self.manifest()
        sid = self.row()["id"]
        definitions = [{"name": "operation_" + str(i), "description": "test", "inputSchema": {"type": "object"}} for i in range(350)]
        with patch("mcp_bridge.MCPClient.connect", return_value=definitions):
            found = self.app._folder_tools.search(config.load_config(), sid, "operation_349")
        self.assertEqual(found["tools"][0]["name"], "operation_349")
        self.assertEqual(found["matches"], 1)

    def test_model_receives_folder_catalog_and_executes_real_operation(self):
        self.manifest()
        cfg = config.load_config()
        cfg["providers"] = [{"id": "fake", "kind": "openrouter", "models": [{"id": "text", "type": "chat"}]}]
        cfg["chat"] = {"provider_id": "fake", "model_id": "text"}
        config.save_config(cfg)
        sid = self.row()["id"]
        turns = []
        def adapter(provider, model, messages, tools, params):
            names = {t["function"]["name"] for t in tools}
            self.assertIn("ferramentas_pesquisar", names)
            turns.append(messages[:])
            if len(turns) == 1:
                arguments = {"id": sid, "operacao": "demo_somar", "argumentos": {"a": 20, "b": 22}}
                raw = {"role": "assistant", "content": None, "tool_calls": [{"id": "folder1", "type": "function", "function": {"name": "ferramentas_executar", "arguments": json.dumps(arguments)}}]}
                return {"content": "", "raw_message": raw, "tool_calls": [{"id": "folder1", "name": "ferramentas_executar", "arguments": arguments}]}
            return {"content": "42", "tool_calls": []}
        with patch("providers.get_chat_adapter", return_value=adapter):
            result = self.app.chat("Usa a ferramenta Demo para somar 20 e 22")
        self.assertTrue(result["ok"], result)
        self.assertTrue(any(m["role"] == "tool" and '42' in m.get("content", "") for m in turns[-1]))

    def last_answer(self):
        meta_dir, _workspace = config.resolve_context(config.load_config())
        return api._load_conversation(meta_dir)[-1]

    def fake_model(self):
        cfg = config.load_config()
        cfg["providers"] = [{"id": "fake", "kind": "openrouter", "models": [{"id": "text", "type": "chat"}]}]
        cfg["chat"] = {"provider_id": "fake", "model_id": "text"}
        config.save_config(cfg)

    def test_operations_go_straight_to_the_model_when_the_request_names_the_tool(self):
        """Visto a 30/12/2026: o modelo local perdia-se no caminho listar → pesquisar → executar. Quando o pedido fala da
        ferramenta, as operações dela vão diretamente na lista e correm sem ID nem pesquisa."""
        self.manifest(name="Somador")
        self.fake_model()
        seen = []
        def adapter(provider, model, messages, tools, params):
            seen.append({t["function"]["name"] for t in tools})
            if len(seen) == 1:
                raw = {"role": "assistant", "content": None, "tool_calls": [{"id": "d1", "type": "function", "function": {"name": "demo_somar", "arguments": json.dumps({"a": 20, "b": 22})}}]}
                return {"content": "", "raw_message": raw, "tool_calls": [{"id": "d1", "name": "demo_somar", "arguments": {"a": 20, "b": 22}}]}
            self.assertTrue(any(m["role"] == "tool" and "42" in m.get("content", "") for m in messages), "a operação correu a sério")
            return {"content": "Deu 42.", "tool_calls": []}
        with patch("providers.get_chat_adapter", return_value=adapter):
            result = self.app.chat("usa o somador para somar 20 e 22")
            self.assertTrue(result["ok"], result)
            self.assertIn("demo_somar", seen[0])
            self.assertIn("ferramentas_executar", seen[0], "o caminho antigo continua lá")
            steps = self.last_answer().get("steps") or []
            self.assertTrue(any(s.get("title") == "demo_somar" and s.get("ok") for s in steps))
            self.app.chat("e agora mais uma conta")
            self.assertIn("demo_somar", seen[-1], "já usada nesta conversa: continua à mão")
            self.app.create_conversation("Outra")
            self.app.chat("que horas são?")
            self.assertNotIn("demo_somar", seen[-1], "numa conversa que não fala dela não gasta janela")

    def test_claim_without_any_successful_tool_is_discarded_and_the_model_is_told(self):
        """Visto a 30/12/2026: «Está feita. O pino está assinalado» sem nenhuma ferramenta chamada."""
        self.fake_model()
        calls = []
        def adapter(provider, model, messages, tools, params):
            calls.append(messages[:])
            if len(calls) == 1:
                return {"content": "Está feita. O pino está assinalado na janela.", "tool_calls": []}
            return {"content": "Não consegui assinalar: não tenho essa ferramenta.", "tool_calls": []}
        with patch("providers.get_chat_adapter", return_value=adapter):
            result = self.app.chat("assinala o pino 2")
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(calls), 2, "o modelo foi chamado outra vez")
        self.assertIn("NENHUMA ferramenta foi executada", calls[1][-1]["content"])
        answer = self.last_answer()
        self.assertNotIn("Está feita", answer.get("text", ""), "a afirmação falsa não fica na conversa")
        self.assertIn("Não consegui", answer.get("text", ""))

    def streamed(self, rounds, request):
        """Corre um pedido com um modelo falso que envia cada resposta aos bocados; devolve o texto que chegou ao ecrã e à voz."""
        self.fake_model()
        shown, calls = [], []
        def adapter(provider, model, messages, tools, params):
            calls.append(1)
            text = rounds[min(len(calls), len(rounds)) - 1]
            for i in range(0, len(text), 7):
                params["_on_delta"](text[i:i + 7])
            return {"content": text, "tool_calls": []}
        def screen(js):
            if "appendStream(" in js:
                shown.append(json.loads(js[js.index("appendStream(") + 13:js.rindex(")")]))
        with patch("providers.get_chat_adapter", return_value=adapter), patch.object(self.app, "_stream_js", side_effect=screen):
            self.assertTrue(self.app.chat(request)["ok"])
        return "".join(shown), len(calls)

    def test_discarded_claim_never_reaches_the_screen_or_the_voice(self):
        """A resposta descartada chegava inteira ao ecrã e a voz já a tinha dito. Agora fica retida a partir da frase que
        afirma trabalho feito; o que vem antes («Claro!») passa, e a resposta seguinte passa inteira."""
        shown, calls = self.streamed(["Claro! Está feita. O pino está assinalado na janela.", "Não consegui assinalar: não tenho essa ferramenta."], "assinala o pino 2")
        self.assertEqual(calls, 2)
        self.assertNotIn("Está feita", shown)
        self.assertNotIn("assinalado", shown)
        self.assertIn("Claro!", shown)
        self.assertIn("Não consegui assinalar: não tenho essa ferramenta.", shown)

    def test_ordinary_answer_reaches_the_screen_whole(self):
        text = "Sim, estou a ouvir-te bem. Hoje é quarta-feira e não há nada pendente"
        shown, calls = self.streamed([text], "estás a ouvir-me?")
        self.assertEqual((shown, calls), (text, 1), "sem afirmação de trabalho feito nada se perde, nem a última frase sem ponto final")

    def test_claim_kept_after_two_warnings_is_still_delivered(self):
        """A trava só descarta uma vez por pedido: se o modelo insistir, a resposta fica e tem de aparecer inteira."""
        text = "Está feita. O pino está assinalado."
        shown, calls = self.streamed([text, text], "assinala o pino 2")
        self.assertEqual(calls, 2)
        self.assertEqual(shown, text, "a segunda fica na conversa, por isso mostra-se; a primeira não")

    def test_only_action_claims_without_backing_count(self):
        import unbacked_claims
        for text in ("Está feita. O pino está assinalado.", "Encontrei. Está no conector J4.", "Marquei o L24 a amarelo.", "O ficheiro está gravado."):
            self.assertTrue(unbacked_claims.unbacked(text, []), text)
        for text in ("Sim, estou a ouvir-te bem.", "Não consegui abrir a ferramenta.", "Queres que marque o pino 2?", "Hoje é quarta-feira."):
            self.assertFalse(unbacked_claims.unbacked(text, []), text)
        self.assertTrue(unbacked_claims.unbacked("Está feito.", [dict(kind="checkpoint", title="Checkpoint externo", ok=True), dict(kind="mcp", title="x", ok=False)]), "checkpoints e falhas não provam nada")
        self.assertFalse(unbacked_claims.unbacked("Está feito.", [dict(kind="mcp", title="boardview_mostrar", ok=True)]))

    REFUSAL = "Não tenho acesso a ferramentas de previsão meteorológica — não consigo ver o tempo em tempo real."

    def test_false_refusal_is_discarded_and_the_model_is_sent_to_search(self):
        """Visto a 31/12/2026, em conversa por voz: o modelo local disse que não tinha ferramentas para ver o tempo, com
        pesquisar_web na lista; o utilizador teve de lhe lembrar que já o tinha feito."""
        self.fake_model()
        calls = []
        def adapter(provider, model, messages, tools, params):
            calls.append(messages[:])
            self.assertIn("pesquisar_web", {t["function"]["name"] for t in tools})
            if len(calls) == 1:
                return {"content": self.REFUSAL, "tool_calls": []}
            if len(calls) == 2:
                raw = {"role": "assistant", "content": None, "tool_calls": [{"id": "w1", "type": "function", "function": {"name": "pesquisar_web", "arguments": json.dumps({"consulta": "tempo Porto hoje"})}}]}
                return {"content": "", "raw_message": raw, "tool_calls": [{"id": "w1", "name": "pesquisar_web", "arguments": {"consulta": "tempo Porto hoje"}}]}
            return {"content": "No Porto chove e estão 12 graus.", "tool_calls": []}
        found = [dict(titulo="Tempo no Porto", excerto="chuva fraca, 12 °C", url="https://example.com/porto")]
        with patch("providers.get_chat_adapter", return_value=adapter), patch("web_search.search", return_value=found):
            result = self.app.chat("Como é que vai estar o tempo para hoje, para o Porto em Portugal?")
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(calls), 3)
        self.assertIn("TENS pesquisar_web", calls[1][-1]["content"])
        answer = self.last_answer()
        self.assertNotIn("Não tenho acesso", answer.get("text", ""), "a recusa falsa não fica na conversa")
        self.assertIn("12 graus", answer.get("text", ""))
        self.assertTrue(any(s.get("title") == "pesquisar_web" and s.get("ok") for s in answer.get("steps") or []), answer.get("steps"))

    def test_false_refusal_never_reaches_the_screen_or_the_voice(self):
        shown, calls = self.streamed(["Boa pergunta. " + self.REFUSAL + " Vê no site do IPMA.", "Não consegui pesquisar: a pesquisa falhou."], "como vai estar o tempo no Porto?")
        self.assertEqual(calls, 2, "uma vez por pedido")
        self.assertNotIn("Não tenho acesso", shown)
        self.assertNotIn("IPMA", shown)
        self.assertIn("Não consegui pesquisar: a pesquisa falhou.", shown)

    def test_only_refusals_about_what_the_internet_answers_count(self):
        import unbacked_claims
        web = [dict(function=dict(name="pesquisar_web"))]
        for text in (self.REFUSAL, "Não tenho acesso ao tempo, mas deixo-te o melhor site para isso.", "Não consigo aceder à internet.", "Infelizmente não posso consultar dados atuais.", "Estou sem acesso à internet."):
            self.assertTrue(unbacked_claims.refused(text, [], web), text)
        for text in ("Não consegui assinalar: não tenho essa ferramenta.", "Não tenho ferramentas para assinalar pinos.", "Não consigo ver o ficheiro que referes; qual é o caminho?", "Não tenho a certeza, mas acho que foi em 1905.", "Vou ver o tempo para ti.", "Não tenho acesso à tua conta do banco."):
            self.assertFalse(unbacked_claims.refused(text, [], web), text)
        self.assertFalse(unbacked_claims.refused(self.REFUSAL, [], [dict(function=dict(name="ler_ficheiro"))]), "sem ferramenta de internet, a recusa é verdadeira")
        self.assertFalse(unbacked_claims.refused("Não consigo ver o tempo de amanhã.", [dict(kind="tool", title="pesquisar_web", ok=True)], web), "já pesquisou: pode dizer o que não achou")

    def test_layout_documents_manifest_without_overwriting_user_file(self):
        directory = folder_tools.ensure_layout()
        self.assertIn("ferramenta.json", (directory / "LEIA-ME.md").read_text(encoding="utf-8"))
        (directory / "LEIA-ME.md").write_text("custom", encoding="utf-8")
        folder_tools.ensure_layout()
        self.assertEqual((directory / "LEIA-ME.md").read_text(encoding="utf-8"), "custom")

    def test_public_rea_options_do_not_corrupt_schemas_but_tokens_are_hidden(self):
        schema={"enum":["compact","full","off"],"description":"secret-token-value"}
        clean=redact(schema,{"env":{"REA_MCP_INPUT_SCHEMA_PROFILE":"compact","REA_MCP_OUTPUT_SCHEMA_PROFILE":"off","API_TOKEN":"secret-token-value"}})
        self.assertEqual(clean["enum"],schema["enum"])
        self.assertNotIn("secret-token-value",clean["description"])

    def test_installer_pins_package_and_avoids_global_setup(self):
        folder = folder_tools.ensure_layout() / "REA"
        runtime = folder / "runtime" / ("node-v" + folder_tools.NODE_VERSION + "-win-x64")
        runtime.mkdir(parents=True)
        (runtime / "node.exe").write_bytes(b"fixture")
        package = folder / "package"
        entry = package / "node_modules/rea-agents/scripts/rea.mjs"
        entry.parent.mkdir(parents=True)
        entry.write_text("// fixture", encoding="utf-8")
        lock = {"packages": {"node_modules/rea-agents": {"version": folder_tools.REA_VERSION, "integrity": folder_tools.REA_INTEGRITY}}}
        (package / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
        with patch("folder_tools.subprocess.Popen") as popen:
            popen.return_value.returncode = 0
            self.app._folder_tools.installer._run()
        self.assertEqual(self.app._folder_tools.installer.status()["state"], "ready")
        command = popen.call_args.args[0]
        self.assertIn("rea-agents@" + folder_tools.REA_VERSION, command)
        self.assertIn("--ignore-scripts", command)
        self.assertIn("--omit=optional", command)
        self.assertNotIn("setup", command)
        manifest = json.loads((folder / folder_tools.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(manifest["server"]["env"]["REA_MCP_OUTPUT_SCHEMA_PROFILE"], "off")
        self.assertIn("mcp", manifest["server"]["args"])
        lock["packages"]["node_modules/rea-agents"]["integrity"] = "wrong"
        (package / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
        with patch("folder_tools.subprocess.Popen") as popen:
            popen.return_value.returncode = 0
            self.app._folder_tools.installer._run()
        self.assertEqual(self.app._folder_tools.installer.status()["state"], "error")
        self.assertIn("integridade", self.app._folder_tools.installer.status()["message"])


if __name__ == "__main__":
    unittest.main()
