# MeisterCode 0.7.86

Data: 30/12/2026. Leva da 0.7.85 à 0.7.86.

## Conversa por voz: só responder à minha voz

Até aqui, para o agente não responder a outras pessoas na sala era preciso chamá-lo pelo nome, e a frase perdia-se quando a transcrição escrevia o nome de outra maneira. Agora a app pode reconhecer a voz de quem a usa.

- **Ensinar a voz (uma vez):** Configurações → Aparência → «A minha voz» → **🎙 Ensinar a minha voz**. Lê-se o texto que aparece durante 22 segundos. A gravação não é guardada: fica só a impressão de voz (uma lista de números) na pasta de dados do utilizador.
- **Só responder à minha voz:** liga-se sozinho depois de ensinar. Na conversa por voz, cada frase ouvida é comparada com a voz ensinada antes de ser transcrita. Se for de outra pessoa, é ignorada, não é transcrita e não interrompe a resposta; o estado mostra «Outra voz (semelhança …) — ignorada».
- **O nome passa a ser opcional.** Continua a funcionar como antes para quem o quiser usar, sozinho ou junto com a voz.
- **Rigor:** tolerante, normal ou exigente. Frases de uma ou duas palavras têm pouca voz para comparar e pedem um pouco menos.
- **Esquecer:** apaga a impressão de voz e desliga a opção.
- Se o reconhecimento falhar (modelo em falta, por exemplo), a conversa avisa uma vez e responde a tudo, em vez de ficar surda.

Tudo corre no PC: o áudio não sai do computador nem fica no disco.

### O que isto não é

- **Não é uma proteção.** Uma gravação da voz, ou uma voz muito parecida, pode passar. Serve para o agente não se baralhar.
- Se outra pessoa falar por cima, a frase chega misturada e pode ser recusada.
- Com a opção ligada e sem nome definido, tudo o que o utilizador disser conta como pedido, mesmo quando fala para outra pessoa.

### Ferramenta nova na lista

**Reconhecer a minha voz (local)** — chave `SpeakerID`, cerca de 28 MB, precisa do núcleo das ferramentas. É o modelo CAM++ do projeto 3D-Speaker na versão ONNX publicada pelo sherpa-onnx no GitHub, com SHA-256 fixo. Corre no processador com o `onnxruntime` do núcleo, num processo à parte.

## Setup

- **Construído a 30/12:** `dist/Meister-IA-IDE-0.7.86-Setup.exe`, 106 784 265 bytes, SHA-256 `cc7f6cab372e41da70af229838b684980187ba5b0f028106c7c95ca17c299a7f`.
- A release no GitHub (com o `.exe` como ficheiro) é criada pelo dono.

## Testes

- Medido neste PC com o modelo verdadeiro e as duas vozes do Piper («miro» e «tugão») a fazerem de duas pessoas: a mesma voz deu 0,54–0,86 em frases de 1 a 3 s e 0,21–0,46 numa palavra só de meio segundo; a outra voz deu sempre entre −0,08 e 0,08. Cada comparação demorou 26–95 ms; ensinar a voz, 0,3–1,5 s.
- **Não ensaiado com voz humana nem com microfone verdadeiro.** As duas vozes sintéticas são fáceis de distinguir; duas pessoas parecidas dão valores mais próximos. Os limiares (0,38 / 0,46 / 0,55) vêm destas medições e podem precisar de afinação com a voz do utilizador.
- A instalação da ferramenta pela lista não foi ensaiada; o ficheiro foi descarregado à mão do mesmo endereço e o SHA-256 confere com o publicado.
- Ensaio de interface `tests/voice-chat-ui.cjs` (ponte simulada): ensinar, ignorar outra voz sem a transcrever, responder à voz do dono sem nome, esquecer — passa.
- `python -m ruff check .` sem achados; suite Python completa: 730 OK.
