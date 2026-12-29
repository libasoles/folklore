#!/usr/bin/env python3
"""Crea la edición de lectura de «El mito del eterno retorno» de Mircea Eliade (Emecé, 2001; trad. Ricardo Anaya).

Fuente: libros originales/eliade-m-1949-el-mito-del-eterno-retorno.pdf (texto digital de 112 páginas, a una columna;
la numeración del PDF coincide con la impresa). Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar.

    python3 scripts/crear-eterno-retorno.py              # escribe textos/eliade-eterno-retorno/*.html y el catálogo
    python3 scripts/crear-eterno-retorno.py --resumen    # capítulos, bloques, palabras y notas
    python3 scripts/crear-eterno-retorno.py --volcar 21  # bloques extraídos de una página

Después, los audios de cada capítulo:
    python3 scripts/crear-eterno-retorno.py --ids
    uv run --no-project --with edge-tts scripts/generar-audios.py eliade-eterno-retorno

Quedan fuera: carátula, créditos, índice impreso (lo reemplaza el índice lateral) y la dedicatoria (p. 5).
Las notas (pp. 104-112, agrupadas por capítulo) van plegadas al final de cada capítulo y no se leen en voz alta.
"""
from __future__ import annotations

import collections
import html
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / 'libros originales' / 'eliade-m-1949-el-mito-del-eterno-retorno.pdf'
PDF_URL = '/libros%20originales/eliade-m-1949-el-mito-del-eterno-retorno.pdf'
LIBRO = 'eliade-eterno-retorno'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / LIBRO
TITULO_LIBRO = 'El mito del eterno retorno'
AUTORIA = 'Mircea Eliade'
EDICION = 'Traducción de Ricardo Anaya · Emecé, 2001'
SECCION = 'simbolos'

# (archivo, título, página inicial, página final)
CAPITULOS = [
    ('prologo', 'Prólogo a la edición francesa', 5, 6),
    ('capitulo-1', 'I. Arquetipos y repetición', 7, 33),
    ('capitulo-2', 'II. La regeneración del tiempo: «año», Año Nuevo, cosmogonía', 34, 57),
    ('capitulo-3', 'III. «Desdicha» e «historia»: «normalidad» del sufrimiento', 58, 87),
    ('capitulo-4', 'IV. El «terror a la historia»: la supervivencia del mito del «eterno retorno»', 88, 103),
]
PAGINAS_NOTAS = (104, 112)
# Títulos impresos en mayúsculas → título de lectura. None: título del capítulo (lo reemplaza el <h2>) o rótulo a omitir.
TITULOS = {
    'PRÓLOGO A LA EDICIÓN FRANCESA': None,
    'CAPÍTULO PRIMERO': None, 'ARQUETIPOS Y REPETICIÓN': None,
    'CAPÍTULO II': None, 'LA REGENERACIÓN DEL TIEMPO': None, '“AÑO”, AÑO NUEVO, COSMOGONÍA': None,
    'CAPÍTULO III': None, '“DESDICHA” E “HISTORIA”': None, '“NORMALIDAD” DEL SUFRIMIENTO': None,
    'CAPÍTULO IV': None, '‘EL TERROR A LA HISTORIA”': None, 'LA SUPERVIVENCIA DEL MITO DEL “ETERNO RETORNO”': None,
    'LA REGENERACIÓN DEL TIEMPO “AÑO”, AÑO NUEVO, COSMOGONÍA': None,
    '“DESDICHA” E “HISTORIA” “NORMALIDAD” DEL SUFRIMIENTO': None,
    '‘EL TERROR A LA HISTORIA” LA SUPERVIVENCIA DEL MITO DEL “ETERNO RETORNO”': None,
    'EL PROBLEMA': 'El problema',
    'ARQUETIPOS CELESTES DE LOS TERRITORIOS, DE LOS TEMPLOS Y DE LAS CIUDADES':
        'Arquetipos celestes de los territorios, de los templos y de las ciudades',
    'EL SIMBOLISMO DEL “CENTRO”': 'El simbolismo del «Centro»',
    'REPETICIÓN DE LA COSMOGONÍA': 'Repetición de la cosmogonía',
    'MODELOS DIVINOS DE LOS RITUALES': 'Modelos divinos de los rituales',
    'ARQUETIPOS DE LAS ACTIVIDADES PROFANAS': 'Arquetipos de las actividades profanas',
    'LOS MITOS Y LA HISTORIA': 'Los mitos y la historia',
    'LA PERIODICIDAD DE LA CREACIÓN': 'La periodicidad de la creación',
    'REGENERACIÓN CONTINUA DEL TIEMPO': 'Regeneración continua del tiempo',
    'LA HISTORIA CONSIDERADA COMO TEOFANIA': 'La historia considerada como teofanía',
    'LOS CICLOS CÓSMICOS Y LA HISTORIA': 'Los ciclos cósmicos y la historia',
    'DESTINO E HISTORIA': 'Destino e historia',
    'LAS DIFICULTADES DEL HISTORICISMO': 'Las dificultades del historicismo',
    'LIBERTAD E HISTORIA': 'Libertad e historia',
    'DESESPERACIÓN O FE': 'Desesperación o fe',
}
SANGRIA = 85              # primer renglón de párrafo: x0 ≈ 99 (el resto, 71)
FIRMA_X = 400


# ───────────────────────────── lectura del PDF ─────────────────────────────

def bbox() -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'bbox.html'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(PDF), str(cache)], check=True)
    return cache.read_text(encoding='utf-8')


def marca_pie(r: dict) -> bool:
    return len(r['palabras']) == 1 and r['palabras'][0]['h'] < 7 and set(r['palabras'][0]['t']) == {'*'}


def renglones_por_pagina() -> dict[int, list[dict]]:
    """Renglones de cada página sin cabecera (y < 50) ni folio (y > 780); palabras con su altura."""
    out = {}
    pal = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
    lin = re.compile(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', re.S)
    for n, pg in enumerate(re.split(r'<page ', bbox())[1:], 1):
        rs = []
        for x0, y0, x1, y1, cuerpo in lin.findall(pg):
            if not 50 < float(y0) < 780:
                continue
            ws = [{'h': float(d) - float(b), 't': html.unescape(w)} for a, b, c, d, w in pal.findall(cuerpo)]
            rs.append({'x0': float(x0), 'x1': float(x1), 'y0': float(y0), 'palabras': ws})
        # Un renglón partido en dos por el PDF (inicial suelta + resto, a la misma altura) se vuelve a unir.
        rs.sort(key=lambda r: (r['y0'], r['x0']))
        unidos: list[dict] = []
        for r in rs:
            if (unidos and abs(r['y0'] - unidos[-1]['y0']) < 3 and r['x0'] >= unidos[-1]['x0']
                    and not marca_pie(r) and not marca_pie(unidos[-1])):
                unidos[-1]['palabras'] = unidos[-1]['palabras'] + r['palabras']
                unidos[-1]['x1'] = max(unidos[-1]['x1'], r['x1'])
            else:
                unidos.append(r)
        out[n] = unidos
    return out


def texto_de(r: dict, con_llamadas=True) -> str:
    """Texto del renglón; las llamadas de nota (dígitos en cuerpo menor) van como «⁽n⁾» para marcarlas después."""
    partes = []
    for w in r['palabras']:
        if w['h'] < 14 and re.fullmatch(r'\d{1,3}|\*{1,2}', w['t']):
            if con_llamadas:
                partes.append(f'⁽{w["t"]}⁾')
            continue
        partes.append(w['t'])
    return ' '.join(partes)


VOCAB: collections.Counter = collections.Counter()
COMPUESTOS: set[str] = set()


def unir(a: str, b: str) -> str:
    """Une dos renglones. Un guion final se suprime salvo que el compuesto con guion exista en el libro."""
    a = a.rstrip()
    m = re.search(r'([\wÁÉÍÓÚÑÜáéíóúñü]+)-$', a)
    if m and b[:1].isalpha():
        sig = re.match(r'[\wÁÉÍÓÚÑÜáéíóúñü]+', b).group(0)
        comp = f'{m.group(1)}-{sig}'.lower()
        if comp in COMPUESTOS and VOCAB[(m.group(1) + sig).lower()] == 0:
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


# Iniciales separadas del resto de la palabra en el PDF.
INICIALES = [('N os permitimos', 'Nos permitimos'), ('F ue ', 'Fue '), ('C f. ', 'Cf. '), ('hie-rogamia', 'hierogamia')]


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for malo, bueno in INICIALES:
        t = t.replace(malo, bueno)
    t = re.sub(r'\s+([,.;:!?»”)\]])', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    t = re.sub(r'“\s+', '“', t)
    return t


def clave_titulo(t: str) -> str:
    return re.sub(r'\s+', ' ', t.replace('⁽', ' ').replace('⁾', ' ')).strip()


def es_titulo(r: dict) -> bool:
    t = texto_de(r, False)
    letras = re.sub(r'[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]', '', t)
    return len(letras) >= 4 and letras.isupper() and r['x0'] > 90


def notas_del_libro() -> list[dict]:
    """Notas de las pp. 104-112, agrupadas bajo «NOTAS AL CAPÍTULO …»; cada capítulo numera desde 1.

    Se unen los renglones de cada grupo y se parte por la secuencia 1, 2, 3… (a veces dos notas comparten renglón,
    o el número queda solo en el suyo)."""
    rs = renglones_por_pagina()
    orden = {'PRIMERO': 'capitulo-1', 'II': 'capitulo-2', 'III': 'capitulo-3', 'IV': 'capitulo-4'}
    grupos: dict[str, str] = {}
    cap = None
    for n in range(PAGINAS_NOTAS[0], PAGINAS_NOTAS[1] + 1):
        for r in rs[n]:
            t = ' '.join(w['t'] for w in r['palabras'])
            m = re.match(r'NOTAS AL CAPÍTULO (\w+)$', t)
            if m:
                cap = orden[m.group(1)]
                grupos[cap] = ''
            elif cap and t.strip() != 'NOTAS' and not re.fullmatch(r'\d{3}', t.strip()):   # folio suelto
                grupos[cap] = unir(grupos[cap], t) if grupos[cap] else t
    notas = []
    for cap, texto in grupos.items():
        pos, num = 0, 1
        marcas = []
        while True:
            m = re.compile(rf'(?:^|(?<=\s)){num}\.?\s+(?=\S)').search(texto, pos)
            if not m:
                break
            marcas.append((num, m.start(), m.end()))
            pos, num = m.end(), num + 1
        for i, (k, ini, fin) in enumerate(marcas):
            fin_txt = marcas[i + 1][1] if i + 1 < len(marcas) else len(texto)
            notas.append({'num': k, 'cap': cap, 'texto': limpiar(texto[fin:fin_txt])})
    return notas


def separar_notas_autor(rs: list[dict]) -> tuple[list[dict], list[str]]:
    """Las notas con asterisco del autor van al pie de la página, en cuerpo normal. Las delata la marca «*» en cuerpo
    mínimo (h < 7) junto a su primer renglón; cada nota empieza en un renglón sangrado."""
    marcas = [r for r in rs if marca_pie(r)]
    if not marcas:
        return rs, []
    limite = min(m['y0'] for m in marcas) - 8
    cuerpo = [r for r in rs if r['y0'] < limite]
    notas: list[str] = []
    for r in rs:
        if r['y0'] < limite or r in marcas:
            continue
        t = texto_de(r, False)
        if not notas or (r['x0'] > SANGRIA and len(notas[-1]) > 20):    # un renglón corto es una inicial suelta («C f.»)
            notas.append(t)
        else:
            notas[-1] = unir(notas[-1], t)
    return cuerpo, notas


def bloques_del_libro():
    rs = renglones_por_pagina()
    primera, ultima = CAPITULOS[0][2], CAPITULOS[-1][3]
    for n in range(primera, ultima + 1):
        for r in rs[n]:
            t = texto_de(r, False)
            for w in re.findall(r'[\wÁÉÍÓÚÑÜáéíóúñü]+(?:-[\wÁÉÍÓÚÑÜáéíóúñü]+)*(?!-?$)', t.rstrip('-')):
                if '-' in w:
                    COMPUESTOS.update('-'.join(p) for p in zip(w.lower().split('-'), w.lower().split('-')[1:]))
                VOCAB[w.lower()] += 1
    bloques: list[dict] = []
    autor: list[dict] = []
    abierto = None
    titulo_pend = None
    for n in range(primera, ultima + 1):
        prev_y = None
        cuerpo, notas_pie = separar_notas_autor(rs[n])
        autor += [{'pag': n, 'texto': limpiar(t)} for t in notas_pie]
        for r in cuerpo:
            if n == 5 and r['y0'] < 290:                 # dedicatoria
                continue
            t = texto_de(r)
            if re.fullmatch(r'\d{3}', t):               # «166» suelto en p. 93, ruido del PDF
                continue
            if es_titulo(r):
                if titulo_pend and prev_y is not None and r['y0'] - prev_y < 24:
                    titulo_pend['texto'] += ' ' + t        # título en dos renglones
                else:
                    titulo_pend = {'tipo': 'h3', 'texto': t, 'pag': n}
                    bloques.append(titulo_pend)
                abierto, prev_y = None, r['y0']
                continue
            titulo_pend = None
            firma = r['x0'] > FIRMA_X and len(t) < 12
            # Un renglón sangrado abre párrafo salvo que el anterior quede a medias (cita intercalada en la página).
            sangrado = r['x0'] > SANGRIA and (prev_y is None or re.search(r'[.:;!?»”)\]…"⁾]\s*$', abierto['texto'] if abierto else ''))
            nuevo = abierto is None or firma or abierto.get('firma') or sangrado
            if nuevo:
                abierto = {'tipo': 'p', 'texto': t, 'pag': n, 'firma': bool(firma)}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            prev_y = r['y0']
    for b in bloques:
        b['texto'] = limpiar(b['texto'])
        if b['tipo'] == 'h3':
            clave = clave_titulo(b['texto'])
            if clave not in TITULOS:
                raise SystemExit(f'Título no reconocido en p. {b["pag"]}: «{clave}» (agregarlo a TITULOS)')
            b['titulo'] = TITULOS[clave]
    bloques = [b for b in bloques if not (b['tipo'] == 'h3' and b['titulo'] is None)]
    return bloques, notas_del_libro(), autor


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def con_llamadas(t: str) -> str:
    """«⁽12⁾» → <sup>12</sup> (lector.js no los lee en voz alta)."""
    return re.sub(r'\s*⁽(\d+|\*+)⁾', r'<sup>\1</sup>', esc(t))


def slug_titulo(t: str) -> str:
    import unicodedata
    s = unicodedata.normalize('NFD', t.lower())
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def mapa_de_paginas() -> dict[str, str]:
    return {str(n): f'{c[0]}.html' for c in CAPITULOS for n in range(c[2], c[3] + 1)}


def indice_lateral(actual: str, bloques: list[dict]) -> str:
    items = []
    for c in CAPITULOS:
        marca = ' aria-current="page"' if c[0] == actual else ''
        subs = [b for b in bloques if b['tipo'] == 'h3' and c[2] <= b['pag'] <= c[3]]
        lis = ''.join(f'<li><a href="{c[0]}.html#{slug_titulo(b["titulo"])}">{esc(b["titulo"])} <small>{b["pag"]}</small></a></li>'
                      for b in subs)
        items.append(f'<li><a class="toc-heading" href="{c[0]}.html#p{c[2]}"{marca}>{esc(c[1])} <small>{c[2]}</small></a>'
                     + (f'<ul>{lis}</ul>' if lis else '') + '</li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, bloques: list[dict], notas: list[dict]) -> str:
    slug, titulo, p0, p1 = CAPITULOS[i]
    doc_id = f'{LIBRO}-{slug}'
    mios = [b for b in bloques if p0 <= b['pag'] <= p1]
    mis_notas = [x for x in notas if x['cap'] == slug]
    palabras = sum(len(re.sub(r'⁽(\d+|\*+)⁾', '', b.get('titulo') or b['texto']).split()) for b in mios)
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    for b in mios:
        if b['tipo'] == 'h3':
            por_pagina[b['pag']].append(f'<h3 id="{slug_titulo(b["titulo"])}">{esc(b["titulo"])}</h3>')
        else:
            clase = ' class="verso"' if b.get('verso') else ' class="firma"' if b.get('firma') else ''
            por_pagina[b['pag']].append(f'<p{clase}>{con_llamadas(b["texto"])}</p>')
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == p0 else ''
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={n}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    if mis_notas:
        lista = ''.join(f'<div class="nota"><b>{x["num"]}</b> {esc(x["texto"])}'
                        + (f' <small>(nota al pie, p. {x["pag"]})</small>' if x.get('pag') else '') + '</div>'
                        for x in mis_notas)
        secciones[-1] = secciones[-1][:-len('</section>')] + (
            f'<details class="notas-capitulo"><summary>Notas ({len(mis_notas)})</summary>{lista}</details></section>')
    anterior = CAPITULOS[i - 1] if i else None
    siguiente = CAPITULOS[i + 1] if i + 1 < len(CAPITULOS) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior[0]}.html"><span>← Anterior</span>{esc(anterior[1])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente[0]}.html"><span>Siguiente →</span>{esc(siguiente[1])}</a>'
    nota = ('Mircea Eliade, «El mito del eterno retorno» (1949), traducción de Ricardo Anaya, Emecé, 2001. '
            'Texto digital del PDF (versión digital de «Libera los Libros»), sin cotejar con el impreso: conserva '
            'sus erratas. Los números de página son los del PDF. Las notas, que el libro reúne al final, van plegadas '
            'al pie de cada capítulo y no se leen en voz alta.')
    mapa = json.dumps(mapa_de_paginas(), separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.nota small{opacity:.7}.toc [aria-current=page]{color:var(--ink);'
        'font-weight:650}#reading p.verso{margin:0 0 0 2.5em;font-style:italic}#reading p.firma{text-align:right;'
        'font-style:italic}#reading h3{scroll-margin-top:105px}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    primera, ultima = CAPITULOS[0][2], CAPITULOS[-1][3]
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, bloques)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{primera}" max="{ultima}" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {AUTORIA}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def catalogo():
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    if not any(s['id'] == SECCION for s in cat.get('sections', [])):
        secs = cat.setdefault('sections', [])
        secs.insert(1 if secs else 0, {'id': SECCION, 'title': 'Símbolos'})
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{CAPITULOS[0][0]}.html',
        'pdf': 'libros originales/eliade-m-1949-el-mito-del-eterno-retorno.pdf',
        'description': 'Arquetipos y repetición: cómo el hombre arcaico se rebela contra el tiempo histórico mediante '
                       'el mito, el rito y la regeneración periódica del tiempo, y qué queda de ello en el hombre '
                       'moderno ante el «terror a la historia». Eliade (1949), traducción de Ricardo Anaya (Emecé, 2001). '
                       'Edición dividida en 5 partes, con voz y notas plegadas. Texto digital del PDF.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c[0]}', 'title': c[1], 'file': f'textos/{LIBRO}/{c[0]}.html',
                      'pages': [c[2], c[3]]} for c in CAPITULOS],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    if '--ids' in sys.argv:
        for c in CAPITULOS:
            print(f'{LIBRO}-{c[0]}')
        return
    bloques, notas, autor = bloques_del_libro()
    for a in autor:      # notas con asterisco del autor, al pie de página: se suman a las del capítulo
        cap = next(c[0] for c in CAPITULOS if c[2] <= a['pag'] <= c[3])
        notas.append({'num': '*', 'cap': cap, 'texto': re.sub(r'^\*+\s*', '', a['texto']), 'pag': a['pag']})
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pag'] == n:
                print(f"[{b['tipo']}] {b.get('titulo') or b['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c in CAPITULOS:
            bs = [b for b in bloques if c[2] <= b['pag'] <= c[3]]
            ns = [x for x in notas if x['cap'] == c[0]]
            print(f"{c[0]:<14} pp.{c[2]}-{c[3]} {len(bs):>4} bloques {sum(len(b['texto'].split()) for b in bs):>6} pal. "
                  f"{len(ns)} notas")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(CAPITULOS):
        (SALIDA / f'{c[0]}.html').write_text(construir(i, bloques, notas), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo()
    print('escritos', len(CAPITULOS), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
