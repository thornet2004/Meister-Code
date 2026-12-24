# Release 0.7.69 — texto para a página do GitHub

**Tag:** `v0.7.69` · **Título:** `MeisterCode 0.7.69` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.69-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A app passa a descobrir e recalcular sozinha o campo que guarda o **tamanho** dentro de um ficheiro binário — o par que faltava ao solucionador de checksums.

## Instalar

Descarrega `Meister-IA-IDE-0.7.69-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
6b340731568d0f55997c17467a89a46b0afd92fb50f2d37cade7e949b3f1db46
```

(Tamanho: 106 036 073 bytes.)

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.69-Setup.exe`

## O que muda

- **Solucionador do campo de tamanho.** Muitos formatos (firmware, ZIP, protocolos, estruturas TLV) guardam o comprimento num campo de 1, 2 ou 4 bytes. Ao alterar um binário de forma que mude o tamanho, esse campo tem de ser reajustado — e era aí que o modelo tropeçava (acertava os dados mas deixava o campo velho).
  - `binario_ver acao=tamanho` descobre o campo: experimenta campos de 1/2/4 bytes (little/big-endian) e fica com os que cumprem a regra «valor = tamanho do ficheiro menos um excesso fixo» em todos os ficheiros de `exemplos` (outras versões do mesmo formato prendem o excesso e afastam coincidências).
  - `binario_alterar` só com `tamanho=<fórmula>` recalcula o campo depois da edição — **antes** do campo de verificação, que costuma cobri-lo.
- Funciona exatamente como o solucionador de checksums da 0.7.64, agora para o comprimento.

## A saber

- A ordem certa numa edição que muda o tamanho: alterar o texto → recalcular o **tamanho** → recalcular a **verificação** (o CRC cobre o campo do tamanho).
- O resto é o da 0.7.68.
