# Release 0.7.22 — texto para a página do GitHub

**Tag:** `v0.7.22` · **Título:** `MeisterCode 0.7.22` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.22-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Atualização sobre a 0.7.21 para modelos locais de janela pequena: o pedido chega ao modelo mais leve e o que pediste não se perde num trabalho longo.

## Instalar

Descarrega `Meister-IA-IDE-0.7.22-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
704a9b6f81da28653c0b6df92cb0d9991193d5f48d34c4d4f000e2a8573e99d4
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.22-Setup.exe`

## O que muda

- **Envio magro para modelos de janela pequena.** Antes de qualquer conversa, as instruções e as definições das ferramentas ocupavam cerca de 14 mil tokens, mais de 40 % de uma janela de 32 768 (medido com o tokenizador de um modelo local). Agora:
  - com janela até 80 000 tokens, a lista de ferramentas das instruções leva só os nomes (a descrição de cada uma já seguia na definição da ferramenta, ia em duplicado);
  - com janela até 40 000 tokens, os grupos de ferramentas de que o pedido não fala ficam de fora desse turno: browser, rig, SQLite, Excel, imagem/vídeo/áudio, memória e base de conhecimento, subagentes e skills, instalar ferramentas. Entram assim que os referires no pedido, ou se já foram usados na conversa. Ler e escrever ficheiros, editar código, correr comandos, a lista de tarefas, o Git e as ferramentas de MCP e da pasta `Ferramentas` vão sempre.
  - No mesmo pedido de código, o envio-base desceu de cerca de 14 200 para cerca de 6 400 tokens.
- **O teu pedido fica sempre à frente do modelo.** Num trabalho com muitas ações, ou depois de a app cortar contexto para caber na janela, o pedido em curso passa a ir repetido no fim de cada envio (e o pedido anterior, quando o último é só «sim, faz» ou «continua»). Não aparece na conversa.
- Modelos com janela grande, ou sem janela conhecida, recebem tudo como antes.

Limite conhecido: se o trabalho precisar a meio de uma ferramenta de um grupo que o pedido não referiu, o modelo não a tem nesse turno; está instruído a dizê-lo, e basta referi-la na mensagem seguinte.

O resto é o da 0.7.21 (ver `docs/RELEASE-0.7.21.md`).
