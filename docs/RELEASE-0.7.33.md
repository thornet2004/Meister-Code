# Release 0.7.33 — texto para a página do GitHub

**Tag:** `v0.7.33` · **Título:** `MeisterCode 0.7.33` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.33-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O browser integrado ganha abas, e o agente passa a ver a página como imagem e a clicar por coordenadas.

## Instalar

Descarrega `Meister-IA-IDE-0.7.33-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
03a4a0b4d9e31510eb6edadb72bc9f9f9fd300bc909363a7abde823eea37a975
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.33-Setup.exe`

## O que muda

- **Abas no browser integrado.** No cimo do painel do browser há agora uma aba por página, com «×» para fechar e «+» para abrir outra (até 8). Cada aba guarda o seu estado: mudar de aba não recarrega a página. Uma ligação que pedia janela nova abre numa aba nova.
- **O agente também usa abas** (ferramenta `browser_abas`): lista as abertas, abre uma nova, muda e fecha. As outras ferramentas do browser trabalham na aba que estiver à vista.
- **O agente vê a página** (ferramenta `browser_ver`): recebe uma captura do que está visível, com canvas, figuras e jogos incluídos, e uma grelha numerada de 100 em 100 píxeis para ler coordenadas. Até aqui só lia o texto e os elementos.
- **Clicar por coordenadas** (ferramenta `browser_clicar_ponto`): clica num ponto da captura, ou arrasta de um ponto a outro, e recebe a página como ficou. Serve para botões desenhados num canvas, que não têm elemento para clicar.
- A tecla de espaço junta-se às teclas que o agente pode premir no browser.

## A saber

- Ver a página precisa de um modelo que leia imagens. Com um modelo só de texto, a ferramenta responde que não pode e o agente fica pelo texto da página.
- A pontaria depende do modelo: a grelha ajuda, mas um modelo pequeno pode falhar botões pequenos.
- Cada captura gasta tokens. O modelo só fica com as duas mais recentes; as antigas são retiradas da conversa enviada. As capturas não ficam na galeria nem na conversa guardada.

O resto é o da 0.7.32 (ver `docs/RELEASE-0.7.32.md`).
