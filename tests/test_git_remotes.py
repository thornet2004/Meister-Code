"""0.7.48: consultar, puxar e enviar no painel Git — contra repositórios verdadeiros em pastas temporárias, sem rede."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import git_workspace  # noqa: E402


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, encoding="utf-8", errors="replace", check=True).stdout


class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.server = self.home / "servidor.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(self.server)], capture_output=True, check=True)
        self.mine = self.clone("meu")
        self.commit(self.mine, "a.txt", "um", "Primeiro")

    def clone(self, name):
        folder = self.home / name
        subprocess.run(["git", "clone", str(self.server), str(folder)], capture_output=True, check=True)
        for key, value in (("user.name", "Teste"), ("user.email", "teste@example.invalid"), ("commit.gpgsign", "false")):
            git(folder, "config", key, value)
        git(folder, "checkout", "-B", "main")
        return folder

    def commit(self, folder, name, text, message):
        (folder / name).write_text(text, encoding="utf-8")
        git(folder, "add", name)
        git(folder, "commit", "-m", message)

    def do(self, operation, **options):
        return git_workspace.remote_action(git_workspace.remote_plan(self.mine, operation, options), operation)

    def test_first_push_links_the_branch_and_status_counts_what_is_left(self):
        status = git_workspace.status(self.mine)
        self.assertEqual((status["remotes"], status["upstream"], status["ahead"]), ([dict(name="origin", url=str(self.server))], "", 0))
        plan = git_workspace.remote_plan(self.mine, "push", {})
        self.assertEqual((plan["remote"], plan["branch"], plan["summary"]), ("origin", "main", "Enviar o ramo «main» para «origin»"))
        self.assertIn("ainda não existe lá", plan["detail"])
        self.assertIn("Primeiro", plan["detail"])
        self.assertEqual(git(self.server, "branch", "--list"), "", "conferir o envio não envia nada")
        git_workspace.remote_action(plan, "push")
        self.assertIn("Primeiro", git(self.server, "log", "--format=%s", "main"))
        self.assertEqual(git_workspace.status(self.mine)["upstream"], "origin/main", "o primeiro envio liga o ramo ao remoto")
        self.commit(self.mine, "b.txt", "dois", "Segundo")
        self.commit(self.mine, "c.txt", "três", "Terceiro")
        status = git_workspace.status(self.mine)
        self.assertEqual((status["ahead"], status["behind"]), (2, 0))
        detail = git_workspace.remote_plan(self.mine, "push", {})["detail"]
        self.assertIn("Commits a enviar (2):", detail)
        self.assertNotIn("Primeiro", detail, "só aparece o que ainda não está no servidor")
        self.do("push")
        self.assertEqual(git_workspace.status(self.mine)["ahead"], 0)

    def test_fetch_shows_what_is_new_and_pull_only_goes_straight(self):
        self.do("push")
        other = self.clone("outro")
        self.commit(other, "novo.txt", "do outro", "Do outro PC")
        git(other, "push", "origin", "main")
        self.assertEqual(git_workspace.status(self.mine)["behind"], 0, "sem consultar o remoto, este PC ainda não sabe")
        self.do("fetch")
        self.assertEqual(git_workspace.status(self.mine)["behind"], 1)
        self.assertFalse((self.mine / "novo.txt").exists(), "consultar não mexe nos ficheiros")
        self.do("pull")
        self.assertEqual((self.mine / "novo.txt").read_text(encoding="utf-8"), "do outro")
        # caminhos diferentes: o pull recusa em vez de criar um merge, e o push recusa em vez de forçar
        self.commit(other, "novo.txt", "outra vez", "Mais um do outro PC")
        git(other, "push", "origin", "main")
        self.commit(self.mine, "meu.txt", "meu", "Um meu")
        with self.assertRaisesRegex(ValueError, "a app nunca força um envio"):
            self.do("push")
        with self.assertRaisesRegex(ValueError, "só puxa em linha recta"):
            self.do("pull")
        self.assertEqual(git(self.mine, "log", "-1", "--format=%s").strip(), "Um meu", "nada mudou no meu ramo")
        self.assertEqual(git(self.server, "log", "-1", "--format=%s", "main").strip(), "Mais um do outro PC", "nem no servidor")

    def test_refuses_unknown_remotes_no_remotes_and_detached_head(self):
        with self.assertRaisesRegex(ValueError, "Remoto desconhecido: --force"):
            git_workspace.remote_plan(self.mine, "push", dict(remote="--force"))
        with self.assertRaisesRegex(ValueError, "Operação Git desconhecida"):
            git_workspace.remote_action(git_workspace.remote_plan(self.mine, "fetch", {}), "push --force")
        git(self.mine, "checkout", "--detach")
        with self.assertRaisesRegex(ValueError, "HEAD solto"):
            git_workspace.remote_plan(self.mine, "push", {})
        git(self.mine, "checkout", "main")
        git(self.mine, "remote", "remove", "origin")
        with self.assertRaisesRegex(ValueError, "não tem nenhum remoto"):
            git_workspace.remote_plan(self.mine, "pull", {})
        self.assertEqual(git_workspace.status(self.mine)["remotes"], [])

    def test_credentials_in_the_address_are_never_shown(self):
        git(self.mine, "remote", "add", "privado", "https://fulano:ghp_SEGREDO123@example.invalid/x/y.git")
        shown = str(git_workspace.status(self.mine)["remotes"]) + git_workspace.remote_plan(self.mine, "push", dict(remote="privado"))["detail"]
        self.assertIn("https://example.invalid/x/y.git", shown)
        self.assertNotIn("SEGREDO", shown)
        self.assertNotIn("fulano", shown)
        self.assertEqual(git_workspace.clean("fatal: unable to access 'https://u:tok@host/r.git/': erro"), "fatal: unable to access 'https://host/r.git/': erro")
        self.assertEqual(git_workspace.clean("git@github.com:x/y.git"), "git@github.com:x/y.git", "o endereço ssh não tem segredo e fica como está")


class BridgeTests(unittest.TestCase):
    """A ponte: enviar só depois do «sim» no cartão; consultar e puxar não perguntam."""

    def setUp(self):
        import api
        import config
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name).resolve()
        (home / "settings").mkdir()
        self.server = home / "servidor.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(self.server)], capture_output=True, check=True)
        self.repo = home / "repo"
        subprocess.run(["git", "clone", str(self.server), str(self.repo)], capture_output=True, check=True)
        for key, value in (("user.name", "Teste"), ("user.email", "teste@example.invalid"), ("commit.gpgsign", "false")):
            git(self.repo, "config", key, value)
        git(self.repo, "checkout", "-B", "main")
        (self.repo / "a.txt").write_text("um", encoding="utf-8")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-m", "Primeiro")
        self.patches = [patch("config.config_dir", return_value=home / "settings"), patch("config.application_root", return_value=home / "app")]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        cfg = config.default_config()
        cfg["projects"] = [dict(id="p", name="p", path=str(self.repo), created_at="")]
        cfg["active_project_id"] = "p"
        cfg["output_dir"] = str(self.repo)
        config.save_config(cfg)
        self.app = api.Api()
        self.addCleanup(self.app._folder_tools.close)
        self.addCleanup(self.app._mcp.close)
        self.addCleanup(self.app._lsp.close)

    def test_push_needs_the_yes_on_the_card_and_fetch_does_not_ask(self):
        asked = []

        def answer(decision):
            def ask(category, summary, detail):
                asked.append((category, summary, detail))
                return decision
            return ask
        with patch.object(self.app, "_ask_approval", answer("deny")):
            refused = self.app.git_workspace_action("push", dict(remote="origin"))
        self.assertEqual((refused["ok"], refused["error"]), (False, "Envio cancelado: nada saiu deste PC."))
        self.assertEqual(git(self.server, "branch", "--list"), "")
        self.assertEqual(asked[0][0], "publicar")
        self.assertIn("Enviar o ramo «main» para «origin»", asked[0][1])
        self.assertIn("Primeiro", asked[0][2])
        refused = self.app.git_workspace_action("push", {})   # sem janela não há cartão: recusa
        self.assertFalse(refused["ok"])
        self.assertEqual(git(self.server, "branch", "--list"), "")
        with patch.object(self.app, "_ask_approval", answer("allow")):
            done = self.app.git_workspace_action("push", dict(remote="origin"))
        self.assertTrue(done["ok"], done)
        self.assertIn("Primeiro", git(self.server, "log", "--format=%s", "main"))
        before = len(asked)
        with patch.object(self.app, "_ask_approval", answer("deny")):
            self.assertTrue(self.app.git_workspace_action("fetch", {})["ok"])
            self.assertTrue(self.app.git_workspace_action("pull", {})["ok"])
        self.assertEqual(len(asked), before, "consultar e puxar não pedem confirmação")
        state = self.app.get_git_workspace()["git"]
        self.assertEqual((state["upstream"], state["ahead"], state["behind"]), ("origin/main", 0, 0))


if __name__ == "__main__":
    unittest.main()
