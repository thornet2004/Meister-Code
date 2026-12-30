# MeisterCode 0.7.83

Data: 29/12/2026. Leva da 0.7.82 à 0.7.83.

## O painel «Atualizar ferramentas» diz claramente quando acabou

Acabada uma instalação, a barra de progresso ficava onde estava — muitas vezes a meio, quando algumas das ferramentas escolhidas já estavam instaladas e por isso se descarregou menos do que o previsto. Parecia parada, e não se percebia se tinha concluído.

- **A barra enche-se quando a instalação acaba** e fica verde; a vermelho se houve erros.
- **A mensagem começa por dizer o que aconteceu:** «Concluído — 4 instalada(s), 2 já estava(m)…», «Concluído com erros — …», «Terminou com erros — …» ou «Cancelado».
- **O resumo da procura de atualizações refaz-se depois de instalar**, para dizer o que ainda há por atualizar em vez de ficar com a contagem de antes.

## Setup

- Não há Setup publicado desta versão: saiu a 0.7.84 logo a seguir, que inclui estas alterações.

## Testes

- `tests/tool-updates-ui.cjs`: a barra a 100% e «Concluído» quando o trabalho acaba com menos bytes do que o previsto; «Concluído com erros» a vermelho quando há falhas.
- `node --check web/tool-updates.js` ok; `python -m ruff check .` sem achados. Só mudou a interface (JavaScript e CSS); a suite Python completa não foi repetida para esta versão (722 OK na 0.7.82).
- Confirmado na app instalada (0.7.82): Piper, KitAssets e GIMP atualizaram-se de verdade pelo painel — era o que faltava ensaiar dessas três.
