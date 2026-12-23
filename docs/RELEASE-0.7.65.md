# Release 0.7.65 — texto para a página do GitHub

**Tag:** `v0.7.65` · **Título:** `MeisterCode 0.7.65` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.65-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Desmontar firmware MIPS em big-endian, o formato comum em routers.

## Instalar

Descarrega `Meister-IA-IDE-0.7.65-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
28441d157fa7a7a06e2fb70b29c4fe11582e4f06b8520ca30ec6380877638ec9
```

(Tamanho: 106 013 948 bytes. Leva da 0.7.63 à 0.7.65: o Setup 0.7.64 não foi construído, por isso este também traz as mudanças dela.)

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.65-Setup.exe`

## O que muda

- **Desmontar MIPS big-endian.** A ação `desmontar` da ferramenta `binario_ver` aceita `arch="mipsbe"` (e também `mipsel`, `mips64` e `mips64be`). Num ficheiro de firmware cru, sem cabeçalho, não havia forma de indicar a ordem dos bytes, e o código big-endian saía errado.

## A saber

- Em ficheiros ELF nada muda: a ordem dos bytes continua a vir do cabeçalho.
- O resto é o da 0.7.64 (ver `docs/RELEASE-0.7.64.md`).
