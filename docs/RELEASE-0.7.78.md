# MeisterCode 0.7.78

Data: 27/12/2026. Leva da 0.7.77 à 0.7.78.

## Enciclopédia da rig

- **Ferramenta `consultar_base`:** o modelo procura numa base única, guardada na rig e organizada por áreas, em vez de responder de memória. Traz documentação oficial de 13 linguagens e ferramentas, exemplos de comandos, segurança (OWASP, falhas já exploradas, D3FEND), reversing e conhecimento geral. Cada excerto vem com a fonte, a versão e o endereço.
- **Só aparece quando a rig tem a base.** Com outra rig, ou sem ela, a app funciona como antes.
- **As áreas são as que a rig disser:** juntar uma área ou uma fonte não obriga a atualizar a app.
- O que se procura vai só para a rig, sem emails, chaves nem pastas pessoais, e não fica registado. O que vem de lá é tratado como informação, nunca como ordem.

## Limites

- A pesquisa é por palavras: nas áreas técnicas o modelo tem de a escrever em inglês, e um sinónimo pode falhar.
- A base é uma fotografia da data em que foi feita; não se atualiza sozinha.
- O modelo decide quando consulta. Pode não o fazer quando devia.

## Testes

- `tests/test_knowledge.py` (8 novos). `python -m ruff check .` sem achados; suite Python: 705 testes, todos passam.
- **Com o `qwen3.8-coder390` verdadeiro**, duas corridas de cada modo, conferidas por regras que ele não via. Amostra pequena, e as perguntas foram escolhidas para incluir novidades de 2026 que ele dificilmente saberia. Corridas feitas antes de entrar o conhecimento geral.

| Pedido | Sem a base | Com a base |
|---|---|---|
| 11 perguntas técnicas exatas | 2 e 5 certas (na primeira errou 7; na segunda disse «não sei» em 6); 228 e 409 s | 11 e 10 certas, nenhuma errada; 223 e 257 s |
| Quatro funções com novidades do Python 3.14, 6 pontos | uma sem ficheiro (chegou ao limite), outra 5 de 6; 770 e 724 s | 6 e 6 de 6; 562 e 559 s |

- Procura medida na própria rig, com a base completa (5,4 milhões de excertos, 8,6 GB): a página certa nos três primeiros em 27 de 30 perguntas gerais e 37 de 40 técnicas; resposta típica de 11 a 27 ms, a pior 0,45 s. Noutras 30 técnicas, medidas no PC, 30 de 30.
- De ponta a ponta (código da app, porteiro da rig, base completa e `qwen3.8-coder390`), uma corrida de cada, com o pedido a mandar consultar a base: 4 de 4 perguntas técnicas (168 s) e 6 de 6 gerais (154 s), as duas ao mesmo tempo. As gerais não foram repetidas sem a base, por isso não provam ganho; numa delas (altitude do Pico) as procuras não mostraram a página certa entre os três primeiros resultados.
- A regra «sem `shutil`» do verificador contava uma simples menção num comentário; foi corrigida e as três respostas guardadas reavaliadas da mesma forma.
- A app instalada não foi aberta com esta versão.

## Setup

`dist/Meister-IA-IDE-0.7.78-Setup.exe`, construído a 27/12/2026. O executável leva a ferramenta nova e a versão 0.7.78; a app instalada não foi aberta.

## SHA-256 do Setup

6aa921c63ce6eb2eb7bbfd789939d5d25791db0d95138077a9e40947cdbc441f
(Tamanho: 106 719 466 bytes.)
