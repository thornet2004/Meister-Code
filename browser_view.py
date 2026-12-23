"""Capturas do browser integrado entregues ao modelo como imagem (0.7.33: «ver» a página — canvas, figuras, jogos).

A captura não fica na conversa guardada nem na galeria: vai só nas mensagens deste pedido, e as antigas são trocadas
por uma nota, para um jogo com dezenas de cliques não encher a janela de contexto de imagens.
"""
from __future__ import annotations

import base64

SHOT_NOTE = "Captura do browser integrado"
KEEP = 2   # quantas capturas ficam à vista do modelo
IMAGE_NOTE = "Imagem do projecto"
KEEP_IMAGES = 4   # quantas imagens do projecto (ver_imagem) ficam à vista
OLD_IMAGE = "[" + IMAGE_NOTE + " antiga, retirada para poupar contexto. Chama ver_imagem se precisares de a ver outra vez.]"
SEQUENCE = ("A sequência de %d capturas segue como uma só imagem na mensagem a seguir a este resultado: lê-se da esquerda para a direita e de cima "
            "para baixo; cada uma tem o número e o instante em segundos (%s). Compara-as para ver o que se mexeu. Estas coordenadas não servem para clicar.")
OLD = "[" + SHOT_NOTE + " antiga, retirada para poupar contexto. Chama browser_ver se precisares de ver a página outra vez.]"
NO_VISION = ("O modelo em uso não lê imagens e o provedor não tem outro que as leia por ele, por isso não pode ver a página. Usa browser_ler para o "
             "texto e os elementos; para ver canvas e figuras o utilizador tem de escolher um modelo que leia imagens.")
ZOOMED = ("A zona ampliada segue como imagem na mensagem a seguir a este resultado (%d×%d píxeis, sem grelha): é o retângulo de (%s, %s) com %s×%s da "
          "captura anterior, %s vezes maior. A partir de agora as coordenadas de browser_clicar_ponto são as DESTA imagem; chama browser_ver sem zona para voltar à página inteira.")


BORROWED = ("Descreve esta imagem a um programador que NÃO a vê e que tem de decidir o que fazer a seguir. Diz: o que mostra; todo o texto visível, "
            "transcrito; os botões e elementos, cada um com a posição aproximada do seu centro em píxeis (x, y) — se a imagem tiver uma grelha rosa "
            "numerada, lê as coordenadas pela grelha; as cores principais; e tudo o que pareça errado (cortado, sobreposto, vazio, desalinhado, "
            "ilegível). Sê concreto e curto; não inventes o que não se vê.")
ASKED = ("\n\nO programador quer saber, em especial: «%s». Começa a resposta por aí, numa linha «RESPOSTA: …», e só depois descreve o resto. "
         "Se a imagem não permite responder, di-lo.")
MAX_BORROWED = 3000   # caracteres da descrição entregue ao modelo de texto


def can_see(ctx) -> bool:
    """O modelo lê imagens, ou há no mesmo provedor um modelo de visão que as descreve por ele («olhos emprestados», 0.7.38)."""
    ctx = ctx or {}
    return bool(ctx.get("_vision", True) or ctx.get("_reader"))


def borrowed(chat_adapter, provider, reader, message, question="") -> dict:
    """Troca uma mensagem com imagem pela descrição feita pelo modelo de visão `reader`. Devolve sempre uma mensagem
    de texto; `ok` (campo privado `_ok`, que quem chama retira) diz se a leitura correu bem."""
    label = next((part.get("text", "") for part in message["content"] if part.get("type") == "text"), "Imagem")
    images = [part for part in message["content"] if part.get("type") == "image_url"]
    name = reader.get("name") or reader.get("id") or "visão"
    try:
        answer = chat_adapter(provider, reader, [{"role": "user", "content": [{"type": "text", "text": BORROWED + (ASKED % question[:400] if question else "")}, *images]}], [], {})
        reading = (answer.get("content") or "").strip()
        problem = "" if reading else "o modelo de visão não respondeu"
    except Exception as exc:  # noqa: BLE001
        reading, problem = "", str(exc)[:200]
    if problem:
        return {"role": "user", "_ok": False, "content": "[%s — não foi possível descrevê-la com o modelo de visão (%s): %s. Não assumas o que lá está.]" % (label, name, problem)}
    return {"role": "user", "_ok": True, "content": "[%s — tu não lês imagens; em vez da imagem segue a descrição feita pelo modelo de visão (%s). "
            "As coordenadas são aproximadas.]\n\"\"\"\n%s\n\"\"\"" % (label, name, reading[:MAX_BORROWED])}


def describe(shot: dict, grid: bool) -> str:
    """O que acompanha a captura no resultado da ferramenta."""
    return ("A captura da página segue como imagem na mensagem a seguir a este resultado (%d×%d píxeis). " % (shot["width"], shot["height"]) +
            ("Tem uma grelha rosa numerada de 100 em 100 píxeis: os números de cima são o x, os da esquerda são o y. " if grid else "") +
            "Para clicar num ponto usa browser_clicar_ponto com o x e o y nesta imagem (0,0 é o canto de cima à esquerda).")


def message(shot: dict) -> dict:
    """Mensagem com a captura, a juntar a seguir aos resultados das ferramentas."""
    url = "data:image/jpeg;base64," + base64.b64encode(shot["data"]).decode("ascii")
    text = "%s (%d×%d píxeis) — %s" % (SHOT_NOTE, shot["width"], shot["height"], (shot.get("title") or shot.get("url") or "")[:160])
    return {"role": "user", "content": [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": url}}]}


def image_message(shown: dict, name: str, where: str = " no ficheiro") -> dict:
    """Mensagem com uma imagem da pasta do projecto (ver_imagem) ou da janela de um programa (ver_janela)."""
    url = "data:%s;base64,%s" % (shown["mime"], base64.b64encode(shown["data"]).decode("ascii"))
    text = "%s: %s (%d×%d píxeis%s)" % (IMAGE_NOTE, name[:200], shown["original"][0], shown["original"][1], where)
    return {"role": "user", "content": [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": url}}]}


def contact_sheet(frames: list) -> dict:
    """Junta várias capturas numa só imagem, numeradas e com o instante de cada uma, para o modelo ver movimento.
    `frames`: [(segundos, captura), …] como devolve EmbeddedBrowser.frames. Precisa do Pillow."""
    import io
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError("A sequência de capturas precisa da biblioteca de imagens, que não está disponível.") from exc
    images = [Image.open(io.BytesIO(shot["data"])).convert("RGB") for _moment, shot in frames]
    columns = 2 if len(images) <= 4 else 3
    cell = min(640 if columns == 2 else 430, images[0].size[0])
    height = max(1, round(images[0].size[1] * cell / images[0].size[0]))
    rows, gap = -(-len(images) // columns), 6
    sheet = Image.new("RGB", (columns * cell + (columns + 1) * gap, rows * height + (rows + 1) * gap), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    for index, image in enumerate(images):
        left, top = gap + (index % columns) * (cell + gap), gap + (index // columns) * (height + gap)
        sheet.paste(image.resize((cell, height)), (left, top))
        label = "%d  %.1fs" % (index + 1, frames[index][0])
        draw.rectangle((left, top, left + 8 + 7 * len(label), top + 16), fill=(0, 0, 0))
        draw.text((left + 4, top + 2), label, fill=(255, 255, 255))
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=78)
    last = frames[-1][1]
    return dict(data=out.getvalue(), width=sheet.size[0], height=sheet.size[1], url=last["url"], title=last["title"])


def _is_shot(item, note=SHOT_NOTE) -> bool:
    content = item.get("content") if isinstance(item, dict) else None
    return (isinstance(content, list) and bool(content) and isinstance(content[0], dict)
            and str(content[0].get("text") or "").startswith(note))


def prune(messages: list, keep: int = KEEP) -> list:
    """Deixa só as `keep` capturas mais recentes; as outras passam a uma nota de texto."""
    positions = [index for index, item in enumerate(messages) if _is_shot(item)]
    for index in positions[:max(0, len(positions) - keep)]:
        messages[index] = {"role": "user", "content": OLD}
    positions = [index for index, item in enumerate(messages) if _is_shot(item, IMAGE_NOTE)]
    for index in positions[:max(0, len(positions) - KEEP_IMAGES)]:
        messages[index] = {"role": "user", "content": OLD_IMAGE}
    return messages
