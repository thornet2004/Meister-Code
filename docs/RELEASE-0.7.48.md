# Release 0.7.48 — texto para a página do GitHub

**Tag:** `v0.7.48` · **Título:** `MeisterCode 0.7.48` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.48-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O painel Git passa a falar com os remotos: consultar, puxar e enviar.

## Instalar

Descarrega `Meister-IA-IDE-0.7.48-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
aa95029ac197ee473f0fc9bc0a1c232c34842f159f55a8692a90ef5ca3ae6236
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.48-Setup.exe`

## O que muda

- **Remotos no painel «Processos / Git».** Uma lista com os remotos do repositório e uma linha a dizer o que o ramo segue, quantos commits há por enviar e quantos por puxar.
- **Consultar remoto.** Vai buscar ao servidor o que há de novo, sem mexer nos teus ficheiros.
- **Puxar (pull).** Traz os commits do servidor para o teu ramo, só em linha recta.
- **Enviar (push).** Antes de enviar aparece sempre um cartão com o destino, o ramo e a lista dos commits que vão sair; só segue com o teu «sim». O primeiro envio de um ramo liga-o ao remoto escolhido.

## A saber

- A app nunca força um envio. Se o servidor tiver commits que não tens, o envio é recusado e a app diz para puxares primeiro.
- O puxar só avança em linha recta: se o teu ramo e o do servidor seguiram caminhos diferentes, a app recusa e explica, em vez de criar um merge ou conflitos sozinha. Isso resolve-se no terminal.
- Os números «por enviar» e «por puxar» são o que este PC sabe; «Consultar remoto» atualiza-os.
- As credenciais são as que o teu Git já tem configuradas. A app não pede nem guarda palavras-passe; se o servidor pedir uma e não houver nada guardado, a operação falha com a mensagem do Git. Endereços com utilizador ou token são mostrados sem essa parte.
- Só tu envias, pelo botão: o modelo não ganhou nenhuma ferramenta de push.
- Não cria nem altera remotos; isso continua a fazer-se com o Git.

O resto é o da 0.7.47 (ver `docs/RELEASE-0.7.47.md`).
