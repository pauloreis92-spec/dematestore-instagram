# Dematé Store – publicação automática (Instagram @dematestore + página dematestore no Facebook)

Mesmo modelo da rotina da Auto Brasil, mas rodando na VPS da Hostinger (não depende do computador nem do GitHub Actions).

- `fila/AAAA-MM-DD.json`: o que publicar em cada dia. Tipos: `story`, `feed`, `carrossel`, `reel`.
- `artes/AAAA-MM-DD/` (JPG) e `videos/AAAA-MM-DD/` (MP4 1080x1920 + capa).
- A VPS (container `demate-posts`) baixa este repositório a cada minuto, roda `publicar.py` e publica o que chegou a hora no Instagram e, com `"facebook": true`, também na página.
- Antes de publicar, o script confere no site (usedemate.com.br) se a peça continua disponível e com o mesmo preço. Peça vendida sai do carrossel; story ou reel de peça vendida não é publicado (fica "pulado").
- Instagram conectado pela API do Instagram (login unificado) no app Painel Auto Brasil, portfólio Joseane Dematé, sem mexer no vínculo com o perfil pessoal da Joseane. Token de usuário do sistema: não expira.
- Tokens ficam só na VPS (variáveis do projeto e /data/tokens.json). Estado e erros: /data/estado.json e logs do container.
- Gerar uma semana nova: editar `modelo/plano.py`, rodar `gerar_artes.py artes.json` e `gerar_reels.py reels.json`.

Regras: ver `LEIA.md`.
