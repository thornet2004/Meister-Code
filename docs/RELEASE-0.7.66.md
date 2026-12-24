# Release 0.7.66 — texto para a página do GitHub

**Tag:** `v0.7.66` · **Título:** `MeisterCode 0.7.66` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.66-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O assistente deixa de largar dados de teste nos teus ficheiros: a app avisa-o do que os comandos dele alteraram sem querer.

## Instalar

Descarrega `Meister-IA-IDE-0.7.66-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
b990f32d38697ab2e594df7edf828b1a90cd00f418498225fc95e1aa24007e09
```

(Tamanho: 106 004 306 bytes. Leva da 0.7.65 à 0.7.66.)

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.66-Setup.exe`

## O que muda

- **Aviso de ficheiros alterados pelos comandos.** Quando o assistente ensaia um programa na pasta do projeto, esse programa pode gravar nos teus ficheiros de dados (uma lista de tarefas, uma base de dados pequena). Na revisão final, a app passa a dizer ao assistente que ficheiros já existentes mudaram por efeito dos comandos dele, mostra o conteúdo original quando é texto pequeno e manda-o repor o que for dado de teste. Na conversa fica um passo «ficheiros alterados pelos comandos».

## A saber

- No nosso ensaio (acrescentar uma funcionalidade a um programa com dados já existentes), o modelo local passou de 3 em 5 para 5 em 5.
- O aviso só aparece quando a revisão final está ligada (Configurações → Agente) e cobre os comandos corridos pelo assistente dentro da pasta do projeto, em ficheiros até 8 MiB.
- Ficheiros que o assistente editou de propósito, ou que já voltaram ao conteúdo original, não são referidos.

O resto é o da 0.7.65 (ver `docs/RELEASE-0.7.65.md`).
