#!/usr/bin/env python3
"""Crea la edición de lectura de «El chiste y su relación con lo inconsciente» de Sigmund Freud (1905).

Fuente: libros originales/freud-el-chiste-y-su-relacion-con-lo-inconsciente.pdf (texto digital de 137 páginas, a una
columna, en la traducción castellana de Luis López-Ballesteros, Obras Completas, Biblioteca Nueva; copia de
https://www.elortiba.org/files/pdf/freud_chiste.pdf). Necesita `pdftotext` (poppler); sólo usa la biblioteca estándar.

    python3 -I scripts/crear-freud-el-chiste.py             # escribe textos/freud-el-chiste/*.html y la entrada
                                                            # del catálogo en .revision/freud-el-chiste-entrada.json
    python3 -I scripts/crear-freud-el-chiste.py --resumen   # sólo capítulos y párrafos
    python3 -I scripts/crear-freud-el-chiste.py --volcar 9  # bloques extraídos de una página del PDF
    python3 -I scripts/crear-freud-el-chiste.py --ids       # ids de capítulo (para generar-audios.py)
    python3 -I scripts/crear-freud-el-chiste.py --sin-catalogo   # no escribe la entrada

Estructura: parte analítica (caps. 1-3), sintética (4-5) y teórica (6-7); cada capítulo es un HTML. Los apartados
«(1)», «(2)»… de cada capítulo son subtítulos. Quedan fuera: carátula (p. 1), título corrido «XXV…(*)», año y la
línea «Sigmund Freud: Obras Completas… (versión electrónica)» que cierra cada capítulo. Esta versión no trae notas
al pie. Los esquemas tipográficos de la técnica del chiste (famillionär, anecdotage, etc.) van en <figure><pre>, que
el audio no locuta. Las «páginas» de lectura son propias de la edición (un capítulo que empieza a mitad de página
abre una nueva); cada una enlaza con su página del PDF.

Erratas / arreglos del texto digital que se corrigen (en limpiar()):
  - versalitas de apertura («TODO aquel…», «CUANDO al final…») → solo la primera letra en mayúscula;
  - rayas de inciso escritas con guion (« -repuse yo-, ») → —;
  - guion de fin de renglón (se une la palabra);
  - esquema «Rousseau / Roux sot» aplanado en el párrafo (ver ESQUEMAS).
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_PDF = 'freud-el-chiste-y-su-relacion-con-lo-inconsciente.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-el-chiste'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / LIBRO
ENTRADA = RAIZ / '.revision' / f'{LIBRO}-entrada.json'
TITULO_LIBRO = 'El chiste y su relación con lo inconsciente'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de Luis López-Ballesteros · Biblioteca Nueva'
SECCION = 'psicologia'
PARTES = {1: 'A. Parte analítica', 2: 'A. Parte analítica', 3: 'A. Parte analítica',
          4: 'B. Parte sintética', 5: 'B. Parte sintética', 6: 'C. Parte teórica', 7: 'C. Parte teórica'}
CAP = re.compile(r'^(\d)\. ?-\s*(.+)$')
APARTADO = re.compile(r'^\((\d{1,2})\)$')
PARTE = re.compile(r'^[ABC]\)\.? PARTE ')
RUIDO = re.compile(r'^(XXV EL CHISTE Y SU RELACI.N CON LO INCONSCIENTE \(\*\)|1905|«Sigmund Freud: Obras Completas».*)$')
VERSO = 13            # sangría (en espacios) de las líneas de lista/verso citado
# Esquemas en columnas: primera línea → nº de líneas (no vacías) que ocupa el esquema.
ESQUEMAS = {'FAMILI              ÄR': 4, 'R. me trató muy familiarmente': 4, 'anecdote             y': 2,
            'alcohol               y': 2, 'Carthaginois': 2,
            "«De modo que ese rojo sujeto quien escribe los `fade' artículos sobre N(apoleón).": 5}


# ───────────────────────────── lectura del PDF ─────────────────────────────

def paginas_pdf() -> list[list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'layout.txt'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(cache)], check=True, stderr=subprocess.DEVNULL)
    return [p.split('\n') for p in cache.read_text(encoding='utf-8').split('\f')][:-1]


def unir(a: str, b: str) -> str:
    """Une dos renglones: guion de fin de palabra → se junta; raya/guion suelto al final → espacio."""
    a = a.rstrip()
    if re.search(r'\s-$', a):
        return a + ' ' + b
    m = re.search(r'([^\W\d_]+)-$', a)
    if m and b[:1].islower():
        return a[:-1] + b
    return a + ' ' + b


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for mal, bien in (('tête-àtête', 'tête-à-tête'), ('kalaureado', 'ka-laureado'), ('Modenmodas', 'Moden-modas'),
                      ('actoresautores', 'actores-autores'), ('otro géneroque', 'otro género— que'),
                      ('Hirsch- Hyacinth', 'Hirsch-Hyacinth'), ('nombre - Leopoldo-', 'nombre —Leopoldo—')):
        t = t.replace(mal, bien)                           # guiones de fin de renglón que son del texto
    t = t.replace('similicadencia Rousseau ---------------- Roux sot . Queda', 'similicadencia Rousseau/Roux sot. Queda')
    t = re.sub(r'(?<=\s)-(?=[^\s-])', '—', t)             # raya de inciso: «yo -repuse…»
    t = re.sub(r'(?<=[^\s-])-(?=[\s,.;:)»?!])', '—', t)   # …«repuse yo-, »
    t = re.sub(r'(?<=[a-záéíóúñ)»])([.;:?!])(?=[A-ZÁÉÍÓÚÑ«¿¡])', r'\1 ', t)   # «comicidad.«Dondequiera» → espacio
    t = re.sub(r'\s+—\s+', ' — ', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])— ', '— ', t)
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    return t


def minusculas_iniciales(t: str) -> str:
    """Apertura en versalitas («TODO aquel», «EL camino»): sólo la primera palabra queda con mayúscula inicial."""
    m = re.match(r'([A-ZÁÉÍÓÚÑ]{2,})(\s+[a-záéíóúñ«¿¡])', t)
    return m.group(1).capitalize() + t[m.end(1):] if m else t


def bloques_del_libro() -> list[dict]:
    """Bloques [{tipo: p|verso|h3|fig, texto, pdf, cap}] en orden de lectura; 'cap' marca el inicio de un capítulo."""
    bloques: list[dict] = []
    cap = 0
    abierto = None
    saltar = 0
    figura: list[str] | None = None
    for n, lineas in enumerate(paginas_pdf(), 1):
        if n == 1:
            continue                                       # carátula
        for l in lineas:
            if not l.strip():
                continue
            sangria = len(l) - len(l.lstrip())
            t = l.strip()
            if sangria > 30 and t.isdigit():
                continue                                   # número de página
            if RUIDO.match(t):
                continue
            if figura is not None:
                figura.append(l.rstrip())
                if len(figura) == saltar:
                    bloques.append({'tipo': 'fig', 'texto': textwrap.dedent('\n'.join(figura)).lstrip(), 'pdf': n, 'cap': cap})
                    figura = None
                continue
            if PARTE.match(t) or t == 'A). PARTE ANALÍTICA':
                abierto = None
                continue
            m = CAP.match(t)
            if m:
                cap = int(m.group(1))
                bloques.append({'tipo': 'cap', 'texto': m.group(2).strip(), 'pdf': n, 'cap': cap})
                abierto = None
                continue
            if cap == 0:
                raise SystemExit(f'Texto antes del capítulo 1 en p. {n}: {t}')
            if APARTADO.match(t):
                bloques.append({'tipo': 'h3', 'texto': t, 'pdf': n, 'cap': cap})
                abierto = None
                continue
            if t in ESQUEMAS or l.rstrip() in ESQUEMAS:
                clave = t if t in ESQUEMAS else l.rstrip()
                figura, saltar = [l.rstrip()], ESQUEMAS[clave]
                abierto = None
                continue
            if sangria >= VERSO:
                bloques.append({'tipo': 'verso', 'texto': t, 'pdf': n, 'cap': cap})
                abierto = None
            elif sangria >= 4 or abierto is None:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': n, 'cap': cap}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
    for i, b in enumerate(bloques):                        # cita partida en dos renglones con sangría
        if b['tipo'] == 'p' and b['texto'].startswith('millonario (millionär).»'):
            bloques[i - 1]['texto'] += ' ' + b['texto']
            b['tipo'] = 'borrar'
    bloques[:] = [b for b in bloques if b['tipo'] != 'borrar']
    anterior_h = True
    for b in bloques:
        if b['tipo'] in ('cap', 'h3'):
            anterior_h = True
            continue
        if b['tipo'] == 'fig':
            continue
        b['texto'] = limpiar(b['texto'])
        if b['tipo'] == 'p' and anterior_h:
            b['texto'] = minusculas_iniciales(b['texto'])
        anterior_h = False
    clave_pagina: dict[tuple[int, int], int] = {}
    for b in bloques:
        b['pag'] = clave_pagina.setdefault((b['pdf'], b['cap']), len(clave_pagina) + 1)
    return bloques


def capitulos(bloques: list[dict]) -> list[dict]:
    out = []
    for i in range(1, 8):
        mios = [b for b in bloques if b['cap'] == i]
        titulo = next(b['texto'] for b in mios if b['tipo'] == 'cap')
        out.append({'n': i, 'slug': f'capitulo-{i}', 'titulo': f'{i}. {titulo}', 'parte': PARTES[i],
                    'p0': mios[0]['pag'], 'p1': mios[-1]['pag'],
                    'palabras': sum(len(b['texto'].split()) for b in mios if b['tipo'] in ('p', 'verso'))})
    return out


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def indice_lateral(actual: str, caps: list[dict]) -> str:
    items, parte = [], None
    for c in caps:
        if c['parte'] != parte:
            parte = c['parte']
            items.append(f'<li class="toc-group">{esc(parte)}</li>')
        marca = ' aria-current="page"' if c['slug'] == actual else ''
        items.append(f'<li><a class="toc-subheading" href="{c["slug"]}.html#p{c["p0"]}"{marca}>{esc(c["titulo"])} '
                     f'<small>{c["p0"]}</small></a></li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, bloques: list[dict], caps: list[dict]) -> str:
    c = caps[i]
    slug, titulo, p0, p1 = c['slug'], c['titulo'], c['p0'], c['p1']
    doc_id = f'{LIBRO}-{slug}'
    mios = [b for b in bloques if b['cap'] == c['n'] and b['tipo'] != 'cap']
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    pdf_de: dict[int, int] = {}
    for b in [b for b in bloques if b['cap'] == c['n']]:
        pdf_de[b['pag']] = b['pdf']
    for b in mios:
        if b['tipo'] == 'h3':
            por_pagina[b['pag']].append(f'<h3>{esc(b["texto"])}</h3>')
        elif b['tipo'] == 'fig':
            por_pagina[b['pag']].append(f'<figure class="esquema" aria-label="Esquema tipográfico"><pre>{esc(b["texto"])}</pre></figure>')
        else:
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
    nota = ('Sigmund Freud, «El chiste y su relación con lo inconsciente» (1905), traducción de Luis López-Ballesteros, '
            'Obras Completas, Biblioteca Nueva. Texto digital del PDF, sin cotejar con el impreso: puede conservar '
            'erratas. Las páginas son de esta edición de lectura (un capítulo que empieza a mitad de página abre una '
            'nueva); cada una enlaza con su página del PDF. Esta versión no trae notas al pie.')
    mapa = json.dumps({str(n): f'{k["slug"]}.html' for k in caps for n in range(k['p0'], k['p1'] + 1)},
                      separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}#reading p.verso{margin:0 0 0 2.5em}'
        '#reading figure.esquema{margin:1.2em 0 1.2em 2.5em;overflow-x:auto}#reading figure.esquema pre{margin:0;'
        'font:italic 0.8em/1.5 Georgia,serif;white-space:pre}.page h3{font-size:22px;letter-spacing:.04em}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    primera, ultima = caps[0]['p0'], caps[-1]['p1']
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, caps)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{primera}" max="{ultima}" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {esc(c["parte"])}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{c["palabras"]:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def entrada_catalogo(caps: list[dict]) -> None:
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Estudio de 1905 sobre la técnica, las tendencias y el mecanismo del placer del chiste, y su '
                       'relación con el sueño, lo inconsciente y lo cómico. Traducción de Luis López-Ballesteros '
                       '(Biblioteca Nueva). Edición en siete capítulos (partes analítica, sintética y teórica), con '
                       'voz. Texto digital del PDF.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c["slug"]}', 'title': c['titulo'], 'file': f'textos/{LIBRO}/{c["slug"]}.html',
                      'pages': [c['p0'], c['p1']]} for c in caps],
    }
    ENTRADA.parent.mkdir(parents=True, exist_ok=True)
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
            bs = [b for b in bloques if b['cap'] == c['n'] and b['tipo'] not in ('cap',)]
            print(f"{c['titulo'][:48]:<48} pp.{c['p0']}-{c['p1']} {len(bs):>4} bloques {c['palabras']:>6} pal.")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c["slug"]}.html').write_text(construir(i, bloques, caps), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        entrada_catalogo(caps)
    print('escritos', len(caps), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
