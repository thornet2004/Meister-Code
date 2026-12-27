# MeisterCode 0.7.77

Data: 27/12/2026. Leva da 0.7.76 à 0.7.77.

## Cibersegurança

- **Consulta local ao MITRE D3FEND** (`ciber_consultar`): 271 defesas, 917 técnicas de ataque ATT&CK e 943 fraquezas de código CWE vão dentro da app (265 KB), e funcionam sem internet. O modelo procura por palavras, em português ou inglês, ou por código, e recebe os códigos que existem e as defesas ligadas a cada ataque. Um código que não existe é dito como tal.
- **O especialista «Rever segurança» passa a «Cibersegurança»:** além do código, vê configurações, servidores e redes, dá a cada problema o código oficial e a correção concreta, e não repete palavras-passe que encontre. Continua a só ler.
- **Skill `ciberseguranca`:** a ordem de trabalho para a conversa principal. É virada para a defesa: as apps, os servidores e a rede de quem a usa.

## Corrigido

- **As skills da app nunca chegavam à app instalada.** A pasta `Skills` não ia no executável; só funcionavam a partir do código. Agora vão, e uma skill com o mesmo nome na pasta de dados da app continua a mandar.

## Limites

- O D3FEND diz **que tipo** de defesa existe, não prova que um problema existe nem como se corrige; isso continua a ser trabalho do modelo e pode falhar. Não substitui uma auditoria.
- Não liga fraquezas de código (CWE) a defesas, e só 369 dos 917 ataques têm defesas próprias; alguns herdam as da família.
- Não traz vulnerabilidades de produtos (CVE) nem lança varrimentos.
- Os dados são os da versão 1.6.0 (31/08/2026) e não se atualizam sozinhos.

## Testes

- `tests/test_cyber_tools.py` (11 novos). `python -m ruff check .` sem achados; suite Python: 697 testes, todos passam.
- **Com o `qwen3.8-coder390` verdadeiro** (27/12/2026), dois pedidos, duas corridas de cada modo, conferidos por regras que ele não via. Amostra pequena.

| Pedido | Sem a consulta | Com a consulta |
|---|---|---|
| Loja com 7 falhas plantadas e 4 armadilhas | 7 e 6 falhas; 410 e 276 s | 6 e 6 falhas; 215 e 250 s |
| Configurações de um servidor: defesas D3FEND para cada ataque | nenhum código D3FEND válido nas duas; 230 e 495 s | 23 e 20 ligações certas, 2 e 13 que o D3FEND não faz; 288 e 466 s |

- **No código não há ganho medido:** o modelo já encontrava as falhas, e nenhum dos modos deu falsos alarmes. A falha que escapou em três das quatro foi a mesma: uma página que mostra a fatura de outro cliente a quem tenha sessão.
- **Nos códigos de defesa há:** sem a consulta não deu nenhum válido; na corrida guardada inventou-os («DF001», «DF015»). Com ela, nenhum foi inventado.
- As 15 ligações a mais usam códigos verdadeiros. Algumas fazem sentido (autenticação multifator contra contas roubadas) e o D3FEND é que não as regista; outras não foram avaliadas uma a uma.
- A ordem da pesquisa por palavras foi afinada já com o ensaio a correr; a primeira corrida usou a anterior.
- A app instalada não foi aberta com esta versão.

## Licença dos dados

© 2026 The MITRE Corporation, reproduzido com a permissão da MITRE. Texto em `third-party-licenses/MITRE-D3FEND.md`.

## Setup

`dist/Meister-IA-IDE-0.7.77-Setup.exe`, construído a 27/12/2026. O pacote leva os dados e as cinco skills; a app instalada não foi aberta.

## SHA-256 do Setup

6b3abbf43242afb53d923c711b899c47c556ff60608ae9ea6b87e85cd51849c9
(Tamanho: 106 397 503 bytes.)
