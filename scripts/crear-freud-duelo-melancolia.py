#!/usr/bin/env python3
"""Crea la edición de lectura de «Duelo y melancolía» (1917 [1915]) de Sigmund Freud.

Fuente: libros originales/freud-duelo-y-melancolia.pdf (14 páginas de texto digital, edición Librodot de la traducción
de Amorrortu, ordenamiento de James Strachey; copia de archive.org: https://archive.org/details/sigmund-freud-duelo-y-melancolia).
Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-freud-duelo-melancolia.py             # escribe textos/freud-duelo-melancolia/texto.html y
                                                                #   .revision/freud-duelo-melancolia-entrada.json
    python3 scripts/crear-freud-duelo-melancolia.py --resumen   # bloques por página
    python3 scripts/crear-freud-duelo-melancolia.py --volcar 3  # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-duelo-melancolia.py --ids

El ensayo no trae secciones numeradas. Un solo documento: el ensayo, la «Nota introductoria» de James Strachey (nota 1
del PDF, sin su lista bibliográfica de ediciones) como sección final, y las notas 2–22 plegadas al final (no se leen);
sus llamadas «(n)» pasan a superíndice. Quedan fuera: carátula, encabezado corrido, números de página, la línea
«Standard Edition» y los enlaces «volver al texto».
Erratas del texto digital corregidas: ver ERRATAS.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import freud_corto as fc  # noqa: E402

NOMBRE_PDF = 'freud-duelo-y-melancolia.pdf'
PDF = fc.RAIZ / 'libros originales' / NOMBRE_PDF
CACHE = fc.RAIZ / '.revision' / 'freud-duelo-melancolia-dl' / 'layout.txt'
CFG = {
    'libro': 'freud-duelo-melancolia', 'titulo': 'Duelo y melancolía', 'autoria': 'Sigmund Freud', 'anio': '1917 [1915]',
    'pdf': NOMBRE_PDF, 'edicion': 'Traducción de Amorrortu · ordenamiento de James Strachey',
    'descripcion': 'Ensayo de 1917 (escrito en 1915) que compara el duelo normal con la melancolía: la pérdida del objeto, '
                   'la identificación del yo con el objeto perdido y la ambivalencia. Traducción de Amorrortu, con las notas '
                   'de James Strachey. Con voz. Texto digital del PDF.',
    'nota': 'Sigmund Freud, «Duelo y melancolía» (1917 [1915]), traducción de Amorrortu con ordenamiento de James '
            'Strachey (edición Librodot). Texto digital del PDF, sin cotejar con el impreso: puede conservar erratas. '
            'Las páginas son las del PDF; cada una enlaza con su página original. Las notas (superíndices) están '
            'plegadas al final; la «Nota introductoria» de Strachey cierra el texto.',
}
FIN = re.compile(r'[.?!:»…)\]"]\s*$')
ERRATAS = [
    ('conductanormal', 'conducta normal'), ('¿ales procesos', 'tales procesos'), ('podemos« adscribir', 'podemos adscribir'),
    ('padre de la borda primordial', 'padre de la horda primordial'), ('HamIet', 'Hamlet'), ('{KIagen}', '{Klagen}'),
]


def paginas_pdf() -> list[list[str]]:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    if not CACHE.exists() or CACHE.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(CACHE)], check=True)
    return [p.split('\n') for p in CACHE.read_text(encoding='utf-8').split('\f')][:-1]


def llamadas(t: str) -> str:
    """«duelo (2).» → «duelo⟦2⟧.» (llamada de nota); los paréntesis con texto («(P. ej., …)») se respetan."""
    return re.sub(r'\s?\((\d{1,2})\)', lambda m: f'⟦{m[1]}⟧', t)


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for mal, bien in ERRATAS:
        t = t.replace(mal, bien)
    t = re.sub(r'\[\s*\.\.\.\s*\]', '[…]', t)
    return fc.rayas(t)


def leer():
    paginas = paginas_pdf()
    cuerpo: list[dict] = []        # ensayo
    notas_txt: list[str] = []      # líneas de la sección «Notas:» (todas las páginas)
    en_notas = False
    for n, lineas in enumerate(paginas, 1):
        if n == 1:
            continue                                        # carátula
        util = [(i, l) for i, l in enumerate(lineas) if l.strip()]
        util = util[1:-1]                                   # encabezado corrido y número de página
        ultimo_i = None
        for i, l in util:
            t = l.strip()
            if t.startswith('«Trauer und Melancholie»'):
                continue
            if t == 'Notas:':
                en_notas = True
                continue
            if en_notas:
                notas_txt.append(t)
                continue
            salto = ultimo_i is None or i - ultimo_i > 1
            ultimo_i = i
            primero_de_pagina = not cuerpo or cuerpo[-1]['_pag'] != n
            if not cuerpo:
                cuerpo.append({'tipo': 'p', 'texto': t, 'pdf': n, '_pag': n})
            elif primero_de_pagina:
                prev = cuerpo[-1]['texto']
                if not FIN.search(prev) or t[:1].islower():
                    cuerpo[-1]['texto'] = fc.unir(prev, t)
                else:
                    cuerpo.append({'tipo': 'p', 'texto': t, 'pdf': n, '_pag': n})
                cuerpo[-1]['_pag'] = n
            elif salto:
                cuerpo.append({'tipo': 'p', 'texto': t, 'pdf': n, '_pag': n})
            else:
                cuerpo[-1]['texto'] = fc.unir(cuerpo[-1]['texto'], t)
    for b in cuerpo:
        b['texto'] = limpiar(llamadas(b['texto']))
    cuerpo[0]['texto'] = fc.minusculas_iniciales(cuerpo[0]['texto'])
    # Notas: «N texto … volver al texto»; la 1 es la Nota introductoria de Strachey.
    crudas: list[tuple[int, list[str]]] = []
    for t in notas_txt:
        m = re.match(r'^(\d{1,2}) (\S.*)$', t)
        esperado = len(crudas) + 1
        if m and int(m[1]) == esperado and not re.match(r'^\d{4} ', t) or (m and esperado == 1 and m[1] == '1'):
            crudas.append((int(m[1]), [m[2]]))
        else:
            crudas[-1][1].append(t)
    notas: list[tuple[int, str]] = []
    intro: list[dict] = []
    for k, ls in crudas:
        if k == 1 and ls[-1].strip() == 'James Strachey':
            ls = ls[:-1]
        if k == 1:
            parrafos: list[str] = []
            # sin la lista bibliográfica (hasta «… 1972 «Duelo y melancolía» … El mismo traductor.»)
            for i, l in enumerate(ls):
                if l.startswith('James Strachey'):
                    ls = ls[:i + 1]
                    break
            inicio = next(i for i, l in enumerate(ls) if l.startswith('Ernest Jones'))
            ls = ls[inicio:]
            actual = ''
            for l in ls:
                if not actual:
                    actual = l
                elif FIN.search(actual) and re.match(r'^[«A-ZÁÉÍÓÚÑ¿¡(]', l) and not l.startswith('James') \
                        and (actual.endswith('.') or actual.endswith(':')) and not re.search(r'págs?\.$|pág\.$|cit\.$', actual):
                    parrafos.append(actual)
                    actual = l
                else:
                    actual = fc.unir(actual, l)
            parrafos.append(actual)
            for p in parrafos:
                if p.startswith('James Strachey'):
                    continue
                intro.append({'tipo': 'p', 'texto': limpiar(re.sub(r'\s*James Strachey$', '', p))})
            continue
        t = ' '.join(ls)
        t = re.sub(r'\s*volver al texto\s*$', '', t)
        notas.append((k, limpiar(re.sub(r'\s+', ' ', t))))
    pdf_nota = max(b['pdf'] for b in cuerpo)
    bloques = [{k: v for k, v in b.items() if k != '_pag'} for b in cuerpo]
    bloques.append({'tipo': 'h3', 'texto': 'Nota introductoria de James Strachey', 'pdf': pdf_nota + 1})
    for b in intro:
        b['pdf'] = pdf_nota + 1
        bloques.append(b)
    return bloques, notas


if __name__ == '__main__':
    fc.main(CFG, leer)
