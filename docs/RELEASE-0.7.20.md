# Release 0.7.20 — texto para a página do GitHub

**Tag:** `v0.7.20` · **Título:** `MeisterCode 0.7.20` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.20-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.19: o agente passa a lembrar-se do que já leu e deixa de reler os mesmos ficheiros em círculo.

## Instalar

Descarrega `Meister-IA-IDE-0.7.20-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
fc6cd8fd2a2eb5e089137ca9c142012f7418bf20b0f4fec746c19a9e1036713e
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.20-Setup.exe`

## O que muda

- **Memória de leituras.** Com modelos de janela pequena, o agente lia um ficheiro, concluía o que era e, depois de um corte de contexto, voltava a lê-lo — num caso real, o mesmo ficheiro 18 vezes. A app guarda agora, fora do contexto do modelo, a lista do que foi lido e a conclusão a que o modelo chegou.
- **Releituras travadas.** À segunda leitura do mesmo conteúdo, o modelo recebe-o com uma nota a lembrar a conclusão anterior. À terceira já não recebe o conteúdo, só a conclusão e a indicação para avançar; nas ações aparece «releitura evitada». Se insistir logo a seguir, o conteúdo passa. A leitura de código para editar nunca é travada.
- **Lista no início de cada pedido.** O modelo recebe uma lista curta do que já leu nesta conversa, que resiste aos cortes de contexto.

O resto é o da 0.7.19 (ver `docs/RELEASE-0.7.19.md`).
