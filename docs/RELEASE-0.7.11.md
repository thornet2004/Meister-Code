# Release 0.7.11 — texto para a página do GitHub

**Tag:** `v0.7.11` · **Título:** `MeisterCode 0.7.11` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.11-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.10: a primeira pergunta a um modelo de janela de contexto pequena deixa de rebentar o contexto.

## Instalar

Descarrega `Meister-IA-IDE-0.7.11-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
4f637ae00aa1d0ea2dc9f4db553e43494652c962a95674caf7fba0183d2ef750
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.11-Setup.exe`

## O que muda

- **A primeira pergunta deixa de rebentar o contexto num modelo de janela pequena.** Em modelos locais com uma janela de contexto apertada (por exemplo 32 768 tokens), o pedido podia ser recusado logo à primeira pergunta — «request (… tokens) exceeds the available context size (…)» — porque o prompt-base (instruções + ferramentas + o contexto do código do projeto) já enchia quase toda a janela e, não havendo ainda resultados de ferramentas para encurtar, não havia nada para cortar. Agora, quando o pedido não cabe, a app **larga o contexto do projeto injetado** (os excertos do código que vão no prompt por conveniência) — o modelo pode sempre voltar a lê-los com as ferramentas quando precisar. A tua pergunta vai sempre.
- **Mensagem clara quando mesmo assim não cabe.** Se, depois de encurtar tudo o que se pode, o pedido continuar a não caber e não houver histórico para resumir, a app explica em texto simples que o modelo escolhido tem a janela pequena demais para este pedido (e sugere um modelo com janela maior, encurtar a pergunta, ou desligar ferramentas/contexto que não precises) — em vez do erro «HTTP 400» cru.

O resto é o da 0.7.10 (ver `docs/RELEASE-0.7.10.md`).
