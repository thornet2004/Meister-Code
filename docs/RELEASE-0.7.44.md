# Release 0.7.44 — texto para a página do GitHub

**Tag:** `v0.7.44` · **Título:** `MeisterCode 0.7.44` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.44-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O modelo passa a saber o que cada imagem e cada som do projecto é, e é mandado olhar para o resultado antes de dar por feito.

## Instalar

Descarrega `Meister-IA-IDE-0.7.44-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.44-Setup.exe`

## O que muda

- **Catálogo de assets (`assets_catalogar`).** A app percorre as imagens, os sons e as fontes do projecto e mede cada ficheiro: tamanho em píxeis, se tem transparência, se é animado, a duração dos WAV, e se parece uma folha de sprites — com quantas colunas e linhas e o tamanho de cada quadro. Um modelo que leia imagens descreve cada uma numa frase, uma só vez. Fica guardado no projecto.
- **Procurar no catálogo (`assets_procurar`).** O modelo procura por palavras («cavaleiro», «fundo», «explosão») e recebe o caminho, as medidas, a grelha e a descrição, em vez de escolher pelo nome do ficheiro.
- **Lembrete.** Num projecto com catálogo, cada pedido leva uma linha a dizer que ele existe e que é para o consultar.
- **Ver antes de dar por feito.** Se o pedido mexeu numa página, num jogo ou num programa com janela e o modelo ia acabar sem ter visto o resultado a correr depois da última alteração, é mandado correr e olhar (`ver_janela` ou `browser_ver`) e conferir o que o pedido exigia. Uma vez por pedido. Desliga-se em Configurações → Agente.

## A saber

- As medidas são factos; a grelha da folha de sprites é detetada pelos intervalos transparentes entre quadros e, quando não os há, é um palpite pela proporção — e o catálogo diz qual dos dois. As descrições são de um modelo e podem estar erradas.
- Descrever é um pedido ao modelo por imagem: até 15 por chamada (40 no máximo), e o modelo chama outra vez para continuar. Um ficheiro alterado perde a descrição e é descrito de novo.
- Sem um modelo que leia imagens (nem o da conversa nem outro do mesmo provedor), o catálogo fica só com as medidas, e o «ver antes de dar por feito» não se aplica.
- O «ver antes de dar por feito» é a app a mandar; quem arranca o programa e olha é o modelo. Se ele responder que não dá para correr, o pedido acaba aí.
- Ficam de fora do catálogo as pastas `node_modules`, `.git`, `dist`, `build`, ambientes virtuais e semelhantes; o limite são 3000 ficheiros.

O resto é o da 0.7.43 (ver `docs/RELEASE-0.7.43.md`).
