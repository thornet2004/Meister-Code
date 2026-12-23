# Release 0.7.28 — texto para a página do GitHub

**Tag:** `v0.7.28` · **Título:** `MeisterCode 0.7.28` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.28-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O modelo da conversa passa a poder pedir apoio a um segundo modelo quando fica bloqueado numa tarefa.

## Instalar

Descarrega `Meister-IA-IDE-0.7.28-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(por preencher quando o Setup desta versão for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.28-Setup.exe`

## O que muda

- **Modelo de ajuda.** Em Configurações → Modelos ativos há um campo novo, «🆘 Ajuda». Escolhe aí um modelo de conversa de um provedor online (por exemplo, um do OpenRouter). É opcional: sem escolha, nada muda.
- **Como funciona.** Quando o modelo da conversa anda às voltas — repete a mesma coisa sem resultado ou não percebe um erro —, pode chamar a ferramenta `pedir_ajuda`: envia a pergunta, o que já tentou e os ficheiros de texto que interessam, recebe a resposta e é ele que a aplica. Na conversa fica um passo com a pergunta, os ficheiros enviados e a resposta.
- **Funciona com o provedor local ligado.** É o caso para que foi feito: o modelo local faz o trabalho e só pede apoio quando empanca.
- **O que sai do teu PC e o que custa.** Cada pedido de ajuda gasta créditos do provedor escolhido e envia-lhe a pergunta e os ficheiros de texto indicados, sempre de dentro da pasta de trabalho. Ficheiros com chaves ou segredos, ficheiros que não são de texto e o que passa do limite de tamanho não são enviados. Há no máximo 6 pedidos de ajuda por pedido teu, e cada um passa pela aprovação (no modo automático segue sem perguntar).
- Se o pedido de ajuda falhar (sem chave, sem créditos, sem rede), o modelo é avisado e continua sozinho.

O resto é o da 0.7.27 (ver `docs/RELEASE-0.7.27.md`).
