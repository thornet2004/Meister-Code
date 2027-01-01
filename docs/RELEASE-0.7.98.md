# MeisterCode 0.7.98

Data: 01/01/2027. Leva da 0.7.97 à 0.7.98.

## O modelo deixa de dizer «não tenho acesso» quando tem a internet à mão

Visto pelo user a 31/12, em conversa por voz com o modelo local: pediu o tempo para o Porto e ouviu «Não tenho acesso a ferramentas de previsão meteorológica». A pesquisa na internet estava na lista de ferramentas; só depois de ele insistir é que o modelo a usou. Aconteceu a seguir a várias perguntas respondidas de cor (quem foi o Einstein, quem foi o Tesla), o que levou o modelo a continuar a responder de cor.

Duas mudanças:

- **Nas instruções do agente:** o que muda de dia para dia (meteorologia, notícias, preços, resultados, horários, versões acabadas de sair) pesquisa-se antes de responder.
- **Uma trava na app:** se a resposta disser que não tem acesso ou que não consegue ver, havendo `pesquisar_web` ou o browser e sem nenhuma ferramenta usada nesse pedido, a resposta é descartada e o modelo é mandado pesquisar. Uma vez por pedido. A recusa não chega ao ecrã nem é dita em voz alta. Se a pesquisa falhar, o modelo pode dizer que não conseguiu.

A trava só olha para recusas sobre o que a internet responde. «Não consigo ver o ficheiro que referes» ou «não tenho essa ferramenta» passam como antes.

## Ensaio na rig

Com o código da app, o `qwen3.8-coder390`, modo voz e o historial verdadeiro da conversa de 31/12:

- Antes: 6 corridas, 1 recusa («Não tenho acesso ao tempo…», com endereços inventados).
- Depois: 12 corridas, 0 recusas; as 12 chamaram a pesquisa. Em 3 delas o motor de busca recusou os pedidos (resposta 202, depois de muitas pesquisas seguidas) e o modelo disse-o.

São poucas corridas: mostram que melhorou, não que nunca mais acontece. A trava não chegou a disparar na rig (as instruções bastaram nestas 12); está provada só pelos testes com um modelo simulado.

## Setup

`Meister-IA-IDE-0.7.98-Setup.exe`, 106 777 480 bytes, SHA-256 `7374323cfafa87f8c3488b3722d256dbbc814d096577075e6d4281df288685f1`. O pacote não foi instalado nem aberto.
