# Release 0.7.63 — texto para a página do GitHub

**Tag:** `v0.7.63` · **Título:** `MeisterCode 0.7.63` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.63-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Desmontar firmware ARM Cortex-M: a ferramenta de desmontagem passa a entender o modo Thumb, o formato do firmware bare-metal.

## Instalar

Descarrega `Meister-IA-IDE-0.7.63-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
9cff832e12c7fd06cfb47787beb3f1378e4a830cdeb9ecfba672e7215f1a8517
```

(Tamanho: 106 003 021 bytes. Leva da 0.7.61 à 0.7.63 — o último Setup construído foi o 0.7.61, por isso este também traz as mudanças da 0.7.62.)

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.63-Setup.exe`

## O que muda

- **Desmontar firmware ARM (modo Thumb).** A ação `desmontar` da ferramenta `binario_ver` passa a aceitar `arch="thumb"`. O firmware bare-metal (microcontroladores Cortex-M) é sempre Thumb e, num `.bin` cru sem cabeçalho, não havia forma de pedir esse modo — com `arch="arm"` saía código errado. Agora a desmontagem de firmware ARM funciona de ponta a ponta.

## A saber

- Continua a deduzir a arquitetura pelo cabeçalho (PE/ELF) quando o ficheiro o tem; o `arch` só é preciso para binários crus (como firmware). Valores: `x86`, `x64`, `arm`, `thumb`, `arm64`, `mips`, `riscv`.
- O resto é o da 0.7.62 (ver `docs/RELEASE-0.7.62.md`): a desmontagem usa o Capstone e o endereço é o offset no ficheiro; a descompilação (pseudo-C) continua no Ghidra (REA).
