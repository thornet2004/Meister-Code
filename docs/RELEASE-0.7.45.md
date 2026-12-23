# Release 0.7.45 — texto para a página do GitHub

**Tag:** `v0.7.45` · **Título:** `MeisterCode 0.7.45` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.45-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Uma fila de pedidos para deixar trabalho alinhado, e ferramentas para cortar e juntar folhas de sprites.

## Instalar

Descarrega `Meister-IA-IDE-0.7.45-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.45-Setup.exe`

## O que muda

- **Fila de pedidos.** Com o modelo a trabalhar, o botão ⏭ (ou Ctrl+Enter) guarda o que escreveste como pedido seguinte, em vez de o entregar a meio do trabalho. Quando o pedido em curso acaba, a app envia o próximo sozinha. A fila aparece por cima da caixa de mensagem; cada pedido pode voltar à caixa («Editar») ou sair da fila (✕).
- **A fila pára quando deve.** Se carregares em Parar, ou se o pedido acabar com erro, a fila fica em pausa com tudo o que lá estava, e só segue quando carregares em «Retomar».
- **Cortar folhas de sprites (`sprites_cortar`).** O modelo corta uma folha em quadros PNG numerados e fica a saber o tamanho de cada quadro. Dá-se o número de colunas e linhas, ou o tamanho de um quadro; sem nada, usa a grelha que a app detetar. As células vazias não são escritas, e se sobrarem píxeis fora da grelha o resultado avisa.
- **Juntar quadros numa folha (`sprites_juntar`).** De uma lista de imagens ou de uma pasta faz uma folha PNG com células iguais, e diz o tamanho da célula para usar no código. Quadros de tamanhos diferentes ficam ao centro ou assentes em baixo.

## A saber

- Enter continua a fazer o que fazia: com o modelo a trabalhar, entrega a mensagem a meio do pedido. A fila é só pelo ⏭ ou Ctrl+Enter.
- A fila leva só texto (sem anexos), até 20 pedidos, é de cada conversa e vive enquanto a app estiver aberta: fechar a app esvazia-a. É da janela do computador; o acesso remoto pelo telemóvel não a mostra.
- Um pedido que acaba no limite de tempo ou de ações não é um erro: a fila segue.
- As ferramentas de sprites só criam ficheiros novos, dentro do projecto, e recusam-se a escrever por cima do que existe a não ser que se peça. A folha original não é alterada.
- A grelha adivinhada pode estar errada em folhas sem intervalos transparentes; nesse caso indica-se a grelha.

O resto é o da 0.7.44 (ver `docs/RELEASE-0.7.44.md`).
