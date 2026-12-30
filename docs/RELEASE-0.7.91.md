# MeisterCode 0.7.91

Data: 30/12/2026. Leva da 0.7.90 à 0.7.91.

## Ferramentas locais: as operações vão diretamente ao modelo

Até aqui, para usar uma ferramenta local com várias operações (por exemplo o GDTech BoardView), o modelo tinha de listar as ferramentas, descobrir o identificador, pesquisar a operação e só depois executá-la. Um modelo local perdia-se nesse caminho.

Quando o pedido fala da ferramenta pelo nome, ou quando ela já foi usada na conversa, as operações dela passam a estar diretamente na lista do modelo (`boardview_mostrar`, `boardview_rede`, …). O caminho antigo continua disponível. Numa conversa que não fala da ferramenta nada muda e não se gasta janela de contexto.

Ensaiado com o modelo local e as 23 operações do BoardView: em cinco pedidos («clica no pino 2 da L24», «localiza-me o NVVDD», «assinala a bobina L24», «mostra-me a rede NVVDD», «o que tenho selecionado?») chamou a operação certa à primeira nos cinco. O ensaio viu a chamada que o modelo fez; não a executou na janela.

## O modelo já não pode dizer «está feito» sem ter feito

Quando a resposta afirma que fez ou encontrou algo («está feita», «marquei», «encontrei», «gravei»…) e nesse pedido nenhuma ferramenta correu com sucesso, a app descarta a resposta e avisa o modelo, uma vez por pedido: ou chama a ferramenta a sério, ou diz que não fez. Fica registado nas ações como «agente retomado».

Na conversa por voz a frase falsa pode já ter sido dita em voz alta antes de ser descartada; a resposta corrigida vem a seguir.

## Setup

`Meister-IA-IDE-0.7.91-Setup.exe`, 106 783 461 bytes, SHA-256 `d0ff5bb29fd3a5baadc3c83d213db81eeb04b74ebe5ccbc1922a8b65d276b40d`.
