# Release 0.7.18 — texto para a página do GitHub

**Tag:** `v0.7.18` · **Título:** `MeisterCode 0.7.18` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.18-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.17: o agente deixa de parar a meio do trabalho sem razão.

## Instalar

Descarrega `Meister-IA-IDE-0.7.18-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
8f916423c6136adee9642878b0b4bba2da58ef5e2a7aa901d5608305ee43abd9
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.18-Setup.exe`

## O que muda

- **O agente parava a meio com a lista de tarefas por concluir.** Se o modelo acabar uma ronda sem chamar ferramentas e a lista de tarefas ainda tiver itens por fazer, a app diz-lhe o que falta e o pedido continua. Ao fim de dois avisos seguidos sem efeito, o pedido acaba como antes (para o modelo poder fazer uma pergunta ao utilizador).
- **Respostas que copiavam registos de ferramentas.** Modelos locais mais fracos respondiam com linhas «[ok] janela de contexto: …» copiadas de turnos antigos em vez de trabalhar. Essa resposta é agora descartada, o modelo é avisado e o pedido segue. Nas ações do agente aparece o passo «agente retomado».

O resto é o da 0.7.17 (ver `docs/RELEASE-0.7.17.md`).
