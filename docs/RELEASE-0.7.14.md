# Release 0.7.14 — texto para a página do GitHub

**Tag:** `v0.7.14` · **Título:** `MeisterCode 0.7.14` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.14-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.13: o pedido deixa de parar em «Limite de chamadas de ferramentas atingido».

## Instalar

Descarrega `Meister-IA-IDE-0.7.14-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup 0.7.14 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.14-Setup.exe`

## O que muda

- **Os pedidos deixam de ter teto de chamadas, de tokens e de tempo.** Por omissão havia três tetos por pedido: 100 chamadas de ferramentas, 4 milhões de tokens e 30 minutos. Num trabalho longo o pedido parava com «Limite de chamadas de ferramentas atingido» e era preciso carregar em «Continuar». Agora os três vêm a 0, que significa «sem limite», e os tetos antigos que estavam guardados numa instalação anterior são limpos uma vez, ao abrir. O pedido acaba quando o modelo termina ou quando carregas em Parar.
- **Quem quiser um teto continua a poder tê-lo.** Em «Processos / Git» → «Limites por pedido» podes pôr um valor em qualquer dos três, ou um custo máximo estimado. **Atenção com modelos pagos:** sem limites, um pedido que não termine continua a gastar créditos até o parares; aí vale a pena definir um custo máximo.

O resto é o da 0.7.13 (ver `docs/RELEASE-0.7.13.md`).
