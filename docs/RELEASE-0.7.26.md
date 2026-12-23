# Release 0.7.26 — texto para a página do GitHub

**Tag:** `v0.7.26` · **Título:** `MeisterCode 0.7.26` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.26-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A **biblioteca de projectos** (0.7.24) passa a importar as conversas antigas do Codex e do Claude Code.

## Instalar

Descarrega `Meister-IA-IDE-0.7.26-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
6088f280630654dd6474baa531a8a7275c3e2aec21c29fd1249d948ce9f02a04
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.26-Setup.exe`

## O que muda

- **«Conversas de outros programas»** no painel «Biblioteca». A app procura as conversas guardadas neste PC pelo Codex (`.codex` na tua pasta de utilizador) e pelo Claude Code (`.claude`) e mostra um botão por cada programa que tenha conversas.
- **Importar** converte cada conversa em texto: os teus pedidos, as respostas, o código que o outro modelo escreveu, os comandos que correu e um resumo curto dos resultados. Ficam de fora o raciocínio interno, as imagens, a telemetria e as instruções internas desses programas.
- O resultado entra na biblioteca como um projecto («Conversas Codex», «Conversas Claude Code»). O agente procura e lê lá com as mesmas ferramentas, `biblioteca_procurar` e `biblioteca_ler` — por exemplo «como é que resolvemos o erro X na outra conversa».
- **Voltar a importar** só refaz as conversas que mudaram e tira as que apagaste na origem.
- **As conversas de origem só são lidas.** O texto convertido fica na pasta de dados da app; «Remover da biblioteca» apaga esse texto e deixa as conversas de origem como estavam.

## Segredos

Antes de gravar, a app tapa o que tem formato conhecido de segredo: chaves de API de vários serviços, tokens, `password=…`, endereços com palavra-passe e chaves privadas. É uma rede por formato: uma palavra-passe solta que tenhas colado numa conversa não é reconhecida. O texto importado é enviado ao modelo que estiveres a usar sempre que o agente o for ler.

## Limites

- Só as pastas habituais de cada programa, no PC onde a app corre.
- A procura é por palavras, não por significado.
- Conversas muito longas ficam partidas em vários ficheiros; acima de 60 partes o resto fica de fora.
- Os formatos destes ficheiros são internos desses programas e podem mudar numa versão futura deles.

O resto é o da 0.7.25 (ver `docs/RELEASE-0.7.25.md` e `docs/RELEASE-0.7.24.md`).
