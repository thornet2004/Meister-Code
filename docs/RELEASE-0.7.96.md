# MeisterCode 0.7.96

Data: 01/01/2027. Leva da 0.7.95 à 0.7.96.

## Sai a ferramenta de peças 3D por descrição ou fotografia

A ferramenta `gerar_modelo_3d` (figuras e formas livres, geradas na rig a partir de uma descrição ou de uma imagem) deixa de existir. A rig deixou de gerar imagens e modelos 3D: a placa gráfica que fazia esse trabalho passou a servir a transcrição de voz.

O que fica igual:

- `peca_openscad`: as peças com medidas certas (suportes, caixas, encaixes, adaptadores) continuam a ser compiladas e medidas na rig. Não usam placa gráfica.
- Gerar imagens, vídeo e áudio pelos serviços online (OpenRouter, Replicate, fal.ai, Kie.ai).

## Fora da app: voz mais rápida com a rig

Não é uma alteração da app, mas muda o que ela faz para quem usa a rig. A rig volta a ter transcrição de voz (Whisper `large-v3-turbo`) numa placa só para isso; a app já a pedia à rig e usa-a sozinha quando existe. Sem rig ligada, continua a usar o Whisper do PC.

## Setup

Por construir.
