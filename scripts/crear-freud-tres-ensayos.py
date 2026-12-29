#!/usr/bin/env python3
"""Crea la edición de lectura de «Tres ensayos de teoría sexual» de Sigmund Freud (1905).

Fuente: libros originales/freud-tres-ensayos-de-teoria-sexual.pdf (116 páginas: las pp. 109-224 del vol. VII de las
Obras completas de Amorrortu, traducción directa del alemán de José L. Etcheverry, con la nota introductoria de James
Strachey; escaneo con texto OCR de ABBYY, tomado del volumen completo del sitio mariategui.org). Texto limpio, pero con
las llamadas de nota convertidas en signos sueltos (^ ' * "), así que su posición se toma de un segundo PDF de la misma
edición (libros originales/freud-tres-ensayos-marcas-de-nota.pdf, copia de la cátedra de la UNLP, OCR más ruidoso pero
con las llamadas como números pequeños separados): sólo se usa para ubicar las llamadas y numerar las notas.
Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-freud-tres-ensayos.py             # escribe textos/freud-tres-ensayos-teoria-sexual/*.html
                                                            # y .revision/freud-tres-ensayos-teoria-sexual-entrada.json
    python3 scripts/crear-freud-tres-ensayos.py --resumen   # sólo muestra capítulos, páginas y conteos
    python3 scripts/crear-freud-tres-ensayos.py --volcar 15 # bloques extraídos de una página del PDF (n.º de página del PDF)
    python3 scripts/crear-freud-tres-ensayos.py --ids       # ids de los capítulos (para generar-audios.py)
    python3 scripts/crear-freud-tres-ensayos.py --sin-catalogo   # genera los HTML pero no escribe la entrada

Esta herramienta NUNCA escribe catalogo.json: la entrada del catálogo va a .revision/<LIBRO>-entrada.json.

Contenido: los prólogos a la 2.ª, 3.ª y 4.ª edición, los tres ensayos (con sus secciones como h3) y el resumen. Quedan
fuera la nota introductoria de Strachey (pp. 111-116 de la edición impresa), la carátula y el apéndice final (lista de
escritos de Freud sobre la sexualidad, con las claves bibliográficas muy dañadas por el OCR). El PDF no trae la
bibliografía general del volumen.

Las notas al pie (de Freud, las agregadas en 1910, 1915, 1920 y 1924, y las de los editores entre corchetes) van plegadas
al final de la página donde empiezan, con su número, y no se leen en voz alta; sus llamadas en el texto son <sup>.
Las «páginas» de lectura son las de la edición impresa (117-222); cada una enlaza con su página del PDF.

Correcciones de OCR (todas en CORRECCIONES / limpiar()): ver la lista en el propio código.
"""
from __future__ import annotations

import difflib
import html
import json
import re
import statistics
import subprocess
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_PDF = 'freud-tres-ensayos-de-teoria-sexual.pdf'
NOMBRE_PDF_MARCAS = 'freud-tres-ensayos-marcas-de-nota.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_MARCAS = RAIZ / 'libros originales' / NOMBRE_PDF_MARCAS
PDF_URL = f'/libros%20originales/{NOMBRE_PDF}'
LIBRO = 'freud-tres-ensayos-teoria-sexual'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / LIBRO
ENTRADA = RAIZ / '.revision' / f'{LIBRO}-entrada.json'
TITULO_LIBRO = 'Tres ensayos de teoría sexual'
AUTORIA = 'Sigmund Freud'
EDICION = 'Traducción de José L. Etcheverry · Amorrortu'
SECCION = 'psicologia'

IMPRESA = 108          # página impresa = página del PDF + 108
OFFSET_MARCAS = 2      # página del PDF de marcas = página del PDF principal − 2
PRIMERA, ULTIMA = 9, 114   # páginas del PDF principal que se leen (prólogo a la 2.ª edición … fin del resumen)

# (slug, título en pantalla, comienzo del encabezado en la página)
CAPITULOS = [
    ('prologo-segunda-edicion', 'Prólogo a la segunda edición', 'Prólogo a la segunda edición'),
    ('prologo-tercera-edicion', 'Prólogo a la tercera edición', 'Prólogo a la tercera edición'),
    ('prologo-cuarta-edicion', 'Prólogo a la cuarta edición', 'Prólogo a la cuarta edición'),
    ('ensayo-1', 'I. Las aberraciones sexuales', 'I. Las aberraciones sexuales'),
    ('ensayo-2', 'II. La sexualidad infantil', 'II. La sexualidad infantil'),
    ('ensayo-3', 'III. Las metamorfosis de la pubertad', 'III. Las metamorfosis de la pubertad'),
    ('resumen', 'Resumen', 'Resumen'),
]

# Encabezados de sección (h3) por capítulo, en orden. Los números entre corchetes los agregó el editor (Strachey).
SECCIONES = {
    'ensayo-1': [
        '1. Desviaciones con respecto al objeto sexual',
        'A. La inversión',
        'B. Personas genésicamente inmaduras y animales como objetos sexuales',
        '2. Desviaciones con respecto a la meta sexual',
        'A. Trasgresiones anatómicas',
        'B. Fijaciones de metas sexuales provisionales',
        '3. Consideraciones generales sobre todas las perversiones',
        '4. La pulsión sexual en los neuróticos',
        '5. Pulsiones parciales y zonas erógenas',
        '6. Explicación de la aparente preponderancia de la sexualidad perversa en el caso de las psiconeurosis',
        '7. Referencia al infantilismo de la sexualidad',
    ],
    'ensayo-2': [
        '[1.] El período de latencia sexual de la infancia y sus rupturas',
        '[2.] Las exteriorizaciones de la sexualidad infantil',
        '[3.] La meta sexual de la sexualidad infantil',
        '[4.] Las exteriorizaciones sexuales masturbatorias',
        '[5.] La investigación sexual infantil',
        '[6.] Fases de desarrollo de la organización sexual',
        '[7.] Fuentes de la sexualidad infantil',
    ],
    'ensayo-3': [
        '[1.] El primado de las zonas genitales y el placer previo',
        '[2.] El problema de la excitación sexual',
        '[3.] La teoría de la libido',
        '[4.] Diferenciación entre el hombre y la mujer',
        '[5.] El hallazgo de objeto',
    ],
}

M0, M1 = '\ue000', '\ue001'      # delimitan el número de una llamada de nota dentro del texto
JUNK = '^*`\u2019\'"!'          # basura que el OCR deja en lugar de la llamada de nota


# ───────────────────────────── lectura de los PDF ─────────────────────────────

def bbox(pdf: Path, nombre: str, unir_renglones: bool = False) -> list[list[dict]]:
    """Páginas del PDF → líneas [{x, x1, y, y1, t, h, ws}] (pdftotext -bbox-layout, con caché)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / f'{nombre}.html'
    if not cache.exists() or cache.stat().st_mtime < pdf.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(pdf), str(cache)], check=True)
    s = cache.read_text(encoding='utf-8')
    paginas = []
    for p in s.split('<page ')[1:]:
        alto = float(re.match(r'width="[\d.]+" height="([\d.]+)"', p).group(1))
        lineas = []
        for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', p, re.S):
            ws = [(float(a), float(b), float(c), float(d), html.unescape(e)) for a, b, c, d, e in
                  re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)</word>',
                             m.group(5))]
            if not ws:
                continue
            largo = max(ws, key=lambda w: len(w[4]))
            lineas.append({'x': float(m.group(1)), 'y': float(m.group(2)), 'x1': float(m.group(3)),
                           'y1': float(m.group(4)), 't': ' '.join(w[4] for w in ws), 'ws': ws,
                           'h': largo[3] - largo[1], 'alto': alto})
        lineas.sort(key=lambda l: (l['y'], l['x']))
        if unir_renglones:     # el OCR corta a veces un renglón en dos fragmentos con la misma línea de base
            fusion: list[dict] = []
            for l in lineas:
                if fusion and abs(l['y'] - fusion[-1]['y']) <= 3.0 and l['x'] > fusion[-1]['x1'] - 2 \
                        and abs(l['y1'] - fusion[-1]['y1']) <= 3.5:
                    a = fusion[-1]
                    a['ws'] = a['ws'] + l['ws']
                    a['t'] = a['t'] + ' ' + l['t']
                    a['x1'] = max(a['x1'], l['x1'])
                    a['y1'] = max(a['y1'], l['y1'])
                    largo = max(a['ws'], key=lambda w: len(w[4]))
                    a['h'] = largo[3] - largo[1]
                else:
                    fusion.append(l)
            lineas = fusion
        paginas.append(lineas)
    return paginas


def norm(s: str) -> str:
    s = unicodedata.normalize('NFD', s.lower())
    return re.sub(r'[^a-z0-9ñ]', '', ''.join(c for c in s if unicodedata.category(c) != 'Mn' or c == '\u0303'))


def es_numero_de_pagina(l: dict) -> bool:
    return len(l['ws']) == 1 and re.fullmatch(r'\d{3}', l['t'] or '') is not None and l['y'] > l['alto'] * 0.88


def paginas_principal() -> dict[int, dict]:
    """Páginas del PDF principal → {'lineas': [líneas sin el número de página], 'y_num', 'y_cuerpo0', 'num': n.º impreso}."""
    out = {}
    for e, ls in enumerate(bbox(PDF, 'principal', True), 1):
        if e < PRIMERA or e > ULTIMA:
            continue
        y_num = next((l['y'] for l in ls if es_numero_de_pagina(l)), None)
        ls = [l for l in ls if not es_numero_de_pagina(l)]
        out[e] = {'lineas': ls, 'y_num': y_num, 'y_cuerpo0': ls[0]['y'] if ls else None, 'num': e + IMPRESA}
    return out


def analizar_u(e: int, u_paginas: list[list[dict]], pag: dict) -> dict:
    """Del PDF auxiliar: llamadas de nota del cuerpo [{n, prev, y}], números de las notas que EMPIEZAN en la página y la
    ordenada (en el PDF principal) de la primera nota, o None. Las notas empiezan en una línea que sólo trae su número
    en cuerpo pequeño; el texto de la página puede traer también pasajes en letra chica que no son notas."""
    vacio = {'marcas': [], 'numeros': [], 'y_notas': None}
    u = e - OFFSET_MARCAS
    if not (1 <= u <= len(u_paginas)):
        return vacio
    todas = [l for l in u_paginas[u - 1] if not l['t'].startswith('AcroPDF')]
    num = [l for l in todas if len(l['ws']) == 1 and re.fullmatch(r'\d{2,3}', l['t']) and l['h'] >= 8.8]
    ls = [l for l in todas if l not in num]
    if not ls:
        return vacio
    solos = [l for l in ls if len(l['ws']) == 1 and re.fullmatch(r'\d{1,3}', l['t']) and l['h'] < 7.8
             and l['x'] > 178 and l['y'] > 0.15 * l['alto']]
    frontera = solos[0]['y'] - 2 if solos else 1e9
    cuerpo = [l for l in ls if l['y'] < frontera]
    numeros = [int(l['t']) for l in solos]
    marcas = []
    ultimo: list[str] = []
    for l in cuerpo:
        previas = list(ultimo)
        for w in l['ws']:
            if w[3] - w[1] < 7.8 and re.fullmatch(r'\d{1,3}', w[4]) and len(l['ws']) > 1:
                marcas.append({'n': int(w[4]), 'prev': previas[-2:], 'y': l['y'] / l['alto']})
            else:
                n = norm(w[4])
                if n:
                    previas.append(n)
        ultimo = previas[-3:]
    y_notas = None
    if solos and pag['y_cuerpo0'] is not None:
        # calibración vertical: primera línea del cuerpo y número de página (misma maquetación, otra escala)
        y0u = min(l['y'] for l in ls)
        if pag['y_num'] is not None and num:
            esc = (num[0]['y'] - y0u) / (pag['y_num'] - pag['y_cuerpo0'])
        else:
            esc = 1.0
        y_notas = pag['y_cuerpo0'] + (solos[0]['y'] - y0u) / esc
    return {'marcas': marcas, 'numeros': numeros, 'y_notas': y_notas}


ARRANQUE_DE_NOTA = re.compile(r'^[^\w\[«¿¡(]*\d{0,3}[^\w\[«¿¡(.]*$')


PALABRAS_CORTAS = {'El', 'En', 'La', 'Lo', 'Las', 'Los', 'Y', 'A', 'Un', 'Se', 'Si', 'Es', 'No', 'De', 'Al', 'Su'}


def es_arranque_de_nota(l: dict, base: float) -> bool:
    """Primera línea de una nota: con sangría y, delante, el número de nota que el OCR leyó como «2», «-*», «^'», «si»…"""
    toks = l['t'].split(' ')
    if l['x'] - base <= 6 or len(toks) < 3:
        return False
    abajo = l['y'] > 0.4 * l['alto']
    if toks[1][:1] == '{':
        return False                                     # «* {Se refiere a…}»: aclaración dentro de una nota
    if len(toks[0]) <= 5 and ARRANQUE_DE_NOTA.match(toks[0]):
        if re.match(r'[\[«¿¡(A-ZÁÉÍÓÚÑ\'\"]', toks[1]) or (abajo and l['h'] <= 8.45):
            return True
    if toks[0] in ('«', '»') and abajo and l['h'] <= 9.0:
        return True                                      # el «1» de la llamada leído como comilla
    if toks[0] in ('T', 'I', 'l', 'S', 'O', 'Z', 'B', 'G', 'H') and abajo and (len(toks[1]) > 1 or toks[1] == '['):
        return True
    if abajo and toks[1].startswith('[') and len(toks[0]) <= 4 and toks[0] not in PALABRAS_CORTAS:
        return True                                      # «si [«Sexual» en 1905…]»: el número se leyó como letras
    return False


def repartir(pag: dict, prev_abierta: bool) -> tuple[list[dict], list[list[dict]], bool]:
    """Separa cuerpo y notas al pie. Devuelve (cuerpo, notas por grupo, la primera nota es continuación de la anterior)."""
    ls = pag['lineas']
    if not ls:
        return [], [], False
    base = sorted(l['x'] for l in ls)[len(ls) // 5]
    k = next((i for i, l in enumerate(ls) if es_arranque_de_nota(l, base)), len(ls))
    # Si la nota anterior quedó abierta, su continuación es el sufijo de cuerpo menudo que precede a la primera nota.
    if prev_abierta:
        j = k
        while j > 0 and 7.0 <= ls[j - 1]['h'] <= 8.45:
            j -= 1
        if j == k:      # el OCR a veces da a las notas el mismo cuerpo que al texto: se busca el hueco que las separa
            for i in range(k - 1, 0, -1):
                if ls[i]['y'] - ls[i - 1]['y'] > 13.5 and ls[i]['x'] - base <= 6 and k - i <= 30:
                    j = i
                    break
        k = j
    cuerpo, notas = ls[:k], ls[k:]
    grupos: list[list[dict]] = []
    continuacion = False
    for l in notas:
        if es_arranque_de_nota(l, base):
            grupos.append([l])
        elif grupos:
            grupos[-1].append(l)
        else:
            grupos.append([l])
            continuacion = True
    return cuerpo, grupos, continuacion


# ───────────────────────────── ubicar llamadas de nota ─────────────────────────────

def ubicar_marcas(pag: dict, marcas: list[dict]) -> list[str]:
    """Pone la llamada de cada marca tras la palabra que le corresponde en el texto limpio. Devuelve los fallos."""
    fallos = []
    lineas = pag['cuerpo']
    flujo = []                                   # (n.º de línea, n.º de token, token normalizado, y relativa)
    for li, l in enumerate(lineas):
        l['toks'] = l['t'].split(' ')
        l['marcas'] = {}
        for ti, tk in enumerate(l['toks']):
            flujo.append((li, ti, norm(tk), l['y'] / l['alto']))
    usados: set[tuple[int, int]] = set()
    for m in marcas:
        mejor, puntaje = None, None
        p1 = m['prev'][-1] if m['prev'] else ''
        p2 = m['prev'][-2] if len(m['prev']) > 1 else ''
        for k, (li, ti, nt, y) in enumerate(flujo):
            if (li, ti) in usados or not nt:
                continue
            r1 = 1.0 if nt == p1 else difflib.SequenceMatcher(None, nt, p1).ratio()
            if r1 < 0.7:
                continue
            prev_nt = ''
            j = k - 1
            while j >= 0 and not flujo[j][2]:
                j -= 1
            if j >= 0:
                prev_nt = flujo[j][2]
            r2 = 1.0 if (p2 and prev_nt == p2) else (difflib.SequenceMatcher(None, prev_nt, p2).ratio() if p2 else 0.5)
            puntos = (round(r1, 2), round(r2, 2), -abs(y - m['y']))
            if puntaje is None or puntos > puntaje:
                mejor, puntaje = (li, ti), puntos
        if mejor is None:
            fallos.append(f'llamada {m["n"]} sin ubicar (tras «{p1}»)')
            continue
        usados.add(mejor)
        lineas[mejor[0]]['marcas'].setdefault(mejor[1], []).append(m['n'])
    return fallos


# ───────────────────────────── limpieza de texto ─────────────────────────────

CORRECCIONES = [   # erratas de OCR vistas en el texto (comparadas con la otra copia del PDF); (regex, reemplazo)
    (r'\bEí banquete\b', 'El banquete'), (r'\bediciórwde\b', 'edición de'), (r'\bse-da\b', 'se da'),
    (r'\bdispcsicionales\b', 'disposicionales'), (r'\btuvieron e mismo\b', 'tuvieron el mismo'),
    (r'\bsolucicSn\b', 'solución'), (r'\bverdací\b', 'verdad'), (r'\bai psicoanálisis\b', 'al psicoanálisis'),
    (r'\bElros\b', 'Eros'), (r'\bBtiU\b', 'Brill'), (r'\bob/elo\b', 'objeto'), (r'\bautoerolismo\b', 'autoerotismo'),
    (r'\bautoerólica\b', 'autoerótica'), (r'\bautoetótico\b', 'autoerótico'), (r'\bauíoridady\b', 'autoridad'),
    (r'\bactiian\b', 'actúan'), (r'\baparató\b', 'aparato'), (r'\bcbntacto\b', 'contacto'), (r'\bccitación\b', 'excitación'),
    (r'\bcfel\b', 'del'), (r'\bcjue\b', 'que'), (r'\bcondicionainiento\b', 'condicionamiento'),
    (r'\bun mismo, y las consideremanifestaciones\b', 'un mismo, y las consideremanifestaciones'),
    (r'\bconstitucicJhes\b', 'constituciones'), (r'\bdeiar\b', 'dejar'), (r'\bdescomponfe\b', 'descompone'),
    (r'\bdetefminada\b', 'determinada'), (r'húmero\.de', 'número de'), (r'\bdetermíname\b', 'determinante'),
    (r'\bEsquema dil\b', 'Esquema del'), (r'\bechabí\b', 'echaba'), (r'\be¡ecutivo\b', 'ejecutivo'),
    (r'\bEnjnayoría de los casos\b', 'En la mayoría de los casos'), (r'\benteraihos\b', 'enteramos'),
    (r'\betitre\b', 'entre'), (r'«eparar\b', '«separar'), (r'\bestgr\b', 'estar'), (r'\bfeticliismo\b', 'fetichismo'),
    (r'\bfiiasen\b', 'fijasen'), (r'placer find\b', 'placer final'), (r'\bfomar\b', 'formar'),
    (r'\bfortñadoras\b', 'formadoras'), (r'\bfxir eso\b', 'por eso'), (r'\bfuelles somáticas\b', 'fuentes somáticas'),
    (r'\bfátíco\b', 'fálico'), (r'\bGimoquiera\b', 'Comoquiera'), (r'\bhada el cuarto\b', 'hacia el cuarto'),
    (r'\bhegemónicc\)', 'hegemónico)'), (r'\bsoma\'iico\b', 'somático'), (r'\bStK-iedad\b', 'Sociedad'),
    (r'\bIjaños\b', 'baños'), (r'\binayores\b', 'mayores'), (r'\bipdividuo\b', 'individuo'), (r'\biustificar\b', 'justificar'),
    (r'que"iíiediante', 'que mediante'), (r'campo de j\|\|£ajo del\. jisicoanálisis', 'campo de trabajo del psicoanálisis'),
    (r'\^?LÍna proporción', 'Una proporción'), (r'\bi\)lacer\b', 'placer'), (r'\blierna\b', 'tierna'),
    (r'\blomado\b', 'tomado'), (r'\blygares\b', 'lugares'), (r'\blíltimo\b', 'último'), (r'\bmaneta\b', 'manera'),
    (r'\bmavo\b', 'mayo'), (r'\bmañera\b', 'manera'), (r'\bmietas\b', 'metas'), (r'\bmuier\b', 'mujer'),
    (r'elección namsisla Je objeto', 'elección narcisista de objeto'), (r'\bnesación\b', 'negación'),
    (r'\bnifio\b', 'niño'), (r'\boor él\b', 'por él'), (r'\botrolugar\b', 'otro lugar'), (r'\bpardal\b', 'parcial'),
    (r'\bpata ejecutar\b', 'para ejecutar'), (r'\bPeto, en general\b', 'Pero, en general'),
    (r'\bpiei\b', 'piel'), (r'\bpritiiera\b', 'primera'), (r'\bpriíctica\b', 'práctica'), (r'\bproejo\b', 'proceso'),
    (r'\bptilsional\b', 'pulsional'), (r'\bptiras\b', 'puras'), (r'\bpublicade\b', 'publicado'), (r'\bpwdría\b', 'podría'),
    (r'\bpxjr\b', 'por'), (r'\bpáp\.', 'pág.'), (r'\bquexisten\b', 'que existen'), (r'\bquq\. están\b', 'que están'),
    (r'\brae movieron\b', 'me movieron'), (r"\ba'rbol\b", 'árbol'), (r'\brevicnt\b', 'revient'),
    (r'\]f\)rimeras', 'primeras'), (r'\bsegiin\b', 'según'), (r'\bsexuaí\b', 'sexual'), (r'\bshnilares\b', 'similares'),
    (r'\bsicogénesis\b', 'psicogénesis'), (r'\bsi[ií]pra\b', 'supra'), (r'\bsupritftido\b', 'suprimido'),
    (r'\bsádicoanal\b', 'sádico-anal'), (r'\bteptesentaciones\b', 'representaciones'),
    (r'\btesarcimiento\b', 'resarcimiento'), (r'\btgles\b', 'tales'), (r'\btgsultados\b', 'resultados'),
    (r'\btiemptí\b', 'tiempo'), (r'\bTiste factor\b', 'Este factor'), (r'\btrabaios\b', 'trabajos'),
    (r'\bau torreproches\b', 'autorreproches'), (r'\buii capítulo\b', 'un capítulo'), (r"cla'usula", 'cláusula'),
    (r'\bveránJtomnremos\b', 'verán, tomaremos'), (r'\bWonnesaugea\b', 'Wonnesaugen'), (r'\bt xiavía\b', 'todavía'),
    (r'\(xidía\b', 'podía'), (r'\bsu ínomento\b', 'su momento'), (r'\bpa\'g\.', 'pág.'), (r'\bpu\'g\.', 'pág.'),
    (r'\bAuregado\b', 'Agregado'), (r'\bsiipra\b', 'supra'), (r'\bStruwwelpeler\b', 'Struwwelpeter'),
    (r'\bZentrdblatt\b', 'Zentralblatt'), (r'\bKtafft', 'Krafft'), (r'\bGeschlechtsgejühl\b', 'Geschlechtsgefühl'),
    (r'\bcaria a Flicss\b', 'carta a Fliess'), (r'\bdfl II de enero\b', 'del 11 de enero'),
    (r'erotismo\.mal\. I\.oii Andrcns-SiiIiiiiK 0916\)', 'erotismo anal. Lou Andreas-Salomé (1916)'),
    (r'\bpiinii-rii\b', 'primera'), (r'\bdil\b', 'del'), (r'\bnifio\b', 'niño'), (r'\bzona eró- ¡íciiu\b', 'zona eró- gena'),
    (r'\bzofja eró-', 'zona eró-'),
    (r'vidií\.scxuiíl', 'vida sexual'), (r'desde;> edicí<>n de 1920 en ade lante', 'desde la edición de 1920 en adelante'), (r'\(1923/>\)', '(1923)'), (r'\((19\d\d)/\)', r'(\1)'), (r'\(1950\./,', '(1950a,'), (r'\bsóU\)', 'sólo'), (r'«ífcibbólet»', '«schibbólet»'),
    (r'«íibbólet»', '«sibbólet»'), (r'\bfEn una\b', 'En una'), (r'\bJahrbuch', 'Jahrbuch'),
    (r'\bjiihrhiuh fiir sexuelle Zwischens/iifen\b', 'Jahrbuch für sexuelle Zwischenstufen'),
    (r'\bphilosophiíjue\b', 'philosophique'), (r'\bLa ¡ote de vivre SL\b', 'La joie de vivre'),
    (r'\bpervdRíóff, Fn\b', 'perversión, en'), (r'\bperveRíóff, Fn\b', 'perversión, en'),
    (r'\bFijadoiies\b', 'Fijaciones'), (r'\bmasturbírtonas\b', 'masturbatorias'), (r'\bpostkriores di\b', 'posteriores de'),
    (r'\bInfantU\b', 'infantil'), (r'\binfantU\b', 'infantil'), (r'\bentre procesos anales\b', 'entre procesos anales'),
    (r'\bAi menos\b', 'Al menos'), (r'FETICHIS- MO\.', 'Fetichismo.'), (r'la-; ediciones', 'las ediciones'),
    (r'\bde la; ediciones', 'de las ediciones'), (r'\bno/ií/\b', 'Nota'),
    (r'\bnos\s+enteraihos\b', 'nos enteramos'), (r'\bregcniláles\b', 'pregenitales'), (r'f>regcniláles', 'pregenitales'),
    (r'\bdclerminieren\b', 'determinieren'), (r'\bEntgegenkontmen\b', 'Entgegenkommen'),
    (r'\bTa>ensión\b', 'La tensión'), (r'\bi>sicogénesis\b', 'psicogénesis'), (r'\bdesprevenida\b', 'desprevenida'),
    (r'\bpredispoücional\b', 'predisposicional'), (r'\bpredonínio\b', 'predominio'), (r'\bdesemboca en la perveRíóff\b', 'desemboca en la perversión'),
    (r'\bcomo si fuese tambié\b', 'como si fuese también'),
    (r'\bFiaenfermedad\b', 'enfermedad'), (r'formación norma\.', 'formación normal.'),
    (r'posteriores\. 1$', 'posteriores.]'), (r'Jas ediciones', 'las ediciones'), (r'^¡«Vorwort zur vierten Auflage», publicado por separado; véase supra\. pág\. 111, las referencias bibliográficas correspondientes\.\}$', '[«Vorwort zur vierten Auflage», publicado por separado; véase supra, pág. 111, las referencias bibliográficas correspondientes.]'),
    (r'(?<=[a-zñ])¡(?=[eo]\b)', 'j'), (r'\bde ¡a vida\b', 'de la vida'), (r'\blasprimeras\b', 'las primeras'),
    (r'\bI908\b', '1908'), (r'\(1950<[^\s)]{1,2}\)', '(1950a)'), (r'1950<[^\s),]{1,2},', '1950a,'),
    (r'(?<=\b1[89]\d\d)<[^\s),]{0,2}(?=[),\s])', ''), (r'(?<=\b1[89]\d\d)/>', ''), (r'(?<=\b1[89]\d\d)¿»', ''),
    (r'\(1893\) y<i se\b', '(1893) se'), (r'No/<\?\s+agregada', 'Nota agregada'), (r'\bi>psicogénesis\b', 'psicogénesis'),
    (r'\bf>pregenitales\b', 'pregenitales'), (r"Lutschen\),'l\{\\it", 'Lutschen),'),
    (r'desde;?> edicí<>n de 1920 en ade\s*lan', 'desde la edición de 1920 en adelan'),
    (r'vidií\.scxuiíl', 'vida sexual'), (r'desde;> edicí<>n de 1920 en ade lante', 'desde la edición de 1920 en adelante'), (r'\(1923/>\)', '(1923)'), (r'\((19\d\d)/\)', r'(\1)'), (r'\(1950\./,', '(1950a,'), (r'\(19251,', '(1925h,'), (r'\] lisis en regla', ']'),
    (r'Nota affcgada', 'Nota agregada'), (r'\bWota agregada', 'Nota agregada'), (r'ÍNota agregada', 'Nota agregada'),
    (r'U\^?ota agregada', 'Nota agregada'), (r'\bota agregada en', 'Nota agregada en'),
    (r'I\.oii Andrcns-SiiIiiiiK \S{1,6}\)', 'Lou Andreas-Salomé (1916)'), (r'erotismo\.mal\.', 'erotismo anal.'),
    (r'\banovela familiar»', '«novela familiar»'), (r'\bapacigtwiía\b', 'apaciguaría'), (r'\baporfado\b', 'aportado'),
    (r'\batípleos\b', 'atípicos'), (r'\bcanihálica\b', 'canibálica'), (r'\bconcluyeme\b', 'concluyente'),
    (r'\ba las consideremanifestaciones\b', 'a las consideremanifestaciones'), (r'y las consideremanifestaciones', 'y las considere manifestaciones'),
    (r'desde;?> edicí<>n de 1920 en ade lante', 'desde la edición de 1920 en adelante'),
    (r'\bexteriorizacíones\b', 'exteriorizaciones'), (r'organización fálico\b', 'organización fálica'),
    (r'\bhabitflción\b', 'habitación'), (r'\bhada los padres\b', 'hacia los padres'), (r'\binjra\b', 'infra'),
    (r'invertídos,?sino', 'invertidos, sino'), (r'capítulos ITI, IV v V', 'capítulos III, IV y V'),
    (r'xat f\.5oxi\)v', "kat’ exochén"), (r'bisexualidad pata explicar', 'bisexualidad para explicar'),
    (r'\bPskopatologia\b', 'Psicopatología'), (r'\bPsicopatologia\b', 'Psicopatología'), (r'ol- vido', 'olvido'),
    (r'efectos residirales de cH\.i\.', 'efectos residuales de ella.'), (r'\bstnfoma\b', 'síntoma'),
    (r'zona eró- ¡íciiu\.', 'zona erógena,'), (r'vidií\.scxuiíl', 'vida sexual'), (r'desde;> edicí<>n de 1920 en ade lante', 'desde la edición de 1920 en adelante'), (r'\(1923/>\)', '(1923)'), (r'\((19\d\d)/\)', r'(\1)'), (r'\(1950\./,', '(1950a,'),
]

# Rótulos de nota con «Nota agregada en 1915:» leído de mil maneras («Hota alegada», «\Nola íigregflda», «[Kota agregada»…).
RE_NOTA_AGREGADA = re.compile(
    r'[\[\\{(]\s*\S{2,8}\s+(?:agregada|alegada|affcgada|íigregflda|ag\.rof,ada|iigrcuciihi|agregad.)\s+(?:en|ep)\s+')
RE_NOTA_AGREGADA_SIN = re.compile(r'(?<=[\s.])\S{3,6}\s+(?:agregada|alegada|affcgada|íigregflda)\s+(?:en|ep)\s+(?=1\d)')


def quitar_basura(tk: str) -> str:
    """Quita de un token la llamada de nota que el OCR dejó convertida en signos sueltos (^ ' * " • ®)."""
    tk = re.sub(r'[\^*`•®]+', '', tk)
    tk = re.sub(r'(?<=[.,;:)»\]])[-\'"\u2019]+$', '', tk)
    tk = re.sub(r'(?<=\w)[\'"\u2019]+$', '', tk)
    tk = re.sub(r'(?<=[\w.,;:)»\]])-+[\'"\u2019]+$', '', tk)
    tk = re.sub(r'(?<=[\w.,;:)»\]?])![\'"\u2019]+$', '!', tk)
    return tk


def unir(a: str, b: str) -> str:
    a = a.rstrip()
    m = re.search(r'([^\W\d_]+)-$', a)
    if m and b[:1].islower():
        return a[:-1] + b
    return a + ' ' + b


def texto_de_linea(l: dict) -> str:
    out = []
    for ti, tk in enumerate(l['toks']):
        tk = unicodedata.normalize('NFC', tk)
        mm = l['marcas'].get(ti)
        if mm:
            tk = quitar_basura(tk)
            tk = re.sub(r'[\^*`\'"!\u2019]+$', '', tk)
            tk += ''.join(f'{M0}{n}{M1}' for n in mm)
        else:
            tk = quitar_basura(tk)
        out.append(tk)
    return ' '.join(out)


# ───────────────────────────── bloques del libro ─────────────────────────────

ROMANO = re.compile(r'^[IVX]+\.\s')
SOLO_CORCHETE = re.compile(r'^\[\s*\S{1,2}\s*\.?\s*\]$')
LLAMADA = re.compile(M0 + r'(\d+)' + M1)


def sin_llamadas(t: str) -> str:
    return LLAMADA.sub('', t)


def clave_titulo(t: str) -> str:
    return norm(re.sub(r'^\[?\s*\S{1,2}\s*\.\s*\]?\s*', '', t))


def quitar_prefijo_nota(t: str) -> str:
    """Quita el número de nota que el OCR dejó al comienzo (1, 2», -*, ^'' …)."""
    m = re.match(r'^(\S{1,4})\s+(?=\S)', t)
    if m:
        tok = m.group(1)
        if re.fullmatch(r'[\d\W_]{1,4}', tok) or tok in ('T', 'I', 'l', 'S', 'O', 'Z', 'B', 'G', 'H') or \
                re.fullmatch(r'\d{1,3}[^\w\s]*', tok):
            return t[m.end():]
    return t


def bloques_del_libro() -> tuple[list[dict], list[dict], list[str]]:
    """(bloques, notas, avisos). Bloque: {tipo: p|h3, texto, pdf, pag, cap}; nota: {cap, pag, n, texto, pdf}."""
    paginas = paginas_principal()
    u_paginas = bbox(PDF_MARCAS, 'marcas')
    bloques: list[dict] = []
    notas: list[dict] = []
    avisos: list[str] = []
    cap = -1
    abierto = None
    sec = 0
    titulo_marcas: dict[int, list[int]] = {}
    abierta = False
    for e in sorted(paginas):
        pag = paginas[e]
        info = analizar_u(e, u_paginas, pag)
        cuerpo_l, grupos, continuacion = repartir(pag, abierta)
        pag['cuerpo'], pag['notas'], pag['sin_inicio'] = cuerpo_l, grupos, continuacion
        marcas = info['marcas']
        propias = grupos[1 if continuacion and grupos else 0:]
        cap_pag = cap
        if cap + 1 < len(CAPITULOS) and any(l['y'] < l['alto'] * 0.2 and
                                            norm(sin_llamadas(l['t'])).startswith(norm(CAPITULOS[cap + 1][2]))
                                            for l in pag['cuerpo']):
            cap_pag = cap + 1                                       # la página abre capítulo
        # Numeración: correlativa dentro de cada capítulo (así sale en la edición impresa). Si el PDF de marcas trae
        # números coherentes y en igual cantidad, se usan esos (corrigen un posible corte de notas mal hecho).
        ultimo = max([n['n'] for n in notas if n['cap'] == cap_pag] or [0])
        esperados = [ultimo + j + 1 for j in range(len(propias))]
        numeros = esperados
        for cand in (info['numeros'], [m['n'] for m in marcas]):
            if len(cand) == len(propias) and cand == sorted(set(cand)) and cand and ultimo < cand[0] <= ultimo + 4:
                numeros = cand
                break
        # Las llamadas del texto sólo se muestran si hay tantas como notas nuevas en la página (si no, no se sabría
        # cuál es cuál); entonces la k-ésima llamada lleva el número de la k-ésima nota.
        if len(marcas) == len(propias):
            for m, n in zip(marcas, numeros):
                m['n'] = n
            for f in ubicar_marcas(pag, marcas):
                avisos.append(f'p. PDF {e}: {f}')
        else:
            ubicar_marcas(pag, [])
            if marcas or propias:
                avisos.append(f'p. PDF {e}: {len(propias)} notas y {len(marcas)} llamadas: sin llamadas en el texto')
        lineas = pag['cuerpo']
        base_x = sorted(l['x'] for l in lineas)[len(lineas) // 5] if lineas else 0
        i = 0
        while i < len(lineas):
            l = lineas[i]
            t = texto_de_linea(l)
            plano = sin_llamadas(t).strip()
            if SOLO_CORCHETE.match(plano):
                i += 1
                continue
            nl = norm(plano)
            # ¿Comienza un capítulo?
            if cap + 1 < len(CAPITULOS) and l['y'] < l['alto'] * 0.2 and nl.startswith(norm(CAPITULOS[cap + 1][2])):
                cap += 1
                sec = 0
                abierto = None
                titulo_marcas[cap] = [int(n) for n in LLAMADA.findall(t)]
                i += 1
                continue
            if cap < 0:
                avisos.append(f'p. PDF {e}: texto antes del primer capítulo: {plano[:50]}')
                i += 1
                continue
            # ¿Es el siguiente encabezado de sección?
            heads = SECCIONES.get(CAPITULOS[cap][0], [])
            if sec < len(heads) and l['y'] > 0:
                def _parecido(canon_):
                    cl = clave_titulo(canon_)
                    if 0 <= nl.find(cl[:16]) <= 6:
                        return True
                    return len(nl) < 160 and max(difflib.SequenceMatcher(None, cl[:16], nl[k:k + 16]).ratio() for k in range(0, 7)) >= 0.7
                for _d in range(0, 1):
                    if sec + _d < len(heads) and _parecido(heads[sec + _d]):
                        if _d:
                            avisos.append(f'p. PDF {e}: título de sección no hallado: {heads[sec]}')
                        sec += _d
                        break
                canon = heads[sec]
                clave = clave_titulo(canon)
                if _parecido(canon):
                    usado = [t]
                    acumulado = nl
                    while len(clave_titulo(sin_llamadas(' '.join(usado)))) < len(clave) - 4 and i + 1 < len(lineas) \
                            and len(usado) < 3:
                        i += 1
                        usado.append(texto_de_linea(lineas[i]))
                    marcas_h = ''.join(f'{M0}{n}{M1}' for n in LLAMADA.findall(' '.join(usado)))
                    bloques.append({'tipo': 'h3', 'texto': canon + marcas_h, 'pdf': e, 'cap': cap})
                    sec += 1
                    abierto = None
                    i += 1
                    continue
            sangria = l['x'] - base_x > 7
            if abierto is None or sangria:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': e, 'cap': cap}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            i += 1
        # Notas al pie de la página.
        grupos = pag['notas']
        k0 = 1 if continuacion and grupos else 0
        if k0 and notas and notas[-1]['cap'] == cap:
            seguir = ' '.join(quitar_basura(unicodedata.normalize('NFC', x)) for l in grupos[0] for x in l['t'].split(' '))
            notas[-1]['texto'] = unir(notas[-1]['texto'], seguir)
        propias = grupos[k0:]
        for g, n in zip(propias, numeros):
            def limpio(t):
                return ' '.join(quitar_basura(unicodedata.normalize('NFC', x)) for x in t.split(' '))
            texto = limpio(g[0]['t'])
            for l in g[1:]:
                texto = unir(texto, limpio(l['t']))
            notas.append({'cap': cap, 'pag': pag['num'], 'n': n, 'texto': quitar_prefijo_nota(texto.strip()), 'pdf': e})
        abierta = bool(grupos) and bool(notas) and not re.search(r'[.»)\]?!:]\s*$', notas[-1]['texto'])
    # Limpieza y números de página de lectura.
    for b in bloques:
        b['texto'] = limpiar(b['texto'])
        b['pag'] = paginas[b['pdf']]['num']
    for n in notas:
        n['texto'] = limpiar(n['texto'], nota=True)
    bloques = [b for b in bloques if sin_llamadas(b['texto']).strip()]
    for c, ms in titulo_marcas.items():
        if ms:
            CAPITULOS_MARCAS[c] = ms
    separar_cabezas(bloques)
    return bloques, notas, avisos


CAPITULOS_MARCAS: dict[int, list[int]] = {}

RAROS = [   # (regex, reemplazo): erratas y restos del OCR, vistas en el texto
]


def limpiar(t: str, nota: bool = False) -> str:
    t = unicodedata.normalize('NFC', re.sub(r'\s+', ' ', t).strip())
    if nota:
        t = re.sub(r"^\S{1,4}\s+(?=\[)", '', t)       # resto del número de nota
        t = re.sub(r"^['\"`*^•®]+\s*(?=[A-ZÁÉÍÓÚÑ])", '', t)
        t = re.sub(r'^(?:I?No/i/|INo/i/)\s+agregada', 'Nota agregada', t)
        t = re.sub(r'^Nota agregada en', '[Nota agregada en', t)
    t = RE_NOTA_AGREGADA.sub('[Nota agregada en ', t)
    t = re.sub(r'(?<=\s)(?:Hota|Wota|Kota|tiota|Noía|üota|Ñola|Nola|ÍNola|ÍNota)\s+agregada\s+(?:en|ep)\s+', 'Nota agregada en ', t)
    t = re.sub(r'\b19\^?0:\]', '1920:]', t)
    t = re.sub(r'!', lambda m: '!' if '¡' in t[max(0, t.rfind('.', 0, m.start()), t.rfind('?', 0, m.start())):m.start()] else '', t)
    t = re.sub(r'\s+([,.;:!?»)\]])', r'\1', t)
    for rx, rep in CORRECCIONES + RAROS:
        t = re.sub(rx, rep, t)
    t = re.sub(r'(?<=[.;,:»)\]])-{1,2}(?=\s|$)', '', t)             # llamada leída como «.-»
    t = re.sub(r'(?<=\b1[89]\d\d)[^\w\s,.;:)\]\-—«»/]{1,3}(?=[),\]\s.;:])', '', t)   # clave bibliográfica ilegible: «(1901¿>)»
    t = re.sub(r'\s+([,.;:!?»)\]])', r'\1', t)
    t = re.sub(r'([¿¡«(\[])\s+', r'\1', t)
    t = re.sub(r'\s+', ' ', t)
    return t.strip()


CABEZAS_ERRATAS = [   # erratas de OCR en los rótulos (ya en minúsculas)
    ('dk', 'de'), ('gknitalks', 'genitales'), ('postkriores di:', 'posteriores de'), ('iílección', 'elección'),
    ('sobrestimaciÓn', 'sobrestimación'),
]


def _mayus(tok: str) -> float:
    letras = re.sub(r'[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]', '', sin_llamadas(tok))
    return sum(c.isupper() for c in letras) / len(letras) if letras else 1.0


def normalizar_cabeza(cabeza: str) -> str:
    marcas = ''.join(M0 + n + M1 for n in LLAMADA.findall(cabeza))
    h = sin_llamadas(cabeza)
    h = re.sub(r'[^\w\s.,)\-ÁÉÍÓÚÑ]', '', h)
    h = re.sub(r'\s+([.,])', r'\1', h)
    # letras sueltas («S U R G I M I E N T O», «E L»): se unen
    h = re.sub(r'(?<![\w])((?:[A-ZÁÉÍÓÚÑ] ){1,}[A-ZÁÉÍÓÚÑ])(?![\w])', lambda m: m.group(1).replace(' ', ''), h)
    h = h.lower()
    for mal, bien in CABEZAS_ERRATAS:
        h = h.replace(mal.lower(), bien)
    h = re.sub(r'(?<=[a-záéíóúñ])- (?=[a-záéíóúñ])', '', h)
    if 'postkriores' in h:
        h = 'efectos posteriores de la elección infantil de objeto.'
    return (h[:1].upper() + h[1:]).strip().rstrip(',') + marcas


def separar_cabezas(bloques: list[dict]) -> None:
    """Rótulos al margen (versalitas) que abren un párrafo: «CONDUCTA DE LOS INVERTIDOS. Las personas…»."""
    for b in bloques:
        if b['tipo'] != 'p':
            continue
        toks = b['texto'].split(' ')
        k = None
        for j, tk in enumerate(toks[:15]):
            plano = re.sub(r'[-\'"*^•]+$', '', sin_llamadas(tk))
            if plano.endswith('.') or re.fullmatch(r'[^\w]*\.[^\w]*', plano) and j:
                k = j
                break
            if plano.endswith(',') and j + 1 < len(toks) and re.fullmatch(r'[a-c]\)', toks[j + 1]):
                k = j
                break
        if k is None:
            continue
        cab = toks[:k + 1]
        letras = [t for t in cab if re.search(r'[A-Za-zÁÉÍÓÚÑ]', sin_llamadas(t))]
        if not letras:
            continue
        mayus = [t for t in letras if _mayus(t) >= 0.6]
        if len(mayus) < max(1, len(letras) - 1) or not any(
                _mayus(t) >= 0.99 and len(re.sub(r'\W', '', sin_llamadas(t))) >= 3 for t in letras):
            continue
        if len(letras) == 1 and len(re.sub(r'\W', '', sin_llamadas(letras[0]))) < 5:
            continue
        resto = toks[k + 1:]
        b['cabeza'] = normalizar_cabeza(' '.join(cab))
        # la primera palabra del texto, en versalitas («ES importante», «LOS médicos», «NO son»)
        if resto and resto[0].isalpha() and resto[0].isupper() and len(resto[0]) >= 2:
            resto[0] = resto[0].capitalize()
        b['texto'] = ' '.join(resto)


# ───────────────────────────── capítulos y HTML ─────────────────────────────

def capitulos(bloques: list[dict], notas: list[dict]) -> list[dict]:
    out = []
    for i, (slug, titulo, _) in enumerate(CAPITULOS):
        mios = [b for b in bloques if b['cap'] == i]
        paginas = [b['pag'] for b in mios] + [n['pag'] for n in notas if n['cap'] == i]
        out.append({'slug': slug, 'titulo': titulo, 'p0': min(paginas), 'p1': max(paginas),
                    'palabras': sum(len(sin_llamadas(b.get('cabeza', '') + ' ' + b['texto']).split())
                                    for b in mios if b['tipo'] == 'p')})
    return out


def esc(t: str) -> str:
    return LLAMADA.sub(lambda m: f'<sup>{m.group(1)}</sup>', html.escape(t, quote=False))


def indice_lateral(actual: str, caps: list[dict]) -> str:
    items = []
    for c in caps:
        marca = ' aria-current="page"' if c['slug'] == actual else ''
        items.append(f'<li><a class="toc-heading" href="{c["slug"]}.html#p{c["p0"]}"{marca}>{esc(c["titulo"])} '
                     f'<small>{c["p0"]}</small></a></li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, bloques: list[dict], notas: list[dict], caps: list[dict]) -> str:
    c = caps[i]
    slug, titulo, p0, p1 = c['slug'], c['titulo'], c['p0'], c['p1']
    doc_id = f'{LIBRO}-{slug}'
    mios = [b for b in bloques if b['cap'] == i]
    notas_mias = [n for n in notas if n['cap'] == i]
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    for b in mios:
        if b['tipo'] == 'h3':
            por_pagina[b['pag']].append(f'<h3>{esc(b["texto"])}</h3>')
        else:
            cabeza = f'<strong class="rotulo">{esc(b["cabeza"])}</strong> ' if b.get('cabeza') else ''
            por_pagina[b['pag']].append(f'<p>{cabeza}{esc(b["texto"])}</p>')
    marcas_titulo = ''.join(f'{M0}{n}{M1}' for n in CAPITULOS_MARCAS.get(i, []))
    secciones = []
    for n in range(p0, p1 + 1):
        cabeza = f'<h2>{esc(titulo + marcas_titulo)}</h2>' if n == p0 else ''
        mias = [x for x in notas_mias if x['pag'] == n]
        if mias:
            lista = ''.join(f'<div class="nota"><sup>{x["n"]}</sup> {esc(x["texto"])}</div>' for x in mias)
            pie = f'<details class="notas-pagina"><summary>Notas ({len(mias)})</summary>{lista}</details>'
        else:
            pie = ''
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={n - IMPRESA}">Ver página original</a></div>{cabeza}'
            f'{"".join(por_pagina[n])}{pie}</section>')
    anterior = caps[i - 1] if i else None
    siguiente = caps[i + 1] if i + 1 < len(caps) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior["slug"]}.html"><span>← Anterior</span>{esc(anterior["titulo"])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente["slug"]}.html"><span>Siguiente →</span>{esc(siguiente["titulo"])}</a>'
    nota = ('Sigmund Freud, «Tres ensayos de teoría sexual» (1905), traducción directa del alemán de José L. Etcheverry, '
            'Obras completas, vol. VII, Amorrortu, con notas y comentarios de James Strachey. Texto digital del PDF '
            '(OCR), sin cotejar con el impreso: puede conservar erratas. Las páginas son las de la edición impresa y '
            'enlazan con su página del PDF. Los pasajes entre corchetes son aclaraciones del editor; las llaves {…} '
            'traen el término alemán; «Agregado en 1910, 1915, 1920 o 1924» marca lo que Freud sumó en ediciones '
            'posteriores. Las notas al pie (incluidas las agregadas en esas ediciones) están plegadas al final de la '
            'página donde empiezan y no se leen en voz alta; sus llamadas en el texto aparecen sólo donde fue posible '
            'ubicarlas con seguridad. Quedan fuera la nota introductoria de Strachey y el apéndice final.')
    mapa = json.dumps({str(n): f'{k["slug"]}.html' for k in caps for n in range(k['p0'], k['p1'] + 1)},
                      separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}#reading .rotulo{font-weight:650;color:var(--accent)}'
        '.notas-pagina{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:22px 0 6px;padding-top:10px}.notas-pagina summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.nota sup{font-weight:700;margin-right:3px}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    primera, ultima = caps[0]['p0'], caps[-1]['p1']
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{html.escape(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, caps)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{primera}" max="{ultima}" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {AUTORIA}</div><h1>{html.escape(titulo)}</h1><p class="author">{AUTORIA} · {html.escape(EDICION)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{c["palabras"]:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{html.escape(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def entrada(caps: list[dict]) -> dict:
    return {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{caps[0]["slug"]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Obra de 1905 en la que Freud expone su teoría de la sexualidad: las aberraciones sexuales, la '
                       'sexualidad infantil y las metamorfosis de la pubertad, con los prólogos de las ediciones '
                       'posteriores, los agregados de 1910 a 1924 y el resumen final. Traducción de José L. Etcheverry '
                       '(Amorrortu). Edición dividida en siete capítulos, con voz. Texto digital del PDF; las notas al '
                       'pie van plegadas y sin audio.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c["slug"]}', 'title': c['titulo'], 'file': f'textos/{LIBRO}/{c["slug"]}.html',
                      'pages': [c['p0'], c['p1']]} for c in caps],
    }


def main() -> None:
    bloques, notas, avisos = bloques_del_libro()
    caps = capitulos(bloques, notas)
    if '--ids' in sys.argv:
        for c in caps:
            print(f'{LIBRO}-{c["slug"]}')
        return
    if '--volcar-todo' in sys.argv:
        for n in range(PRIMERA, ULTIMA + 1):
            print(f'=== PDF {n}')
            for b in bloques:
                if b['pdf'] == n:
                    cab = f"«{b['cabeza']}» " if b.get('cabeza') else ''
                    print(f"[{b['tipo']}] {cab}{LLAMADA.sub(lambda m: '^' + m.group(1), b['texto'])}\n")
            for x in notas:
                if x['pdf'] == n:
                    print(f"[nota {x['n']}] {x['texto']}\n")
        return
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pdf'] == n:
                cab = f"«{b['cabeza']}» " if b.get('cabeza') else ''
                print(f"[{b['tipo']}] {cab}{LLAMADA.sub(lambda m: '^' + m.group(1), b['texto'])}\n")
        for x in notas:
            if x['pdf'] == n:
                print(f"[nota {x['n']}] {x['texto']}\n")
        return
    if '--avisos' in sys.argv:
        print('\n'.join(avisos))
        return
    if '--resumen' in sys.argv:
        for k, c in enumerate(caps):
            bs = [b for b in bloques if b['cap'] == k]
            ns = [x for x in notas if x['cap'] == k]
            print(f"{c['titulo']:<40} pp.{c['p0']}-{c['p1']} {len(bs):>4} bloques {c['palabras']:>6} pal. {len(ns):>3} notas")
        print(f'{len(avisos)} avisos (python3 scripts/crear-freud-tres-ensayos.py --avisos)')
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c["slug"]}.html').write_text(construir(i, bloques, notas, caps), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        ENTRADA.write_text(json.dumps(entrada(caps), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('escritos', len(caps), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
