"""0.7.66: na revisão final o modelo é avisado dos ficheiros que os seus comandos alteraram por tabela (dados de teste no ficheiro do utilizador)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from coding_tools import Checkpoints  # noqa: E402
from workspace_snapshot import WorkspaceSnapshot, side_effect_notice  # noqa: E402


class SideEffectTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.meta, self.root = self.home / "meta", self.home / "projecto"
        self.root.mkdir()
        (self.root / "tarefas.json").write_text('[{"id": 1}]', encoding="utf-8")
        (self.root / "tarefas.py").write_text("print(1)\n", encoding="utf-8")
        (self.root / "foto.bin").write_bytes(b"\x00\x01\x02" * 50)

    def command(self, change):
        """Um comando do modelo, visto pelo snapshot: devolve os efeitos como a app os guarda."""
        snapshot = WorkspaceSnapshot(self.meta, self.root, "executar_comando")
        key = snapshot.begin()
        change()
        snapshot.finish(key)
        return {f["path"]: (key, f["before"]) for f in Checkpoints(self.meta).load(key)["files"] if f.get("before")}

    def test_data_changed_by_a_test_run_is_reported_with_the_original(self):
        def run():
            (self.root / "tarefas.json").write_text('[{"id": 1}, {"id": 2, "texto": "task alta"}]', encoding="utf-8")
            (self.root / "novo.txt").write_text("criado agora", encoding="utf-8")   # ficheiro novo: não é dado do utilizador
        text, names = side_effect_notice(self.meta, self.root, self.command(run))
        self.assertEqual(names, ["tarefas.json"])
        self.assertIn("tarefas.json", text)
        self.assertIn('[{"id": 1}]', text)
        self.assertIn("repõe o conteúdo original", text)

    def test_nothing_is_said_when_restored_edited_on_purpose_or_untouched(self):
        self.assertEqual(side_effect_notice(self.meta, self.root, {}), ("", []))
        effects = self.command(lambda: (self.root / "tarefas.json").write_text("[]", encoding="utf-8"))
        self.assertEqual(side_effect_notice(self.meta, self.root, effects, {str(self.root / "tarefas.json")}), ("", []), "o modelo editou-o de propósito")
        (self.root / "tarefas.json").write_text('[{"id": 1}]', encoding="utf-8")
        self.assertEqual(side_effect_notice(self.meta, self.root, effects), ("", []), "já voltou ao original")

    def test_binary_and_deleted_files_are_named_without_content(self):
        def run():
            (self.root / "foto.bin").write_bytes(b"\xff" * 10)
            (self.root / "tarefas.py").unlink()
        text, names = side_effect_notice(self.meta, self.root, self.command(run))
        self.assertEqual(names, ["foto.bin", "tarefas.py"])
        self.assertIn("tarefas.py (apagado)", text)
        self.assertIn("Conteúdo original de tarefas.py", text)
        self.assertNotIn("Conteúdo original de foto.bin", text)


if __name__ == "__main__":
    unittest.main()
