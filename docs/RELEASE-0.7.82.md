# MeisterCode 0.7.82

Data: 29/12/2026. Leva da 0.7.81 à 0.7.82.

## Mais ferramentas a atualizarem-se a partir da origem

A 0.7.81 passou a procurar versões novas no GitHub. Ficavam de fora as ferramentas que vêm de outros sítios, as que têm passos de instalação e as releases em que o ficheiro mudou de nome. Esta versão cobre a maior parte desses casos. O botão do painel passou a chamar-se **«Procurar atualizações»**.

- **Pacotes Python (PyPI).** Para cada pacote que a ferramenta descarrega, a app vê a versão mais recente com o mesmo tipo de ficheiro (mesma versão de Python e plataforma) e que os outros pacotes da mesma ferramenta aceitem. O SHA-256 é o que o PyPI publica. Se as versões novas não baterem entre si, a ferramenta não se atualiza.
- **Go (go.dev).** A versão estável mais recente, com o SHA-256 publicado em go.dev.
- **Modelos (Hugging Face).** Só conta como novo quando o ficheiro que a ferramenta usa mudou — não basta o repositório ter mexido. O SHA-256 é o que o Hugging Face guarda para o ficheiro; nos ficheiros pequenos, o do ficheiro descarregado ao preparar.
- **Ferramentas com passos de instalação** (npm, pip a partir do código-fonte, cópia de ficheiros, MSI). Passam a poder atualizar-se: os caminhos que levam a versão no nome seguem a versão nova e o passo repete-se sobre o que foi descarregado de novo. **Quando a instalação corre programas sobre código novo (npm, pip), a app avisa e pede confirmação**, e essas ferramentas não entram no «Preparar as N atualizações» em bloco.
- **O nome do ficheiro mudou na release nova.** A app mostra os ficheiros do mesmo tipo e é o utilizador que escolhe qual é.

### O que continua de fora

- **O núcleo** (Python, Node, 7-Zip e os pacotes Python do núcleo): a própria app corre em cima dele; muda com a app.
- **Origens sem registo de versões** (sigrok, Eclipse, Wireshark, MSYS2, espelho do GIMP): a app não tem como saber qual é a versão mais recente.
- **Ferramentas cuja versão está toda num ficheiro de bloqueio que vem com a app** (REA, gopls) e as que são só pacotes do núcleo: mudam com a app.
- **Releases sem nenhum ficheiro do tipo esperado**: não há o que escolher.

### Avisos

- A versão nova continua a **não ser revista por quem fez o catálogo**. Com passos de instalação o risco é maior: corre-se `npm`/`pip` sobre código novo, e as dependências vêm do bloqueio que segue com a app — se o projeto as mudou, a instalação falha. Nesse caso: «Voltar à versão do catálogo» e instalar de novo.
- Uma atualização preparada continua a só poder mudar a versão: mesmos passos, mesma pasta, **mesma origem** (o mesmo repositório do GitHub ou do Hugging Face, go.dev, PyPI). Nos passos que correm programas só mudam os caminhos com a versão no nome. Um `atualizacoes.json` que tente mais do que isso é ignorado.

## O resumo da procura deixou de enganar

Na 0.7.81, depois de atualizar as ferramentas, procurar outra vez voltava a dizer «20 com versão nova (13 podem atualizar-se aqui)» — as mesmas 13 que já tinham sido atualizadas, porque a comparação era sempre com o catálogo da app.

- O resumo passa a dizer **o que há por fazer**: quantas têm versão nova por atualizar (ou «Nada para atualizar aqui»), quantas estão preparadas e falta instalar, quantas já foram atualizadas por aqui, e quantas têm versão nova mas só mudam com a app.
- No cartão, uma ferramenta já atualizada diz «Atualizada a partir da origem: X → Y», e só volta a mostrar «Versão nova» se a origem tiver mexido outra vez.
- As ferramentas que não se atualizam por aqui (núcleo) aparecem como nota discreta, não como aviso.

## Correção no instalador

- Um passo que executa programas **repete-se quando aquilo de que parte foi descarregado de novo** nessa passagem. Antes, numa atualização em que o resultado do passo já existia (por exemplo um ficheiro copiado do código-fonte), o passo era dado por feito e ficava a versão antiga.

## Setup

- **Construído a 29/12:** `dist/Meister-IA-IDE-0.7.82-Setup.exe`, 106 764 613 bytes, SHA-256 `bf00b38587db5fb4511fd1c9c813f97649113f93e4f57b5b4a8ccc4ae59503e9`.
- A release no GitHub (com este `.exe` como ficheiro) é criada pelo dono.

## Testes

- `tests/test_tool_updates.py` (13): PyPI com exigências entre pacotes, go.dev, modelos do Hugging Face, escolha do ficheiro, passos de instalação que seguem a versão e se repetem, e as regras do que uma atualização preparada pode mudar (outro repositório, outra pasta, outro modo de instalar são recusados).
- `tests/tool-upstream-ui.cjs`: confirmação antes de preparar o que corre programas; escolha do ficheiro.
- Ensaio verdadeiro (29/12): 55 ferramentas consultadas, 22 com versão nova, 17 atualizáveis aqui; preparadas a sério as do Piper (PyPI), KitAssets (PyPI, dois pacotes), Glasgow, ImageMagickMCP e GIMP. **Não ensaiado:** a instalação verdadeira dessas cinco (pedem o núcleo instalado) e a escolha do ficheiro numa release real.
- `python -m ruff check .` sem achados; suite Python completa a passar.
