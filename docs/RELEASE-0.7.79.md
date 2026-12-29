# MeisterCode 0.7.79

Data: 29/12/2026. Leva da 0.7.78 à 0.7.79.

## Ferramentas instaláveis de um repositório PRIVADO do GitHub

Até aqui a app só instalava ferramentas de endereços públicos, com SHA-256 fixo. A 0.7.79 permite instalar e atualizar uma ferramenta a partir de um repositório **privado** do dono.

- **Lista privada à parte:** `tools_manifest_privado.json`, ao lado do manifesto público. Fica só na versão do dono — o `publicar.py` não a leva para a cópia pública e o documento de fontes (`Sources_ferramentas.md`) nunca lista estas ferramentas.
- **Autenticação pelo token do dono:** um token do GitHub (só de leitura) guardado no `config.json` (`github_token`), junto às chaves de API — nunca vai para o frontend, para os registos nem para o git. Em alternativa, a variável de ambiente `MEISTER_GITHUB_TOKEN`.
- **Campo para o token na app:** no painel «Atualizar ferramentas», o cartão de uma ferramenta privada mostra um campo para colar o token e um botão «Guardar token». A app só sabe se o token está ou não definido — o valor nunca lhe é devolvido.
- **Descarga segura:** ação de instalação nova `source-privado` — vai buscar o arquivo do repositório à API do GitHub (`/repos/<dono>/<nome>/tarball/<commit>`) com o token no cabeçalho `Authorization`. A integridade vem do **commit fixo** (imutável) indicado na lista.
- **Primeira ferramenta privada:** uma ferramenta do dono, de um repositório privado do GitHub. Aparece na lista de ferramentas da app como as outras (só a instala quem tiver o token).

## Kit de Captura atualizado na lista

A ferramenta **Kit de Captura** (`KitAssets`) já estava na lista pública da app, mas apontava para o commit antigo (24/11). Passou a apontar para o commit novo do repositório público `thornet2004/kit-assets` (29/12) — assim, quem instalar ou mandar atualizar a app descarrega o kit já com a captura sempre em `.har`. Continua a ser uma ferramenta pública (não precisa de token).

## Limites

- Sem token, a instalação da ferramenta privada falha com uma mensagem a dizer que falta o token (as públicas não são afetadas).
- A atualização da ferramenta não apaga ficheiros que desapareçam do repositório (junta por cima); a cada nova versão, subir o commit (`ref`) na lista privada.
- **Setup 0.7.79 construído** (29/12, `dist/Meister-IA-IDE-0.7.79-Setup.exe`, 106 723 521 bytes, SHA-256 `f2c6b3657a9d31597811798aa8391d9e0269b8f364f218915e74e3df51576a1c`; leva da 0.7.78 à 0.7.79). A app instalada não foi aberta.

## Testes

- Instalador ensaiado com download simulado: extrai para o sítio certo, o cabeçalho leva o token, sem token dá erro claro e reinstalar não repete o passo.
- Campo do token: a ponte grava o token no `config.json`, reporta só se está definido e nunca o devolve; teste novo (`set_github_token` + `github_token_set`).
- `python -m ruff check .` sem achados; suite Python completa a passar (contagens de ferramentas atualizadas 55→56/57; novos ramos de `source-privado`, `step_id`, `sources_markdown`).
