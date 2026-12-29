#!/usr/bin/env python3
"""Crea la edición de lectura de «Psicología de las masas y análisis del yo» de Sigmund Freud (1921).

Fuente: libros originales/freud-psicologia-de-las-masas-y-analisis-del-yo.pdf (texto digital de 80 páginas, a una
columna; «Libro libre» de la Biblioteca Virtual Omegalfa, maquetado por Demófilo, 2018, en la traducción castellana de
Luis López-Ballesteros, Biblioteca Nueva; copia de archive.org). Necesita `pdftotext` (poppler) y sólo usa la
biblioteca estándar de Python.

    python3 scripts/crear-freud-psicologia-masas.py             # escribe textos/freud-psicologia-masas/*.html y .revision/freud-psicologia-masas-entrada.json
    python3 scripts/crear-freud-psicologia-masas.py --resumen   # sólo muestra capítulos y párrafos
    python3 scripts/crear-freud-psicologia-masas.py --volcar 3  # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-psicologia-masas.py --ids       # ids de capítulo para generar-audios.py
    (--sin-catalogo: no escribe la entrada JSON; la entrada nunca se escribe en catalogo.json, la mezcla el coordinador)

Después, generar los audios de cada capítulo (en Docker, ver LEEME.txt).

Quedan fuera: carátula y portada (pp. 1-3), el pie corrido de cada página («Sigmund Freud: Psicología de las masas»
y su número) y la hoja final de Omegalfa. Esta versión digital no trae notas al pie (se verificó que no hay llamadas
ni notas en el texto). El PDF no marca los párrafos con sangría: se separan cuando un renglón corto termina en
punto, dos puntos, interrogación o comillas de cierre.
Las «páginas» de lectura son propias de la edición: un capítulo que empieza a mitad de una página del PDF abre
una página nueva; cada una enlaza con su página del PDF.

Erratas corregidas (ver limpiar): «etc..» → «etc.»; rayas de inciso escritas con guion; guiones de fin de renglón.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_PDF = 'freud-psicologia-de-las-masas-y-analisis-del-yo.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-psicologia-masas'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / LIBRO
ENTRADA = RAIZ / '.revision' / f'{LIBRO}-entrada.json'
TITULO_LIBRO = 'Psicología de las masas y análisis del yo'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de Luis López-Ballesteros · Biblioteca Nueva'
SECCION = 'psicologia'
ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII']
TITULOS = ['Introducción', 'El alma colectiva, según Le Bon', 'Otras concepciones de la vida anímica colectiva',
           'Sugestión y libido', 'Dos masas artificiales: la Iglesia y el ejército', 'Otros problemas y orientaciones',
           'La identificación', 'Enamoramiento e hipnosis', 'El instinto gregario', 'La masa y la horda primitiva',
           'Una fase del Yo', 'Consideraciones suplementarias']
PIE = re.compile(r'^\s*(Sigmund Freud: Psicología de las masas|-\s*\d+\s*-)\s*$')
FINAL = re.compile(r'^\s*(Biblioteca Virtual|OMEGALFA|Agosto|2018|Ω|\W)\s*$')
MARGEN_IZQ = 48.3   # x de los renglones de texto corrido (el PDF está justificado)
VERSO = 60          # x0 mínimo de las líneas de verso citado
MARGEN_DER = 345    # un renglón que acaba antes de esta x cierra el párrafo (texto justificado)


# ───────────────────────────── lectura del PDF ─────────────────────────────

def paginas_pdf() -> list[list[tuple[float, float, str]]]:
    """Páginas como listas de renglones (x0, x1, texto), con coordenadas de `pdftotext -bbox-layout`."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'bbox.html'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(PDF), str(cache)], check=True)
    t = cache.read_text(encoding='utf-8')
    paginas = []
    for pg in re.split(r'<page ', t)[1:]:
        lineas = []
        for m in re.finditer(r'<line xMin="([\d.]+)" yMin="[\d.]+" xMax="([\d.]+)" yMax="[\d.]+">(.*?)</line>', pg, re.S):
            pal = [html.unescape(w) for w in re.findall(r'>([^<]*)</word>', m.group(3))]
            lineas.append((float(m.group(1)), float(m.group(2)), ' '.join(pal)))
        paginas.append(lineas)
    return paginas


def unir(a: str, b: str) -> str:
    """Une dos renglones: guion de palabra al final → se funde; raya al final → espacio."""
    a = a.rstrip()
    if re.search(r'\s-$', a):
        return a + b                                      # raya de apertura al final del renglón: «social -» + «herd»
    m = re.search(r'([^\W\d_]+)-$', a)
    if m and b[:1].islower():
        return a + b if m.group(1).lower() == 'super' else a[:-1] + b
    return a + ' ' + b


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = t.replace('etc..', 'etc.')                         # errata del texto digital
    t = t.replace('2a parte', '2.ª parte')                 # ordinal sin voladita
    t = re.sub(r'(?<=\s)-(?=\s)', '—', t)                  # «social - herd»
    t = re.sub(r'(?<=\s)-(?=\S)', '—', t)                  # raya de inciso: «psicología -que persigue…»
    t = re.sub(r'(?<=\S)-(?=[\s,.;:)»])', '—', t)          # …«individuo-, llega»
    t = re.sub(r'\s+—\s+', ' — ', t)
    t = re.sub(r'(\S)\s+—(?=\S)', r'\1 —', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])— ', '— ', t)
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    return t


def bloques_del_libro() -> list[dict]:
    """Bloques [{tipo: p|verso, texto, pdf, cap}] en orden de lectura."""
    bloques: list[dict] = []
    cap = -1
    abierto = None
    previa_x1 = 0.0
    titulo_pend = 0
    for n, lineas in enumerate(paginas_pdf(), 1):
        if n <= 3:
            continue                                       # carátula, portada
        for x0, x1, t in lineas:
            if not t.strip() or PIE.match(t) or FINAL.match(t):
                continue
            if titulo_pend:
                titulo_pend -= 1
                if t == t.upper():
                    continue                               # renglón del título del capítulo (se usa TITULOS)
                titulo_pend = 0
            if t in ROMANOS and x0 > 100:
                cap += 1
                if ROMANOS[cap] != t:
                    raise SystemExit(f'Capítulo fuera de orden en p. {n}: {t}')
                abierto = None
                titulo_pend = 2
                continue
            if cap < 0:
                raise SystemExit(f'Texto antes del capítulo I en p. {n}: {t}')
            if x0 >= VERSO:
                abierto = {'tipo': 'verso', 'texto': t, 'pdf': n, 'cap': cap}
                bloques.append(abierto)
                continue
            if abierto is None or abierto['tipo'] == 'verso' or previa_x1 < MARGEN_DER:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': n, 'cap': cap}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            previa_x1 = x1
    primero = {}
    for b in bloques:
        b['texto'] = limpiar(b['texto'])
        if b['cap'] not in primero and b['tipo'] == 'p':
            primero[b['cap']] = True
    # Páginas de lectura: una por (página del PDF, capítulo).
    clave_pagina: dict[tuple[int, int], int] = {}
    for b in bloques:
        k = (b['pdf'], b['cap'])
        b['pag'] = clave_pagina.setdefault(k, len(clave_pagina) + 1)
    return bloques


def capitulos(bloques: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(ROMANOS):
        mios = [b for b in bloques if b['cap'] == i]
        out.append({'slug': f'capitulo-{i + 1}', 'titulo': f'Capítulo {r}. {TITULOS[i]}', 'p0': mios[0]['pag'],
                    'p1': mios[-1]['pag'], 'palabras': sum(len(b['texto'].split()) for b in mios)})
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
        clase = ' class="verso"' if b['tipo'] == 'verso' else ''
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
    nota = ('Sigmund Freud, «Psicología de las masas y análisis del yo» (1921), traducción de Luis López-Ballesteros, '
            'Biblioteca Nueva (edición digital de Omegalfa). Texto digital del PDF, sin cotejar con el impreso: puede conservar erratas. Las páginas son '
            'de esta edición de lectura (un capítulo que empieza a mitad de página abre una nueva); cada una '
            'enlaza con su página del PDF. Esta versión no trae notas al pie.')
    mapa = json.dumps({str(n): f'{k["slug"]}.html' for k in caps for n in range(k['p0'], k['p1'] + 1)},
                      separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}#reading p.verso{margin:0 0 0 2.5em;font-style:italic}')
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
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Ensayo de 1921 sobre la psicología de las multitudes, la Iglesia y el ejército como masas '
                       'artificiales, la identificación, el enamoramiento y la hipnosis, y la horda primitiva. '
                       'Traducción de Luis López-Ballesteros (Biblioteca Nueva). Edición dividida en doce capítulos, '
                       'con voz. Texto digital del PDF.',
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
            print(f"{c['titulo'][:40]:<40} pp.{c['p0']}-{c['p1']} {len(bs):>4} bloques {c['palabras']:>6} pal.")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c["slug"]}.html').write_text(construir(i, bloques, caps), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo(caps)
    print('escritos', len(caps), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
