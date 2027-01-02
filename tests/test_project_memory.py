"""0.7.102: memória do projeto (diário escrito pela app, notas de factos) e plano exigido antes do segundo ficheiro."""
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import avaliar_modelos as bench  # noqa: E402
import project_memory  # noqa: E402
import work_proof  # noqa: E402
from test_capacitar import PROVIDER, scripted  # noqa: E402


def write(name, text="x = 1\n"):
    return "escrever_ficheiro", dict(caminho=name, conteudo=text)


def plan(*rows):
    return "tarefas_definir", dict(tarefas=[dict(texto=text, estado=state) for text, state in rows])


class NoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_notes_are_one_fact_per_file_with_an_index_kept_by_the_app(self):
        first = project_memory.save(self.root, "Como publicar", "Passos para publicar a app", "Corre build.ps1 e depois envia a pasta dist.")
        self.assertEqual((first["nota"], first["ficheiro"], first["nova"], first["notas"]), ("como-publicar", "memory/como-publicar.md", True, 1))
        project_memory.save(self.root, "Base de dados", "Porque é SQLite", "O utilizador não quer instalar servidores.")
        again = project_memory.save(self.root, "como publicar", "Passos para publicar a app (novo)", "Agora é build.py.")
        self.assertEqual((again["nova"], again["notas"]), (False, 2), "o mesmo nome substitui em vez de duplicar")
        note = (self.root / "memory" / "como-publicar.md").read_text(encoding="utf-8")
        self.assertTrue(note.startswith("---\nname: como-publicar\ndescription: Passos para publicar a app (novo)\n---\n"))
        self.assertIn("Agora é build.py.", note)
        self.assertNotIn("build.ps1", note)
        index = project_memory.index(self.root)
        self.assertEqual(index.count("\n"), 1)
        self.assertIn("- [como publicar](como-publicar.md) — Passos para publicar a app (novo)", index)
        self.assertIn("(base-de-dados.md) — Porque é SQLite", index)
        self.assertIn("memory/MEMORY.md", project_memory.block(self.root))

    def test_an_empty_text_forgets_the_note(self):
        project_memory.save(self.root, "Fica", "fica cá", "Este facto continua a valer.")
        project_memory.save(self.root, "Sai", "vai sair", "Este facto deixou de valer.")
        self.assertEqual(project_memory.save(self.root, "sai", "", ""), dict(nota="sai", apagada=True))
        self.assertFalse((self.root / "memory" / "sai.md").exists())
        self.assertEqual(project_memory.index(self.root), "- [Fica](fica.md) — fica cá")
        self.assertEqual(project_memory.save(self.root, "nunca existiu", "", "")["apagada"], False)

    def test_secrets_and_bad_notes_are_refused(self):
        for name, description, text, word in (("", "d", "texto", "nome"), ("!!!", "d", "texto", "nome"), ("diario", "d", "texto", "nome"), ("x", "", "texto", "descricao"),
                                              ("x", "d", "a" * (project_memory.NOTE_LIMIT + 1), "máximo"), ("chave", "d", "a chave é sk-abcdefghijklmnopqrstuvwxyz0123", "Segredos"),
                                              ("servidor", "d", "password = hunter2hunter2", "Segredos")):
            with self.assertRaises(ValueError) as caught:
                project_memory.save(self.root, name, description, text)
            self.assertIn(word, str(caught.exception))
        self.assertFalse((self.root / "memory").exists(), "uma nota recusada não deixa nada no disco")
        self.assertEqual(project_memory.block(self.root), "")

    def test_the_index_written_by_hand_is_respected(self):
        (self.root / "memory").mkdir()
        (self.root / "memory" / "MEMORY.md").write_text("# Notas\n\ntexto solto\n- [Antiga](antiga.md) — escrita à mão\n", encoding="utf-8")
        project_memory.save(self.root, "Nova", "da app", "Um facto novo.")
        self.assertEqual(project_memory.index(self.root).splitlines(), ["- [Antiga](antiga.md) — escrita à mão", "- [Nova](nova.md) — da app"])


class DiaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_an_entry_says_what_the_app_saw(self):
        steps = [dict(kind="tool", title="escrever_ficheiro", ok=True), dict(kind="tool", title="executar_comando", ok=False), dict(kind="thinking", title="a pensar")]
        proof = dict(results={"soma": dict(estado="passou", como=""), "página": dict(estado="falhou", como="erro"), "cor": dict(estado="pessoa", como="")})
        tasks = [dict(text="escrever", state="done"), dict(text="testar no telemóvel", state="open")]
        changed = [str(self.root / "src" / "conta.py"), str(self.root / "memory" / "nota.md"), str(self.root.parent / "fora.py")]
        text = project_memory.entry(self.root, "Faz a conta\ncom a chave sk-abcdefghijklmnopqrstuvwxyz0123", "validation_failed", steps, changed, proof, tasks,
                                    "Feito.\n\n**Conferido pela app:**\n- ✅ tudo", datetime(2027, 1, 2, 9, 5))
        self.assertEqual(text.splitlines(), [
            "## 02/01/2027 09:05 — por validar",
            "- Pedido: Faz a conta com a chave " + project_memory.REDACTED,
            "- Ficheiros alterados: src/conta.py",
            "- Plano: 1 de 2 tarefas concluídas; por fazer: testar no telemóvel",
            "- Passos: 2 (1 falharam)",
            "- Conferido pela app: 1 passaram, 1 falharam, 1 só a pessoa confirma",
            "- Resposta: Feito.",
        ])
        self.assertIn("- Conferido pela app: não", project_memory.entry(self.root, "x", "completed", [], changed))

    def test_the_diary_keeps_the_newest_first_and_forgets_the_oldest(self):
        for n in range(project_memory.MAX_ENTRIES + 3):
            self.assertTrue(project_memory.log(self.root, "pedido %d" % n, "completed", [], when=datetime(2027, 1, 1, 0, 0)))
        text = (self.root / "memory" / "diario.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(project_memory.DIARY_HEAD))
        self.assertEqual(text.count("\n## "), project_memory.MAX_ENTRIES)
        self.assertNotIn("Pedido: pedido 2\n", text)
        recent = project_memory.recent(self.root)
        self.assertEqual(recent.count("## "), project_memory.RECENT)
        self.assertTrue(recent.startswith("## 01/01/2027 00:00 — concluído\n- Pedido: pedido %d" % (project_memory.MAX_ENTRIES + 2)))
        self.assertIn("memory/diario.md", project_memory.block(self.root))

    def test_a_disk_failure_never_breaks_the_request(self):
        (self.root / "memory").write_text("isto é um ficheiro, não uma pasta", encoding="utf-8")
        self.assertFalse(project_memory.log(self.root, "pedido", "completed", []))


class TurnTests(unittest.TestCase):
    def turn(self, calls, files=None, last="Feito.", **options):
        self.seen, self.kept = [], {}

        def look(folder):
            self.kept.update({p.relative_to(folder).as_posix(): p.read_bytes().decode("utf-8", "replace") for p in Path(folder).rglob("*") if p.is_file()})
            return True, ""
        return bench.run_task("ensaio", dict(prompt="faz os dois módulos", files=files or {}, check=look), PROVIDER, PROVIDER["models"][0], 2, False,
                              scripted(calls, self.seen, last), **options)

    def results(self):
        return [m["content"] for m in self.seen[-1]["messages"] if m.get("role") == "tool"]

    def test_the_second_file_waits_for_the_plan(self):
        row = self.turn([write("a.py"), write("b.py"), plan(("escrever a", "concluida"), ("escrever b", "em_curso")), write("b.py")])
        self.assertEqual(row["estado"], "completed", row)
        answers = self.results()
        self.assertNotIn("Ação recusada", answers[0])
        self.assertTrue(answers[1].startswith("Ação recusada pela app"), answers[1])
        self.assertNotIn("Ação recusada", answers[3])
        self.assertEqual(sorted(name for name in self.kept if name.endswith(".py")), ["a.py", "b.py"])
        diary = self.kept["memory/diario.md"]
        self.assertIn("- Pedido: faz os dois módulos", diary)
        self.assertIn("- Ficheiros alterados: a.py, b.py", diary)
        self.assertIn("- Plano: 1 de 2 tarefas concluídas; por fazer: escrever b", diary)

    def test_one_file_or_a_plan_made_first_passes_untouched(self):
        self.turn([write("a.py"), write("a.py", "x = 2\n")])
        self.assertFalse(any("Ação recusada" in text for text in self.results()), "o mesmo ficheiro duas vezes não pede plano")
        self.turn([plan(("tudo", "em_curso")), write("a.py"), write("b.py")])
        self.assertFalse(any("Ação recusada" in text for text in self.results()))
        self.turn([write("a.py"), write("progresso.md", "# estado\n"), ("nota_guardar", dict(nome="porquê", descricao="decisão", texto="Ficou assim a pedido."))])
        self.assertFalse(any("Ação recusada" in text for text in self.results()), "o cérebro do projeto não conta como segundo ficheiro")
        self.assertIn("memory/porque.md", self.kept)

    def test_a_patch_over_two_files_and_a_model_that_never_plans(self):
        row = self.turn([write("a.py"), write("b.py"), write("b.py"), write("b.py")])
        answers = self.results()
        self.assertEqual([text.startswith("Ação recusada pela app") for text in answers], [False, True, True, False], "à terceira a app deixa passar, para o pedido não encravar")
        self.assertEqual(row["falhados"], 1, "e fica dito nos passos que seguiu sem plano")
        self.turn([write("a.py"), write("b.py")], plan=False)
        self.assertFalse(any("Ação recusada" in text for text in self.results()), "desligado nas definições, não exige nada")

    def test_the_model_gets_the_index_and_the_last_entries_and_can_save_a_note(self):
        files = {"memory/MEMORY.md": "- [Publicar](publicar.md) — como se publica\n",
                 "memory/diario.md": project_memory.DIARY_HEAD + "## 01/01/2027 10:00 — concluído\n- Pedido: montar o esqueleto\n"}
        self.turn([("nota_guardar", dict(nome="Testes", descricao="como correr os testes", texto="python -m unittest"))], files=files)
        first = json.dumps(self.seen[0]["messages"], ensure_ascii=False)
        self.assertIn("MEMÓRIA DO PROJETO", first)
        self.assertIn("(publicar.md) — como se publica", first)
        self.assertIn("Pedido: montar o esqueleto", first)
        self.assertIn(project_memory.TOOL, self.seen[0]["tools"])
        self.assertEqual(json.loads(self.results()[0])["ficheiro"], "memory/testes.md")
        self.assertIn("(testes.md) — como correr os testes", self.kept["memory/MEMORY.md"])
        self.assertEqual(self.kept["memory/diario.md"].count("## "), 1, "guardar uma nota não é trabalho que vá para o diário")

    def test_work_nobody_checked_is_said_to_be_unchecked(self):
        row = self.turn([write("a.py")], prove=True)
        self.assertIn("Não conferido", row["resposta"])
        self.assertIn("- Conferido pela app: não", self.kept["memory/diario.md"])
        row = self.turn([(work_proof.TOOL, dict(pontos=[dict(texto="existe", tipo="ficheiro", caminho="a.py", espera="x = 1")])), write("a.py")], prove=True)
        self.assertNotIn("Não conferido", row["resposta"])
        self.assertIn("- Conferido pela app: 1 passaram", self.kept["memory/diario.md"])


if __name__ == "__main__":
    unittest.main()
