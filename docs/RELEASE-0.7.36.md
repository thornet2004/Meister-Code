# Release 0.7.36 — texto para a página do GitHub

**Tag:** `v0.7.36` · **Título:** `MeisterCode 0.7.36` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.36-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O agente passa a correr JavaScript na página, a simular outros ecrãs e a ver movimento numa sequência de capturas.

## Instalar

Descarrega `Meister-IA-IDE-0.7.36-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.36-Setup.exe`

## O que muda

- **JavaScript na página** (ferramenta `browser_executar_js`). O agente pergunta diretamente à página o que se passa: o valor de uma variável do jogo, se uma função existe, quantos elementos há. Recebe valores simples ou JSON; um elemento vem como HTML; as promessas são esperadas; um erro vem com a mensagem. Não corre na página de administração da rig.
- **Outros ecrãs** (ferramenta `browser_ecra`). Põe a página com o tamanho de um telemóvel (390×844), tablet (820×1180), portátil (1366×768) ou medidas à escolha, e mostra-a. «normal» volta ao tamanho do painel. Um ecrã maior do que o painel é encolhido para caber, e os cliques continuam a acertar.
- **Sequência de capturas** (ferramenta `browser_sequencia`). De 2 a 6 capturas seguidas, numa só imagem, numeradas e com o instante de cada uma. É como o agente vê movimento: se uma animação anda, se a personagem se mexe.

## A saber

- A sequência precisa de um modelo que leia imagens. O JavaScript e os ecrãs funcionam também com modelos só de texto.
- No modo telemóvel e tablet, uma página sem a etiqueta `viewport` comporta-se como num telemóvel verdadeiro: é desenhada mais larga e reduzida.

O resto é o da 0.7.35 (ver `docs/RELEASE-0.7.35.md`).
