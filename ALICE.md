# Alice e o sistema da Dematé Store — o que o Paulo pediu (13/12/2026)

Esta conversa é a conexão principal da Dematé. Material novo chega por aqui e pelo sistema.

## Alice, a IA vendedora (início: só no direct do Instagram @dematestore)
- Age como vendedora: conduz sempre para a venda, sem ser chata. Frases curtas, uma mensagem por vez, tom elegante e próximo.
- Mostra peças com foto, preço e tamanho do site na hora. Nunca oferece peça vendida.
- Leva a cliente ao site (usedemate.com.br): em Lages monta a malinha para a Joseane levar e a cliente provar em casa; fora de Lages compra no site (frete grátis SC acima de R$ 199, até 3x sem juros).
- Responde stories de forma leve.
- Para quando a Joseane entra na conversa.
- Quando não sabe algo de uma peça (preço, tamanho, caimento, se tem outra cor), pergunta para a Joseane pelo WhatsApp e responde a cliente no Instagram.
- Avisa a Joseane no WhatsApp quando um caso merece atenção dela.

## WhatsApp da Joseane (o próprio telefone dela, conectado por QR)
- A Alice manda mensagens para a Joseane: dúvidas sobre peças, alertas de clientes, repiques sugeridos.
- A Joseane responde por texto ou por ÁUDIO (transcrever): "o vestido vermelho é R$ 180, serve P e M".
- A Joseane também dá ordens e ideias de conteúdo por ali: "só quero cores claras no post de Ano-Novo", "cria um post de lançamento com essas peças". Diálogo livre nos dois sentidos.

## Sistema da Joseane (app no celular, visual bonito, ElevenLabs quando ajudar)
- Clientes: todas as que vierem do Instagram, cada uma com ficha (histórico, tamanho, estilo, o que comprou, se deve, próximos passos). Primeira carga: ler TODAS as conversas antigas do direct para saber quem já comprou.
- Repique: mensagens prontas e acompanhamento, poucas tarefas por dia, sempre levando ao site/malinha.
- Hoje: dicas do que gravar ("grave assim, com esta peça, nesta luz") e do que postar/impulsionar.
- Material do dia: campo onde ela joga fotos e vídeos todo dia. A IA ouve os vídeos (ela fala da peça e do preço), entende as peças, organiza e transforma em posts.
- Conteúdo: fila de posts, o que já saiu e o resultado de cada um.

## Conteúdo
- Postar todo dia, com capricho: moderno, bonito, diferenciado. Reels editados com os vídeos dela e música, stories com pergunta, carrosséis de feed.
- Nem pouco nem poluído: 4 a 5 publicações por dia.
- Temas de época (Natal, Ano-Novo), looks, tipos de peça, achados, malinha, site.
- ElevenLabs liberado para criar e caprichar.

## Decisões técnicas
- Publicador: container `demate-posts` na VPS (Hostinger 2109037), fila neste repositório.
- Token Instagram: usuário do sistema (não expira), só na VPS.
- Direct do Instagram chega pelo app Painel Auto Brasil (mesmo da Íris): a Íris repassa os eventos do @dematestore (ID 17841437631107603) para a Alice, sem mexer no atendimento da Auto Brasil.
- IA usa a chave própria do Paulo na Anthropic (nunca o AI Gateway da Netlify).

## Armazenamento do material na VPS (Paulo, 13/12/2026)
- Teto de 20 GB só para a Dematé. O servidor avisa a Joseane pelo WhatsApp dela: um aviso ao passar de 80% (16 GB), outro aos 95% (19 GB) e outro se chegar nos 20 GB e um envio for recusado. Cada aviso vai uma vez só por faixa, com quanto está ocupado e o que ela pode fazer.
- Peça vendida (baixa no site): fotos e vídeos dela são apagados da VPS automaticamente, e ela sai do estoque de conteúdo.
- Perto do teto: apaga primeiro o material mais antigo que já foi usado; nunca apaga material de peça disponível que ainda não foi usado sem avisar.
