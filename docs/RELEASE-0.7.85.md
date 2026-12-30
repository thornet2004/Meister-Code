# MeisterCode 0.7.85

Data: 30/12/2026. Leva da 0.7.84 à 0.7.85.

## GDTech BoardView no catálogo de ferramentas

Ferramenta nova em «Atualizar ferramentas»: **GDTech BoardView (com ponte MCP)**, um visualizador de boardviews para reparação de placas (gráficas, motherboards, portáteis) que o modelo consegue acompanhar.

- Com ela instalada, pede-se no chat «abre o boardview», carrega-se a placa na janela e o modelo passa a ver o que lá está: a placa aberta, o que está selecionado, componentes, redes e pinos.
- O modelo segue linhas de alimentação através de bobinas, fusíveis e resistências de 0 Ω, monta a lista do caçar curto, aponta e marca peças na janela, vira a placa e guarda notas da reparação.
- Com o esquema elétrico em PDF ligado à placa, o modelo procura um componente ou uma rede em todas as páginas, lê o texto de uma página e vê a página, ou um recorte ampliado, como imagem; a janela do esquema acompanha.
- São 23 ferramentas `boardview_*`. A ponte é um canal local, só do utilizador da máquina; nada sai do computador.
- O código vem de `https://github.com/thornet2004/gdtech-boardview-mcp`, uma cópia do GDTech BoardView de GDTechinfo (licença MIT) com a ponte e o servidor MCP acrescentados.

### Como se instala

- Código-fonte de um commit fixo, com SHA-256, como as outras ferramentas de código.
- Corre do código com o Python do núcleo. A instalação põe no ambiente partilhado o PySide6-Essentials e o shiboken6 6.12.1, o pycryptodome 4.8.1, o PyOpenGL 4.0.0 e o pypdfium2 5.16.1, todos com SHA-256 fixo. São cerca de 95 MB de download e 420 MB instalados.
- O `ferramenta.json` vem no próprio repositório; a aprovação das chamadas é automática e muda-se nas definições da ferramenta.

## Setup

- **Construído a 30/12:** `dist/Meister-IA-IDE-0.7.85-Setup.exe`, 106 768 450 bytes, SHA-256 `6eca4c4267b7dd7c7e6ca379ef52ef54d18f03472861cc7ba63912a37c073a47`.
- A release no GitHub (com o `.exe` como ficheiro) é criada pelo dono.

## Testes

- Instalação verdadeira numa pasta de ensaio, com o instalador da app e o Python do núcleo: instalada em 82 s, e o programa carrega com os pacotes instalados.
- A mesma ferramenta foi usada a sério com uma placa verdadeira antes de entrar no catálogo.
- `python -m ruff check .` sem achados; suite Python completa: 722 OK.
- **Não ensaiado:** a instalação pelo painel da app empacotada com esta versão; Linux.
