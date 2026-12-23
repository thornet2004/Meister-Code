# Release 0.7.61 — texto para a página do GitHub

**Tag:** `v0.7.61` · **Título:** `MeisterCode 0.7.61` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.61-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Engenharia inversa mais certeira: o assistente ganha um método para não se fixar na primeira hipótese ao deduzir um formato ou algoritmo a partir de exemplos.

## Instalar

Descarrega `Meister-IA-IDE-0.7.61-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
ff8ab3d821a498a22bc7f874995ea17fa9f29b1b3377fa2c597c3e00ce8ef3d7
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.61-Setup.exe`

## O que muda

- **Método para engenharia inversa.** Ao deduzir um formato ou algoritmo a partir de exemplos (por exemplo, o campo de verificação de um ficheiro binário), o assistente passa a ser orientado a não se prender à primeira hipótese: procurar o campo de verificação primeiro no **fim do ficheiro**, testar **algoritmos simples** (soma, XOR, complemento) antes de hashes, e **confirmar que a fórmula reproduz todos os exemplos** dados antes de a aplicar a um ficheiro novo.

## A saber

- É uma orientação de método na instrução de sistema — geral para qualquer trabalho de engenharia inversa, não uma solução para um caso concreto.
- Nasceu de um diagnóstico a uma tarefa de ensaio que falhava sempre: o modelo confundia bytes de enchimento parecidos com um hash, no início do ficheiro, com o campo de verificação, e nunca chegava aos bytes certos no fim. A orientação ataca esse padrão, mas não garante o acerto em modelos locais mais pequenos.
- Não muda ferramentas nem dados: é só a forma como o assistente aborda o problema.

O resto é o da 0.7.60 (ver `docs/RELEASE-0.7.60.md`).
