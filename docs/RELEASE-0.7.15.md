# Release 0.7.15 — texto para a página do GitHub

**Tag:** `v0.7.15` · **Título:** `MeisterCode 0.7.15` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.15-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Junta a 0.7.14 (que não chegou a ter instalador) e duas mudanças novas: os subagentes deixam de ter limites e o modo de aprovação passa a valer logo, mesmo com o agente a trabalhar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.15-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
289e70471d1e24a580721988a56b61120befdf5e88d2ba4bad1e5d1f209c56df
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.15-Setup.exe`

## O que muda

- **Os pedidos deixam de ter teto de chamadas, de tokens e de tempo** (da 0.7.14). Acabou o «Limite de chamadas de ferramentas atingido»: os três limites vêm a 0, que significa «sem limite», e os tetos antigos guardados são limpos uma vez, ao abrir. Quem quiser um teto define-o em «Processos / Git» → «Limites por pedido». **Atenção com modelos pagos:** sem limites, um pedido que não termine gasta créditos até o parares; aí vale a pena definir um custo máximo.
- **Os subagentes também deixam de ter limites.** Paravam aos 12 ciclos («análise incompleta») e falhavam se pedissem mais de 16 ferramentas de uma vez. Agora seguem até acabar, como o agente principal.
- **Mudar o modo de aprovação vale logo.** Se passares para «Correr tudo sem perguntar (yolo)» com o agente a trabalhar, o pedido que está a decorrer deixa de perguntar a partir desse momento, e o cartão de aprovação que estivesse à espera é respondido sozinho. O mesmo vale para o âmbito (projeto ou computador) e para os subagentes. Continuam a pedir confirmação os comandos perigosos e as ferramentas MCP ou de pasta marcadas para perguntar sempre.

O resto é o da 0.7.13 (ver `docs/RELEASE-0.7.13.md`).
