# Release 0.7.64 — texto para a página do GitHub

**Tag:** `v0.7.64` · **Título:** `MeisterCode 0.7.64` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.64-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A app passa a descobrir sozinha a fórmula do campo de verificação (checksum/CRC) de um ficheiro binário e a recalculá-lo depois de uma alteração.

## Instalar

Descarrega `Meister-IA-IDE-0.7.64-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(preenche quando o Setup 0.7.64 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.64-Setup.exe`

## O que muda

- **Descobrir a verificação de um binário (ação `verificacao` da ferramenta `binario_ver`).** Em vez de o modelo adivinhar, a app experimenta as fórmulas comuns (somas e complementos, XOR, CRC-8, várias CRC-16, CRC-32, Adler-32, Fletcher-16, MD5, SHA-1, SHA-256), com o campo no fim, no início ou num offset indicado, e devolve só as que reproduzem os bytes guardados. Com vários ficheiros de exemplo do mesmo formato, a fórmula tem de bater em todos.
- **Recalcular a verificação depois de alterar (`binario_alterar` com `verificacao`).** Dada a fórmula encontrada, a app recalcula e escreve o campo; o original fica em `<ficheiro>.orig`.
- O assistente é instruído a usar esta ferramenta antes de tentar adivinhar.

## A saber

- No nosso ensaio de firmware (três versões de um ficheiro, formato sem documentação), o modelo local passou de 0 em 7 tentativas para 3 em 3.
- Serve para formatos com um campo de verificação simples. Não resolve imagens com muitas verificações aninhadas ou assinadas (por exemplo, BIOS UEFI), algoritmos com chave, nem ficheiros cifrados.
- Limites: ficheiros até 16 MB; acima de 2 MB não se testam os algoritmos mais lentos (CRC-8/16, Fletcher, XOR).

O resto é o da 0.7.63 (ver `docs/RELEASE-0.7.63.md`).
