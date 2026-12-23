"""Ensaio verdadeiro dos servidores LSP da 0.7.42 (fora da suite: precisa das ferramentas instaladas e demora minutos).

    python tests/lsp_more_languages_real_smoke.py <pasta Ferramentas> [linguagem ...]

A pasta é a raiz onde o instalador pôs as ferramentas (ShellCheck, LuaLS, Marksman, Taplo, OmniSharp, JDTLS, Go, Gopls).
Para o Dockerfile e o Bash usa `_Runtime/lsp/node_modules` dessa pasta e o `node` do PATH.
Cada linguagem recebe um ficheiro com um erro deliberado: tem de vir pelo menos um diagnóstico, na linha do erro.
"""
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import coding_lsp  # noqa: E402

CASES = {
    "bash": ("script.sh", "#!/bin/bash\nnome=$1\nfor f in $(ls *.txt); do\n  echo $f $nome\ndone\n", 3, {}),
    "lua": ("jogo.lua", "local pontos = 0\nlocal function somar(n)\n  pontos = pontos + n\nend\nsomar(1)\nprint(pontos\n", 6, {}),
    "markdown": ("notas.md", "# Notas\n\nVer [[pagina-que-nao-existe]] e o [guia](guia-em-falta.md).\n", 3, {".marksman.toml": ""}),
    "toml": ("config.toml", "nome = \"jogo\"\nversao = \n", 2, {}),
    "docker": ("Dockerfile", "FROM alpine:3.20\nRUNN echo ola\nCMD [\"sh\"]\n", 2, {}),
    "csharp": ("Program.cs", "using System;\n\nclass Program\n{\n    static void Main()\n    {\n        int pontos = \"dez\";\n        Console.WriteLine(pontos);\n    }\n}\n", 7,
               {"jogo.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\">\n  <PropertyGroup>\n    <OutputType>Exe</OutputType>\n    <TargetFramework>net10.0</TargetFramework>\n  </PropertyGroup>\n</Project>\n"}),
    "java": ("Jogo.java", "public class Jogo {\n    public static void main(String[] args) {\n        int pontos = \"dez\";\n        System.out.println(pontos);\n    }\n}\n", 3, {}),
    "go": ("main.go", "package main\n\nimport \"fmt\"\n\nfunc main() {\n\tvar pontos int = \"dez\"\n\tfmt.Println(pontos)\n}\n", 6, {"go.mod": "module exemplo.local/jogo\n\ngo 1.24\n"}),
}


def main(argv):
    root = Path(argv[0]).resolve()
    wanted = argv[1:] or list(CASES)
    servers = coding_lsp.LanguageServers()
    node = shutil.which("node")
    modules = root / "_Runtime" / "lsp" / "node_modules"

    def locations():
        return Path(node or "node"), {kind: modules / server["node"] for kind, server in coding_lsp.SERVERS.items() if "node" in server}
    failed = []
    with patch("config.application_root", return_value=root.parent), patch.object(servers, "locations", locations):
        for kind in wanted:
            name, text, line, extra = CASES[kind]
            work = Path(tempfile.mkdtemp(prefix="lsp-%s-" % kind))
            try:
                for other, content in extra.items():
                    (work / other).write_text(content, encoding="utf-8", newline="\n")
                target = work / name
                target.write_text(text, encoding="utf-8", newline="\n")
                assert coding_lsp.kind_for(target) == kind, (kind, coding_lsp.kind_for(target))
                command = servers.command(kind, work)
                if not command:
                    failed.append(kind)
                    print("%-9s NÃO INSTALADO" % kind)
                    continue
                started = time.monotonic()
                result = {}
                for _attempt in range(12):   # os de Java e C# respondem «em curso» enquanto carregam o projecto
                    result = servers.diagnose(work, target, 20)
                    if result.get("status") == "complete" and result.get("diagnostics"):
                        break
                    time.sleep(3)
                found = result.get("diagnostics") or []
                lines = sorted({item["line"] for item in found})
                symbols = servers.navigate(work, target, "symbols").get("results", []) if kind not in ("toml", "docker", "bash") else []
                good = result.get("status") == "complete" and line in lines
                if not good:
                    failed.append(kind)
                print("%-9s %s  %5.1f s  %d diagnóstico(s) nas linhas %s  símbolos: %d  %s" % (kind, "OK    " if good else "FALHOU", time.monotonic() - started, len(found), lines[:6],
                                                                                    len(symbols), (found[0]["message"][:70] if found else result.get("message", ""))))
                if result.get("limits"):
                    print("          limites:", result["limits"][:120])
            except Exception as exc:  # noqa: BLE001
                failed.append(kind)
                print("%-9s ERRO %s: %s" % (kind, type(exc).__name__, str(exc)[:400]))
            finally:
                for key in [key for key in list(servers.clients) if key[1] == kind]:
                    servers.clients.pop(key).close()
                shutil.rmtree(work, ignore_errors=True)
    print("TUDO OK" if not failed else "FALHARAM: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main(sys.argv[1:]))
