# MeisterCode 0.7.84

Data: 30/12/2026. Leva da 0.7.83 à 0.7.84.

## Procurar atualizações passa a instalá-las logo

Até aqui eram três passos: procurar, «Preparar atualização» e «Instalar selecionadas». O passo do meio não servia a quem usa a app — só obrigava a mais cliques.

- O botão passa a chamar-se **«Procurar e instalar atualizações»**: pergunta à origem de cada ferramenta e **instala logo** as que têm versão nova e se podem atualizar aqui, sem mais perguntas.
- Desapareceram o botão «Preparar as N atualizações» e a confirmação antes das ferramentas cuja instalação corre `npm`/`pip` sobre código novo. O cartão dessas continua a dizer que correm programas.
- Uma atualização que tenha ficado preparada e por instalar (por exemplo, a app fechada a meio) é instalada na procura seguinte.
- Só continua a pedir intervenção o caso em que **o nome do ficheiro mudou** na release: escolhe-se o ficheiro no cartão e «Atualizar com este ficheiro» instala logo.
- «Voltar à versão do catálogo» mantém-se, para desfazer uma atualização que corra mal.
- Quando não há nada por fazer, o resumo diz «Está tudo em dia».

### O que isto muda no risco

A versão nova continua a não ser revista por quem fez o catálogo, e agora instala-se sem um passo de confirmação — incluindo as ferramentas em que a instalação corre `npm` ou `pip` sobre código novo. Foi uma escolha do dono, a favor da simplicidade. As garantias do instalador são as mesmas: mesma origem que o catálogo indicava, SHA-256 fixo antes de instalar, e a instalação anterior só é trocada quando a nova está completa.

## Setup

- **Construído a 30/12:** `dist/Meister-IA-IDE-0.7.84-Setup.exe`, 106 774 454 bytes, SHA-256 `e5cc15421dc8fa75e05ddff4a2056dd4744af3a6190aa8ad8b45e9a484eba302`.
- A release no GitHub (com este `.exe` como ficheiro) é criada pelo dono.

## Testes

- `tests/tool-upstream-ui.cjs` reescrito para o fluxo de um só passo: procurar instala sem diálogos; acabar atualiza o resumo; procurar outra vez não reinstala nada; a origem voltar a mexer atualiza de novo; escolha do ficheiro; voltar ao catálogo.
- `node --check web/tool-updates.js` ok; `python -m ruff check .` sem achados. Suite Python completa repetida nesta versão: 722 OK.
- **Não ensaiado na app verdadeira:** o fluxo novo de ponta a ponta com instalação real.
