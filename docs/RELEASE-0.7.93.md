# MeisterCode 0.7.93

Data: 30/12/2026. Leva da 0.7.92 à 0.7.93.

## Cibersegurança: verificar o que as tuas máquinas expõem na rede

Ferramenta nova para o agente, `rede_verificar`. Pede-se por palavras: «vê que portas estão abertas na rig», «verifica a minha rede».

- **O que faz:** liga-se às portas TCP de uma máquina, ou das máquinas da rede local, e diz quais estão abertas e o que cada serviço diz de si: a versão do SSH, o servidor web e o título da página, e se um servidor de modelos de IA entrega a lista de modelos sem chave.
- **Pontos de atenção:** assinala serviços que costumam ser um risco quando ficam abertos na rede — Telnet e FTP (sem cifra), partilhas de ficheiros, acesso remoto ao ecrã (RDP, VNC), bases de dados, a API do Docker, servidores de IA sem chave.
- **Alvo:** um endereço, o nome de uma máquina, uma rede até 256 endereços (`192.168.1.0/24`) ou «rede», que é a rede local do PC.
- **Portas:** as 41 mais comuns por omissão, ou uma lista (`22,80,8000-8100`). Numa máquina, até 4096 de cada vez; numa rede inteira, até 64.

## Limites postos de propósito

- **Só redes privadas.** Um endereço público é recusado, e um nome que resolva para um endereço público também. A app não serve para varrer máquinas na internet.
- **Só leitura.** Faz ligações normais e pedidos de leitura. Não tenta palavras-passe, não envia comandos e não explora nada.
- **Cada verificação pede a tua confirmação**, mesmo com o agente em modo automático, e não há «permitir nesta sessão» para este cartão.
- Só na conversa principal: os subagentes de leitura não a têm.

## O que não faz

- Não vê UDP, e uma porta que não aparece pode estar fechada ou só filtrada por uma firewall. Uma máquina sem portas abertas não aparece na lista.
- Uma porta aberta não é por si uma falha, e a ferramenta não diz que uma máquina «está segura».
- Não verifica vulnerabilidades (CVE) dos programas encontrados nem das dependências dos projetos.
- Não entra nas máquinas: não vê a firewall, as atualizações nem as permissões por dentro.

## Testes

- `tests/test_network_check.py` (9 novos), com serviços de ensaio no próprio PC. `python -m ruff check .` sem achados.
- **Ensaio verdadeiro numa máquina** da rede local, com as 41 portas comuns, em 6 s: encontrou o SSH com a versão e dois serviços web, um deles a pedir chave na lista de modelos. Nenhum ponto de atenção.
- **Não ensaiado:** uma rede inteira verdadeira (254 endereços; pelas contas demora até cerca de 50 s), a ferramenta chamada por um modelo verdadeiro, e o cartão de confirmação na app instalada.

## Setup

`Meister-IA-IDE-0.7.93-Setup.exe`, 106 819 346 bytes, SHA-256 `78bf58be0f3f2bf16c4fa39ffafd5f59096e01dcc731016fcaa4da66529c4513`. O pacote não foi instalado nem aberto.
