# MeisterCode 0.7.89

Data: 30/12/2026. Leva da 0.7.88 à 0.7.89.

## Conversa por voz: a frase de espera não fala por cima da resposta

A frase de espera («Um instante.», «Deixa ver.») dita ao fim de 3,5 segundos passa a ser dita só se o modelo ainda não tiver começado a escrever. Quando o texto da resposta já está a chegar, ouve-se só a resposta.

## Fora da app: transcrição de voz na rig

Não é uma alteração da app, mas muda o que ela faz para quem usa a rig. A app já pedia a transcrição à rig e, como a rig não tinha Whisper a correr, caía sempre para o modelo pequeno do PC (2 a 3 segundos por frase e muitos erros em português). A rig passou a ter um Whisper `large-v3-turbo` numa placa gráfica:

- Medido com dez frases em português (vozes do Piper): 0,15 a 0,3 s por frase na rig, contra 2 a 3 s no PC.
- Do PC, pelo endereço da rig, ida e volta: cerca de 0,25 s.
- Acerta mais: «o servidor da rig» saiu certo na rig e «o sabedor da FIC» no PC.

Sem rig ligada, a app continua a usar o Whisper do PC como antes.

## Setup

`Meister-IA-IDE-0.7.89-Setup.exe`, 106 789 435 bytes, SHA-256 `e9b108c6ecfab6c52b136be551f53e3582197c356b921807023a8f5b8efc7072`.
