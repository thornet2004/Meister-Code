# Release 0.7.4 — texto para a página do GitHub

**Tag:** `v0.7.4` · **Título:** `MeisterCode 0.7.4` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.4-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Primeira versão pública da MeisterCode.

## Instalar

Descarrega `Meister-IA-IDE-0.7.4-Setup.exe` e corre-o (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
ab2596a0b2dd4a735e7ce3623f01261d830de85ed283ac48593d09fe12ad21ad
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.4-Setup.exe`

As ferramentas não vêm no instalador: instalam-se dentro da app, em **Ferramentas → ⬇ Atualizar ferramentas**.

## O que traz

- Interface limpa: abre só com a caixa de mensagem; projetos, conversas e ferramentas ficam numa gaveta lateral. Os modelos (Conversa, Código, Imagem, Vídeo, Áudio com voz) escolhem-se nas Configurações; a app não escolhe modelos por ti.
- Browser integrado num painel que se redimensiona com o rato; clique direito na caixa de mensagem para cortar, copiar e colar; interruptor para ligar o acesso pelo telemóvel sem abrir painéis.
- Com uma rig partilhada, a barra de estado diz se a rig está livre ou em uso (quem a administra vê por quem).
- O modelo da conversa passa o trabalho de programar ao modelo de código quando lho pedes.
- Agente de programação com pontos de restauro, validação do projeto e servidores de linguagem.
- «Cérebro» do projeto: o agente mantém um `progresso.md` na pasta do projeto e retoma a partir dele.
- Pedidos longos: os resultados antigos são encurtados perto do limite da janela de contexto; quando um pedido pára por um limite, a app diz porquê e oferece «Continuar».
- Modo «Provedor local» para modelos a correr numa rig (ver o projeto [Meister-HiveOs-IA-Tokens-Miner](https://github.com/thornet2004/Meister-HiveOs-IA-Tokens-Miner)).
- Conversa por voz, com confirmação natural quando falas (não repete o pedido à letra), leitura correta de horas e unidades, e voz à escolha: Piper (local, privada) ou uma voz natural online. E acesso pelo telemóvel na rede de casa ou por VPN (o telemóvel fica lembrado, só pede o código à primeira vez).
- Fórmulas matemáticas desenhadas (LaTeX/KaTeX): frações, expoentes e equações aparecem tipografadas, como num livro.
- Fotos lidas sem trocar de modelo: se o modelo de conversa não vê imagens mas o provedor tem um que vê, a app lê a imagem com esse e o modelo de conversa responde.
- Análise de folhas de Excel: o agente analisa ficheiros `.xlsx`/`.xlsm` e responde com rigor (lê a estrutura, calcula e valida), útil em folhas grandes ou com layout complicado. Usa o modelo de conversa (compatível com OpenAI, ex.: a tua rig).
- Quem tem uma rig partilhada com amigos administra as chaves a partir da própria app, com um atalho para a página de administração da rig.
- 47 ferramentas instaláveis a pedido (análise, engenharia inversa, hardware), incluindo o hashcat.

## Limitações conhecidas

- Projeto pessoal em desenvolvimento: muda depressa e não tem garantias.
- Só Windows.
- A app ainda não se atualiza sozinha a partir destas releases: para atualizar, descarrega o instalador novo e corre-o por cima.
