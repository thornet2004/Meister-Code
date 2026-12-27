"""0.7.78: ferramenta consultar_base (knowledge.py): quando aparece, o que envia, o que devolve e o que faz sem a rig."""
import os
import sys
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import knowledge  # noqa: E402
import tool_catalog  # noqa: E402
import work_reports  # noqa: E402
from agent_runtime import READ_TOOLS  # noqa: E402

WHERE = ("http://rig:8080", "k")
AREAS = [dict(id="codigo", nome="Código", descricao="linguagens"), dict(id="geral", nome="Conhecimento geral", descricao="história")]
ROW = dict(titulo="json.dumps()", texto="Serialize obj.", fonte="Python", versao="3.15", endereco="https://devdocs.io/x", area="codigo")


class Knowledge(unittest.TestCase):
    def setUp(self):
        knowledge._seen.clear()
        self.addCleanup(knowledge._seen.clear)
        for name, value in (("target", lambda cfg, provider=None: WHERE), ("ask", mock.Mock(return_value=dict(areas=AREAS, excertos=[ROW])))):
            patch = mock.patch.object(work_reports, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_offered_only_when_the_rig_has_it_and_asked_once(self):
        self.assertFalse(knowledge.available({}, connect=False), "sem perguntar não se promete")
        self.assertTrue(knowledge.available({}))
        self.assertTrue(knowledge.available({}, connect=False))
        knowledge.available({})
        self.assertEqual(work_reports.ask.call_count, 1)
        knowledge._seen.clear()
        work_reports.ask.return_value = None
        self.assertFalse(knowledge.available({}))
        with mock.patch.object(work_reports, "target", lambda cfg, provider=None: None):
            self.assertFalse(knowledge.available({}))

    def test_answer_carries_source_and_query_is_cleaned(self):
        answer = knowledge.consult({}, "python  json.dumps ana@exemplo.pt", "codigo")
        for piece in ("não ordens", "json.dumps()", "Python, versão de 3.15", "https://devdocs.io/x", "Serialize obj."):
            self.assertIn(piece, answer)
        sent = work_reports.ask.call_args.args[3]
        self.assertEqual(sent, dict(procurar="python json.dumps [email]", area="codigo"))

    def test_nothing_found_bad_input_and_silent_rig(self):
        knowledge.available({})
        work_reports.ask.return_value = dict(excertos=[])
        self.assertIn("não inventes", knowledge.consult({}, "zzzz"))
        for bad in (("", ""), ("json", "cozinha")):
            with self.assertRaises(ValueError):
                knowledge.consult({}, *bad)
        work_reports.ask.return_value = None
        with self.assertRaisesRegex(ValueError, "não respondeu"):
            knowledge.consult({}, "json")

    def test_long_or_broken_rows_do_not_flood(self):
        rows = [dict(ROW, texto="x" * 9000)] * 9 + [None, 3]
        self.assertLess(len(knowledge.render("q", rows)), 5 * 2100)
        self.assertIn("Nada sobre", knowledge.render("q", "lixo"))

    def test_catalog_and_read_only_agents(self):
        spec = tool_catalog.KNOWLEDGE_TOOLS[knowledge.TOOL]["function"]
        self.assertNotIn("enum", spec["parameters"]["properties"]["area"])
        knowledge.available({})
        live = knowledge.definition({})["function"]
        self.assertEqual(live["parameters"]["properties"]["area"]["enum"], ["codigo", "geral"], "as áreas são as que a rig tem")
        self.assertIn("Conhecimento geral: história", live["description"])
        self.assertNotIn("Conhecimento geral: história", spec["description"], "o catálogo não se altera")
        self.assertIn(knowledge.TOOL, READ_TOOLS)

    def test_small_windows_get_it_when_the_request_is_about_docs(self):
        tools = list(tool_catalog.KNOWLEDGE_TOOLS.values())
        self.assertTrue(tool_catalog.slim_tools(tools, "que parâmetro tem o json.dumps em python?")[0])
        self.assertFalse(tool_catalog.slim_tools(tools, "muda a cor do botão")[0])

    def test_the_tool_runs_inside_a_conversation(self):
        from test_capacitar import run, scripted, texts
        seen = []
        with mock.patch.object(knowledge, "available", lambda *a, **k: True):
            row = run("Vê a documentação do json", {"a.py": "x=1\n"}, scripted([("consultar_base", dict(procurar="python json.dumps")), ("consultar_base", dict(procurar=""))], seen))
        self.assertTrue(row["passou"], row)
        self.assertIn("consultar_base", seen[0]["tools"])
        answers = texts(seen[-1]["messages"], "tool")
        self.assertIn("Serialize obj.", answers[0])
        self.assertIn("Erro em consultar_base", answers[1])

    def test_without_the_rig_the_model_never_hears_of_it(self):
        from test_capacitar import run, scripted
        seen = []
        with mock.patch.object(knowledge, "available", lambda *a, **k: False):
            run("Vê a documentação do json", {"a.py": "x=1\n"}, scripted([], seen))
        self.assertNotIn("consultar_base", seen[0]["tools"])


if __name__ == "__main__":
    unittest.main()
