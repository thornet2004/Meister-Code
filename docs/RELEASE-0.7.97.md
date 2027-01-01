# MeisterCode 0.7.97

Data: 01/01/2027. Leva da 0.7.96 à 0.7.97.

## A app deixa de gerar imagem, vídeo e áudio

Pedido do user: a geração de média quase não era usada. A app fica para conversar, programar e usar ferramentas.

O que sai:

- As ferramentas do agente `gerar_imagem`, `gerar_video` e `gerar_audio`.
- Os comandos `/imagem`, `/video` e `/audio` (e os atalhos `/img`, `/vid`, `/fala`, `/voz`, `/tts`).
- Os seletores 🖼️ Imagem, 🎬 Vídeo e 🔊 Áudio (com a voz) em «Modelos ativos». Ficam 💬 Conversa, 💻 Código e 🆘 Ajuda.
- Os tipos de provedor só de imagem e vídeo: Replicate, fal.ai e Kie.ai.
- No formulário «+ Modelo», a escolha do tipo e os campos de voz, resolução, proporção, duração e parâmetros em JSON. Um modelo novo é sempre de conversa.
- «Atualizar catálogo» já não acrescenta modelos de imagem, vídeo ou áudio à lista.

O que fica igual:

- A conversa por voz (ouvir com o Whisper, falar com o Piper ou o Edge). Não usava o seletor «Áudio».
- Anexar imagens para o modelo ler.
- A galeria e as imagens, vídeos e áudios já guardados nas conversas: continuam a ver-se e a tocar.
- `peca_openscad` (peças com medidas certas, compiladas na rig) e as suas vistas.

## Configurações antigas

Nada é apagado do `config.json`. Os modelos de imagem, vídeo e áudio e os provedores Replicate, fal.ai e Kie.ai que lá estejam deixam de aparecer na app; as chaves desses provedores continuam guardadas no ficheiro. Para as tirar de vez é preciso apagá-las à mão.

## Setup

`Meister-IA-IDE-0.7.97-Setup.exe`, 106 785 764 bytes, SHA-256 `2706c335975df9c26e0268791387f072ee5d6f32a3b26c635fc3fcd8c75fab5a`. O pacote não foi instalado nem aberto.
