# Release 0.7.39 — texto para a página do GitHub

**Tag:** `v0.7.39` · **Título:** `MeisterCode 0.7.39` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.39-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Podes escrever ao modelo enquanto ele trabalha, sem o parar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.39-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
5c81ba583cc9f0b94fd838791e7c34b92551ff47e3be5cf92afa5152c9e31d4d
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.39-Setup.exe`

## O que muda

- **Mensagem a meio do trabalho.** Com o modelo a trabalhar, a caixa de mensagem continua ativa e o botão de enviar fica ao lado do de parar. O que escreveres é entregue ao modelo a seguir ao passo em curso, e ele muda de rumo, usa a informação ou responde, sem o pedido parar. Antes era preciso parar, escrever e mandar continuar.
- A mensagem aparece na conversa marcada como «a meio do trabalho» e fica registada na resposta e nas ações do pedido.
- Se o modelo ia dar o trabalho por acabado quando escreveste, o pedido continua para ele ler a tua mensagem.
- Se o pedido acabar ou for parado antes de o modelo a ler, a mensagem volta para a caixa: nada se perde.

## A saber

- O modelo só lê a mensagem entre passos. Se estiver a meio de uma resposta longa ou de um comando demorado, lê-a quando esse passo acabar.
- A meio do trabalho só segue texto; os anexos vão na mensagem seguinte.
- Ficam no máximo 5 mensagens à espera de serem lidas.
- Vale para a janela da app. O acesso pelo telemóvel não envia mensagens a meio.

O resto é o da 0.7.38 (ver `docs/RELEASE-0.7.38.md`).
