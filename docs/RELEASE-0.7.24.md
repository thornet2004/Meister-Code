# Release 0.7.24 — texto para a página do GitHub

**Tag:** `v0.7.24` · **Título:** `MeisterCode 0.7.24` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.24-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Novidade: uma **biblioteca de projectos** que o agente consulta em qualquer conversa, para seguir as tuas soluções e o teu estilo.

## Instalar

Descarrega `Meister-IA-IDE-0.7.24-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.24-Setup.exe`

## O que muda

- **Botão «Biblioteca»** na barra da conversa. Acrescentas pastas de projectos — teus ou feitos por outros modelos — com um nome e uma nota opcional para o agente («loja em PHP», «feito pelo modelo X»).
- **O agente passa a ter duas ferramentas**, `biblioteca_procurar` e `biblioteca_ler`, em qualquer conversa e em qualquer projecto: procura por palavras nos projectos da biblioteca e lê os ficheiros que encontrar, para reaproveitar o que já fizeste em vez de inventar de raiz. Pedidos como «faz como fiz no projecto X» ou «segue o estilo dos meus projectos» levam-no lá.
- **Não é treino.** O modelo não muda; vai buscar e lê o que precisa na altura do pedido.
- **É local e só de leitura.** Nada sai do PC. As pastas dos projectos não são alteradas (o índice fica na pasta de dados da app) e os ficheiros `.env`, `credentials.json` e `secrets.json` ficam de fora da procura e da leitura.
- Com a biblioteca vazia as ferramentas não são enviadas ao modelo, por isso não gastam janela de contexto. Em modelos de janela pequena só entram quando o pedido fala de projectos, exemplos, estilo ou da própria biblioteca.

Limites: a procura é por palavras (não por significado); até 40 projectos; por projecto, até 10 000 ficheiros de texto de 1 MiB no máximo.

O resto é o da 0.7.23 (ver `docs/RELEASE-0.7.23.md`).
