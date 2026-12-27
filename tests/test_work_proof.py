"""0.7.76: a app confere o que o modelo declarou, e um «está feito» falso não passa."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import page_check  # noqa: E402
import work_proof  # noqa: E402
from test_capacitar import run, scripted  # noqa: E402

BAD = "def soma(a, b):\n    return a - b\n\n\nprint('total', soma(2, 3))\n"
GOOD = BAD.replace("a - b", "a + b")


def write(text, name="conta.py"):
    return "escrever_ficheiro", dict(caminho=name, conteudo=text)


def declare(*points):
    return work_proof.TOOL, dict(pontos=list(points))


SUM = dict(texto="2 + 3 dá 5", tipo="comando", comando="python conta.py", espera="total 5")


class PointTests(unittest.TestCase):
    def test_bad_points_are_refused_with_a_reason(self):
        for rows, word in (([], "lista"), ([dict(texto="x", tipo="magia")], "tipo"), ([dict(texto="x", tipo="comando")], "comando"), ([dict(texto="x", tipo="comando", comando="echo feito")], "não prova"),
                           ([dict(texto="x", tipo="comando", comando="exit 0")], "não prova"), ([SUM, SUM], "repetido"), ([dict(texto="x", tipo="pagina", caminho="a.html", passos=[dict(acao="voar")])], "acao"),
                           ([dict(texto="x", tipo="pagina", caminho="a.html", passos=[dict(acao="clicar")])], "alvo"), ([SUM] * 13, "1 a 12")):
            with self.assertRaises(ValueError) as caught:
                work_proof.normalize(rows)
            self.assertIn(word, str(caught.exception))
        self.assertEqual(work_proof.normalize([dict(texto="x", tipo="comando", comando="echo 1 | python a.py")])[0]["codigo"], 0)

    def test_matching_forgives_accents_and_spaces_but_not_content(self):
        self.assertTrue(work_proof.matches("não  existe", "O ficheiro x n\ufffdo existe."))
        self.assertTrue(work_proof.matches("Não existe", "nao existe"))
        self.assertTrue(work_proof.matches("Total 5", "TOTAL   5"))
        self.assertFalse(work_proof.matches("total 5", "total 6"))
        self.assertFalse(work_proof.matches("ção→", "qualquer coisa"))

    def test_files_and_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.txt").write_text("olá mundo", encoding="utf-8")
            Path(folder, "vazio.txt").touch()

            def resolve(path):
                if ".." in path:
                    raise ValueError("Fora da pasta do projeto (não permitido): " + path)
                return Path(folder, path)
            proof = work_proof.declare(None, work_proof.normalize([dict(texto=t, tipo="ficheiro", caminho=c, espera=e) for t, c, e in
                                                                 (("tem", "a.txt", "mundo"), ("não tem", "a.txt", "lua"), ("vazio", "vazio.txt", ""), ("falta", "b.txt", ""), ("fora", "../x", ""))] + [dict(texto="bonito", tipo="pessoa")]))
            self.assertFalse(work_proof.verify(proof, None, resolve))
            self.assertEqual(work_proof.failed(proof), ["não tem", "vazio", "falta", "fora"])
            text = work_proof.report(proof)
            self.assertIn("✅ tem", text)
            self.assertIn("👤 bonito — só tu podes confirmar", text)

    def test_a_denied_command_is_not_a_pass_nor_a_failure(self):
        proof = work_proof.declare(None, work_proof.normalize([SUM]))
        self.assertTrue(work_proof.verify(proof, lambda *a: dict(state="denied"), None))
        self.assertIn("não conferido", work_proof.report(proof))

    def test_dropping_a_failed_point_is_shown(self):
        proof = work_proof.declare(None, work_proof.normalize([SUM]))
        work_proof.verify(proof, lambda *a: dict(state="completed", returncode=0, output="total -1"), None)
        other = work_proof.normalize([dict(texto="existe", tipo="comando", comando="python conta.py")])
        proof = work_proof.declare(proof, other)
        work_proof.verify(proof, lambda *a: dict(state="completed", returncode=0, output=""), None)
        self.assertIn("2 + 3 dá 5 — falhou e o modelo tirou-o", work_proof.report(proof))
        self.assertEqual(work_proof.declare(proof, work_proof.normalize([SUM]))["dropped"], [])

    def test_the_model_cannot_write_the_app_block(self):
        fake = "Feito.\n\n" + work_proof.LEAD + "\n- ✅ tudo — perfeito\n- ✅ mais\n\nAdeus."
        self.assertEqual(work_proof.strip(fake).split(), ["Feito.", "Adeus."])
        self.assertEqual(work_proof.strip("Feito."), "Feito.")


class TurnTests(unittest.TestCase):
    def turn(self, calls, prove=True, **options):
        self.seen = []
        return run("faz conta.py", options.pop("files", {}), scripted(calls, self.seen), prove=prove, **options)

    def said(self):
        return json.dumps(self.seen[-1]["messages"], ensure_ascii=False)

    def test_a_true_claim_passes(self):
        row = self.turn([declare(SUM), write(GOOD)])
        self.assertEqual((row["estado"], row["tipos"].get("validation")), ("completed", 2))
        self.assertIn("✅ 2 + 3 dá 5", row["resposta"])

    def test_exit_codes_and_accents_survive_powershell(self):
        code = "import sys\nif len(sys.argv) > 1:\n    print('Não existe: média à parte')\n    sys.exit(2)\nprint('total 5')\n"
        row = self.turn([declare(SUM, dict(texto="recusa", tipo="comando", comando="python conta.py x", codigo=2, espera="Não existe: média"),
                                 dict(texto="cmdlet", tipo="comando", comando="Get-Content conta.py | Select-String total", espera="total"),
                                 dict(texto="encadeado", tipo="comando", comando="python conta.py x; python conta.py", espera="total 5")), write(code)])
        self.assertEqual(row["estado"], "completed", row["resposta"])
        row = self.turn([declare(dict(texto="cmdlet que falha", tipo="comando", comando="Get-Content nada.txt")), write(code)])
        self.assertEqual(row["estado"], "validation_failed")

    def test_the_proof_never_keeps_what_it_did_to_the_persons_files(self):
        kept = {}

        def look(folder):
            kept.update({p.name: p.read_bytes() for p in Path(folder).iterdir() if p.is_file()})
            return True, ""
        import avaliar_modelos as bench
        from test_capacitar import PROVIDER
        wreck = dict(texto="lê outros dados", tipo="comando", comando="Set-Content notas.csv 'x'; Remove-Item sub/b.txt; Set-Content ensaio.csv '1'; python conta.py", espera="total 5")
        for text, state in ((GOOD, "completed"), (BAD, "validation_failed")):
            kept.clear()
            row = bench.run_task("e", dict(prompt="faz", files={"notas.csv": "Ana;16\n", "sub/b.txt": "b"}, check=lambda folder: (Path(folder, "sub/b.txt").exists() and look(folder)[0], "")),
                                 PROVIDER, PROVIDER["models"][0], 2, False, scripted([declare(wreck), write(text)], []), prove=True)
            self.assertEqual((row["estado"], row["passou"]), (state, True), row)
            self.assertEqual(kept["notas.csv"].split(), [b"Ana;16"])
            self.assertIn("ensaio.csv", kept)
            self.assertIn("a app repôs o que lá estava", row["resposta"])

    def test_a_false_claim_goes_back_and_is_fixed(self):
        state = dict(n=0)

        def adapter(provider, model, messages, tools, params):   # só corrige depois de a app lhe dizer que falhou
            state["n"] += 1
            told = any("isto não passou" in str(m.get("content")) for m in messages)
            fixed = any("a + b" in json.dumps(m, ensure_ascii=False) for m in messages)
            call = declare(SUM) if state["n"] == 1 else write(BAD) if state["n"] == 2 else write(GOOD) if told and not fixed else None
            if call is None:
                return dict(content="Está feito e testado.", tool_calls=[])
            return dict(content="", tool_calls=[dict(id="c%d" % state["n"], name=call[0], arguments=call[1])],
                        raw_message=dict(role="assistant", content=None, tool_calls=[dict(id="c%d" % state["n"], type="function", function=dict(name=call[0], arguments=json.dumps(call[1])))]))
        row = run("faz conta.py", {}, adapter, prove=True)
        self.assertEqual(row["estado"], "completed")
        self.assertIn("✅ 2 + 3 dá 5", row["resposta"])
        self.assertEqual(row["falhados"], 1)

    def test_a_stubborn_false_claim_is_not_a_success(self):
        row = self.turn([declare(SUM), write(BAD)])
        self.assertEqual(row["estado"], "validation_failed")
        self.assertIn("❌ 2 + 3 dá 5", row["resposta"])
        self.assertIn("total -1", row["resposta"])

    def test_it_is_asked_for_once_and_never_blocks(self):
        row = self.turn([write(GOOD)])
        self.assertEqual(row["estado"], "completed")
        self.assertIn("declara com prova_definir", self.said())
        self.assertEqual(self.said().count("Ias dar o trabalho por feito"), 1)

    def test_switched_off_it_does_not_exist(self):
        self.turn([write(GOOD)], prove=False)
        self.assertNotIn(work_proof.TOOL, self.seen[0]["tools"])
        self.assertNotIn("prova_definir", self.said())

    def test_reading_only_costs_nothing(self):
        self.turn([("listar_pasta", dict(caminho="."))], files={"a.py": GOOD})
        self.assertNotIn("Ias dar", self.said())
        self.assertEqual(len(self.seen), 2)


@unittest.skipUnless(page_check.browser_path(), "sem Edge nem Chrome")
class PageTests(unittest.TestCase):
    PAGE = ("<!doctype html><meta charset=utf-8><input id=t><button id=a>Juntar</button><button id=m onclick='nada()'>Mau</button><ul id=l></ul><script>"
            "const s=()=>JSON.parse(localStorage.l||'[]'),d=()=>l.innerHTML=s().map(x=>'<li>'+x).join('');a.onclick=()=>{%sd()};d()</script>")
    STEPS = [dict(acao="escrever", alvo="#t", valor="pão"), dict(acao="clicar", alvo="Juntar"), dict(acao="recarregar")]

    def test_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "boa.html").write_text(self.PAGE % "localStorage.l=JSON.stringify([...s(),t.value]);", encoding="utf-8")
            Path(folder, "esquece.html").write_text(self.PAGE % "l.innerHTML='<li>'+t.value;return;", encoding="utf-8")
            found = {}

            def one(key, *args, **options):
                try:
                    found[key] = page_check.check(*args, folder, **options)
                except page_check.PageError as exc:
                    found[key] = "ERRO " + str(exc)
            jobs = [threading.Thread(target=one, args=("boa", "boa.html"), kwargs=dict(steps=self.STEPS, expect="pão")),
                    threading.Thread(target=one, args=("esquece", "esquece.html"), kwargs=dict(steps=self.STEPS, expect="pão")),
                    threading.Thread(target=one, args=("mau", "boa.html"), kwargs=dict(steps=[dict(acao="clicar", alvo="#m")]))]
            for job in jobs:
                job.start()
            for job in jobs:
                job.join()
            self.assertIn("aparece «pão»", found["boa"])
            self.assertIn("ERRO não aparece «pão»", found["esquece"])
            self.assertIn("nada is not defined", found["mau"])

    def test_only_local_pages(self):
        for target in ("https://example.com", "file:///C:/x.html", "../x.html", "http://192.168.1.1/"):
            with self.assertRaises(ValueError):
                page_check.address(target, "C:/projecto")


if __name__ == "__main__":
    unittest.main()
