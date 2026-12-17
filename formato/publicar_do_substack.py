# -*- coding: utf-8 -*-
"""Publica no app, sozinho, cada número que saiu no Substack.

Roda no GitHub Actions (.github/workflows/publicar-do-substack.yml), na `main`:

1. Lê os posts do Substack (API do arquivo; se falhar, o RSS) e pega os que
   têm título "Nº N · ...". O Substack recusa (HTTP 403) pedidos vindos das
   máquinas do GitHub, por isso a leitura passa primeiro pela ponte do próprio
   site (osuplemento.com.br/api/substack/..., worker/index.js), que lê o
   Substack a partir da rede da Cloudflare; só se ela falhar tenta direto.
2. Para cada número que ainda não está em app/edicoes/index.json, procura o
   ramo de rascunho `nN`, traz o JSON da edição para a `main`, grava o
   `url_substack`, acrescenta a entrada no index e roda o validador.
3. Confere o texto do post contra o JSON: frases do post que não estão no
   JSON (correções feitas na hora de publicar) vão para um aviso (issue no
   GitHub), para a redação acertar o JSON depois. A edição entra no site
   mesmo assim: o app desatualizado é pior que uma vírgula a acertar.

Sem o ramo `nN`, nada é publicado e o job falha com um aviso.
Uso local: python formato/publicar_do_substack.py [--sem-push]
"""
import json, os, re, subprocess, sys, html, urllib.request, urllib.error, tempfile
from pathlib import Path

SUBSTACK = 'https://suplemento.substack.com'
PONTE = os.environ.get('SUPLEMENTO_PONTE', 'https://osuplemento.com.br/api/substack')
RAIZ = Path(__file__).resolve().parent.parent
EDICOES = RAIZ / 'app' / 'edicoes'
INDEX = EDICOES / 'index.json'
UA = {'User-Agent': 'suplemento-app/1.0 (+https://osuplemento.com.br)'}


def baixar(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode('utf-8')


def git(*args, check=True):
    r = subprocess.run(['git', *args], cwd=RAIZ, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError('git ' + ' '.join(args) + '\n' + r.stderr)
    return r


def ler_substack(qual):
    """Texto de `qual` ('arquivo', 'feed' ou 'post/<slug>'): pela ponte, ou direto."""
    direto = {
        'arquivo': SUBSTACK + '/api/v1/archive?sort=new&limit=12',
        'feed': SUBSTACK + '/feed',
    }.get(qual) or SUBSTACK + '/api/v1/posts/' + qual.split('/', 1)[1]
    erros = []
    for url in (PONTE + '/' + qual, direto):
        try:
            return baixar(url)
        except urllib.error.HTTPError as e:
            detalhe = ''
            try:
                detalhe = ' [' + ', '.join(k + '=' + v for k, v in e.headers.items()
                                           if k.lower() in ('x-substack-status', 'retry-after', 'server', 'cf-ray')) + '] '
                detalhe += re.sub(r'\s+', ' ', e.read(600).decode('utf-8', 'replace'))[:300]
            except Exception:
                pass
            erros.append(url + ': ' + str(e) + detalhe)
        except Exception as e:
            erros.append(url + ': ' + str(e))
    raise RuntimeError('não consegui ler o Substack (' + qual + '):\n  ' + '\n  '.join(erros))


def posts_do_substack():
    """Lista [(numero, url, slug, titulo)] dos números publicados."""
    achados = []
    try:
        arq = json.loads(ler_substack('arquivo'))
        if isinstance(arq, dict):
            arq = arq.get('posts') or []
        for p in arq:
            if isinstance(p, dict) and p.get('slug'):
                achados.append((p.get('title', ''), p.get('canonical_url') or SUBSTACK + '/p/' + p['slug'], p['slug']))
        if not achados:
            raise ValueError('a API do arquivo veio sem posts')
    except Exception as e:
        print('aviso: API do arquivo falhou (' + str(e) + '); tentando o RSS')
        rss = ler_substack('feed')
        for item in re.findall(r'<item>(.*?)</item>', rss, re.S):
            t = re.search(r'<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>', item, re.S)
            l = re.search(r'<link>(.*?)</link>', item, re.S)
            if t and l:
                url = l.group(1).strip()
                achados.append((html.unescape(t.group(1).strip()), url, url.split('?')[0].rstrip('/').rsplit('/', 1)[-1]))
    out = []
    for titulo, url, slug in achados:
        m = re.match(r'\s*N[ºo°]\s*(\d+)', titulo)
        if m:
            out.append((int(m.group(1)), url.split('?')[0], slug, titulo))
    return out


def edicao_no_ramo(ramo, numero):
    """Caminho (no ramo) do JSON da edição de número `numero`, ou None."""
    r = git('ls-tree', '--name-only', 'FETCH_HEAD', 'app/edicoes/')
    for caminho in r.stdout.split():
        if not re.search(r'/\d{4}-\d\d-\d\d\.json$', caminho):
            continue
        try:
            d = json.loads(git('show', 'FETCH_HEAD:' + caminho).stdout)
        except ValueError:
            continue
        if d.get('numero') == numero:
            return caminho
    return None


def normaliza(txt):
    txt = re.sub(r'(?i)</?(p|h\d|li|blockquote|div|hr|br|ul|ol)\b[^>]*>', '\n', txt)
    txt = html.unescape(re.sub(r'<[^>]+>', '', txt))
    txt = txt.replace(' ', ' ')
    txt = re.sub(r'[“”"«»]', '"', txt)
    txt = re.sub(r'[‘’\']', "'", txt)
    txt = re.sub(r'→\s*link', ' ', txt)
    txt = re.sub(r'[ \t]+', ' ', txt)
    return re.sub(r' ?\n[\n ]*', '\n', txt).strip()


def frases(txt):
    partes = re.split(r'\n|(?<=[.!?:;])\s+|\s+—\s+', normaliza(txt))
    return [p.strip() for p in partes if len(p.strip()) >= 25]


def conferir(caminho_json, slug):
    """Frases do post que não aparecem no HTML gerado do JSON."""
    try:
        post = json.loads(ler_substack('post/' + slug))
        corpo = post.get('body_html') or ''
    except Exception as e:
        return None, 'não consegui ler o post para conferir (' + str(e) + ')'
    if not corpo:
        return None, 'o post veio sem corpo; conferência não feita'
    sys.path.insert(0, str(RAIZ / 'formato'))
    import substack_html
    with tempfile.NamedTemporaryFile('w+', suffix='.html', delete=False) as f:
        destino = f.name
    substack_html.main(str(caminho_json), destino)
    nosso = normaliza(Path(destino).read_text(encoding='utf-8')).replace('\n', ' ')
    faltam = [f for f in frases(corpo) if f not in nosso]
    return faltam, None


def abrir_aviso(titulo, corpo):
    token, repo = os.environ.get('GITHUB_TOKEN'), os.environ.get('GITHUB_REPOSITORY')
    print('\n== ' + titulo + ' ==\n' + corpo)
    resumo = os.environ.get('GITHUB_STEP_SUMMARY')
    if resumo:
        with open(resumo, 'a', encoding='utf-8') as f:
            f.write('## ' + titulo + '\n\n' + corpo + '\n')
    if not (token and repo):
        return
    req = urllib.request.Request(
        'https://api.github.com/repos/' + repo + '/issues',
        data=json.dumps({'title': titulo, 'body': corpo}).encode(),
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json'},
        method='POST')
    try:
        urllib.request.urlopen(req, timeout=30)
    except Exception as e:
        print('aviso: não consegui abrir a issue: ' + str(e))


def main():
    push = '--sem-push' not in sys.argv
    indice = json.loads(INDEX.read_text(encoding='utf-8'))
    publicados = {e['numero'] for e in indice['edicoes']}
    try:
        posts = posts_do_substack()
    except Exception as e:
        print('ERRO: ' + str(e))
        return 1
    pendentes = sorted(p for p in posts if p[0] not in publicados and p[0] >= 3)
    if not pendentes:
        print('Nada novo: o site já tem todos os números do Substack.')
        return 0
    falhou = False
    for numero, url, slug, titulo in pendentes:
        ramo = 'n' + str(numero)
        print('Nº ' + str(numero) + ' está no Substack (' + url + ') e não no site.')
        if git('fetch', '--depth=50', 'origin', ramo, check=False).returncode:
            abrir_aviso('Nº ' + str(numero) + ' saiu no Substack, mas não há rascunho para o site',
                        'O post ' + url + ' saiu, mas o ramo `' + ramo + '` não existe no repositório. '
                        'Peça ao Claude para montar o JSON da edição a partir do post publicado.')
            falhou = True
            continue
        caminho = edicao_no_ramo(ramo, numero)
        if not caminho:
            abrir_aviso('Nº ' + str(numero) + ': o ramo existe, mas sem a edição',
                        'O ramo `' + ramo + '` não tem nenhum JSON com "numero": ' + str(numero) + '.')
            falhou = True
            continue
        if git('merge', '--no-edit', '-m', 'Traz o rascunho do nº ' + str(numero), 'FETCH_HEAD', check=False).returncode:
            git('merge', '--abort', check=False)
            abrir_aviso('Nº ' + str(numero) + ': conflito ao trazer o rascunho',
                        'O ramo `' + ramo + '` não se junta à `main` sem conflito. Peça ao Claude para publicar à mão.')
            falhou = True
            continue
        arq = RAIZ / caminho
        d = json.loads(arq.read_text(encoding='utf-8'))
        d['url_substack'] = url
        arq.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        indice = json.loads(INDEX.read_text(encoding='utf-8'))
        indice['edicoes'] = [e for e in indice['edicoes'] if e['numero'] != numero]
        indice['edicoes'].append({'data': d['data'], 'numero': numero, 'titulo': d['titulo']})
        indice['edicoes'].sort(key=lambda e: e['data'], reverse=True)
        INDEX.write_text(json.dumps(indice, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        val = subprocess.run([sys.executable, str(RAIZ / 'formato' / 'validar.py'), str(arq)], capture_output=True, text=True)
        print(val.stdout[-1500:])
        if val.returncode:
            git('reset', '--hard', 'HEAD~1', check=False)
            abrir_aviso('Nº ' + str(numero) + ': a edição não passou no validador',
                        'Nada foi publicado. Saída do validador:\n\n```\n' + val.stdout[-3000:] + '\n```')
            falhou = True
            continue
        git('add', 'app/edicoes')
        git('commit', '-m', 'Publica o nº ' + str(numero) + ' (' + d['data'] + '), automático a partir do Substack\n\n' + url)
        faltam, erro = conferir(arq, slug)
        if erro:
            abrir_aviso('Nº ' + str(numero) + ': conferência com o post não feita', erro)
        elif faltam:
            abrir_aviso('Nº ' + str(numero) + ': o post tem correções que não estão no app',
                        'A edição já está no site, mas estas frases do post não aparecem iguais no JSON '
                        '(provavelmente correções feitas na hora de publicar). Peça ao Claude para acertar o JSON.\n\n'
                        + '\n'.join('- ' + f for f in faltam[:60]))
        else:
            print('Conferência: o post e o JSON batem.')
    if push:
        git('push', 'origin', 'HEAD:main')
    return 1 if falhou else 0


if __name__ == '__main__':
    sys.exit(main())
