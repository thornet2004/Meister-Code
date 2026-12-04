# Release 0.7.17 — texto para a página do GitHub

**Tag:** `v0.7.17` · **Título:** `MeisterCode 0.7.17` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.17-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.16: saem mais três tetos que paravam trabalhos longos.

## Instalar

Descarrega `Meister-IA-IDE-0.7.17-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
47c592ad88db6593d9c6e128683d21d9670c90d0b9e928e73d457c3580ba9914
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.17-Setup.exe`

## O que muda

- **«Limite de 240 ações no diário atingido».** Um pedido com mais de 240 ações do agente parava com este erro. O diário passa a largar as ações mais antigas que já têm resultado conhecido; as de resultado incerto ficam sempre guardadas, porque são as que a retoma precisa de rever.
- **«Limite de vinte retomas atingido».** Um trabalho pode ser retomado as vezes que for preciso; guardam-se as últimas vinte tentativas.
- **«Limite de seis subagentes por pedido atingido».** O agente pode delegar em quantos subagentes precisar num pedido (continuam a correr no máximo oito tarefas pendentes ao mesmo tempo).

O resto é o da 0.7.16 (ver `docs/RELEASE-0.7.16.md`).
