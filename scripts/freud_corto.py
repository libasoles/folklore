"""Utilidades comunes de los ensayos cortos de Freud (un solo documento, sin capítulos separados).

Lo usan crear-freud-duelo-melancolia.py, crear-freud-lo-siniestro.py y crear-freud-por-que-la-guerra.py.
Sólo biblioteca estándar. Cada script extrae del PDF una lista de bloques

    {'tipo': 'h3' | 'p' | 'verso', 'texto': str, 'pdf': int}   (pdf = página del PDF donde empieza el bloque)

y una lista de notas [(número, texto)]; aquí se genera el HTML (plantillas de scripts/plantilla/), la entrada del
catálogo (sólo a .revision/<LIBRO>-entrada.json, nunca a catalogo.json) y la línea de comandos común:
--resumen, --volcar N, --ids, --sin-catalogo.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'


def esc(t: str) -> str:
    return html.escape(t, quote=False)


def unir(a: str, b: str) -> str:
    """Une dos renglones: guion de palabra al final → se pega («espan- toso»); raya al final → espacio."""
    a = a.rstrip()
    if re.search(r'\s-$', a):
        return a + ' ' + b
    m = re.search(r'\s-\S[^-]{0,60}-$', a)           # «…término especial -unheimlich-» / «Coppola -el arenero-»: cierre de raya
    if m:
        return a + ' ' + b
    if re.search(r'[^\W\d_]-$', a) and b[:1].islower():
        return a[:-1] + b
    return a + ' ' + b


def rayas(t: str) -> str:
    """Raya de inciso escrita como guion: «venero -quien…» / «ilusión- me» → —."""
    t = re.sub(r'(?<=\s)-(?=[^\s\d])', '—', t)
    t = re.sub(r'(?<=[^\s\d(])-(?=[\s,.;:)])', '—', t)
    t = re.sub(r'\s+—\s+', ' — ', t)
    t = re.sub(r'(\S)\s+—(?=\S)', r'\1 —', t)
    t = re.sub(r'(?<=[a-záéíóúñ.,;:?!»)])— ', '— ', t)
    t = re.sub(r'\s+([,.;:!?»)])', r'\1', t)
    t = re.sub(r'([¿¡«(])\s+', r'\1', t)
    return t


def minusculas_iniciales(t: str) -> str:
    """Apertura en versalitas («EL psicoanalista», «TRAS servirnos»): sólo la primera palabra queda en mayúscula."""
    m = re.match(r'([A-ZÁÉÍÓÚÑ]{2,})(\s+[a-záéíóúñ«¿¡])', t)
    return m.group(1).capitalize() + t[m.end(1):] if m else t


# ───────────────────────────── HTML ─────────────────────────────

def paginas_de_lectura(bloques: list[dict]) -> list[int]:
    """Páginas de lectura: una por página del PDF donde empieza algún bloque, numeradas desde 1."""
    out: list[int] = []
    for b in bloques:
        if b['pdf'] not in out:
            out.append(b['pdf'])
    return out


def construir(cfg: dict, bloques: list[dict], notas: list[tuple[int, str]]) -> str:
    libro, titulo = cfg['libro'], cfg['titulo']
    pdf_url = '/libros%20originales/' + cfg['pdf'].replace(' ', '%20')
    orden = paginas_de_lectura(bloques)
    num = {p: i + 1 for i, p in enumerate(orden)}
    por_pagina: dict[int, list[str]] = {n: [] for n in num.values()}
    toc = []
    nsec = 0
    for b in bloques:
        n = num[b['pdf']]
        if b['tipo'] == 'h3':
            nsec += 1
            por_pagina[n].append(f'<h3 id="s{nsec}">{esc(b["texto"])}</h3>')
            toc.append((b['texto'], n, nsec))
        elif b['tipo'] == 'verso':
            por_pagina[n].append(f'<p class="verso">{b["html"]}</p>')
        else:
            por_pagina[n].append(f'<p>{b["html"]}</p>')
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == 1 else ''
        pdf = orden[n - 1]
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{pdf_url}#page={pdf}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    if notas:
        lista = ''.join(f'<div class="nota" id="nota-{k}"><sup>{k}</sup> {esc(t)} <a href="#ref-{k}">↩</a></div>'
                        for k, t in notas)
        secciones.append(f'<section class="page" id="notas" data-page="{len(orden) + 1}"><details class="notas-capitulo">'
                         f'<summary>Notas ({len(notas)})</summary>{lista}</details></section>')
    npag = len(orden)
    palabras = sum(len(re.sub(r'<[^>]+>', '', b['html']).split()) for b in bloques if b['tipo'] != 'h3')
    items = [f'<li><a class="toc-heading" href="#p1" aria-current="page">{esc(titulo)} <small>1</small></a></li>']
    for t, n, k in toc:
        items.append(f'<li><a class="toc-heading" href="#s{k}">{esc(cfg.get("etiqueta_seccion", "Sección") + " " + t if re.fullmatch(r"[IVX]+", t) else t)} '
                     f'<small>{n}</small></a></li>')
    if notas:
        items.append('<li><a class="toc-heading" href="#notas">Notas</a></li>')
    indice = f'<ul class="toc">{"".join(items)}</ul>'
    mapa = json.dumps({str(n): 'texto.html' for n in range(1, npag + 1)}, separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n#reading p.verso{margin:0 0 0 2.5em;font-style:italic}.notas-capitulo{font:14px/1.65 -apple-system,BlinkMacSystemFont,'
        '"Segoe UI",sans-serif;color:var(--muted);border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}'
        '.notas-capitulo summary{cursor:pointer;font-weight:600}.nota{margin:10px 0}sup a{text-decoration:none}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{libro}-prefs') \
        .replace('@ID@', libro).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{libro}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {esc(cfg['autoria'])}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{libro}"><header data-reader-header></header><aside aria-label="Índice del texto"><h2>ÍNDICE</h2><nav aria-label="Contenido">{indice}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="1" max="{npag}" placeholder="1" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{esc(titulo)} · {esc(cfg['autoria'])}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{esc(cfg['autoria'])} · {esc(cfg['anio'])}</div><h1>{esc(titulo)}</h1><p class="author">{esc(cfg['autoria'])} · {esc(cfg['edicion'])}</p><div class="meta"><span>PÁGINAS 1–{npag}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p1">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p1">Continuar leyendo →</a></section><div class="note">{esc(cfg['nota'])}</div><article id="reading">{"".join(secciones)}</article><footer><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def entrada(cfg: dict) -> dict:
    return {'id': cfg['libro'], 'title': cfg['titulo'], 'author': cfg['autoria'],
            'file': f'textos/{cfg["libro"]}/texto.html', 'pdf': f'libros originales/{cfg["pdf"]}',
            'description': cfg['descripcion'], 'section': 'psicologia'}


def preparar(bloques: list[dict]) -> list[dict]:
    """Escapa el texto de cada bloque y convierte las llamadas de nota «⟦n⟧» en <sup> con enlace."""
    for b in bloques:
        h = esc(b['texto'])
        h = re.sub(r'⟦(\d+)⟧', lambda m: f'<sup><a id="ref-{m[1]}" href="#nota-{m[1]}">{m[1]}</a></sup>', h)
        b['html'] = h
    return bloques


def main(cfg: dict, leer) -> None:
    """leer() → (bloques, notas). Línea de comandos común."""
    bloques, notas = leer()
    preparar(bloques)
    if '--ids' in sys.argv:
        print(cfg['libro'])
        return
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pdf'] == n:
                print(f"[{b['tipo']}] {b['texto']}\n")
        if n == max(b['pdf'] for b in bloques):
            for k, t in notas:
                print(f'[nota {k}] {t}\n')
        return
    if '--resumen' in sys.argv:
        orden = paginas_de_lectura(bloques)
        print(f"{cfg['titulo']}: {len(bloques)} bloques, {len(orden)} páginas de lectura, {len(notas)} notas, "
              f"{sum(len(b['texto'].split()) for b in bloques)} palabras")
        for b in bloques:
            if b['tipo'] == 'h3':
                print(f"  sección «{b['texto']}» (pdf p. {b['pdf']})")
        for p in orden:
            mios = [b for b in bloques if b['pdf'] == p]
            print(f'  pdf p.{p:>3}: {len(mios):>3} bloques, {sum(len(b["texto"].split()) for b in mios):>5} pal.')
        return
    salida = RAIZ / 'textos' / cfg['libro']
    salida.mkdir(parents=True, exist_ok=True)
    (salida / 'texto.html').write_text(construir(cfg, bloques, notas), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        pass  # la entrada sólo se escribe en .revision/ (el coordinador la mezcla en catalogo.json)
    ruta = RAIZ / '.revision' / f'{cfg["libro"]}-entrada.json'
    ruta.write_text(json.dumps(entrada(cfg), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('escrito', salida / 'texto.html', 'y', ruta)
