"""0.7.73: a app regista sozinha os trabalhos que o modelo não conseguiu acabar (failure_log.py) e manda a ficha para a rig."""
import json
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import failure_log  # noqa: E402
import work_reports  # noqa: E402
from test_work_reports import CARD, FakeGate  # noqa: E402

class Rig(FakeGate):
    """Porteiro de ensaio que também guarda falhas. `log_status`: o que responde em /v1/falhas."""

    def __init__(self):
        super().__init__()
        self.failures, self.log_status = [], 200
        rig, handler = self, self.server.RequestHandlerClass
        reports = handler.do_POST

        def answer(request, data):
            raw = json.dumps(data).encode()
            request.send_response(rig.log_status)
            request.send_header("Content-Length", str(len(raw)))
            request.end_headers()
            request.wfile.write(raw)

        def post(request):
            if request.path != failure_log.ROUTE:
                return reports(request)
            row = json.loads(request.rfile.read(int(request.headers["Content-Length"])))
            if rig.log_status == 200 and row["ref"] not in [old["ref"] for old in rig.failures]:
                rig.failures.append(row)
            answer(request, dict(ok=True))

        def delete(request):
            if rig.log_status == 200:
                rig.failures.clear()
            answer(request, dict(ok=True))
        handler.do_POST, handler.do_DELETE = post, delete
        handler.do_GET = lambda request: answer(request, dict(falhas=rig.failures))


FAILED = dict(CARD, resultado="falha", solucao="")


def call(name, number=1, **arguments):
    raw = dict(role="assistant", content=None, tool_calls=[dict(id="c%d" % number, type="function", function=dict(name=name, arguments=json.dumps(arguments)))])
    return dict(content="", tool_calls=[dict(id="c%d" % number, name=name, arguments=arguments)], raw_message=raw)


class ReasonTests(unittest.TestCase):
    def test_what_counts_as_a_failure(self):
        for args in (("limited",), ("validation_failed",), ("error",), ("completed", "O modelo terminou sem escrever uma resposta final."),
                     ("completed", "", 2), ("cancelled", "", 0, True)):
            self.assertTrue(failure_log.reason(*args), args)
        for args in (("completed",), ("cancelled",), ("needs_resolution", "À espera da pessoa.")):
            self.assertEqual(failure_log.reason(*args), "", args)


class TurnTests(unittest.TestCase):
    def setUp(self):
        import api
        import config
        work_reports._down.clear()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        (home / "settings").mkdir()
        for item in (patch("config.config_dir", return_value=home / "settings"), patch("config.application_root", return_value=home / "app")):
            item.start()
            self.addCleanup(item.stop)
        self.gate = Rig()
        self.addCleanup(self.gate.close)
        cfg = config.default_config()
        cfg["providers"] = [dict(id="r", name="rig", kind="openai", rig=True, enabled=True, gateway=True, api_key="k", base_url=self.gate.address,
                                 models=[dict(id="m", name="m", type="chat", defaults={})]),
                            dict(id="nuvem", name="nuvem", kind="openai", api_key="x", models=[dict(id="n", name="n", type="chat", defaults={})])]
        cfg["chat"] = dict(provider_id="r", model_id="m")
        cfg["preferences"].update(execution_limits=dict(tool_calls=2), limits_no_ceiling=True)
        config.save_config(cfg)
        self.config, self.app = config, api.Api()
        for part in (self.app._lsp, self.app._mcp, self.app._folder_tools):
            self.addCleanup(part.close)

    def chat(self, work, text="Montar o jogo para maria@exemplo.pt", card=FAILED):
        rounds = []

        def adapter(provider, model, messages, tools, params):
            rounds.append(1)
            if len(rounds) > 30:   # um ensaio mal feito não pode ficar preso para sempre
                raise AssertionError("rondas a mais")
            if messages[0]["content"] == work_reports.WRITER:
                return dict(content=card if isinstance(card, str) else json.dumps(card), tool_calls=[])
            return work(model, messages, tools)
        with patch("providers.get_chat_adapter", return_value=adapter), patch.object(self.app, "_approve", return_value=True):
            result = self.app.chat(text)
            limit = time.time() + 10
            while time.time() < limit and any(t.name in ("relatorio-da-rig", "falhas-para-a-rig") for t in threading.enumerate()):
                time.sleep(0.02)
        return result

    @staticmethod
    def queue():
        """O que ainda está neste PC."""
        if not failure_log.path().exists():
            return []
        with closing(failure_log._open(failure_log.path())) as base:
            return [dict(row) for row in base.execute("SELECT * FROM falhas ORDER BY id")]

    @staticmethod
    def stuck(model, messages, tools):
        return call("listar_pasta", len(messages), caminho=".") if tools else dict(content="Fiquei a meio.", tool_calls=[])

    def test_a_job_that_hits_the_limit_ends_up_in_the_rig_and_not_here(self):
        self.chat(self.stuck)
        row, = self.gate.failures
        self.assertEqual((row["estado"], row["modelo"]), ("limited", "m"))
        self.assertIn("Montar o jogo", row["tarefa"])
        self.assertIn("ESTADO: não terminou (limited)", row["resumo"])
        self.assertNotIn("maria@", json.dumps(row))
        self.assertEqual(self.queue(), [], "entregue à rig, sai do PC")
        self.assertEqual([body["resultado"] for body in self.gate.sent()], ["falha"])

    def test_what_the_rig_did_not_take_waits_here_and_goes_later(self):
        self.gate.log_status = 503
        self.chat(self.stuck)
        self.assertEqual((len(self.queue()), self.gate.failures), (1, []))
        self.assertEqual(len(self.gate.sent()), 1, "um porteiro sem registo de falhas não cala os relatórios")
        shown = self.app.get_failures()
        self.assertEqual(([row["na_rig"] for row in shown["failures"]], shown["rig"]), ([False], False))
        self.gate.log_status = 200
        work_reports._down.clear()
        self.chat(lambda *_: dict(content="Olá!", tool_calls=[]), text="olá")
        self.assertEqual((self.queue(), len(self.gate.failures)), ([], 1))
        self.assertEqual([row["na_rig"] for row in self.app.get_failures()["failures"]], [True])

    def test_the_failure_is_in_the_rig_even_if_the_model_cannot_write_the_card(self):
        self.chat(self.stuck, card="não sei escrever isto")
        self.assertEqual((len(self.gate.failures), self.gate.sent()), (1, []))
        self.assertEqual([row["envio"] for row in self.queue()], [failure_log.PENDING], "a ficha ainda vai ser tentada")
        self.assertEqual(len(self.app.get_failures()["failures"]), 1, "não aparece duas vezes")
        self.chat(lambda *_: dict(content="Olá!", tool_calls=[]), text="olá")
        self.assertEqual((len(self.gate.sent()), len(self.gate.failures), self.queue()), (1, 1, []))

    def test_after_three_attempts_the_card_is_dropped(self):
        self.chat(self.stuck, card="nada")
        for _ in range(3):
            self.chat(lambda *_: dict(content="Olá!", tool_calls=[]), text="olá", card="nada")
        self.assertEqual((self.queue(), self.gate.sent(), len(self.gate.failures)), ([], [], 1))

    def test_an_error_in_the_middle_of_the_work_is_kept_but_gives_no_card(self):
        def work(model, messages, tools):
            if any(m.get("role") == "tool" for m in messages):
                raise RuntimeError("ligação perdida")
            return call("listar_pasta", caminho=".")
        self.assertFalse(self.chat(work)["ok"])
        row, = self.gate.failures
        self.assertEqual(row["estado"], "error")
        self.assertIn("ligação perdida", row["motivo"])
        self.assertEqual(self.gate.sent(), [])

    def test_an_error_before_any_work_is_not_the_models_failure(self):
        def work(*_):
            raise RuntimeError("rig desligada")
        self.chat(work)
        self.assertEqual((self.queue(), self.gate.failures), ([], []))

    def test_giving_up_with_its_own_tasks_open_counts_even_if_it_says_done(self):
        def work(model, messages, tools):
            if any(m.get("role") == "tool" for m in messages):
                return dict(content="Feito.", tool_calls=[])
            return call("tarefas_definir", tarefas=[dict(texto="criar o ecrã", estado="pendente")])
        self.chat(work)
        self.assertEqual([row["estado"] for row in self.gate.failures], ["unfinished"])

    def test_the_rig_model_that_hands_over_failed_even_if_the_other_one_solves_it(self):
        import help_model
        self.app.set_model("help", "nuvem", "n")
        self.app.set_preference("help_mode", "takeover")

        def work(model, messages, tools):
            return call(help_model.HELP_TOOL, problema="não sei") if model["id"] == "m" else dict(content="Resolvido.", tool_calls=[])
        self.chat(work)
        self.assertEqual([(row["estado"], row["modelo"]) for row in self.gate.failures], [("handed_over", "m")])
        self.assertEqual([body["modelo"] for body in self.gate.sent()], ["m"])

    def test_with_sharing_off_nothing_leaves(self):
        cfg = self.config.load_config()
        cfg["preferences"]["agent"]["share_reports"] = False
        self.config.save_config(cfg)
        self.chat(self.stuck)
        self.assertEqual([row["na_rig"] for row in self.app.get_failures()["failures"]], [False])
        self.assertEqual((self.gate.received, self.gate.failures), ([], []))

    def test_clearing_deletes_in_the_rig_too_or_deletes_nothing(self):
        self.chat(self.stuck)
        self.gate.log_status = 503
        self.assertFalse(self.app.clear_failures()["ok"])
        self.assertEqual(len(self.gate.failures), 1)
        self.gate.log_status = 200
        work_reports._down.clear()
        self.assertEqual(self.app.clear_failures()["failures"], [])
        self.assertEqual(self.gate.failures, [])


if __name__ == "__main__":
    unittest.main()
