# Release 0.7.58 — texto para a página do GitHub

**Tag:** `v0.7.58` · **Título:** `MeisterCode 0.7.58` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.58-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pedir vários ficheiros ou comandos independentes numa só ronda — menos idas e voltas, resposta mais rápida.

## Instalar

Descarrega `Meister-IA-IDE-0.7.58-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(preenche-se quando o Setup 0.7.58 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.58-Setup.exe`

## O que muda

- **Menos idas e voltas ao modelo.** As regras de trabalho (que acompanham o pedido quando o modelo tem ferramentas) passaram a dizer-lhe para, quando precisa de vários ficheiros ou comandos **independentes entre si**, os pedir **na mesma ronda** (várias chamadas de ferramenta numa só resposta) em vez de um de cada vez. Cada ronda é uma geração inteira do modelo; juntar as chamadas independentes poupa tempo — nota-se sobretudo no modelo local da rig, onde cada geração custa. A regra ressalva que isto é só para chamadas independentes: se uma depende do resultado de outra, continua a fazer-se por ordem.

## A saber

- É uma instrução de eficiência, não muda o que a app sabe fazer. A app já executava várias chamadas de ferramenta por ronda; o que faltava era dizer ao modelo para as agrupar.
- Fecha a última das melhorias de eficiência do roteiro desta ronda (as outras — cache do prefixo na 0.7.56, verificação na 0.7.57 — já estavam feitas; a compressão de saídas e o envio magro de ferramentas já existiam na app).

O resto é o da 0.7.57 (ver `docs/RELEASE-0.7.57.md`).
