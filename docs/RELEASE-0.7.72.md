# MeisterCode 0.7.72

Data: 25/12/2026. Leva da 0.7.71 à 0.7.72.

## Fase 2 dos subagentes: especialistas que **escrevem**

A 0.7.71 trouxe revisores de leitura focados (`seguranca`, `desempenho`, `testes`) e a orquestração. A fase 2 acrescenta dois especialistas que **implementam**, não só revêem:

- **`documentar`** («Documentar») — escreve e atualiza README, docstrings e comentários fiéis ao código real (lê antes de escrever, não inventa comportamento; não mexe na lógica nem nos testes a não ser para corrigir exemplos que deixaram de bater certo).
- **`testar`** («Escrever testes») — escreve e corrige testes, acrescenta casos-limite e asserções que falhem quando o comportamento está errado, consulta `projeto_verificacoes` e corre `projeto_validar` (os testes novos têm de passar sem partir os existentes; não altera o código de produção para um teste passar).

### Como foi feito (desenho seguro)

Os dois correm como **família `build`**: na mesma **worktree Git / cópia isolada**, com as mesmas ferramentas de escrita e, sobretudo, **a mesma revisão obrigatória antes de aplicar ao original**. Só muda o *prompt* focado — toda a maquinaria de isolamento, verificação e aplicação é reaproveitada.

Em código: um conjunto `BUILD_PROFILES = {build, documentar, testar}` em `agent_runtime.py`, e as comparações literais `perfil == 'build'` do `api_agent.py` passaram a `perfil in BUILD_PROFILES` (8 pontos). O perfil interno do subagente continua a normalizar para `build`, por isso as ferramentas (`BUILD_CHILD_TOOLS`), as aprovações e o fluxo de proposta → revisão → aplicar ficam iguais ao `build` genérico. Sem shell genérico nem MCP, como o `build`.

O orquestrador (agente principal) passa a saber delegar também estes dois: enum e descrição do `agente_delegar` (`tool_catalog.py`) e a diretriz de orquestração (`chat_messages.py`) foram atualizados, com saldo neutro no tamanho do prompt (para não deslocar o corte de contexto da rig). Interface: seletor de subagente e «Modelos por perfil» ganham `documentar` e `testar` (`web/index.html`, `web/agent-workspace.js`).

### O que **não** mudou

- Continua o limite de **dois subagentes em paralelo** (decisão do user: o objetivo é qualidade, não velocidade).
- Os revisores de leitura (`seguranca`, `desempenho`, `testes`, `explore`, `plan`, `review`) ficam de leitura, fora da família de escrita.
- Nada muda na rig.

## Testes

- `tests/test_agent_profiles.py` (+2, 17 no total): registo + delegabilidade + pertença à família de escrita; e um especialista de escrita (`documentar`) que escreve na área isolada, fica em `awaiting_review`, **não toca no original até aplicar**, e aplica.
- `python -m ruff check .` → sem achados.
- Suite Python completa — ver `progresso.md`.

## Setup

**Setup 0.7.72 construído** (`dist/Meister-IA-IDE-0.7.72-Setup.exe`, 106 055 833 bytes, SHA-256 `f7934593c708a76460033880b689c62e87484c0932fa6c6149bd84ec8f6b38bb`; leva da 0.7.71 à 0.7.72). A app instalada não foi aberta.
