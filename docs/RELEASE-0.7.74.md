# MeisterCode 0.7.74

Data: 26/12/2026. Leva da 0.7.73 à 0.7.74.

## Peças 3D para imprimir, pedidas no chat

Com a rig ligada e o modo agente ativo, pede-se uma peça por palavras («faz-me um dragão com 8 cm») ou dá-se uma imagem do projecto. O modelo usa a ferramenta nova `gerar_modelo_3d` e o ficheiro STL aparece na pasta do projecto, com uma pré-visualização na conversa: a imagem de origem e a peça vista de três lados.

- Altura à escolha, de 5 a 500 mm (100 por omissão).
- De uma imagem leva 1 a 2 minutos; de uma descrição, cerca de 4, porque a rig desenha primeiro a imagem.
- O fundo da imagem é tirado na rig. Nada sai da rede do dono.
- Nunca se escreve por cima de uma peça anterior. O botão Parar termina a espera (a rig acaba a peça que já começou).
- A resposta traz as medidas, o volume e um aviso quando a peça fica oca ou mal fechada.

**Não serve para peças com medidas certas** (caixas, suportes, encaixes): a ferramenta diz ao modelo para as fazer em código, por exemplo OpenSCAD.

Pode usá-la qualquer chave da rig, não só a do dono, uma peça de cada vez e na mesma fila das imagens.

**Precisa do porteiro novo e do serviço `trellis` na rig** (instalados a 26/12/2026). Com o porteiro antigo, a ferramenta explica que falta atualizá-lo.

## Limites

- Por descrição, a peça depende da imagem que a rig desenha; se não agradar, pede-se outra ou dá-se uma imagem.
- Peças com muitas fendas podem ficar ocas por dentro (vem no aviso).
- Se a rig tiver menos de 5 GB de RAM livres, recusa a peça e explica porquê, para não deitar abaixo o modelo de conversa.
- Nenhuma peça foi ainda aberta num fatiador nem impressa.

## Testes

- `tests/test_model3d.py` (7) na app; `testes/test_modelo3d.py` (6) no projeto da rig, com o porteiro verdadeiro e serviços a fingir.
- `python -m ruff check .` sem achados; suite Python: 668 testes, todos passam.
- Ensaio real (26/12/2026) com o `qwen3.8-coder390` e um porteiro de ensaio na rig: «um dragão pequeno sentado… 8 cm» → STL de 60,5 × 60,8 × 80 mm, fechado e maciço; uma imagem com fundo opaco → STL em 71 s. Um suporte com medidas certas foi para OpenSCAD, como devia.

- Depois de instalado: duas peças seguidas por descrição (263 e 251 s) e uma por imagem, pedida no chat (159 s), todas fechadas e maciças. Enquanto desenha a imagem, a rig fica quase sem RAM livre durante uns segundos; não caiu nada.

## Setup

`dist/Meister-IA-IDE-0.7.74-Setup.exe`, construído a 26/12/2026. A app instalada não foi aberta.

## SHA-256 do Setup

dc86636ed41bbbac31342ed37c4034960838fbb0010b1c533819948118b2cee8
(Tamanho: 106 073 064 bytes.)
