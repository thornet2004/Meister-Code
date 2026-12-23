# Release 0.7.57 — texto para a página do GitHub

**Tag:** `v0.7.57` · **Título:** `MeisterCode 0.7.57` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.57-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Na revisão final, o modelo corre o LSP nos ficheiros que alterou — mesmo em projetos sem testes.

## Instalar

Descarrega `Meister-IA-IDE-0.7.57-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(preenche-se quando o Setup 0.7.57 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.57-Setup.exe`

## O que muda

- **A revisão final aponta para o `lsp_diagnosticos`.** Quando o modelo dá por terminado um trabalho em que mexeu em ficheiros, a app já lhe pedia uma revisão final (reler as alterações à procura de descuidos). Agora essa revisão diz-lhe também para correr o `lsp_diagnosticos` (análise real de erros de sintaxe e de tipo, para 17 linguagens) nos ficheiros de código que alterou, em vez de confiar só na leitura à vista. Isto fecha um buraco: a verificação automática do projeto só corre quando há testes/lint declarados; nos projetos que não declaram verificações, o código passava sem qualquer análise. O LSP apanha erros universais (sintaxe, nomes/tipos) sem precisar de configuração.

## A saber

- É uma instrução, não um passo forçado: o modelo corre o LSP com a ferramenta que já tem. Se o projeto tiver testes declarados, a validação automática real continua a correr como antes (e a devolver as falhas ao modelo para corrigir).
- Complementa a diretriz da 0.7.55 («verificar antes de afirmar») com uma ação concreta no momento de concluir.

O resto é o da 0.7.56 (ver `docs/RELEASE-0.7.56.md`).
