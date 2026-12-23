# Release 0.7.31 — texto para a página do GitHub

**Tag:** `v0.7.31` · **Título:** `MeisterCode 0.7.31` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.31-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Ao ligar o provedor local, a app mostra o modelo que a rig tem carregado.

## Instalar

Descarrega `Meister-IA-IDE-0.7.31-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
ebdd8e713186ec7bfcbd6225cd4c2c6e32d3a7442fc46a7aa063432f2eaf6035
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.31-Setup.exe`

## O que muda

- **Modelo ao ligar o provedor local.** Quando o modo local era ligado sem um modelo já escolhido, a app ia para o primeiro da lista. Se a rig tinha outro carregado, a primeira pergunta obrigava-a a trocar de modelo (minutos) e, sendo o primeiro só de texto, as imagens da conversa eram recusadas. Agora a app pergunta à rig o que tem carregado e mostra esse; se não houver nenhum, volta ao último que usaste; só em último caso escolhe o primeiro.
- **Pedido de ajuda fingido** (da 0.7.30): o modelo que escreve que pediu ajuda sem chamar a ferramenta é avisado e o pedido continua.

O resto é o da 0.7.29 (ver `docs/RELEASE-0.7.29.md`).
