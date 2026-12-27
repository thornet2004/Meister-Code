# MeisterCode 0.7.76

Data: 27/12/2026. Leva da 0.7.75 à 0.7.76.

## Provar que acabou

Um modelo local diz «está feito» com a mesma convicção quando está e quando não está. Agora, num trabalho que crie ou mude código, o modelo declara com `prova_definir` o que tem de ficar a funcionar e como se confere, e **é a app que confere**, antes de dar o pedido por acabado.

- **Comando:** corre na pasta do projecto e compara o código de saída e o que o programa escreveu.
- **Página:** abre-a num Edge ou Chrome invisível, com um perfil vazio, escreve, carrega nos botões, recarrega, e exige o texto pedido. Um erro na consola chumba. Não mexe no browser que está à vista.
- **Ficheiro:** existe, não está vazio e tem o texto.
- **Só a pessoa pode confirmar:** fica dito como tal, com 👤, e não como feito.

O que falhar volta para o modelo com a evidência, até três vezes. Se continuar a falhar, o pedido acaba como **não validado**. O bloco «Conferido pela app» no fim da resposta é escrito pela app: um igual escrito pelo modelo é retirado, e um ponto que falhou e desaparece da lista fica à vista.

Se o modelo não declarar nada, a app pede-lho ao primeiro ficheiro de código alterado e, sem testes do projecto que passem, mais uma vez no fim. Nunca bloqueia: sem declaração, o pedido acaba como antes.

Liga-se e desliga-se em **Configurações → Agente → Provar que acabou** (ligado por omissão).

## Segurança

As provas passam pelas mesmas aprovações dos comandos do agente, incluindo a confirmação obrigatória dos perigosos, e fazem cópia de segurança do projecto antes. No fim, **a app repõe os ficheiros que já existiam e que uma prova tenha mudado ou apagado**, e di-lo na resposta; os que a prova criou ficam. As páginas só podem ser ficheiros do projecto ou servidores deste PC.

## Limites

- Quem escolhe as provas é o modelo: uma prova fraca passa e o trabalho pode ter outros defeitos. O bloco mostra o que foi conferido, para se poder julgar.
- Custa tempo: nos ensaios, pedidos de um minuto passaram a dois ou mais.
- A reposição cobre o que as cópias da app cobrem: até 8 MB por ficheiro, 64 MB e 10 000 ficheiros no total, dentro do projecto. Não cobre bases de dados de servidores nem ficheiros fora dele.
- Não vê o aspeto das páginas nem conduz programas com janela; para isso continua a haver «Ver antes de dar por feito».
- Só no agente principal; os subagentes ficam com a verificação do projecto.

## Testes

- `tests/test_work_proof.py` (16 novos), com um modelo de ensaio que afirma um resultado falso: a app recusa-o. `python -m ruff check .` sem achados; suite Python: 686 testes, todos passam. `tests/lessons-ui.cjs` (configurações do agente) passa.
- **Com o `qwen3.8-coder390` verdadeiro** (27/12/2026), quatro pedidos com e sem a prova, conferidos por provas que ele não via. **Não se mediu ganho de acerto: ele acertou em todos também sem a prova.** São poucas corridas e pedidos pequenos. O que a prova deu foi evidência em vez de uma afirmação, e custou tempo:

| Pedido | Sem | Com |
|---|---|---|
| Lista de compras numa página | certo, 70 s | certo, 129 e 246 s |
| Consertar um conversor | certo, 69 s | certo, 119 s |
| Médias de um ficheiro de notas | certo, 434 s | certo, 238 s |
| Consertar e ampliar uma página de despesas | certo, 172 e 287 s | certo, 328 e 232 s |

- **O que os ensaios apanharam e se corrigiu:** o PowerShell trocava o código de saída 2 por 1 e a prova chumbava um programa certo; e, noutra corrida, a prova escrita pelo modelo gravou por cima do ficheiro de dados da pessoa. Os números das notas são da versão corrigida.

## Setup

`dist/Meister-IA-IDE-0.7.76-Setup.exe`, construído a 27/12/2026. A app instalada não foi aberta.

## SHA-256 do Setup

b12bfa31813bdfe8403c9850eb8a4f7b72cbafc9b82afeadb35083bf6bbc85e3
(Tamanho: 106 113 449 bytes.)
