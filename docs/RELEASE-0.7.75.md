# MeisterCode 0.7.75

Data: 27/12/2026. Leva da 0.7.74 à 0.7.75.

## Peças com medidas certas, compiladas e medidas na rig

A 0.7.74 fazia figuras; esta faz suportes, caixas, tampas, encaixes e adaptadores. O modelo escreve a peça em OpenSCAD (um ficheiro `.scad` do projecto) e usa a ferramenta nova `peca_openscad`: a rig compila-a, mede-a e devolve um relatório, e o modelo corrige até bater certo com o pedido.

- **O relatório é medido na peça, não copiado do código:** tamanho em X, Y e Z, cada furo (diâmetro, posição, de onde a onde vai, escareados incluídos), diâmetros por fora, sextavados para porcas, cavidades, parede mais fina, se está fechada, se ficou em bocados soltos e se assenta na mesa.
- O STL fica ao lado do `.scad`, com o mesmo nome. A versão corrigida substitui a anterior; um STL que não tenha saído daqui nunca é tocado.
- Quatro vistas da peça, com as medidas, aparecem na conversa. O modelo também as vê, se ler imagens.
- **Não é preciso instalar o OpenSCAD no PC.** Está na rig, por decisão do dono, para o modelo não depender da app: o Meister Chat do telemóvel faz o mesmo.

**Precisa do porteiro novo e do serviço `oficina` na rig** (instalados a 27/12/2026). Com o porteiro antigo a ferramenta explica-o e o `.scad` fica no projecto.

## Segurança

O código OpenSCAD é escrito por um modelo a pedido de qualquer pessoa com chave. Na rig corre numa caixa fechada (bwrap), sem rede nem acesso aos ficheiros, com 90 s e 1,5 GB de RAM no máximo.

## Limites

- Um só ficheiro por peça: `include` e `import` de outros ficheiros não funcionam.
- Curvas com muitos lados ou `minkowski()` podem passar os 90 s.
- As folgas (parafusos, encaixes) são valores habituais; cada impressora tem as suas.

## Testes

- `tests/test_model3d.py` (9, dois novos); `python -m ruff check .` sem achados; suite Python: 670 testes, todos passam.
- No projeto da rig: `testes/test_oficina.py` (5), `testes/test_modelo3d.py` (6), `testes/peca3d-ui.cjs`, e na rig `oficina/ensaio.py`, com peças de medidas conhecidas.
- Com o `qwen3.8-coder390` verdadeiro (27/12/2026), pela app: um suporte em L com dois furos M4 (200 s) e uma caixa existente alterada. Pelo chat: suporte, caixa, adaptador de tubos e tampa com quatro furos escareados, todos com as medidas certas no fim, em 1 a 3 versões e 1 a 6 minutos.
- **O que falhou e se corrigiu:** a primeira tampa saiu sem furos e o modelo afirmou que os tinha; agora declara quantos são e a rig confere. A caixa alterada perdeu o fundo sem ele dar por isso; agora o relatório avisa quando a peça está aberta de lado a lado.
- Nenhuma destas peças foi aberta num fatiador nem impressa.

## Setup

`dist/Meister-IA-IDE-0.7.75-Setup.exe`, construído a 27/12/2026. A app instalada não foi aberta.

## SHA-256 do Setup

9cc4944a7459c94706a804d431231ac5685ece387a4efc602da3529f012486da
(Tamanho: 106 077 920 bytes.)
