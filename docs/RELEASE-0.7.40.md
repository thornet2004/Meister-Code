# Release 0.7.40 — texto para a página do GitHub

**Tag:** `v0.7.40` · **Título:** `MeisterCode 0.7.40` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.40-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O modelo passa a ler e a alterar ficheiros binários por intervalos, sem depender de comandos que o Windows não tem.

## Instalar

Descarrega `Meister-IA-IDE-0.7.40-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.40-Setup.exe`

## O que muda

- **Ver um binário (`binario_ver`).** Num executável, numa DLL, numa biblioteca `.so`, num firmware ou num `.bin` qualquer, o modelo vê o formato, a arquitetura, as secções com os offsets e o SHA-256; a vista hexadecimal de um intervalo (até 1024 bytes de cada vez); os textos legíveis (ASCII e UTF-16) com o offset de cada um, com filtro; e os offsets de uma sequência de bytes ou de um texto. O ficheiro nunca é despejado na conversa.
- **Alterar bytes (`binario_alterar`).** Troca bytes no sítio, com o mesmo tamanho. O modelo tem de indicar os bytes que lá estão agora; se não baterem, nada é alterado. Na primeira alteração o original fica guardado em `<ficheiro>.orig`. Pede a tua aprovação como qualquer escrita.
- **A skill «trabalhar-com-binarios» foi reescrita.** Mandava usar `readelf`, `objdump`, `strings` e `xxd`, que não existem no Windows. Agora manda usar estas duas ferramentas e, para descompilar, a ferramenta REA (com o Ghidra), uma função de cada vez.

## A saber

- `binario_alterar` não insere nem apaga bytes: para isso o modelo escreve um script, depois de guardar uma cópia.
- Estas ferramentas mostram bytes e textos. Perceber o código (descompilar) continua a ser trabalho da REA, que tem de estar instalada em Configurações → Ferramentas.
- As secções só são lidas em executáveis do Windows (PE) e em ELF. Nos outros formatos há a vista hexadecimal, os textos e a procura.
- As duas ferramentas só entram nos pedidos que falam de binários, executáveis, bytes ou reversing.

O resto é o da 0.7.39 (ver `docs/RELEASE-0.7.39.md`).
