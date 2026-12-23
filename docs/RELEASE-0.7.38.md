# Release 0.7.38 — texto para a página do GitHub

**Tag:** `v0.7.38` · **Título:** `MeisterCode 0.7.38` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.38-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Os modelos que só leem texto passam a «ver» através de um modelo de visão, o agente amplia zonas da página e lê PDF e Word.

## Instalar

Descarrega `Meister-IA-IDE-0.7.38-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
904cc1e6740a671cfebab751e212c1fc274a03f6ac05344fba61e5692fcc21bf
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.38-Setup.exe`

## O que muda

- **Olhos emprestados.** Com um modelo de conversa que só lê texto, as ferramentas de ver (página do browser, imagens do projecto, janela de um programa) deixam de responder «não lê imagens»: se o mesmo provedor tiver um modelo que veja, é ele que descreve a imagem (o que mostra, o texto, os botões e a posição aproximada de cada um) e o modelo de conversa recebe a descrição.
- **Ampliar uma zona** (em `browser_ver`). A captura da página é reduzida, e o texto pequeno perde-se. O agente indica um retângulo da última captura e recebe só essa zona, até quatro vezes maior. Pode clicar por coordenadas na imagem ampliada.
- **Ler PDF e Word** (ferramenta `ler_documento`). Manuais, enunciados e documentos de desenho da pasta do projecto, entregues por partes para não encher o contexto.

## A saber

- Os olhos emprestados só funcionam quando o provedor diz quais dos seus modelos leem imagens (a rig diz). Cada imagem descrita custa um pedido ao modelo de visão; numa rig que só tem um modelo carregado de cada vez, isso significa trocar de modelo e esperar.
- Uma descrição não é uma imagem: as coordenadas vêm aproximadas, e clicar em botões pequenos por descrição pode falhar.
- PDF digitalizados (só imagens) não têm texto para ler. O Word antigo (`.doc`) não é lido, só `.docx`.

O resto é o da 0.7.37 (ver `docs/RELEASE-0.7.37.md`).
