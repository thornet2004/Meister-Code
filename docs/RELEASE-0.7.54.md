# Release 0.7.54 — texto para a página do GitHub

**Tag:** `v0.7.54` · **Título:** `MeisterCode 0.7.54` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.54-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Encravado num erro, o modelo é lembrado de procurar a solução na internet.

## Instalar

Descarrega `Meister-IA-IDE-0.7.54-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
e253afe64fc6b1300b60956fab95b4ab217d4e3771b9b9d246ecd602b4b7cba5
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.54-Setup.exe`

## O que muda

- **Lembrete para pesquisar o erro.** Quando a app deteta que o modelo está preso no mesmo erro (o comando que falha sempre igual, a ferramenta que dá sempre o mesmo erro, o mesmo ciclo de tentativas), o aviso que já lhe dava passa a dizer-lhe também para pesquisar a mensagem de erro na internet antes de tentar outra vez.
- **Modelos de janela pequena recebem a pesquisa nesse momento.** Para poupar contexto, estes modelos só tinham a pesquisa na web quando o pedido falava de internet. Agora, ao encravar num erro, a pesquisa é-lhes dada na ronda seguinte e fica até ao fim do pedido.

## A saber

- O lembrete aparece uma vez por pedido, e só quando o resultado repetido é um erro. Repetir uma chamada que corre bem continua a dar só o aviso de sempre.
- A pesquisa é a que a app já tinha (DuckDuckGo, sem chave): só as palavras da consulta saem do PC.
- É um lembrete, não uma ordem que a app execute: cabe ao modelo fazer a pesquisa. Se o agente não tiver a pesquisa na web disponível, nada lhe é prometido.
- Na lista de passos fica registado «Foi-lhe lembrado que pode pesquisar o erro na internet».

O resto é o da 0.7.53 (ver `docs/RELEASE-0.7.53.md`).
