# Release 0.7.47 — texto para a página do GitHub

**Tag:** `v0.7.47` · **Título:** `MeisterCode 0.7.47` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.47-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Segunda opinião sobre as alterações, a pedido.

## Instalar

Descarrega `Meister-IA-IDE-0.7.47-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.47-Setup.exe`

## O que muda

- **Segunda opinião no painel «Alterações».** Ao ver as alterações de um pedido, o botão «Segunda opinião de …» envia as diferenças desse pedido ao modelo de ajuda e mostra o que ele acha: erros, o que o pedido pedia e ficou por fazer, e o que convém confirmar a correr.
- **Só a pedido.** Nada é enviado sozinho: só quando carregas no botão. O botão diz a que modelo e provedor vai.
- **Diz o que enviou.** Por baixo da resposta fica a lista dos ficheiros enviados, os que ficaram de fora e porquê, e os tokens gastos.

## A saber

- Precisa de um modelo de ajuda escolhido em Configurações (não pode ser um modelo da rig). Sem ele o botão fica apagado.
- As diferenças saem do PC para o provedor desse modelo e o pedido gasta créditos.
- Ficheiros que parecem guardar segredos (`.env`, chaves) nunca são enviados; o modelo é só avisado de que existem. Diferenças muito grandes são cortadas.
- O modelo só vê as diferenças: não vê o resto do projecto nem corre nada. É uma opinião, não uma verificação.
- A resposta fica à vista enquanto a app estiver aberta; não é guardada na conversa.

O resto é o da 0.7.46 (ver `docs/RELEASE-0.7.46.md`).
