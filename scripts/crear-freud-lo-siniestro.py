#!/usr/bin/env python3
"""Crea la edición de lectura de «Lo siniestro» (1919) de Sigmund Freud.

Fuente: libros originales/freud-lo-siniestro.pdf (14 páginas de texto digital, edición Librodot tomada de las Obras
completas en la traducción castellana de Luis López-Ballesteros, Biblioteca Nueva; copia de la Universidad Complutense,
https://www.ucm.es/data/cont/docs/119-2014-02-23-Freud.LoSiniestro.pdf). Necesita `pdftotext` (poppler).

    python3 scripts/crear-freud-lo-siniestro.py             # escribe textos/freud-lo-siniestro/texto.html y
                                                            #   .revision/freud-lo-siniestro-entrada.json
    python3 scripts/crear-freud-lo-siniestro.py --resumen   # secciones y párrafos
    python3 scripts/crear-freud-lo-siniestro.py --volcar 3  # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-lo-siniestro.py --ids       # id del documento (para generar-audios)

Un solo documento con las secciones I, II y III como títulos (h3). Quedan fuera el encabezado corrido («Librodot · Lo
siniestro · Sigmund Freud»), los números de página y la línea de crédito final del PDF.
Correcciones (ver ERRATAS): «dispar torpidez» → «torpidez»; «vejo» → «viejo»; «del estudiantes» → «del estudiante»; «si elegirá» → «si elige»;
una laguna del texto digital se marca como «[lectura incierta: …]». Además: se quitan las llamadas «(*)» (el PDF no trae sus notas); «los siniestro» → «lo siniestro»; guiones de
inciso → raya; guiones de fin de renglón se unen.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import freud_corto as fc  # noqa: E402

NOMBRE_PDF = 'freud-lo-siniestro.pdf'
PDF = fc.RAIZ / 'libros originales' / NOMBRE_PDF
CACHE = fc.RAIZ / '.revision' / 'freud-lo-siniestro-dl' / 'layout.txt'
CFG = {
    'libro': 'freud-lo-siniestro', 'titulo': 'Lo siniestro', 'autoria': 'Sigmund Freud', 'anio': '1919',
    'pdf': NOMBRE_PDF, 'edicion': 'Traducción de Luis López-Ballesteros · Biblioteca Nueva',
    'descripcion': 'Ensayo de 1919 sobre lo «unheimlich»: lo espantoso que remite a lo familiar de antaño, el doble, el '
                   'complejo de castración y el retorno de lo reprimido, con ejemplos de Hoffmann y de la ficción. '
                   'Traducción de Luis López-Ballesteros (Biblioteca Nueva). Tres secciones, con voz. Texto digital del PDF.',
    'nota': 'Sigmund Freud, «Lo siniestro» (1919), traducción de Luis López-Ballesteros, Biblioteca Nueva (edición '
            'Librodot de las Obras completas). Texto digital del PDF, sin cotejar con el impreso: puede conservar '
            'erratas. Las páginas son las del PDF (14); cada una enlaza con su página original. Esta versión no trae '
            'las notas al pie: se omiten las llamadas «(*)».',
}
ROMANOS = ['I', 'II', 'III']
ERRATAS = [('por un vejo señor', 'por un viejo señor'),
           ('sentimiento de los siniestro', 'sentimiento de lo siniestro'),
           ('una particular dispar torpidez', 'una particular torpidez'),
           ('El horror del estudiantes', 'El horror del estudiante'),
           ('y si elegirá por escenario', 'y si elige por escenario'),
           # laguna del texto digital («que avanza de hallar en su bolsillo»): se señala, no se inventa
           ('un personaje singular que avanza de hallar', 'un personaje singular que avanza [lectura incierta: faltan '
            'palabras en el texto digital] de hallar')]


def paginas_pdf() -> list[list[str]]:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    if not CACHE.exists() or CACHE.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(CACHE)], check=True)
    return [p.split('\n') for p in CACHE.read_text(encoding='utf-8').split('\f')][:-1]


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s*\(\*\)', '', t)
    for mal, bien in ERRATAS:
        t = t.replace(mal, bien)
    t = fc.rayas(t)
    t = t.replace('f —en)', 'f -en)').replace('el 62- o', 'el 62— o').replace('el 62 — o', 'el 62— o').replace('número - dir', 'número —dir').replace('(2)-¿', '(2) — ¿')
    return t


def leer():
    bloques: list[dict] = []
    abierto = None
    for n, lineas in enumerate(paginas_pdf(), 1):
        util = [l for l in lineas if l.strip()]
        if not util:
            continue
        util = util[1:-1]                                   # encabezado corrido y número de página
        for l in util:
            t = l.strip()
            sangria = len(l) - len(l.lstrip())
            if t in ('Sigmund Freud', '1919') or t.startswith('CIX. LO SINIESTRO') or t.startswith('«Sigmund Freud: Obras'):
                continue
            if t in ROMANOS and sangria < 5:
                bloques.append({'tipo': 'h3', 'texto': t, 'pdf': n})
                abierto = None
            elif sangria >= 6 or abierto is None:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': n}
                bloques.append(abierto)
            else:
                abierto['texto'] = fc.unir(abierto['texto'], t)
    primero = True
    for b in bloques:
        if b['tipo'] == 'h3':
            continue
        b['texto'] = limpiar(b['texto'])
        if primero:
            b['texto'] = fc.minusculas_iniciales(b['texto'])
            primero = False
    return bloques, []


if __name__ == '__main__':
    fc.main(CFG, leer)
