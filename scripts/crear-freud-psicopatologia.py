#!/usr/bin/env python3
"""Crea la edición de lectura de «Psicopatología de la vida cotidiana» de Sigmund Freud (1901).

Fuente: libros originales/freud-psicopatologia-de-la-vida-cotidiana.pdf (texto digital de 169 páginas, edición
electrónica «Freud total» 1.0 de las Obras completas, en la traducción castellana de Luis López-Ballesteros,
Biblioteca Nueva; copia de archive.org, identificador freud-sigmund-psicopatologia-de-la-vida-cotidiana).
Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-freud-psicopatologia.py              # escribe textos/freud-psicopatologia-vida-cotidiana/*.html
                                                               # y .revision/freud-psicopatologia-vida-cotidiana-entrada.json
    python3 scripts/crear-freud-psicopatologia.py --resumen    # sólo muestra capítulos y bloques
    python3 scripts/crear-freud-psicopatologia.py --volcar 66  # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-psicopatologia.py --ids        # ids de capítulo (para generar-audios.py)
    python3 scripts/crear-freud-psicopatologia.py --sin-catalogo   # no escribe la entrada del catálogo

Este script NUNCA escribe catalogo.json: la entrada va a .revision/freud-psicopatologia-vida-cotidiana-entrada.json
y la mezcla el coordinador.

Quedan fuera: cabecera «Librodot…» y número de cada página, la línea «Sigmund Freud: Obras Completas…» que cierra
cada capítulo, la portada con su epígrafe en alemán (Goethe) y el texto repetido de la apertura del capítulo VI
(la fuente lo trae dos veces). Las «páginas» de lectura son propias de la edición: un capítulo que empieza a mitad
de una página del PDF abre una página nueva; cada una enlaza con su página del PDF.

Correcciones sobre el texto digital (erratas evidentes): «SERlES», «ENCUBRlDORES», «LlBER» (ele por i mayúscula);
comillas simples `…' → ‘…’; rayas de inciso y de diálogo (-) → —; guiones de fin de renglón.
La única nota al pie que trae esta versión («(*) A la categoría de lo maravilloso y siniestro…», sobre el déjà-vu,
cap. XII) va plegada y sin audio. Los asteriscos de los títulos de la obra y de los capítulos III y XI remiten a
notas que esta versión no incluye; se quitan del título.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_PDF = 'freud-psicopatologia-de-la-vida-cotidiana.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-psicopatologia-vida-cotidiana'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / LIBRO
ENTRADA = RAIZ / '.revision' / f'{LIBRO}-entrada.json'
TITULO_LIBRO = 'Psicopatología de la vida cotidiana'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de Luis López-Ballesteros · Biblioteca Nueva'
SECCION = 'psicologia'
ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII']
TITULOS = [
    'Olvido de nombres propios',
    'Olvido de palabras extranjeras',
    'Olvido de nombres y de series de palabras',
    'Recuerdos infantiles y recuerdos encubridores',
    'Equivocaciones orales (Lapsus linguae)',
    'Equivocaciones en la lectura y en la escritura',
    'Olvido de impresiones y propósitos',
    'Torpezas o actos de término erróneo',
    'Actos sintomáticos y casuales',
    'Errores',
    'Actos fallidos combinados',
    'Determinismo, creencia en la casualidad y en la superstición. Consideraciones',
]
HEADING = re.compile(r'^([IVX]+)\. ?-')
PIE = re.compile(r'^«Sigmund Freud: Obras Completas»')
CABECERA = re.compile(r'^Librodot\s+Sicopatolog')
NUMERO = re.compile(r'^\s{40,}\d{1,3}\s*$')
FIN_NOTA = 'diferencia de los verdaderos.'


# ───────────────────────────── lectura del PDF ─────────────────────────────

def paginas_pdf() -> list[list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'layout.txt'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(cache)], check=True)
    return [p.split('\n') for p in cache.read_text(encoding='utf-8').split('\f')][:-1]


def abiertas(a: str) -> int:
    """Rayas de inciso abiertas y aún sin cerrar en el texto a."""
    abre = len(re.findall(r'(?<![\w])-(?=[\w«¿¡(])', a))
    cierra = len(re.findall(r'(?<=[\w»)?!.…])-(?=[\s,.;:)»]|$)', a))
    return abre - cierra


def unir(a: str, b: str) -> str:
    """Une dos renglones. Un guion al final: raya de cierre de inciso si hay una abierta; si no, palabra compuesta."""
    a = a.rstrip()
    if a.endswith(' -'):
        return a + b                                   # raya de inciso que abre: «buscaba -» + «Signorelli»
    if a.endswith('-'):
        if abiertas(a[:-1]) > 0:
            return a + ' ' + b
        return a + b
    return a + ' ' + b


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for mal, bien in (('SERlES', 'SERIES'), ('ENCUBRlDORES', 'ENCUBRIDORES'), ('LlBER', 'LIBER')):
        t = t.replace(mal, bien)
    t = re.sub(r'(?<=[a-záéíóúñ])I(?=[a-záéíóúñ])', 'l', t)        # «aqueIlos», «beIleza»: ele leída como i mayúscula
    t = re.sub(r'(?<![\w])i (?=[A-Z][a-z]+!)', '¡', t)               # «i Bravo!»
    t = re.sub(r'\bl(?=n[a-z])', 'I', t)                           # «lnternat.», «lnglaterra»
    t = re.sub(r'\bIl(?=[aeiouáéíóú])', 'll', t)                    # «Ilamó»
    t = re.sub(r'(?<![\w])i(?=[A-ZÁÉÍÓÚ][a-záéíóú])', '¡', t)       # «iAh!» por «¡Ah!»
    t = re.sub(r"(?<![\w`'’])'(?=[\w¡¿])", '`', t)                 # comilla simple de apertura sin acento grave
    # comillas simples `…' → ‘…’ (las demás comillas simples, del francés, pasan a apóstrofo tipográfico)
    t = re.sub(r"`([^`']*)'", r'‘\1’', t)
    t = t.replace('`', '‘').replace("'", '’')
    t = re.sub(r'(?<=\s)-(?=\S)', '—', t)                  # raya de inciso o de diálogo: «buscado -Signorelli-»
    t = re.sub(r'^-(?=\S)', '—', t)
    t = re.sub(r'(?<=[\w»)?!.…’])-(?=[\s,.;:)»]|$)', '—', t)
    t = re.sub(r'\s+—\s+', ' — ', t)
    t = re.sub(r'(\S)\s+—(?=\S)', r'\1 —', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])— ', '— ', t)
    t = re.sub(r'(?<=[:;])«', ' «', t)
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    return t


def en_mayusculas(t: str) -> bool:
    letras = [c for c in t if c.isalpha()]
    return len(letras) >= 8 and not any(c.islower() for c in letras)


def frase(t: str) -> str:
    """MAYÚSCULAS → Mayúscula inicial y el resto en minúsculas (nombres propios aparte)."""
    if t.lstrip('«').startswith('DOCTOR '):
        return t.title()
    t = t.lower()
    t = re.sub(r'[a-záéíóúñ]', lambda m: m.group(0).upper(), t, count=1)
    return re.sub(r'\b(doctor )(\w)(\w*)(?: (\w)(\w*))?', lambda m: m.group(1) + m.group(2).upper() + m.group(3) +
                  (f' {m.group(4).upper()}{m.group(5)}' if m.group(4) else ''), t)


def bloques_del_libro() -> list[dict]:
    """Bloques [{tipo: p|h3|verso|nota, texto, pdf, cap}] en orden de lectura."""
    bloques: list[dict] = []
    cap = -1
    abierto: dict | None = None
    en_nota = False
    for n, lineas in enumerate(paginas_pdf(), 1):
        primera = True       # primer renglón de contenido de la página
        hubo_blanco = False
        i = 0
        while i < len(lineas):
            l = lineas[i]
            i += 1
            if not l.strip():
                hubo_blanco = True
                continue
            if CABECERA.match(l) or NUMERO.match(l) or PIE.match(l.strip()):
                continue
            sangria = len(l) - len(l.lstrip())
            t = l.strip()
            for mal, bien in (('SERlES', 'SERIES'), ('ENCUBRlDORES', 'ENCUBRIDORES'), ('LlBER', 'LIBER')):
                t = t.replace(mal, bien)
            m = HEADING.match(t) if sangria == 0 else None
            if m:
                if m.group(1) == ROMANOS[cap] if cap >= 0 else False:
                    # encabezado repetido (la fuente duplica la apertura del cap. VI): se omite
                    while i < len(lineas) and lineas[i].strip():
                        i += 1
                    abierto = None
                    continue
                cap += 1
                if cap >= len(ROMANOS) or ROMANOS[cap] != m.group(1):
                    raise SystemExit(f'Capítulo fuera de orden en p. {n}: {t}')
                while i < len(lineas) and lineas[i].strip() and not lineas[i].strip().isdigit():
                    i += 1        # renglones sobrantes del título (cap. XII)
                abierto = None
                bloques.append({'tipo': 'cap', 'texto': ROMANOS[cap], 'pdf': n, 'cap': cap})
                en_nota = False
                primera = False
                hubo_blanco = False
                continue
            if cap < 0:
                continue          # portada y epígrafe
            nuevo = None
            if sangria >= 14:
                nuevo = 'verso'
            elif en_mayusculas(t) and (sangria in (0, 5, 11) or sangria == 0):
                nuevo = 'h3'
            elif sangria >= 5:
                nuevo = 'p'
            elif abierto is None or (hubo_blanco and not primera and abierto['tipo'] != 'h3'
                                     and (re.search(r'[.!?:»…)]$', abierto['texto']) or not t[:1].islower())):
                nuevo = 'p'
            elif abierto['tipo'] == 'h3':
                nuevo = 'p'
            if nuevo == 'h3' and abierto is not None and abierto['tipo'] == 'h3' and not hubo_blanco:
                abierto['texto'] = abierto['texto'] + ' ' + t            # título o inscripción en varios renglones
            elif nuevo:
                abierto = {'tipo': nuevo, 'texto': t, 'pdf': n, 'cap': cap}
                if t.startswith('(*) '):
                    en_nota = True
                abierto['en_nota'] = en_nota
                bloques.append(abierto)
                if nuevo == 'verso':
                    abierto = None
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            if abierto is not None and abierto['tipo'] in ('p', 'verso') and abierto['texto'].endswith(FIN_NOTA):
                en_nota = False
            primera = False
            hubo_blanco = False
    # El bloque de la nota se cierra en el último párrafo que la contiene.
    for b in bloques:
        if b['tipo'] == 'cap':
            continue
        b['texto'] = limpiar(b['texto'])
        if b.get('en_nota'):
            b['tipo'] = 'nota'
            b['texto'] = re.sub(r'^\(\*\)\s*', '', b['texto'])
        elif b['tipo'] == 'h3' and re.search(r'LIBER|DOMINI', b['texto']):
            b['tipo'] = 'verso'                                    # inscripción latina: se deja como cita
        elif en_mayusculas(b['texto']):
            b['texto'] = frase(b['texto'])
    # Quitar duplicados exactos consecutivos del mismo capítulo (apertura del cap. VI repetida en la fuente).
    limpio: list[dict] = []
    for b in bloques:
        if b['tipo'] == 'p' and any(x['tipo'] == 'p' and x['texto'] == b['texto'] and x['cap'] == b['cap']
                                    for x in limpio[-4:]):
            continue
        limpio.append(b)
    bloques = limpio
    clave: dict[tuple[int, int], int] = {}
    for b in bloques:
        if b['tipo'] == 'cap':
            continue
        b['pag'] = clave.setdefault((b['pdf'], b['cap']), len(clave) + 1)
    return [b for b in bloques if b['tipo'] != 'cap']


def capitulos(bloques: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(ROMANOS):
        mios = [b for b in bloques if b['cap'] == i]
        out.append({'slug': f'capitulo-{i + 1}', 'titulo': f'{r}. {TITULOS[i]}', 'p0': mios[0]['pag'],
                    'p1': mios[-1]['pag'], 'pdf0': mios[0]['pdf'], 'pdf1': mios[-1]['pdf'],
                    'palabras': sum(len(b['texto'].split()) for b in mios if b['tipo'] != 'nota')})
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
    notas: list[str] = []
    for b in mios:
        pdf_de[b['pag']] = b['pdf']
        if b['tipo'] == 'nota':
            notas.append(f'<div class="nota">{esc(b["texto"])}</div>')
            continue
        etiqueta = 'h3' if b['tipo'] == 'h3' else 'p'
        clase = ' class="verso"' if b['tipo'] == 'verso' else ''
        por_pagina[b['pag']].append(f'<{etiqueta}{clase}>{esc(b["texto"])}</{etiqueta}>')
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == p0 else ''
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={pdf_de[n]}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    if notas:
        secciones[-1] = secciones[-1][:-len('</section>')] + (
            f'<details class="notas-capitulo"><summary>Nota al pie</summary>{"".join(notas)}</details></section>')
    anterior = caps[i - 1] if i else None
    siguiente = caps[i + 1] if i + 1 < len(caps) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior["slug"]}.html"><span>← Anterior</span>{esc(anterior["titulo"])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente["slug"]}.html"><span>Siguiente →</span>{esc(siguiente["titulo"])}</a>'
    nota = ('Sigmund Freud, «Psicopatología de la vida cotidiana» (1901), traducción de Luis López-Ballesteros, '
            'Biblioteca Nueva (edición electrónica «Freud total» 1.0). Texto digital del PDF, sin cotejar con el '
            'impreso: puede conservar erratas. Las páginas son de esta edición de lectura (un capítulo que empieza a '
            'mitad de página abre una nueva); cada una enlaza con su página del PDF. La única nota al pie de esta '
            'versión va plegada al final del capítulo XII y no se locuta.')
    mapa = json.dumps({str(n): f'{k["slug"]}.html' for k in caps for n in range(k['p0'], k['p1'] + 1)},
                      separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}#reading p.verso{margin:0 0 0 2.5em;font-style:italic}'
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}')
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


def entrada(caps: list[dict]) -> None:
    datos = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Obra de 1901 en que Freud analiza el olvido de nombres, los lapsus orales y de escritura, los '
                       'actos fallidos y los errores de la vida diaria como manifestaciones de motivos inconscientes. '
                       'Traducción de Luis López-Ballesteros (Biblioteca Nueva). Edición dividida en doce capítulos, '
                       'con voz. Texto digital del PDF.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c["slug"]}', 'title': c['titulo'], 'file': f'textos/{LIBRO}/{c["slug"]}.html',
                      'pages': [c['p0'], c['p1']]} for c in caps],
    }
    ENTRADA.parent.mkdir(parents=True, exist_ok=True)
    ENTRADA.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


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
            print(f"{c['titulo'][:48]:<48} pp.{c['p0']}-{c['p1']} (pdf {c['pdf0']}-{c['pdf1']}) {len(bs):>4} bloques "
                  f"{c['palabras']:>6} pal.")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c["slug"]}.html').write_text(construir(i, bloques, caps), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        entrada(caps)
    print('escritos', len(caps), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
