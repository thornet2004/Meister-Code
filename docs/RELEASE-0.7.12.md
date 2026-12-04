# Release 0.7.12 — texto para a página do GitHub

**Tag:** `v0.7.12` · **Título:** `MeisterCode 0.7.12` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.12-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.11: ao abrir, a app usa o modelo que a rig já tem carregado, e o corte de contexto passa a guiar-se pela conta de tokens do servidor.

## Instalar

Descarrega `Meister-IA-IDE-0.7.12-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
ec9a1a311a1db52f1fb4462183e21be8209a02ee5ebd919eb4efdbc02220287d
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.12-Setup.exe`

## O que muda

- **Ao abrir, a app trabalha com o modelo que a rig tem carregado.** A rig descarrega os modelos parados há algum tempo e repõe os «quentes»; a app insistia no modelo que tinha ficado guardado no seletor e isso obrigava a uma carga de minutos logo à primeira mensagem. Agora, ao arrancar, a app pergunta à rig o que está carregado e o seletor passa para esse modelo. Só carrega outro quando o mudas no seletor (e aí começa a carregar logo). Se a rig não tiver nenhum modelo carregado, começa a carregar o escolhido, como antes.
- **O corte de contexto guia-se pela conta do servidor.** A app estima os tokens pelo número de caracteres, e há modelos locais em que o servidor conta bem mais (a app estimava cerca de 15 mil e o servidor contou 32 892) — com a estimativa a dizer que cabia, nada era encurtado e o pedido era recusado. Quando o servidor recusa por exceder a janela, a app mede agora a diferença entre a conta dele e a sua, corta por essa medida e repete; nos pedidos seguintes ao mesmo modelo, o corte preventivo já conta com ela.

O resto é o da 0.7.11 (ver `docs/RELEASE-0.7.11.md`).
