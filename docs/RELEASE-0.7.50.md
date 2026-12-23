# Release 0.7.50 — texto para a página do GitHub

**Tag:** `v0.7.50` · **Título:** `MeisterCode 0.7.50` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.50-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O acesso remoto volta sozinho depois de o PC reiniciar, e a app diz porque é que o telemóvel não entra.

## Instalar

Descarrega `Meister-IA-IDE-0.7.50-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.50-Setup.exe`

## O que muda

- **«Abrir a app quando o Windows arranca».** Caixa nova no painel «Acesso remoto» (`/remote-control`). Junto com «Ligar sozinho quando a app abre», o acesso pelo telemóvel volta sem ninguém ir ao PC, mesmo depois de um reinício.
- **«Verificar ligação».** Um botão no mesmo painel que verifica, deste PC, o que pode impedir o telemóvel de entrar: se o acesso está ligado, se a app responde em cada endereço, de que tipo é a rede para o Windows e se a firewall deixa entrar pedidos para a app. Cada verificação aparece numa linha, com o que fazer quando falha.

## A saber

- As duas caixas vêm desligadas.
- «Abrir com o Windows» é uma entrada só do teu utilizador no arranque do Windows; não pede administrador e sai quando desmarcas a caixa. A app abre depois de iniciares sessão no Windows, não antes.
- «Verificar ligação» só lê; não muda a firewall nem a rede. Quando falta uma regra, diz onde a pôr.
- A verificação é feita deste PC. Não vê o router nem o telemóvel: se aqui estiver tudo em ordem, o que resta é a rede do telemóvel (rede de convidados, isolamento entre dispositivos, VPN desligada).

O resto é o da 0.7.49 (ver `docs/RELEASE-0.7.49.md`).
