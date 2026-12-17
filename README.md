# Suplemento

O *Suplemento* é uma curadoria semanal dos melhores textos publicados na web sobre literatura, artes, ciências humanas e ideias, apresentados em português. Herdeiro dos suplementos literários da imprensa brasileira, ele seleciona, traduz uma citação e resume cada texto, e leva o leitor direto ao original. Este repositório guarda o formato das edições, as edições publicadas e o código do app.

A edição sai toda quarta em [suplemento.substack.com](https://suplemento.substack.com).

## Estrutura

| Pasta | O que tem |
|---|---|
| `formato/` | O formato de cada edição: esquema JSON, validador e documentação ([README](formato/README.md)). |
| `app/` | O app (PWA), publicado pela Cloudflare a cada commit na `main`: `index.html`, `app.js`, `style.css`, `sw.js` (leitura offline), `manifest.webmanifest`, ícones e a fonte Newsreader (licença OFL), servida pelo próprio site. |
| `app/edicoes/` | As edições publicadas, uma por arquivo (`AAAA-MM-DD.json`, data da quarta), e `index.json` com a lista. O app abre a mais recente. |
| `app/exemplo/` | O nº 2, só como referência. Abre em `?exemplo` (https://suplemento-app.mbconde.workers.dev/?exemplo). |

## Publicar uma edição

1. Salvar a edição em `app/edicoes/AAAA-MM-DD.json` e acrescentar a entrada em `app/edicoes/index.json`: `{"data": "AAAA-MM-DD", "numero": N, "titulo": "..."}`. As edições anteriores continuam no ar, na tela "Edições anteriores".
2. Validar: `python formato/validar.py app/edicoes/AAAA-MM-DD.json` (requer `pip install jsonschema`).
3. Fazer o commit só se não houver erros. Avisos não bloqueiam. A Cloudflare publica em seguida.

## Publicação automática a partir do Substack

O robô `.github/workflows/publicar-do-substack.yml` (script `formato/publicar_do_substack.py`) olha o Substack às quartas, das 6h às 14h de Brasília, a cada 20 minutos, e uma vez por dia nos outros dias. O Substack recusa (HTTP 403) pedidos vindos das máquinas do GitHub, por isso o robô lê o Substack pela ponte do próprio site, `https://osuplemento.com.br/api/substack/` (`worker/index.js`, que só atende esse caminho e só lê o Substack); se a ponte falhar, tenta direto. Como o Substack também limita a Cloudflare (HTTP 429), quando nada responde o robô publica **pelo horário**: um ramo `nN` cuja edição já traz o `url_substack` (o post está agendado) entra no site a partir das 8h de Brasília do dia da edição. Por isso, ao agendar o post no Substack, grave o `url_substack` no JSON do ramo `nN`, como já se faz. Quando acha um post "Nº N · ..." que ainda não está no site, traz o rascunho do ramo `nN` para a `main`, grava o `url_substack`, acrescenta a entrada no `index.json` e roda o validador; o commit faz a Cloudflare publicar. Depois confere o texto do post contra o JSON e, se a editora corrigiu algo na hora de publicar, abre uma issue com as frases que mudaram, para o JSON ser acertado. Sem o ramo `nN`, ou se o validador recusar, nada é publicado e uma issue avisa. Para rodar na hora: aba Actions → "Publicar do Substack" → Run workflow.

## Publicação

A Cloudflare (Workers Static Assets) publica a pasta `app/` a cada commit na `main`, conforme `wrangler.jsonc`, junto com o pequeno Worker `worker/index.js`, que só responde em `/api/substack/*` (a ponte do robô). O resto do repositório não vai para o site. Endereço: https://suplemento-app.mbconde.workers.dev/

## Princípios do app

- Uma edição por semana, sem feed ao vivo. A cada dia, a abertura mostra cinco destaques diferentes da edição, e a edição completa fica a um toque.
- No máximo uma notificação por dia, só se o leitor quiser (ainda não implementada).
- Sem anúncios, sem rastreadores de terceiros, sem rolagem infinita.
- Leitura offline: a edição é baixada inteira.

## Direitos

Resumos, abertura e seleção são da Redação Suplemento. As citações são trechos curtos dos textos recomendados, com indicação de autor e origem, para fins de crítica e divulgação (Lei 9.610/98, art. 46, III). Os textos originais pertencem aos seus autores e veículos.

## Endereços

Cada edição e cada verbete têm endereço fixo, que continua valendo depois que a semana passa:

- `#/n/AAAA-MM-DD`: a edição de uma data;
- `#/n/AAAA-MM-DD/v/<id>`: um verbete (é o link que o botão Compartilhar manda);
- `#/`, `#/edicao`, `#/v/<id>`: a edição mais recente;
- `#/arquivo`, `#/guardados`, `#/sobre`.

A ficha de compartilhamento (título, descrição e `icons/compartilhar.png`, 1200×630) é a mesma para todos os links. Ficha própria por verbete exigiria um Worker que monte as etiquetas no servidor; fica para depois.

## Modos de leitura

Três modos, escolhidos no seletor do topo, e o app lembra a escolha: **Azulejo** (claro padrão: branco, cobalto e tangerina), **Papel** (o claro de jornal) e **Noite** (azul meia-noite). Com o celular em modo escuro e nenhuma escolha feita, o app abre na Noite.

As listas (Hoje e Edição) trazem citação e resumo de cada texto; a tela do verbete acrescenta a ficha, o "Na mesma semana" e o botão para o original.

## Tipografia

Textos (citações, resumos, abertura) na **Newsreader**; nome do app em Newsreader; títulos de tela, rótulos, navegação e metadados na **Archivo** (Omnibus-Type). As duas são servidas pelo próprio app (`app/fonts/`, licença OFL).

## Hoje

Uma faixa com os sete dias da edição (quarta a terça) fica sob o cabeçalho: o dia de hoje vem marcado, e tocar em outro mostra as cinco daquele dia (`#/dia/AAAA-MM-DD`). O texto do Repare aparece em destaque nas listas.
