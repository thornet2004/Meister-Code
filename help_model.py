"""Modelo de ajuda: um segundo modelo (normalmente online) a quem o da conversa pede apoio quando não se desenvencilha.

Pedido do user (07/12/2026): o modelo local andava horas às voltas numa tarefa; quer que ele possa pedir apoio a um
modelo de um provedor externo. O da conversa continua a mandar: faz a pergunta, junta os ficheiros que interessam,
recebe a resposta em texto e é ele que a aplica com as ferramentas. O modelo de ajuda não tem ferramentas.

O que sai do PC é só a pergunta, o contexto e os ficheiros de texto indicados (nunca ficheiros com segredos).
"""
from __future__ import annotations

from pathlib import Path

import providers
from api_helpers import _find_model, _find_provider
from project_library import is_secret
from tool_catalog import tool

HELP_TOOL = "pedir_ajuda"
MAX_CALLS = 6          # pedidos de ajuda por pedido do utilizador, se ele não escolher outro valor (cada um gasta créditos)
LIMITS = (1, 3, 6, 10, 20, 50, 0)  # o que o utilizador pode escolher em «Pedidos de ajuda»; 0 = sem limite
MODES = ('takeover', 'advice')  # takeover: o modelo de ajuda toma conta do pedido, com as ferramentas; advice: só responde em texto
AUTO_AFTER = 2         # em modo takeover, à 2.ª «repetição detetada» o pedido passa sozinho para o modelo de ajuda
MAX_FILES = 8
MAX_FILE_CHARS = 60_000
MAX_TOTAL_CHARS = 160_000
MAX_ANSWER_CHARS = 24_000

SYSTEM = ("És um engenheiro sénior chamado a ajudar outro modelo de IA que está bloqueado numa tarefa. Ele trabalha num "
          "projecto com ferramentas (ler, escrever e correr comandos); tu não tens ferramentas nem vês mais nada além do "
          "que vem nesta mensagem. Responde em português, de forma directa e completa: diz qual é a causa mais provável "
          "do bloqueio e dá passos concretos, com o código ou os comandos exactos prontos a aplicar. Se faltar informação "
          "para decidir, diz exactamente o que ele deve verificar e porquê. Não peças para ele te voltar a contactar a "
          "menos que seja mesmo preciso.")

NUDGE_HINT = (" Estás bloqueado: usa a ferramenta " + HELP_TOOL + " para pedir apoio ao modelo de ajuda, com a pergunta "
              "concreta, o que já tentaste e os ficheiros envolvidos.")


def mode(cfg: dict) -> str:
    """Como o modelo de ajuda ajuda (preferência `help_mode`). Por omissão toma conta do pedido (pedido do user, 09/12/2026)."""
    value = (cfg.get("preferences") or {}).get("help_mode")
    return value if value in MODES else MODES[0]


def limit(cfg: dict) -> int:
    """Pedidos de ajuda por pedido do utilizador (preferência `help_max_calls`); 0 = sem limite."""
    value = (cfg.get("preferences") or {}).get("help_max_calls", MAX_CALLS)
    return value if isinstance(value, int) and not isinstance(value, bool) and value in LIMITS else MAX_CALLS


def spent(count: int, maximum: int) -> bool:
    """Já se fizeram `count` pedidos: o limite foi atingido?"""
    return bool(maximum) and count >= maximum


CLAIMED_NUDGE = ('Na tua última resposta falaste em usar a ferramenta ' + HELP_TOOL + ', mas NÃO a chamaste: nenhum pedido foi enviado ao modelo de '
                 'ajuda e não existe resposta nem erro nenhum. Escrever que a usaste não a executa, e não podes inventar o resultado. Se precisas '
                 'de ajuda, chama agora a ferramenta ' + HELP_TOOL + ' a sério (uma chamada de ferramenta, com «pergunta», «contexto» e «ficheiros») '
                 'e espera pela resposta antes de escreveres mais. Se afinal não precisas, continua o trabalho com as outras ferramentas.')


TAKEOVER_HINT = (" Estás bloqueado: chama a ferramenta " + HELP_TOOL + " para o modelo de ajuda tomar conta deste pedido.")
CLAIMED_TAKEOVER = ('Na tua última resposta falaste em usar a ferramenta ' + HELP_TOOL + ', mas NÃO a chamaste: o pedido não passou para o modelo '
                    'de ajuda e não existe resposta nem erro nenhum. Escrever que a usaste não a executa. Se estás bloqueado, chama agora a '
                    'ferramenta ' + HELP_TOOL + ' a sério (uma chamada de ferramenta). Se afinal não precisas, continua o trabalho.')


def takeover_tool(model_name: str) -> dict:
    return tool(HELP_TOOL, "Passa este pedido a um modelo mais capaz escolhido pelo utilizador («" + model_name + "»), que TOMA CONTA do trabalho: "
                "fica com esta conversa, todas as ferramentas e os ficheiros do projecto, e leva a tarefa até ao fim no teu lugar. Usa-a quando "
                "estás bloqueado: já tentaste a mesma coisa mais de duas vezes sem resultado, não percebes um erro, ou não consegues montar um "
                "plano que funcione. Não a uses para o que consegues fazer sozinho: custa dinheiro ao utilizador.",
                {"problema": {"type": "string", "description": "Onde estás bloqueado: o que falta fazer, o que já tentaste e os erros exactos."}},
                ["problema"])


def takeover_message(label: str, problem: str, automatic: bool) -> str:
    """O que o modelo de ajuda lê quando recebe o pedido (vai como resultado da ferramenta)."""
    why = ('O modelo anterior entrou em repetição: fazia as mesmas chamadas sem progresso.' if automatic else
           'O modelo anterior ficou bloqueado e pediu-te para continuares.')
    return ('O pedido passou para o modelo de ajuda «' + label + '». A partir desta mensagem quem responde és TU, o modelo de ajuda. ' + why +
            ' Tens esta conversa, todas as ferramentas e acesso aos ficheiros do projecto. Não confies nas conclusões do modelo anterior: '
            'lê tu os ficheiros que interessam, encontra a causa, faz o trabalho pedido pelo utilizador até ao fim, verifica que funciona e, '
            'no fim, diz o que fizeste.' + ('\nBloqueio descrito pelo modelo anterior: ' + problem[:6000] if problem else ''))


def help_tool(model_name: str, maximum: int = MAX_CALLS) -> dict:
    return tool(HELP_TOOL, "Pede apoio a um modelo mais capaz escolhido pelo utilizador («" + model_name + "»), que responde em texto. "
                "Usa-a quando estás bloqueado: já tentaste a mesma coisa mais de duas vezes sem resultado, não percebes um erro, "
                "ou a tarefa pede um plano que não consegues montar. Não a uses para o que consegues fazer sozinho: cada pedido "
                "custa dinheiro ao utilizador" + (" e há no máximo " + str(maximum) + " por pedido" if maximum else "") + ". O modelo de ajuda não vê o projecto: "
                "escreve a pergunta completa, o que já tentaste e os erros exactos, e indica em «ficheiros» os ficheiros de texto que "
                "ele precisa de ler. Depois aplica tu a resposta com as tuas ferramentas.",
                {"pergunta": {"type": "string", "description": "O que precisas de saber ou resolver, com o objectivo final da tarefa."},
                 "contexto": {"type": "string", "description": "O que já tentaste, os erros exactos e o que observaste."},
                 "ficheiros": {"type": "array", "items": {"type": "string"},
                               "description": "Caminhos de ficheiros de texto do projecto a enviar (no máximo " + str(MAX_FILES) + ")."}},
                ["pergunta"])


def resolve(cfg: dict, current=None):
    """Provedor e modelo de ajuda escolhidos, ou (None, None). Vale também em modo local — é para isso que serve.

    Não conta: o próprio modelo da conversa (não adiantava) nem um modelo da rig (ela só tem um carregado de cada vez).
    """
    selection = cfg.get("help") or {}
    provider = _find_provider(cfg, selection.get("provider_id"))
    if provider is None or provider.get("rig"):
        return None, None
    model = _find_model(provider, selection.get("model_id"), "chat")
    if model is None or (provider.get("id"), model.get("id")) == current:
        return None, None
    return provider, model


def gather(paths, resolve_path):
    """Lê os ficheiros pedidos. Devolve (blocos de texto, nomes enviados, avisos sobre os que ficaram de fora)."""
    blocks, sent, notes, total = [], [], [], 0
    if isinstance(paths, str):
        paths = [paths]
    for raw in list(paths or [])[:MAX_FILES]:
        name = str(raw or "").strip()
        if not name:
            continue
        try:
            path = Path(resolve_path(name))
        except Exception as exc:  # noqa: BLE001 — fora da pasta de trabalho, caminho inválido
            notes.append(name + ": " + str(exc)[:160])
            continue
        if is_secret(path.as_posix()):
            notes.append(name + ": não enviado (pode conter chaves ou segredos)")
            continue
        try:
            data = path.read_bytes()[: MAX_FILE_CHARS * 4]
        except OSError as exc:
            notes.append(name + ": não se conseguiu ler (" + str(exc)[:120] + ")")
            continue
        if b"\x00" in data[:4096]:
            notes.append(name + ": não enviado (não é um ficheiro de texto)")
            continue
        text = data.decode("utf-8", errors="replace")
        room = min(MAX_FILE_CHARS, MAX_TOTAL_CHARS - total)
        if room <= 0:
            notes.append(name + ": não enviado (limite de tamanho atingido)")
            continue
        if len(text) > room:
            text = text[:room]
            notes.append(name + ": enviado cortado aos " + str(room) + " caracteres")
        total += len(text)
        blocks.append("### Ficheiro: " + name + "\n```\n" + text + "\n```")
        sent.append(name)
    if len(list(paths or [])) > MAX_FILES:
        notes.append("Só os primeiros " + str(MAX_FILES) + " ficheiros foram considerados.")
    return blocks, sent, notes


REVIEW_SYSTEM = ("És um engenheiro sénior a dar uma segunda opinião sobre alterações que outro modelo de IA fez num projecto. "
                 "Recebes o pedido do utilizador e as diferenças (diff) de cada ficheiro; não vês mais nada do projecto nem "
                 "podes correr o código. Responde em português, curto e concreto, por esta ordem: 1) erros — o que está "
                 "errado ou vai falhar, com o ficheiro e a linha do diff; 2) o que o pedido pedia e não foi feito; 3) riscos "
                 "ou coisas a confirmar a correr. Não elogies nem repitas o diff. Se não encontrares problemas, di-lo numa "
                 "frase e diz o que não pudeste verificar por só veres as diferenças.")
REVIEW_MAX_CHARS = 120_000
REVIEW_FILE_CHARS = 40_000


def review_text(title: str, files: list) -> tuple:
    """Monta a mensagem da segunda opinião. Devolve (texto, enviados, deixados de fora com o motivo)."""
    blocks, sent, left, total = [], [], [], 0
    for item in files:
        path, diff = str(item.get("path") or ""), str(item.get("diff") or "")
        name = Path(path).name
        if is_secret(Path(path)):
            left.append(name + " (parece guardar segredos)")
            continue
        if not diff.strip():
            left.append(name + " (sem diferenças de texto)")
            continue
        if len(diff) > REVIEW_FILE_CHARS:
            diff = diff[:REVIEW_FILE_CHARS] + "\n[diff cortado: o ficheiro mudou mais do que cabe aqui]"
        if total + len(diff) > REVIEW_MAX_CHARS:
            left.append(name + " (já não coube)")
            continue
        total += len(diff)
        kind = dict(created="ficheiro novo", deleted="ficheiro apagado").get(item.get("kind"), "alterado")
        blocks.append("### %s (%s)\n```diff\n%s\n```" % (path, kind, diff))
        sent.append(name)
    text = "## Pedido do utilizador\n" + (title.strip()[:4000] or "(não ficou registado)") + "\n\n## Alterações feitas\n" + "\n\n".join(blocks)
    if left:
        text += "\n\n## Ficheiros alterados que NÃO vês\n" + "\n".join("- " + entry for entry in left)
    return text, sent, left


def review(provider: dict, model: dict, title: str, files: list) -> dict:
    """Segunda opinião sobre as alterações de um pedido (0.7.47), pedida pelo utilizador. Devolve dict(ok, texto, enviados, fora, usage)."""
    text, sent, left = review_text(title, files)
    if not sent:
        return dict(ok=False, texto="Não há diferenças de texto para enviar.", enviados=[], fora=left, usage={})
    adapter = providers.get_chat_adapter(provider.get("kind", ""))
    result = adapter(provider, model, [dict(role="system", content=REVIEW_SYSTEM), dict(role="user", content=text)], [], {})
    answer = str(result.get("content") or "").strip()
    if not answer:
        return dict(ok=False, texto="O modelo de ajuda não devolveu resposta.", enviados=sent, fora=left, usage=result.get("usage") or {})
    if len(answer) > MAX_ANSWER_CHARS:
        answer = answer[:MAX_ANSWER_CHARS] + "\n[resposta cortada]"
    return dict(ok=True, texto=answer, enviados=sent, fora=left, usage=result.get("usage") or {})


def ask(provider: dict, model: dict, args: dict, resolve_path, cancel=None, request: str = "") -> dict:
    """Envia a pergunta ao modelo de ajuda. Devolve dict(ok, texto, enviados, avisos, usage)."""
    question = str(args.get("pergunta") or "").strip()
    if not question:
        return dict(ok=False, texto="Falta a pergunta.", enviados=[], avisos=[], usage={})
    blocks, sent, notes = gather(args.get("ficheiros"), resolve_path)
    parts = []
    if request.strip():
        parts.append("## Pedido original do utilizador\n" + request.strip()[:4000])
    parts.append("## Pergunta\n" + question[:20_000])
    context = str(args.get("contexto") or "").strip()
    if context:
        parts.append("## O que já foi tentado\n" + context[:30_000])
    if blocks:
        parts.append("## Ficheiros do projecto\n" + "\n\n".join(blocks))
    messages = [dict(role="system", content=SYSTEM), dict(role="user", content="\n\n".join(parts))]
    adapter = providers.get_chat_adapter(provider.get("kind", ""))
    params = {"_cancel": cancel} if cancel is not None else {}
    result = adapter(provider, model, messages, [], params)
    text = str(result.get("content") or "").strip()
    if not text:
        return dict(ok=False, texto="O modelo de ajuda não devolveu resposta.", enviados=sent, avisos=notes, usage=result.get("usage") or {})
    if len(text) > MAX_ANSWER_CHARS:
        text = text[:MAX_ANSWER_CHARS] + "\n[resposta cortada]"
    return dict(ok=True, texto=text, enviados=sent, avisos=notes, usage=result.get("usage") or {})
