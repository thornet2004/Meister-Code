# Release 0.7.9 — texto para a página do GitHub

**Tag:** `v0.7.9` · **Título:** `MeisterCode 0.7.9` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.9-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.8, com ideias trazidas do OpenCode (código aberto).

## Instalar

Descarrega `Meister-IA-IDE-0.7.9-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
58da1af73b9040f7e28a4cb16f1293fab4bce18a5bf43bb667755e7752d37b97
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.9-Setup.exe`

## O que muda

- **O pedido acaba com um ponto de situação, não a seco.** Quando se atinge um limite do pedido (chamadas ou repetições), em vez de parar de repente, o modelo faz uma última ronda sem ferramentas e deixa um resumo: o que ficou feito, o que falta e o próximo passo. Nos limites de tempo, tokens e custo não se gasta mais nada.
- **Resposta cortada por tamanho: texto melhor.** Quando a resposta é cortada no limite de tamanho e continua sozinha, o aviso ao modelo pede-lhe agora para **partir o que falta em pedaços mais pequenos** (ficheiros e respostas mais curtos), para não voltar a bater no mesmo limite.
- **Compactação com antecedência.** Quando a conversa se aproxima do limite da janela, o resumo começa a ser escrito em segundo plano no fim do pedido; quando a compactação for mesmo precisa, o resumo já está pronto e não há espera.
- **Cérebro mais completo nos projetos novos.** O `progresso.md` criado com cada projeto passa a ter as secções Objetivo, Requisitos, Decisões, Estado do trabalho (Feito / A fazer / Bloqueado), Próximo passo, Ficheiros relevantes e Contexto importante.

O resto é o da 0.7.8 (ver `docs/RELEASE-0.7.8.md`).
