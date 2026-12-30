# MeisterCode 0.7.87

Data: 30/12/2026. Leva da 0.7.86 à 0.7.87.

## Conversa por voz: o nome passa a poder desligar-se

Configurações → Aparência → Conversa por voz tem agora o visto **«Só responder quando o chamo pelo nome»**. Desligado, o agente responde ao que ouvir sem ser chamado e o nome fica guardado para quando se voltar a ligar. Quem está sozinho, ou usa «Só responder à minha voz», não precisa do nome.

## Conversa por voz: a escuta depois do nome

Chamar só pelo nome, fazer uma pausa e dizer a pergunta falhava muitas vezes, mesmo com 15 segundos de escuta. Três defeitos corrigidos:

- **A pergunta dita enquanto o nome ainda estava a ser transcrito perdia-se.** A transcrição do nome demora um ou dois segundos; quem fazia uma pausa dessa ordem começava a pergunta nessa altura, e ao acabar a transcrição a app voltava ao estado «à escuta» e deitava fora o que já tinha apanhado. Agora uma frase que está a ser ouvida não é interrompida.
- **A janela contava pela hora errada.** Media-se quando a transcrição da pergunta acabava, não quando a pergunta começava; uma pergunta comprida podia cair fora. Agora conta o momento em que se começa a falar.
- **Com «Só responder à minha voz» ligado, o nome sozinho era muitas vezes recusado.** Uma palavra de meio segundo tem pouca voz para comparar. Agora, quando a frase é curta e a voz não é reconhecida, a app transcreve-a na mesma e só a aceita se for apenas o nome: abre a escuta, e é a pergunta a seguir que é comparada com a voz ensinada. Outra pessoa a dizer o nome não consegue mais do que abrir a escuta.

Quando a janela acaba sem pergunta, o «Sim? Diz a tua pergunta…» sai do estado.

Fica por resolver: um nome muito curto (duas ou três letras, como «Zé») tem de ser transcrito exatamente; se o Whisper escrever outra coisa, o nome não é reconhecido. Um nome mais comprido tolera uma letra trocada.

## Conversa por voz: confirmação mais natural

Depois de cada pedido o agente dizia quase sempre «vou ver e já te digo». Agora a confirmação pega no verbo do pedido: «Verifica se o servidor está ligado» → «Vou verificar, um instante.»; «Podes abrir o ficheiro?» → «Certo, vou abrir.». As perguntas levam uma frase leve («Deixa ver.», «Um instante.»), o resto uma frase geral, e nunca sai a mesma duas vezes seguidas. É feito na app, sem perguntar nada ao modelo, por isso continua imediato. Conhece cerca de 70 verbos; fora deles usa a frase geral.

## Conversa por voz: responde mais cedo e não corta frases a meio

Duas ideias tiradas do projeto RealtimeVoiceChat (só as ideias; nenhum código nem modelo dele):

- **A frase começa a ser transcrita antes de fechar.** Ao fim de 0,45 s de silêncio a transcrição arranca; se continuares calado, quando a frase fecha o texto já está adiantado ou pronto, em vez de só começar aí. A frase é transcrita uma só vez.
- **O tempo de espera depende do que disseste.** Frase que parece acabada fecha aos 0,7 s de silêncio (antes eram sempre 0,9 s). Frase que ficou a meio — acaba em vírgula ou numa palavra de ligação, como «verifica o ficheiro de…» — espera até 2 s por ti, e o que disseres a seguir vai junto, num só pedido.
- **A resposta começa pela primeira oração.** Quando a voz está parada e o modelo ainda não chegou ao ponto final, o agente diz já o que tem até à primeira vírgula.

Custo: se fizeres uma pausa de meio segundo e continuares, a transcrição antecipada é deitada fora e a frase inteira é transcrita outra vez quando acabares, o que nesse caso pode atrasar um pouco a resposta.

## Configurações → Aparência arrumada

A secção tinha dez campos numa só fila: os seletores apareciam sem texto e os botões ficavam altos e estreitos. Passou a estar em grupos, cada um na sua linha:

- **Geral:** tema, densidade e personalidade das respostas.
- **Conversa por voz:** voz e tom; uma caixa com o visto do nome, o nome e a escuta após o nome; outra caixa com «Só responder à minha voz», o rigor e os botões de ensinar e esquecer.

Em janelas estreitas os campos passam para a linha seguinte em vez de encolherem.

## Setup

- **Construído a 30/12:** `dist/Meister-IA-IDE-0.7.87-Setup.exe`, 106 786 644 bytes, SHA-256 `c2767c19828a14c5afc83b9f15b45bd993187baf1c0742bcc64c2beb9c6385cf`.
- Não foi instalado nem ensaiado depois de construído.
