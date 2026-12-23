# Release 0.7.43 — texto para a página do GitHub

**Tag:** `v0.7.43` · **Título:** `MeisterCode 0.7.43` · **Ficheiro a anexar:** `dist\Meister-IA-IDE-0.7.43-Setup.exe`

O texto abaixo cola-se na descrição da release.

---

O modelo fica menos tempo preso em repetições: a app reconhece mais tipos de loop e o aviso sobe de tom.

## Instalar

Descarrega `Meister-IA-IDE-0.7.43-Setup.exe` e corre-o por cima da versão que tens (Windows 10 ou 11, 64 bits). O instalador não está assinado, por isso o Windows pode mostrar o aviso do SmartScreen.

**SHA-256 do instalador**

```
b219c75bb0dc882a71f5d61e0c20ceaea63488260543a76a4caea1e4c89160cc
```

Para conferir, no PowerShell: `Get-FileHash .\Meister-IA-IDE-0.7.43-Setup.exe`

## O que muda

Até aqui a app só via repetição quando a chamada era exatamente igual e o resultado exatamente igual. Agora reconhece também:

- **A mesma chamada com um resultado que só muda na hora ou na duração** (o mesmo teste a falhar da mesma maneira, com «1,20 s» numa vez e «0,98 s» na outra), e com espaços a mais ou a menos nos argumentos.
- **A mesma ferramenta a falhar quatro vezes seguidas com o mesmo erro**, mesmo que o modelo vá mudando os argumentos.
- **Um ciclo de duas a quatro chamadas repetido três vezes** (escrever o mesmo ficheiro → correr → falhar → escrever o mesmo ficheiro…).
- **Texto em repetição dentro da resposta:** quando o modelo fica a escrever o mesmo bloco sem parar, a app corta a resposta enquanto ela chega, guarda uma só cópia e manda-o continuar sem repetir.

O aviso sobe de tom, e o pedido continua sempre:

1. **1.º aviso:** como antes, um aviso junto ao resultado.
2. **2.º aviso:** a app pede ao modelo um ponto de situação por escrito — o que já tentou, porque não resultou e o que vai fazer de diferente.
3. **3.º aviso em diante:** a ferramenta que ele estava a repetir fica suspensa durante três rondas, para o obrigar a outro caminho.

Com o modelo de ajuda em «toma conta», o pedido continua a passar para ele ao segundo aviso, como antes. Quando houve repetições, na revisão final o modelo é convidado a guardar uma lição sobre o que o prendeu.

## A saber

- O pedido nunca pára por repetir chamadas. Só o texto em repetição o acaba, e só à terceira vez no mesmo pedido, com a explicação escrita.
- Ao fim de 25 chamadas sem repetições os avisos voltam ao princípio.
- As ferramentas de espera (resultado de um processo ou de um subagente) e a lista de tarefas nunca são suspensas.
- O ponto de situação é um pedido: o modelo pode ignorá-lo. A suspensão não.
- Nos subagentes valem a deteção nova e a suspensão; o corte do texto repetido e o ponto de situação só existem na conversa principal.

O resto é o da 0.7.42 (ver `docs/RELEASE-0.7.42.md`).
