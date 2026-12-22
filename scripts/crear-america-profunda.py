#!/usr/bin/env python3
"""Crea la edición de lectura de «América Profunda» (actas del Coloquio, Simposio y Foro, México 2003).

Fuente: libros originales/America_profunda-Rodolfo_Kusch.pdf (PRATEC / CEDI, Lima 2007; texto digital de 342
páginas, a dos columnas). Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-america-profunda.py              # escribe textos/america-profunda/*.html
    python3 scripts/crear-america-profunda.py --resumen    # sólo muestra capítulos y párrafos
    python3 scripts/crear-america-profunda.py --volcar 24  # párrafos extraídos de una página del PDF

Después, regenerar los audios de cada capítulo:
    python3 scripts/crear-america-profunda.py --ids        # lista los identificadores
    uv run --no-project --with edge-tts scripts/generar-audios.py america-profunda-primera-sesion

Quedan fuera: carátula, créditos, índice y el directorio de participantes (pp. 337–342, con datos de contacto).
"""
from __future__ import annotations

import collections
import html
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / 'libros originales' / 'America_profunda-Rodolfo_Kusch.pdf'
PDF_URL = '/libros%20originales/America_profunda-Rodolfo_Kusch.pdf'
SALIDA = RAIZ / 'textos' / 'america-profunda'
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'america-profunda'
LIBRO = 'america-profunda'
TITULO_LIBRO = 'América Profunda'
SUBTITULO = 'Relatorías, conclusiones y acuerdos del Coloquio, Simposio y Foro (México, 2003)'
AUTORIA = 'PRATEC · CEDI'

# (archivo, título del capítulo, grupo del índice, página inicial, página final, título de portada del PDF o None)
# Los títulos que el PDF imprime en grande se reemplazan por el <h2> del capítulo.
CAPITULOS = [
    ('presentacion-introduccion', 'Presentación e Introducción', 'Presentación', 5, 18),
    ('coloquio-inauguracion', 'Inauguración', 'Coloquio', 19, 22),
    ('coloquio-primera-sesion', 'Primera sesión: Quiénes somos', 'Coloquio', 23, 59),
    ('coloquio-segunda-sesion', 'Segunda sesión: Qué tenemos en común', 'Coloquio', 60, 89),
    ('coloquio-tercera-sesion', 'Tercera sesión: Nuestros sueños', 'Coloquio', 90, 132),
    ('coloquio-cuarta-sesion', 'Cuarta sesión: El sentido de nuestras luchas', 'Coloquio', 133, 148),
    ('simposio-inauguracion', 'Inauguración', 'Simposio', 149, 152),
    ('simposio-primera-sesion', 'Primera sesión: La buena vida, pluralismo radical', 'Simposio', 153, 185),
    ('simposio-segunda-sesion', 'Segunda sesión: La convivencia, sistemas normativos', 'Simposio', 186, 219),
    ('simposio-tercera-sesion', 'Tercera sesión: El diálogo entre los diferentes, los acuerdos', 'Simposio', 220, 255),
    ('simposio-cuarta-sesion', 'Cuarta sesión: La transición, ¿democracia?', 'Simposio', 256, 281),
    ('simposio-sur-profundo', 'Sesión especial: El Sur profundo', 'Simposio', 282, 295),
    ('simposio-sesion-plenaria', 'Sesión plenaria: Conferencia, evaluación', 'Simposio', 296, 310),
    ('foro', 'Intervenciones, Manifiesto y Palabras finales', 'Foro', 311, 325),
    ('acuerdos', 'Los acuerdos', 'Acuerdos y apéndice', 326, 332),
    ('apendice-marco-conceptual', 'Apéndice: El marco conceptual', 'Acuerdos y apéndice', 333, 336),
]
# Títulos grandes que el PDF imprime al comienzo de una sección (se descartan del cuerpo: los reemplaza el <h2>).
PORTADAS = {5, 9, 19, 23, 60, 90, 133, 149, 153, 186, 220, 256, 282, 296, 311, 326, 333}
# Subtítulos de cuerpo que aparecen en grande (líneas con h ≥ 15): se conservan como <h3>.
LIMITE_ENCABEZADO = 14.4
SALTAR = {7, 8}   # índice impreso: lo reemplaza el índice lateral

SUBTITULO_DE_SESION = re.compile(
    r'^(?:\(\d+ (?:y \d+ )?de \w+(?: de \d{4})?[,)].*|\(\d+ de \w+\)|Antiguo Colegio de San Ildefonso, México, DF\)|'
    r'México, DF\)|\(Basado en la convocatoria original\))$')
FIN_DE_ORACION = re.compile(r'[.!?…:;»”"\')\]]\s*$')
NOMBRE_DE_HABLANTE = re.compile(
    r'^((?:[A-ZÁÉÍÓÚÑÜ] ?[A-ZÁÉÍÓÚÑÜ]{2,}\.?(?: y| de| del| la| van| von| Del| De)? ?){1,6})(\([^)]{1,40}\))?\s*:\s*')


# ───────────────────────────── lectura del PDF ─────────────────────────────

def bbox() -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'bbox.html'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(PDF), str(cache)], check=True)
    return cache.read_text(encoding='utf-8')


def lineas_por_pagina() -> dict[int, list[dict]]:
    """Líneas de cada página. Una línea del PDF que cruza el medianil (dos columnas pegadas) se parte en dos."""
    out: dict[int, list[dict]] = {}
    for n, pg in enumerate(re.split(r'<page ', bbox())[1:], 1):
        ls = []
        cuerpo = [(float(a), float(c)) for a, c, y in re.findall(
            r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)"', pg) if False] or []
        xs = [(float(m[0]), float(m[2])) for m in re.findall(
            r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">', pg) if 56 <= float(m[1]) <= 625]
        centro = (min(x[0] for x in xs) + max(x[1] for x in xs)) / 2 if xs else 0
        for bi, b in enumerate(re.finditer(r'<block [^>]*>(.*?)</block>', pg, re.S)):
            for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>',
                                 b.group(1), re.S):
                x0, y0, x1, y1 = (float(v) for v in m.groups()[:4])
                palabras = [(float(a), float(c), html.unescape(w)) for a, c, w in
                            re.findall(r'<word xMin="([\d.]+)" yMin="[\d.]+" xMax="([\d.]+)" yMax="[\d.]+">([^<]*)</word>',
                                       m.group(5))]
                grupos = [[palabras[0]]] if palabras else []
                for w in palabras[1:]:
                    if w[0] - grupos[-1][-1][1] > 9 and grupos[-1][-1][1] <= centro + 8 and w[0] >= centro - 8:
                        grupos.append([w])
                    else:
                        grupos[-1].append(w)
                for g in grupos:
                    ls.append({'x0': g[0][0], 'y0': y0, 'x1': g[-1][1], 'h': y1 - y0,
                               'texto': ' '.join(w[2] for w in g).strip(), 'bloque': bi})
        out[n] = ls
    return out


# ───────────────────────────── limpieza del texto ─────────────────────────────

def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def nombre_propio(n: str) -> str:
    """«G USTAVO E STEVA» → «Gustavo Esteva» (el PDF usa versalitas separadas de la inicial)."""
    n = re.sub(r'(?<=[A-ZÁÉÍÓÚÑÜ]) (?=[A-ZÁÉÍÓÚÑÜ]{2,})', '', n)
    palabras = []
    for p in n.split():
        palabras.append(p[:1] + p[1:].lower() if len(p) > 1 else p)
    return ' '.join(palabras)


# ───────────────────────────── párrafos ─────────────────────────────

def clasificar(n: int, ls: list[dict]):
    """Descarta pie, cabecera corriente, títulos de portada, capitulares y epígrafes de imagen."""
    cuerpo = []
    for l in ls:
        t = l['texto']
        if not t or l['y0'] > 625:                         # pie: folio y título corriente
            continue
        if l['y0'] < 50 and (n not in PORTADAS or l['h'] > 14.4):
            continue                                       # cabecera corriente o título de portada
        if l['y0'] < 90 and n in PORTADAS and l['h'] > 14.4:
            continue
        if n in PORTADAS and l['h'] > 14.4 and l['y0'] < 160 and not t.startswith('•'):
            continue                                       # título grande (se reemplaza por el <h2>)
        if SUBTITULO_DE_SESION.match(t):
            continue                                       # «(8 y 9 de diciembre de 2003, …)», «(9 de diciembre)»
        if l['h'] < 11.2 and n < 100 and len(t.split()) <= 4 and t != '•':
            continue                                       # epígrafe de ilustración
        cuerpo.append(l)
    # La viñeta suelta se pega a la línea de texto que está a su altura.
    for l in [x for x in cuerpo if x['texto'] == '•']:
        cand = [x for x in cuerpo if x is not l and abs(x['y0'] - l['y0']) < 6 and 0 < x['x0'] - l['x0'] < 40]
        if cand:
            cand[0]['texto'] = '• ' + cand[0]['texto']
            cuerpo.remove(l)
    # Llamada de nota (número suelto, tipografía mínima) → delante de su nota.
    for l in [x for x in cuerpo if re.fullmatch(r'\d{1,2}', x['texto']) and x['h'] < 8]:
        cand = [x for x in cuerpo if x is not l and abs(x['y0'] - l['y0']) < 6 and 0 < x['x0'] - l['x0'] < 40]
        if cand:
            cand[0]['texto'] = l['texto'] + ' ' + cand[0]['texto']
            cuerpo.remove(l)
    return cuerpo


def parrafos_de_pagina(n: int, ls: list[dict]) -> list[dict]:
    """Líneas de una página en orden de lectura, con columna, sangría y tipo."""
    cuerpo = clasificar(n, ls)
    if not cuerpo:
        return []
    texto = [l for l in cuerpo if 11.2 <= l['h'] <= 14.4]
    anchos = sorted(l['x1'] - l['x0'] for l in texto)
    una_columna = not anchos or anchos[len(anchos) // 2] > 270
    centro = (min(l['x0'] for l in cuerpo) + max(l['x1'] for l in cuerpo)) / 2

    def columna(l):
        return 0 if una_columna or (l['x0'] + l['x1']) / 2 < centro else 1
    # Franjas: un título que cruza la página corta el orden (columna izquierda, columna derecha) en tramos.
    cuerpo.sort(key=lambda l: (l['y0'], l['x0']))
    franjas, tramo = [], []
    for l in cuerpo:
        ancho = l['x1'] - l['x0']
        if not una_columna and l['h'] > LIMITE_ENCABEZADO and abs((l['x0'] + l['x1']) / 2 - centro) < 22 \
                and ancho > 100 and l['texto'][:1] != '•':
            franjas.append(tramo)
            franjas.append([l])
            tramo = []
        else:
            tramo.append(l)
    franjas.append(tramo)
    resultado = []
    cap = ''
    izq = {}
    for c in (0, 1):
        xs = sorted(l['x0'] for l in texto if columna(l) == c)
        izq[c] = xs[len(xs) // 10] if xs else 0
    orden = []
    for f in franjas:
        orden.extend(sorted(f, key=lambda l: (columna(l), l['y0'], l['x0'])) if not una_columna else f)
    for l in orden:
        t = l['texto']
        if l['h'] > 40:                       # capitular
            cap = t
            continue
        if cap:
            t = cap + t
            cap = ''
        c = columna(l)
        es_nota = l['h'] < 11.2 and t[:1] != '•'
        es_titulo = l['h'] > LIMITE_ENCABEZADO and not t.startswith('•') and not es_nota
        sangria = (l['x0'] - izq[c]) > 8 and not es_titulo
        resultado.append({'t': t, 'c': c, 'x0': l['x0'], 'x1': l['x1'], 'nota': es_nota, 'titulo': es_titulo,
                          'sangria': sangria, 'bloque': (c, l['bloque']), 'y0': l['y0'], 'h': l['h']})
    return resultado


def unir(a: str, b: str) -> str:
    if a.endswith('-') and b[:1].islower() and not a.endswith(' -'):
        return a[:-1] + b
    return (a + ' ' + b).strip()


def armar(paginas: dict[int, list[dict]]) -> list[dict]:
    """Une líneas en párrafos a lo largo de columnas y páginas. Devuelve bloques con su página inicial."""
    out: list[dict] = []
    notas: list[dict] = []
    for n in sorted(paginas):
        ls = paginas[n]
        # Ordenar por flujo de lectura: columna izquierda de arriba abajo y luego la derecha.
        for i, l in enumerate(ls):
            l['pag'] = n
        actual = out[-1] if out and out[-1]['pag_fin'] == n - 1 else None
        previo = None
        col_previa = None
        for l in ls:
            nuevo_bloque = previo is None or l['bloque'] != previo['bloque'] or l['c'] != col_previa
            if l['titulo']:
                if out and out[-1]['tipo'] == 'h3' and out[-1]['pag_fin'] == n and not nuevo_bloque:
                    out[-1]['texto'] = unir(out[-1]['texto'], l['t'])
                else:
                    out.append({'tipo': 'h3', 'texto': l['t'], 'pag': n, 'pag_fin': n})
                previo, col_previa = l, l['c']
                continue
            if l['nota']:     # nota al pie: va aparte, sin cortar el párrafo del cuerpo
                if notas and not re.match(r'^\d{1,2} ', l['t']):
                    notas[-1]['texto'] = unir(notas[-1]['texto'], l['t'])
                else:
                    notas.append({'tipo': 'nota', 'texto': l['t'], 'pag': n, 'pag_fin': n})
                continue
            tipo = 'p'
            ult = out[-1] if out else None
            continua = False
            if ult and ult['tipo'] == tipo and not l['t'].startswith('•') and not NOMBRE_DE_HABLANTE.match(l['t']):
                termino = bool(FIN_DE_ORACION.search(ult['texto']))
                if previo is not None and l['bloque'] == previo['bloque'] and l['c'] == col_previa:
                    # misma caja: sólo corta una sangría tras punto final
                    continua = not (l['sangria'] and termino)
                else:
                    # otra caja, columna o página: continúa si lo anterior quedó a medias
                    minuscula = l['t'][:1].islower()
                    cierre_fuerte = bool(re.search(r'[.!?…»”"\')\]]\s*$', ult['texto']))
                    continua = (minuscula and (not cierre_fuerte or not l['sangria'])) or \
                               (not termino and (not l['sangria'] or ult['texto'].startswith('•')))
            if continua:
                ult['texto'] = unir(ult['texto'], l['t'])
                ult['pag_fin'] = n
            else:
                out.append({'tipo': tipo, 'texto': l['t'], 'pag': n, 'pag_fin': n})
            previo, col_previa = l, l['c']
    return out + notas


# ───────────────────────────── reparación de palabras partidas ─────────────────────────────

PALABRAS_SUELTAS = {'que', 'la', 'el', 'los', 'las', 'de', 'en', 'un', 'una', 'se', 'me', 'mi', 'tu', 'su', 'es',
                    'lo', 'al', 'a', 'o', 'y', 'e', 'no', 'si', 'ha', 'he', 'le', 'les', 'nos', 'por', 'con', 'sin'}
# Roturas que la heurística no alcanza (las dejó el PDF al justificar o con letras espaciadas).
REEMPLAZOS = {
    'PUNT OS DE REFLEXIÓN': 'Puntos de reflexión', 'Pue b los indios': 'Pueblos indios', 'Pue b los': 'Pueblos',
    'Cultur a': 'Cultura', 'Ci vilización': 'Civilización', 'diálo g o': 'diálogo',
    'Inter cultur alidad,': 'Interculturalidad,', 'inter cultur al': 'intercultural',
    'El conte xto inmedia to': 'El contexto inmediato', 'El mar co de r ef er encia': 'El marco de referencia',
    'Las r ef le xiones alter na ti v as': 'Las reflexiones alternativas', 'El encuentr o': 'El encuentro',
    'Grimado R engif o': 'Grimaldo Rengifo', 'Gusta v o Este v a': 'Gustavo Esteva', 'B EATRIZ R AMÍREZ Y': 'Beatriz Ramírez y', 'razón for mal': 'razón formal',
    'N O IDENTIFICADO': 'No identificado', 'O LIVER F RÖEHLING': 'Oliver Fröehling', 'S ERGIO B ELTRÁN ': 'Sergio Beltrán: ',
    'S ALOMÓN N AMAD.': 'Salomón Namad:', 'L UIS V ILLOR O': 'Luis Villoro', '¿A GUSTÍ N ICOLAU?:': 'Agustí Nicolau:',
    'y G UILLERMO M ENDIZÁBAL': 'y Guillermo Mendizábal', 'PUNT OS DE A CUERDO': 'Puntos de acuerdo',
    'Laspropuestas': 'Las propuestas', 'Lasesperanzas': 'Las esperanzas', 'Ar rancaron': 'Arrancaron', 'par a': 'para', 'par te': 'parte',
    'son fuente de confusión 1.': 'son fuente de confusión.', 'de auto-afirmación. 2': 'de auto-afirmación.',
}


def reparar(bloques: list[dict]) -> None:
    """El PDF parte algunas palabras con un espacio («par ticular», «cier to», «impor tante»). Se unen si el
    resultado es una palabra que el libro usa y la segunda mitad no se usa como palabra suelta."""
    letras = r'A-Za-zÁÉÍÓÚÑÜáéíóúñü'
    for _ in range(3):
        cuenta: collections.Counter = collections.Counter()
        for b in bloques:
            cuenta.update(re.findall(f'[{letras}]+', b['texto']))
        comunes = {w for w, c in cuenta.items() if c >= 25}

        def unir_par(x, y):
            junta = x + y
            if y.lower() in PALABRAS_SUELTAS or cuenta.get(junta, 0) < 1:
                return None
            if x.endswith('r') and cuenta.get(y, 0) <= 15 and cuenta[junta] >= cuenta.get(y, 0):
                return junta
            if cuenta[junta] >= 3 and (x not in comunes or y not in comunes) and cuenta.get(y, 0) < 6:
                return junta
            return None
        solo = re.compile(f'[{letras}]+$')
        for b in bloques:
            toks, i, nuevo = b['texto'].split(' '), 0, []
            while i < len(toks):
                if i + 1 < len(toks) and solo.match(toks[i]) and re.match(f'[a-záéíóúñü]+(?=[^{letras}]*$)', toks[i + 1]):
                    y = re.match(f'[{letras}]+', toks[i + 1]).group(0)
                    j = unir_par(toks[i], y)
                    if j:
                        nuevo.append(j + toks[i + 1][len(y):])
                        i += 2
                        continue
                nuevo.append(toks[i])
                i += 1
            b['texto'] = ' '.join(nuevo)
    for b in bloques:
        for mal, bien in REEMPLAZOS.items():
            b['texto'] = b['texto'].replace(mal, bien)


def reparar_apendice(bloques: list[dict]) -> None:
    """Las pp. 333–336 están en una tipografía que parte casi toda palabra con espacios («pue b los», «f igur aciones»).
    Se unen los fragmentos cuya unión es una palabra usada en el resto del libro."""
    letras = 'A-Za-zÁÉÍÓÚÑÜáéíóúñü'
    vocab = collections.Counter(w.lower() for b in bloques if b['pag'] < 333 for w in re.findall(f'[{letras}]+', b['texto']))
    for b in bloques:
        if not 333 <= b['pag'] <= 336:
            continue
        toks = b['texto'].split(' ')
        i, nuevo = 0, []
        while i < len(toks):
            for k in (3, 2):
                seg = toks[i:i + k]
                if len(seg) < k:
                    continue
                nucleo = [re.sub(r'^\W+|\W+$', '', x) for x in seg]
                if not all(nucleo):
                    continue
                junta = ''.join(nucleo)
                if vocab.get(junta.lower(), 0) >= 1 and any(vocab.get(c.lower(), 0) < 4 for c in nucleo):
                    pre = re.match(r'^\W*', seg[0]).group(0)
                    post = re.search(r'\W*$', seg[-1]).group(0)
                    nuevo.append(pre + junta + post)
                    i += k
                    break
            else:
                nuevo.append(toks[i])
                i += 1
        b['texto'] = ' '.join(nuevo)


def pegar_rotulos(bloques: list[dict]) -> list[dict]:
    """Une el nombre de un hablante, un número de lista o una viñeta que quedaron solos con el párrafo que siguen."""
    out: list[dict] = []
    pend = None
    for b in bloques:
        t = b['texto']
        if pend is not None:
            b['texto'] = pend['texto'] + ' ' + t
            b['pag'] = pend['pag']
            pend = None
        t = b['texto']
        solo = b['tipo'] == 'p' and len(t.split()) <= 5 and (
            re.fullmatch(r'\d{1,2}\.', t) or re.fullmatch(r'(?:[A-ZÁÉÍÓÚÑ] ?[A-ZÁÉÍÓÚÑ]{2,} ?){1,3}Y?', t) or
            re.fullmatch(r'[A-Za-zÁÉÍÓÚáéíóúñ. ]{3,30}: ?', t))
        if solo:
            pend = b
            continue
        if b['tipo'] == 'p' and t[:1].islower() and out and out[-1]['tipo'] == 'p':
            out[-1]['texto'] = unir(out[-1]['texto'], t)      # continuación de la página o columna anterior
            continue
        out.append(b)
    if pend:
        out.append(pend)
    return out


# ───────────────────────────── corrección fina ─────────────────────────────

def retocar(t: str) -> str:
    t = limpiar(t)
    m = NOMBRE_DE_HABLANTE.match(t)
    if m:
        t = nombre_propio(m.group(1).strip()) + (' ' + m.group(2) if m.group(2) else '') + ': ' + t[m.end():]
    t = re.sub(r'^[·•]\s*', '• ', t)
    t = re.sub(r'\s+([,.;:!?»”)])', r'\1', t)
    t = re.sub(r'([¿¡«“(])\s+', r'\1', t)
    return t


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def cargar():
    todas = lineas_por_pagina()
    primera = min(c[3] for c in CAPITULOS)
    ultima = max(c[4] for c in CAPITULOS)
    paginas = {}
    for n in range(primera, ultima + 1):
        if n not in SALTAR:
            paginas[n] = parrafos_de_pagina(n, todas[n])
    bloques = pegar_rotulos(armar(paginas))
    reparar(bloques)
    reparar_apendice(bloques)
    for b in bloques:
        b['texto'] = retocar(b['texto'])
    bloques = [b for b in bloques if len(re.sub(r'\W', '', b['texto'])) >= 2]
    return bloques


def mapa_de_paginas() -> dict[str, str]:
    return {str(n): f'{c[0]}.html' for c in CAPITULOS for n in range(c[3], c[4] + 1)}


def indice_lateral(actual: str) -> str:
    grupos: dict[str, list] = {}
    for c in CAPITULOS:
        grupos.setdefault(c[2], []).append(c)
    items = []
    for grupo, caps in grupos.items():
        lis = []
        for c in caps:
            marca = ' aria-current="page"' if c[0] == actual else ''
            lis.append(f'<li><a href="{c[0]}.html#p{c[3]}"{marca}>{esc(c[1])} <small>{c[3]}</small></a></li>')
        items.append(f'<li><span class="toc-heading">{esc(grupo)}</span><ul>{"".join(lis)}</ul></li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, bloques: list[dict]) -> str:
    slug, titulo, grupo, p0, p1 = CAPITULOS[i]
    doc_id = f'{LIBRO}-{slug}'
    mios = [b for b in bloques if p0 <= b['pag'] <= p1 and b['tipo'] != 'nota']
    notas = [b for b in bloques if p0 <= b['pag'] <= p1 and b['tipo'] == 'nota']
    palabras = sum(len(b['texto'].split()) for b in mios)
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    for b in mios:
        tag = 'h3' if b['tipo'] == 'h3' else 'p'
        por_pagina[b['pag']].append(f'<{tag}>{esc(b["texto"])}</{tag}>')
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == p0 else ''
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={n}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    if notas:
        lista = ''.join(f'<div class="nota">{esc(b["texto"])}</div>' for b in notas)
        secciones[-1] = secciones[-1][:-len('</section>')] + (
            f'<details class="notas-capitulo"><summary>Notas ({len(notas)})</summary>{lista}</details></section>')
    anterior = CAPITULOS[i - 1] if i else None
    siguiente = CAPITULOS[i + 1] if i + 1 < len(CAPITULOS) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior[0]}.html"><span>← Anterior</span>{esc(anterior[1])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente[0]}.html"><span>Siguiente →</span>{esc(siguiente[1])}</a>'
    nota = ('Actas del Coloquio, Simposio y Foro «América Profunda» (México, 6 al 9 de diciembre de 2003), publicadas por '
            'PRATEC y CEDI (Lima, 2007). Es una transcripción de intervenciones orales: cada párrafo con nombre '
            'es de una persona distinta. Texto digital del PDF, a dos columnas; la extracción automática puede contener '
            'errores. No incluye el directorio de participantes (pp. 337–342). No es el libro «América profunda» de '
            'Rodolfo Kusch (1962), que sólo se cita en la presentación.')
    mapa = json.dumps(mapa_de_paginas(), separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.toc [aria-current=page]{color:var(--ink);font-weight:650}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="5" max="336" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{esc(grupo)} · {TITULO_LIBRO}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(SUBTITULO)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def catalogo():
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    entrada = {
        'id': LIBRO,
        'title': 'América Profunda · Coloquio, Simposio y Foro (México, 2003)',
        'author': 'PRATEC · CEDI · Gustavo Esteva, Grimaldo Rengifo y participantes',
        'file': f'textos/{LIBRO}/{CAPITULOS[0][0]}.html',
        'pdf': 'libros originales/America_profunda-Rodolfo_Kusch.pdf',
        'description': 'Actas de 342 páginas del encuentro de pueblos y pensadores de América (Lima, 2007): inauguración, '
                       'cuatro sesiones del Coloquio, Simposio, Foro y Acuerdos. Edición dividida en 16 partes, con voz. '
                       'Texto digital del PDF; no es el libro de Kusch.',
        'section': 'folklore',
        'chapters': [{'id': f'{LIBRO}-{c[0]}', 'title': (c[2] + ' · ' + c[1]) if c[2] in ('Coloquio', 'Simposio') else c[1],
                      'file': f'textos/{LIBRO}/{c[0]}.html', 'pages': [c[3], c[4]]} for c in CAPITULOS],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    if '--ids' in sys.argv:
        for c in CAPITULOS:
            print(f'{LIBRO}-{c[0]}')
        return
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in armar({n: parrafos_de_pagina(n, lineas_por_pagina()[n])}):
            print(f"[{b['tipo']}] {retocar(b['texto'])}\n")
        return
    bloques = cargar()
    print(len(bloques), 'bloques')
    if '--resumen' in sys.argv:
        for c in CAPITULOS:
            bs = [b for b in bloques if c[3] <= b['pag'] <= c[4]]
            print(f"{c[0]:<32} pp.{c[3]}-{c[4]} {len(bs):>4} bloques {sum(len(b['texto'].split()) for b in bs):>6} pal.")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(CAPITULOS):
        (SALIDA / f'{c[0]}.html').write_text(construir(i, bloques), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo()
    print('escritos', len(CAPITULOS), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
