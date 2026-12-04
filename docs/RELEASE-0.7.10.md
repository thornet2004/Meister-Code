# Release 0.7.10 — texto para a página do GitHub

**Tag:** `v0.7.10` · **Título:** `MeisterCode 0.7.10` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.10-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.9: a rig carrega o modelo mais cedo e as chamadas repetidas deixam de parar o pedido.

## Instalar

Descarrega `Meister-IA-IDE-0.7.10-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
b88873c377f3a0f30de6c9bd498a7c37c1e1ea81dcd3128c7782415b928a4985
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.10-Setup.exe`

## O que muda

- **A rig começa a carregar o modelo mais cedo.** Até agora a rig só carregava o modelo quando lhe chegava a primeira pergunta — por isso aparecia «a carregar o modelo para a rig» logo à primeira mensagem, mesmo quando o modelo já tinha ficado carregado. Agora a app pede a carga **ao arrancar** e **assim que mudas de modelo**, para que ele esteja pronto antes de escreveres. O pedido é mínimo e só acontece se o modelo ainda não estiver carregado (e se houver outra carga a decorrer, espera por ela em vez de empurrar outra).
- **Mostra quando o modelo já está pronto na rig.** Quando o modelo escolhido já está carregado, a barra confirma «✓ Modelo pronto na rig» em vez de parecer que está a carregá-lo.
- **«Chamadas repetidas sem progresso» deixa de parar o pedido.** Na 0.7.7 o agente passou a ser avisado quando repetia a mesma chamada, mas ainda parava ao fim de alguns avisos («o pedido foi interrompido», com um botão «Continuar»). Agora **nunca** pára por repetição: o modelo continua a ser avisado para mudar de abordagem e o trabalho segue sozinho. O pedido só termina pelos limites normais (número de chamadas, tokens, tempo ou orçamento), e aí acaba com um ponto de situação, não a seco.

O resto é o da 0.7.9 (ver `docs/RELEASE-0.7.9.md`).
