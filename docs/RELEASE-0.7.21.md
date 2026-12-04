# Release 0.7.21 — texto para a página do GitHub

**Tag:** `v0.7.21` · **Título:** `MeisterCode 0.7.21` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.21-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.20: um pedido com centenas de ações deixa de morrer com «este pedido não cabe, mesmo depois de encurtado».

## Instalar

Descarrega `Meister-IA-IDE-0.7.21-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
76ee0478648004a7c356401b9915211d2168583d19edfc573d94b24f14e62c25
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.21-Setup.exe`

## O que muda

- **«O modelo escolhido só tem janela de contexto para … tokens e este pedido não cabe, mesmo depois de encurtado».** Num pedido longo, cada ação do agente acrescenta duas mensagens pequenas. Com centenas delas a janela enchia e a app não tinha nada que soubesse cortar: os resultados já estavam encurtados e nenhuma mensagem era grande. Agora, quando o pedido se aproxima do limite, a app retira as rondas de ferramentas mais antigas desse pedido e deixa uma nota a dizer quantas saíram; as mais recentes ficam.
- O corte é feito com folga, para não se repetir em todas as rondas (o que obrigava o servidor a reprocessar o contexto inteiro de cada vez).

O resto é o da 0.7.20 (ver `docs/RELEASE-0.7.20.md`).
