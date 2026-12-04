# Release 0.7.16 — texto para a página do GitHub

**Tag:** `v0.7.16` · **Título:** `MeisterCode 0.7.16` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.16-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.15: um trabalho longo num modelo de janela pequena deixa de parar por a janela de contexto encher.

## Instalar

Descarrega `Meister-IA-IDE-0.7.16-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
bdb96cd53f6c0c60469be7c60f95d0e03801a357078957689b256d60cef0881e
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.16-Setup.exe`

## O que muda

- **«O provedor interrompeu a resposta (length)» por falta de janela.** A app estimava o tamanho do pedido por baixo; o pedido entrava com a janela do modelo quase cheia e a resposta era cortada a meio. Agora a app mede, em cada resposta, quantos tokens o servidor contou de facto, e encurta o contexto antes de a janela encher, deixando espaço para responder.
- **«request (… tokens) exceeds the available context size» ao carregar em «Continuar».** Numa conversa curta com um turno muito grande não havia nada que a app soubesse cortar. Passa a cortar o meio das mensagens maiores (ficam o princípio e o fim; as instruções não se tocam) e a repetir o pedido até caber. Se mesmo assim não couber, a mensagem diz isso em português em vez do erro do servidor.
- A continuação automática depois de uma resposta cortada passa de 3 para 8 vezes por pedido.

O resto é o da 0.7.15 (ver `docs/RELEASE-0.7.15.md`).
