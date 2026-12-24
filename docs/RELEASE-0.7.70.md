# Release 0.7.70 — texto para a página do GitHub

**Tag:** `v0.7.70` · **Título:** `MeisterCode 0.7.70` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.70-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A app passa a ligar um **índice de reverse engineering** (17 000+ projetos de código aberto) como ferramenta MCP para os modelos, e avisa ao **arrancar** quando há ferramentas ou integrações novas por instalar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.70-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
451b55fa823fa5a254a1032480e09ad201b1197f81f32f6d88fe51b4b3370dd8
```

(Tamanho: 106 049 224 bytes.)

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.70-Setup.exe`

## O que muda

- **Índice de reverse engineering (MCP).** Antes de fazer engenharia inversa de algo do zero, o modelo pode perguntar «já alguém fez isto?». Liga o servidor MCP do projeto [awesome-reverse-engineered](https://github.com/alexgaoth/awesome-reverse-engineered) (MIT), incluído na app (só biblioteca-padrão de Python), ativo com **aprovação a cada chamada**. Três ferramentas: pesquisar projetos, ver a ficha e o início do README de um projeto, listar categorias.
  - A pesquisa é **local**; não sai nenhum ficheiro nem código teu. O índice é baixado uma vez por dia e os READMEs vêm da API pública do GitHub. A app **não** usa o teu `gh auth token` (só usa `GITHUB_TOKEN` se o indicares).
- **Aviso de novidades no arranque.** Ao abrir, a app vê se há **ferramentas** do catálogo por instalar ou **integrações MCP** novas e, se houver, pergunta se as queres instalar/ativar. Só assinala o que é mesmo novo (o que já existia na primeira vez fica marcado como visto — não chateia com o catálogo inteiro).

## A saber

- O índice de reverse engineering aparece na lista de servidores MCP; podes desativá-lo ou removê-lo quando quiseres.
- O resto é o da 0.7.69.
