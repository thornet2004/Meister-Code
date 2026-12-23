# Diagnósticos de código

Servidores externos em `Ferramentas/_Runtime/lsp/node_modules`:

- Pyright 1.1.414 — Microsoft — MIT — https://github.com/microsoft/pyright
- typescript-language-server 6.0.3 — TypeFox/contribuidores — MIT — https://github.com/typescript-language-server/typescript-language-server
- TypeScript 5.9.3 — Microsoft — Apache-2.0 — https://github.com/microsoft/TypeScript
- vscode-langservers-extracted 4.10.0 (servidores HTML, CSS e JSON do VS Code) — Microsoft; empacotado por hrsh7th — MIT — https://github.com/hrsh7th/vscode-langservers-extracted
- bash-language-server 5.8.1 — Mads Hartmann/contribuidores — MIT — https://github.com/bash-lsp/bash-language-server
- yaml-language-server 2.0.0 — Red Hat — MIT — https://github.com/redhat-developer/yaml-language-server
- intelephense 1.18.5 — Ben Mewburn — **licença proprietária** («Intelephense Licence», gratuita com funções pagas; não é código aberto) — https://intelephense.com — ler o `LICENSE.txt` do pacote antes de redistribuir. Depende de `applicationinsights` (telemetria); a app envia `intelephense.telemetry.enabled = false`.

Os quatro últimos foram acrescentados a 18/11/2026, com as suas dependências
(174 pacotes npm no total, cada um com a sua licença dentro de `node_modules`).
Desde a 0.7.42 (11/12/2026) junta-se o dockerfile-language-server-nodejs 0.15.0 —
Red Hat/Remy Suen — MIT — https://github.com/rcjsuen/dockerfile-language-server
(187 pacotes npm no total).

Nenhum dos servidores abaixo vai dentro da app: cada um é descarregado do sítio
oficial pela lista de ferramentas (`tools_manifest.json`, com o SHA-256 de cada
ficheiro), para `Ferramentas/<pasta>/app`, só se o utilizador o instalar.

- clangd — LLVM — Apache-2.0 com exceção LLVM — https://github.com/clangd/clangd
- rust-analyzer — MIT ou Apache-2.0 — https://github.com/rust-lang/rust-analyzer
- ShellCheck 0.12.0 — Vidar Holen — **GPL-3.0-or-later** — https://github.com/koalaman/shellcheck (programa à parte, chamado pelo servidor Bash; não é ligado ao código da app)
- lua-language-server 3.19.2 — LuaLS — MIT — https://github.com/LuaLS/lua-language-server
- marksman 2026-02-08 — Artem Pyanykh — MIT — https://github.com/artempyanykh/marksman
- taplo 0.10.0 — Ferenc Tamás — MIT — https://github.com/tamasfe/taplo
- OmniSharp 2.0.0 — OmniSharp/.NET Foundation — MIT — https://github.com/OmniSharp/omnisharp-roslyn
- Eclipse JDT Language Server 1.64.0 — Eclipse Foundation — **EPL-2.0** — https://github.com/eclipse-jdtls/eclipse.jdt.ls
- Go 1.27.5 — The Go Authors — BSD-3-Clause — https://go.dev
- gopls 0.24.0 — The Go Authors — BSD-3-Clause — https://github.com/golang/tools — compilado no PC do utilizador a partir do código, com o Go acima; as versões e os SHA dos módulos de que depende estão em `installer/gopls/go.mod` e `go.sum` (cada módulo com a sua licença)

O .NET SDK (para o C#) e o Java (para o Eclipse JDT) não são instalados pela app.

As licenças originais acompanham os pacotes. O `package-lock.json` regista as
versões e integridades npm usadas. O cliente LSP da app é código próprio; não
foram copiados componentes do OpenCode para implementar esta fase.
