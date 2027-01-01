# MeisterCode 0.7.100

Data: 01/01/2027. Leva da 0.7.99 à 0.7.100.

## O modelo regista uma falha e a correção, a pedido

Pedido do user: «o modelo tem de ter a possibilidade de escrever na base de dados de falhas uma determinada falha e respetiva correção a meu pedido... Assim evitamos cometer o mesmo erro no futuro».

Ferramenta nova do agente, `falha_registar(tarefa, falha, correcao)`. Quando a pessoa pede («regista esta falha e a correção»), o modelo escreve uma ficha na base de aprendizagem da rig: o tipo de trabalho, o que correu mal e o que se deve fazer em vez disso. A ficha fica marcada como confirmada por uma pessoa, que é o que mais pesa na procura, e volta sozinha no início dos pedidos parecidos, para este modelo e para os outros que usam a rig.

- O modelo só a usa a pedido, nunca por iniciativa própria.
- A ficha é limpa de emails, pastas pessoais, endereços e chaves, como as outras.
- O envio é imediato: o modelo fica a saber se a rig guardou a ficha e, se não guardou, di-lo.
- Funciona também por voz. Por voz, no início de cada pedido seguem só as fichas confirmadas por uma pessoa (antes, por voz, não seguia nenhuma).
- Só existe com a rig configurada, a partilha de relatórios ligada (Configurações → Agente) e o modelo da rig a responder. Os subagentes não a têm.

As fichas são encontradas pelas palavras do campo «tarefa»: um pedido tem de ter pelo menos duas palavras em comum com ele.

O porteiro da rig não mudou: a ficha entra pela rota que já existia.

## Ensaio

- Testes: 4 novos em `tests/test_work_reports.py`, com um porteiro simulado.
- Na rig, com o código da app e o `qwen3.8-coder390`: a pedido, o modelo registou uma ficha (meteorologia de uma cidade: não dizer que não tem acesso, pesquisar primeiro). A seguir, um pedido do tempo por voz e outro por texto receberam a ficha no início e pesquisaram.

Não foi ensaiado na app aberta nem com microfone.

## Setup

`Meister-IA-IDE-0.7.100-Setup.exe`, 106 772 213 bytes, SHA-256 `f4103ee1a2530e285d55b8067ddb78f0eb9afa6bf6810653f0bd3cb1591543b7`. O pacote não foi instalado nem aberto.
