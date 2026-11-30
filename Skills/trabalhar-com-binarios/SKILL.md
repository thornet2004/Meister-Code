---
name: trabalhar-com-binarios
description: Analisar e alterar binários (ELF, .so, .exe, firmware, .bin) na pasta do projeto, por intervalos e com o contexto aliviado.
---

Trabalha o binário como FICHEIRO na área de trabalho, nunca a partir de conteúdo
colado na conversa: um binário inteiro no contexto enche a janela, atropela-a e
abranda tudo. Se o ficheiro não estiver no workspace, pede ao utilizador a pasta
ou o caminho antes de começar.

Binários não são UTF-8: não uses ler_codigo nem pesquisar_conteudo neles. Lê por
SECÇÕES e INTERVALOS com executar_comando ou processo_iniciar — readelf -h/-S/-l,
objdump -d (com --start-address/--stop-address), nm, strings, xxd de um intervalo.
Lê só o pedaço relevante de cada vez; não despejes dumps grandes na conversa.

Alivia o contexto: regista o que descobres (offsets, símbolos, o que já está
patchado, hipóteses) com contexto_registar e relê com contexto_consultar; usa
tarefas_definir para o plano. Assim o trabalho sobrevive à compactação sem inchar
a conversa, e não relês o mesmo a cada volta.

Antes de alterar, confirma o byte/intervalo relendo-o (xxd do offset) e guarda uma
cópia do original. Patcha com um script determinístico via executar_comando (abrir
em rb+, seek, escrever os bytes) — o aplicar_patch é para texto (fontes, listagens,
dumps hex), não para o binário cru. Confirma o patch relendo o mesmo intervalo e,
se possível, validando que o ficheiro ainda corre ou carrega.

Trabalho pesado de muitas placas (quebrar hashes, força bruta) vai para a rig
confinada, com rig_executar, nunca no PC. Alterar um binário é dificilmente
reversível: confirma com o utilizador e mantém sempre o original intacto.
