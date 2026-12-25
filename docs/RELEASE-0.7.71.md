# Release 0.7.71 — texto para a página do GitHub

**Tag:** `v0.7.71` · **Título:** `MeisterCode 0.7.71` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.71-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

Os **subagentes** passam a ter especialistas de leitura e o agente principal aprende a **orquestrar**: parte uma tarefa grande em peças e entrega cada uma a quem a faz melhor.

## Instalar

Descarrega `Meister-IA-IDE-0.7.71-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
a1f9784e9878e638cef4d0a497b50ad6e0d031da2c2b95b4a9f14d4689d56331
```

(Tamanho: 106 054 781 bytes.)

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.71-Setup.exe`

## O que muda

- **Subagentes especializados.** Além de explorar, planear, rever e implementar, há agora três revisores focados num aspeto só, para apanharem mais do que uma revisão genérica: **segurança** (e engenharia inversa, com as ferramentas de binário), **desempenho** e **testes**. Cada um recebe só as ferramentas de leitura de que precisa e um objetivo próprio.
- **Orquestrador.** Numa tarefa grande ou de várias frentes, o agente principal parte-a em subtarefas, delega cada uma ao perfil que a faz melhor (até duas correm em paralelo) e no fim junta e reconcilia os resultados — se os revisores apontarem problemas, corrige-os antes de concluir.
- Cada perfil pode ter o seu **modelo** (em Tarefas / Skills → Modelos por perfil), e podes lançar um especialista à mão a partir dessa janela.

## A saber

- Os especialistas são de **leitura**: não alteram ficheiros. A implementação continua a ser do perfil Implementar, em área isolada e com revisão antes de aplicar. Os subagentes não delegam uns nos outros.
- O resto é o da 0.7.70.
