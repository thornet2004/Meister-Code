# Release 0.7.32 — texto para a página do GitHub

**Tag:** `v0.7.32` · **Título:** `MeisterCode 0.7.32` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.32-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O modelo de ajuda passa a tomar conta do pedido, com as ferramentas e os ficheiros do projecto.

## Instalar

Descarrega `Meister-IA-IDE-0.7.32-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
e00cda5b86f5757e0d1248f9f2791e75a00d84e8f2187565b24ad6a1188747b3
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.32-Setup.exe`

## O que muda

- **«Toma conta do trabalho»** (novo, e o modo por omissão). Em Configurações → Modelos ativos, ao lado do «🆘 Ajuda», há o campo «Como ajuda». Neste modo, quando o modelo da conversa fica bloqueado, o modelo de ajuda fica com a conversa, todas as ferramentas e os ficheiros do projecto, e leva o pedido até ao fim. Na tua mensagem seguinte volta o modelo da conversa.
- **Passagem automática em caso de loop.** À primeira repetição sem progresso, a app lembra o modelo de que pode passar o pedido. À segunda, passa-o ela própria ao modelo de ajuda.
- **«Só dá conselho (texto)»** continua a existir: é o modo das versões anteriores, em que o modelo de ajuda responde em texto e o da conversa aplica. O campo «Pedidos de ajuda» só aparece neste modo.
- **Custos.** A tomar conta do trabalho, todo o resto do pedido corre no provedor do modelo de ajuda, e a conversa inteira é-lhe enviada em cada ronda: gasta bastante mais do que os conselhos em texto. A passagem passa pela aprovação (no modo automático segue sem perguntar); se a recusares, o modelo da conversa continua sozinho.

O resto é o da 0.7.31 (ver `docs/RELEASE-0.7.31.md`).
