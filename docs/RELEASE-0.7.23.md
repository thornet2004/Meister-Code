# Release 0.7.23 — texto para a página do GitHub

**Tag:** `v0.7.23` · **Título:** `MeisterCode 0.7.23` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.23-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena correção sobre a 0.7.22: um projeto com ficheiros grandes deixa de fazer o pedido do agente acabar em erro.

## Instalar

Descarrega `Meister-IA-IDE-0.7.23-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
a5e3db4d191a842b018647aedd1d1f5ea95c81af712edd6644b49fce66070070
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.23-Setup.exe`

## O que muda

- **«ValueError: Projeto excede os limites de tamanho da validação».** Quando o agente acaba um trabalho que alterou ficheiros, a app calcula uma impressão digital do projeto para saber se o código mudou desde a última verificação. Essa conta recusava-se se houvesse um ficheiro acima de 8 MiB, mais de 64 MiB no total ou mais de 10 000 ficheiros, e o pedido acabava em erro. Um projeto com imagens, sons ou vídeo passa disso com facilidade.
- Agora a conta nunca pára o pedido: os ficheiros grandes, e o que passar desses limites, entram pelo tamanho e pela data de alteração em vez do conteúdo. O código continua a contar pelo conteúdo.

O resto é o da 0.7.22 (ver `docs/RELEASE-0.7.22.md`).
