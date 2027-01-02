# MeisterCode 0.7.102

Data: 02/01/2027. Leva da 0.7.101 à 0.7.102.

## Memória do projeto e ordem de trabalho obrigatória

Cada projeto já tinha o seu `progresso.md` (o estado de agora). Passa a ter também uma pasta `memory/`, e o agente passa a ser obrigado a planear antes de mexer em vários ficheiros.

### Diário escrito pela app

No fim de cada pedido em que o agente alterou ficheiros, correu comandos, fez um plano ou uma prova, a app escreve uma entrada em `memory/diario.md`: o que foi pedido, os ficheiros alterados, como ficou o plano, quantos passos (e quantos falharam), o que a prova deu e o início da resposta. É a app que escreve, não o modelo: não gasta rondas e não depende de ele se lembrar. Guarda as últimas 200 entradas; o modelo recebe as 4 mais recentes em cada pedido.

### Notas de factos duradouros

Ferramenta nova `nota_guardar(nome, descricao, texto)`: o modelo guarda um facto por nota em `memory/<nome>.md` (uma decisão e o porquê, uma armadilha, como se corre ou publica, uma preferência) e a app mantém o índice `memory/MEMORY.md`. O índice segue em cada pedido; a nota só é lida quando a tarefa lhe diz respeito. O mesmo nome substitui a nota; texto vazio apaga-a. O que parecer uma chave ou palavra-passe é recusado.

### Planear primeiro

Sem lista de tarefas (`tarefas_definir`), a app **recusa** alterar um segundo ficheiro diferente no mesmo pedido, até o modelo escrever o plano. Antes era só um aviso ao terceiro ficheiro. Uma alteração a um só ficheiro passa sem plano; o `progresso.md` e a pasta `memory/` não contam; uma lista por acabar de um pedido anterior conta como plano. Se o modelo insistir sem planear, ao fim de duas recusas a app deixa passar e di-lo nos passos, para o pedido não encravar.

### Verificar antes de dar por feito

Quando a app pede a prova do trabalho e o modelo não a declara, a resposta passa a dizer «Não conferido», em vez de acabar como se estivesse conferido.

### Definições

Configurações → Agente: a opção «Planear primeiro» mudou de texto, e há uma opção nova «Memória do projeto». As duas vêm ligadas.

## Ensaio

- Testes novos: `tests/test_project_memory.py` (12).
- Com o modelo da rig (`qwen3.8-coder390`), três pedidos, uma corrida de cada:
  - dois ficheiros (módulo e testes): a app recusou o segundo ficheiro, o modelo escreveu o plano e a prova, acabou com 3 de 3 tarefas e a prova a passar; o diário ficou certo;
  - um pedido que dependia de uma nota: o modelo leu `memory/publicar.md` e usou o que lá estava;
  - «guarda isso para o futuro»: o modelo chamou `nota_guardar` e a app criou a nota e o índice.

O ganho de acerto do plano obrigatório não foi medido. Não foi ensaiado na app aberta, com a interface.

## Setup

`Meister-IA-IDE-0.7.102-Setup.exe`, 106 797 505 bytes, SHA-256 `f7954cbec9df07620832b04c4f599d36560019e75c4739a593d5ffc2c7c4adb1`. O pacote não foi instalado nem aberto.
