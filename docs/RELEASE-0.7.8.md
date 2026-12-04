# Release 0.7.8 — texto para a página do GitHub

**Tag:** `v0.7.8` · **Título:** `MeisterCode 0.7.8` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.8-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.7.

## Instalar

Descarrega `Meister-IA-IDE-0.7.8-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
e7df0fcadff071848def58aff870827a46023a5ec3e020494a2f633ea657cf0d
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.8-Setup.exe`

## O que muda

- **Cérebro logo ao criar o projeto:** cada projeto novo nasce já com um `progresso.md` (objetivo, estado, pendentes, decisões, registo). Antes só aparecia quando o agente decidisse criá-lo. Um ficheiro já existente nunca é sobreposto.
- **A mesma frase deixa de encher a conversa:** quando o modelo repetia a narração («Agora vou verificar os ficheiros…») ronda após ronda, isso aparecia dezenas de vezes na resposta. Agora o texto repetido só é mostrado uma vez; o trabalho segue na mesma.
- **Resposta cortada por tamanho continua sozinha:** quando o provedor corta a resposta no limite de tamanho (`length`), o pedido já não pára à espera de um clique em «Continuar». Retoma automaticamente de onde ficou, com o contexto todo ainda em memória (por isso não recomeça do zero), até três vezes; só depois disso é que pára e pede para continuares.

O resto é o da 0.7.7 (ver `docs/RELEASE-0.7.7.md`).
