// Worker do app do Suplemento.
//
// O site (pasta app/) continua servido como arquivos estáticos, sem passar por
// aqui. Este código só atende /api/substack/*: lê o Substack a partir da rede
// da Cloudflare e devolve o resultado ao robô do GitHub
// (formato/publicar_do_substack.py), porque o Substack recusa (HTTP 403) os
// pedidos feitos direto das máquinas do GitHub.
//
//   /api/substack/arquivo      últimos posts (API do arquivo, JSON)
//   /api/substack/feed         o RSS
//   /api/substack/post/<slug>  um post (JSON, com o corpo em body_html)
//
// Só lê, só do suplemento.substack.com, e guarda a resposta por 2 minutos.

const SUBSTACK = 'https://suplemento.substack.com';
const CACHE_SEGUNDOS = 120;

function destino(caminho) {
	if (caminho === '/api/substack/arquivo') return SUBSTACK + '/api/v1/archive?sort=new&limit=12';
	if (caminho === '/api/substack/feed') return SUBSTACK + '/feed';
	const m = caminho.match(/^\/api\/substack\/post\/([a-z0-9-]{1,200})$/);
	if (m) return SUBSTACK + '/api/v1/posts/' + m[1];
	return null;
}

async function substack(request, ctx) {
	if (request.method !== 'GET') return new Response('Só GET.', { status: 405 });
	const url = new URL(request.url);
	const alvo = destino(url.pathname);
	if (!alvo) return new Response('Não encontrado.', { status: 404 });

	const cache = caches.default;
	const chave = new Request(url.origin + url.pathname, { method: 'GET' });
	const guardada = await cache.match(chave);
	if (guardada) return guardada;

	let r;
	try {
		r = await fetch(alvo, {
			headers: {
				'User-Agent': 'Mozilla/5.0 (compatible; SuplementoApp/1.0; +https://osuplemento.com.br)',
				Accept: url.pathname.endsWith('/feed') ? 'application/rss+xml, application/xml' : 'application/json',
			},
			redirect: 'follow',
		});
	} catch (e) {
		return new Response('Falha ao ler o Substack: ' + e, { status: 502 });
	}
	const corpo = await r.arrayBuffer();
	const resposta = new Response(corpo, {
		status: r.status,
		headers: {
			'Content-Type': r.headers.get('Content-Type') || 'application/octet-stream',
			'Cache-Control': 'public, max-age=' + CACHE_SEGUNDOS,
			'X-Substack-Status': String(r.status),
		},
	});
	if (r.ok) ctx.waitUntil(cache.put(chave, resposta.clone()));
	return resposta;
}

export default {
	async fetch(request, env, ctx) {
		const { pathname } = new URL(request.url);
		if (pathname.startsWith('/api/substack/')) return substack(request, ctx);
		return env.ASSETS.fetch(request);
	},
};
