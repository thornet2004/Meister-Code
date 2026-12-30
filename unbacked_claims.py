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


def claims(reply):
    return bool(_CLAIM.search(str(reply or '')))


def backed(steps):
    """Há neste pedido pelo menos uma ferramenta do modelo que correu bem?"""
    return any(s.get('ok') and s.get('kind') not in _NOISE_KINDS and s.get('title') not in _NOISE_TITLES for s in steps or [])


def unbacked(reply, steps):
    return claims(reply) and not backed(steps)
