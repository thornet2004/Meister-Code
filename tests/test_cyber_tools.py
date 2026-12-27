"""0.7.77: consulta local ao MITRE D3FEND e especialidade de cibersegurança."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cyber_tools  # noqa: E402
import tool_catalog  # noqa: E402


class DataTests(unittest.TestCase):
    def test_every_link_points_to_a_defence_that_exists(self):
        data = cyber_tools.load()
        self.assertEqual((data["versao"], len(data["defesas"])), ("1.6.0", 271))
        self.assertGreater(len(data["ataques"]), 850)
        self.assertGreater(len(data["fraquezas"]), 900)
        for code, item in data["ataques"].items():
            self.assertRegex(code, r"^T\d{4}(\.\d{3})?$")
            for defence, _rank, why in item["x"]:
                self.assertIn(defence, data["defesas"])
                self.assertEqual(why.count("; "), 1, why)
        self.assertEqual({len(v) for v in data["sha256"].values()}, {64})
        self.assertNotIn("(Citation:", json.dumps(data))

    def test_every_record_can_be_written_and_stays_short(self):
        data = cyber_tools.load()
        for group in ("ataques", "defesas", "fraquezas"):
            for code in data[group]:
                self.assertLess(len(cyber_tools.record(code)), 5000, code)

    def test_the_licence_goes_with_the_data(self):
        text = (ROOT / "third-party-licenses" / "MITRE-D3FEND.md").read_text(encoding="utf-8")
        for part in ("© 2026 The MITRE Corporation", "D3FEND", "ATT&CK", "CWE", "royalty-free license"):
            self.assertIn(part, text)
        self.assertIn("ciber/d3fend.json.gz", (ROOT / "Studio de Media.spec").read_text(encoding="utf-8"), "sem isto a app instalada não tem os dados")


class ConsultTests(unittest.TestCase):
    def test_portuguese_words_reach_the_right_code_first(self):
        for text, code in (("injeção SQL", "CWE-89"), ("SQL injection", "CWE-89"), ("injeção de comandos", "CWE-78"), ("XSS", "CWE-79"), ("força bruta", "CWE-307"),
                           ("travessia de pastas", "CWE-22"), ("desserialização insegura", "CWE-502"), ("palavra-passe no código", "CWE-259")):
            answer = cyber_tools.consult(text)
            self.assertEqual(answer.splitlines()[1].split()[1], code, (text, answer[:300]))
        self.assertIn("T1486", cyber_tools.consult("ransomware"))
        self.assertIn("D3-MFA", cyber_tools.consult("autenticação de dois fatores"))

    def test_an_attack_brings_its_defences_even_when_they_come_from_family(self):
        parent = cyber_tools.consult("T1110")
        self.assertIn("vêm de subtécnicas", parent)
        self.assertIn("D3-MFA Multi-factor Authentication", parent)
        self.assertIn("vêm de T1059", cyber_tools.consult("t1059.001"))
        self.assertIn("a correção é no código", cyber_tools.consult("CWE-89"))
        lonely = next(c for c in cyber_tools.load()["ataques"] if not cyber_tools.links(c)[0])
        self.assertIn("não liga este ataque a nenhuma defesa", cyber_tools.consult(lonely))

    def test_what_does_not_exist_is_said(self):
        self.assertIn("T9999 não existe", cyber_tools.consult("T9999 e CWE-79"))
        self.assertIn("Não inventes códigos", cyber_tools.consult("zzz qqq"))
        self.assertEqual(cyber_tools.unknown_codes("D3-MFA, D3-XPTO, T1110.001, CWE-99999 e t1190"), ["CWE-99999", "D3-XPTO"])
        self.assertIn("ficaram por ver", cyber_tools.consult("CWE-1 CWE-20 CWE-22 CWE-77 CWE-78 CWE-79 CWE-89"))
        for bad in ("", "   ", None):
            with self.assertRaises(ValueError):
                cyber_tools.consult(bad)


class AgentTests(unittest.TestCase):
    def test_the_specialist_can_consult_and_only_read(self):
        from agent_runtime import BUILD_PROFILES, CHILD_TOOLS, TASK_PROFILES
        self.assertIn("ciber_consultar", CHILD_TOOLS)
        self.assertEqual(TASK_PROFILES["seguranca"][0], "Cibersegurança")
        self.assertIn("ciber_consultar", TASK_PROFILES["seguranca"][1])
        self.assertNotIn("seguranca", BUILD_PROFILES)
        for name in ("web/index.html", "web/agent-workspace.js"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("Cibersegurança", text)
            self.assertNotIn("Rever segurança", text)

    def test_small_windows_only_get_it_when_the_request_is_about_security(self):
        tools = list(tool_catalog.CODING_TOOLS.values())
        names = lambda text: {t["function"]["name"] for t in tool_catalog.slim_tools(tools, text)[0]}  # noqa: E731
        self.assertIn("ciber_consultar", names("vê se a minha app tem vulnerabilidades"))
        self.assertIn("ciber_consultar", names("quero proteger o servidor contra um ataque"))
        self.assertNotIn("ciber_consultar", names("muda a cor do botão"))

    def test_the_tool_runs_inside_a_conversation(self):
        from test_capacitar import run, scripted, texts
        seen = []
        before = hashlib.sha256((ROOT / "ciber" / "d3fend.json.gz").read_bytes()).hexdigest()
        row = run("Vê a segurança do login", {"app.py": "x=1\n"}, scripted([("ciber_consultar", dict(procurar="T1110")), ("ciber_consultar", dict(procurar=""))], seen))
        self.assertTrue(row["passou"], row)
        self.assertIn("ciber_consultar", seen[0]["tools"])
        answers = texts(seen[-1]["messages"], "tool")
        self.assertIn("D3-MFA", answers[0])
        self.assertIn("Erro em ciber_consultar", answers[1])
        self.assertEqual(before, hashlib.sha256((ROOT / "ciber" / "d3fend.json.gz").read_bytes()).hexdigest())

    def test_the_skill_is_found_and_keeps_to_defence(self):
        import project_guidance
        with tempfile.TemporaryDirectory() as folder:
            found = {s["name"]: s for s in project_guidance.skills(folder)}
        self.assertIn("ciberseguranca", found)
        self.assertIn("('Skills', 'Skills')", (ROOT / "Studio de Media.spec").read_text(encoding="utf-8"))
        text = (ROOT / "Skills" / "ciberseguranca" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Trabalho de DEFESA", text)


    def test_the_installed_app_also_has_its_skills(self):
        """Até à 0.7.76 a app instalada não tinha nenhuma: a pasta Skills não ia no executável."""
        import project_guidance
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as data:
            own = Path(data, "Skills", "rever-codigo")
            own.mkdir(parents=True)
            (own / "SKILL.md").write_text("---\nname: rever-codigo\ndescription: A minha.\n---\nTexto meu.", encoding="utf-8")
            with patch("config.application_root", return_value=Path(data)):
                self.assertEqual([s["name"] for s in project_guidance.skills(folder)], ["rever-codigo"])
                with patch.object(sys, "frozen", True, create=True), patch.object(sys, "_MEIPASS", str(ROOT), create=True):
                    found = {s["name"]: s for s in project_guidance.skills(folder)}
                    self.assertEqual(len(found), len(project_guidance.skills(folder)))
                    self.assertEqual((found["rever-codigo"]["description"], found["ciberseguranca"]["scope"]), ("A minha.", "global"))
                    self.assertIn("Trabalho de DEFESA", project_guidance.load_skill(folder, found["ciberseguranca"]["id"])["text"])
                    self.assertIn("Texto meu", project_guidance.load_skill(folder, found["rever-codigo"]["id"])["text"])


if __name__ == "__main__":
    unittest.main()
