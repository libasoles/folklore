#!/usr/bin/env python3
"""Crea la edición de lectura de «Ritual y religión en la formación de la humanidad» de Roy A. Rappaport
(Cambridge University Press, Madrid, 2001; traducción de Sabino Perea).

Fuente: PDF de archive.org (https://archive.org/details/rappaport-roy-a.-ritual-y-religion-en-la-formacion-de-la-humanidad-ocr-2001,
licencia CC BY-ND 4.0), guardado como libros originales/rappaport-ritual-religion.pdf. Es un escaneo (fotocopia bitonal) de
665 hojas con capa de texto de ABBYY FineReader. Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar de
Python; las notas al pie se vuelven a reconocer con tesseract (español) dentro de Docker (imagen lector-ocr).

    python3 scripts/crear-rappaport.py                  # escribe textos/rappaport-ritual-religion/*.html y el catálogo
    python3 scripts/crear-rappaport.py --resumen        # capítulos, bloques, palabras, notas, avisos
    python3 scripts/crear-rappaport.py --volcar 21      # bloques de una hoja del PDF
    python3 scripts/crear-rappaport.py --titulos        # títulos de sección detectados
    python3 scripts/crear-rappaport.py --ocr-notas      # (una vez) recorta y reconoce las notas con tesseract/Docker
    python3 scripts/crear-rappaport.py --ocr-completo    # (una vez) segunda lectura de todas las hojas con tesseract
    python3 scripts/crear-rappaport.py --ocr-paginas    # (una vez) reconoce con tesseract las hojas 14-15 (capa de texto ilegible)
    python3 scripts/crear-rappaport.py --ids

Después, generar los audios de cada capítulo:
    uv run --no-project --with edge-tts scripts/generar-audios.py rappaport-ritual-religion-<capítulo>

Quedan fuera: cubierta, créditos, índice impreso (lo reemplaza el índice lateral), bibliografía e índice analítico
(hojas 627-665). Las notas al pie van plegadas al final de cada capítulo y no se leen en voz alta.
"""
from __future__ import annotations

import collections
import html
import json
import re
import statistics
import subprocess
import sys
import unicodedata
from pathlib import Path

LETRAS = r'A-Za-zÁÉÍÓÚÑÜáéíóúñü'
RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / 'libros originales' / 'rappaport-ritual-religion.pdf'
PDF_URL = '/libros%20originales/rappaport-ritual-religion.pdf'
LIBRO = 'rappaport-ritual-religion'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'rappaport'
TITULO_LIBRO = 'Ritual y religión en la formación de la humanidad'
AUTORIA = 'Roy A. Rappaport'
EDICION = 'Traducción de Sabino Perea · Cambridge University Press, Madrid, 2001'
SECCION = 'simbolos'

# (archivo, título, hoja inicial del PDF, hoja final del PDF, texto con que empieza el cuerpo en la hoja inicial)
CAPITULOS = [
    ('presentacion', 'Presentación', 6, 12, None),
    ('prologo', 'Prólogo', 13, 16, None),
    ('capitulo-1', '1. Introducción', 17, 50, 'El objetivo principal'),
    ('capitulo-2', '2. El ritual y sus formas', 51, 112, 'Es posible, y puede'),
    ('capitulo-3', '3. Mensajes autorreferenciales', 113, 162, 'Nos ocuparemos en este'),
    ('capitulo-4', '4. Representaciones de significado', 163, 204, 'A la compleja relación'),
    ('capitulo-5', '5. Palabra y acto; forma y sustancia', 205, 242, 'Los seres humanos poseen'),
    ('capitulo-6', '6. Tiempo y orden litúrgico', 243, 305, 'He empleado el término'),
    ('capitulo-7', '7. Intervalos, eternidad y communitas', 306, 332, 'Hemos sido transportados'),
    ('capitulo-8', '8. Simultaneidad y jerarquía', 333, 385, 'Al principio del capítulo 6'),
    ('capitulo-9', '9. La idea de lo sagrado', 386, 432, 'Hasta ahora hemos dejado'),
    ('capitulo-10', '10. La santificación', 433, 474, 'Hasta el momento hemos'),
    ('capitulo-11', '11. Verdad y orden', 475, 507, 'La esencia de lo sagrado'),
    ('capitulo-12', '12. Lo numinoso, lo santo y lo divino', 508, 552, 'Tal como dijimos'),
    ('capitulo-13', '13. La religión en la adaptación', 553, 594, 'Los ejes pr'),
    ('capitulo-14', '14. La ruptura de lo santo y su salvación', 595, 626, 'Para quienes han vivido'),
]
# Hojas del PDF sin texto aprovechable (cubierta/imagen) que se omiten del cuerpo.
ENCABEZADO_Y = 41         # por encima: encabezado corrido
FOLIO_Y = 563             # por debajo: folio
SALTO_SECCION = 22        # hueco vertical que precede a un título de sección
INTERLINEA = 8.6          # hueco máximo entre renglones de un mismo párrafo/título
SANGRIA = 9               # sangría de primera línea (puntos PDF)
CORTE = 28                # renglón que termina así antes del margen derecho cierra párrafo


# ───────────────────────────── lectura del PDF ─────────────────────────────

RE_LINEA = re.compile(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', re.S)
RE_PAL = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
RE_PAG = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">')


def bbox() -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'bbox.html'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(PDF), str(cache)], check=True)
    return cache.read_text(encoding='utf-8')


def _paginas_abbyy() -> dict[int, dict]:
    out = {}
    for n, pg in enumerate(re.split(r'(?=<page )', bbox())[1:], 1):
        m = RE_PAG.match(pg)
        lineas = []
        for a, b, c, d, cuerpo in RE_LINEA.findall(pg):
            ws = [(html.unescape(w[4]), float(w[0]), float(w[1]), float(w[2]), float(w[3])) for w in RE_PAL.findall(cuerpo)]
            if not ws:
                continue
            lineas.append({'x0': float(a), 'y0': float(b), 'x1': float(c), 'y1': float(d), 'h': float(d) - float(b),
                           't': ' '.join(w[0] for w in ws), 'ws': ws})
        lineas.sort(key=lambda l: (l['y0'], l['x0']))
        out[n] = {'w': float(m.group(1)), 'h': float(m.group(2)), 'lineas': lineas}
    return out


_PGS = None


def paginas_pdf() -> dict[int, dict]:
    """Hojas del PDF con la capa de ABBYY ya cotejada con la segunda lectura de tesseract (si existe)."""
    global _PGS
    if _PGS is None:
        _PGS = _paginas_abbyy()
        mejorar(_PGS)
    return _PGS


def texto_ocr(nombre: str) -> dict:
    ruta = CACHE / nombre
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.exists() else {}


# ───────────────────────────── segunda lectura (tesseract) ─────────────────────────────

RE_NUCLEO = re.compile(rf'^([^{LETRAS}0-9]*)(.*?)([^{LETRAS}0-9]*)$', re.S)
RE_PALABRA = re.compile(rf'^[{LETRAS}]{{2,}}$')


def nucleo(tok: str) -> tuple[str, str, str]:
    return RE_NUCLEO.match(tok).groups()


def clave_tok(tok: str) -> str:
    return nucleo(tok.replace('\u00ad', ''))[1].lower()


def mejorar(pgs) -> dict:
    """Cotejo de las dos lecturas (ABBYY y tesseract): donde difieren palabra por palabra, se queda la que existe en el
    vocabulario del propio libro (palabras en que ambas lecturas coinciden). Modifica `pgs` y devuelve estadísticas."""
    import difflib
    carpeta = CACHE / 'tess'
    if not any(carpeta.glob('h-*.txt')):
        return {}
    tess = {}
    abbyy = {}
    for n in pgs:
        f = carpeta / f'h-{n:03d}.txt'
        if not f.exists():
            continue
        tess[n] = f.read_text(encoding='utf-8').split()
        abbyy[n] = [w for l in pgs[n]['lineas'] for w in l['ws']]
    vocab: collections.Counter = collections.Counter()
    ops: dict[int, list] = {}
    for n in tess:
        a = [clave_tok(w[0]) for w in abbyy[n]]
        t = [clave_tok(w) for w in tess[n]]
        sm = difflib.SequenceMatcher(None, a, t, autojunk=False)
        ops[n] = sm.get_opcodes()
        for tag, i1, i2, j1, j2 in ops[n]:
            if tag == 'equal':
                vocab.update(x for x in a[i1:i2] if RE_PALABRA.match(x))
    stats = collections.Counter()
    for n in tess:
        palabras = abbyy[n]
        cambios = {}
        for tag, i1, i2, j1, j2 in ops[n]:
            if tag != 'replace':
                continue
            A = [palabras[i][0] for i in range(i1, i2)]
            T = tess[n][j1:j2]
            ka = [clave_tok(x) for x in A]
            kt = [clave_tok(x) for x in T]
            i = j = 0
            while i < len(A) and j < len(T):
                ca, ct = ka[i], kt[j]
                if not RE_PALABRA.match(ct):
                    j += 1
                    continue
                if '\u00ad' in A[i] or A[i].endswith('-'):
                    i += 1
                    j += 1
                    continue
                if abs(len(ca) - len(ct)) <= 2 and difflib.SequenceMatcher(None, ca, ct).ratio() >= 0.6:
                    fa, ft = vocab[ca], vocab[ct]
                    fragmento = (ct.startswith(ca) or ct.endswith(ca) or ca.startswith(ct) or ca.endswith(ct)) \
                        and not (len(ct) - len(ca) == 1 and fa == 0)
                    if ca != ct and not fragmento and ft > 0 and (fa == 0 or (fa <= 1 and ft >= 20)):
                        pre, _, suf = nucleo(A[i])
                        cambios[i1 + i] = pre + nucleo(T[j])[1] + suf
                        stats['cambios'] += 1
                    elif ca != ct and fa == 0 and ft == 0:
                        stats['dudosas'] += 1
                    i += 1
                    j += 1
                elif i + 1 < len(A) and RE_PALABRA.match(ka[i] + ka[i + 1]) and ka[i] + ka[i + 1] == ct \
                        and vocab[ct] > 0 and (vocab[ka[i]] == 0 or vocab[ka[i + 1]] == 0):
                    pre, _, _ = nucleo(A[i])
                    _, _, suf = nucleo(A[i + 1])
                    cambios[i1 + i] = pre + nucleo(T[j])[1] + suf
                    cambios[i1 + i + 1] = ''
                    stats['unidas'] += 1
                    i += 2
                    j += 1
                elif len(A) - i > len(T) - j:
                    i += 1
                else:
                    j += 1
        if cambios:
            k = 0
            for l in pgs[n]['lineas']:
                nuevos = []
                for w in l['ws']:
                    if k in cambios:
                        w = (cambios[k],) + w[1:]
                    nuevos.append(w)
                    k += 1
                l['ws'] = nuevos
                l['t'] = ' '.join(w[0] for w in nuevos if w[0])
        else:
            pass
    return dict(stats)


# ───────────────────────────── limpieza ─────────────────────────────

VOCAB: collections.Counter = collections.Counter()
COMPUESTOS: set[str] = set()


def unir(a: str, b: str) -> str:
    """Une dos renglones. Guion blando (U+00AD) o guion final: se suprime salvo compuesto con guion presente en el libro."""
    a = a.rstrip()
    if a.endswith('\u00ad'):
        return a[:-1] + b.lstrip()
    m = re.search(rf'([{LETRAS}]+)-$', a)
    if m and b[:1].isalpha():
        sig = re.match(rf'[{LETRAS}]+', b).group(0)
        comp = f'{m.group(1)}-{sig}'.lower()
        if comp in COMPUESTOS and VOCAB[(m.group(1) + sig).lower()] == 0:
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


def limpiar(t: str) -> str:
    t = t.replace('\u00ad', '')
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s+([,.;:!?»”)\]])', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    return t


def juntar_palabras(ws) -> str:
    """Texto de un renglón; si viene deletreado (versalitas «L a o r g a…») recompone las palabras por los huecos."""
    if sum(len(w[0]) for w in ws) / max(1, len(ws)) > 1.8:
        return ' '.join(w[0] for w in ws)
    gaps = [ws[i + 1][1] - ws[i][3] for i in range(len(ws) - 1)]
    if not gaps:
        return ws[0][0]
    med = statistics.median(gaps)
    out = ws[0][0]
    for g, w in zip(gaps, ws[1:]):
        out += (' ' if g > max(2.6, med * 1.9) else '') + w[0]
    return out


# ───────────────────────────── estructura de página ─────────────────────────────

def folio_de(lineas) -> int | None:
    for l in lineas:
        if l['y0'] > FOLIO_Y or (l['y0'] < ENCABEZADO_Y and l['x1'] - l['x0'] < 30):
            m = re.fullmatch(r'\D{0,2}(\d{1,3})\D{0,2}', l['t'].strip())
            if m:
                return int(m.group(1))
    return None


def es_mancha(l) -> bool:
    """Manchas del escaneo que el OCR leyó como texto ('ji', '/■', 'í.i j¡!.- *J|J')."""
    t = l['t'].strip()
    letras = len(re.findall(rf'[{LETRAS}]', t))
    if len(t) <= 4 and not re.search(rf'[{LETRAS}]{{2}}', t):
        return True
    return len(t) <= 20 and (letras < 0.6 * len(t.replace(' ', '')) or l['h'] < 5.2)


def sin_manchas_laterales(ls):
    """Quita las manchas de los bordes que el OCR pegó al principio o al final de un renglón («i », «■ », « |»)."""
    def basura(w):
        t = w[0]
        return len(t) <= 2 and (not re.search(rf'[{LETRAS}]', t) or (len(t) == 1 and t not in 'aAoOyYeEuU¿¡'))
    for l in ls:
        ws = l['ws']
        while len(ws) > 3 and basura(ws[0]) and ws[1][1] - ws[0][1] > 5:
            ws = ws[1:]
        while len(ws) > 3 and basura(ws[-1]) and ws[-1][1] - ws[-2][3] > 4.5:
            ws = ws[:-1]
        if ws is not l['ws']:
            l['ws'] = ws
            l.update(x0=ws[0][1], x1=ws[-1][3], t=' '.join(w[0] for w in ws if w[0]))
    return ls


def fusionar(ls):
    """Une los fragmentos del OCR que están en un mismo renglón (mismo borde inferior, uno junto a otro)."""
    out: list[dict] = []
    for l in sorted(ls, key=lambda l: (l['y1'], l['x0'])):
        if out and abs(out[-1]['y1'] - l['y1']) < 2.5 and l['x0'] >= out[-1]['x0']:
            a = out[-1]
            a['ws'] = sorted(a['ws'] + l['ws'], key=lambda w: w[1])
            a.update(x1=max(a['x1'], l['x1']), y0=min(a['y0'], l['y0']), h=max(a['y1'], l['y1']) - min(a['y0'], l['y0']),
                     t=' '.join(w[0] for w in a['ws']))
        else:
            out.append(dict(l))
    return sorted(out, key=lambda l: (l['y0'], l['x0']))


def estructura(n: int, pg: dict, inicio: str | None, rot: dict) -> dict:
    """Separa de una hoja: cuerpo (renglones), notas (renglones al pie) y folio."""
    if str(n) in rot:        # hoja reconocida de nuevo con tesseract (texto plano)
        ls = [l for l in rot[str(n)]['lineas'] if ENCABEZADO_Y - 6 <= l['y0'] <= FOLIO_Y and len(l['t']) > 8]
        return {'folio': rot[str(n)].get('folio'), 'cuerpo': ls, 'notas': [], 'plano': True}
    ls = [l for l in pg['lineas'] if not (l['h'] > 12 and len(l['t']) < 3)]
    folio = folio_de(ls)
    ls = sin_manchas_laterales(fusionar(ls))
    ls = [l for l in ls if ENCABEZADO_Y <= l['y0'] <= FOLIO_Y]
    ls = [l for l in ls if not es_mancha(l)]
    if inicio is not None:   # primera hoja de capítulo: descartar rótulo, número y ruido previos al texto
        k = next((i for i, l in enumerate(ls) if re.sub(r'[^\w]', '', l['t'])[:len(re.sub(r'[^\w]', '', inicio))].lower()
                  == re.sub(r'[^\w]', '', inicio).lower()), None)
        if k is None:
            k = next((i for i, l in enumerate(ls) if inicio[:10].lower() in l['t'].lower()), None)
        if k is None:
            raise SystemExit(f'No encuentro el comienzo «{inicio}» en la hoja {n}')
        ls = ls[k:]
    # notas: racha final de renglones de cuerpo menor (h < 8) que llega hasta el pie
    i = len(ls)
    while i > 0 and ls[i - 1]['h'] < 8:
        i -= 1
    # ...o racha final con interlineado de nota (≈10 pt; el cuerpo va a ≈13,7) que sigue a un hueco de separación
    for s in range(0, i - 1):
        hueco = ls[s]['y0'] - ls[s - 1]['y1'] if s else 99
        if hueco < 16 or ls[s + 1]['y0'] - ls[s]['y0'] > 12.5:
            continue
        pasos = [ls[k + 1]['y0'] - ls[k]['y0'] for k in range(s, i - 1)]
        if all(not 13.2 <= p <= 14.8 for p in pasos) and len(pasos) >= 1:
            i = min(i, s)
            break
    notas = ls[i:]
    cuerpo = ls[:i]
    # un título numerado al pie de la hoja (en versalitas, de cuerpo menor) cae en la racha de notas: devolverlo al cuerpo
    if notas and re.match(r'^\s*\d{1,2}\s?[.,]\s*\S', notas[0]['t']) and len(notas[0]['t']) < 140:
        k = 1
        while k < min(3, len(notas)) and notas[k]['y0'] - notas[k - 1]['y1'] <= INTERLINEA and len(notas[k]['t']) < 60:
            k += 1
        cuerpo += notas[:k]
        notas = notas[k:]
    # un título en versalitas (h pequeña) al pie con renglones de cuerpo encima no es nota: se deja pasar
    return {'folio': folio, 'cuerpo': cuerpo, 'notas': notas, 'plano': False}


# ───────────────────────────── nuevo reconocimiento (tesseract en Docker) ─────────────────────────────

DPI = 400
IMAGEN_DOCKER = 'lector-ocr:latest'     # tesseract + idioma spa + Pillow


def tsv_a_lineas(ruta: Path, x_off: float, y_off: float, esc: float) -> list[dict]:
    """Líneas de un TSV de tesseract en coordenadas de hoja (puntos PDF)."""
    grupos: dict[tuple, list] = collections.defaultdict(list)
    for fila in ruta.read_text(encoding='utf-8').splitlines()[1:]:
        c = fila.split('\t')
        if len(c) < 12 or c[0] != '5' or not c[11].strip():
            continue
        grupos[(c[2], c[3], c[4])].append((int(c[6]), int(c[7]), int(c[8]), int(c[9]), c[11]))
    out = []
    for ws in grupos.values():
        ws.sort()
        x0, y0 = min(w[0] for w in ws), min(w[1] for w in ws)
        x1, y1 = max(w[0] + w[2] for w in ws), max(w[1] + w[3] for w in ws)
        out.append({'x0': x_off + x0 / esc, 'y0': y_off + y0 / esc, 'x1': x_off + x1 / esc, 'y1': y_off + y1 / esc,
                    'h': (y1 - y0) / esc, 't': ' '.join(w[4] for w in ws)})
    return sorted(out, key=lambda l: (l['y0'], l['x0']))


def ocr_notas() -> None:
    """Recorta el bloque de notas de cada hoja y lo reconoce de nuevo con tesseract (la capa de ABBYY es muy ruidosa)."""
    pgs = paginas_pdf()
    carpeta = CACHE / 'notas'
    carpeta.mkdir(parents=True, exist_ok=True)
    esc = DPI / 72
    jobs = {}
    for c in CAPITULOS:
        for n in range(c[2], c[3] + 1):
            if n in (14, 15):
                continue
            e = estructura(n, pgs[n], c[4] if n == c[2] else None, {})
            if not e['notas']:
                continue
            y0 = max(ENCABEZADO_Y, e['notas'][0]['y0'] - 3)
            y1 = min(FOLIO_Y, e['notas'][-1]['y1'] + 3)
            x0 = max(0, min(l['x0'] for l in e['notas']) - 6)
            x1 = min(pgs[n]['w'], max(l['x1'] for l in e['notas']) + 6)
            png = carpeta / f'p{n:03d}'
            subprocess.run(['pdftoppm', '-r', str(DPI), '-f', str(n), '-l', str(n), '-gray', '-png', '-singlefile',
                            '-x', str(int(x0 * esc)), '-y', str(int(y0 * esc)), '-W', str(int((x1 - x0) * esc)),
                            '-H', str(int((y1 - y0) * esc)), str(PDF), str(png)], check=True)
            jobs[n] = (x0, y0)
    (carpeta / 'trabajos.json').write_text(json.dumps(jobs), encoding='utf-8')
    subprocess.run(['docker', 'run', '--rm', '-v', f'{carpeta}:/w', '-w', '/w', IMAGEN_DOCKER, 'sh', '-c',
                    'for f in p*.png; do tesseract "$f" "${f%.png}" -l spa --psm 6 tsv >/dev/null 2>&1; done'], check=True)
    out = {}
    for n, (x0, y0) in jobs.items():
        out[str(n)] = tsv_a_lineas(carpeta / f'p{n:03d}.tsv', x0, y0, esc)
    (CACHE / 'notas-ocr.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    print('notas reconocidas en', len(out), 'hojas')


def ocr_completo() -> None:
    """Reconoce de nuevo con tesseract (español) todas las hojas del cuerpo: segunda lectura para cotejar con ABBYY."""
    carpeta = CACHE / 'tess'
    carpeta.mkdir(parents=True, exist_ok=True)
    subprocess.run(['pdftoppm', '-r', '300', '-f', '6', '-l', '626', '-gray', '-png', str(PDF), str(carpeta / 'h')], check=True)
    subprocess.run(['docker', 'run', '--rm', '-v', f'{carpeta}:/w', '-w', '/w', '-e', 'OMP_THREAD_LIMIT=1', IMAGEN_DOCKER, 'sh', '-c',
                    'ls h-*.png | xargs -P 5 -I{} sh -c \'f={}; [ -f "${f%.png}.txt" ] || tesseract "$f" "${f%.png}" -l spa --psm 4 >/dev/null 2>&1\''],
                   check=True)
    print('hojas reconocidas:', len(list(carpeta.glob('h-*.txt'))))


def ocr_titulos() -> None:
    """Recorta cada título detectado y lo reconoce con tesseract, para cotejarlo con la capa de ABBYY."""
    caps, _, _ = bloques_del_libro()
    carpeta = CACHE / 'titulos'
    carpeta.mkdir(parents=True, exist_ok=True)
    esc = 400 / 72
    lista = []
    for c, d in zip(CAPITULOS, caps):
        cnt: collections.Counter = collections.Counter()
        for b in d['bloques']:
            if b['tipo'] != 'h':
                continue
            i = cnt[b['pag']]
            cnt[b['pag']] += 1
            x0, y0, x1, y1 = b['caja']
            nombre = f"t{b['pag']:03d}_{i}"
            subprocess.run(['pdftoppm', '-r', '400', '-f', str(b['pag']), '-l', str(b['pag']), '-gray', '-png', '-singlefile',
                            '-x', str(int(x0 * esc)), '-y', str(int(y0 * esc)), '-W', str(int((x1 - x0) * esc)),
                            '-H', str(int((y1 - y0) * esc)), str(PDF), str(carpeta / nombre)], check=True)
            lista.append((nombre, b['texto']))
    subprocess.run(['docker', 'run', '--rm', '-v', f'{carpeta}:/w', '-w', '/w', IMAGEN_DOCKER, 'sh', '-c',
                    'for f in t*.png; do tesseract "$f" "${f%.png}" -l spa --psm 6 >/dev/null 2>&1; done'], check=True)
    for nombre, abbyy in lista:
        t = (carpeta / f'{nombre}.txt').read_text(encoding='utf-8').strip().replace('\n', ' ')
        print(f'{nombre}\n   abbyy: {abbyy}\n   tess : {t}')


def ocr_paginas() -> None:
    """Hojas 14 y 15: la capa de texto de ABBYY salió girada y es ilegible; se reconocen de nuevo con tesseract."""
    carpeta = CACHE / 'giradas'
    carpeta.mkdir(parents=True, exist_ok=True)
    esc = 300 / 72
    for n in (14, 15):
        subprocess.run(['pdftoppm', '-r', '300', '-f', str(n), '-l', str(n), '-gray', '-png', '-singlefile',
                        str(PDF), str(carpeta / f'o{n:03d}')], check=True)
    subprocess.run(['docker', 'run', '--rm', '-v', f'{carpeta}:/w', '-w', '/w', IMAGEN_DOCKER, 'sh', '-c',
                    'for f in o*.png; do tesseract "$f" "${f%.png}" -l spa --psm 4 tsv >/dev/null 2>&1; done'], check=True)
    out = {}
    for n in (14, 15):
        out[str(n)] = {'folio': {14: 18, 15: 19}[n], 'lineas': tsv_a_lineas(carpeta / f'o{n:03d}.tsv', 0, 0, esc)}
    (CACHE / 'paginas-ocr.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    print('hojas giradas reconocidas')


# ───────────────────────────── bloques ─────────────────────────────

# Títulos de sección: texto reconocido (sólo letras, minúsculas) → título impreso. Las versalitas del escaneo salen
# deletreadas y con errores; los títulos se fijan a mano contra la imagen. Vacío = no es un título.
TITULOS: dict[tuple[int, int], str | None] = {
    (20, 0): '1. La evolución de la humanidad', (24, 0): '2. La adaptación', (27, 0): '3. El símbolo',
    (29, 0): '4. La gran inversión', (31, 0): '5. La mentira', (43, 0): '6. La alternativa',
    (52, 0): '1. Definición de ritual', (54, 0): '2. Las implicaciones lógicas de la forma del ritual',
    (57, 0): '3. Ritual y causa formal', (58, 0): '4. Forma y sustancia en el ritual',
    (62, 0): '5. La primera característica del ritual: ha sido codificado por alguien diferente de los participantes',
    (65, 0): '6. La segunda característica: formalidad (como decoro)',
    (68, 0): '7. La tercera característica: inmutabilidad (más o menos)',
    (70, 0): '8. La cuarta característica: la ejecución (ritual y otras formas de ejecución)',
    (81, 0): '9. La quinta característica: formalidad (frente a eficacia física)',
    (88, 0): '10. Ritual como comunicación', (91, 0): '11. Mensajes autorreferenciales y canónicos',
    (94, 0): '12. Símbolos, índices y las dos corrientes de mensajes', (101, 0): 'Apéndice',
    (114, 0): '1. Sobre los niveles del significado',
    (119, 0): '2. Variación e indexación en el ciclo del ritual de los Maring',
    (124, 0): '3. Índice, icono y número en el ciclo ritual de los Maring',
    (127, 0): '4. Índices naturales en el ciclo de los Maring', (127, 1): None,
    (129, 0): '5. Mensajes ordinales y cardinales',
    (133, 0): '6. La cuantificación y la representación sustancial de lo incorpóreo',
    (135, 0): '7. La representación digital de procesos analógicos',
    (139, 0): '8. El aspecto binario de la celebración ritual',
    (151, 0): '9. La celebración del ritual y la articulación de sistemas distintos',
    (156, 0): '10. La celebración del ritual y el amortiguamiento frente a la ruptura',
    (165, 0): '1. Lo físico y significativo', (172, 0): '2. Actos discursivos',
    (175, 0): '3. La especial relación entre los rituales y performatividad',
    (178, 0): '4. La primera función fundamental del ritual', (180, 0): '5. Aceptación, creencia y conformidad',
    (186, 0): '6. Performativas, metaperformativas y el establecimiento de la convención',
    (189, 0): '7. Ritual y práctica diaria en el establecimiento de la convención',
    (196, 0): '8. La moralidad intrínseca a la estructura del ritual', (199, 0): '9. Ritual y mito, y drama',
    (203, 0): '10. El ritual como acto social básico',
    (207, 0): '1. La materialización de lo inmaterial', (211, 0): '2. Objetos especiales y objetos cotidianos',
    (213, 0): '3. Actos y agentes', (215, 0): '4. Predicación y metáfora', (219, 0): '5. Palabras rituales',
    (222, 0): '6. La unión de forma y sustancia', (225, 0): '7. La unión de forma y sustancia como acto creador',
    (237, 0): '8. Ritual, creación y normalización de la convención',
    (244, 0): '1. Las dimensiones de los órdenes litúrgicos',
    (245, 0): '2. San Agustín, San Emilio, el tiempo y las categorías',
    (251, 0): '3. Experiencia temporal y orden público', (254, 0): '4. Sucesión, división, periodo e intervalo',
    (260, 0): '5. Principios temporales', (268, 0): '6. Las bases de la recurrencia',
    (271, 0): '7. Programación y sociedades', (276, 0): '8. La organización temporal de actividades',
    (280, 0): '9. Regularidad, extensión y frecuencia', (281, 0): 'Regularidad y regulación',
    (284, 0): 'Frecuencia y extensión', (287, 0): 'Extensión', (289, 0): 'Frecuencia',
    (291, 0): 'Frecuencia, ética y complejidad social', (293, 0): 'Frecuencia y restricción',
    (296, 0): 'Regularidad, extensión y frecuencia: a modo de resumen', (298, 0): '10. Secuencia y espacio',
    (306, 0): '1. El tiempo fuera del tiempo', (311, 0): '2. Tiempo y consciencia',
    (314, 0): '3. Tiempo, regiones temporales y tiempo fuera del tiempo',
    (317, 0): '4. Frecuencia y fuerza de enlace', (319, 0): '5. Coordinación, communitas y neurofisiología',
    (324, 0): '6. Eternidad', (328, 0): '7. Mito e historia', (330, 0): '8. Lo innumerable frente a lo eterno',
    (334, 0): '1. El yu min rumbim', (352, 0): '2. Lenguaje y liturgia', (354, 0): '3. Análisis frente a ejecución',
    (360, 0): '4. Representaciones rituales e hiperrealidad', (368, 0): '5. La reparación del mundo',
    (369, 0): '6. La dimensión jerárquica de los órdenes litúrgicos',
    (386, 0): '1. Definición de santidad', (392, 0): '2. La santidad como una propiedad del discurso',
    (394, 0): '3. El fundamento de la santidad', (399, 0): '4. Los axiomas y los Postulados Sagrados Fundamentales',
    (403, 0): '5. Santidad, reglas heurísticas y dogma básico',
    (407, 0): '6. Santidad, incuestionabilidad y verdad de las cosas', (413, 0): '7. Divinidad, verdad y orden',
    (421, 0): '8. Las verdades de la santidad y la deuteroverdad',
    (438, 0): '1. Las expresiones santificadas', (441, 0): '2. Falsedad, alienación, santidad y adaptación',
    (447, 0): '3. Variaciones importantes en la santificación', (449, 0): '4. Santidad, comunidad y comunicación',
    (452, 0): '5. Lo sagrado, lo santificado y la invariabilidad relativa',
    (478, 0): '1. El Logos', (486, 0): '2. Los Logoi',
    (512, 0): '1. La experiencia religiosa y lo numinoso en William James, Rudolph Otto y Emile Durkheim',
    (521, 0): '2. Orden, desorden y trascendencia', (523, 0): '3. La gracia', (526, 0): '4. Gracia y arte',
    (530, 0): '5. El aprendizaje ritual', (533, 0): '6. De nuevo acerca del significado y la significación',
    (539, 0): '7. La creencia', (541, 0): '8. La idea de lo divino', (544, 0): '9. Ilusión y verdad',
    (551, 0): '10. Los fundamentos de la humanidad',
    (555, 0): '1. Una nueva definición de la adaptación', (558, 0): '2. La adaptación como mantenimiento de la verdad',
    (560, 0): '3. La autorregulación', (563, 0): '4. Los conceptos religiosos en la adaptación humana',
    (570, 0): '5. La estructura de los procesos de adaptación',
    (574, 0): '6. Los requisitos estructurales de la capacidad de adaptación',
    (578, 0): '7. La organización jerárquica de la directriz, el valor y la santidad',
    (581, 0): '8. Santidad, vacuidad, misterio y adaptabilidad', (583, 0): '9. La cibernética de lo santo',
    (596, 0): '1. Lo natural y lo antinatural', (597, 0): '2. Santidad y especificidad',
    (600, 0): '3. Supersantificación, idolatría e inadaptación', (602, 0): '4. Verdad adaptativa y falsedad',
    (603, 0): '5. Idolatría y escritura', (605, 0): '6. La santidad, el poder y las mentiras de opresión',
    (607, 0): '7. La ruptura de lo santo y las mentiras diabólicas',
    (610, 0): '8. La inversión en el orden del conocimiento', (613, 0): '9. La contradicción fundamental de la humanidad',
    (615, 0): '10. La discordancia entre ley y significado', (619, 0): '11. La ciencia postmoderna y la religión natural',
}
RE_LLAMADA = re.compile(r'(?<=[a-záéíóúñü»”)])(?:(\d{1,2})|\^)(?=[\s,.;:)»”]|$)')


def clave(t: str) -> str:
    t = unicodedata.normalize('NFD', t.lower())
    return re.sub(r'[^a-z]', '', ''.join(c for c in t if unicodedata.category(c) != 'Mn'))


def folios(pgs, rot) -> dict[int, int]:
    """Folio impreso de cada hoja del PDF (se corrige con la secuencia lo que el OCR lee mal)."""
    out: dict[int, int] = {}
    pn, pf = None, None
    for c in CAPITULOS:
        for n in range(c[2], c[3] + 1):
            if str(n) in rot:
                f = rot[str(n)]['folio']
            else:
                f = folio_de([l for l in pgs[n]['lineas']])
            if pn is None:
                esperado = f if f is not None else n + 3
            else:
                esperado = pf + (n - pn)
            if f is not None and 0 <= f - esperado <= 3:
                esperado = f
            out[n] = esperado
            pn, pf = n, esperado
    return out


def es_titulo_run(ls, i):
    """¿Los renglones desde i forman un título de sección (1-3 renglones sueltos entre huecos grandes)?"""
    prev = ls[i - 1] if i else None
    gb = ls[i]['y0'] - prev['y1'] if prev else 99
    numerado = bool(re.match(r'^(?:\d{1,2}\s?[.,]?|1 1\s?[.,]|[SlI]\s?[.,]|lio\s?[.,])\s*[A-ZÁÉÍÓÚ£]', juntar_palabras(ls[i]['ws']) if 'ws' in ls[i] else ls[i]['t'])) and ls[i]['h'] < 11
    if gb < (9.5 if numerado else SALTO_SECCION) and not (prev is None):
        return 0
    j = i
    while j + 1 < len(ls) and ls[j + 1]['y0'] - ls[j]['y1'] <= INTERLINEA and j - i < 3:
        j += 1
    n = j - i + 1
    ga = ls[j + 1]['y0'] - ls[j]['y1'] if j + 1 < len(ls) else 99
    texto = ' '.join(l['t'] for l in ls[i:j + 1])
    if n > 3 or ga < 9.5 or len(texto) > 170 or (ga == 99 and not (numerado and prev is not None)):
        return 0
    if not numerado:      # sin número: corto, con mayúscula inicial y sin puntuación final (si no, es una línea de texto)
        t = texto.strip()
        if len(t) > 85 or not t[:1].isupper() or t[-1:] in '.:;,':
            return 0
    return n


def partir_pagina(n: int, e: dict, L_prev: tuple[float, float] | None):
    """Cuerpo de una hoja → lista de elementos [('h', texto, nivel) | ('l', renglón, cita)] en orden."""
    ls = e['cuerpo']
    if e['plano']:
        xs = sorted(l['x0'] for l in ls)
        L = xs[len(xs) // 6]
        return [('l', l, False) for l in ls], (L, max(l['x1'] for l in ls))
    base = [l for l in ls if l['h'] >= 8.5 and len(l['t']) > 30]
    if len(base) >= 4:
        xs0 = sorted(l['x0'] for l in base)
        xs1 = sorted(l['x1'] for l in base)
        L, R = xs0[len(xs0) // 8], xs1[len(xs1) * 7 // 8]
    else:
        L, R = L_prev or (min((l['x0'] for l in ls), default=40), max((l['x1'] for l in ls), default=300))
    out = []
    i = 0
    while i < len(ls):
        k = es_titulo_run(ls, i)
        if k:
            texto = ' '.join(juntar_palabras(l['ws']) for l in ls[i:i + k])
            out.append(('h', limpiar(texto), (min(l['x0'] for l in ls[i:i + k]) - 3, ls[i]['y0'] - 2,
                                              max(l['x1'] for l in ls[i:i + k]) + 3, ls[i + k - 1]['y1'] + 2)))
            i += k
            continue
        vecinas = [m['x0'] for m in base if abs(m['y0'] - ls[i]['y0']) <= 75]
        ls[i]['L'] = statistics.median(vecinas) if vecinas else L          # margen local (el escaneo está algo torcido)
        out.append(('l', ls[i], ls[i]['h'] < 8))
        i += 1
    return out, (L, R)


# ───────────────────────────── depuración del texto final ─────────────────────────────

def depurar(t: str) -> str:
    """Manchas y símbolos que el OCR leyó en lugar de espacios, comillas o paréntesis."""
    t = t.replace('\u00ad', '').replace('■', '').replace('•', '').replace('□', '').replace('®', '').replace('™', '')
    t = re.sub(r'(?<![\wáéíóúñü])\^(?=[A-Za-záéíóúñü])', '«', t)           # «^ritual» → ««ritual»
    t = re.sub(rf'(?<=[{LETRAS}])[\^_~](?=[{LETRAS}])', ' ', t)           # en_el, sus^caracteres
    t = re.sub(r'[\^_~]', '', t)
    t = re.sub(r'\{(?=[\wÁ-ú.])', '(', t)
    t = re.sub(r'(?<=[\wÁ-ú.])\}', ')', t)
    t = re.sub(r'(?<=\d)\|', ']', t)
    t = re.sub(r'(?<=\w)#(?=[\s.,;)]|$)', '»', t)
    t = re.sub(r'\s*\|\s*', ' ', t)
    t = re.sub(r'(?<=[a-záéíóúñ])-\s+[,.;|]\s*(?=[a-záéíóúñ])', '', t)
    t = re.sub(r'\bpáginas?\b\s*\.', 'pág.', t)
    t = re.sub(r'\bd[ée]la\b', 'de la', t)
    return re.sub(r'\s{2,}', ' ', t).strip()


def quitar_tildes(t: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', t) if unicodedata.category(c) != 'Mn')


def dl1(a: str, b: str, maximo: int) -> bool:
    """¿Distancia de edición (sustitución, inserción, borrado, trasposición) ≤ maximo?"""
    if abs(len(a) - len(b)) > maximo:
        return False
    prev2 = None
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            c = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + c)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
        if min(prev) > maximo:
            return False
    return prev[-1] <= maximo


_cf = CACHE / 'conocidas.json'
CONOCIDAS = set(json.loads(_cf.read_text(encoding='utf-8'))) if _cf.exists() else set()


def _tokens_tess() -> collections.Counter:
    c: collections.Counter = collections.Counter()
    for f in (CACHE / 'tess').glob('h-*.txt'):
        c.update(w.lower() for w in re.findall(rf'[{LETRAS}]{{3,}}', f.read_text(encoding='utf-8')))
    return c


TESS = _tokens_tess()


def autocorregir(caps) -> dict:
    """Palabras que aparecen una sola vez y están a una letra (o dos, en palabras largas) de otra muy frecuente en el
    libro: se tratan como errores del OCR."""
    voc: collections.Counter = collections.Counter()
    for d in caps:
        for b in d['bloques']:
            if b['tipo'] == 'p':
                voc.update(w.lower() for w in re.findall(rf'[{LETRAS}]{{3,}}', b['texto']))
    base = {w: n for w, n in voc.items() if n >= 6}
    borrados: dict[str, set] = collections.defaultdict(set)
    for w in base:
        borrados[w].add(w)
        for i in range(len(w)):
            borrados[w[:i] + w[i + 1:]].add(w)
    cache: dict[str, str | None] = {}

    def candidata(w: str) -> str | None:
        if w in cache:
            return cache[w]
        res = None
        if voc[w] <= 1 and w not in base and len(w) >= 4 and w not in CONOCIDAS and TESS[w] == 0:
            cands = set()
            for k in {w} | {w[:i] + w[i + 1:] for i in range(len(w))}:
                cands |= borrados.get(k, set())
            max_d = 2 if len(w) >= 8 else 1
            def solo_final(c):
                k = 0
                while k < min(len(w), len(c)) and w[k] == c[k]:
                    k += 1
                return len(w) - k <= 2 and len(c) - k <= 2 and k >= 3          # misma raíz: flexión, no error
            def solo_tilde(c):
                return quitar_tildes(w) == quitar_tildes(c) and len(w) > 5 and False
            buenas = sorted((c for c in cands if dl1(w, c, max_d) and not solo_final(c)), key=lambda c: -base[c])
            if buenas and (len(buenas) == 1 or base[buenas[0]] >= 3 * base[buenas[1]]):
                res = buenas[0]
        cache[w] = res
        return res

    cambios = collections.Counter()

    def arreglar(t: str) -> str:
        def sub(m):
            w = m.group(0)
            c = candidata(w.lower())
            if c is None or (w[:1].isupper() and not w.isupper() and m.start() > 2 and t[m.start() - 2:m.start()] not in ('. ', '« ', '“ ')
                             and t[m.start() - 1:m.start()] not in ('«', '“', '(', '¿', '¡')):
                return w          # nombre propio a mitad de frase
            cambios[(w.lower(), c)] += 1
            return c.upper() if w.isupper() else c.capitalize() if w[:1].isupper() else c
        return re.sub(rf'[{LETRAS}]{{4,}}', sub, t)

    for d in caps:
        for b in d['bloques']:
            b['texto'] = arreglar(b['texto'])
        for x in d['notas']:
            x['texto'] = arreglar(x['texto'])
    return cambios


def bloques_del_libro():
    pgs = paginas_pdf()
    rot = texto_ocr('paginas-ocr.json')
    notas_ocr = texto_ocr('notas-ocr.json')
    fol = folios(pgs, rot)
    # Vocabulario del libro para decidir guiones de fin de renglón.
    for c in CAPITULOS:
        for n in range(c[2], c[3] + 1):
            if str(n) in rot:
                continue
            for l in pgs[n]['lineas']:
                for w in re.findall(rf'[{LETRAS}]+(?:-[{LETRAS}]+)*', l['t'].replace('\u00ad', '')):
                    VOCAB[w.lower()] += 1
                    if '-' in w:
                        COMPUESTOS.update('-'.join(p) for p in zip(w.lower().split('-'), w.lower().split('-')[1:]))
    capitulos = []
    avisos = []
    for ci, c in enumerate(CAPITULOS):
        bloques: list[dict] = []
        notas: list[dict] = []
        abierto = None
        cerrado = True
        LR = None
        for n in range(c[2], c[3] + 1):
            e = estructura(n, pgs[n], c[4] if n == c[2] else None, rot)
            elems, LR = partir_pagina(n, e, LR)
            L, R = LR
            nuevos = []          # bloques de esta hoja (para asignar llamadas de nota)
            primero = True
            for el in elems:
                if el[0] == 'h':
                    abierto, cerrado = None, True
                    b = {'tipo': 'h', 'texto': el[1], 'pag': n, 'folio': fol[n], 'caja': el[2]}
                    bloques.append(b)
                    nuevos.append(b)
                    primero = False
                    continue
                _, l, cita = el
                t = juntar_palabras(l['ws']) if 'ws' in l else l['t']
                Ll = l.get('L', L)
                sangria = l['x0'] - Ll > SANGRIA
                firma = l['x0'] - Ll > 120 and len(t) < 40 and not cita
                if cita:
                    sangria = False
                if firma:
                    abierto = {'tipo': 'p', 'texto': t, 'pag': n, 'folio': fol[n], 'cita': False, 'firma': True}
                    bloques.append(abierto)
                    nuevos.append(abierto)
                    cerrado = True
                    primero = False
                    continue
                seguir = (abierto is not None and not cerrado and not sangria and abierto['cita'] == cita
                          and not (primero and False))
                if seguir:
                    abierto['texto'] = unir(abierto['texto'], t)
                else:
                    abierto = {'tipo': 'p', 'texto': t, 'pag': n, 'folio': fol[n], 'cita': cita}
                    bloques.append(abierto)
                    nuevos.append(abierto)
                cerrado = l['x1'] < R - CORTE and bool(re.search(r'[.:;!?»”)]\s*$', t))
                primero = False
            # llamadas de nota en esta hoja: la numeración es correlativa en cada capítulo; las cifras pegadas a
            # palabras que el OCR leyó y no concuerdan con una nota de la hoja son ruido y se quitan
            for b in nuevos:
                if b['tipo'] == 'p':
                    b['texto'] = RE_LLAMADA.sub(lambda m: f'⁽{m.group(1) or 0}⁾', b['texto'])
            lin_notas = notas_ocr.get(str(n)) or e['notas']
            nuevas = []
            esperadas = sum(len(re.findall(r'⁽\d+⁾', b['texto'])) for b in nuevos if b['tipo'] == 'p')
            for tipo, txt in partir_notas(lin_notas, esperadas):
                if tipo == 'cont':
                    if notas:
                        notas[-1]['texto'] = unir(notas[-1]['texto'], txt)
                    continue
                nuevas.append(txt)
            cands = [int(d) for b in nuevos if b['tipo'] == 'p' for d in re.findall(r'⁽(\d+)⁾', b['texto']) if int(d)]
            ultimo = notas[-1]['num'] if notas else 0
            buenos, ref = [], ultimo
            for d in cands:
                if ref < d <= ref + 4:
                    buenos.append(d)
                    ref = d
            nums = buenos[:len(nuevas)] if len(buenos) >= len(nuevas) else list(range(ultimo + 1, ultimo + 1 + len(nuevas)))
            for num, txt in zip(nums, nuevas):
                notas.append({'texto': txt, 'pag': n, 'folio': fol[n], 'num': num})
            libres = list(nums)

            def marca(m):
                d = int(m.group(1))
                if d and d in libres:
                    libres.remove(d)
                    return m.group(0)
                return m.group(0) if d == 0 else ''

            def marca0(m):
                if m.group(1) == '0':
                    return f'⁽{libres.pop(0)}⁾' if libres else ''
                return m.group(0)
            for b in nuevos:
                if b['tipo'] == 'p':
                    b['texto'] = re.sub(r'⁽(\d+)⁾', marca, b['texto'])
            for b in nuevos:
                if b['tipo'] == 'p':
                    b['texto'] = re.sub(r'⁽(\d+)⁾', marca0, b['texto'])
            if libres:
                avisos.append(f'hoja {n}: notas {nums} sin llamada localizada en el texto: {libres}')
        for b in bloques:
            b['texto'] = depurar(b['texto'])
        for x in notas:
            x['texto'] = depurar(x['texto'])
        cnt: collections.Counter = collections.Counter()
        final = []
        for b in bloques:
            if b['tipo'] == 'h':
                i = cnt[b['pag']]
                cnt[b['pag']] += 1
                if clave(b['texto']) in (clave(c[1]), clave(re.sub(r'^\d+\.\s*', '', c[1]))):
                    continue                              # rótulo del capítulo (lo reemplaza el <h2>)
                if (b['pag'], i) not in TITULOS:
                    raise SystemExit(f'Título sin revisar: hoja {b["pag"]} #{i}: «{b["texto"]}» (agregarlo a TITULOS)')
                t = TITULOS[(b['pag'], i)]
                if t is None:
                    b.update(tipo='p', cita=False)
                else:
                    b.update(texto=t, nivel='h3' if t[:1].isdigit() else 'h4')
            final.append(b)
        capitulos.append({'bloques': final, 'notas': notas})
    global CORRECCIONES
    CORRECCIONES = autocorregir(capitulos)
    return capitulos, avisos, fol


CORRECCIONES: dict = {}


def partir_notas(lineas, esperadas: int):
    """Líneas de notas de una hoja → [('cont'|'nota', texto)]. Una nota nueva empieza en el margen izquierdo
    (la llamada va a la izquierda; el resto de sus renglones, algo sangrados)."""
    if not lineas:
        return []
    xmin = min(l['x0'] for l in lineas)
    palabras2 = set('de en la el un se es lo al su no si ni ya ha he le me mi te tu yo va ve fe ay oh ir ser'.split())

    def marcador(l):
        t = l['t'].split()
        t0 = t[0] if t else ''
        if re.search(r'[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]', t0):
            return True
        if len(t0) == 1:
            return t0 not in 'aoeAOE'
        return len(t0) == 2 and t0.islower() and t0 not in palabras2

    med = statistics.median(l['x0'] for l in lineas)
    starts = [i for i, l in enumerate(lineas) if l['x0'] <= xmin + 3.5 and med - xmin >= 4
              and (i + 1 == len(lineas) or lineas[i + 1]['x0'] - l['x0'] >= 3) and marcador(l)]
    if len(lineas) == 1 and marcador(lineas[0]):
        starts = [0]
    grupos = []
    if not starts:
        grupos.append(('cont', lineas))
    else:
        if starts[0] > 0:
            grupos.append(('cont', lineas[:starts[0]]))
        for a, b in zip(starts, starts[1:] + [len(lineas)]):
            grupos.append(('nota', lineas[a:b]))
    out = []
    for tipo, ls in grupos:
        t = ''
        for l in ls:
            s = l['t']
            t = unir(t, s) if t else s
        if tipo == 'nota':
            t = re.sub(r'^\s*[^\wÁ-ú¿¡«“(]{1,3}\s*', '', t)
            t = re.sub(r'^\s*\d{1,2}\s+(?=\D)', '', t)
        out.append((tipo, limpiar(t)))
    return out


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def con_llamadas(t: str) -> str:
    """«⁽12⁾» → <sup>12</sup> (lector.js no los lee en voz alta)."""
    return re.sub(r'\s*⁽(\d+)⁾', r'<sup>\1</sup>', esc(t))


def slug_titulo(t: str, pag: int) -> str:
    s = unicodedata.normalize('NFD', t.lower())
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return f'{re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]}-{pag}'


def mapa_de_paginas(caps) -> dict[str, str]:
    out = {}
    for c, d in zip(CAPITULOS, caps):
        for f in sorted({b['folio'] for b in d['bloques']}):
            out[str(f)] = f'{c[0]}.html'
    return out


def rango_folios(d) -> tuple[int, int]:
    fs = [b['folio'] for b in d['bloques']]
    return min(fs), max(fs)


def indice_lateral(actual: str, caps) -> str:
    items = []
    for c, d in zip(CAPITULOS, caps):
        f0, _ = rango_folios(d)
        marca = ' aria-current="page"' if c[0] == actual else ''
        subs = [b for b in d['bloques'] if b['tipo'] == 'h']
        lis = ''.join(
            f'<li class="{b["nivel"]}"><a href="{c[0]}.html#{slug_titulo(b["texto"], b["pag"])}">{esc(b["texto"])} '
            f'<small>{b["folio"]}</small></a></li>' for b in subs)
        items.append(f'<li><a class="toc-heading" href="{c[0]}.html#p{f0}"{marca}>{esc(c[1])} <small>{f0}</small></a>'
                     + (f'<ul>{lis}</ul>' if lis else '') + '</li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, caps, fol) -> str:
    slug, titulo, p0, p1, _ = CAPITULOS[i]
    d = caps[i]
    doc_id = f'{LIBRO}-{slug}'
    mios, mis_notas = d['bloques'], d['notas']
    f0, f1 = rango_folios(d)
    palabras = sum(len(re.sub(r'⁽\d+⁾', '', b['texto']).split()) for b in mios)
    por_pagina: dict[int, list[str]] = {}
    pdf_de: dict[int, int] = {}
    for b in mios:
        pdf_de.setdefault(b['folio'], b['pag'])
        lista = por_pagina.setdefault(b['folio'], [])
        if b['tipo'] == 'h':
            clase = ' class="sub"' if b['nivel'] == 'h4' else ''     # los apartados sin número también son <h3> (voz y buscador)
            lista.append(f'<h3{clase} id="{slug_titulo(b["texto"], b["pag"])}">{esc(b["texto"])}</h3>')
        else:
            clase = ' class="cita"' if b.get('cita') else ' class="firma"' if b.get('firma') else ''
            lista.append(f'<p{clase}>{con_llamadas(b["texto"])}</p>')
    secciones = []
    for f in sorted(por_pagina):
        cabeza = f'<h2>{esc(titulo)}</h2>' if f == f0 else ''
        secciones.append(
            f'<section class="page" id="p{f}" data-page="{f}"><div class="page-label">Página {f} · '
            f'<a href="{PDF_URL}#page={pdf_de[f]}">Ver página original</a></div>{cabeza}{"".join(por_pagina[f])}</section>')
    if mis_notas:
        lista = ''.join(f'<div class="nota"><b>{x["num"]}</b> {esc(x["texto"])} <small>(p. {x["folio"]})</small></div>'
                        for x in mis_notas)
        secciones[-1] = secciones[-1][:-len('</section>')] + (
            f'<details class="notas-capitulo"><summary>Notas ({len(mis_notas)})</summary>{lista}</details></section>')
    anterior = CAPITULOS[i - 1] if i else None
    siguiente = CAPITULOS[i + 1] if i + 1 < len(CAPITULOS) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior[0]}.html"><span>← Anterior</span>{esc(anterior[1])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente[0]}.html"><span>Siguiente →</span>{esc(siguiente[1])}</a>'
    nota = ('Roy A. Rappaport, «Ritual y religión en la formación de la humanidad» (1999), traducción de Sabino Perea, '
            'revisión de Cristina Pina y María Condor, Cambridge University Press, Madrid, 2001. Texto reconocido (OCR) de un '
            'escaneo, con correcciones de erratas evidentes; puede conservar errores del reconocimiento (los pasajes dudosos '
            'se marcan [lectura incierta: …]). Los números de página son los folios impresos; «Ver página original» abre la '
            'hoja del PDF. Las notas al pie van plegadas al final de cada capítulo y no se leen en voz alta.')
    mapa = json.dumps(mapa_de_paginas(caps), separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.nota small{opacity:.7}.toc [aria-current=page]{color:var(--ink);'
        'font-weight:650}#reading p.cita{margin:0 0 1em 2em;font-size:.96em;color:var(--muted)}#reading p.firma{'
        'text-align:right;font-style:italic}#reading h3{scroll-margin-top:105px}#reading h3.sub{font-size:1.02em;'
        'font-style:italic;margin:1.4em 0 .5em}.toc li.h4 a{padding-left:1.1em;font-size:.94em}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    fa = min(rango_folios(x)[0] for x in caps)
    fb = max(rango_folios(x)[1] for x in caps)
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, caps)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{fa}" max="{fb}" placeholder="{f0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {AUTORIA}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {f0}–{f1}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{f0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{f0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
"""


def catalogo(caps):
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    if not any(s['id'] == SECCION for s in cat.get('sections', [])):
        secs = cat.setdefault('sections', [])
        secs.insert(1 if secs else 0, {'id': SECCION, 'title': 'Símbolos'})
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{CAPITULOS[0][0]}.html',
        'pdf': 'libros originales/rappaport-ritual-religion.pdf',
        'description': 'El ritual como matriz de la religión y de lo humano: su forma, el tiempo y el orden litúrgico, lo '
                       'sagrado, lo santo y lo numinoso, y el papel de la religión en la adaptación (Rappaport, 1999, obra '
                       'póstuma). Traducción de Sabino Perea (Cambridge University Press, Madrid, 2001). Presentación de '
                       'Keith Hart. Edición dividida en 16 partes, con voz y notas plegadas. Texto reconocido (OCR) de un '
                       'escaneo, con correcciones; sin bibliografía ni índice analítico.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c[0]}', 'title': c[1], 'file': f'textos/{LIBRO}/{c[0]}.html',
                      'pages': list(rango_folios(d))} for c, d in zip(CAPITULOS, caps)],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


# ───────────────────────────── principal ─────────────────────────────

def main():
    if '--ids' in sys.argv:
        for c in CAPITULOS:
            print(f'{LIBRO}-{c[0]}')
        return
    if '--ocr-notas' in sys.argv:
        return ocr_notas()
    if '--ocr-paginas' in sys.argv:
        return ocr_paginas()
    if '--ocr-titulos' in sys.argv:
        return ocr_titulos()
    if '--ocr-completo' in sys.argv:
        return ocr_completo()
    caps, avisos, fol = bloques_del_libro()
    if '--titulos' in sys.argv:
        for c, d in zip(CAPITULOS, caps):
            print('==', c[1])
            for b in d['bloques']:
                if b['tipo'] == 'h':
                    print(f"  p{b['pag']} f{b['folio']}: {b['texto']}   [{clave(b['texto'])}]")
        return
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for d in caps:
            for b in d['bloques']:
                if b['pag'] == n:
                    print(f"[{b['tipo']}{' cita' if b.get('cita') else ''}] {b['texto']}\n")
            for x in d['notas']:
                if x['pag'] == n:
                    print(f"[nota {x['num']}] {x['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c, d in zip(CAPITULOS, caps):
            bs = d['bloques']
            print(f"{c[0]:<12} pp.{c[2]}-{c[3]} {len(bs):>4} bloques {sum(len(b['texto'].split()) for b in bs):>6} pal. "
                  f"{len(d['notas'])} notas")
        print('\n'.join(avisos))
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(CAPITULOS):
        (SALIDA / f'{c[0]}.html').write_text(construir(i, caps, fol), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo(caps)
    print('escritos', len(CAPITULOS), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
