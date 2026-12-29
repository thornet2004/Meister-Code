# MeisterCode 0.7.80

Data: 29/12/2026. Leva da 0.7.79 à 0.7.80.

## Atualizar ferramentas já instaladas

Até aqui, uma ferramenta que já estivesse na pasta aparecia como «Instalada» para sempre — mesmo quando o catálogo passava a apontar para uma versão mais recente. Não havia forma de a atualizar pela app.

- **Estado novo «Atualização disponível».** No painel «Atualizar ferramentas», **qualquer** ferramenta (binário, arquivo, instalador ou código-fonte do GitHub) que esteja na pasta **mas numa versão diferente** da do catálogo passa a aparecer como «Atualização disponível», com uma nota a explicar.
- **Dá para atualizar.** Essas ferramentas ficam selecionáveis como as que faltam instalar; o «Selecionar tudo» também as apanha, por isso dá para atualizar todas de uma vez.
- **Como sabe que mudou:** compara o identificador da versão instalada (SHA/commit guardado no registo da app) com o do catálogo. Se não bater, há versão nova.
- **Código-fonte do GitHub:** como é barato de voltar a descarregar, fica «Atualização disponível» mesmo quando está na pasta sem registo nenhum (posto por uma via antiga ou à mão) — era o caso que prendia a ferramenta em «Instalada».

## Limites

- A atualização junta por cima; não apaga ficheiros que tenham deixado de existir na versão nova (como já acontecia).
- Um binário grande posto na pasta **sem qualquer registo** da app continua «Instalada»: sem registo não dá para saber a versão, e não vale a pena obrigar a um download enorme à toa. Se o catálogo mudar de versão depois de a app o ter instalado (com registo), aí sim fica «Atualização disponível».

## Setup

- **Construído a 29/12:** `dist/Meister-IA-IDE-0.7.80-Setup.exe`, 106 742 882 bytes, SHA-256 `6f5e1a852c61af10deb929776ed33075fe1299bea9ae9ce09e8bc011c8c09c87`.
- A release no GitHub (com este `.exe` como ficheiro) é criada pelo dono.

## Testes

- `tests/test_tool_installer.py`: dois testes novos — uma ferramenta de código-fonte do GitHub, e uma ferramenta qualquer (arquivo/binário), ficam «Atualização disponível» quando o catálogo muda de versão; reinstalar atualiza o conteúdo; e um binário sem registo nenhum continua «Instalada».
- `python -m ruff check .` sem achados; `node --check web/tool-updates.js` ok; suite Python completa a passar.
