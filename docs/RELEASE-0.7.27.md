# Release 0.7.27 — texto para a página do GitHub

**Tag:** `v0.7.27` · **Título:** `MeisterCode 0.7.27` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.27-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A conversa deixa de te arrastar para a última linha enquanto lês, e passa a abrir no fim.

## Instalar

Descarrega `Meister-IA-IDE-0.7.27-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
36961196a14b8e378416c976795c3647798c18b2ef1cb1a563262cf85afcfed1
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.27-Setup.exe`

## O que muda

- **Ler enquanto o agente escreve.** Se subires na conversa para ler algo, ela fica onde a deixaste: o agente continua a escrever, mas já não te puxa para a última linha. Quando voltas ao fim, a conversa volta a acompanhar o que ele escreve.
- **Botão «↓» para ir ao fim.** Sempre que não estás no fim da conversa aparece um botão redondo ao centro, por cima da caixa de mensagem. Um clique leva-te à última linha.
- **A conversa abre no fim.** Ao reabrir a app ou mudar de conversa, ela aparecia no início ou a meio, porque o conteúdo ainda crescia depois de desenhado (imagens, código realçado). Agora fica no fim.
- Enviar uma mensagem leva-te sempre ao fim. Quando o agente acaba e estavas a ler mais acima, ficas onde estavas.

O resto é o da 0.7.26 (ver `docs/RELEASE-0.7.26.md`).
