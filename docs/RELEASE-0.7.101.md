# MeisterCode 0.7.101

Data: 01/01/2027. Leva da 0.7.100 à 0.7.101.

## A voz diz melhor as listas e as unidades

Em conversa por voz o modelo continua, às vezes, a responder com negritos e listas apesar das instruções. As marcas de Markdown já eram tiradas antes de o texto ser dito; faltavam duas coisas que se ouviam mal:

- **Unidades:** «14 °C» era dito «catorze cê», porque o sinal de grau era apagado. Agora diz «14 graus»; «90°» diz «90 graus» e «25 km/h» diz «25 quilómetros por hora».
- **Listas:** os pontos de uma lista eram ditos todos de seguida, sem pausa. Agora cada ponto acaba com um ponto final e as marcas («-», «1.», «2)») não são ditas.

O texto no ecrã não muda.

## Ensaio

- Testes: o da limpeza do texto falado ganhou dois casos (lista com unidades, grau sem unidade).
- As travas da 0.7.98 (recusa falsa) foram provocadas de propósito com o modelo da rig, por voz, 2 vezes: a frase «não tenho acesso à internet…» não chegou à resposta e o modelo pesquisou. Até aqui só estavam provadas com um modelo simulado.

Não foi ouvido na app com a voz ligada.

## Setup

`Meister-IA-IDE-0.7.101-Setup.exe`, 106 779 498 bytes, SHA-256 `3517a8ebd75759843ea10df865e2872839bd3f49ff8309e7c51729ae1c26b350`. O pacote não foi instalado nem aberto.
