# MeisterCode 0.7.90

Data: 30/12/2026. Leva da 0.7.89 à 0.7.90.

## Conversa por voz: a rig deixa de reler o histórico em cada pergunta

Na conversa por voz a app envia ao modelo só as últimas mensagens e um resumo do início. A janela deslizava a cada pergunta, o resumo mudava em todos os pedidos e a rig relia o resumo e as últimas trocas de cada vez. A janela passa a avançar em blocos de 8 mensagens: o que já foi enviado fica igual durante quatro perguntas seguidas.

Medido na rig, com nove pedidos seguidos montados pela app:

- antes: cerca de 560 tokens relidos por pergunta (3,5 s);
- agora: cerca de 25 tokens (1,65 s).

De quatro em quatro perguntas a janela avança e esse pedido volta a ler o histórico uma vez.

Fica por resolver, fora da app: o servidor do modelo na rig gasta cerca de 1,65 s fixos por pedido, mesmo com 25 tokens para ler.

## Setup

`Meister-IA-IDE-0.7.90-Setup.exe`, 106 783 972 bytes, SHA-256 `c8d17dc937901ad42015fa0007ca1e56d28fd913447a029447e1260d4494893b`.
