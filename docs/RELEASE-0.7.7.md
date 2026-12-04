# Release 0.7.7 — texto para a página do GitHub

**Tag:** `v0.7.7` · **Título:** `MeisterCode 0.7.7` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.7-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.6.

## Instalar

Descarrega `Meister-IA-IDE-0.7.7-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
e047a76ceb81cdab9b5a1689b4730b28d8c405c018bc43639da156fe641a7029
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.7-Setup.exe`

## O que muda

- Quando o modelo repete a mesma chamada de ferramenta sem progresso, o pedido já não pára logo com «Chamadas repetidas sem progresso» à espera de um clique em «Continuar». O modelo é avisado no próprio resultado de que repetir não muda nada e o trabalho segue sozinho; nas ações fica uma linha «repetição detetada». O pedido só pára se o modelo ignorar três avisos seguidos — e continuam a valer os limites de tempo, tokens e chamadas.

O resto é o da 0.7.6 (ver `docs/RELEASE-0.7.6.md`).
