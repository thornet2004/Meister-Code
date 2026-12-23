# Release 0.7.49 — texto para a página do GitHub

**Tag:** `v0.7.49` · **Título:** `MeisterCode 0.7.49` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.49-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O acesso remoto pode ligar-se sozinho quando a app abre.

## Instalar

Descarrega `Meister-IA-IDE-0.7.49-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
e4d43157149d697ac3d8d2a7a8ff997b4f1c2596da5087ab9b757455d6cbde82
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.49-Setup.exe`

## O que muda

- **«Ligar sozinho quando a app abre».** Uma caixa nova no painel «Acesso remoto» (`/remote-control`). Com ela marcada, a app abre já com o acesso pelo telemóvel ligado, sem teres de ir ao PC ligá-lo depois de cada arranque.

## A saber

- Vem desligada. Enquanto não a marcares, tudo fica como antes: o acesso só se liga à mão.
- Com a caixa marcada, a porta abre na rede logo no arranque, sem perguntar. Quem entra manda no agente, que corre comandos no PC: marca-a só numa rede em que confies e nunca com a porta exposta à internet. A ligação continua a ser HTTP simples.
- Os telemóveis já emparelhados entram como antes, sem código. Um telemóvel novo continua a precisar do código que a janela da app mostra.
- Desmarcar a caixa não desliga o que está ligado; só deixa de ligar no arranque seguinte.
- Se a porta não puder abrir no arranque, a app abre na mesma, com o acesso desligado.

O resto é o da 0.7.48 (ver `docs/RELEASE-0.7.48.md`).
