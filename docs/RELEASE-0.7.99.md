# MeisterCode 0.7.99

Data: 01/01/2027. Leva da 0.7.98 à 0.7.99.

## A pesquisa na internet sem chave tem um segundo motor de busca

A ferramenta `pesquisar_web` lia só a página de resultados do DuckDuckGo. A 01/01, depois de muitas pesquisas seguidas, o DuckDuckGo passou horas a responder 202 com uma página de verificação, sem resultados, e a pesquisa ficou sem resposta: o modelo só podia dizer que o motor de busca tinha recusado o pedido.

Agora a pesquisa pergunta ao DuckDuckGo e, se ele recusar, não responder ou vier vazio, pergunta ao Bing. Os resultados chegam ao modelo no mesmo formato (título, excerto e endereço verdadeiro). Se nenhum dos dois trouxer nada e o primeiro tiver recusado, o modelo é avisado da recusa, como antes. Com o DuckDuckGo a responder, o segundo motor não é chamado.

A integração Brave (com chave) não muda.

## Ensaio

- Testes: 5 novos (`tests/test_web_search_fallback.py`) com os dois motores simulados.
- Pesquisa verdadeira no PC, com o DuckDuckGo a responder 202: 3 resultados pelo segundo motor.

Não foi ensaiado na app aberta nem por voz.

## Setup

`Meister-IA-IDE-0.7.99-Setup.exe`, 106 781 148 bytes, SHA-256 `e09886611a3cd499def0410a48b0a70d3ab63a1f1db750d4d0afa89311713700`. O pacote não foi instalado nem aberto.
