# Release 0.7.46 — texto para a página do GitHub

**Tag:** `v0.7.46` · **Título:** `MeisterCode 0.7.46` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.46-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O telemóvel avisa quando o pedido acaba.

## Instalar

Descarrega `Meister-IA-IDE-0.7.46-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
05f75633506d1f97948a3953a88c56f56530f67bed31fadf5da511e061e36c87
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.46-Setup.exe`

## O que muda

- **Aviso na página do acesso remoto.** Quando o pedido acaba, a página do telemóvel vibra, toca dois sons curtos e, se não estiver à frente, muda o título do separador («✔ Acabou», ou «✕ Falhou»).
- **Também quando a app pede uma aprovação.** Vibração e som mais insistentes e o título «❓ Pede aprovação», para não ficares à espera sem saber que o agente está parado à tua espera.
- **Sino no cabeçalho.** 🔔 liga e 🔕 desliga o aviso; a escolha fica lembrada nesse telemóvel.

## A saber

- É tudo dentro da página: nada passa por serviços de fora, e não são notificações do sistema (o browser só as permite em páginas HTTPS, e o acesso remoto é HTTP na tua rede).
- Só avisa com a página aberta. Com o ecrã desligado ou o browser fechado, o telemóvel suspende a página e o aviso só chega quando voltares a ela.
- O som só toca depois de teres tocado na página pelo menos uma vez (regra dos browsers), e respeita o volume e o modo silencioso do telemóvel. A vibração não existe no iPhone.

O resto é o da 0.7.45 (ver `docs/RELEASE-0.7.45.md`).
