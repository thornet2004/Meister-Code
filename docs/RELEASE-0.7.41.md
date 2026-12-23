# Release 0.7.41 — texto para a página do GitHub

**Tag:** `v0.7.41` · **Título:** `MeisterCode 0.7.41` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.41-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O modelo guarda o que descobre num binário, aprende com o que falhou, é avisado para planear e pode perguntar uma coisa concreta sobre uma imagem.

## Instalar

Descarrega `Meister-IA-IDE-0.7.41-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.41-Setup.exe`

## O que muda

- **Caderno de análise de um binário (`binario_anotar`).** O modelo guarda o que descobre: uma nota, com o offset e o nome que deu à função ou ao dado. O caderno fica no projecto e aparece logo quando o ficheiro volta a ser identificado, por isso a análise continua noutra conversa. As alterações feitas com `binario_alterar` ficam lá registadas sozinhas.
- **Aprender com os erros.** Quando um pedido teve passos falhados antes de acertar, na revisão final o modelo é convidado a guardar uma lição curta (`licao_guardar`): a situação e o que resulta. Em pedidos parecidos, até três lições seguem para o modelo logo no início. Valem para todos os projectos.
- **Lições à vista.** Em Configurações → Agente há a lista das lições guardadas, com um botão para apagar cada uma, e a opção para desligar.
- **Planear.** Ao terceiro ficheiro alterado sem lista de tarefas, o modelo é avisado, uma vez, para escrever o plano antes de continuar. Desliga-se em Configurações → Agente.
- **Pergunta sobre a imagem.** `browser_ver`, `ver_imagem` e `ver_janela` aceitam uma «pergunta». Quando a imagem é descrita por outro modelo (olhos emprestados), esse modelo responde primeiro à pergunta e só depois descreve o resto.
- **Ampliar uma zona de uma imagem do projecto.** `ver_imagem` aceita x, y, largura e altura e mostra só esse retângulo, ampliado até 4 vezes.

## A saber

- As lições são escritas pelo modelo. Se uma estiver errada, apaga-a na lista; uma lição só é lembrada quando a situação tem pelo menos duas palavras em comum com o pedido.
- A lição só é sugerida quando há revisão final (ou seja, quando o pedido alterou código) e pelo menos dois passos falharam.
- A pergunta sobre a imagem só muda alguma coisa com modelos que não leem imagens; os outros veem a imagem directamente.
- O aviso para planear é um aviso: o modelo pode continuar sem escrever o plano.

O resto é o da 0.7.40 (ver `docs/RELEASE-0.7.40.md`).
