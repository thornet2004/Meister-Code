# MeisterCode 0.7.95

Data: 31/12/2026. Leva da 0.7.94 à 0.7.95.

## Corrigido

- **A janela de contexto dos modelos da rig deixa de ficar desatualizada.** A app guardava a janela de cada modelo no dia em que se gravava a ligação à rig, e era por esse número que cortava os resultados antigos de um pedido comprido. Se o contexto mudasse na rig, a app continuava a cortar pelo número velho: demasiado cedo (perdia resultados sem precisar) ou demasiado tarde (o servidor recusava o pedido). Agora, ao abrir, a app pergunta à rig a janela de cada modelo e acerta a que tem guardada. Também acerta se o modelo lê imagens. Não acrescenta nem tira modelos da lista: para isso continua a ser preciso gravar a ligação.

## Porque apareceu

Num trabalho comprido com o modelo local, a app encurtou o contexto onze vezes e o modelo, sem os resultados que já tinha obtido, repetiu chamadas até uma ferramenta ser suspensa. A causa estava do lado do servidor: o contexto configurado é dividido pelos pedidos que ele atende em simultâneo, por isso cada pedido tinha metade do que se pensava. Depois de corrigido no servidor, a app continuava com o número antigo, e é isso que esta versão resolve.

## Limites

- Só funciona com o porteiro da rig (uma porta para todos os modelos). Com um servidor por porta fica como estava.
- A leitura faz-se ao abrir a app. Se o contexto mudar na rig com a app aberta, vale a partir da abertura seguinte.

## Testes

- Dois testes novos em `tests/test_gpu_control.py`: a janela é acertada pelo que a rig anuncia, só grava quando muda, e fica como estava se a rig não disser ou recusar a chave. `python -m ruff check .` sem achados.
- **Não ensaiado na app instalada** com a rig verdadeira.

## Setup

`Meister-IA-IDE-0.7.95-Setup.exe`, 106 806 030 bytes, SHA-256 `1e1fd4a0bf8ff5ebb225a2d3ebc8c8773d55436d6385f58a6b4ac8d944f19f66`. O pacote não foi instalado nem aberto.
