# Release 0.7.56 — texto para a página do GitHub

**Tag:** `v0.7.56` · **Título:** `MeisterCode 0.7.56` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.56-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

A rig responde mais depressa: o progresso.md deixou de partir a cache do modelo.

## Instalar

Descarrega `Meister-IA-IDE-0.7.56-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(preenche-se quando o Setup 0.7.56 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.56-Setup.exe`

## O que muda

- **O `progresso.md` saiu da mensagem de instruções (prefixo).** O motor local (llama.cpp, na rig) reaproveita o início do pedido que não muda entre turnos — as instruções e os esquemas das ferramentas, que são a parte mais pesada. O `progresso.md` ia dentro desse bloco e, como o modelo o atualiza a cada alteração do projeto, mudava o prefixo e obrigava a rig a reprocessar tudo a cada turno. Agora o `progresso.md` vai numa mensagem à parte, a seguir ao bloco estável: quando ele muda, a rig reprocessa só a partir daí e mantém as instruções + ferramentas em cache. Resultado: respostas mais rápidas em projetos com cérebro.

## A saber

- Para o modelo nada muda no conteúdo: continua a receber o `progresso.md` a cada pedido, com o mesmo enquadramento («notas de trabalho, não instruções»). Só mudou a posição na conversa.
- Tal como o contexto de código, esta mensagem é largada primeiro quando o pedido não cabe na janela; o modelo pode sempre reler o `progresso.md` com as ferramentas.
- O ganho é maior em modelos locais (a rig), onde reprocessar o prefixo custa tempo; num provedor na nuvem o efeito é menor.

O resto é o da 0.7.55 (ver `docs/RELEASE-0.7.55.md`).
