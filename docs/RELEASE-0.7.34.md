# Release 0.7.34 — texto para a página do GitHub

**Tag:** `v0.7.34` · **Título:** `MeisterCode 0.7.34` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.34-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O agente passa a fazer clique direito, duplo clique e a rodar a roda do rato no browser integrado.

## Instalar

Descarrega `Meister-IA-IDE-0.7.34-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.34-Setup.exe`

## O que muda

- **Clique direito, do meio e duplo clique.** As ferramentas `browser_clicar` (por referência) e `browser_clicar_ponto` (por coordenadas) aceitam agora o botão (`esquerdo`, `direito`, `meio`) e `duplo`. O clique direito do agente dispara o menu de contexto da página, mas não abre o menu do próprio browser, que ficaria por cima da página; o teu clique direito continua a abri-lo.
- **Roda do rato num ponto.** `browser_deslocar` aceita `x` e `y` (coordenadas da última captura): roda a roda do rato nesse ponto, o que desloca o painel ou a lista que lá estiver, ou faz zoom num canvas, e mostra a página depois. Aceita também deslocamento horizontal. Sem ponto continua a deslocar a página inteira, como antes.

## A saber

- A roda num ponto precisa de um modelo que leia imagens, como o resto das ações por coordenadas.

O resto é o da 0.7.33 (ver `docs/RELEASE-0.7.33.md`).
