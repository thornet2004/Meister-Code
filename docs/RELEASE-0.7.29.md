# Release 0.7.29 — texto para a página do GitHub

**Tag:** `v0.7.29` · **Título:** `MeisterCode 0.7.29` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.29-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Passas a escolher quantas vezes o modelo da conversa pode pedir ajuda em cada pedido teu.

## Instalar

Descarrega `Meister-IA-IDE-0.7.29-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
e6515a912ff7bf5024993e360c514c084603e1d955e32e357f21e267d4642bdd
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.29-Setup.exe`

## O que muda

- **Campo «Pedidos de ajuda»**, ao lado do «🆘 Ajuda» em Configurações → Modelos ativos: 1, 3, 6, 10, 20 ou 50 por pedido, ou **Sem limite**. Sem escolha, continua a ser 6.
- A contagem recomeça a cada mensagem tua.
- Com «Sem limite», o que trava a despesa são os limites gerais do pedido (chamadas, tempo, tokens e custo), se os tiveres definidos. Cada pedido de ajuda gasta créditos do provedor escolhido.

O modelo de ajuda chegou na 0.7.28 (ver `docs/RELEASE-0.7.28.md`).
