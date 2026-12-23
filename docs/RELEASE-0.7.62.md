# Release 0.7.62 — texto para a página do GitHub

**Tag:** `v0.7.62` · **Título:** `MeisterCode 0.7.62` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.62-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Desmontar binários dentro da app: o assistente passa a ver o assembly de um troço de um executável sem sair para outra ferramenta.

## Instalar

Descarrega `Meister-IA-IDE-0.7.62-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(preenche quando o Setup 0.7.62 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.62-Setup.exe`

## O que muda

- **Desmontagem de binários (nova ação `desmontar` da ferramenta `binario_ver`).** O assistente pode agora pedir o **assembly** de um intervalo de um ficheiro binário (EXE, DLL, SO, firmware), a partir de um offset. A arquitetura é deduzida do cabeçalho (PE/ELF) ou pode ser indicada (`x86`, `x64`, `arm`, `arm64`, `mips`, `riscv`). Serve para triagem rápida — perceber o que faz um troço de código — sem arrancar o Ghidra.

## A saber

- Usa a biblioteca **Capstone** (Python puro, incluída no instalador); a **descompilação** para pseudo-C continua a ser feita pela ferramenta **REA (Ghidra)**, que é mais pesada mas dá código legível.
- O endereço mostrado é o **offset no ficheiro**, não o endereço virtual (VA). Casar o offset com o VA da secção fica para uma versão seguinte.
- As restantes capacidades do `binario_ver` (cabeçalho e secções, vista hexadecimal, textos, procura de bytes, caderno de notas) mantêm-se.

O resto é o da 0.7.61 (ver `docs/RELEASE-0.7.61.md`).
