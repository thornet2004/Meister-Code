"""0.7.93: verificação de rede (`rede_verificar`) — só redes privadas, só leitura, sempre com confirmação."""
import http.server
import json
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import network_check  # noqa: E402
import tool_catalog  # noqa: E402


class Greeter:
    """Um serviço que se apresenta ao ligar, como o SSH."""
    def __init__(self, hello):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.hello = hello
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                conn.sendall(self.hello)
            except OSError:
                pass
            conn.close()

    def close(self):
        self.sock.close()


def web(models_status):
    """Um servidor web local; `/v1/models` responde com o estado dado."""
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "ensaio/1"
        sys_version = ""

        def do_GET(self):
            if self.path == "/v1/models":
                body = json.dumps(dict(data=[dict(id="modelo")])).encode() if models_status == 200 else b"{}"
                self.send_response(models_status)
            elif self.path == "/":
                body = b"<html><title>Painel de ensaio</title></html>"
                self.send_response(200)
            else:
                body = b""
                self.send_response(404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class LimitTests(unittest.TestCase):
    def test_only_private_addresses_are_accepted(self):
        for target in ("8.8.8.8", "1.2.3.4/30", "10.0.0.0/16", "192.168.0.0/23", "", "   ", "a b", "http://192.168.1.1", "::1"):
            with self.assertRaises(network_check.NetworkCheckError, msg=target):
                network_check.targets(target)
        self.assertEqual(network_check.targets("192.168.1.50")[0], ["192.168.1.50"])
        self.assertEqual(network_check.targets("127.0.0.1")[0], ["127.0.0.1"])
        hosts, label = network_check.targets("192.168.1.0/24")
        self.assertEqual((len(hosts), hosts[0], hosts[-1]), (254, "192.168.1.1", "192.168.1.254"))
        self.assertIn("254 endereços", label)

    def test_a_name_that_resolves_to_a_public_address_is_refused(self):
        with patch("socket.gethostbyname", return_value="93.184.216.34"):
            with self.assertRaises(network_check.NetworkCheckError) as raised:
                network_check.targets("exemplo.com")
        self.assertIn("público", str(raised.exception))
        with patch("socket.gethostbyname", return_value="192.168.1.50"):
            self.assertEqual(network_check.targets("servidor")[0], ["192.168.1.50"])

    def test_the_local_network_is_the_one_this_pc_is_on(self):
        with patch("network_check.local_address", return_value="192.168.7.33"):
            hosts, label = network_check.targets("rede")
        self.assertEqual((hosts[0], len(hosts)), ("192.168.7.1", 254))
        with patch("network_check.local_address", return_value="127.0.0.1"):
            with self.assertRaises(network_check.NetworkCheckError):
                network_check.targets("rede")

    def test_ports_are_bounded(self):
        self.assertEqual(network_check.ports(None, single=True), list(network_check.COMMON))
        self.assertEqual(network_check.ports("comuns", single=False), list(network_check.COMMON))
        self.assertEqual(network_check.ports("443, 22 8000-8002", single=True), [22, 443, 8000, 8001, 8002])
        self.assertLessEqual(len(network_check.COMMON), network_check.MAX_PORTS_NET, "as portas comuns cabem numa verificação de rede inteira")
        for bad, single in (("0", True), ("70000", True), ("abc", True), ("90-80", True), ("1-65535", True), ("1-100", False)):
            with self.assertRaises(network_check.NetworkCheckError, msg=bad):
                network_check.ports(bad, single)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.ssh = Greeter(b"SSH-2.0-OpenSSH_ensaio\r\n")
        self.open_models = web(200)
        self.closed_models = web(401)
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        self.free = closed.getsockname()[1]
        closed.close()

    def tearDown(self):
        self.ssh.close()
        for server in (self.open_models, self.closed_models):
            server.shutdown()
            server.server_close()

    def test_open_ports_are_found_and_described(self):
        a, b = self.open_models.server_address[1], self.closed_models.server_address[1]
        with patch.object(network_check, "SPEAKS_FIRST", {self.ssh.port}):
            result = network_check.scan("127.0.0.1", "%d,%d,%d,%d" % (self.ssh.port, a, b, self.free))
        found = {item["port"]: item for item in result["found"]["127.0.0.1"]}
        self.assertEqual(set(found), {self.ssh.port, a, b}, "a porta fechada não aparece")
        self.assertEqual(found[self.ssh.port]["info"], "SSH-2.0-OpenSSH_ensaio")
        self.assertIn("página «Painel de ensaio»", found[a]["info"])
        self.assertIn("servidor «ensaio/1»", found[a]["info"])
        self.assertTrue(any("SEM chave" in note for note in found[a]["notes"]), found[a])
        self.assertIn("a lista de modelos pede chave", found[b]["info"])
        self.assertEqual(found[b]["notes"], [])
        text = network_check.report(result)
        self.assertIn("3 porta(s) aberta(s); 1 ponto(s) de atenção.", text)
        self.assertIn("ATENÇÃO: a lista de modelos (/v1/models) responde SEM chave", text)
        self.assertIn("Isto não prova que uma máquina está segura.", text)

    def test_nothing_open_is_said_plainly_and_a_stopped_check_says_it_is_incomplete(self):
        self.assertIn("Nenhuma porta aberta encontrada.", network_check.check("127.0.0.1", str(self.free)))
        text = network_check.check("127.0.0.1", "%d,%d" % (self.ssh.port, self.free), cancel=lambda: True)
        self.assertIn("INCOMPLETA: só foram vistas 0 de 2 ligações", text)

    def test_known_risky_services_carry_a_note(self):
        with patch.object(network_check, "PORTS", {self.ssh.port: ("Telnet", "sem cifra: tudo passa em claro")}), patch.object(network_check, "SPEAKS_FIRST", {self.ssh.port}):
            text = network_check.check("127.0.0.1", str(self.ssh.port))
        self.assertIn("Telnet: SSH-2.0-OpenSSH_ensaio", text)
        self.assertIn("ATENÇÃO: sem cifra", text)


class AgentTests(unittest.TestCase):
    def test_it_is_offered_for_network_requests_and_not_to_read_only_agents(self):
        from agent_runtime import CHILD_TOOLS, READ_TOOLS
        self.assertNotIn("rede_verificar", READ_TOOLS | CHILD_TOOLS, "liga-se a outras máquinas: fica na conversa principal, com confirmação")
        tools = list(tool_catalog.CODING_TOOLS.values())
        names = lambda text: {t["function"]["name"] for t in tool_catalog.slim_tools(tools, text)[0]}  # noqa: E731
        self.assertIn("rede_verificar", names("vê que portas estão abertas na rig"))
        self.assertIn("rede_verificar", names("verifica a segurança da minha rede"))
        self.assertNotIn("rede_verificar", names("muda a cor do botão"))

    def test_every_check_asks_first_and_a_refusal_checks_nothing(self):
        import api
        from test_capacitar import run, scripted, texts
        asked, seen = [], []

        def decide(self, category, summary, detail):
            asked.append((category, summary, detail))
            return "deny" if len(asked) == 1 else "allow"
        calls = [("rede_verificar", dict(alvo="192.168.1.50")), ("rede_verificar", dict(alvo="192.168.1.50", portas="22")), ("rede_verificar", dict(alvo="8.8.8.8"))]
        with patch.object(api.Api, "_ask_approval", decide), patch("network_check.check", return_value="Verificação de ensaio: 1 porta aberta.") as check:
            row = run("Vê que portas estão abertas na rig", {"a.txt": "x\n"}, scripted(calls, seen))
        self.assertTrue(row["passou"], row)
        answers = texts(seen[-1]["messages"], "tool")
        self.assertIn("o utilizador recusou", answers[0])
        self.assertEqual(answers[1], "Verificação de ensaio: 1 porta aberta.")
        self.assertIn("endereço público", answers[2])
        self.assertEqual(check.call_count, 1, "a recusada e a do endereço público não verificaram nada")
        self.assertEqual(len(asked), 2, "mesmo em modo automático, cada verificação pede confirmação; a do endereço público nem chega a pedir")
        self.assertEqual(asked[0][0], "network")
        self.assertIn("Alvo: 192.168.1.50", asked[0][2])
        self.assertIn("não tenta palavras-passe", asked[0][2])


if __name__ == "__main__":
    unittest.main()
