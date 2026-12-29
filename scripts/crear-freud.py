#!/usr/bin/env python3
"""Crea la edición de lectura de «El malestar en la cultura» de Sigmund Freud (1930).

Fuente: libros originales/freud-el-malestar-en-la-cultura.pdf (texto digital de 70 páginas, a una columna, en la
traducción castellana de Luis López-Ballesteros, Biblioteca Nueva; copia de archive.org). Necesita `pdftotext`
(poppler) y sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-freud.py             # escribe textos/freud-malestar-cultura/*.html y la entrada del catálogo
    python3 scripts/crear-freud.py --resumen   # sólo muestra capítulos y párrafos
    python3 scripts/crear-freud.py --volcar 3  # bloques extraídos de una página del PDF

Después, generar los audios de cada capítulo:
    python3 scripts/crear-freud.py --ids
    uv run --no-project --with edge-tts scripts/generar-audios.py freud-malestar-cultura

Quedan fuera: carátula (p. 1) y el encabezado corrido de cada página. Esta versión no trae notas al pie.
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
NOMBRE_PDF = 'freud-el-malestar-en-la-cultura.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-malestar-cultura'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'freud'
TITULO_LIBRO = 'El malestar en la cultura'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de Luis López-Ballesteros · Biblioteca Nueva'
SECCION = 'psicologia'
ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII']
ENCABEZADO = re.compile(r'^\s*El malestar en la cultura\s+Sigmund Freud\s*$')
VERSO = 13          # sangría (en espacios) de las líneas de verso citado


# ───────────────────────────── lectura del PDF ─────────────────────────────

def paginas_pdf() -> list[list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'layout.txt'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(cache)], check=True)
    return [p.split('\n') for p in cache.read_text(encoding='utf-8').split('\f')][:-1]


def unir(a: str, b: str) -> str:
    """Une dos renglones: guion de palabra al final (super-yo se conserva), raya al final → espacio."""
    a = a.rstrip()
    if re.search(r'\s-$', a):
        return a + ' ' + b
    m = re.search(r'([^\W\d_]+)-$', a)
    if m and b[:1].islower():
        return a + b if m.group(1).lower() == 'super' else a[:-1] + b
    return a + ' ' + b


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\bIleg', 'lleg', t)                       # «Ilegar» (i mayúscula por ele) del texto digital
    for mal, bien in (('Sirvio Tulio', 'Servio Tulio'), ('Gandide', 'Cándido'), ('eme Agrippa', 'Marco Agripa')):
        t = t.replace(mal, bien)                           # erratas evidentes del texto digital
    t = t.replace('el ello-nos', 'el ello —nos').replace('sensoriales-o', 'sensoriales— o')   # rayas pegadas
    t = re.sub(r'(?<=\s)-(?=\S)', '—', t)                  # raya de inciso: «venero -quien…»
    t = re.sub(r'(?<=\S)-(?=[\s,.;:)])', '—', t)           # …«ilusión- me»
    t = re.sub(r'\s+—\s+', ' — ', t)
    t = re.sub(r'(\S)\s+—(?=\S)', r'\1 —', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])— ', '— ', t)
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    return t


def minusculas_iniciales(t: str) -> str:
    """Apertura de capítulo en versalitas («NO podemos», «MI estudio»): sólo la primera palabra queda en mayúscula."""
    m = re.match(r'([A-ZÁÉÍÓÚÑ]{2,})(\s+[a-záéíóúñ«¿¡])', t)
    return m.group(1).capitalize() + t[m.end(1):] if m else t


def bloques_del_libro() -> list[dict]:
    """Bloques [{tipo: cap|p|verso, texto, pdf, cap}] en orden de lectura; 'cap' marca el inicio de un capítulo."""
    bloques: list[dict] = []
    cap = -1
    abierto = None
    for n, lineas in enumerate(paginas_pdf(), 1):
        if n == 1:
            continue                                       # carátula
        for l in lineas:
            if not l.strip() or ENCABEZADO.match(l):
                continue
            sangria = len(l) - len(l.lstrip())
            t = l.strip()
            if t in ROMANOS and sangria > 20:
                cap += 1
                if ROMANOS[cap] != t:
                    raise SystemExit(f'Capítulo fuera de orden en p. {n}: {t}')
                bloques.append({'tipo': 'cap', 'texto': t, 'pdf': n, 'cap': cap})
                abierto = None
                continue
            if cap < 0:
                raise SystemExit(f'Texto antes del capítulo I en p. {n}: {t}')
            if sangria >= VERSO:
                bloques.append({'tipo': 'verso', 'texto': t, 'pdf': n, 'cap': cap})
                abierto = None
            elif sangria >= 4 or abierto is None:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': n, 'cap': cap}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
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
    nota = ('Sigmund Freud, «El malestar en la cultura» (1930), traducción de Luis López-Ballesteros, Biblioteca '
            'Nueva. Texto digital del PDF, sin cotejar con el impreso: puede conservar erratas. Las páginas son '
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
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    if not any(s['id'] == SECCION for s in cat.get('sections', [])):
        cat.setdefault('sections', []).append({'id': SECCION, 'title': 'Psicología'})
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Ensayo de 1930 sobre la felicidad, el sentimiento de culpa y el conflicto entre las exigencias '
                       'de la cultura y los instintos. Traducción de Luis López-Ballesteros (Biblioteca Nueva). '
                       'Edición dividida en ocho capítulos, con voz. Texto digital del PDF.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c["slug"]}', 'title': c['titulo'], 'file': f'textos/{LIBRO}/{c["slug"]}.html',
                      'pages': [c['p0'], c['p1']]} for c in caps],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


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
