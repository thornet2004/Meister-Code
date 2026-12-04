# Release 0.7.19 — texto para a página do GitHub

**Tag:** `v0.7.19` · **Título:** `MeisterCode 0.7.19` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.19-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.18: a compactação da conversa passa a funcionar em conversas de poucas mensagens muito grandes.

## Instalar

Descarrega `Meister-IA-IDE-0.7.19-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
b3d4ed01b308d1331b72d433b5b651459b480efb3596a91cc58010f674a73232
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.19-Setup.exe`

## O que muda

- **Medidor de contexto a 300 % e a conversa nunca compactava.** A compactação só actuava em conversas com mais de 12 mensagens. Um trabalho de agente com centenas de ações cabe em três ou quatro mensagens enormes, por isso a conversa crescia sem parar e a app cortava-a às cegas em cada pedido. Agora a compactação decide pelo tamanho: resume o que já não cabe e deixa por inteiro só as mensagens recentes que cabem em cerca de 30 % da janela do modelo.
- **Compactação automática antes de cada pedido e de cada «Continuar»**, quando a conversa guardada já vai a 90 % da janela (com a opção de compactação automática ligada, que é o normal).
- **Resumo com o fim do trabalho.** O texto dado ao modelo para resumir passa a incluir o fim de cada turno grande, e não só o princípio.
- O botão «compactar» usa a mesma regra. A conversa inteira continua guardada ao lado e pode ser reposta.

O resto é o da 0.7.18 (ver `docs/RELEASE-0.7.18.md`).
