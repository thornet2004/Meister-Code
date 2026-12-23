---
name: trabalhar-com-binarios
description: Analisar e alterar binários (exe, dll, ELF, .so, firmware, .bin) na pasta do projeto, por intervalos e com o contexto aliviado.
---

Trabalha o binário como FICHEIRO na área de trabalho, nunca a partir de conteúdo
colado na conversa: um binário inteiro no contexto enche a janela, atropela-a e
abranda tudo. Se o ficheiro não estiver no workspace, pede ao utilizador a pasta
ou o caminho antes de começar.

Binários não são UTF-8: não uses ler_codigo, ler_ficheiro nem pesquisar_conteudo
neles. Segue esta ordem e lê só o pedaço relevante de cada vez:

1. **Identificar** — `binario_ver` com acao «info»: formato, arquitetura, se é
   .NET, secções com os offsets, SHA-256. Se disser «empacotado com UPX» ou as
   secções tiverem nomes estranhos, o código está comprimido: diz ao utilizador
   antes de continuar.
2. **Procurar pistas** — `binario_ver` «textos» com um filtro («texto») para as
   mensagens, nomes de menus, erros e endereços que o programa mostra; «procurar»
   para uma sequência de bytes ou um texto exato. Os textos levam-te à zona certa.
3. **Ver os bytes** — `binario_ver` «hex» no offset encontrado (até 1024 bytes).
4. **Perceber o código** — para descompilar ou desmontar usa a ferramenta REA
   (procura as operações com ferramentas_pesquisar: «decompile», «function»,
   «analyze», «address-to-file-offset», «inspect-pe-imports»). A REA usa o Ghidra
   e demora na primeira análise; pede UMA função de cada vez, nunca tudo.
   JavaScript/Electron e .NET têm operações próprias na REA e não precisam do Ghidra.
   Se a REA não estiver instalada, diz ao utilizador (Configurações → Ferramentas).

No Windows não existem readelf, objdump, strings nem xxd: usa as ferramentas acima
em vez de comandos.

Guarda o que descobres no caderno do binário, com `binario_anotar`: uma nota por
achado, com o offset e o nome que deste à função ou ao dado. O caderno fica no
projecto e aparece logo no «info» da próxima vez (acao «notas» mostra-o inteiro),
por isso o trabalho continua noutra conversa sem repetir a análise. As alterações
feitas com binario_alterar ficam lá registadas sozinhas. Para o plano do pedido
usa tarefas_definir.

**Alterar** — só depois de confirmares o intervalo com «hex». Usa `binario_alterar`
com o offset, os bytes novos e os bytes que lá estão agora («esperado»): troca no
sítio, com o mesmo tamanho, recusa se os bytes não baterem e guarda o original em
`<ficheiro>.orig` na primeira alteração. Para inserir ou apagar bytes, ou mudar
muitos sítios de uma vez, escreve um script determinístico e corre-o com
executar_comando, depois de guardares uma cópia. O aplicar_patch é para texto.
Confirma relendo o intervalo e, se possível, vendo que o programa ainda arranca
(processo_iniciar e ver_janela).

Um endereço da análise (RVA ou endereço virtual) não é o offset no ficheiro:
converte com a operação «address-to-file-offset» da REA ou pelas secções do «info»
(offset no ficheiro = endereço − RVA da secção + offset da secção).

Trabalho pesado de muitas placas (quebrar hashes, força bruta) vai para a rig
confinada, com rig_executar, nunca no PC. Alterar um binário é dificilmente
reversível: confirma com o utilizador e mantém sempre o original intacto. Não
retires proteções de licença nem de cópia de programas de terceiros.
