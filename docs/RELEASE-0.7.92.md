# MeisterCode 0.7.92

Data: 30/12/2026. Leva da 0.7.91 à 0.7.92.

## O modelo sabe que dia é hoje

O modelo não tem relógio, e a app não lhe dizia a data: quando o assunto era «hoje», «esta semana» ou a idade de um ficheiro, ele inventava. O pedido passa a levar o dia por extenso («quarta-feira, 30 de dezembro de 2026»). Vai só a data, sem horas, para o pedido não mudar a cada minuto.

## Conversas longas: o servidor deixa de reler tudo a cada pergunta

Um servidor local (llama.cpp, a rig) aproveita o que já processou quando o pedido novo começa pelo pedido anterior. Isso falhava em dois casos, e em cada um o servidor relia o histórico em todas as perguntas:

- **Depois das 40 mensagens**, a janela do histórico avançava uma mensagem por pergunta e o resumo do início mudava sempre. Passa a avançar em blocos de 10 mensagens (vão entre 40 e 49 na íntegra).
- **Com o agente ligado**, só as 10 últimas mensagens levavam os passos das ferramentas, contadas a partir do fim: a cada pergunta uma mensagem já enviada perdia os passos. A fronteira passa a contar-se em blocos de 10 (vão os passos das últimas 10 a 19).

Num ensaio de 40 perguntas seguidas com o agente ligado, o pedido novo começava pelo anterior em 5 de 39 com o código antigo; agora em pelo menos 28. Foi medido pelo conteúdo dos pedidos montados pela app; o tempo ganho na rig não foi medido. A conversa por voz já tinha esta correção desde a 0.7.90.

As imagens antigas continuam a ser trocadas por uma nota de texto quando saem das 6 mensagens mais recentes; numa conversa com imagens isso ainda obriga a reler uma vez por imagem.

## A frase falsa já não chega ao ecrã nem à voz

Desde a 0.7.91, uma resposta que diz «está feito» ou «encontrei» sem nenhuma ferramenta executada com sucesso é descartada. Mas o texto já tinha aparecido no ecrã e, em voz, já tinha sido dito.

Enquanto num pedido ainda não correu nenhuma ferramenta com sucesso, o texto passa a seguir frase a frase; à primeira frase que afirme trabalho feito, o resto dessa resposta fica retido até se saber se é descartada. Se for, não se mostra nem se diz. Se não for, é entregue inteira. O que vem antes da afirmação («Claro!») passa normalmente.

Com o agente ligado e antes da primeira ferramenta, o texto aparece por frases em vez de palavra a palavra.

## Setup

`Meister-IA-IDE-0.7.92-Setup.exe`, 106 787 641 bytes, SHA-256 `a19ae0ccf55e781d24e4720ee0e8da7dc5cecd701399e365c1870a1636724b3f`.
