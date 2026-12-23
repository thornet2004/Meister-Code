# Release 0.7.60 — texto para a página do GitHub

**Tag:** `v0.7.60` · **Título:** `MeisterCode 0.7.60` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.60-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Medir a eficiência: a app passa a registar tokens, velocidade de geração, reuso de cache e aceitação da decodificação especulativa — para saber o que otimizar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.60-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
f11a59a1c9c30335f8848ddb84383faa4777e4e0884a323e26f25a38b4fe54b9
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.60-Setup.exe`

## O que muda

- **Os tokens deixam de sair a zero.** No streaming, a app passa a pedir o uso ao servidor (`stream_options.include_usage`). Sem isso, os servidores compatíveis com a OpenAI (a rig/llama.cpp incluída) não mandam o uso no stream, e a app ficava sem contagem de tokens — e sem conta de custo nos modelos locais. Agora o `usage` chega e é somado por ronda como sempre.
- **Medição de velocidade e cache.** O adaptador passa a captar também o objeto `timings` que a llama.cpp manda no fim: dele saem a **velocidade de geração** (tokens/s), a **fração do prompt reaproveitada da cache** (quanto o servidor não teve de reprocessar) e a **aceitação do MTP** (quanto da decodificação especulativa foi aceite). Tudo isto é guardado na resposta.
- **Banco de ensaio mostra os números.** O `avaliar_modelos.py` guarda, por tarefa, tokens de entrada/saída, tokens/s, cache e MTP, e mostra-os na corrida ao vivo e na `--tabela` (linhas novas: «Geração (tok/s)», «Cache de prompt», «Aceitação MTP», medianas por modelo). Serve para comparar modelos e afinações com números, não a olho.

## A saber

- É instrumentação: não muda o que o modelo faz, dá-nos a régua para decidir as otimizações seguintes (ferramentas em paralelo, esforço de raciocínio adaptativo, afinação do MTP na rig).
- O `include_usage` é padrão da OpenAI e aceite pelos provedores compatíveis; onde o servidor não mandar `timings`, as medidas ficam simplesmente vazias (sem erro).
- A chave do provedor nunca vai para o disco nem para os registos; a medição usa só os contadores que o servidor devolve.

O resto é o da 0.7.59 (ver `docs/RELEASE-0.7.59.md`).
