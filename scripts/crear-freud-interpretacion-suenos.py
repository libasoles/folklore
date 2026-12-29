#!/usr/bin/env python3
"""Crea la edición de lectura de «La interpretación de los sueños» de Sigmund Freud (1900).

Fuente: libros originales/freud-la-interpretacion-de-los-suenos.pdf (362 páginas de texto digital, a una columna,
traducción castellana de Luis López-Ballesteros; copia de elortiba.org / archive.org). Necesita `pdftotext`
(poppler) y sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-freud-interpretacion-suenos.py             # escribe textos/freud-interpretacion-suenos/*.html
    python3 scripts/crear-freud-interpretacion-suenos.py --resumen   # sólo muestra capítulos, partes y palabras
    python3 scripts/crear-freud-interpretacion-suenos.py --volcar 14 # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-interpretacion-suenos.py --ids       # ids de los capítulos/partes (para los audios)

Nunca toca catalogo.json: la entrada del catálogo se escribe en .revision/freud-interpretacion-suenos-entrada.json
(opción --sin-catalogo aceptada por compatibilidad con crear-freud.py).

Estructura: «Prólogos» (pp. 4–9, ocho prólogos) y los siete capítulos del libro (pp. 10–362). Los capítulos de más
de ~10 000 palabras (más de una hora de voz) se dividen en partes, preferentemente en los títulos numerados de
sección (1), 2)…) del libro. Las «páginas» de lectura son propias de la edición: una por (página del PDF, parte).

Quedan fuera: carátula (p. 1), índice (pp. 2–3), encabezado corrido y número de página. Esta copia no trae las notas
al pie ni el índice bibliográfico del libro impreso (aparecen sólo restos como « .» tras una llamada).

Erratas del texto digital corregidas (ver CORRECCIONES): se documentan en el diccionario de abajo.
"""
from __future__ import annotations

import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_PDF = 'freud-la-interpretacion-de-los-suenos.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-interpretacion-suenos'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / LIBRO
ENTRADA = RAIZ / '.revision' / f'{LIBRO}-entrada.json'
TITULO_LIBRO = 'La interpretación de los sueños'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de Luis López-Ballesteros · Biblioteca Nueva'
SECCION = 'psicologia'
ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII']
MAX_PALABRAS = 9500       # objetivo por parte (≈ una hora de voz); sólo se divide si el capítulo pasa de LIMITE
LIMITE = 11500
PRIMERA_PAGINA = 4        # carátula (1) e índice (2–3) quedan fuera
SOLO_NUM = re.compile(r'\d+')
CABECERAS = ('LA INTERPRETACIÓN DE LOS SUEÑOS', 'SIGMUND FREUD')
SUBTITULOS_EJEMPLO = re.compile(r'^[a-d]\)\s+[A-ZÁÉÍÓÚ¿¡]')

# Erratas evidentes del texto digital → lectura correcta (documentadas aquí; sólo si aparecen).
CORRECCIONES = [
    ('peculiaridade s', 'peculiaridades'), ('fuí ', 'fui '), ('fué ', 'fue '),
    ('Hildebrandt (pág. ll)', 'Hildebrandt (pág. 11)'), ("'iAh!", "'¡Ah!"),
]


# ───────────────────────────── lectura del PDF ─────────────────────────────

def paginas_pdf() -> list[list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'layout.txt'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(cache)], check=True, stderr=subprocess.DEVNULL)
    return [p.split('\n') for p in cache.read_text(encoding='utf-8').split('\f')][:-1]


def unir(a: str, b: str) -> str:
    """Une dos renglones: guion de palabra al final (super-yo se conserva), raya al final → espacio."""
    a = a.rstrip()
    if re.search(r'\s-$', a):
        return a + ' ' + b
    m = re.search(r'([^\W\d_]+)-$', a)
    if m and b[:1].islower():
        return a + b if m.group(1).lower() in ('super', 'pre', 'inter') and False else a[:-1] + b
    return a + ' ' + b


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for mal, bien in CORRECCIONES:
        t = t.replace(mal, bien)
    t = re.sub(r'-{2,}', '—', t)
    t = re.sub(r'(?<=\s)-(?=\S)', '—', t)                  # raya de inciso: «palabras -casi siempre…»
    t = re.sub(r'(?<=\S)-(?=[\s,.;:)»])', '—', t)          # …«psiquíatras-, no»
    t = re.sub(r'\s—\s', ' — ', t)
    t = re.sub(r'\s+-\s+', ' — ', t)
    t = re.sub(r'(\S)\s+—(?=\S)', r'\1 —', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])—(?=\S)', '— ', t)
    t = re.sub(r'(?<=[a-zA-Z])\.\s+\.(?=\s|$)', '.', t)    # «etc. .»
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)                # «reposo .» → «reposo.»
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    return t


def minusculas_iniciales(t: str) -> str:
    m = re.match(r'([A-ZÁÉÍÓÚÑ]{2,})(\s+[a-záéíóúñ«¿¡])', t)
    return m.group(1).capitalize() + t[m.end(1):] if m else t


def lineas_del_libro() -> list[dict]:
    """Flujo de líneas útiles [{pdf, indent, texto, blanco_antes}] sin cabeceras ni números de página."""
    out = []
    for n, lineas in enumerate(paginas_pdf(), 1):
        if n < PRIMERA_PAGINA:
            continue
        antes = True
        for l in lineas:
            t = l.strip()
            if not t:
                antes = True
                continue
            if t in CABECERAS or set(t) == {'_'} or SOLO_NUM.fullmatch(t):
                continue
            out.append({'pdf': n, 'indent': len(l) - len(l.lstrip()), 'texto': t, 'blanco_antes': antes})
            antes = False
    return out


def bloques_del_libro() -> list[dict]:
    """Bloques [{tipo: cap|h3|sub|p|verso, texto, pdf, cap}] en orden de lectura; 'cap' abre un capítulo (0 = prólogos)."""
    L = lineas_del_libro()
    bloques: list[dict] = []
    cap = 0
    esperado = 1
    abierto = None
    i = 0
    en_prologos = True
    while i < len(L):
        l = L[i]
        t, ind = l['texto'], l['indent']
        m = re.match(r'Cap[ií]tulo\s+([IVX]+):\s*(.*)$', t)
        if m and ind < 40 and l['blanco_antes']:
            cap += 1
            if ROMANOS[cap - 1] != m.group(1):
                raise SystemExit(f'Capítulo fuera de orden en p. {l["pdf"]}: {t}')
            titulo = m.group(2)
            while i + 1 < len(L) and not L[i + 1]['blanco_antes'] and L[i + 1]['indent'] >= 10:
                i += 1
                titulo += ' ' + L[i]['texto']
            bloques.append({'tipo': 'cap', 'texto': limpiar(titulo), 'pdf': l['pdf'], 'cap': cap})
            esperado, abierto, en_prologos = 1, None, False
            i += 1
            continue
        m = re.match(r'(\d{1,2})\)\s+(\S.*)$', t)
        if m and l['blanco_antes'] and int(m.group(1)) == esperado and len(t) < 120:
            titulo = m.group(2)
            while i + 1 < len(L) and not L[i + 1]['blanco_antes'] and L[i + 1]['indent'] >= 10 and len(L[i + 1]['texto']) < 80:
                i += 1
                titulo += ' ' + L[i]['texto']
            titulo = limpiar(titulo).rstrip('.')
            bloques.append({'tipo': 'h3', 'texto': titulo if en_prologos else f'{esperado}. {titulo}',
                            'pdf': l['pdf'], 'cap': cap})
            esperado += 1
            abierto = None
            i += 1
            continue
        if cap == 0 and not bloques:
            i += 1                                             # título del libro antes del primer prólogo
            continue
        if ind >= 20 and l['blanco_antes'] and SUBTITULOS_EJEMPLO.match(t) and len(t) < 90 and cap == 1:
            bloques.append({'tipo': 'sub', 'texto': limpiar(t), 'pdf': l['pdf'], 'cap': cap})
            abierto = None
            i += 1
            continue
        sig = L[i + 1] if i + 1 < len(L) else None
        con_sangria = 5 <= ind <= 12
        if con_sangria and len(t) < 74 and not t.endswith(':') and sig and (sig['indent'] >= 5 and sig['indent'] <= 12 or sig['blanco_antes']):
            bloques.append({'tipo': 'verso', 'texto': t, 'pdf': l['pdf'], 'cap': cap})
            abierto = None
        elif con_sangria or abierto is None:
            abierto = {'tipo': 'p', 'texto': t, 'pdf': l['pdf'], 'cap': cap}
            bloques.append(abierto)
        else:
            abierto['texto'] = unir(abierto['texto'], t)
        i += 1
    primero = set()
    for b in bloques:
        if b['tipo'] in ('p', 'verso', 'h3', 'sub'):
            b['texto'] = limpiar(b['texto'])
            if b['tipo'] == 'p' and b['cap'] not in primero:
                primero.add(b['cap'])
                b['texto'] = minusculas_iniciales(b['texto'])
    return bloques


NOMBRES_CAP = {}


def capitulos(bloques: list[dict]) -> list[dict]:
    """Capítulos y partes: [{slug, titulo, h2, cap, parte, partes, bloques, p0, p1, palabras}] con páginas de lectura."""
    por_cap: dict[int, list[dict]] = {}
    for b in bloques:
        if b['tipo'] == 'cap':
            NOMBRES_CAP[b['cap']] = b['texto']
        else:
            por_cap.setdefault(b['cap'], []).append(b)
    partes_todas = []
    for c in sorted(por_cap):
        bs = por_cap[c]
        pal = lambda x: len(x['texto'].split())
        total = sum(pal(b) for b in bs)
        n = 1 if total <= LIMITE else math.ceil(total / MAX_PALABRAS)
        cortes = [0]
        if n > 1:
            acum, a = [], 0
            for b in bs:
                acum.append(a)
                a += pal(b)
            for k in range(1, n):
                ideal = total * k / n
                cand = [j for j, b in enumerate(bs) if b['tipo'] == 'h3' and j > cortes[-1]
                        and abs(acum[j] - ideal) <= total / n * 0.3]
                if cand:
                    j = min(cand, key=lambda j: abs(acum[j] - ideal))
                else:
                    j = min((j for j in range(cortes[-1] + 1, len(bs)) if bs[j]['tipo'] in ('p', 'h3')),
                            key=lambda j: abs(acum[j] - ideal))
                cortes.append(j)
        cortes.append(len(bs))
        for k in range(n):
            trozo = bs[cortes[k]:cortes[k + 1]]
            seccion = ''
            for b in reversed(bs[:cortes[k + 1]]):
                if b['tipo'] == 'h3':
                    seccion = b['texto']
                    break
            empieza_seccion = trozo[0]['tipo'] == 'h3'
            partes_todas.append({'cap': c, 'parte': k + 1, 'partes': n, 'bloques': trozo, 'seccion': seccion,
                                 'empieza_seccion': empieza_seccion,
                                 'palabras': sum(pal(b) for b in trozo)})
    clave: dict[tuple[int, int], int] = {}
    out = []
    for p in partes_todas:
        c, k, n = p['cap'], p['parte'], p['partes']
        if c == 0:
            p['slug'], p['titulo'], p['h2'] = 'prologos', 'Prólogos', 'Prólogos'
        else:
            rom, nombre = ROMANOS[c - 1], NOMBRES_CAP[c]
            p['slug'] = f'capitulo-{c}' if n == 1 else f'capitulo-{c}-parte-{k}'
            p['h2'] = f'Capítulo {rom}: {nombre}' + (f' (parte {k})' if n > 1 and k > 1 else '')
            if n == 1 or k == 1:
                p['titulo'] = f'Capítulo {rom} · {nombre}'
            else:
                tit = re.sub(r'^\d+\.\s*', '', p['seccion'])
                p['titulo'] = f'Capítulo {rom}, parte {k} · ' + (tit if p['empieza_seccion'] else tit + ' (cont.)')
            if n > 1 and k == 1:
                p['titulo'] = f'Capítulo {rom}, parte 1 · {nombre}'
        for b in p['bloques']:
            b['pag'] = clave.setdefault((b['pdf'], p['slug']), len(clave) + 1)
        p['p0'], p['p1'] = p['bloques'][0]['pag'], p['bloques'][-1]['pag']
        out.append(p)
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


def construir(i: int, caps: list[dict]) -> str:
    c = caps[i]
    slug, titulo, p0, p1 = c['slug'], c['titulo'], c['p0'], c['p1']
    doc_id = f'{LIBRO}-{slug}'
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    pdf_de: dict[int, int] = {}
    for b in c['bloques']:
        pdf_de[b['pag']] = b['pdf']
        if b['tipo'] == 'h3':
            marca = f'<h3>{esc(b["texto"])}</h3>'
        elif b['tipo'] == 'sub':
            marca = f'<h3 class="sub">{esc(b["texto"])}</h3>'
        else:
            clase = ' class="verso"' if b['tipo'] == 'verso' else ''
            marca = f'<p{clase}>{esc(b["texto"])}</p>'
        por_pagina[b['pag']].append(marca)
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(c["h2"])}</h2>' if n == p0 else ''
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
    nota = ('Sigmund Freud, «La interpretación de los sueños» (1900), traducción de Luis López-Ballesteros, Biblioteca '
            'Nueva. Texto digital del PDF, sin cotejar con el impreso: puede conservar erratas. Esta copia no trae las '
            'notas al pie ni el índice bibliográfico. Los capítulos largos se dividen en partes. Las páginas son de '
            'esta edición de lectura (cada parte abre las suyas); cada una enlaza con su página del PDF.')
    mapa = json.dumps({str(n): f'{k["slug"]}.html' for k in caps for n in range(k['p0'], k['p1'] + 1)},
                      separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}#reading p.verso{margin:0 0 0 2.5em;font-style:italic}'
        '.page h3.sub{font-size:22px;margin:26px 0 16px;font-style:italic}')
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
    """Escribe la entrada del catálogo en .revision/ (catalogo.json lo mezcla quien coordina)."""
    e = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'La obra fundadora del psicoanálisis (1900): el método de interpretación de los sueños, el sueño '
                       'como realización de deseos, la elaboración onírica y la psicología de los procesos oníricos. '
                       'Traducción de Luis López-Ballesteros (Biblioteca Nueva). Ocho prólogos y siete capítulos, '
                       'divididos en partes de cerca de una hora, con voz. Texto digital del PDF, sin notas al pie.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c["slug"]}', 'title': c['titulo'], 'file': f'textos/{LIBRO}/{c["slug"]}.html',
                      'pages': [c['p0'], c['p1']]} for c in caps],
    }
    ENTRADA.parent.mkdir(parents=True, exist_ok=True)
    ENTRADA.write_text(json.dumps(e, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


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
            print(f"{c['slug']:<22} pp.{c['p0']:>3}-{c['p1']:<3} {len(c['bloques']):>4} bloques {c['palabras']:>6} pal.  {c['titulo']}")
        print('total', sum(c['palabras'] for c in caps), 'palabras')
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c["slug"]}.html').write_text(construir(i, caps), encoding='utf-8')
    entrada(caps)
    print('escritos', len(caps), 'archivos en', SALIDA, '· entrada en', ENTRADA)


if __name__ == '__main__':
    main()
