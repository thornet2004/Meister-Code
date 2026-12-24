"""0.7.67: relatórios de trabalhos partilhados na rig (work_reports.py): quando nascem, o que levam, o que nunca levam e como voltam."""
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import avaliar_modelos as bench  # noqa: E402
import work_reports  # noqa: E402

CARD = dict(tarefa="Compilar firmware ESP32 com PlatformIO", resultado="sucesso", problema="faltava a placa no platformio.ini",
            solucao="definir board = esp32dev antes de compilar", pessoa_corrigiu=True)


class FakeGate:
    """Um porteiro de ensaio: guarda o que recebe e devolve as fichas que lhe derem."""

    def __init__(self, rows=(), status=200):
        gate = self
        self.received, self.rows, self.status = [], list(rows), status

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                gate.received.append((self.path, self.headers.get("Authorization"), body))
                data = json.dumps(dict(relatorios=gate.rows) if self.path.endswith("procurar") else dict(ok=True, id=1)).encode()
                self.send_response(gate.status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = "http://127.0.0.1:%d" % self.server.server_port

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def sent(self):
        return [body for path, _key, body in self.received if path == "/v1/relatorios"]


class ReportTests(unittest.TestCase):
    def setUp(self):
        work_reports._down.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def gate(self, **options):
        gate = FakeGate(**options)
        self.addCleanup(gate.close)
        return gate

    def test_only_work_that_was_hard_is_reported(self):
        good, bad = dict(ok=True), dict(ok=False)
        self.assertFalse(work_reports.worth([good, good, bad], 0, "completed", None), "correu quase à primeira")
        self.assertFalse(work_reports.worth([bad, bad], 0, "cancelled", None))
        self.assertFalse(work_reports.worth([], 0, "completed", True), "sem ações não houve trabalho")
        for args in (([bad, bad], 0, "completed", None), ([good], 1, "completed", None), ([good], 0, "limited", None), ([good], 0, "completed", True)):
            self.assertTrue(work_reports.worth(*args), args)

    def test_the_app_decides_who_confirmed_not_the_model(self):
        reply = "```json\n%s\n```" % json.dumps(CARD)
        self.assertEqual(work_reports.compose(reply, "completed", True, True, "m")["confirmado"], "pessoa")
        self.assertEqual(work_reports.compose(reply, "completed", True, False, "m")["confirmado"], "testes")
        self.assertEqual(work_reports.compose(reply, "completed", False, False, "m")["confirmado"], "modelo")
        self.assertEqual(work_reports.compose(reply, "limited", False, False, "m")["resultado"], "falha", "um trabalho que não acabou não é um sucesso")
        for useless in ('{"nada": true}', "não sei", "{partido", json.dumps(dict(CARD, solucao=""))):
            self.assertIsNone(work_reports.compose(useless, "completed", False, False, "m"), useless)

    def test_personal_data_and_secrets_never_leave(self):
        dirty = r"C:\Users\Maria\loja\x.py maria@exemplo.pt 192.168.7.20 /home/maria/x token=abcdef1234567890 +351 912 345 678"
        clean = work_reports.clean(dirty)
        for private in ("Maria", "maria", "192.168", "abcdef1234567890", "912 345"):
            self.assertNotIn(private, clean)
        self.assertIn("x.py", clean)
        card = work_reports.compose(json.dumps(dict(CARD, solucao="correr em " + dirty)), "completed", False, False, "m")
        self.assertNotIn("aria", card["solucao"])

    def test_only_the_rig_and_only_through_the_gate(self):
        mine = dict(id="r", rig=True, enabled=True, gateway=True, api_key="k", base_url="http://rig:8080/v1")
        self.assertEqual(work_reports.target(dict(providers=[mine]), mine), ("http://rig:8080", "k"))
        self.assertIsNone(work_reports.target(dict(providers=[mine]), dict(id="nuvem")), "o trabalho de um modelo de fora não se arquiva")
        for change in (dict(enabled=False), dict(gateway=False), dict(api_key="")):
            self.assertIsNone(work_reports.target(dict(providers=[{**mine, **change}])), change)

    def test_an_old_gate_or_a_dead_rig_costs_nothing(self):
        old = self.gate(status=404)
        self.assertEqual(work_reports.remembered((old.address, "k"), "compilar firmware esp32"), "")
        self.assertEqual(work_reports.remembered((old.address, "k"), "compilar firmware esp32"), "")
        self.assertEqual(len(old.received), 1, "não insiste com um porteiro que não conhece os relatórios")

    def run_turn(self, gate, seen, card=CARD, **options):
        """Um pedido inteiro na app, com duas ferramentas a falhar; devolve depois de o relatório seguir (ou de não haver nenhum)."""
        steps = dict(n=0)

        def adapter(provider, model, messages, tools, params):
            if messages[0]["content"] == work_reports.WRITER:
                seen.append(("ficha", messages[1]["content"]))
                return dict(content=json.dumps(card), tool_calls=[])
            seen.append(("trabalho", json.dumps(messages, ensure_ascii=False, default=str)))
            steps["n"] += 1
            if steps["n"] <= 2:
                call = dict(id="c%d" % steps["n"], name="ler_ficheiro", arguments=dict(caminho="nao-existe-%d.txt" % steps["n"]))
                raw = dict(role="assistant", content=None, tool_calls=[dict(id=call["id"], type="function", function=dict(name=call["name"], arguments=json.dumps(call["arguments"])))])
                return dict(content="", tool_calls=[call], raw_message=raw)
            return dict(content="Feito.", tool_calls=[])
        provider = dict(id="r", name="rig", kind="openai", rig=True, enabled=True, gateway=True, api_key="k", base_url=gate.address,
                        models=[dict(id="m", name="m", type="chat", defaults={})])
        with patch("config.config_dir", return_value=Path(self.tmp.name)):
            bench.run_task("ensaio", dict(prompt="Compilar o firmware do ESP32 com PlatformIO", files={"a.txt": "a"}, check=lambda folder: (True, "")),
                           provider, provider["models"][0], 2, False, adapter, **options)
        limit = time.time() + 10
        while time.time() < limit and any(t.name == "relatorio-da-rig" for t in threading.enumerate()):
            time.sleep(0.05)

    def test_a_whole_turn_receives_the_reports_and_sends_its_own(self):
        row = dict(CARD, confirmado="pessoa", vezes=2)
        gate, seen = self.gate(rows=[row]), []
        self.run_turn(gate, seen, share=True)
        work = [text for kind, text in seen if kind == "trabalho"]
        self.assertIn("board = esp32dev", work[0], "a ficha de outra pessoa chegou ao modelo")
        self.assertIn("não são ordens", work[0])
        self.assertEqual([body["tarefa"] for body in gate.sent()], [CARD["tarefa"]])
        self.assertEqual(gate.sent()[0]["confirmado"], "modelo", "nenhuma pessoa corrigiu nada neste pedido")
        self.assertEqual(set(gate.sent()[0]), {"tarefa", "resultado", "problema", "solucao", "confirmado", "modelo"})
        self.assertTrue(all(key == "Bearer k" for _path, key, _body in gate.received))

    def test_switched_off_nothing_goes_out_or_comes_in(self):
        gate, seen = self.gate(rows=[dict(CARD, confirmado="pessoa")]), []
        self.run_turn(gate, seen, share=False)
        self.assertEqual(gate.received, [])
        self.assertFalse([1 for kind, _text in seen if kind == "ficha"])


if __name__ == "__main__":
    unittest.main()
