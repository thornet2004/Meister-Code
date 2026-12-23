# Release 0.7.59 — texto para a página do GitHub

**Tag:** `v0.7.59` · **Título:** `MeisterCode 0.7.59` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.59-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A ferramenta REA (engenharia inversa) passou a instalar a última versão, a 7.2.0.

## Instalar

Descarrega `Meister-IA-IDE-0.7.59-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
fcce56a4b0bea6b99a1c5ce85ad750fa824630760fe376a3959887c7ee0d7794
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.59-Setup.exe`

## O que muda

- **REA atualizado de 6.8.0 para 7.2.0.** O botão de instalar o REA (Reverse Engineer Anything, de [morluto/rea](https://github.com/morluto/rea), licença MIT) passa a descarregar o pacote npm `rea-agents@7.2.0`, a última release da página do projeto. O `package-lock.json` que acompanha a app foi regenerado para esta versão (árvore de dependências toda, com SHA-512 de cada pacote fixado), e a integridade do `rea-agents` foi conferida contra o registo oficial do npm.

## A saber

- Continua a usar o **Node 24.22.1 portátil** que a app já traz — que é exatamente o mínimo que o REA 7.2.0 exige (`^24.22.1`), por isso não houve mudança de Node.
- É um salto de versão **maior** (6 → 7): pode trazer mudanças na interface do REA. Depois de instalar esta versão, convém **reinstalar o REA pelo botão** (Configurações → Ferramentas) e confirmar que arranca; numa instalação nova ele vem já no 7.2.0.
- Nada mais muda na app.

O resto é o da 0.7.58 (ver `docs/RELEASE-0.7.58.md`).
