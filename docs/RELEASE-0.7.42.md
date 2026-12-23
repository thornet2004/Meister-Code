# Release 0.7.42 — texto para a página do GitHub

**Tag:** `v0.7.42` · **Título:** `MeisterCode 0.7.42` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.42-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Erros reais do código em mais oito linguagens: Lua, Markdown, TOML, Dockerfile, C#, Java, Go e Bash (com o ShellCheck).

## Instalar

Descarrega `Meister-IA-IDE-0.7.42-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.42-Setup.exe`

## O que muda

Oito ferramentas novas na lista (Ferramentas → Atualizar ferramentas), cada uma descarregada do sítio oficial e conferida por SHA-256. A app usa-as a partir da pasta dela; não mexe no PATH do Windows.

- **ShellCheck** — o servidor Bash passa a dar erros e avisos nos `.sh` (antes só navegação).
- **LuaLS** — Lua (`.lua`).
- **Marksman** — Markdown (`.md`): ligações partidas entre documentos. Só a pedido, não depois de cada edição.
- **Taplo** — TOML (`.toml`): erros de sintaxe.
- **OmniSharp** — C# (`.cs`). Precisa do .NET SDK no PC.
- **JDTLS** (Eclipse JDT) — Java (`.java`). Precisa de Java 21 ou mais recente no PC (ou do JDK da ferramenta ClassRevive).
- **Go** e **Gopls** — Go (`.go`). O gopls não tem executável oficial: é compilado no teu PC com o Go da lista (um a dois minutos), com as versões de todos os módulos fixas por um ficheiro que vem com a app.
- **Dockerfile** — vem com os servidores do núcleo (pacote npm novo): `Dockerfile`, `Containerfile` e `.dockerfile`.

Depois de o modelo alterar um ficheiro destas linguagens, os erros voltam-lhe na resposta, como já acontecia com Python e JavaScript.

## A saber

- Quem já tem os servidores do núcleo instalados precisa de os atualizar na lista para ter o de Dockerfile.
- Tamanho em disco: Go 236 MB, OmniSharp 121 MB, Eclipse JDT 53 MB, Gopls 43 MB, LuaLS 23 MB, Marksman 20 MB, Taplo 14 MB, ShellCheck 8 MB.
- Sem o que o servidor precisa (o .NET SDK, um Java recente, o Go), a resposta diz o que falta instalar em vez de devolver uma lista vazia.
- Os servidores correm só no PC. O taplo pedia um catálogo de esquemas à Internet ao arrancar; a app desvia esse pedido para uma porta local fechada. O gopls corre com a rede desligada: num projeto com módulos por descarregar, é de esperar erros nos `import` até os descarregares.
- Markdown: o marksman só confere ligações entre documentos se a pasta tiver `.git` ou um `.marksman.toml`.
- O primeiro arranque do Java e do C# num projeto demora alguns segundos; a app espera por eles.
- Licenças: ShellCheck é GPL-3.0, o Eclipse JDT é EPL-2.0, Go e gopls BSD-3-Clause, os outros MIT.

O resto é o da 0.7.41 (ver `docs/RELEASE-0.7.41.md`).
