"""0.7.41: caderno de análise dos binários, pergunta dirigida aos olhos emprestados, ampliar imagens do projecto,
aviso para planear e lições aprendidas."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import avaliar_modelos as bench  # noqa: E402
import binary_tools  # noqa: E402
import browser_view  # noqa: E402
import lessons  # noqa: E402
import project_images  # noqa: E402

PROVIDER = dict(id="rig", name="Rig de ensaio", kind="openai_compat", base_url="http://127.0.0.1:9", api_key="x", models=[dict(id="modelo", name="Modelo", type="chat")])


def scripted(calls, seen, last="Feito."):
    """Adaptador de ensaio: faz as chamadas de `calls` por ordem (uma por ronda) e depois responde texto. Guarda em `seen` o que recebeu."""
    state = dict(n=0)

    def adapter(provider, model, messages, tools, params):
        seen.append(dict(messages=[dict(m) for m in messages], tools=[t["function"]["name"] for t in tools or []]))
        if state["n"] < len(calls):
            name, arguments = calls[state["n"]]
            state["n"] += 1
            if callable(arguments):
                arguments = arguments(messages)
            raw = dict(role="assistant", content=None, tool_calls=[dict(id="c%d" % state["n"], type="function", function=dict(name=name, arguments=json.dumps(arguments)))])
            return dict(content="", tool_calls=[dict(id="c%d" % state["n"], name=name, arguments=arguments)], raw_message=raw)
        return dict(content=last, tool_calls=[])
    return adapter


def texts(messages, role):
    return [m["content"] if isinstance(m.get("content"), str) else json.dumps(m.get("content"), ensure_ascii=False) for m in messages if m.get("role") == role]


def run(prompt, files, adapter, **options):
    return bench.run_task("ensaio", dict(prompt=prompt, files=files, check=lambda folder: (True, "")), PROVIDER, PROVIDER["models"][0], 2, options.pop("review", False), adapter, **options)


class LessonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = patch("config.config_dir", return_value=Path(self.tmp.name))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_lessons_are_kept_matched_updated_and_forgotten(self):
        self.assertEqual((lessons.all_lessons(), lessons.prompt("corrige o jogo em pygame")), ([], ""))
        first = lessons.add("Jogo em pygame que não abre janela no Windows", "Chamar pygame.display.set_mode antes de carregar imagens com convert().")
        lessons.add("Testes de Python com caminhos de ficheiros", "Usar pathlib e pastas temporárias, nunca caminhos fixos.")
        self.assertEqual((first["guardada"], first["total"]), (True, 1))
        found = lessons.relevant("o meu jogo em Pygame fecha logo a janela")
        self.assertEqual([row["id"] for row in found], [first["id"]])
        self.assertEqual(lessons.relevant("faz uma página web com um contador"), [], "sem duas palavras em comum com a situação, não se lembra")
        text = lessons.prompt("jogo pygame sem janela")
        self.assertTrue(text.startswith(lessons.LEAD) and "set_mode" in text)
        again = lessons.add("Jogo em pygame que não abre a janela no Windows", "Chamar pygame.display.set_mode antes de carregar imagens com convert() ou convert_alpha().")
        self.assertEqual((again.get("atualizada"), again["id"], again["total"]), (True, first["id"], 2), "quase igual: atualiza em vez de acumular")
        for bad in (("", "x" * 20), ("situação curta mas válida", "x" * 400), ("abc", "def")):
            with self.assertRaises(ValueError):
                lessons.add(*bad)
        self.assertTrue(lessons.forget(first["id"]))
        self.assertFalse(lessons.forget(first["id"]))
        self.assertEqual(len(lessons.all_lessons()), 1)
        Path(self.tmp.name, "licoes.json").write_text("{isto não é json", encoding="utf-8")
        self.assertEqual(lessons.all_lessons(), [], "ficheiro estragado não rebenta o pedido")

    def test_the_bridge_lists_newest_first_and_deletes(self):
        import api
        one = lessons.add("Primeira situação de ensaio aqui", "Primeira lição de ensaio aqui.")
        lessons.add("Segunda coisa completamente diferente", "Outra conclusão sem nada a ver.")
        app = api.Api.__new__(api.Api)
        rows = app.get_lessons()
        self.assertEqual((rows["ok"], [row["situacao"][:7] for row in rows["lessons"]]), (True, ["Segunda", "Primeir"]))
        self.assertEqual(len(app.forget_lesson(one["id"])["lessons"]), 1)


class PieceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_notebook_of_a_binary(self):
        meta, path = self.home / "meta", self.home / "jogo.bin"
        path.write_bytes(bench.TASKS["alterar-binario"]["files"]["jogo.bin"])
        self.assertEqual(binary_tools.summary(binary_tools.notebook(meta, path)), dict(total_de_notas=0, notas=[], alteracoes_feitas=[]))
        book = binary_tools.annotate(meta, path, "Aqui fica o nível máximo, um byte.", "0x1399", "nivel_maximo")
        self.assertEqual((book["total_de_notas"], book["notas"][0]["id"], book["notas"][0]["offset"], book["notas"][0]["nome"]), (1, 1, "0x1399", "nivel_maximo"))
        binary_tools.annotate(meta, path, "Nota sem offset.")
        self.assertNotIn("offset", binary_tools.notebook(meta, path)["notas"][1])
        where = path.read_bytes().index(b"NIVEL_MAXIMO=") + 13
        binary_tools.log_patch(meta, path, binary_tools.patch(path, where, "09", "03"))
        binary_tools.log_patch(meta, path, binary_tools.patch(path, where, "09", "09"))   # nada mudou: não se regista
        book = binary_tools.annotate(meta, path, remove="1")
        self.assertEqual(([row["id"] for row in book["notas"]], [(row["antes"], row["depois"]) for row in book["alteracoes_feitas"]]), ([2], [("03", "09")]))
        for bad in (dict(note=""), dict(note="x" * 700), dict(remove="99"), dict(note="ok", offset="zz")):
            with self.assertRaises(ValueError):
                binary_tools.annotate(meta, path, **bad)
        other = self.home / "outro.bin"
        other.write_bytes(b"abc")
        self.assertEqual(binary_tools.notebook(meta, other)["notas"], [], "um caderno por ficheiro")

    def test_zooming_a_zone_of_a_project_image(self):
        from PIL import Image
        image = Image.new("RGB", (400, 200), (255, 255, 255))
        for x in range(40, 80):
            for y in range(20, 40):
                image.putpixel((x, y), (200, 0, 0))
        path = self.home / "fundo.png"
        image.save(path)
        whole = project_images.load(path)
        self.assertEqual((whole["width"], whole["height"], whole.get("zone")), (400, 200, None))
        shown = project_images.load(path, [40, 20, 40, 20])
        self.assertEqual((shown["zone"], tuple(shown["original"]), shown["width"], shown["height"]), ((40, 20, 40, 20), (400, 200), 160, 80), "ampliada 4×")
        import io
        self.assertEqual(Image.open(io.BytesIO(shown["data"])).convert("RGB").getpixel((80, 40))[0] > 150, True, "é a zona vermelha")
        self.assertIn("x=40, y=20, 40×20", project_images.describe(shown, "fundo.png"))
        self.assertEqual(project_images.load(path, [0, 0, 400, 200])["width"], 400, "zona grande não é ampliada")
        for bad in ([390, 0, 40, 20], [0, 0, 4, 4], [-1, 0, 40, 20], [0, 0, "a", 20], [0, 0, None, 20]):
            with self.assertRaises(ValueError):
                project_images.load(path, bad)

    def test_the_question_reaches_the_model_that_describes_the_image(self):
        asked = []

        def reader(provider, model, messages, tools, params):
            asked.append(messages[0]["content"][0]["text"])
            return dict(content="RESPOSTA: o botão Jogar está em (320, 410).")
        message = browser_view.image_message(dict(data=b"x", mime="image/png", original=(10, 10)), "menu.png")
        described = browser_view.borrowed(reader, {}, dict(id="olhos"), message, "onde está o botão Jogar?")
        self.assertTrue(described.pop("_ok"))
        self.assertIn("«onde está o botão Jogar?»", asked[0])
        self.assertIn("RESPOSTA: o botão Jogar está em (320, 410).", described["content"])
        browser_view.borrowed(reader, {}, dict(id="olhos"), message)
        self.assertEqual(asked[1], browser_view.BORROWED, "sem pergunta, a descrição geral de sempre")

    def test_agent_settings_default_on_and_survive_normalising(self):
        import config
        self.assertEqual({k: v for k, v in config.normalize_agent({}).items() if k in ("plan_first", "learn")}, dict(plan_first=True, learn=True))
        self.assertEqual(config.normalize_agent(dict(agent=dict(plan_first=False, learn=False)))["plan_first"], False)


class LoopTests(unittest.TestCase):
    """Pelo ciclo verdadeiro da conversa, com um modelo simulado."""

    def test_the_question_of_ver_imagem_goes_to_the_borrowed_eyes_and_the_zone_is_cropped(self):
        from PIL import Image
        import io
        buffer = io.BytesIO()
        Image.new("RGB", (300, 300), (0, 120, 0)).save(buffer, "PNG")
        seen, looked = [], []

        def look(self, chat_adapter, provider, reader, message, steps, question=""):
            looked.append((question, message["content"][0]["text"]))
            return dict(role="user", content="[descrição]")
        adapter = scripted([("ver_imagem", dict(caminho="fundo.png", x=10, y=10, largura=50, altura=50, pergunta="de que cor é?"))], seen)

        import api
        with patch.object(api.Api, "_borrowed_look", look), patch("api_chat._accepts_images", return_value=False), patch("api_chat._vision_model", return_value=dict(id="olhos")):
            row = run("vê o fundo.png", {"fundo.png": buffer.getvalue()}, adapter)
        self.assertEqual(row["erro"], "")
        self.assertEqual(len(looked), 1, texts(seen[-1]["messages"], "tool"))
        self.assertEqual(looked[0][0], "de que cor é?")
        self.assertIn("zona x=10, y=10, 50×50", looked[0][1])
        self.assertIn("segue ampliada", texts(seen[-1]["messages"], "tool")[-1])

    def test_the_notebook_shows_up_when_the_binary_is_identified_again(self):
        seen = []
        adapter = scripted([("binario_anotar", dict(caminho="jogo.bin", nota="Tabela dos níveis começa aqui.", offset="0x20", nome="tabela_niveis")),
                            ("binario_alterar", dict(caminho="jogo.bin", offset="0", hex="4E", esperado="4D")),
                            ("binario_ver", dict(caminho="jogo.bin", acao="info")), ("binario_ver", dict(caminho="jogo.bin", acao="notas"))], seen)
        row = run("analisa o binário jogo.bin", {"jogo.bin": bench.TASKS["alterar-binario"]["files"]["jogo.bin"]}, adapter)
        self.assertEqual(row["erro"], "")
        results = texts(seen[-1]["messages"], "tool")
        self.assertIn("binario_anotar", seen[0]["tools"])
        info = json.loads(results[2])
        self.assertEqual((info["caderno"]["notas"][0]["nome"], info["caderno"]["alteracoes_feitas"][0]["depois"]), ("tabela_niveis", "4E"), "a alteração fica registada sozinha")
        self.assertEqual(json.loads(results[3])["total_de_notas"], 1)

    def test_a_second_file_without_a_plan_is_refused_twice_and_only_without_a_plan(self):   # 0.7.102: era um aviso ao terceiro ficheiro
        writes = [("escrever_ficheiro", dict(caminho="f%d.txt" % n, conteudo="x")) for n in range(1, 5)]
        seen = []
        row = run("cria quatro ficheiros", {}, scripted(writes, seen))
        results = texts(seen[-1]["messages"], "tool")
        self.assertEqual(row["erro"], "")
        self.assertEqual(["Ação recusada pela app" in text for text in results], [False, True, True, False])
        self.assertIn("tarefas_definir", results[1])

        seen = []
        plan = ("tarefas_definir", dict(tarefas=[dict(texto="criar ficheiros", estado="em_curso")]))
        run("cria quatro ficheiros", {}, scripted([plan, *writes], seen))
        self.assertFalse(any("Ação recusada" in text for text in texts(seen[-1]["messages"], "tool")), "com plano não há recusa")

        seen = []
        run("cria quatro ficheiros", {}, scripted(writes, seen), plan=False)
        self.assertFalse(any("Ação recusada" in text for text in texts(seen[-1]["messages"], "tool")), "desligado nas definições")

    def test_a_lesson_is_suggested_after_failures_saved_by_the_model_and_remembered_next_time(self):
        seen, kept = [], {}

        def final_look(messages):
            kept["lessons"] = lessons.all_lessons()   # ainda dentro da corrida: a pasta de definições é a temporária
            return dict(caminho="a.py")
        calls = [("ler_ficheiro", dict(caminho="nao-existe-1.txt")), ("ler_ficheiro", dict(caminho="nao-existe-2.txt")), ("escrever_ficheiro", dict(caminho="a.py", conteudo="print(1)\n")),
                 ("licao_guardar", dict(situacao="Ler um ficheiro de configuração que pode não existir", licao="Listar a pasta primeiro em vez de adivinhar o nome.")),
                 ("ler_ficheiro", final_look)]
        state = dict(text=0)
        inner = scripted(calls, seen)

        def adapter(provider, model, messages, tools, params):
            if len(seen) == 3 and not state["text"]:   # depois das três primeiras chamadas dá o trabalho por feito: é aí que entra a revisão final
                state["text"] = 1
                seen.append(dict(messages=[dict(m) for m in messages], tools=[]))
                return dict(content="Feito.", tool_calls=[])
            return inner(provider, model, messages, tools, params)
        row = run("cria o a.py", {}, adapter, review=True)
        self.assertEqual(row["erro"], "")
        users = texts(seen[-1]["messages"], "user")
        self.assertTrue(any("revisão final" in text and "licao_guardar" in text for text in users), users[-2:])
        self.assertEqual([row["licao"] for row in kept["lessons"]], ["Listar a pasta primeiro em vez de adivinhar o nome."])

        seen = []
        run("cria o a.py", {}, scripted([("escrever_ficheiro", dict(caminho="a.py", conteudo="print(1)\n"))], seen), review=True)
        self.assertFalse(any("licao_guardar" in text for text in texts(seen[-1]["messages"], "user")), "sem passos falhados não se pede lição")

        seen = []
        with patch("lessons.prompt", return_value=lessons.LEAD + "\n- Situação: X → Y"):
            run("qualquer pedido", {}, scripted([], seen))
        self.assertTrue(any(text.startswith(lessons.LEAD) for text in texts(seen[0]["messages"], "user")), "as lições parecidas seguem no início do pedido")
        seen = []
        with patch("lessons.prompt", return_value=lessons.LEAD + "\n- Situação: X → Y"):
            run("qualquer pedido", {}, scripted([], seen), learn=False)
        self.assertFalse(any(text.startswith(lessons.LEAD) for text in texts(seen[0]["messages"], "user")))


if __name__ == "__main__":
    unittest.main()
