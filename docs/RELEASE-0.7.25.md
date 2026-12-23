# Release 0.7.25 — texto para a página do GitHub

**Tag:** `v0.7.25` · **Título:** `MeisterCode 0.7.25` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.25-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Traz a **biblioteca de projectos** da 0.7.24 (que não chegou a ter instalador) e uma proteção maior contra ficheiros de segredos.

## Instalar

Descarrega `Meister-IA-IDE-0.7.25-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.25-Setup.exe`

## O que muda

- **A biblioteca de projectos recusa mais ficheiros de segredos.** Além de `.env`, `credentials.json` e `secrets.json`, ficam fora da procura e da leitura: inícios de sessão e chaves (`auth.json`, `token.json`, `id_rsa`, `.npmrc`, ficheiros `.pem` e `.key`), pastas como `.ssh`, `.aws`, `secrets` e `.sandbox-secrets`, e ficheiros de dados cujo nome fale de token, chave, acesso ou palavra-passe. O código não é afetado (um `tokenizer.py` continua a contar).
- É uma rede pelo nome dos ficheiros: não lê o conteúdo à procura de segredos. Acrescenta à biblioteca pastas de projectos, não pastas de dados de programas.

A biblioteca em si está descrita em `docs/RELEASE-0.7.24.md`.
