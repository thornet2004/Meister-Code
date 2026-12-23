# Release 0.7.35 — texto para a página do GitHub

**Tag:** `v0.7.35` · **Título:** `MeisterCode 0.7.35` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.35-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O agente passa a ler a consola do browser, a ver as imagens do projecto, a escrever pelo teclado e a rever o que fez antes de acabar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.35-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.35-Setup.exe`

## O que muda

- **Consola do browser** (ferramenta `browser_consola`). O agente lê o que a página escreveu na consola: erros de JavaScript, exceções, avisos, `console.log` e pedidos que falharam (um ficheiro que não carregou, um 404). Quando há erros, qualquer ação no browser avisa-o de que os tem por ver. A consola limpa-se a cada navegação.
- **Ver imagens do projecto** (ferramenta `ver_imagem`). O agente abre um PNG, JPEG, WebP, GIF ou BMP da pasta do projecto e fica a saber o tamanho em píxeis. As imagens grandes são reduzidas e os sprites muito pequenos ampliados sem suavizar. Só ficam à vista as quatro mais recentes, e nenhuma vai para a galeria nem para a conversa guardada.
- **Escrever pelo teclado** (`browser_tecla` com `texto`). Além das teclas especiais, o agente escreve letras e frases tecla a tecla, para jogos e páginas que ouvem o teclado. Juntam-se as teclas PageUp e PageDown.
- **Esperar** (ferramenta `browser_esperar`). Espera até 30 segundos e mostra a página depois, para animações e ecrãs de carregamento.
- **Revisão final.** Depois de alterar ficheiros e dar o trabalho por feito, o agente é mandado reler as alterações uma vez, à procura de descuidos. Gasta uma ronda a mais. Desliga-se em Configurações → Agente («Revisão final»).

## A saber

- Ver imagens precisa de um modelo que leia imagens. Com um modelo só de texto, a ferramenta responde que não pode.
- As notas por projecto já existiam (ferramentas de memória e de conhecimento) e não mudaram.

O resto é o da 0.7.34 (ver `docs/RELEASE-0.7.34.md`).
