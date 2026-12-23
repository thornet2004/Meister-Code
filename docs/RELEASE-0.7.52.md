# Release 0.7.52 — texto para a página do GitHub

**Tag:** `v0.7.52` · **Título:** `MeisterCode 0.7.52` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.52-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O PC não adormece com o acesso remoto ligado, e as imagens da conversa veem-se no telemóvel.

## Instalar

Descarrega `Meister-IA-IDE-0.7.52-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
3b7276a681648549e030c624d0d0f422fdfe5361751cd50244bb175533d5b4aa
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.52-Setup.exe`

## O que muda

- **«Não deixar o PC suspender enquanto o acesso está ligado».** Caixa nova no painel «Acesso remoto», marcada à partida. Com o acesso remoto ligado, a app pede ao Windows para não suspender por estar parado, para o telemóvel não ficar de fora ao fim de uns minutos. O ecrã pode apagar na mesma.
- **Imagens da conversa no telemóvel.** As imagens que o modelo gera e as fotos que anexaste aparecem na página do telemóvel, em vez de «vê no PC». Tocar numa abre-a sozinha.

## A saber

- O pedido ao Windows vale só enquanto o acesso remoto está ligado e a app aberta; não muda as tuas definições de energia. Não impede a suspensão por fechar a tampa de um portátil nem quando és tu a pedi-la: isso muda-se nas definições de energia do Windows.
- Num portátil a bateria gasta-se mais depressa com o PC acordado. Desmarca a caixa se não quiseres.
- Para o telemóvel sai sempre uma cópia reduzida da imagem, feita na hora e sem os dados da fotografia (local, câmara); o ficheiro original e o seu nome ficam no PC.
- Só se veem as imagens da conversa que está aberta, e só num telemóvel emparelhado. Vídeo e áudio continuam a ver-se no PC, tal como as capturas que o agente tira a meio do trabalho e não guarda na resposta.

O resto é o da 0.7.51 (ver `docs/RELEASE-0.7.51.md`).
