#!/usr/bin/env python3
"""Crea la edición de lectura de «El símbolo da que pensar» de Paul Ricoeur.

Texto: Conclusión de «La simbólica del mal» (1960), segundo libro de «Finitud y culpabilidad» (Philosophie de la
volonté II), que es la versión ampliada del ensayo «Le symbole donne à penser» (Esprit, julio-agosto de 1959).
Edición: Trotta, Madrid, 2004; traducción de Cristina de Peretti, Julio Díaz Galán y Carolina Meloni.
Fuente: archive.org, ítem «ricoeur-paul.-finitud-y-culpabilidad-2004» (descarga libre), guardado como
libros originales/ricoeur-p-2004-finitud-y-culpabilidad.pdf (495 págs. de PDF con OCR; el texto está en las
págs. impresas 481-490, que son las págs. 479-488 del PDF: pdf = impresa − 2). Necesita `pdftotext` (poppler).

    python3 -I scripts/crear-ricoeur.py              # escribe textos/ricoeur-simbolo-da-que-pensar.html y el catálogo
    python3 -I scripts/crear-ricoeur.py --volcar     # sólo muestra los bloques extraídos

Después: uv run --no-project --with edge-tts scripts/generar-audios.py ricoeur-simbolo-da-que-pensar

Quedan fuera los encabezados corridos, los folios y la nota al pie, que va plegada y no se lee en voz alta.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / 'libros originales' / 'ricoeur-p-2004-finitud-y-culpabilidad.pdf'
PDF_URL = '/libros%20originales/ricoeur-p-2004-finitud-y-culpabilidad.pdf'
LIBRO = 'ricoeur-simbolo-da-que-pensar'
ARCHIVO = f'textos/{LIBRO}.html'
TITULO = 'El símbolo da que pensar'
AUTORIA = 'Paul Ricoeur'
EDICION = ('Conclusión de «La simbólica del mal» (1960), en «Finitud y culpabilidad», Trotta, 2004; '
           'traducción de Cristina de Peretti, Julio Díaz Galán y Carolina Meloni')
PRIMERA, ULTIMA = 481, 490          # páginas impresas
DESFASE = 2                         # página del PDF = impresa − 2
SECCION = 'simbolos'
CACHE = RAIZ / '.revision' / 'ricoeur'
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'

ENCABEZADOS = {'EL SÍMBOLO DA QUE PENSAR', 'LOS «MITOS» DEL COMIENZO Y DEL FIN', 'CONCLUSIÓN'}
# Palabras compuestas que conservan el guion cuando el renglón termina en él.
COMPUESTOS = {'pseudo-histórico'}
# Correcciones de OCR (sobre el texto ya unido), comprobadas contra las imágenes de las páginas.
REPARACIONES = [
    ('fesnomenólogo', 'fenomenólogo'),
    ('mjthos', 'mythos'),
    ("por'su", 'por su'),
    ('todó', 'todo'),
    ('4 9.', '49.'),
    ('tnythos', 'mythos'),
    ('por*su', 'por su'),
    ('taute-góüco}', 'taute-górico?'),
    ('Esta es la aporía', 'Ésta es la aporía'),
    ('interpretación,...', 'interpretación, ...'),
]


def paginas() -> dict[int, list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for imp in range(PRIMERA, ULTIMA + 1):
        destino = CACHE / f'p{imp}.txt'
        if not destino.exists() or destino.stat().st_mtime < PDF.stat().st_mtime:
            subprocess.run(['pdftotext', '-f', str(imp - DESFASE), '-l', str(imp - DESFASE), '-layout',
                            str(PDF), str(destino)], check=True)
        out[imp] = destino.read_text(encoding='utf-8').split('\n')
    return out


def unir(a: str, b: str) -> str:
    a = a.rstrip()
    m = re.search(r'([\wÁÉÍÓÚÑÜáéíóúñü]+)-$', a)
    if m and b[:1].isalpha():
        sig = re.match(r'[\wÁÉÍÓÚÑÜáéíóúñü]+', b).group(0)
        if f'{m.group(1)}-{sig}'.lower() in COMPUESTOS:
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s+([,.;:!?»”)\]])(?!\.\.)', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    for a, b in REPARACIONES:
        t = t.replace(a, b)
    return t


def bloques() -> tuple[list[dict], list[dict]]:
    res: list[dict] = []
    notas: list[dict] = []
    cabeceras = {re.sub(r'\s+', '', e) for e in ENCABEZADOS}
    abierto = None
    for imp, lineas in paginas().items():
        for l in lineas:
            s = l.strip()
            if not s:
                if abierto and abierto['cita']:
                    abierto = None                         # una línea en blanco cierra la cita
                continue
            if re.fullmatch(r'\d{3}', s) or re.sub(r'\s+', '', s).upper() in cabeceras:
                continue                                   # folio, encabezado corrido y título de la conclusión
            m = re.match(r'(\d{1,2})\.\s{2,}(\S.*)$', s)
            if m and len(l) - len(l.lstrip()) <= 6:
                notas.append({'num': int(m.group(1)), 'texto': limpiar(m.group(2)), 'pag': imp})
                continue
            sangria = len(l) - len(l.lstrip())
            if abierto is not None and abierto['cita']:
                cita, nuevo = True, False                   # sigue la cita
            else:
                cita = sangria >= 6 and bool(res) and res[-1]['texto'].endswith(':')
                nuevo = abierto is None or cita or sangria >= 4
            if nuevo:
                abierto = {'tipo': 'p', 'texto': s, 'pag': imp, 'cita': cita}
                res.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], s)
    for b in res:
        b['texto'] = limpiar(b['texto'])
        b['texto'] = re.sub(r'\s*\.\s+1$', '.⁽1⁾', b['texto'])     # llamada de nota tras la cita
    return res, notas


def esc(t: str) -> str:
    return html.escape(t, quote=False)


def con_llamadas(t: str) -> str:
    return re.sub(r'⁽(\d+)⁾', r'<sup>\1</sup>', esc(t))


def construir(bs: list[dict], notas: list[dict]) -> str:
    # el primer bloque es «Al término…»: el título (h2) lo pone la plantilla
    por_pagina = {n: [] for n in range(PRIMERA, ULTIMA + 1)}
    for b in bs:
        clase = ' class="cita"' if b['cita'] else ''
        por_pagina[b['pag']].append(f'<p{clase}>{con_llamadas(b["texto"])}</p>')
    palabras = sum(len(re.sub(r'⁽\d+⁾', '', b['texto']).split()) for b in bs)
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(TITULO)}</h2>' if n == PRIMERA else ''
        pdf_n = n - DESFASE
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={pdf_n}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    if notas:
        lista = ''.join(f'<div class="nota"><b>{x["num"]}</b> {esc(x["texto"])} <small>(p. {x["pag"]})</small></div>'
                        for x in notas)
        secciones[PRIMERA_NOTA - PRIMERA] = secciones[PRIMERA_NOTA - PRIMERA][:-len('</section>')] + (
            f'<details class="notas-capitulo"><summary>Notas ({len(notas)})</summary>{lista}</details></section>')
    nota = ('Paul Ricoeur, «El símbolo da que pensar»: conclusión de «La simbólica del mal» (1960), segundo libro de '
            '«Finitud y culpabilidad», que amplía el ensayo «Le symbole donne à penser» (Esprit, 1959). Trotta, '
            'Madrid, 2004; traducción de Cristina de Peretti, Julio Díaz Galán y Carolina Meloni. Texto del PDF '
            'con OCR (archive.org), revisado contra las páginas y sin cotejar con el impreso. Los números de página '
            'son los del libro impreso. La nota al pie va plegada y no se lee en voz alta.')
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.nota small{opacity:.7}'
        '#reading p.cita{margin:0 0 1em 2em;font-size:.95em}')
    mapa = json.dumps({str(n): f'{LIBRO}.html' for n in range(PRIMERA, ULTIMA + 1)}, separators=(',', ':'))
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', LIBRO).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    toc = (f'<ul class="toc"><li><a class="toc-heading" href="#p{PRIMERA}" aria-current="page">{esc(TITULO)} '
           f'<small>{PRIMERA}</small></a></li></ul>')
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(TITULO)} · {AUTORIA}</title>
<style>
{css}
</style><link rel="stylesheet" href="../lector.css?v=3"><link rel="manifest" href="../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../icon-192.png"><link rel="apple-touch-icon" href="../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../audio/" id="top" data-document-id="{LIBRO}"><header data-reader-header></header><aside aria-label="Índice del texto"><h2>ÍNDICE</h2><nav aria-label="Contenido">{toc}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{PRIMERA}" max="{ULTIMA}" placeholder="{PRIMERA}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{AUTORIA}</div><h1>{esc(TITULO)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {PRIMERA}–{ULTIMA}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{PRIMERA}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{PRIMERA}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><div class="footer-links"><a href="../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../lector.js?v=3"></script></body></html>
'''


PRIMERA_NOTA = 485


def catalogo():
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    entrada = {
        'id': LIBRO,
        'title': TITULO,
        'author': AUTORIA,
        'file': ARCHIVO,
        'pdf': 'libros originales/ricoeur-p-2004-finitud-y-culpabilidad.pdf',
        'description': 'Conclusión de «La simbólica del mal» (1960): el símbolo da, pero da que pensar. De la '
                       'segunda ingenuidad al círculo hermenéutico («hay que comprender para creer y creer para '
                       'comprender») y a la apuesta por una filosofía a partir de los símbolos. Versión ampliada '
                       'del ensayo de 1959. Traducción de Cristina de Peretti, Julio Díaz Galán y Carolina Meloni '
                       '(Trotta, 2004). Texto del PDF con OCR revisado, con voz y la nota plegada.',
        'section': SECCION,
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    bs, notas = bloques()
    if '--volcar' in sys.argv:
        for b in bs:
            print(f"[p{b['pag']}{' cita' if b['cita'] else ''}] {b['texto']}\n")
        for x in notas:
            print(f"[nota {x['num']}] {x['texto']}")
        return
    (RAIZ / ARCHIVO).write_text(construir(bs, notas), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo()
    print('escrito', ARCHIVO, f'({len(bs)} bloques, {len(notas)} notas)')


if __name__ == '__main__':
    main()
