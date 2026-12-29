#!/usr/bin/env python3
"""Crea la edición de lectura de «Lo sagrado y lo profano» de Mircea Eliade (Guadarrama / Punto Omega, 1981).

Fuente: libros originales/eliade-m-1957-lo-sagrado-y-lo-profano.pdf (texto digital de 130 páginas, a una columna,
sin folios impresos: la numeración es la del PDF, que coincide con su índice). Necesita `pdftotext` (poppler) y sólo
usa la biblioteca estándar de Python.

    python3 scripts/crear-eliade.py              # escribe textos/eliade-sagrado-profano/*.html y la entrada del catálogo
    python3 scripts/crear-eliade.py --resumen    # sólo muestra capítulos, párrafos y notas
    python3 scripts/crear-eliade.py --volcar 21  # bloques extraídos de una página del PDF

Después, generar los audios de cada capítulo:
    python3 scripts/crear-eliade.py --ids
    uv run --no-project --with edge-tts scripts/generar-audios.py eliade-sagrado-profano

Quedan fuera: carátula, índice impreso (lo reemplaza el índice lateral) y la dedicatoria de la versión digital (p. 5).
Las notas al pie van plegadas al final de cada capítulo y no se leen en voz alta.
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
PDF = RAIZ / 'libros originales' / 'eliade-m-1957-lo-sagrado-y-lo-profano.pdf'
PDF_URL = '/libros%20originales/eliade-m-1957-lo-sagrado-y-lo-profano.pdf'
LIBRO = 'eliade-sagrado-profano'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'eliade'
TITULO_LIBRO = 'Lo sagrado y lo profano'
AUTORIA = 'Mircea Eliade'
EDICION = 'Traducción de Luis Gil · Guadarrama / Punto Omega, 4.ª ed., 1981'
SECCION = 'simbolos'

# (archivo, título, página inicial, página final)
CAPITULOS = [
    ('prologo', 'Prólogo a la edición francesa', 6, 8),
    ('introduccion', 'Introducción', 9, 14),
    ('capitulo-1', 'I. El espacio sagrado y la sacralización del mundo', 15, 42),
    ('capitulo-2', 'II. El tiempo sagrado y los mitos', 43, 70),
    ('capitulo-3', 'III. La sacralidad de la naturaleza y la religión cósmica', 71, 98),
    ('capitulo-4', 'IV. Existencia humana y vida santificada', 99, 130),
]
# Títulos impresos en mayúsculas → título de lectura. None: el título del capítulo (lo reemplaza el <h2>).
TITULOS = {
    'PROLOGO A LA EDICIÓN FRANCESA': None,
    'INTRODUCCIÓN': None,
    'CAPITULO I - EL ESPACIO SAGRADO Y LA SACRALIZACION DEL MUNDO': None,
    'CAPITULO II - EL TIEMPO SAGRADO Y LOS MITOS': None,
    'CAPITULO III - LA SACRALIDAD DE LA NATURALEZA Y LA RELIGIÓN CÓSMICA': None,
    'CAPITULO IV - EXISTENCIA HUMANA Y VIDA SANTIFICADA': None,
    'CUANDO SE MANIFIESTA LO SAGRADO': 'Cuando se manifiesta lo sagrado',
    'DOS MODOS DE SER EN EL MUNDO': 'Dos modos de ser en el Mundo',
    'LO SAGRADO Y LA HISTORIA': 'Lo sagrado y la historia',
    'HOMOGENEIDAD ESPACIAL E HIEROFANIA': 'Homogeneidad espacial e hierofanía',
    'TEOFANIA Y SIGNOS': 'Teofanía y signos',
    'CAOS Y COSMOS': 'Caos y Cosmos',
    'CONSAGRACIÓN DE UN LUGAR: REPETICIÓN DE LA COSMOGONÍA': 'Consagración de un lugar: repetición de la cosmogonía',
    'EL «CENTRO DEL MUNDO»': 'El «Centro del Mundo»',
    '«NUESTRO MUNDO» SE SITÚA SIEMPRE EN EL CENTRO': '«Nuestro mundo» se sitúa siempre en el Centro',
    'CIUDAD-COSMOS': 'Ciudad-Cosmos',
    'ASUMIR LA CREACIÓN DEL MUNDO': 'Asumir la creación del Mundo',
    'COSMOGONÍA Y SACRIFICIO DE CONSTRUCCIÓN': 'Cosmogonía y sacrificio de construcción',
    'TEMPLO, BASÍLICA, CATEDRAL': 'Templo, basílica, catedral',
    'ALGUNAS CONCLUSIONES': 'Algunas conclusiones',
    'DURACIÓN PROFANA Y TIEMPO SAGRADO': 'Duración profana y tiempo sagrado',
    'TEMPLUM-TEMPUS': 'Templum-tempus',
    'REPETICIÓN ANUAL DE LA COSMOGONÍA': 'Repetición anual de la cosmogonía',
    'REGENERACIÓN POR RETORNO AL TIEMPO ORIGINAL': 'Regeneración por retorno al tiempo original',
    'EL TIEMPO «FESTIVO» Y LA ESTRUCTURA DE LAS FIESTAS': 'El tiempo «festivo» y la estructura de las fiestas',
    'EL PERIÓDICO HACERSE CONTEMPORÁNEO DE LOS DIOSES': 'El periódico hacerse contemporáneo de los dioses',
    'MITO = MODELO EJEMPLAR': 'Mito = modelo ejemplar',
    'REACTUALIZAR LOS MITOS': 'Reactualizar los mitos',
    'HISTORIA SAGRADA, HISTORIA, HISTORICISMO': 'Historia sagrada, historia, historicismo',
    'LO SAGRADO CELESTE Y LOS DIOSES URANIOS': 'Lo sagrado celeste y los dioses uranios',
    'EL DIOS LEJANO': 'El dios lejano',
    'LA EXPERIENCIA RELIGIOSA DE LA VIDA': 'La experiencia religiosa de la vida',
    'PERENNIDAD DE LOS SÍMBOLOS CELESTES': 'Perennidad de los símbolos celestes',
    'ESTRUCTURA DEL SIMBOLISMO ACUÁTICO': 'Estructura del simbolismo acuático',
    'HISTORIA EJEMPLAR DEL BAUTISMO': 'Historia ejemplar del bautismo',
    'UNIVERSALIDAD DE LOS SÍMBOLOS': 'Universalidad de los símbolos',
    '«TÉRRA MATER»': '«Terra Mater»',
    '«HUMI POSITIO» («LA ACCIÓN DE DEPOSITAR AL NIÑO EN EL SUELO»)':
        '«Humi positio» («la acción de depositar al niño en el suelo»)',
    'LA MUJER, LA TIERRA Y LA FECUNDIDAD': 'La mujer, la Tierra y la fecundidad',
    'SIMBOLISMO DEL ÁRBOL CÓSMICO Y CULTOS DE LA VEGETACIÓN': 'Simbolismo del Árbol cósmico y cultos de la vegetación',
    'DESACRALIZACION DE LA NATURALEZA': 'Desacralización de la Naturaleza',
    'OTRAS HIEROFANIAS CÓSMICAS': 'Otras hierofanías cósmicas',
    'EXISTENCIA «ABIERTA» AL MUNDO': 'Existencia «abierta» al Mundo',
    'SANTIFICACIÓN DE LA VIDA': 'Santificación de la vida',
    'CUERPO-CASA-COSMOS': 'Cuerpo-casa-cosmos',
    'EL PASO POR LA PUERTA ESTRECHA': 'El paso por la puerta estrecha',
    'RITOS DE TRANSITO': 'Ritos de tránsito',
    'FENOMENOLOGÍA DE LA INICIACIÓN': 'Fenomenología de la iniciación',
    'COFRADÍAS DE HOMBRES Y SOCIEDADES SECRETAS DE MUJERES': 'Cofradías de hombres y sociedades secretas de mujeres',
    'MUERTE E INICIACIÓN': 'Muerte e iniciación',
    'EL «SEGUNDO NACIMIENTO» Y EL ALUMBRAMIENTO ESPIRITUAL': 'El «segundo nacimiento» y el alumbramiento espiritual',
    'LO SACRO Y LO PROFANO EN EL MUNDO MODERNO': 'Lo sacro y lo profano en el mundo moderno',
}
MARGEN_DERECHO = 500      # una línea que termina antes no llega al margen: cierra párrafo
SANGRIA_VERSO = 100       # líneas sangradas (versos citados): una por bloque
SALTO_DE_PARRAFO = 25     # interlineado normal 17,4; entre párrafos, 34,8


# ───────────────────────────── lectura del PDF ─────────────────────────────

def bbox() -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'bbox.html'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(PDF), str(cache)], check=True)
    return cache.read_text(encoding='utf-8')


def palabras_por_pagina() -> dict[int, list[dict]]:
    out = {}
    patron = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
    for n, pg in enumerate(re.split(r'<page ', bbox())[1:], 1):
        out[n] = [{'x0': float(a), 'y0': float(b), 'x1': float(c), 'h': float(d) - float(b), 't': html.unescape(w)}
                  for a, b, c, d, w in patron.findall(pg)]
    return out


def renglones(ws: list[dict]) -> list[dict]:
    """Agrupa palabras en renglones por altura (las llamadas de nota, más chicas, quedan en su renglón)."""
    ws = sorted(ws, key=lambda w: (w['y0'], w['x0']))
    out: list[list[dict]] = []
    for w in ws:
        base = [r for r in out if abs(r[0]['y0'] - w['y0']) < 4 or (w['h'] < 12 and -1 < w['y0'] - r[0]['y0'] < 6)]
        if base:
            base[-1].append(w)
        else:
            out.append([w])
    res = []
    for r in out:
        r.sort(key=lambda w: w['x0'])
        normales = [w for w in r if w['h'] >= 12] or r
        res.append({'y0': normales[0]['y0'], 'x0': r[0]['x0'], 'x1': r[-1]['x1'], 'palabras': r})
    return sorted(res, key=lambda r: r['y0'])


def texto_de(r: dict, con_llamadas=True) -> str:
    """Texto del renglón; las llamadas de nota (dígitos en cuerpo menor) van como «⁽n⁾» para marcarlas después."""
    partes = []
    for w in r['palabras']:
        if w['h'] < 12 and re.fullmatch(r'\d{1,3}', w['t']):
            if con_llamadas:
                partes.append(f'⁽{w["t"]}⁾')
            continue
        partes.append(w['t'])
    return ' '.join(partes)


# ───────────────────────────── páginas ─────────────────────────────

def pagina(n: int, ws: list[dict]) -> tuple[list[dict], list[dict], str]:
    """Separa cuerpo y notas al pie. Devuelve (renglones del cuerpo, notas [{num, texto}], continuación de nota)."""
    marcas = [w for w in ws if w['h'] < 7 and re.fullmatch(r'\d{1,3}', w['t'])]
    limite = min((m['y0'] for m in marcas), default=1e9) - 8
    cuerpo = renglones([w for w in ws if w['y0'] < limite])
    sigue = ''
    if not marcas and len(cuerpo) > 1 and cuerpo[-1]['y0'] > 730 and cuerpo[-1]['y0'] - cuerpo[-2]['y0'] > 40:
        sigue = texto_de(cuerpo.pop(), con_llamadas=False)   # nota que continúa de la página anterior (p. 64)
    pie = renglones([w for w in ws if w['y0'] >= limite and not (w['h'] < 7 and w in marcas)])
    notas = []
    marcas.sort(key=lambda m: m['y0'])
    for m in marcas:
        notas.append({'num': int(m['t']), 'y': m['y0'] - 6, 'lineas': []})
    for r in pie:
        dueñas = [x for x in notas if x['y'] <= r['y0']]
        if not dueñas:
            dueñas = notas[:1]
        dueñas[-1]['lineas'].append(texto_de(r, con_llamadas=False))
    for x in notas:
        t = ' '.join(x['lineas'])
        t = re.sub(r'^\s*\d{1,3}\s+', '', t)               # número tipeado (a veces no coincide con la llamada)
        x['texto'] = limpiar(desguionar_lineas(x['lineas'], t))
    return cuerpo, [{'num': x['num'], 'texto': x['texto'], 'pag': n} for x in notas], sigue


def desguionar_lineas(lineas, unido):
    t = ''
    for l in lineas:
        t = unir(t, l) if t else l
    return re.sub(r'^\s*\d{1,3}\s+', '', t)


VOCAB: collections.Counter = collections.Counter()
COMPUESTOS: set[str] = set()


def unir(a: str, b: str) -> str:
    """Une dos renglones. Un guion final se suprime salvo que el compuesto con guion exista en el libro."""
    a = a.rstrip()
    m = re.search(r'([\wÁÉÍÓÚÑÜáéíóúñü]+)-$', a)
    if m and b[:1].isalpha():
        sig = re.match(r'[\wÁÉÍÓÚÑÜáéíóúñü]+', b).group(0)
        comp = f'{m.group(1)}-{sig}'.lower()
        if m.group(1).lower() == 'judeo' or (comp in COMPUESTOS and VOCAB[(m.group(1) + sig).lower()] == 0):
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s+([,.;:!?»”)\]])', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    return t


def titulo_de(r: dict) -> bool:
    t = texto_de(r, False)
    letras = re.sub(r'[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]', '', t)
    return len(letras) >= 4 and letras.isupper() and r['x0'] > 56 and n_palabras(t) >= 1


def n_palabras(t):
    return len(t.split())


def bloques_del_libro():
    ws = palabras_por_pagina()
    primera, ultima = CAPITULOS[0][2], CAPITULOS[-1][3]
    paginas = {n: pagina(n, ws[n]) for n in range(primera, ultima + 1)}
    # Vocabulario para decidir los guiones de fin de renglón.
    for cuerpo, _, _ in paginas.values():
        for r in cuerpo:
            t = texto_de(r, False)
            for w in re.findall(r'[\wÁÉÍÓÚÑÜáéíóúñü]+(?:-[\wÁÉÍÓÚÑÜáéíóúñü]+)*(?!-?$)', t.rstrip('-')):
                if '-' in w:
                    COMPUESTOS.update('-'.join(p) for p in zip(w.lower().split('-'), w.lower().split('-')[1:]))
                VOCAB[w.lower()] += 1
    bloques: list[dict] = []
    notas: list[dict] = []
    abierto = None          # párrafo en curso (puede seguir en la página siguiente)
    ultimo_x1 = 0
    titulo_pend = None
    for n in range(primera, ultima + 1):
        cuerpo, ns, sigue = paginas[n]
        if sigue and notas:
            notas[-1]['texto'] = limpiar(unir(notas[-1]['texto'], sigue))
        notas += ns
        prev_y = None
        for r in cuerpo:
            t = texto_de(r)
            if titulo_de(r):
                if titulo_pend and prev_y is not None and r['y0'] - prev_y < 22:
                    titulo_pend['texto'] += ' ' + t        # título en dos renglones
                else:
                    titulo_pend = {'tipo': 'h3', 'texto': t, 'pag': n}
                    bloques.append(titulo_pend)
                abierto, prev_y = None, r['y0']
                continue
            titulo_pend = None
            verso = r['x0'] > SANGRIA_VERSO and r['x1'] < MARGEN_DERECHO
            firma = r['x0'] > 250 and re.search(r', \w+ \d{4}\.$', t)
            nuevo = (abierto is None or verso or firma or abierto.get('verso')
                     or (prev_y is not None and r['y0'] - prev_y > SALTO_DE_PARRAFO)
                     or (prev_y is None and ultimo_x1 < MARGEN_DERECHO and re.search(r'[.:!?»"”]\s*$', abierto['texto'])))
            if nuevo:
                abierto = {'tipo': 'p', 'texto': t, 'pag': n, 'verso': verso, 'firma': bool(firma)}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            prev_y, ultimo_x1 = r['y0'], r['x1']
    for b in bloques:
        b['texto'] = limpiar(b['texto'])
        if b['tipo'] == 'h3':
            clave = re.sub(r'\s+', ' ', b['texto'].replace('⁽', ' ').replace('⁾', ' ')).strip()
            if clave not in TITULOS:
                raise SystemExit(f'Título no reconocido en p. {b["pag"]}: «{clave}» (agregarlo a TITULOS)')
            b['titulo'] = TITULOS[clave]
    bloques = [b for b in bloques if not (b['tipo'] == 'h3' and b['titulo'] is None)]
    return bloques, notas


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def con_llamadas(t: str) -> str:
    """«⁽12⁾» → <sup>12</sup> (lector.js no los lee en voz alta)."""
    return re.sub(r'\s*⁽(\d+)⁾', r'<sup>\1</sup>', esc(t))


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
    mis_notas = [x for x in notas if p0 <= x['pag'] <= p1]
    palabras = sum(len(re.sub(r'⁽\d+⁾', '', b.get('titulo') or b['texto']).split()) for b in mios)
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
        lista = ''.join(f'<div class="nota"><b>{x["num"]}</b> {esc(x["texto"])} <small>(p. {x["pag"]})</small></div>'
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
    nota = ('Mircea Eliade, «Lo sagrado y lo profano» (1957), traducción de Luis Gil, Guadarrama / Punto Omega, '
            '4.ª edición, 1981. Texto digital del PDF (versión digital de «Libera los Libros»), sin cotejar con el '
            'impreso: conserva sus erratas. Los números de página son los del PDF. Las notas al pie van plegadas al '
            'final de cada capítulo y no se leen en voz alta.')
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
        'title': 'Lo sagrado y lo profano',
        'author': 'Mircea Eliade',
        'file': f'textos/{LIBRO}/{CAPITULOS[0][0]}.html',
        'pdf': 'libros originales/eliade-m-1957-lo-sagrado-y-lo-profano.pdf',
        'description': 'Espacio sagrado, tiempo sagrado y mitos, sacralidad de la naturaleza y vida santificada: la '
                       'introducción de Eliade (1957) a la experiencia del homo religiosus. Traducción de Luis Gil '
                       '(Guadarrama, 1981). Edición dividida en 6 partes, con voz y notas plegadas. Texto digital del PDF.',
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
    bloques, notas = bloques_del_libro()
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pag'] == n:
                print(f"[{b['tipo']}] {b.get('titulo') or b['texto']}\n")
        for x in notas:
            if x['pag'] == n:
                print(f"[nota {x['num']}] {x['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c in CAPITULOS:
            bs = [b for b in bloques if c[2] <= b['pag'] <= c[3]]
            ns = [x for x in notas if c[2] <= x['pag'] <= c[3]]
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
