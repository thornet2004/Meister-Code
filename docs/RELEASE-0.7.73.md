# MeisterCode 0.7.73

Data: 26/12/2026. Leva da 0.7.72 à 0.7.73.

## A app regista sozinha os trabalhos que o modelo não acabou

Quando o modelo não consegue completar um trabalho, a app grava a falha na base da rig, sem depender do modelo. Assim não se perde se o PC for formatado. Guarda a data, o modelo, o motivo, o pedido e um resumo das ações, limpos de segredos e dados pessoais de formato conhecido (emails, IPs, chaves, pastas pessoais).

Conta como falha:

- o pedido parar num limite, em repetição de texto, com erro do provedor ou com verificações por passar;
- o modelo passar o pedido ao modelo de ajuda, mesmo que esse o resolva;
- acabar sem resposta final, ou com tarefas da lista que fez nesse pedido por concluir (sem ser para fazer uma pergunta);
- a pessoa carregar em Parar depois de o modelo já ter falhado várias vezes;
- o pedido rebentar com erro a meio do trabalho.

Um Parar normal, um pedido à espera da pessoa e uma rig desligada antes de começar não contam.

Neste PC fica só uma fila (`falhas.sqlite`, na pasta de definições) com o que a rig ainda não recebeu. Entregue o registo, sai do PC. Fica na fila se não houver rig, se a partilha de relatórios estiver desligada ou se a chave não for de dono nem de administrador.

O registo leva o pedido e um resumo das ações: na rig só o dono e os administradores o leem. À parte, se a falha é do modelo da rig, segue também a ficha curta para a base partilhada, com até três tentativas.

A lista vê-se e apaga-se em Configurações → Agente → «Trabalhos que o modelo não acabou» e na página `/admin` da rig. A rig guarda as 5000 mais recentes.

**Precisa do porteiro novo na rig** (rotas `/v1/falhas`; instalado a 26/12/2026). Com o antigo, a app espera e guarda na fila.

## Limites

- Um trabalho que o modelo dá por concluído, mas está errado, só é apanhado se houver verificações que falhem.
- Conversas por voz e subagentes não têm registo próprio.

## Testes

- `tests/test_failure_log.py` (11) e `tests/lessons-ui.cjs` (lista e botão de apagar); a app contra o porteiro verdadeiro, a correr no PC.
- `python -m ruff check .` sem achados; suite Python: 661 testes, todos passam.
- Ensaio real na rig (26/12/2026) com o `qwen3.8-coder390`: uma falha provocada por limite chegou à base da rig e saiu da fila do PC.

## Setup

`dist/Meister-IA-IDE-0.7.73-Setup.exe`, construído a 26/12/2026. A app instalada não foi aberta.

## SHA-256 do Setup

49b5232008de191bc1380bac5dc4a0c1b99036559f275975b007babc3a94532b
(Tamanho: 106 064 027 bytes.)
