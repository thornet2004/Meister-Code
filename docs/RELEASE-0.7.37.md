# Release 0.7.37 — texto para a página do GitHub

**Tag:** `v0.7.37` · **Título:** `MeisterCode 0.7.37` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.37-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O agente passa a pesquisar na web sem abrir o browser e a ver a janela dos programas que lança.

## Instalar

Descarrega `Meister-IA-IDE-0.7.37-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.37-Setup.exe`

## O que muda

- **Pesquisa na web** (ferramenta `pesquisar_web`). O agente recebe logo os resultados de uma pesquisa (título, excerto e endereço), sem chave e sem abrir o browser. Antes tinha de abrir um motor de busca no browser integrado e ler a página toda. Usa o DuckDuckGo; só a consulta sai do PC. A integração com o Brave Search, para quem tem chave, continua a existir.
- **Ver a janela de um programa** (ferramenta `ver_janela`). Para jogos e apps que não são web: o agente vê, como imagem, a janela de um programa que ele próprio lançou em segundo plano. Se o programa tiver várias janelas, mostra a maior e diz os títulos das outras.

## A saber

- `ver_janela` só mostra. O agente não mexe o rato nem escreve fora do browser integrado.
- Só vê janelas de programas lançados por ele neste projecto, nunca outras janelas tuas.
- Precisa de um modelo que leia imagens.

O resto é o da 0.7.36 (ver `docs/RELEASE-0.7.36.md`).
