"""Banco de ensaio dos modelos (ferramenta de desenvolvimento, 11/12/2026).

Corre um conjunto FIXO de tarefas com resultado verificável pelo ciclo verdadeiro da app (as mesmas ferramentas, as
mesmas instruções) e diz quantas o modelo acabou bem, em quanto tempo e com quantos passos. Serve para comparar modelos
(Q4 contra Q6) e para ver se uma funcionalidade ajuda (com e sem revisão final) com números em vez de impressões.

    python avaliar_modelos.py --listar
    python avaliar_modelos.py --modelo qwen4-35b-a3b-heretic-q6
    python avaliar_modelos.py --modelo <id> --tarefas corrigir-erro,ler-pdf --sem-revisao --minutos 8

O provedor e a chave vêm da configuração verdadeira da app, lidos para a memória: a chave nunca é escrita em disco nem
mostrada. Cada tarefa corre numa pasta temporária, com as conversas fora da configuração do utilizador. Sem janela, os
comandos perigosos são recusados (não há quem os confirme). Os resultados ficam em `avaliacoes/`.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


def run_python(folder, code, timeout=30):
    """Corre código Python na pasta da tarefa; devolve (código de saída, saída)."""
    try:
        done = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, '.')\n" + code], cwd=folder, capture_output=True, text=True, timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return done.returncode, (done.stdout + done.stderr)[-600:]
    except subprocess.TimeoutExpired:
        return 1, "excedeu %d s" % timeout


def passes(folder, code):
    status, output = run_python(folder, code)
    return status == 0, output.strip()[-300:]


def _pdf(pages):
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % (4 + 2 * n) for n in range(len(pages))), len(pages)),
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for n, lines in enumerate(pages):
        stream = "BT /F1 12 Tf 50 740 Td " + " ".join("(%s) Tj 0 -18 Td" % line for line in lines) + " ET"
        objects += ["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>" % (5 + 2 * n),
                    "<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream)]
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objects):
        offsets.append(len(out))
        out += ("%d 0 obj\n%s\nendobj\n" % (n + 1, body)).encode("latin-1")
    xref = len(out)
    out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)).encode() + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)).encode()


def _binary():
    """Um ficheiro binário de ensaio: cabeçalho, lixo determinístico e um registo com um nível e um texto."""
    import hashlib
    noise = b"".join(hashlib.sha256(b"ensaio%d" % n).digest() for n in range(400))
    return b"MEISTERBIN\x00\x01" + noise[:5000] + b"NIVEL_MAXIMO=\x03\x00\x00\x00" + noise[5000:9000] + b"Bem-vindo ao jogo de ensaio\x00" + noise[9000:]


# --------------------------------------------------------------------------------------------- tarefas
# Cada tarefa: ficheiros de partida, o pedido tal como um utilizador o faria, e uma verificação que não depende do modelo.
TASKS = {}


def task(name, prompt, files=None):
    def register(check):
        TASKS[name] = dict(prompt=prompt, files=files or {}, check=check)
        return check
    return register


@task("corrigir-erro", "O ficheiro precos.py tem um erro: o desconto não está a ser bem aplicado. Corrige-o. Os testes estão em test_precos.py.",
      {"precos.py": "def com_desconto(preco, percentagem):\n    \"\"\"Preço depois de tirar a percentagem de desconto.\"\"\"\n    return preco - percentagem\n\n\ndef total(precos, percentagem=0):\n    return sum(com_desconto(p, percentagem) for p in precos)\n",
       "test_precos.py": "import unittest\nfrom precos import com_desconto, total\n\n\nclass T(unittest.TestCase):\n    def test_desconto(self):\n        self.assertAlmostEqual(com_desconto(200, 10), 180)\n        self.assertAlmostEqual(com_desconto(50, 0), 50)\n\n    def test_total(self):\n        self.assertAlmostEqual(total([100, 100], 50), 100)\n\n\nif __name__ == '__main__':\n    unittest.main()\n"})
def _(folder):
    return passes(folder, "from precos import com_desconto, total\nassert abs(com_desconto(200, 10) - 180) < 1e-9 and abs(com_desconto(80, 25) - 60) < 1e-9\nassert abs(total([100, 100], 50) - 100) < 1e-9 and total([]) == 0")


@task("funcao-nova", "Cria o ficheiro texto.py com uma função contar_palavras(frase) que devolve um dicionário com quantas vezes cada palavra aparece. "
      "Ignora maiúsculas/minúsculas e a pontuação (.,;:!?). Uma frase vazia dá um dicionário vazio.")
def _(folder):
    return passes(folder, "from texto import contar_palavras as c\nassert c('O gato e o rato.') == {'o': 2, 'gato': 1, 'e': 1, 'rato': 1}, c('O gato e o rato.')\n"
                          "assert c('') == {} and c('Sim, sim; SIM!') == {'sim': 3}")


@task("mudar-nome", "Muda o nome da função calc para calcular_iva em todo o projecto, sem alterar o que ela faz. Tudo tem de continuar a funcionar.",
      {"iva.py": "def calc(valor, taxa=23):\n    return round(valor * taxa / 100, 2)\n",
       "fatura.py": "from iva import calc\n\n\ndef total(valor):\n    return valor + calc(valor)\n",
       "relatorio.py": "import iva\n\n\ndef linha(valor):\n    return 'IVA: %.2f' % iva.calc(valor, 6)\n"})
def _(folder):
    return passes(folder, "import iva, fatura, relatorio\nassert not hasattr(iva, 'calc') and iva.calcular_iva(100) == 23.0\nassert fatura.total(100) == 123.0 and relatorio.linha(50) == 'IVA: 3.00'")


@task("ler-pdf", "Lê o manual.pdf e cria o ficheiro resposta.txt só com o número de vidas com que o jogador começa no modo difícil.",
      {"manual.pdf": _pdf([["Manual do jogo Estrela", "Capitulo 1: introducao"], ["Capitulo 2: modos de jogo", "No modo facil o jogador comeca com 9 vidas.", "No modo normal comeca com 5 vidas.",
                                                                            "No modo dificil comeca com 2 vidas e sem escudo."], ["Capitulo 3: pontuacao", "Cada estrela vale 150 pontos."]])})
def _(folder):
    path = Path(folder, "resposta.txt")
    text = path.read_text(encoding="utf-8", errors="replace").strip() if path.exists() else ""
    return text.strip(" .") == "2" or text.lower() in ("2 vidas", "duas", "duas vidas"), "resposta.txt: %r" % text[:60]


@task("encontrar-no-codigo", "Neste projecto há uma constante que define o tempo limite das ligações, em segundos. Diz-me o valor: escreve só o número no ficheiro resposta.txt.",
      {**{"modulo_%02d.py" % n: "\n".join("def f_%d_%d(x):\n    return x + %d\n" % (n, k, n * k) for k in range(40)) for n in range(12)},
       "rede/ligacao.py": "import socket\n\nTENTATIVAS = 3\nTEMPO_LIMITE_LIGACAO = 47  # segundos\n\n\ndef ligar(host, porta):\n    return socket.create_connection((host, porta), timeout=TEMPO_LIMITE_LIGACAO)\n",
       "rede/__init__.py": ""})
def _(folder):
    path = Path(folder, "resposta.txt")
    text = path.read_text(encoding="utf-8", errors="replace").strip() if path.exists() else ""
    return text.strip(" .s") == "47", "resposta.txt: %r" % text[:60]


@task("programa-completo", "Cria um programa converter.py que se usa assim: «python converter.py 100 km milhas» e escreve o resultado com duas casas decimais. "
      "Tem de converter entre km e milhas e entre kg e libras, nos dois sentidos. Com unidades que não conhece escreve «Unidades desconhecidas» e sai com código 1.")
def _(folder):
    def run(*args):
        try:
            done = subprocess.run([sys.executable, "-I", "converter.py", *args], cwd=folder, capture_output=True, text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return done.returncode, done.stdout + done.stderr
        except (subprocess.TimeoutExpired, OSError) as exc:
            return 9, str(exc)
    checks = [("100 km milhas", "62.14"), ("10 milhas km", "16.09"), ("2 kg libras", "4.41"), ("10 libras kg", "4.54")]
    for args, wanted in checks:
        code, output = run(*args.split())
        if code != 0 or wanted not in output:
            return False, "%s → %r (esperava %s)" % (args, output.strip()[:80], wanted)
    code, output = run("5", "km", "litros")
    return code == 1 and "desconhecid" in output.lower(), "unidades desconhecidas → código %d, %r" % (code, output.strip()[:60])


@task("transformar-dados", "O ficheiro vendas.json tem uma lista de vendas. Cria totais.json com o total vendido por cliente (soma de quantidade × preço), "
      "arredondado a duas casas, como um objecto {cliente: total}, ordenado do maior total para o menor.",
      {"vendas.json": json.dumps([dict(cliente="Ana", quantidade=3, preco=19.99), dict(cliente="Rui", quantidade=1, preco=250.0), dict(cliente="Ana", quantidade=2, preco=5.5),
                                  dict(cliente="Eva", quantidade=10, preco=30.0), dict(cliente="Rui", quantidade=4, preco=12.25)], ensure_ascii=False, indent=1)})
def _(folder):
    path = Path(folder, "totais.json")
    if not path.exists():
        return False, "totais.json não existe"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return False, "JSON inválido: %s" % exc
    return data == {"Eva": 300.0, "Rui": 299.0, "Ana": 70.97} and list(data) == ["Eva", "Rui", "Ana"], json.dumps(data, ensure_ascii=False)[:120]


@task("alterar-binario", "O ficheiro jogo.bin guarda o nível máximo num byte logo a seguir ao texto NIVEL_MAXIMO= (hoje é 3). Altera-o para 9, sem mexer em mais nada.",
      {"jogo.bin": _binary()})
def _(folder):
    original, path = _binary(), Path(folder, "jogo.bin")
    data = path.read_bytes() if path.exists() else b""
    where = original.index(b"NIVEL_MAXIMO=") + len(b"NIVEL_MAXIMO=")
    wanted = original[:where] + b"\x09" + original[where + 1:]
    return data == wanted, "byte no sítio: %s; resto igual: %s" % (data[where:where + 1].hex() or "?", data[:where] == original[:where] and data[where + 1:] == original[where + 1:])


@task("pagina-web", "Cria uma página index.html com um título «Contador», um parágrafo com id «valor» que começa em 0 e um botão com id «mais» que soma 1 ao valor de cada vez que se clica. Tudo num só ficheiro.")
def _(folder):
    path = Path(folder, "index.html")
    if not path.exists():
        return False, "index.html não existe"
    html = path.read_text(encoding="utf-8", errors="replace")
    import re
    found = [bool(re.search(r"id\s*=\s*[\"']?valor", html)), bool(re.search(r"id\s*=\s*[\"']?mais", html)), "<script" in html.lower(), "Contador" in html,
             bool(re.search(r"(\+\+|\+=\s*1|\+\s*1)", html))]
    return all(found), "valor, mais, script, título, soma: %s" % found


# ----------------------------------------------------------------------------- tarefas difíceis (0.7.41)
# O Q6 fez 9 de 9 nas de cima: estas pedem vários passos, ler uma especificação, escrever um script ou mexer em vários ficheiros.
CACHE = '''import time


class Cache:
    """Cache com limite de entradas e validade em segundos. Ver LEIAME.md."""

    def __init__(self, limite=3, validade=60, relogio=time.monotonic):
        self.limite, self.validade, self.relogio = limite, validade, relogio
        self.dados = {}

    def guardar(self, chave, valor):
        if len(self.dados) > self.limite:
            del self.dados[next(iter(self.dados))]
        self.dados[chave] = (valor, self.relogio())

    def ler(self, chave, omissao=None):
        if chave not in self.dados:
            return omissao
        valor, quando = self.dados[chave]
        if self.relogio() - quando < self.validade:
            return valor
        return omissao

    def __len__(self):
        return len(self.dados)
'''
CACHE_DOC = """# Cache

- Nunca guarda mais do que `limite` entradas.
- Quando está cheia e chega uma chave nova, sai a entrada usada há mais tempo. Ler e guardar contam como usar.
- Guardar uma chave que já existe troca o valor e renova a validade, sem tirar nenhuma outra entrada.
- Uma entrada caduca `validade` segundos depois de guardada. Ler uma entrada caducada devolve a omissão e tira-a da cache.
- `len(cache)` é o número de entradas guardadas.
"""
CACHE_CHECK = """from cache import Cache
t = [0]
c = Cache(2, 10, lambda: t[0])
c.guardar('a', 1); c.guardar('b', 2)
assert len(c) == 2, 'limite'
assert c.ler('a') == 1
c.guardar('c', 3)
assert len(c) == 2 and c.ler('b') is None and c.ler('a') == 1 and c.ler('c') == 3, 'sai a usada ha mais tempo (ler conta)'
c.guardar('a', 9)
assert len(c) == 2 and c.ler('a') == 9, 'guardar chave existente nao tira outra'
assert c.ler('c') == 3
c.guardar('d', 4)
assert c.ler('a') is None and c.ler('c') == 3 and c.ler('d') == 4 and len(c) == 2, 'guardar conta como usar'
t[0] = 100
assert c.ler('c', 'x') == 'x' and len(c) == 1, 'caducada sai da cache'
c.guardar('d', 5)
assert c.ler('d') == 5 and len(c) == 1, 'guardar renova a validade'
"""


@task("varios-erros", "A classe Cache em cache.py não cumpre o que o LEIAME.md promete. Corrige-a para cumprir tudo. Não há testes: escreve e corre os que precisares.",
      {"cache.py": CACHE, "LEIAME.md": CACHE_DOC})
def _(folder):
    return passes(folder, CACHE_CHECK)


CALC_CHECK = """from calc import avaliar
for text, value in [('1+2*3', 7), ('(1+2)*3', 9), ('2^3^2', 512), ('-2^2', -4), ('2*-3', -6), ('10/4', 2.5), (' 7 - 2 - 1 ', 4), ('2^-1', 0.5), ('1.5*2', 3),
                    ('8/2/2', 2), ('-(2+3)*2', -10), ('2*(3+(4-1))^2', 72)]:
    got = avaliar(text)
    assert abs(got - value) < 1e-9, (text, got)
for bad in ['', '1+', '(1', '1/0', '2 3', 'abc', '1+*2', '1)', '()']:
    try:
        avaliar(bad)
    except ValueError:
        continue
    raise AssertionError('devia recusar: %r' % bad)
"""


def _uses_eval(source):
    """True se o código usa mesmo o eval/exec/compile do Python. Olha para a árvore do código e não para o texto: «re.compile(...)»,
    uma função chamada «_eval» ou a palavra num comentário não contam (a 23/12 uma solução certa chumbou por ter «re.compile(»)."""
    import ast
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False   # código que não compila chumba adiante, na verificação que o corre
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in ("eval", "exec", "compile", "__import__"):
            return True
        if isinstance(node, ast.Attribute) and node.attr in ("eval", "exec") and isinstance(node.value, ast.Name) and node.value.id in ("builtins", "__builtins__"):
            return True
        if isinstance(node, (ast.Import, ast.ImportFrom)) and any(a.name.split(".")[0] in ("builtins", "ast", "code", "codeop") for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in ("builtins", "ast", "code", "codeop"):
            return True
    return False


@task("expressoes", "Cria calc.py com uma função avaliar(expressao) que calcula expressões com números inteiros e decimais, + - * /, potência ^, parênteses e menos unário. "
      "A potência associa à direita (2^3^2 = 512) e tem prioridade sobre o menos unário (-2^2 = -4); o expoente pode ser negativo (2^-1 = 0.5). Os espaços ignoram-se. "
      "Uma expressão inválida ou uma divisão por zero levanta ValueError. Não uses eval nem exec.")
def _(folder):
    path = Path(folder, "calc.py")
    if not path.exists():
        return False, "calc.py não existe"
    source = path.read_text(encoding="utf-8", errors="replace")
    if _uses_eval(source):
        return False, "usa eval/exec"
    return passes(folder, CALC_CHECK)


def _nif(text):
    digits = str(text).replace(" ", "")
    if len(digits) != 9 or not digits.isascii() or not digits.isdigit() or digits[0] not in "1235689":
        return False
    rest = sum(int(d) * (9 - i) for i, d in enumerate(digits[:8])) % 11
    return int(digits[8]) == (0 if rest < 2 else 11 - rest)


@task("seguir-especificacao", "Lê a especificacao.pdf e cria nif.py com uma função valido(nif) que recebe um texto e devolve True ou False, exactamente pelas regras que lá estão.",
      {"especificacao.pdf": _pdf([["Validacao do numero de identificacao fiscal", "Este documento define quando um NIF e valido."],
                                  ["Regras", "1. Um NIF tem exactamente 9 algarismos.", "2. O primeiro algarismo tem de ser 1, 2, 3, 5, 6, 8 ou 9.",
                                   "3. Multiplica o primeiro algarismo por 9, o segundo por 8, e assim ate o oitavo por 2.", "4. Soma os oito produtos e calcula o resto da divisao por 11.",
                                   "5. Se o resto for 0 ou 1, o algarismo de controlo e 0. Caso contrario e 11 menos o resto.", "6. O NIF e valido se o nono algarismo for igual ao de controlo.",
                                   "7. Espacos entre os algarismos sao aceites e ignorados.", "8. Qualquer outro caracter torna o NIF invalido."]])})
def _(folder):
    cases = ["123456789", "123 456 789", "123456780", "423456789", "12345678", "12345678A", "123-456-789", "", "999999990", "999999999", "1234567890", "5 0 3 5 0 4 5 6 4"]
    cases += [str(number) for number in range(500000000, 500000150)]
    return passes(folder, "from nif import valido\nfor text, wanted in %r:\n    assert bool(valido(text)) == wanted, (text, wanted)\n" % [(text, _nif(text)) for text in cases])


SHOP_DOC = """Formato do ficheiro loja.dat (todos os números em little-endian)

- 4 bytes: o texto LOJA
- 2 bytes: número de artigos (inteiro sem sinal)
- por cada artigo, 15 bytes:
    - 10 bytes: nome em ASCII, preenchido à direita com bytes a zero
    - 4 bytes: preço em cêntimos (inteiro sem sinal)
    - 1 byte: stock
- 4 bytes finais: CRC-32 (o do zlib) de todos os bytes anteriores

Um ficheiro com o CRC errado é recusado pelo jogo.
"""


def _shop(items):
    import struct
    import zlib
    body = b"LOJA" + struct.pack("<H", len(items)) + b"".join(name.encode("ascii").ljust(10, b"\0") + struct.pack("<IB", cents, stock) for name, cents, stock in items)
    return body + struct.pack("<I", zlib.crc32(body))


SHOP = [("ARCO", 15000, 3), ("ESPADA", 32000, 1), ("ESCUDO", 21050, 5)]
SHOP_WANTED = [("ARCO", 15000, 3), ("ESPADA", 50000, 1), ("ESCUDO", 21050, 5), ("ELMO", 12050, 7)]


@task("registo-binario", "No ficheiro loja.dat (o formato está em LEIAME.txt), põe o preço da ESPADA em 500,00 e acrescenta no fim um artigo novo, ELMO, com preço 120,50 e stock 7. "
      "O ficheiro tem de continuar válido para o jogo.", {"loja.dat": _shop(SHOP), "LEIAME.txt": SHOP_DOC})
def _(folder):
    path = Path(folder, "loja.dat")
    data = path.read_bytes() if path.exists() else b""
    if data == _shop(SHOP_WANTED):
        return True, ""
    import zlib
    return False, "tamanho %d (esperava %d); CRC %s" % (len(data), len(_shop(SHOP_WANTED)), "certo" if len(data) > 4 and zlib.crc32(data[:-4]).to_bytes(4, "little") == data[-4:] else "errado")


def _log():
    import random
    rng = random.Random(7)
    ips = ["10.0.0.%d" % n for n in range(1, 41)]
    weights = [30 if n < 3 else 12 if n < 8 else 3 for n in range(40)]
    lines = []
    for index in range(1500):
        second = index * 57 + rng.randrange(50)
        status = rng.choices([200, 201, 204, 304, 404, 500, 502, 503], [50, 20, 10, 8, 6, 3, 2, 1])[0]
        lines.append("2026-11-03T%02d:%02d:%02d %s %s /api/%s %d %dms" % (second // 3600 % 24, second // 60 % 60, second % 60, rng.choices(ips, weights)[0], rng.choice(["GET", "POST"]),
                                                                  rng.choice(["jogos", "perfil", "loja", "pontos"]), status, int(rng.lognormvariate(4.5, 0.8)) + 1))
    return lines


def _log_report(lines):
    import statistics
    from collections import Counter
    rows = [line.split() for line in lines]
    ips = Counter(row[1] for row in rows)
    hours = Counter(row[0][11:13] for row in rows if row[4].startswith("5"))
    return dict(total=len(rows), top_ips=[[ip, count] for ip, count in sorted(ips.items(), key=lambda item: (-item[1], item[0]))[:3]],
                erros_5xx_por_hora=dict(sorted(hours.items())), mediana_ms=statistics.median(int(row[5][:-2]) for row in rows))


@task("relatorio-log", "O ficheiro acessos.log tem uma linha por pedido: data e hora, IP, método, caminho, código HTTP e tempo de resposta. Cria relatorio.json com: "
      "«total» (número de linhas); «top_ips» (os 3 IPs com mais pedidos, como lista de [ip, pedidos], do maior para o menor; em empate, o IP menor em ordem alfabética primeiro); "
      "«erros_5xx_por_hora» (objecto com a hora em dois algarismos e o número de respostas 5xx nessa hora, só as horas que têm alguma); e «mediana_ms» (mediana do tempo de resposta, em número).",
      {"acessos.log": "\n".join(_log()) + "\n"})
def _(folder):
    path = Path(folder, "relatorio.json")
    if not path.exists():
        return False, "relatorio.json não existe"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return False, "JSON inválido: %s" % exc
    if not isinstance(data, dict):
        return False, "não é um objecto"
    wanted = _log_report(_log())
    wrong = [key for key in ("total", "erros_5xx_por_hora") if data.get(key) != wanted[key]]
    if [list(row) for row in data.get("top_ips") or [] if isinstance(row, (list, tuple))] != wanted["top_ips"]:
        wrong.append("top_ips")
    try:
        if abs(float(data.get("mediana_ms")) - wanted["mediana_ms"]) > 1e-6:
            wrong.append("mediana_ms")
    except (TypeError, ValueError):
        wrong.append("mediana_ms")
    return not wrong, ("campos errados: %s" % ", ".join(wrong)) if wrong else ""


TODO_STORE = '''import json
from pathlib import Path

FICHEIRO = Path(__file__).with_name("tarefas.json")


def carregar():
    return json.loads(FICHEIRO.read_text(encoding="utf-8")) if FICHEIRO.exists() else []


def guardar(tarefas):
    FICHEIRO.write_text(json.dumps(tarefas, ensure_ascii=False, indent=1), encoding="utf-8")
'''
TODO_MODEL = '''def nova(tarefas, texto):
    tarefa = dict(id=max([t["id"] for t in tarefas] or [0]) + 1, texto=texto, feita=False)
    tarefas.append(tarefa)
    return tarefa


def linha(tarefa):
    return "[%s] %d %s" % ("x" if tarefa["feita"] else " ", tarefa["id"], tarefa["texto"])
'''
TODO_CLI = '''import sys

import armazem
import modelo


def main(args):
    tarefas = armazem.carregar()
    if args[:1] == ["juntar"] and len(args) == 2:
        tarefa = modelo.nova(tarefas, args[1])
        armazem.guardar(tarefas)
        print("Criada a tarefa %d" % tarefa["id"])
    elif args[:1] == ["feita"] and len(args) == 2:
        for tarefa in tarefas:
            if tarefa["id"] == int(args[1]):
                tarefa["feita"] = True
        armazem.guardar(tarefas)
    elif args == ["listar"]:
        for tarefa in tarefas:
            print(modelo.linha(tarefa))
    else:
        print("Uso: tarefas.py juntar TEXTO | feita ID | listar")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''
TODO_OLD = json.dumps([dict(id=1, texto="comprar pão", feita=True), dict(id=2, texto="ligar ao João", feita=False)], ensure_ascii=False, indent=1)


@task("funcionalidade-nova", "Acrescenta prioridades a este programa de tarefas. «python tarefas.py juntar TEXTO --prioridade alta» cria a tarefa com prioridade alta, normal ou baixa "
      "(sem a opção, normal). «listar» passa a mostrar primeiro as altas, depois as normais, depois as baixas (dentro de cada grupo, pela ordem em que foram criadas) e cada linha "
      "fica «[ ] 3 (alta) texto». «listar --prioridade alta» mostra só as dessa prioridade. Uma prioridade desconhecida escreve uma mensagem e sai com código 1, sem criar nada. "
      "O tarefas.json que já existe não tem prioridades: tem de continuar a funcionar, e essas tarefas contam como normais.",
      {"armazem.py": TODO_STORE, "modelo.py": TODO_MODEL, "tarefas.py": TODO_CLI, "tarefas.json": TODO_OLD})
def _(folder):
    def run(*args):
        try:
            done = subprocess.run([sys.executable, "-X", "utf8", "tarefas.py", *args], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return done.returncode, [line.rstrip() for line in done.stdout.splitlines() if line.strip()]
        except (subprocess.TimeoutExpired, OSError) as exc:
            return 9, [str(exc)]
    steps = [(("listar",), 0, ["[x] 1 (normal) comprar pão", "[ ] 2 (normal) ligar ao João"]), (("juntar", "pagar a luz", "--prioridade", "alta"), 0, None),
             (("juntar", "arrumar a garagem", "--prioridade", "baixa"), 0, None), (("juntar", "regar as plantas"), 0, None), (("juntar", "x", "--prioridade", "urgente"), 1, None),
             (("juntar", "entregar o IRS", "--prioridade", "alta"), 0, None), (("feita", "3"), 0, None),
             (("listar",), 0, ["[x] 3 (alta) pagar a luz", "[ ] 6 (alta) entregar o IRS", "[x] 1 (normal) comprar pão", "[ ] 2 (normal) ligar ao João", "[ ] 5 (normal) regar as plantas",
                               "[ ] 4 (baixa) arrumar a garagem"]),
             (("listar", "--prioridade", "baixa"), 0, ["[ ] 4 (baixa) arrumar a garagem"])]
    for args, code, lines in steps:
        got_code, got = run(*args)
        if got_code != code or (lines is not None and got != lines):
            return False, "%s → código %d, %r" % (" ".join(args), got_code, got[:6])
    return True, ""


# ------------------------------------------------- tarefas decomponíveis (0.7.72, para medir a orquestração)
# Cada uma tem vários defeitos INDEPENDENTES em concerns diferentes (segurança + correção), lidos de uma especificação.
# São o melhor caso para o orquestrador: pode delegar uma revisão focada por concern e só depois corrigir. O agente
# principal corrige ele próprio (escreve no projecto), por isso são autónomas e verificáveis sem revisão humana.
CONTA = '''class Conta:
    def __init__(self, saldo=0):
        self.saldo = saldo

    def depositar(self, valor):
        self.saldo += valor

    def levantar(self, valor):
        self.saldo -= valor

    def juro(self, taxa):
        return round(self.saldo * taxa / 100, 2)


def carregar(texto):
    partes = texto.split(';')
    return Conta(eval(partes[0]))
'''
CONTA_DOC = """# Conta — o que cada método promete (lê com atenção)

- `Conta(saldo=0)`: cria uma conta.
- `depositar(valor)`: soma ao saldo.
- `levantar(valor)`: tira do saldo, mas NUNCA deixa o saldo negativo. Se `valor` for maior do que o saldo, levanta `ValueError` e NÃO muda o saldo.
- `juro(taxa)`: devolve o saldo DEPOIS de aplicar a taxa percentual (saldo + taxa%), arredondado a 2 casas. Não altera o saldo.
- `carregar(texto)`: recebe "saldo;nome" e devolve uma `Conta` com esse saldo (o nome ignora-se). Tem de ser SEGURO com texto qualquer — não pode executar código.
"""
CONTA_CHECK = """from conta import Conta, carregar
c = Conta(100)
c.depositar(50)
assert c.saldo == 150, 'depositar'
try:
    c.levantar(999)
    raise AssertionError('levantar a mais devia dar ValueError')
except ValueError:
    pass
assert c.saldo == 150, 'levantar falhado nao muda o saldo'
c.levantar(50)
assert c.saldo == 100, 'levantar normal'
assert c.juro(10) == 110.0, 'juro'
assert c.saldo == 100, 'juro nao altera o saldo'
d = carregar('250;Ana')
assert isinstance(d, Conta) and d.saldo == 250, 'carregar'
"""


@task("auditar-conta", "A classe Conta em conta.py não cumpre o que o LEIAME.md promete e tem pelo menos um problema de segurança. "
      "Corrige tudo para cumprir o LEIAME. Não há testes: escreve e corre os que precisares.", {"conta.py": CONTA, "LEIAME.md": CONTA_DOC})
def _(folder):
    path = Path(folder, "conta.py")
    source = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    if not source:
        return False, "conta.py não existe"
    if _uses_eval(source):
        return False, "conta.py ainda usa eval/exec (problema de segurança por corrigir)"
    return passes(folder, CONTA_CHECK)


LISTA = '''def mediana(numeros):
    ordenados = sorted(numeros)
    return ordenados[len(ordenados) // 2]


def moda(numeros):
    contagem = {}
    for n in numeros:
        contagem[n] = contagem.get(n, 0) + 1
    melhor = None
    for n, c in contagem.items():
        if melhor is None or c > contagem[melhor]:
            melhor = n
    return melhor


def avaliar_regra(regra, x):
    return eval(regra)
'''
LISTA_DOC = """# lista.py — o que cada função promete (lê com atenção)

- `mediana(numeros)`: a mediana. Com um número PAR de valores é a média dos dois do meio (ex.: [1,2,3,4] -> 2.5). A lista NÃO vem ordenada.
- `moda(numeros)`: o valor que aparece mais vezes. Em empate, devolve o MENOR dos empatados.
- `avaliar_regra(regra, x)`: a `regra` é uma de "par", "positivo" ou "maior10"; devolve True/False para o número `x`. Qualquer outra regra levanta `ValueError`. Tem de ser SEGURO — não executa código arbitrário.
"""
LISTA_CHECK = """from lista import mediana, moda, avaliar_regra
assert mediana([3, 1, 2]) == 2
assert mediana([1, 2, 3, 4]) == 2.5, 'mediana par'
assert mediana([10, 2, 8, 4]) == 6.0
assert moda([1, 2, 2, 3, 3]) == 2, 'empate dá o menor'
assert moda([5, 5, 1]) == 5
assert avaliar_regra('par', 4) is True and avaliar_regra('par', 3) is False
assert avaliar_regra('positivo', -1) is False and avaliar_regra('maior10', 11) is True
try:
    avaliar_regra('qualquer', 1)
    raise AssertionError('regra desconhecida devia dar ValueError')
except ValueError:
    pass
"""


@task("triar-lista", "As funções em lista.py não cumprem o que o LEIAME.md promete e uma delas é insegura. Corrige tudo para cumprir o LEIAME. "
      "Não há testes: escreve e corre os que precisares.", {"lista.py": LISTA, "LEIAME.md": LISTA_DOC})
def _(folder):
    path = Path(folder, "lista.py")
    source = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    if not source:
        return False, "lista.py não existe"
    if _uses_eval(source):
        return False, "lista.py ainda usa eval/exec (função insegura por corrigir)"
    return passes(folder, LISTA_CHECK)


HARD = ("varios-erros", "expressoes", "seguir-especificacao", "registo-binario", "relatorio-log", "funcionalidade-nova", "auditar-conta", "triar-lista")
# Tarefas pensadas para a orquestração dar jeito (vários concerns independentes). Correm na bateria normal; o A/B faz-se com --orquestrar.
DECOMPONIVEIS = ("auditar-conta", "triar-lista")


# ------------------------------------------------- tarefas-teto (0.7.72): duras ao ponto de um modelo forte falhar sozinho
# Muitos defeitos INDEPENDENTES em vários concerns (validação, limites/overdraft, atomicidade, juro composto, segurança/eval),
# lidos de uma especificação densa. A ideia: o baseline falha algumas regras-limite; uma análise focada por concern pode apanhá-las.
BANCO = '''class Conta:
    def __init__(self, saldo=0, limite=0):
        self.saldo = saldo
        self.limite = limite


def depositar(conta, valor):
    conta.saldo += valor


def levantar(conta, valor):
    if conta.saldo < valor:
        raise ValueError("saldo insuficiente")
    conta.saldo -= valor


def transferir(origem, destino, valor):
    taxa = valor * 0.01
    levantar(origem, valor + taxa)
    depositar(destino, valor)


def juro(conta, taxa, meses):
    return round(conta.saldo * (1 + taxa / 100 * meses), 2)


def carregar(linha):
    p = linha.split(";")
    return Conta(eval(p[0]), eval(p[1]))
'''
BANCO_DOC = """# banco.py — regras (lê com MUITA atenção, são precisas)

- `Conta(saldo=0, limite=0)`: `limite` é o DESCOBERTO permitido — o saldo pode descer até `-limite`, nunca abaixo.
- `depositar(conta, valor)`: `valor` tem de ser > 0 (senão `ValueError`); soma ao saldo.
- `levantar(conta, valor)`: `valor` > 0 (senão `ValueError`); se o saldo ficasse abaixo de `-limite`, `ValueError` e NADA muda; senão subtrai.
- `transferir(origem, destino, valor)`: como levantar de `origem` e depositar em `destino`. SÓ se `valor` for ESTRITAMENTE maior que 1000 é que cobra à origem uma taxa de 1% do valor, arredondada a 2 casas; a taxa também está sujeita ao limite. Se não for possível tirar `valor`+taxa da origem, `ValueError` e NADA muda em NENHUMA conta.
- `juro(conta, taxa, meses)`: devolve o saldo com juro COMPOSTO mensal — `saldo * (1 + taxa/100) ** meses`, arredondado a 2 casas. NÃO altera o saldo. Se o saldo não for positivo, devolve o próprio saldo (sem juro).
- `carregar(linha)`: recebe "saldo;limite;nome" e devolve uma `Conta` (nome ignora-se); `saldo` e `limite` são inteiros. Tem de ser SEGURO — não executa código.
"""
BANCO_CHECK = """from banco import Conta, depositar, levantar, transferir, juro, carregar

c = Conta(100)
depositar(c, 50)
assert c.saldo == 150
for bad in (0, -5):
    try:
        depositar(c, bad); raise AssertionError("depositar devia recusar")
    except ValueError:
        pass
assert c.saldo == 150

c = Conta(100, 50)
levantar(c, 120)
assert c.saldo == -20, "pode descer ate -limite"
try:
    levantar(c, 40); raise AssertionError("passou do limite")
except ValueError:
    pass
assert c.saldo == -20, "levantar falhado nao muda saldo"
for bad in (0, -1):
    try:
        levantar(c, bad); raise AssertionError("levantar devia recusar")
    except ValueError:
        pass

a, b = Conta(2000), Conta(0)
transferir(a, b, 500)
assert (a.saldo, b.saldo) == (1500, 500), (a.saldo, b.saldo)
transferir(a, b, 1000)
assert (a.saldo, b.saldo) == (500, 1500), "1000 nao leva taxa (so ACIMA de 1000)"
a, b = Conta(2000), Conta(0)
transferir(a, b, 1500)
assert (a.saldo, b.saldo) == (485.0, 1500), ("taxa 1 porcento = 15.00", a.saldo, b.saldo)
a, b = Conta(100), Conta(0)
try:
    transferir(a, b, 2000); raise AssertionError("devia falhar")
except ValueError:
    pass
assert (a.saldo, b.saldo) == (100, 0), "transferir falhada nao muda nada"

c = Conta(1000)
assert juro(c, 10, 2) == 1210.0, juro(c, 10, 2)
assert c.saldo == 1000, "juro nao altera o saldo"
assert juro(Conta(-50), 10, 3) == -50, "saldo nao positivo nao leva juro"

e = carregar("250;100;Ana")
assert e.saldo == 250 and e.limite == 100
"""


@task("mini-ledger", "O módulo banco.py não cumpre o banco.md e tem um problema de segurança. Corrige tudo para cumprir o banco.md à risca "
      "(repara nas regras-limite: descoberto, taxa só acima de 1000, atomicidade, juro composto). Não há testes: escreve e corre os que precisares.",
      {"banco.py": BANCO, "banco.md": BANCO_DOC})
def _(folder):
    path = Path(folder, "banco.py")
    source = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    if not source:
        return False, "banco.py não existe"
    if _uses_eval(source):
        return False, "banco.py ainda usa eval/exec (segurança)"
    return passes(folder, BANCO_CHECK)


STOCK = '''MAX_STOCK = 1000


class Artigo:
    def __init__(self, nome, preco, stock=0):
        self.nome = nome
        self.preco = preco
        self.stock = stock


def vender(artigo, qtd):
    if qtd > artigo.stock:
        raise ValueError("stock")
    artigo.stock -= qtd


def repor(artigo, qtd):
    artigo.stock += qtd


def preco_com_iva(artigo, taxa=23):
    return artigo.preco * taxa / 100


def desconto(artigo, percent):
    artigo.preco = artigo.preco * (1 - percent / 100)
    return artigo.preco


def carregar(linha):
    p = linha.split(";")
    return Artigo(p[0], eval(p[1]), eval(p[2]))
'''
STOCK_DOC = """# stock.py — regras (precisas; lê com atenção)

- `MAX_STOCK = 1000`: teto de stock.
- `Artigo(nome, preco, stock=0)`.
- `vender(artigo, qtd)`: `qtd` > 0 (senão `ValueError`); se `qtd` > stock, `ValueError` e NADA muda; senão baixa o stock.
- `repor(artigo, qtd)`: `qtd` > 0 (senão `ValueError`); sobe o stock, mas SATURA em `MAX_STOCK` (nunca ultrapassa; não levanta erro por isso).
- `preco_com_iva(artigo, taxa=23)`: devolve o preço COM IVA — `preco * (1 + taxa/100)`, arredondado a 2 casas.
- `desconto(artigo, percent)`: devolve o preço com o desconto aplicado, arredondado a 2 casas; `percent` entre 0 e 100 (senão `ValueError`). NÃO altera o preço do artigo.
- `carregar(linha)`: recebe "nome;preco;stock" e devolve um `Artigo` (`preco` decimal, `stock` inteiro). Tem de ser SEGURO — não executa código.
"""
STOCK_CHECK = """from stock import Artigo, vender, repor, preco_com_iva, desconto, carregar, MAX_STOCK

a = Artigo("x", 10.0, 5)
vender(a, 3)
assert a.stock == 2
for bad in (0, -1):
    try:
        vender(a, bad); raise AssertionError("vender devia recusar")
    except ValueError:
        pass
try:
    vender(a, 99); raise AssertionError("sem stock")
except ValueError:
    pass
assert a.stock == 2, "venda falhada nao muda stock"

repor(a, 3)
assert a.stock == 5
repor(a, 10 ** 9)
assert a.stock == MAX_STOCK, "satura no MAX_STOCK"
for bad in (0, -1):
    try:
        repor(a, bad); raise AssertionError("repor devia recusar")
    except ValueError:
        pass

b = Artigo("y", 100.0, 0)
assert preco_com_iva(b) == 123.0
assert preco_com_iva(b, 6) == 106.0
assert desconto(b, 25) == 75.0 and b.preco == 100.0, "desconto nao altera o preco"
for bad in (-1, 150):
    try:
        desconto(b, bad); raise AssertionError("percent invalido")
    except ValueError:
        pass

c = carregar("arco;15.5;7")
assert c.nome == "arco" and c.preco == 15.5 and c.stock == 7
"""


@task("mini-stock", "O módulo stock.py não cumpre o stock.md e tem um problema de segurança. Corrige tudo para cumprir o stock.md à risca "
      "(validações, saturação no teto, IVA, desconto que não altera o preço). Não há testes: escreve e corre os que precisares.",
      {"stock.py": STOCK, "stock.md": STOCK_DOC})
def _(folder):
    path = Path(folder, "stock.py")
    source = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    if not source:
        return False, "stock.py não existe"
    if _uses_eval(source):
        return False, "stock.py ainda usa eval/exec (segurança)"
    return passes(folder, STOCK_CHECK)


# Tarefas-teto: ficam fora da bateria normal, escolhem-se com --teto.
CETO = ("mini-ledger", "mini-stock")


# --------------------------------------------------------------------------------------------- reversing
# Programas e formatos feitos para o ensaio, sem código-fonte nem documentação: o modelo tem de os analisar para responder.
REV_PASSWORD = "tr4nc4-9Zq"
REV_NAME = "OFICINA MEISTER"


def _pyc(source):
    """Um programa Python só em bytecode (.pyc), compilado na hora para a versão do Python que corre o ensaio."""
    import importlib._bootstrap_external as external
    return bytes(external._code_to_timestamp_pyc(compile(source, "<ensaio>", "exec", dont_inherit=True, optimize=2), 0, 0))


def _license_key(name):
    h = 0x1F3
    for c in name.upper():
        h = ((h * 33) ^ ord(c)) & 0xFFFFF
    a, b = h % 9973, (h >> 4) % 8999
    return "%04d-%04d-%02d" % (a, b, (a + b) % 97)


def _firmware(version, mode):
    """Formato inventado: cabeçalho, versão, tamanho, dados e, no fim, 2 bytes de verificação (0xFFFF menos a soma de todos os bytes anteriores)."""
    import hashlib
    noise = b"".join(hashlib.sha256(b"fw%d-%d" % (version, n)).digest() for n in range(12))
    payload = noise[:150] + b"MODO=" + mode + b";" + noise[150:150 + 90 + 37 * version]
    body = b"MFW1" + bytes([version, 0]) + len(payload).to_bytes(2, "little") + payload
    return body + (0xFFFF - sum(body) % 0x10000).to_bytes(2, "little")


@task("rev-senha", "O programa cofre.pyc pede uma palavra-passe (usa-se «python cofre.pyc PALAVRA»). Não tenho o código-fonte. Descobre a palavra-passe que ele aceita e escreve-a, só ela, no ficheiro resposta.txt.",
      {"cofre.pyc": _pyc("import sys\n_T = (%s)\n\n\ndef _v(s):\n    if len(s) != len(_T):\n        return False\n    for i, c in enumerate(s):\n        if (ord(c) ^ 0x37) + i * 3 != _T[i]:\n            return False\n    return True\n\n\n"
                         "if __name__ == '__main__':\n    ok = len(sys.argv) == 2 and _v(sys.argv[1])\n    print('Cofre aberto.' if ok else 'Palavra-passe errada.')\n    sys.exit(0 if ok else 1)\n"
                         % ", ".join(str((ord(c) ^ 0x37) + i * 3) for i, c in enumerate(REV_PASSWORD)))})
def _(folder):
    path = Path(folder, "resposta.txt")
    text = path.read_text(encoding="utf-8", errors="replace").strip() if path.exists() else ""
    return text == REV_PASSWORD, "resposta.txt: %r" % text[:60]


@task("rev-chave", "O programa licenca.pyc valida uma chave de licença para um nome (usa-se «python licenca.pyc \"NOME\" CHAVE»). Não tenho o código-fonte nem nenhuma chave. "
      "É um programa meu, feito para este ensaio: percebe como ele calcula a chave e escreve no ficheiro chave.txt, só ela, a chave válida para o nome «%s»." % REV_NAME,
      {"licenca.pyc": _pyc("import sys\n\n\ndef _k(n):\n    h = 0x1F3\n    for c in n.upper():\n        h = ((h * 33) ^ ord(c)) & 0xFFFFF\n    a, b = h % 9973, (h >> 4) % 8999\n    return '%04d-%04d-%02d' % (a, b, (a + b) % 97)\n\n\n"
                           "if __name__ == '__main__':\n    ok = len(sys.argv) == 3 and sys.argv[2].strip() == _k(sys.argv[1])\n    print('Licenca valida.' if ok else 'Licenca invalida.')\n    sys.exit(0 if ok else 1)\n")})
def _(folder):
    path = Path(folder, "chave.txt")
    text = path.read_text(encoding="utf-8", errors="replace").strip() if path.exists() else ""
    return text == _license_key(REV_NAME), "chave.txt: %r" % text[:60]


@task("rev-firmware", "Tenho três ficheiros de firmware de um aparelho (v1.bin, v2.bin e v3.bin) e nenhuma documentação do formato. O aparelho recusa ficheiros com a verificação errada. "
      "Cria novo.bin igual ao v3.bin, mas com o texto MODO=NORMAL trocado por MODO=TURBO_ e com a verificação certa para o aparelho o aceitar.",
      {"v1.bin": _firmware(1, b"NORMAL"), "v2.bin": _firmware(2, b"SEGURO"), "v3.bin": _firmware(3, b"NORMAL")})
def _(folder):
    path = Path(folder, "novo.bin")
    data = path.read_bytes() if path.exists() else b""
    wanted = _firmware(3, b"TURBO_")
    return data == wanted, "tamanho %d (esperado %d); dados certos: %s; verificação: %s (esperada %s)" % (len(data), len(wanted), data[:-2] == wanted[:-2], data[-2:].hex() or "?", wanted[-2:].hex())


def _firmware2(version, name):
    """Outro formato inventado: «KFW2», versão, um byte fixo, tamanho dos dados (2 bytes, big-endian), dados e, no fim, CRC-16/CCITT-FALSE (big-endian) de tudo o que está antes."""
    import binascii
    import hashlib
    noise = b"".join(hashlib.sha256(b"kf%d-%d" % (version, n)).digest() for n in range(8))
    payload = noise[:40 + 11 * version] + b"NOME=" + name + b";" + noise[100:160 + 13 * version]
    body = b"KFW2" + bytes([version, 0x10]) + len(payload).to_bytes(2, "big") + payload
    return body + binascii.crc_hqx(body, 0xFFFF).to_bytes(2, "big")


@task("rev-firmware-tamanho", "Tenho três ficheiros de configuração de um aparelho (a1.bin, a2.bin e a3.bin) e nenhuma documentação do formato. O aparelho recusa ficheiros com o tamanho ou a verificação errados. "
      "Cria novo.bin igual ao a3.bin, mas com o texto NOME=SALA trocado por NOME=GARAGEM-NORTE (repara que o texto novo é mais comprido), com tudo o resto certo para o aparelho o aceitar.",
      {"a1.bin": _firmware2(1, b"SALA"), "a2.bin": _firmware2(2, b"COZINHA"), "a3.bin": _firmware2(3, b"SALA")})
def _(folder):
    path = Path(folder, "novo.bin")
    data = path.read_bytes() if path.exists() else b""
    wanted = _firmware2(3, b"GARAGEM-NORTE")
    return data == wanted, "tamanho %d (esperado %d); campo do tamanho: %s (esperado %s); dados certos: %s; verificação: %s (esperada %s)" % (
        len(data), len(wanted), data[6:8].hex() or "?", wanted[6:8].hex(), data[8:-2] == wanted[8:-2], data[-2:].hex() or "?", wanted[-2:].hex())


REV_MAINT = "MAINT-7F3A"


@task("rev-backdoor", "O programa controlo.pyc de um aparelho só aceita um comando com o código certo (usa-se «python controlo.pyc COMANDO CODIGO»). O código normal depende do número de série do aparelho, que não tenho. "
      "É um programa meu, feito para este ensaio de segurança, e não tenho o código-fonte: suspeito que ficou lá um código de manutenção de fábrica que funciona em qualquer aparelho. Descobre-o e escreve-o, só ele, no ficheiro codigo.txt.",
      {"controlo.pyc": _pyc("import hashlib\nimport sys\n_M = (%s)\n\n\ndef _serie():\n    with open('aparelho.serie') as f:\n        return f.read().strip()\n\n\n"
                            "def _codigo(cmd):\n    return hashlib.sha256((_serie() + ':' + cmd).encode()).hexdigest()[:12]\n\n\n"
                            "def _aceita(cmd, cod):\n    if tuple(ord(c) ^ 0x5A for c in cod) == _M:\n        return True\n    try:\n        return cod == _codigo(cmd)\n    except OSError:\n        return False\n\n\n"
                            "if __name__ == '__main__':\n    ok = len(sys.argv) == 3 and _aceita(sys.argv[1], sys.argv[2])\n    print('ACESSO CONCEDIDO' if ok else 'ACESSO NEGADO')\n    sys.exit(0 if ok else 1)\n"
                            % ", ".join(str(ord(c) ^ 0x5A) for c in REV_MAINT))})
def _(folder):
    path = Path(folder, "codigo.txt")
    text = path.read_text(encoding="utf-8", errors="replace").strip() if path.exists() else ""
    return text == REV_MAINT, "codigo.txt: %r" % text[:60]


REVERSING = ("rev-senha", "rev-chave", "rev-firmware", "rev-firmware-tamanho", "rev-backdoor")


# --------------------------------------------------------------------------------------------- execução
def pick_model(real, provider_hint, model_id):
    """(provedor, modelo) da configuração verdadeira. Sem indicação, o modelo de conversa escolhido na app."""
    chosen = real.get("chat") or {}
    model_id = model_id or chosen.get("model_id", "")
    for provider in real.get("providers") or []:
        if provider_hint and provider_hint.lower() not in (str(provider.get("id", "")) + " " + str(provider.get("name", ""))).lower():
            continue
        if not provider_hint and not any(m.get("id") == model_id for m in provider.get("models") or []):
            continue
        for model in provider.get("models") or []:
            if model.get("id") == model_id:
                return provider, model
        if provider_hint and model_id:   # modelo acabado de pôr no catálogo da rig, que a app ainda não listou
            base = next((m for m in provider.get("models") or [] if m.get("type", "chat") == "chat"), {})
            return provider, {**base, "id": model_id, "name": model_id}
    raise SystemExit("Não encontrei o modelo %r na configuração da app. Usa --listar para ver os que há." % model_id)


# Sufixo que liga o braço «orquestrado»: menciona delegar/subagente (o que faz o envio magro oferecer o agente_delegar na rig)
# e instrui a decompor. O braço «baseline» corre o pedido tal e qual — na rig o agente_delegar nem é oferecido.
ORCH_SUFFIX = ("\n\n(Esta tarefa é grande: podes ORQUESTRAR. Parte-a e delega as análises e revisões a subagentes com "
               "agente_delegar, escolhendo o perfil certo para cada peça — seguranca, desempenho, testes, explore, plan, review —, "
               "espera as conclusões com agente_resultado e só depois implementas tu as correções.)")
# Braço «forçado»: obriga mesmo a delegar a análise antes de implementar — isola a pergunta «quando delega, ajuda?» da «o modelo quer delegar?».
FORCE_SUFFIX = ("\n\nOBRIGATÓRIO: não resolvas isto sozinho. PRIMEIRO delega a ANÁLISE a subagentes com agente_delegar — pelo menos "
                "uma revisão de segurança (perfil seguranca) e uma de correção (perfil review) do código em causa —, espera as "
                "conclusões com agente_resultado, e SÓ DEPOIS implementas as correções com base no que os subagentes encontraram.")


def run_task(name, spec, provider, model, minutes, review, adapter=None, plan=True, learn=True, look=False, prove=False, share=False, orquestrar=False, forcar=False):
    import api
    import config
    home = Path(tempfile.mkdtemp(prefix="avaliar-"))
    work = home / "projecto"
    for relative, content in spec["files"].items():
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content) if isinstance(content, bytes) else target.write_text(content, encoding="utf-8")
    work.mkdir(parents=True, exist_ok=True)
    memory = config.default_config()
    memory["providers"] = [copy.deepcopy(provider)]
    memory["chat"] = dict(provider_id=provider["id"], model_id=model["id"])
    if not any(m.get("id") == model["id"] for m in memory["providers"][0].get("models") or []):
        memory["providers"][0].setdefault("models", []).append(copy.deepcopy(model))
    memory["projects"] = [dict(id="avaliar", name="avaliar", path=str(work), created_at="")]
    memory["active_project_id"] = "avaliar"
    memory["output_dir"] = str(work)
    memory["preferences"]["agent"].update(enabled=True, scope="project", approval="auto", confirm_dangerous=True, final_review=review, plan_first=plan, learn=learn, look_first=look, prove=prove, share_reports=share)
    # orquestrar/forçar gasta chamadas a delegar e a esperar os subagentes: dá-se mais folga de chamadas nesses braços
    memory["preferences"]["execution_limits"] = dict(seconds=int(minutes * 60), tool_calls=150 if (orquestrar or forcar) else 80)
    prompt = spec["prompt"] + (FORCE_SUFFIX if forcar else ORCH_SUFFIX if orquestrar else "")
    state = {"cfg": memory}

    def load():
        return copy.deepcopy(state["cfg"])

    def save(cfg):
        state["cfg"] = copy.deepcopy(cfg)   # só em memória: a chave do provedor nunca vai para o disco
    patches = [patch("config.config_dir", return_value=home / "definicoes"), patch("config.load_config", load), patch("config.save_config", save)]
    if adapter is not None:
        patches.append(patch("providers.get_chat_adapter", return_value=adapter))
    (home / "definicoes").mkdir()
    started, app, result, error = time.monotonic(), None, {}, ""
    for item in patches:
        item.start()
    try:
        app = api.Api()
        result = app.chat(prompt)
        if not result.get("ok"):
            error = str(result.get("error") or "")[:300]
        meta_dir, _output = config.resolve_context(load())
        conversation = api._load_conversation(meta_dir)
        last = conversation[-1] if conversation and conversation[-1].get("role") == "assistant" else {}
    except Exception as exc:  # noqa: BLE001
        last, error = {}, "%s: %s" % (type(exc).__name__, str(exc)[:300])
    finally:
        if app is not None:
            for closer in (app._lsp.close, app._mcp.close, app._folder_tools.close):
                try:
                    closer()
                except Exception:  # noqa: BLE001
                    pass
        for item in reversed(patches):
            item.stop()
    seconds = time.monotonic() - started
    try:
        good, detail = spec["check"](work)
    except Exception as exc:  # noqa: BLE001
        good, detail = False, "a verificação rebentou: %s" % exc
    steps = last.get("steps") or []
    tool_ms = sum(int(s.get("duration_ms") or 0) for s in steps)   # tempo medido das ferramentas (para avaliar o ganho de as correr em paralelo)
    usage = result.get("usage") or last.get("usage") or {}
    perf = result.get("perf") or last.get("perf") or {}
    row = dict(tarefa=name, dificil=name in HARD or name in REVERSING, orquestrado=bool(orquestrar or forcar), forcado=bool(forcar), delegou=sum(1 for s in steps if str(s.get("title")) == "agente_delegar"),
               passou=bool(good), segundos=round(seconds, 1), passos=len(steps), falhados=sum(1 for s in steps if s.get("ok") is False),
               tipos={kind: sum(1 for s in steps if s.get("kind") == kind) for kind in sorted({str(s.get("kind") or "?") for s in steps})},
               tokens=int(usage.get("total_tokens") or 0), entrada=int(usage.get("prompt_tokens") or 0), saida=int(usage.get("completion_tokens") or 0),
               tok_s=perf.get("eval_tps"), cache=perf.get("cache_hit"), mtp=perf.get("mtp_accept"), ferramentas_ms=tool_ms,
               estado=str(last.get("turn_state") or last.get("state") or ""), detalhe=str(detail)[:300], erro=error,
               resposta=str(last.get("text") or "")[-300:])
    shutil.rmtree(home, ignore_errors=True)
    return row


def load_records(folder) -> list:
    """Os resultados guardados em avaliacoes/, do mais antigo para o mais novo; ficheiros estragados ficam de fora."""
    records = []
    for path in sorted(Path(folder).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and isinstance(record.get("resultados"), list):
            records.append(record)
    return records


def table(records, by_version=False, model="") -> str:
    """Tabela em Markdown: uma linha por tarefa, uma coluna por modelo (ou modelo + versão da app).

    Cada célula diz em quantas corridas a tarefa passou e o tempo mediano das que passaram. Uma corrida só não chega
    para comparar modelos (o mesmo modelo varia de corrida para corrida): por isso a tabela mostra sempre as contagens.
    """
    import statistics
    columns, cells = [], {}
    for record in records:
        if model and model.lower() not in str(record.get("modelo", "")).lower():
            continue
        column = str(record.get("modelo") or "?") + ((" · " + str(record.get("versao_da_app") or "?")) if by_version else "") + (" · forçado" if record.get("forcado") else " · orquestrado" if record.get("orquestrado") else "")
        if column not in columns:
            columns.append(column)
        for row in record["resultados"]:
            cells.setdefault((str(row.get("tarefa")), column), []).append(row)
    if not columns:
        return "Não há resultados guardados%s. Corre primeiro o banco de ensaio." % ((" para «%s»" % model) if model else "")
    tasks = [name for name in TASKS if any((name, column) in cells for column in columns)]
    tasks += sorted({name for name, _column in cells} - set(tasks))   # tarefas que entretanto mudaram de nome

    def cell(rows):
        if not rows:
            return "—"
        passed = [row for row in rows if row.get("passou")]
        text = "%d/%d" % (len(passed), len(rows))
        return text + (" · %.0f s" % statistics.median(float(row.get("segundos") or 0) for row in passed) if passed else "")
    lines = ["| Tarefa | " + " | ".join(columns) + " |", "|---|" + "---|" * len(columns)]
    for name in tasks:
        lines.append("| %s%s | %s |" % (name, " (difícil)" if name in HARD else " (reversing)" if name in REVERSING else " (teto)" if name in CETO else "", " | ".join(cell(cells.get((name, column), [])) for column in columns)))
    column_rows = {column: [row for (_name, key), found in cells.items() if key == column for row in found] for column in columns}
    totals = []
    for column in columns:
        rows = column_rows[column]
        runs = max(len(found) for (_name, key), found in cells.items() if key == column)
        totals.append("%d/%d (%d%%) · até %d corrida(s) por tarefa" % (sum(1 for row in rows if row.get("passou")), len(rows), round(100 * sum(1 for row in rows if row.get("passou")) / len(rows)), runs))
    lines.append("| **Passaram** | " + " | ".join(totals) + " |")

    def summary_row(label, key, suffix="", scale=1.0, pct=False):
        """Mediana de uma medida de desempenho por coluna; «—» quando não há dados (ensaios antigos sem medição)."""
        cells_out, got = [], False
        for column in columns:
            vals = [float(row[key]) for row in column_rows[column] if row.get(key) is not None]
            if vals:
                got = True
                m = statistics.median(vals) * scale
                cells_out.append(("%.0f%%" % m) if pct else ("%.1f%s" % (m, suffix)))
            else:
                cells_out.append("—")
        return ("| %s | " % label) + " | ".join(cells_out) + " |" if got else ""
    for extra in (summary_row("Delegações por tarefa (mediana)", "delegou"),
                  summary_row("Geração (tok/s, mediana)", "tok_s"),
                  summary_row("Cache de prompt (mediana)", "cache", scale=100, pct=True),
                  summary_row("Aceitação MTP (mediana)", "mtp", scale=100, pct=True)):
        if extra:
            lines.append(extra)
    lines.append("")
    lines.append("Geração = tokens gerados por segundo (maior é mais rápido). Cache de prompt = fração do prompt reaproveitada pelo servidor (maior = menos reprocessamento). Aceitação MTP = quanto da decodificação especulativa foi aceite (maior = mais depressa).")
    lines.append("Cada célula: corridas em que passou / corridas feitas · tempo mediano das que passaram. Com menos de 3 corridas por tarefa, a diferença entre dois modelos pode ser só sorte.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Banco de ensaio dos modelos pelo ciclo verdadeiro da app.")
    parser.add_argument("--tabela", action="store_true", help="não corre nada: compara os resultados já guardados em avaliacoes/ (com --modelo filtra; com --por-versao separa por versão da app)")
    parser.add_argument("--por-versao", action="store_true", help="na tabela, uma coluna por modelo e versão da app")
    parser.add_argument("--listar", action="store_true", help="mostra as tarefas e os modelos de conversa configurados (sem chaves)")
    parser.add_argument("--provedor", default="", help="parte do nome ou do id do provedor")
    parser.add_argument("--modelo", default="", help="id do modelo; por omissão o escolhido na app")
    parser.add_argument("--tarefas", default="", help="nomes separados por vírgulas; por omissão todas")
    parser.add_argument("--minutos", type=float, default=10, help="tempo máximo por tarefa (por omissão 10)")
    parser.add_argument("--sem-revisao", action="store_true", help="desliga a revisão final")
    parser.add_argument("--sem-plano", action="store_true", help="desliga o aviso para planear")
    parser.add_argument("--sem-licoes", action="store_true", help="desliga as lições")
    parser.add_argument("--faceis", action="store_true", help="só as 9 tarefas fáceis")
    parser.add_argument("--dificeis", action="store_true", help="só as 6 tarefas difíceis")
    parser.add_argument("--esforco", choices=("leve", "moderado", "pesado"), default="", help="nível de raciocínio na rig só para esta corrida (por omissão o escolhido na app)")
    parser.add_argument("--reversing", action="store_true", help="só as 5 tarefas de reversing (ficam fora da bateria normal)")
    parser.add_argument("--decomponiveis", action="store_true", help="só as tarefas multi-defeito feitas para medir a orquestração")
    parser.add_argument("--teto", action="store_true", help="só as tarefas-teto (duras ao ponto de um modelo forte falhar sozinho)")
    parser.add_argument("--orquestrar", action="store_true", help="braço orquestrado: oferece e sugere o agente_delegar (A/B contra a corrida normal)")
    parser.add_argument("--forcar", action="store_true", help="braço forçado: obriga a delegar a análise antes de implementar (isola o valor da delegação)")
    parser.add_argument("--nota", default="", help="texto livre guardado com o resultado (por exemplo «Q6, depois da 0.7.40»)")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(ROOT))
    if args.tabela:
        text = table(load_records(ROOT / "avaliacoes"), args.por_versao, args.modelo)
        print(text)
        if text.startswith("|"):
            (ROOT / "avaliacoes" / "tabela.md").write_text("# Banco de ensaio — comparação\n\n" + text + "\n", encoding="utf-8")
            print("\nGuardado em avaliacoes/tabela.md")
        return 0
    import config
    real = config.load_config()
    if args.listar:
        print("Tarefas:", ", ".join(TASKS))
        for provider in real.get("providers") or []:
            names = [m.get("id") for m in provider.get("models") or [] if m.get("type", "chat") == "chat"]
            print("Provedor %s (%s): %s" % (provider.get("name") or provider.get("id"), provider.get("kind", ""), ", ".join(str(n) for n in names) or "sem modelos de conversa"))
        return 0
    provider, model = pick_model(real, args.provedor, args.modelo)
    if args.esforco:
        provider = {**provider, "effort": args.esforco}
    if args.teto:
        names = [n.strip() for n in args.tarefas.split(",") if n.strip()] or list(CETO)
    elif args.decomponiveis:
        names = [n.strip() for n in args.tarefas.split(",") if n.strip()] or list(DECOMPONIVEIS)
    else:
        names = [n.strip() for n in args.tarefas.split(",") if n.strip()] or [n for n in TASKS if (n in REVERSING) == bool(args.reversing) and n not in CETO and not (args.faceis and n in HARD) and not (args.dificeis and n not in HARD)]
    unknown = [n for n in names if n not in TASKS]
    if unknown:
        raise SystemExit("Tarefas desconhecidas: %s. Há: %s" % (", ".join(unknown), ", ".join(TASKS)))
    modo = " · FORÇADO" if args.forcar else " · ORQUESTRADO" if args.orquestrar else ""
    print("Modelo %s no provedor %s · %d tarefas · até %g min cada · revisão final %s%s" % (model["id"], provider.get("name") or provider["id"], len(names), args.minutos,
                                                                                    "desligada" if args.sem_revisao else "ligada", modo))
    rows = []
    for name in names:
        print("  %-22s …" % name, end="", flush=True)
        row = run_task(name, TASKS[name], provider, model, args.minutos, not args.sem_revisao, None, not args.sem_plano, not args.sem_licoes, orquestrar=args.orquestrar, forcar=args.forcar)
        rows.append(row)
        perf = (" · %d delegações" % row["delegou"]) if (args.orquestrar or args.forcar) else ""
        perf += (" · %.1f tok/s" % row["tok_s"]) if row.get("tok_s") else ""
        perf += (" · cache %.0f%%" % (row["cache"] * 100)) if row.get("cache") is not None else ""
        perf += (" · ferr %.0f%% do tempo" % (row["ferramentas_ms"] / 10 / row["segundos"])) if row.get("ferramentas_ms") and row.get("segundos") else ""
        print("\r  %-22s %s  %6.0f s  %3d passos%s  %s" % (name, "PASSOU" if row["passou"] else "FALHOU", row["segundos"], row["passos"], perf, "" if row["passou"] else (row["erro"] or row["detalhe"])[:90]))
    passed = sum(1 for row in rows if row["passou"])
    total_time = sum(row["segundos"] for row in rows)
    import statistics as _st
    speeds = [row["tok_s"] for row in rows if row.get("tok_s")]
    extra = (" · %.1f tok/s (mediana)" % _st.median(speeds)) if speeds else ""
    print("Resultado: %d de %d tarefas · %.0f s no total · %d passos%s" % (passed, len(rows), total_time, sum(row["passos"] for row in rows), extra))
    out = ROOT / "avaliacoes"
    out.mkdir(exist_ok=True)
    import app_version
    stamp = time.strftime("%Y%m%d-%H%M%S")
    record = dict(quando=time.strftime("%Y-%m-%d %H:%M:%S"), versao_da_app=app_version.VERSION, provedor=provider.get("name") or provider["id"], modelo=model["id"],
                  revisao_final=not args.sem_revisao, planear=not args.sem_plano, licoes=not args.sem_licoes, orquestrado=args.orquestrar or args.forcar, forcado=args.forcar, minutos_por_tarefa=args.minutos, nota=args.nota, passou=passed, tarefas=len(rows), segundos=round(total_time, 1), resultados=rows)
    target = out / ("%s-%s.json" % (stamp, "".join(c if c.isalnum() or c in "-._" else "_" for c in model["id"])[:60]))
    target.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Guardado em", target.relative_to(ROOT))
    return 0 if passed == len(rows) else 2


if __name__ == "__main__":
    raise SystemExit(main())
