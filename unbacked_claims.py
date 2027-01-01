"""Respostas que afirmam trabalho feito sem nenhuma ferramenta executada com sucesso.

Visto a 30/12/2026 com o modelo local e o GDTech BoardView, em conversa por voz: «Encontrei. Está no pin 1 do conector J4»
e «Está feita. O pino está assinalado na janela» sem uma única chamada de ferramenta; depois, com quatro chamadas falhadas,
«o quadro do pino 2 está a vermelho». O utilizador é enganado. A app descarta essa resposta e avisa o modelo, uma vez por
pedido (ver api_chat.py)."""
import re

# Só afirmações de ter agido no mundo ou de ter achado algo; conversa normal não entra.
_CLAIM = re.compile(
    r"\best[áa] (?:j[áa] )?(?:feit|marcad|assinalad|selec?cionad|pintad|destacad|abert|gravad|guardad|criad|enviad|instalad)[oa]s?\b"
    r"|\b(?:encontrei|localizei|marquei|assinalei|selec?cionei|destaquei|abri|gravei|guardei|criei|enviei|instalei|executei|corri)\b",
    re.IGNORECASE)
# Passos que a app acrescenta sozinha: não provam trabalho do modelo.
_NOISE_KINDS = {'checkpoint', 'recovery'}
_NOISE_TITLES = {'agente retomado', 'resposta cortada', 'lições lembradas', 'relatórios da rig lembrados'}

NUDGE = ('Na tua última resposta disseste que fizeste ou encontraste algo, mas neste pedido NENHUMA ferramenta foi executada com sucesso: '
         'nada foi feito e não tens resultado nenhum. Essa resposta foi descartada; escrever que fizeste não executa nada e não podes inventar '
         'resultados. Chama agora a ferramenta certa (uma chamada de ferramenta a sério) e responde só com o que ela devolver. Se não tens '
         'ferramenta para isso ou ela falhou, diz claramente ao utilizador que não o fizeste e porquê.')


# Recusa falsa (0.7.98). Visto a 31/12/2026 com o modelo local, em conversa por voz, depois de várias perguntas respondidas de
# cor: «Não tenho acesso a ferramentas de previsão meteorológica — não consigo ver o tempo em tempo real», com pesquisar_web
# na lista. O utilizador teve de lhe lembrar que já o tinha feito. Repetido a 01/01/2027 com o mesmo historial: 1 em 6.
_TOPIC = r"(?:internet|online|\bweb\b|tempo|previs|meteorolog|ac?tua(?:l|is|lizad)|not[ií]cias|cota[cç]|pre[cç]os?|hoje|pesquis)"
_DENY = re.compile(
    r"\bn[ãa]o (?:tenho|possuo|disponho de) (?:acesso|ferramentas?|liga[cç][aã]o|forma|maneira|como)\b[^.!?\n]{0,80}?" + _TOPIC +
    r"|\bn[ãa]o (?:consigo|posso) (?:ver|aceder|consultar|verificar|pesquisar|procurar|navegar|saber)\b[^.!?\n]{0,80}?" + _TOPIC +
    r"|\bsem acesso (?:à|a) internet\b",
    re.IGNORECASE)
WEB_TOOLS = ('pesquisar_web', 'browser_abrir')

DENY_NUDGE = ('Na tua última resposta disseste que não tens acesso ou que não consegues ver, mas neste pedido TENS %s e não a usaste. '
              'Essa resposta foi descartada. Informação que muda (meteorologia, notícias, preços, resultados, horários) procura-se na internet: '
              'chama agora a ferramenta e responde com o que ela devolver, sem pedir desculpa nem comentar este aviso. Só se a ferramenta '
              'falhar é que dizes ao utilizador que não conseguiste, e porquê. Nunca inventes endereços.')


def denies(reply):
    return bool(_DENY.search(str(reply or '')))


def web_tool(tools):
    """A ferramenta de internet que este pedido tem (nome), ou ''."""
    names = {t['function']['name'] for t in tools or []}
    return next((name for name in WEB_TOOLS if name in names), '')


def refused(reply, steps, tools):
    """Diz que não tem acesso, tendo ferramenta de internet e sem ter executado nada com sucesso neste pedido?"""
    return bool(web_tool(tools)) and denies(reply) and not backed(steps)


def claims(reply):
    return bool(_CLAIM.search(str(reply or '')))


def backed(steps):
    """Há neste pedido pelo menos uma ferramenta do modelo que correu bem?"""
    return any(s.get('ok') and s.get('kind') not in _NOISE_KINDS and s.get('title') not in _NOISE_TITLES for s in steps or [])


def unbacked(reply, steps):
    return claims(reply) and not backed(steps)
