# Release 0.7.13 — texto para a página do GitHub

**Tag:** `v0.7.13` · **Título:** `MeisterCode 0.7.13` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.13-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Pequena atualização sobre a 0.7.12: com a app aberta, a rig deixa de descarregar o modelo que estás a usar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.13-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
f931b125d85341a90963c7c2e9b0a0121f503cfa0b8811f84ad25419dfc98219
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.13-Setup.exe`

## O que muda

- **O modelo em uso não é descarregado enquanto a app está aberta.** A rig descarrega os modelos que não são «quentes» ao fim de 10 minutos parados; bastava demorar a responder para a mensagem seguinte esperar minutos por uma nova carga. Agora a app, enquanto está aberta, vai dizendo à rig que ainda quer o modelo escolhido no seletor, e a rig não o tira. Se fechares a app, a rig volta a descarregá-lo passado o tempo habitual.

**Precisa do porteiro atualizado na rig** (minerador `meisterllm` com o `GET /status?manter=`). Com um porteiro antigo a app funciona como na 0.7.12.

O resto é o da 0.7.12 (ver `docs/RELEASE-0.7.12.md`).
