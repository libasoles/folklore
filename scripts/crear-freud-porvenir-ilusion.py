#!/usr/bin/env python3
"""Crea la edición de lectura de «El porvenir de una ilusión» de Sigmund Freud (1927).

Fuente: libros originales/freud-el-porvenir-de-una-ilusion.pdf (texto digital de 28 páginas, a una columna, en la
traducción castellana de Luis López-Ballesteros; copia de elortiba.org). Necesita `pdftotext` (poppler) y sólo usa
la biblioteca estándar de Python.

    python3 scripts/crear-freud-porvenir-ilusion.py                 # escribe textos/freud-porvenir-ilusion/*.html
                                                                    # y .revision/freud-porvenir-ilusion-entrada.json
    python3 scripts/crear-freud-porvenir-ilusion.py --resumen       # sólo muestra capítulos y párrafos
    python3 scripts/crear-freud-porvenir-ilusion.py --volcar 3      # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-porvenir-ilusion.py --ids           # ids de los capítulos (para los audios)
    --sin-catalogo: no escribe la entrada (por defecto la entrada va SÓLO a .revision/…-entrada.json,
    nunca a catalogo.json; la mezcla el coordinador).

Quedan fuera: carátula (p. 1: URL del sitio, título, traductor). El texto digital no trae encabezado corrido ni
notas al pie. En el PDF, el párrafo nuevo se marca con renglón en blanco o, a menudo, sólo porque el renglón
anterior es corto y termina en punto: se reconstruye con esa regla.
Erratas corregidas (ver limpiar()): «Ananch-» → Ananké; «Logoz» → Logos; «EN qué consiste…?» → «¿En qué consiste…?»;
aperturas de capítulo en mayúsculas («HEMOS pasado») → «Hemos pasado»; rayas de inciso pegadas o con guion.
Las «páginas» de lectura son propias de la edición: un capítulo que empieza a mitad de una página del PDF abre
una página nueva; cada una enlaza con su página del PDF.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_PDF = 'freud-el-porvenir-de-una-ilusion.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-porvenir-ilusion'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'freud-porvenir-ilusion-dl'
TITULO_LIBRO = 'El porvenir de una ilusión'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de Luis López-Ballesteros'
SECCION = 'psicologia'
ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']
ENTRADA = RAIZ / '.revision' / f'{LIBRO}-entrada.json'
FIN_PARRAFO = re.compile(r'[.?!»]$')
# Comienzos de párrafo que en este PDF quedan ocultos (el renglón anterior llega justo al margen). Se recuperaron
# cotejando con otra copia del mismo texto (PDF de la Secretaría de Educación de Coahuila, otro ancho de renglón).
CORTES = ['Mientras que en el', 'Puede intimidarnos la magna', 'Pero no podemos negar', 'Resulta, pues, que en',
          'Precisamente estos peligros, con', 'Así, pues, situaré frente', 'Desde luego, apenas rozamos',
          '¿Recuerda usted el proceso', 'Particularmente estimados por ilustrarnos', 'Siendo ya un hombre',
          'Pero, a mi juicio,', 'Que el Mesías haya', 'Nuestra investigación de los', 'Aquellos hombres que no',
          'Constituyen la base de', 'Pero no han de', 'Fuera de estos incidentes,', 'Mientras no averigüe que',
          'Supone, desde luego, una', 'Además de aquellos grandes', 'Quiere usted que la', 'Tampoco las ideas religiosas',
          'Pero semejante acusación es']


# ───────────────────────────── lectura del PDF ─────────────────────────────

def paginas_pdf() -> list[list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'layout-final.txt'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(cache)], check=True)
    return [p.split('\n') for p in cache.read_text(encoding='utf-8').split('\f')][:-1]


def unir(a: str, b: str) -> str:
    """Une dos renglones. En este texto el guion al final de renglón es siempre raya de inciso (no hay palabras
    cortadas con guion): se deja un espacio y limpiar() decide la raya."""
    return a.rstrip() + ' ' + b


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for mal, bien in (('la Ananch-', 'la Ananké—'), ('Logoz', 'Logos'),
                      ('y - ¿por qué no decirlo?-más', 'y —¿por qué no decirlo?— más'),
                      ('quiero negarlo-no hay', 'quiero negarlo— no hay'), ('las comparte-no son', 'las comparte— no son'),
                      ('su nivel-intelectual', 'su nivel intelectual'), ('padre- es', 'padre— es'),
                      ('creencia -que sólo', 'creencia —que sólo')):
        t = t.replace(mal, bien)                           # erratas evidentes del texto digital
    for mal, bien in (('de todo fuerza', 'de toda fuerza'), ('ser tilizadas', 'ser utilizadas'),
                      ('civilización..', 'civilización.'), ('inflingen', 'infligen')):
        t = t.replace(mal, bien)
    t = re.sub(r'(?<=\s)-(?=\S)', '—', t)                  # raya de inciso: «cultura -entendiendo…»
    t = re.sub(r'(?<=\S)-(?=[\s,.;:)])', '—', t)           # …«humana- ha»
    t = re.sub(r'\s+—\s+', ' — ', t)
    t = re.sub(r'(\S)\s+—(?=\S)', r'\1 —', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])— ', '— ', t)
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    t = re.sub(r'(?<![.])\.\.(?![.])', '.', t)              # punto doble («civilización..»)
    return t


def minusculas_iniciales(t: str) -> str:
    """Apertura de capítulo en versalitas («HEMOS pasado», «UNA investigación»): sólo la primera palabra queda en mayúscula."""
    m = re.match(r'([A-ZÁÉÍÓÚÑ]{2,})(\s+[a-záéíóúñ«¿¡])', t)
    if m:
        t = m.group(1).capitalize() + t[m.end(1):]
    if t.startswith('En qué consiste el singular valor'):
        t = '¿' + t                                        # falta la apertura de interrogación en el texto digital
    return t


def bloques_del_libro() -> list[dict]:
    """Bloques [{tipo: cap|p, texto, pdf, cap}] en orden de lectura; 'cap' marca el inicio de un capítulo."""
    paginas = paginas_pdf()
    ancho = max(len(l.rstrip()) for pag in paginas for l in pag)
    bloques: list[dict] = []
    cap = -1
    abierto = None
    previo = ''                                            # renglón anterior (para decidir si cierra párrafo)
    for n, lineas in enumerate(paginas, 1):
        if n == 1:
            continue                                       # carátula
        while lineas and not lineas[-1].strip():
            lineas = lineas[:-1]                           # el renglón en blanco al final de página no es párrafo nuevo
        for k, l in enumerate(lineas):
            t = l.strip()
            if not t:
                if k:                                      # (un blanco al comienzo de página tampoco)
                    abierto = None
                continue
            if t in ROMANOS:
                cap += 1
                if ROMANOS[cap] != t:
                    raise SystemExit(f'Capítulo fuera de orden en p. {n}: {t}')
                bloques.append({'tipo': 'cap', 'texto': t, 'pdf': n, 'cap': cap})
                abierto = None
                continue
            if cap < 0:
                raise SystemExit(f'Texto antes del capítulo I en p. {n}: {t}')
            # párrafo nuevo sin renglón en blanco: el renglón anterior es corto y cierra con punto
            if abierto is not None and len(previo) < ancho * 0.8 and FIN_PARRAFO.search(previo) \
                    and re.match(r'[A-ZÁÉÍÓÚÑ¿¡«]', t):
                abierto = None
            if abierto is None:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': n, 'cap': cap}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            previo = l.rstrip()
    fusion: list[dict] = []                                # renglón en blanco espurio en medio de una oración
    for b in bloques:
        if fusion and b['tipo'] == 'p' and fusion[-1]['tipo'] == 'p' and fusion[-1]['cap'] == b['cap'] \
                and not re.search(r'[.?!»:]$', fusion[-1]['texto']):
            fusion[-1]['texto'] = unir(fusion[-1]['texto'], b['texto'])
        else:
            fusion.append(b)
    bloques = fusion
    cortado: list[dict] = []
    for b in bloques:
        trozos = [b['texto']]
        if b['tipo'] == 'p':
            for c in CORTES:
                nuevos = []
                for t in trozos:
                    partes = re.split(r'(?<=[.?!»:]) (?=' + re.escape(c) + ')', t)
                    nuevos.extend(partes)
                trozos = nuevos
        for t in trozos:
            cortado.append(dict(b, texto=t))
    bloques = cortado
    primero = {}
    for b in bloques:
        if b['tipo'] != 'cap':
            b['texto'] = limpiar(b['texto'])
            if b['cap'] not in primero and b['tipo'] == 'p':
                primero[b['cap']] = True
                b['texto'] = minusculas_iniciales(b['texto'])
    # Páginas de lectura: una por (página del PDF, capítulo).
    clave_pagina: dict[tuple[int, int], int] = {}
    for b in bloques:
        k = (b['pdf'], b['cap'])
        b['pag'] = clave_pagina.setdefault(k, len(clave_pagina) + 1)
    return [b for b in bloques if b['tipo'] != 'cap']


def capitulos(bloques: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(ROMANOS):
        mios = [b for b in bloques if b['cap'] == i]
        out.append({'slug': f'capitulo-{i + 1}', 'titulo': f'Capítulo {r}', 'p0': mios[0]['pag'], 'p1': mios[-1]['pag'],
                    'palabras': sum(len(b['texto'].split()) for b in mios)})
    return out


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def indice_lateral(actual: str, caps: list[dict]) -> str:
    items = []
    for c in caps:
        marca = ' aria-current="page"' if c['slug'] == actual else ''
        items.append(f'<li><a class="toc-heading" href="{c["slug"]}.html#p{c["p0"]}"{marca}>{esc(c["titulo"])} '
                     f'<small>{c["p0"]}</small></a></li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, bloques: list[dict], caps: list[dict]) -> str:
    c = caps[i]
    slug, titulo, p0, p1 = c['slug'], c['titulo'], c['p0'], c['p1']
    doc_id = f'{LIBRO}-{slug}'
    mios = [b for b in bloques if b['cap'] == i]
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    pdf_de: dict[int, int] = {}
    for b in mios:
        pdf_de[b['pag']] = b['pdf']
        clase = ''
        por_pagina[b['pag']].append(f'<p{clase}>{esc(b["texto"])}</p>')
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == p0 else ''
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={pdf_de[n]}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    anterior = caps[i - 1] if i else None
    siguiente = caps[i + 1] if i + 1 < len(caps) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior["slug"]}.html"><span>← Anterior</span>{esc(anterior["titulo"])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente["slug"]}.html"><span>Siguiente →</span>{esc(siguiente["titulo"])}</a>'
    nota = ('Sigmund Freud, «El porvenir de una ilusión» (1927), traducción de Luis López-Ballesteros. Texto digital '
            'del PDF, sin cotejar con el impreso: puede conservar erratas. Las páginas son de esta edición de '
            'lectura (un capítulo que empieza a mitad de página abre una nueva); cada una enlaza con su página '
            'del PDF. Esta versión no trae notas al pie.')
    mapa = json.dumps({str(n): f'{k["slug"]}.html' for k in caps for n in range(k['p0'], k['p1'] + 1)},
                      separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    primera, ultima = caps[0]['p0'], caps[-1]['p1']
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, caps)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{primera}" max="{ultima}" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {AUTORIA}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{c["palabras"]:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def catalogo(caps: list[dict]) -> None:
    """Escribe la entrada del catálogo SÓLO en .revision/…-entrada.json (catalogo.json lo mezcla el coordinador)."""
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Ensayo de 1927 en que Freud examina el origen psicológico de las ideas religiosas, las ve como '
                       'ilusiones nacidas de deseos infantiles y las confronta con la ciencia, en diálogo con un '
                       'adversario imaginario. Traducción de Luis López-Ballesteros. Edición dividida en diez '
                       'capítulos, con voz. Texto digital del PDF.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c["slug"]}', 'title': c['titulo'], 'file': f'textos/{LIBRO}/{c["slug"]}.html',
                      'pages': [c['p0'], c['p1']]} for c in caps],
    }
    ENTRADA.write_text(json.dumps(entrada, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main() -> None:
    bloques = bloques_del_libro()
    caps = capitulos(bloques)
    if '--ids' in sys.argv:
        for c in caps:
            print(f'{LIBRO}-{c["slug"]}')
        return
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pdf'] == n:
                print(f"[{b['tipo']}] {b['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c in caps:
            bs = [b for b in bloques if b['cap'] == caps.index(c)]
            print(f"{c['titulo']:<14} pp.{c['p0']}-{c['p1']} {len(bs):>4} bloques {c['palabras']:>6} pal.")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c["slug"]}.html').write_text(construir(i, bloques, caps), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo(caps)
    print('escritos', len(caps), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
