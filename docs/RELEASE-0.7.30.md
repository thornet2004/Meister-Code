# Release 0.7.30 — texto para a página do GitHub

**Tag:** `v0.7.30` · **Título:** `MeisterCode 0.7.30` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.30-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O pedido de ajuda passa a sair mesmo quando o modelo só escreve que o fez.

## Instalar

Descarrega `Meister-IA-IDE-0.7.30-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.30-Setup.exe`

## O que muda

- **Pedido de ajuda fingido.** Alguns modelos locais escrevem «vou pedir ajuda… pedido enviado» sem chamarem a ferramenta, e depois dizem que ela falhou. Nada tinha saído do PC. Agora a app repara que a resposta fala no pedido de ajuda sem o ter feito, avisa o modelo e o pedido continua até ele chamar a ferramenta a sério (ou seguir sozinho). Na conversa fica o passo «agente retomado».
- Como saber se a ajuda foi mesmo pedida: há um passo `pedir_ajuda` na conversa, com a pergunta, os ficheiros enviados e a resposta. Sem esse passo, não houve pedido.

O resto é o da 0.7.29 (ver `docs/RELEASE-0.7.29.md`).
