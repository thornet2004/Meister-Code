"""``gerar_modelo_3d``: a peça pedida à rig chega ao projecto inteira, sem apagar outra e com os avisos."""
import base64
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import model3d
import task_recovery
import tool_catalog
from api import Api

STL = b"peca".ljust(80) + (1).to_bytes(4, "little") + bytes(50)
PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)
INFO = dict(mm=[60.04, 41.5, 100.0], cm3=88.2, triangulos=300000, segundos=71, fechada=True, oca=True)


class FakeRig:
    """Porteiro de ensaio: responde «em curso» umas vezes e depois entrega a peça."""

    def __init__(self, waits=2, post=202, final=200, stl=STL, message="cheia"):
        rig, self.received, self.waits = self, [], waits

        class Handler(BaseHTTPRequestHandler):
            def answer(self, status, body):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                rig.received.append((self.path, self.headers.get("Authorization"), body))
                if self.path == "/peca" and post == 202:
                    good = "cube(" in body["scad"]
                    return self.answer(200, dict(ok=good, id="abcdefgh1234" if good else "", relatorio="COMPILOU. Tamanho: 10 mm" if good else "NÃO COMPILOU. line 1"))
                self.answer(post, dict(id="abcdefgh1234") if post == 202 else dict(error=dict(message=message)))

            def do_GET(self):
                if self.path.endswith("/stl"):
                    return self.answer(200, stl)
                if self.path.endswith("/vista"):
                    return self.answer(200, PNG)
                if rig.waits:
                    rig.waits -= 1
                    return self.answer(202, dict(estado="forma"))
                self.answer(final, dict(estado="pronta", info=INFO) if final == 200 else dict(error=dict(message=message)))

            def log_message(self, *args):
                pass
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.where = ("http://127.0.0.1:%d" % self.server.server_port, "chave-secreta")

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Model3dTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "projecto"
        self.folder.mkdir()
        self.meta = Path(tmp.name) / "meta"
        self.meta.mkdir()
        fast = patch.object(model3d, "EVERY", 0)
        fast.start()
        self.addCleanup(fast.stop)

    def rig(self, **options):
        rig = FakeRig(**options)
        self.addCleanup(rig.close)
        return rig

    def run_tool(self, rig, args, approve=True, on=True):
        me = SimpleNamespace(_approve=lambda *a: approve, _cancel_chat=threading.Event())
        generated, steps = [], []
        with patch("work_reports.target", return_value=rig.where if rig else None):
            text = Api._generate_model3d(me, {}, args, generated, steps, dict(on=on, scope="project"), self.meta, self.folder)
        return text, generated, steps

    def test_a_description_becomes_an_stl_in_the_project_with_a_preview_and_warnings(self):
        rig = self.rig()
        (self.folder / "mocho.stl").write_bytes(b"a peca de ontem")
        text, generated, steps = self.run_tool(rig, dict(descricao="an owl", altura_mm=80, nome="mocho.stl"))
        result = json.loads(text)
        self.assertEqual(rig.received, [("/modelo3d", "Bearer chave-secreta", dict(altura=80.0, descricao="an owl"))])
        self.assertEqual(Path(result["ficheiro"]).name, "mocho-2.stl")
        self.assertEqual((self.folder / "mocho-2.stl").read_bytes(), STL)
        self.assertEqual((self.folder / "mocho.stl").read_bytes(), b"a peca de ontem", "nunca se escreve por cima")
        self.assertEqual(result["medidas_mm"], [60.0, 41.5, 100.0])
        self.assertIn("OCA", result["avisos"][0])
        self.assertEqual((len(generated), generated[0]["media"], generated[0]["mcp_preview"]), (1, "image", True))
        self.assertTrue(steps[0]["ok"])
        self.assertNotIn("chave-secreta", text + json.dumps(steps))

    def test_an_image_of_the_project_is_sent_and_one_outside_is_not(self):
        rig = self.rig(waits=0)
        (self.folder / "gato.png").write_bytes(PNG)
        text, _generated, _steps = self.run_tool(rig, dict(imagem="gato.png"))
        self.assertEqual(Path(json.loads(text)["ficheiro"]).name, "gato.stl")
        self.assertEqual(rig.received[0][2], dict(altura=100.0, imagem=base64.b64encode(PNG).decode()))
        (self.folder.parent / "fora.png").write_bytes(PNG)
        self.assertIn("fora da pasta", self.run_tool(rig, dict(imagem="../fora.png"))[0])
        self.assertEqual(len(rig.received), 1)

    def test_refusals_and_failures_leave_no_file_behind(self):
        cut = self.rig(waits=0, stl=STL[:-10])
        cases = [(self.rig(), dict(descricao="x"), dict(approve=False), "recusado"),
                 (self.rig(), dict(descricao="x"), dict(on=False), "agente"),
                 (self.rig(), {}, {}, "Falta"),
                 (self.rig(), dict(descricao="x", altura_mm=9000), {}, "500 mm"),
                 (self.rig(), dict(descricao="x", altura_mm="nan"), {}, "500 mm"),
                 (None, dict(descricao="x"), {}, "não está ligada"),
                 (self.rig(post=404), dict(descricao="x"), {}, "porteiro"),
                 (self.rig(post=429), dict(descricao="x"), {}, "cheia"),
                 (self.rig(final=500, message="faltou memória"), dict(descricao="x"), {}, "faltou memória"),
                 (cut, dict(descricao="x"), {}, "inteiro")]
        for rig, args, options, expected in cases:
            text, generated, steps = self.run_tool(rig, args, **options)
            self.assertTrue(text.startswith("Erro em gerar_modelo_3d"), text)
            self.assertIn(expected, text)
            self.assertFalse(generated or steps[0]["ok"])
        self.assertEqual(list(self.folder.iterdir()), [])

    def build(self, rig, args, approve=True, on=True):
        me = SimpleNamespace(_approve=lambda *a: approve)
        generated, steps = [], []
        with patch("work_reports.target", return_value=rig.where if rig else None):
            text = Api._build_scad(me, {}, args, generated, steps, dict(on=on, scope="project"), self.meta, self.folder)
        return text, generated, steps

    def test_a_scad_file_is_built_beside_it_and_rebuilt_over_itself_only(self):
        rig, source = self.rig(), self.folder / "suporte.scad"
        source.write_text("cube(10);", encoding="utf-8")
        text, generated, steps = self.build(rig, dict(ficheiro="suporte.scad", medidas_mm=[10, 10, 10], furos=2))
        result = json.loads(text)
        self.assertEqual(rig.received, [("/peca", "Bearer chave-secreta", dict(scad="cube(10);", medidas=[10.0, 10.0, 10.0], furos=2))])
        built = self.folder / "suporte.stl"
        self.assertEqual((result["ok"], result["ficheiro"]), (True, str(built.resolve())))
        self.assertEqual(built.read_bytes()[80:], STL[80:])
        self.assertIn("COMPILOU", result["relatorio"])
        self.assertTrue(generated[0]["mcp_preview"] and steps[0]["ok"])
        self.build(rig, dict(ficheiro="suporte.scad"))
        self.assertEqual([p.name for p in self.folder.glob("*.stl")], ["suporte.stl"], "a versão corrigida substitui a anterior")
        built.write_bytes(b"solid feito por outra pessoa")
        text = self.build(rig, dict(ficheiro="suporte.scad"))[0]
        self.assertEqual(Path(json.loads(text)["ficheiro"]).name, "suporte-peca.stl")
        self.assertEqual(built.read_bytes(), b"solid feito por outra pessoa")

    def test_a_scad_that_does_not_compile_or_cannot_be_sent_leaves_no_stl(self):
        (self.folder / "ma.scad").write_text("cubo(", encoding="utf-8")
        (self.folder / "boa.scad").write_text("cube(1);", encoding="utf-8")
        (self.folder.parent / "fora.scad").write_text("cube(1);", encoding="utf-8")
        text, generated, steps = self.build(self.rig(), dict(ficheiro="ma.scad"))
        self.assertEqual((json.loads(text)["ok"], generated, steps[0]["ok"]), (False, [], False))
        cases = [(self.rig(), "../fora.scad", {}, {}, "fora da pasta"), (self.rig(), "nada.scad", {}, {}, "Não encontrei"), (self.rig(post=404), "boa.scad", {}, {}, "OpenSCAD"),
                 (self.rig(post=503), "boa.scad", {}, {}, "cheia"), (self.rig(stl=STL[:-9]), "boa.scad", {}, {}, "inteiro"), (None, "boa.scad", {}, {}, "não está ligada"),
                 (self.rig(), "boa.scad", dict(medidas_mm=[1, 2]), {}, "três números"), (self.rig(), "boa.scad", dict(medidas_mm=["a", 1, 1]), {}, "três números"), (self.rig(), "boa.scad", dict(furos="dois"), {}, "inteiro"),
                 (self.rig(), "boa.scad", {}, dict(approve=False), "recusada"), (self.rig(), "boa.scad", {}, dict(on=False), "agente")]
        for rig, name, extra, options, expected in cases:
            text = self.build(rig, dict(ficheiro=name, **extra), **options)[0]
            self.assertTrue(text.startswith("Erro em peca_openscad"), text)
            self.assertIn(expected, text)
        self.assertEqual(list(self.folder.glob("*.stl")), [])

    def test_stop_button_ends_the_wait(self):
        with self.assertRaisesRegex(model3d.Model3dError, "Parado"):
            model3d.generate(self.rig(waits=999).where, "x", cancelled=lambda: True)

    def test_names_are_always_plain_files(self):
        for given, expected in (("../../x/dragão azul.STL", "dragão-azul"), ("", "peca"), ("***", "peca"), ("con", "peca-con"), (r"C:\a\b.stl", "b")):
            self.assertEqual(model3d.file_name(given), expected)

    def test_only_offered_when_the_rig_can_do_it_and_the_request_is_about_it(self):
        with patch("work_reports.target", return_value=None):
            self.assertNotIn("gerar_modelo_3d", self.offered())
        with patch("work_reports.target", return_value=("http://x", "k")):
            self.assertLessEqual({"gerar_modelo_3d", "peca_openscad"}, self.offered())
            self.assertNotIn("gerar_modelo_3d", self.offered(on=False))
            self.assertNotIn("gerar_modelo_3d", self.offered(readonly=True))
        tools = list(tool_catalog.MODEL3D_TOOLS.values())
        self.assertEqual(tool_catalog.slim_tools(tools, "corrige o erro no jogo")[0], [])
        for text in ("faz um dragão em 3D", "quero um STL", "algo para imprimir na impressora", "um suporte de 40 mm com furos para parafusos"):
            self.assertEqual(tool_catalog.slim_tools(tools, text)[0], tools, text)
        self.assertEqual(tool_catalog.slim_tools(tools, "e agora maior", {"gerar_modelo_3d"})[0], tools)

    def offered(self, **ctx):
        me = SimpleNamespace(_rig_tools_available=lambda cfg: False, _window=None, _mcp=SimpleNamespace(tools=lambda *a, **k: []),
                             _library_filter_tools=lambda t: t, _semantic_filter_tools=lambda cfg, ctx, t: t)
        with patch("config.resolve_context", return_value=(self.meta, self.folder)), patch("folder_tools.scan", return_value=[]):
            return {t["function"]["name"] for t in Api._available_tools(me, dict(providers=[]), {"on": True, **ctx})}

    def test_a_resumed_request_does_not_pay_for_the_same_piece_twice(self):
        call = dict(id="1", name="gerar_modelo_3d", arguments=dict(descricao="x"))
        journal = SimpleNamespace(load=lambda: dict(attempt=2, actions=[dict(fingerprint=task_recovery.fingerprint(call), attempt=1, state="returned")]))
        self.assertTrue(task_recovery.Journal.previous_effect(journal, call))


if __name__ == "__main__":
    unittest.main()
