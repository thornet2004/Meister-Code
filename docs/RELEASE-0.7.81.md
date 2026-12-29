# MeisterCode 0.7.81

Data: 29/12/2026. Leva da 0.7.80 à 0.7.81.

## Procurar atualizações das ferramentas no GitHub

Até aqui a app só conhecia a versão de cada ferramenta que vinha no seu catálogo: uma ferramenta só «tinha atualização» quando saía uma versão nova da app. Agora a app pergunta diretamente ao GitHub de cada ferramenta.

- **Botão «Procurar atualizações no GitHub»** no painel «Atualizar ferramentas». Só consulta: para cada ferramenta que vem do GitHub, vê qual é a release mais recente (ou o commit mais recente, nas que se descarregam como código-fonte) e compara com a do catálogo. Nada é descarregado nem alterado.
- **Em cada cartão** fica o resultado: «está na versão mais recente», «versão nova no GitHub: X (catálogo: Y)», ou porque não se conseguiu verificar.
- **«Preparar atualização»** (numa ferramenta, ou em todas de uma vez): a app monta a entrada da versão nova — o mesmo modo de instalar, com o endereço e o SHA-256 da versão nova — e guarda-a na pasta de dados (`Ferramentas\atualizacoes.json`). A ferramenta passa a «Atualização disponível» e instala-se pelo botão de sempre, com as verificações de sempre.
- **«Voltar à versão do catálogo»** desfaz uma atualização preparada.
- Quando uma versão nova da app trouxer o catálogo atualizado para essa ferramenta, a atualização preparada deixa de valer sozinha: manda o catálogo.

### De onde vem a confiança na versão nova

- É descarregada por HTTPS do **mesmo repositório** que o catálogo já indicava.
- O SHA-256 é o que o GitHub publica para o ficheiro da release; quando não publica (releases antigas, código-fonte por commit), é o do ficheiro descarregado ao preparar, e fica fixo a partir daí.
- Uma atualização preparada só pode mudar a versão: não acrescenta passos, não corre programas novos, não muda a pasta nem descarrega de outro sítio. Um ficheiro `atualizacoes.json` alterado à mão para fazer mais do que isso é ignorado, com aviso.
- **Não é uma versão revista por quem fez o catálogo.** Uma versão nova pode ter mudado de estrutura e a app deixar de a encontrar; nesse caso a instalação falha no fim e volta-se à versão do catálogo.

### O que não se atualiza sozinho

- **O núcleo** (Python, Node, 7-Zip): muda com a app.
- **Ferramentas cuja instalação corre passos presos à versão** (npm, compilação, instaladores): a app diz que há versão nova, mas a atualização vem com a app.
- **Releases em que não é claro qual é o ficheiro** (o nome mudou): a app diz que há versão nova e não arrisca.
- **Ferramentas que não vêm do GitHub** por release nem por commit (nodejs.org, PyPI, sigrok, etc.): sem verificação.
- **Repositórios privados**: só com o token do GitHub posto.

O GitHub limita as consultas sem conta a 60 por hora e uma procura gasta cerca de 40: duas procuras a sério na mesma hora já não cabem (visto no ensaio). Por isso as respostas ficam em memória 20 minutos — repetir o botão nesse tempo não gasta consultas — e, quando o limite é atingido, a app diz-o. Com o token do GitHub posto o limite deixa de se notar.

## A lista privada do dono também se lê da pasta de dados

A 0.7.79 trouxe as ferramentas de repositórios privados do GitHub, descritas numa lista à parte (`tools_manifest_privado.json`). Essa lista só era lida ao lado do manifesto da app — e o pacote de distribuição nunca a leva, de propósito. Resultado: na app **instalada** a lista não existia, e as ferramentas privadas nem apareciam.

- **A app passa a ler também `Ferramentas\tools_manifest_privado.json`**, na pasta de dados. O dono põe lá o ficheiro uma vez; fica de fora do Setup e sobrevive às atualizações da app.
- Uma entrada dessa lista substitui outra privada com a mesma chave, mas **nunca** uma ferramenta do catálogo da app. Entradas inválidas ou um ficheiro estragado são ignorados com aviso.
- Com a entrada a indicar a pasta onde a ferramenta já está (`folder`), uma cópia antiga posta à mão aparece como «Atualização disponível» e é atualizada no sítio.

## Limites

- A atualização junta por cima: substitui os ficheiros com o mesmo nome e não apaga os que deixaram de existir.
- A procura é feita a pedido; a app não procura sozinha em segundo plano.

## Setup

- **Construído a 29/12:** `dist/Meister-IA-IDE-0.7.81-Setup.exe`, 106 740 876 bytes, SHA-256 `bf2ba87d64d5517842ef2079fd8659c6217e3687afd7d7fa7a5594624f076021`.
- A release no GitHub (com este `.exe` como ficheiro) é criada pelo dono.

## Testes

- `tests/test_tool_updates.py` (8): procura por release, por commit e em repositório privado; o que não se atualiza sozinho e porquê; limite de consultas; preparar e instalar; ficheiro com SHA diferente do publicado é rejeitado e a instalação anterior fica; um `atualizacoes.json` que tente mais do que mudar a versão é ignorado.
- `tests/test_tool_installer.py`: lista privada na pasta de dados.
- `tests/tool-upstream-ui.cjs`: o fluxo procurar → preparar → voltar ao catálogo na interface.
- Ensaio verdadeiro contra o GitHub (29/12): 56 ferramentas consultadas em 4 s, 19 com versão nova (12 atualizáveis aqui); duas atualizadas de ponta a ponta numa pasta de ensaio (uma por release, uma por commit).
- `python -m ruff check .` sem achados; suite Python completa a passar.
