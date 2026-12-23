# Release 0.7.55 — texto para a página do GitHub

**Tag:** `v0.7.55` · **Título:** `MeisterCode 0.7.55` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.55-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Em código e segurança, o modelo verifica com as ferramentas antes de afirmar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.55-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
505116d819bb41b417722ef843fb6fd9e6ae7c0e7b4e00bb3f476f6038cadfdf
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.55-Setup.exe`

## O que muda

- **Verificar antes de afirmar.** A instrução de base do modelo passa a pedir-lhe, em pedidos de código ou de segurança, que compile, corra ou analise com as ferramentas o que escreve ou avalia, em vez de responder de memória. Serve para apanhar casos em que o modelo dava uma resposta plausível mas errada sem a ter experimentado (por exemplo, dizer que um troço de código está corrigido sem o compilar).

## A saber

- É uma diretriz na *system prompt*, não um passo que a app force: cabe ao modelo usar as ferramentas que já tem (compilar, correr, REA, etc.). Se o agente não as tiver disponíveis, nada lhe é prometido.
- Vale para a app e para o chat do telemóvel, que partilham o mesmo espírito de instrução (português, claro e direto).

O resto é o da 0.7.54 (ver `docs/RELEASE-0.7.54.md`).
