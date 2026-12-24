# Release 0.7.67 — texto para a página do GitHub

**Tag:** `v0.7.67` · **Título:** `MeisterCode 0.7.67` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.67-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O que um aprende na rig passa a servir a todos: a app partilha fichas curtas do que resultou e do que falhou.

## Instalar

Descarrega `Meister-IA-IDE-0.7.67-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
(preenche quando o Setup 0.7.67 for construído)
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.67-Setup.exe`

## O que muda

- **Relatórios partilhados na rig.** Quando um trabalho custa a sair ou precisa de uma correção tua, o modelo escreve uma ficha curta: o tipo de tarefa, o que não funcionou e o caminho que funcionou. A ficha fica na rig e é lembrada, a ti e aos outros, em pedidos parecidos.
- **O que sai do teu PC.** A ficha, e as palavras soltas do teu pedido para procurar as parecidas. Não saem a conversa, os ficheiros nem o teu nome. A app tira chaves, emails, pastas pessoais e endereços IP, mas um filtro não apanha tudo.
- **Podes ver e desligar.** Configurações → Agente → «Partilhar relatórios na rig» (vem ligado), com a lista do que a tua app enviou.

## A saber

- Só funciona com uma rig ligada através do porteiro, e com o porteiro atualizado. Sem isso, a app trabalha como antes.
- As fichas são escritas pelo modelo e podem estar erradas. Ele recebe-as como informação a confirmar, e o dono da rig pode apagá-las no `/admin`.

O resto é o da 0.7.66 (ver `docs/RELEASE-0.7.66.md`).
