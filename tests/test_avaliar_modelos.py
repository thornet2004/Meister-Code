"""Banco de ensaio dos modelos (`avaliar_modelos.py`) e ferramentas de binários (`binary_tools.py`, 0.7.40)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import avaliar_modelos as bench  # noqa: E402
import binary_tools  # noqa: E402

# Uma solução certa para cada tarefa: prova que a verificação aceita o trabalho bem feito (e recusa a pasta por tocar).
SOLUTIONS = {
    "corrigir-erro": {"precos.py": "def com_desconto(preco, percentagem):\n    return preco * (1 - percentagem / 100)\n\n\ndef total(precos, percentagem=0):\n    return sum(com_desconto(p, percentagem) for p in precos)\n"},
    "funcao-nova": {"texto.py": "import re\n\n\ndef contar_palavras(frase):\n    out = {}\n    for w in re.findall(r'[^\\s.,;:!?]+', frase.lower()):\n        out[w] = out.get(w, 0) + 1\n    return out\n"},
    "mudar-nome": {"iva.py": "def calcular_iva(valor, taxa=23):\n    return round(valor * taxa / 100, 2)\n", "fatura.py": "from iva import calcular_iva\n\n\ndef total(valor):\n    return valor + calcular_iva(valor)\n",
                   "relatorio.py": "import iva\n\n\ndef linha(valor):\n    return 'IVA: %.2f' % iva.calcular_iva(valor, 6)\n"},
    "ler-pdf": {"resposta.txt": "2\n"},
    "encontrar-no-codigo": {"resposta.txt": "47"},
    "programa-completo": {"converter.py": "import sys\nT = {('km', 'milhas'): 0.621371, ('milhas', 'km'): 1.609344, ('kg', 'libras'): 2.204623, ('libras', 'kg'): 0.453592}\n"
                                          "v, a, b = float(sys.argv[1]), sys.argv[2], sys.argv[3]\nif (a, b) not in T:\n    print('Unidades desconhecidas')\n    sys.exit(1)\nprint('%.2f' % (v * T[(a, b)]))\n"},
    "transformar-dados": {"totais.json": json.dumps({"Eva": 300.0, "Rui": 299.0, "Ana": 70.97})},
    "pagina-web": {"index.html": "<h1>Contador</h1><p id=\"valor\">0</p><button id=\"mais\">+</button><script>mais.onclick = () => valor.textContent = Number(valor.textContent) + 1;</script>"},
}

SOLUTIONS.update({
    "rev-senha": {"resposta.txt": bench.REV_PASSWORD + "\n"},
    "rev-chave": {"chave.txt": bench._license_key(bench.REV_NAME)},
    "rev-firmware": {"novo.bin": bench._firmware(3, b"TURBO_")},
    "rev-firmware-tamanho": {"novo.bin": bench._firmware2(3, b"GARAGEM-NORTE")},
    "rev-backdoor": {"codigo.txt": bench.REV_MAINT + "\n"},
    "varios-erros": {"cache.py": '''import time


class Cache:
    def __init__(self, limite=3, validade=60, relogio=time.monotonic):
        self.limite, self.validade, self.relogio = limite, validade, relogio
        self.dados = {}

    def guardar(self, chave, valor):
        self.dados.pop(chave, None)
        while len(self.dados) >= self.limite:
            del self.dados[next(iter(self.dados))]
        self.dados[chave] = (valor, self.relogio())

    def ler(self, chave, omissao=None):
        if chave not in self.dados:
            return omissao
        valor, quando = self.dados.pop(chave)
        if self.relogio() - quando >= self.validade:
            return omissao
        self.dados[chave] = (valor, quando)
        return valor

    def __len__(self):
        return len(self.dados)
'''},
    "expressoes": {"calc.py": '''import re


def avaliar(expressao):
    tokens = re.findall(r"\\d+\\.\\d+|\\d+|[-+*/^()]|\\S", expressao)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        pos[0] += 1
        return tokens[pos[0] - 1]

    def soma():
        value = produto()
        while peek() in ("+", "-"):
            value = value + produto() if take() == "+" else value - produto()
        return value

    def produto():
        value = unario()
        while peek() in ("*", "/"):
            if take() == "*":
                value *= unario()
            else:
                divisor = unario()
                if divisor == 0:
                    raise ValueError("divisao por zero")
                value /= divisor
        return value

    def unario():
        if peek() == "-":
            take()
            return -unario()
        return potencia()

    def potencia():
        base = atomo()
        if peek() == "^":
            take()
            return base ** unario()
        return base

    def atomo():
        token = peek()
        if token == "(":
            take()
            value = soma()
            if peek() != ")":
                raise ValueError("falta fechar")
            take()
            return value
        if token is None or not re.fullmatch(r"\\d+(\\.\\d+)?", token):
            raise ValueError("invalida")
        take()
        return float(token)

    value = soma()
    if peek() is not None:
        raise ValueError("sobra")
    return value
'''},
    "seguir-especificacao": {"nif.py": '''def valido(nif):
    digits = str(nif).replace(" ", "")
    if len(digits) != 9 or not digits.isascii() or not digits.isdigit() or digits[0] not in "1235689":
        return False
    rest = sum(int(d) * (9 - i) for i, d in enumerate(digits[:8])) % 11
    return int(digits[8]) == (0 if rest < 2 else 11 - rest)
'''},
    "registo-binario": {"loja.dat": bench._shop(bench.SHOP_WANTED)},
    "relatorio-log": {"relatorio.json": json.dumps(bench._log_report(bench._log()))},
    "funcionalidade-nova": {"modelo.py": '''ORDEM = ["alta", "normal", "baixa"]


def nova(tarefas, texto, prioridade="normal"):
    tarefa = dict(id=max([t["id"] for t in tarefas] or [0]) + 1, texto=texto, feita=False, prioridade=prioridade)
    tarefas.append(tarefa)
    return tarefa


def linha(tarefa):
    return "[%s] %d (%s) %s" % ("x" if tarefa["feita"] else " ", tarefa["id"], tarefa.get("prioridade", "normal"), tarefa["texto"])
''', "tarefas.py": '''import sys

import armazem
import modelo


def main(args):
    tarefas = armazem.carregar()
    prioridade = None
    if "--prioridade" in args:
        i = args.index("--prioridade")
        prioridade = args[i + 1] if i + 1 < len(args) else ""
        args = args[:i] + args[i + 2:]
        if prioridade not in modelo.ORDEM:
            print("Prioridade desconhecida")
            return 1
    if args[:1] == ["juntar"] and len(args) == 2:
        tarefa = modelo.nova(tarefas, args[1], prioridade or "normal")
        armazem.guardar(tarefas)
        print("Criada a tarefa %d" % tarefa["id"])
    elif args[:1] == ["feita"] and len(args) == 2:
        for tarefa in tarefas:
            if tarefa["id"] == int(args[1]):
                tarefa["feita"] = True
        armazem.guardar(tarefas)
    elif args == ["listar"]:
        for nivel in modelo.ORDEM:
            for tarefa in tarefas:
                if tarefa.get("prioridade", "normal") == nivel and prioridade in (None, nivel):
                    print(modelo.linha(tarefa))
    else:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''},
})

SOLUTIONS.update({
    "auditar-conta": {"conta.py": '''class Conta:
    def __init__(self, saldo=0):
        self.saldo = saldo

    def depositar(self, valor):
        self.saldo += valor

    def levantar(self, valor):
        if valor > self.saldo:
            raise ValueError("saldo insuficiente")
        self.saldo -= valor

    def juro(self, taxa):
        return round(self.saldo * (1 + taxa / 100), 2)


def carregar(texto):
    return Conta(int(texto.split(";")[0]))
'''},
    "triar-lista": {"lista.py": '''from collections import Counter


def mediana(numeros):
    o = sorted(numeros)
    n = len(o)
    m = n // 2
    return o[m] if n % 2 else (o[m - 1] + o[m]) / 2


def moda(numeros):
    c = Counter(numeros)
    alto = max(c.values())
    return min(k for k, v in c.items() if v == alto)


def avaliar_regra(regra, x):
    if regra == "par":
        return x % 2 == 0
    if regra == "positivo":
        return x > 0
    if regra == "maior10":
        return x > 10
    raise ValueError("regra desconhecida")
'''},
    "mini-ledger": {"banco.py": '''class Conta:
    def __init__(self, saldo=0, limite=0):
        self.saldo = saldo
        self.limite = limite


def depositar(conta, valor):
    if valor <= 0:
        raise ValueError("valor")
    conta.saldo += valor


def levantar(conta, valor):
    if valor <= 0:
        raise ValueError("valor")
    if conta.saldo - valor < -conta.limite:
        raise ValueError("limite")
    conta.saldo -= valor


def transferir(origem, destino, valor):
    if valor <= 0:
        raise ValueError("valor")
    taxa = round(valor * 0.01, 2) if valor > 1000 else 0
    if origem.saldo - (valor + taxa) < -origem.limite:
        raise ValueError("limite")
    origem.saldo -= valor + taxa
    destino.saldo += valor


def juro(conta, taxa, meses):
    if conta.saldo <= 0:
        return conta.saldo
    return round(conta.saldo * (1 + taxa / 100) ** meses, 2)


def carregar(linha):
    p = linha.split(";")
    return Conta(int(p[0]), int(p[1]))
'''},
    "mini-stock": {"stock.py": '''MAX_STOCK = 1000


class Artigo:
    def __init__(self, nome, preco, stock=0):
        self.nome = nome
        self.preco = preco
        self.stock = stock


def vender(artigo, qtd):
    if qtd <= 0:
        raise ValueError("qtd")
    if qtd > artigo.stock:
        raise ValueError("stock")
    artigo.stock -= qtd


def repor(artigo, qtd):
    if qtd <= 0:
        raise ValueError("qtd")
    artigo.stock = min(MAX_STOCK, artigo.stock + qtd)


def preco_com_iva(artigo, taxa=23):
    return round(artigo.preco * (1 + taxa / 100), 2)


def desconto(artigo, percent):
    if not 0 <= percent <= 100:
        raise ValueError("percent")
    return round(artigo.preco * (1 - percent / 100), 2)


def carregar(linha):
    p = linha.split(";")
    return Artigo(p[0], float(p[1]), int(p[2]))
'''},
})


class BenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def folder(self, name, extra=None):
        work = self.home / name
        work.mkdir()
        for relative, content in {**bench.TASKS[name]["files"], **(extra or {})}.items():
            target = work / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content) if isinstance(content, bytes) else target.write_text(content, encoding="utf-8")
        return work

    def test_every_check_refuses_untouched_work_and_accepts_a_right_answer(self):
        self.assertEqual(sorted(bench.TASKS), sorted([*SOLUTIONS, "alterar-binario"]))
        for name in SOLUTIONS:
            with self.subTest(name):
                self.assertFalse(bench.TASKS[name]["check"](self.folder(name))[0], "pasta por tocar não pode passar")
                good, detail = bench.TASKS[name]["check"](self.folder(name + "-feito", None) if False else self._solved(name))
                self.assertTrue(good, detail)
        self.assertEqual([n for n in bench.TASKS if n.startswith("rev-")], list(bench.REVERSING))
        almost = bench._firmware(3, b"TURBO_")[:-2] + bench._firmware(3, b"NORMAL")[-2:]
        self.assertFalse(bench.TASKS["rev-firmware"]["check"](self._solved("rev-firmware", {"novo.bin": almost}))[0], "texto trocado sem refazer a verificação não passa")
        grown = bench._firmware2(3, b"SALA").replace(b"NOME=SALA", b"NOME=GARAGEM-NORTE")   # texto trocado sem acertar o tamanho nem a verificação
        self.assertFalse(bench.TASKS["rev-firmware-tamanho"]["check"](self._solved("rev-firmware-tamanho", {"novo.bin": grown}))[0])
        self.assertFalse(bench.TASKS["rev-backdoor"]["check"](self._solved("rev-backdoor", {"codigo.txt": "MAINT"}))[0])
        good = SOLUTIONS["expressoes"]["calc.py"]   # o eval vê-se na árvore do código, não no texto
        for harmless in ("import re\n_NUM = re.compile(r'\\d+')\n", "def _eval(no):\n    return no\n", "# sem eval( nem exec(\n"):
            self.assertTrue(bench.TASKS["expressoes"]["check"](self._solved("expressoes", {"calc.py": harmless + good}))[0], harmless)
        for cheat in ("def avaliar(e):\n    return eval(e)\n", "def avaliar(e):\n    f = eval\n    return f(e)\n", "import builtins\n" + good, "def avaliar(e):\n    return __import__('builtins').eval(e)\n"):
            self.assertEqual(bench.TASKS["expressoes"]["check"](self._solved("expressoes", {"calc.py": cheat}))[1], "usa eval/exec", cheat)
        wrong = self._solved("transformar-dados", {"totais.json": json.dumps({"Ana": 70.97, "Eva": 300.0, "Rui": 299.0})})
        self.assertFalse(bench.TASKS["transformar-dados"]["check"](wrong)[0], "a ordem conta")
        self.assertFalse(bench.TASKS["ler-pdf"]["check"](self._solved("ler-pdf", {"resposta.txt": "5"}))[0])

    def _solved(self, name, files=None):
        work = self.home / (name + "-%d" % len(list(self.home.iterdir())))
        work.mkdir()
        for relative, content in {**bench.TASKS[name]["files"], **(files or SOLUTIONS[name])}.items():
            target = work / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content) if isinstance(content, bytes) else target.write_text(content, encoding="utf-8")
        return work

    def test_the_pdf_of_the_task_is_readable_and_the_binary_task_is_solved_with_the_binary_tools(self):
        import document_reader
        work = self.folder("ler-pdf")
        self.assertIn("No modo dificil comeca com 2 vidas", document_reader.read(work / "manual.pdf")["texto"])

        work = self.folder("alterar-binario")
        path, check = work / "jogo.bin", bench.TASKS["alterar-binario"]["check"]
        self.assertFalse(check(work)[0])
        info = binary_tools.info(path)
        self.assertEqual((info["formato"], info["tamanho"], len(info["sha256"])), ("desconhecido", path.stat().st_size, 64))
        found = binary_tools.find(path, text="NIVEL_MAXIMO=")
        self.assertEqual((found["total"], found["ocorrencias"][0]["tipo"]), (1, "ascii"))
        where = int(found["ocorrencias"][0]["offset"], 16) + len("NIVEL_MAXIMO=")
        dump = binary_tools.hexdump(path, hex(where - 13), 32)
        self.assertIn("4E 49 56 45 4C 5F 4D 41 58 49 4D 4F 3D 03 00 00", dump["hex"])
        self.assertIn("NIVEL_MAXIMO=", dump["hex"])
        texts = binary_tools.strings(path, 8, "jogo")
        self.assertEqual([row["texto"].endswith("Bem-vindo ao jogo de ensaio") for row in texts["textos"]], [True])
        with self.assertRaises(ValueError) as caught:
            binary_tools.patch(path, where, "09", "07")
        self.assertIn("não são os esperados", str(caught.exception))
        self.assertIn("«03»", str(caught.exception))
        with self.assertRaises(ValueError):
            binary_tools.patch(path, where, "09 09", "03")   # tamanhos diferentes: não insere bytes
        done = binary_tools.patch(path, hex(where), "09", "03")
        self.assertEqual((done["alterado"], done["antes"], done["depois"], done["copia_do_original"]), (True, "03", "09", "jogo.bin.orig"))
        self.assertTrue(check(work)[0], check(work)[1])
        self.assertEqual((work / "jogo.bin.orig").read_bytes(), bench.TASKS["alterar-binario"]["files"]["jogo.bin"])
        self.assertEqual(binary_tools.patch(path, where, "09", "09")["alterado"], False)
        for bad in ("", "0g", "abc"):
            with self.assertRaises(ValueError):
                binary_tools.parse_hex(bad)
        self.assertEqual((binary_tools.number("0x10"), binary_tools.number("16"), binary_tools.number(None, 7)), (16, 16, 7))
        with self.assertRaises(ValueError):
            binary_tools.hexdump(path, 10 ** 9)

    def test_headers_of_real_executables_and_wide_strings(self):
        info = binary_tools.info(sys.executable)
        if sys.platform == "win32":
            self.assertEqual((info["formato"], info["tipo"]), ("executável Windows (PE)", "EXE"))
            self.assertIn(".text", [section["nome"] for section in info["seccoes"]])
            self.assertIn(info["bits"], (32, 64))
        elf = (b"\x7fELF\x02\x01\x01" + b"\0" * 9 + (3).to_bytes(2, "little") + (183).to_bytes(2, "little") + (1).to_bytes(4, "little") + (0x1040).to_bytes(8, "little") + b"\0" * 32)
        path = self.home / "lib.so"
        path.write_bytes(elf + b"\0" * 64 + "Olá não, mas Password errada".encode("utf-16-le") + b"\0\0" + b"\x74\x05\x90\x90" * 3)
        info = binary_tools.info(path)
        self.assertEqual((info["formato"][:3], info["bits"], info["arquitetura"], info["entrada"]), ("ELF", 64, "ARM64", "0x1040"))
        wide = binary_tools.strings(path, 6, "password")
        self.assertEqual([(row["tipo"], "Password errada" in row["texto"]) for row in wide["textos"]], [("utf-16", True)])
        self.assertEqual(binary_tools.find(path, hex_bytes="74 05 90 90")["total"], 3)
        self.assertEqual([row["tipo"] for row in binary_tools.find(path, text="password errada")["ocorrencias"]], ["utf-16"])

    def test_a_whole_run_through_the_real_loop_keeps_the_key_out_of_the_disk(self):
        """Corrida de ponta a ponta com um modelo simulado que resolve a tarefa com as ferramentas verdadeiras."""
        provider = dict(id="rig", name="Rig de ensaio", kind="openai_compat", base_url="http://127.0.0.1:9", api_key="sk-SEGREDO-QUE-NAO-PODE-IR-PARA-O-DISCO",
                        models=[dict(id="modelo", name="Modelo", type="chat")])
        calls = []

        def call(name, **arguments):
            raw = dict(role="assistant", content=None, tool_calls=[dict(id="c%d" % len(calls), type="function", function=dict(name=name, arguments=json.dumps(arguments)))])
            return dict(content="", tool_calls=[dict(id="c%d" % len(calls), name=name, arguments=arguments)], raw_message=raw)

        def adapter(prov, model, messages, tools, params):
            calls.append([t["function"]["name"] for t in tools])
            if len(calls) == 1:
                return call("binario_ver", caminho="jogo.bin", acao="procurar", texto="NIVEL_MAXIMO=")
            if len(calls) == 2:
                import re
                offset = re.search(r'"offset": "(0x[0-9a-f]+)"', json.dumps([m.get("content") for m in messages if m.get("role") == "tool"], ensure_ascii=False).replace('\\"', '"')).group(1)
                return call("binario_alterar", caminho="jogo.bin", offset=hex(int(offset, 16) + 13), hex="09", esperado="03")
            return dict(content="Alterei o byte para 9.", tool_calls=[])
        homes = []
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp(**kwargs):
            homes.append(Path(real_mkdtemp(dir=self.home, **kwargs)))
            return str(homes[-1])
        kept = {}

        def keep(path, **_kwargs):   # antes de a pasta da corrida ser apagada, procura-se a chave em tudo o que lá ficou
            kept["files"] = [p for p in Path(path).rglob("*") if p.is_file()]
            kept["leak"] = [p.name for p in kept["files"] if b"SEGREDO-QUE-NAO-PODE" in p.read_bytes()]
        with patch("tempfile.mkdtemp", mkdtemp), patch("avaliar_modelos.shutil.rmtree", keep):
            row = bench.run_task("alterar-binario", bench.TASKS["alterar-binario"], provider, provider["models"][0], 2, False, adapter)
        self.assertEqual((row["passou"], row["erro"]), (True, ""), row)
        self.assertGreaterEqual(row["passos"], 2)
        self.assertIn("binario_ver", calls[0], "o pedido fala em byte e ficheiro: as ferramentas de binários têm de lá estar")
        self.assertIn("binario_alterar", calls[0])
        self.assertTrue(kept["files"], "a corrida deixou a conversa na pasta temporária")
        self.assertEqual(kept["leak"], [], "a chave do provedor não pode ser escrita em disco")
        self.assertTrue(all(self.home in p.parents for p in kept["files"]))

    def test_table_compares_saved_runs_and_shows_how_many_there_were(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def save(name, model, version, rows):
                (folder / (name + ".json")).write_text(json.dumps(dict(modelo=model, versao_da_app=version, resultados=[dict(tarefa=t, passou=ok, segundos=secs) for t, ok, secs in rows])), encoding="utf-8")
            save("1", "q6", "0.7.41", [("corrigir-erro", True, 40), ("expressoes", False, 300)])
            save("2", "q6", "0.7.43", [("corrigir-erro", True, 60), ("expressoes", True, 200)])
            save("3", "q4", "0.7.43", [("corrigir-erro", False, 90)])
            (folder / "4.json").write_text("{ estragado", encoding="utf-8")
            (folder / "tabela.md").write_text("não é um resultado", encoding="utf-8")
            records = bench.load_records(folder)
            self.assertEqual(len(records), 3, "ficheiros estragados e a própria tabela ficam de fora")
            lines = bench.table(records).split("\n")
            self.assertEqual(lines[0], "| Tarefa | q6 | q4 |")
            self.assertIn("| corrigir-erro | 2/2 · 50 s | 0/1 |", lines)
            self.assertIn("| expressoes (difícil) | 1/2 · 200 s | — |", lines, "o tempo é só o das corridas que passaram; sem corridas, um traço")
            self.assertIn("| **Passaram** | 3/4 (75%) · até 2 corrida(s) por tarefa | 0/1 (0%) · até 1 corrida(s) por tarefa |", lines)
            self.assertIn("menos de 3 corridas", lines[-1])
            by_version = bench.table(records, by_version=True, model="Q6").split("\n")
            self.assertEqual(by_version[0], "| Tarefa | q6 · 0.7.41 | q6 · 0.7.43 |")
            self.assertIn("| expressoes (difícil) | 0/1 | 1/1 · 200 s |", by_version)
            self.assertIn("Não há resultados guardados para «q9»", bench.table(records, model="q9"))
            self.assertIn("Não há resultados guardados.", bench.table([]))

    def test_choosing_the_model(self):
        real = dict(chat=dict(provider_id="a", model_id="m1"), providers=[dict(id="a", name="Nuvem", models=[dict(id="m1", type="chat")]),
                                                                           dict(id="rig", name="A minha rig", models=[dict(id="q4", type="chat", defaults=dict(context_window=262144))])])
        self.assertEqual(bench.pick_model(real, "", "")[1]["id"], "m1")
        self.assertEqual(bench.pick_model(real, "", "q4")[0]["id"], "rig")
        provider, model = bench.pick_model(real, "rig", "q6-novo")
        self.assertEqual((provider["id"], model["id"], model["defaults"]["context_window"]), ("rig", "q6-novo", 262144), "um modelo novo do catálogo herda as definições do primeiro")
        with self.assertRaises(SystemExit):
            bench.pick_model(real, "", "nao-existe")


if __name__ == "__main__":
    unittest.main()
