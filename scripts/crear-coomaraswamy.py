#!/usr/bin/env python3
"""Crea la edición de lectura de «La danza de Śiva. Ensayos sobre arte y cultura india» de Ananda K. Coomaraswamy
(Siruela, 1996; traducción de Eva Fernández del Campo y Pablo Giménez Dasí).

Fuente: libros originales/coomaraswamy-la-danza-de-siva.pdf (escaneo de 117 páginas, descargado de archive.org:
https://archive.org/details/ananda-k.-coomaraswamy-la-danza-de-siva-ensayos-sobre-arte-y-cultura-india).
La capa de texto del PDF pierde las tildes, así que se rehace el OCR con Tesseract (español) DENTRO DE DOCKER:

    python3 scripts/crear-coomaraswamy.py --ocr       # imágenes (pdftoppm) + OCR del cuerpo y de las notas → .revision/coomaraswamy/
    python3 scripts/crear-coomaraswamy.py --resumen   # capítulos, párrafos y notas
    python3 scripts/crear-coomaraswamy.py --volcar 12 # bloques de una página del PDF
    python3 scripts/crear-coomaraswamy.py             # escribe textos/coomaraswamy-danza-siva/*.html y el catálogo

Después, los audios por capítulo:
    python3 scripts/crear-coomaraswamy.py --ids
    uv run --no-project --with edge-tts scripts/generar-audios.py coomaraswamy-danza-siva-<capítulo>

Cuerpo y notas se separan por el cuerpo de letra y las notas se vuelven a reconocer ampliadas al doble. Las llamadas
de nota (superíndices, que Tesseract pierde) se recuperan alineando el cuerpo con la capa de texto original del PDF.
Las notas al pie van plegadas al final de cada capítulo y no se leen en voz alta. Las láminas (hojas sin texto) quedan fuera.
"""
from __future__ import annotations

import collections
import csv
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
PDF = RAIZ / 'libros originales' / 'coomaraswamy-la-danza-de-siva.pdf'
PDF_URL = '/libros%20originales/coomaraswamy-la-danza-de-siva.pdf'
LIBRO = 'coomaraswamy-danza-siva'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'coomaraswamy'
TITULO_LIBRO = 'La danza de Śiva'
AUTORIA = 'Ananda K. Coomaraswamy'
EDICION = 'Traducción de Eva Fernández del Campo y Pablo Giménez Dasí · Siruela, 1996'
SECCION = 'simbolos'

# (archivo, título, subtítulo, página inicial del PDF, página final del PDF)
CAPITULOS = [
    ('prologo', 'Prólogo', None, 6, 8),
    ('capitulo-1', '1. La visión hindú del arte', 'Historia de su estética', 11, 26),
    ('capitulo-2', '2. Teoría de la belleza', None, 27, 38),
    ('capitulo-3', '3. La belleza es un estado', None, 39, 50),
    ('capitulo-4', '4. Los budistas primitivos', None, 51, 72),
    ('capitulo-5', '5. La danza de Śiva', None, 73, 94),
    ('capitulo-6', '6. Imágenes con muchos brazos', None, 95, 104),
    ('capitulo-7', '7. La música india', None, 105, 116),
]
FOLIO_MANUAL = {6: 9, 92: 96}      # folio ilegible o no impreso
IMAGENES = 'img'
DPI = 300
MARGEN_IZQ = 203
SANGRIA = 28                        # una línea más sangrada que esto abre párrafo
SALTO = 70                          # hueco vertical que separa bloques (versos, citas)
DERECHA = 1380                      # una línea que termina antes no llega al margen derecho

# ───────────────────────────── OCR (Docker) ─────────────────────────────

DOCKERFILE = """FROM debian:stable-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa && rm -rf /var/lib/apt/lists/*
"""


def hacer_ocr():
    (CACHE / IMAGENES).mkdir(parents=True, exist_ok=True)
    (CACHE / 'ocr').mkdir(exist_ok=True)
    (CACHE / 'notas').mkdir(exist_ok=True)
    (CACHE / 'recortes').mkdir(exist_ok=True)
    subprocess.run(['pdftoppm', '-r', str(DPI), '-gray', '-png', str(PDF), str(CACHE / IMAGENES / 'p')], check=True)
    subprocess.run(['pdftotext', '-raw', str(PDF), str(CACHE / 'raw.txt')], check=True)
    subprocess.run(['docker', 'build', '-q', '-t', 'tess-spa', '-'], input=DOCKERFILE.encode(), check=True)
    docker = ['docker', 'run', '--rm', '-e', 'OMP_THREAD_LIMIT=1', '-v', f'{CACHE}:/w', 'tess-spa', 'sh', '-c']
    subprocess.run(docker + ['cd /w; ls img/*.png | xargs -P 8 -I{} sh -c '
                             '"b=\\$(basename {} .png); tesseract {} ocr/\\$b -l spa --psm 4 tsv >/dev/null 2>&1"'], check=True)
    for n in paginas_con_texto():
        c, no, fol = separar(n)
        if not no or not fol:
            continue
        corte, pie = min(L['y0'] for L in no) - 14, fol[0]['y0']
        subprocess.run(['magick', str(CACHE / IMAGENES / f'p-{n:03d}.png'), '-crop', f'1400x{pie - 12 - corte}+190+{corte}',
                        '+repage', '-resize', '200%', '-sharpen', '0x1', str(CACHE / 'recortes' / f'n-{n:03d}.png')], check=True)
    subprocess.run(docker + ['cd /w; ls recortes/*.png | xargs -P 8 -I{} sh -c '
                             '"b=\\$(basename {} .png); tesseract {} notas/\\$b -l spa --psm 6 tsv >/dev/null 2>&1"'], check=True)


# ───────────────────────────── lectura del OCR ─────────────────────────────

def leer_tsv(ruta: Path) -> list[dict]:
    if not ruta.exists():
        return []
    filas = list(csv.reader(ruta.open(encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE))
    cab = filas[0]
    lineas: dict = collections.OrderedDict()
    for f in filas[1:]:
        if len(f) < 12 or f[0] != '5' or not f[11].strip():
            continue
        d = dict(zip(cab, f))
        L = lineas.setdefault((d['block_num'], d['par_num'], d['line_num']),
                              {'w': [], 'x0': 10**9, 'y0': 10**9, 'x1': 0, 'y1': 0})
        x, y, w, h = int(d['left']), int(d['top']), int(d['width']), int(d['height'])
        L['w'].append((x, y, w, h, d['text']))
        L['x0'], L['y0'], L['x1'], L['y1'] = min(L['x0'], x), min(L['y0'], y), max(L['x1'], x + w), max(L['y1'], y + h)
    res = list(lineas.values())
    for L in res:
        L['t'] = ' '.join(w[4] for w in L['w'])
        L['h'] = sorted(w[3] for w in L['w'])[len(L['w']) // 2]
    return sorted(res, key=lambda L: L['y0'])


def lineas_de(n: int) -> list[dict]:
    return leer_tsv(CACHE / 'ocr' / f'p-{n:03d}.tsv')


def paginas_con_texto() -> list[int]:
    return [n for n in range(1, 118) if any(re.fullmatch(r'\d{1,3}|9%', L['t'].strip()) and L['y0'] > 1850
                                           for L in lineas_de(n)) or n in FOLIO_MANUAL]


def separar(n: int):
    """(líneas del cuerpo, líneas de notas, líneas de folio) de una página del PDF.
    Las notas empiezan tras un hueco, en letra menor (renglones de altura <= 19; el cuerpo mide 24-25)."""
    ls = lineas_de(n)
    folio = [L for L in ls if L['y0'] > 1850 and re.fullmatch(r'\d{1,3}|9%', L['t'].strip())]
    resto = [L for L in ls if L not in folio]
    corte = 10**9
    for i, L in enumerate(resto):
        hueco = L['y0'] - resto[i - 1]['y0'] if i else 999
        if hueco > 60 and L['y0'] > 500 and any(M['h'] <= 19 and len(M['t']) > 6 for M in resto[i:i + 3]
                                                  if M['y0'] - L['y0'] < 70):
            corte = L['y0'] - 5
            break
    return [L for L in resto if L['y0'] < corte], [L for L in resto if L['y0'] >= corte], folio


def folio_de(n: int) -> int:
    if n in FOLIO_MANUAL:
        return FOLIO_MANUAL[n]
    return int(separar(n)[2][0]['t'])


def notas_de(n: int) -> list[tuple[bool, str]]:
    """Notas de la página (reconocidas ampliadas): [(abre_nota, texto)]. La primera puede ser continuación (abre=False)."""
    ls = leer_tsv(CACHE / 'notas' / f'n-{n:03d}.tsv')
    out: list[tuple[bool, str]] = []
    for L in ls:
        abre = L['x0'] > 70
        t = L['t']
        if abre:
            t = re.sub(r'^[\s\'’‘"”“*^º°´`,.;:~\-\d?!=$|/]+(?=[\wÁÉÍÓÚÑ«¿¡(\[])', '', t)
            out.append((True, t))
        elif out:
            out[-1] = (out[-1][0], unir(out[-1][1], t))
        else:
            out.append((False, t))
    return out


# ───────────────────────────── texto ─────────────────────────────

COMPUESTOS = {'greco-budista', 'greco-budico', 'indo-europeo', 'indo-europeas', 'indo-iranio'}


def unir(a: str, b: str) -> str:
    a = a.rstrip()
    m = re.search(r'([\wÁÉÍÓÚÑÜáéíóúñü]+)-$', a)
    if m and b[:1].islower():
        sig = re.match(r'[\wÁÉÍÓÚÑÜáéíóúñü]+', b).group(0)
        if f'{m.group(1)}-{sig}'.lower() in COMPUESTOS:
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s+([,.;:!?»”)\]])', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    return t


def norm(w: str) -> str:
    w = unicodedata.normalize('NFD', w.lower())
    return re.sub(r'[^a-z0-9]', '', ''.join(c for c in w if unicodedata.category(c) != 'Mn'))


def componentes(n: int) -> list[tuple[int, int, int, int]]:
    """Componentes conexas (w, h, x, y) de la página, con ImageMagick; se guardan en la caché."""
    ruta = CACHE / 'comp' / f'c-{n:03d}.json'
    if ruta.exists():
        return [tuple(c) for c in json.loads(ruta.read_text())]
    out = subprocess.run(['magick', str(CACHE / IMAGENES / f'p-{n:03d}.png'), '-threshold', '55%', '-define',
                          'connected-components:verbose=true', '-define', 'connected-components:area-threshold=6',
                          '-connected-components', '8', 'null:'], capture_output=True, text=True).stdout
    res = []
    for l in out.splitlines():
        m = re.match(r'\s*\d+: (\d+)x(\d+)\+(\d+)\+(\d+) ', l)
        if m and 'srgb(0,0,0)' in l:
            res.append(tuple(map(int, m.groups())))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(res))
    return res


def llamadas_de(n: int, cuerpo: list[dict], flojo: bool = False) -> list[tuple[int, int]]:
    """Posición (renglón, palabra) tras la que va cada llamada de nota. Tesseract pierde los superíndices: se buscan
    como grupos de tinta pequeños, elevados sobre el renglón y sin tinta debajo (no son tildes ni puntos de i)."""
    cs = componentes(n)
    res = []
    for li, L in enumerate(cuerpo):
        bases = [w[1] + w[3] for w in L['w'] if not re.search(r'[gjpqyQ,;()]', w[4]) and len(w[4]) > 2]
        if not bases:
            continue
        base = statistics.median(bases)
        cand = [c for c in cs if L['x0'] - 5 <= c[2] <= L['x1'] + 14 and base - 36 <= c[3]
                and c[3] + c[1] <= base - (9 if flojo else 12) and c[0] <= 16 and c[1] <= 14]
        buenos = []
        for c in cand:
            w, h, x, y = c
            debajo = [d for d in cs if d != c and d[1] >= 9 and d[2] <= x + w + 1 and d[2] + d[0] >= x - 1
                      and d[3] + d[1] > base - 11 and d[3] <= base + 2 and d[3] > y + h - 2]
            if not debajo:
                buenos.append(c)
        buenos.sort(key=lambda c: c[2])
        grupos: list[dict] = []
        for w, h, x, y in buenos:
            if grupos and x <= grupos[-1]['x1'] + 7:
                g = grupos[-1]
                g['x1'], g['y0'], g['y1'] = max(g['x1'], x + w), min(g['y0'], y), max(g['y1'], y + h)
            else:
                grupos.append({'x0': x, 'x1': x + w, 'y0': y, 'y1': y + h})
        for g in grupos:
            if g['y1'] - g['y0'] >= (7 if flojo else 9) and g['x1'] - g['x0'] >= 2:
                wi = max((i for i, w in enumerate(L['w']) if w[0] <= g['x0'] + 3), default=0)
                res.append((li, wi))
    return res


MARCA = re.compile(r"^[^\W\d_][\w»)\-]*[’'‘*\"”“º°^´`!]+[.,;:)»?!]*$")


def llamadas_de_capa(n: int, palabras: list[str]) -> list[int]:
    """Índices de palabra con llamada según la capa de texto del PDF (que las lee como comillas o asteriscos): apoyo
    cuando la detección por imagen no coincide con el número de notas."""
    capa = (CACHE / 'raw.txt').read_text(encoding='utf-8').split('\f')[n - 1].split()
    idx = [i for i, w in enumerate(capa) if MARCA.match(w) and not w.startswith(('«', '“'))]
    sm = difflib.SequenceMatcher(None, [norm(w) for w in capa], [norm(w) for w in palabras], autojunk=False)
    mapa: dict[int, int] = {}
    for tag, i0, i1, j0, j1 in sm.get_opcodes():
        if tag == 'equal' or (tag == 'replace' and i1 - i0 == j1 - j0):
            for k in range(min(i1 - i0, j1 - j0)):
                mapa[i0 + k] = j0 + k
    return sorted(mapa[i] for i in idx if i in mapa)


def bloques_de_pagina(n: int):
    """Devuelve (renglones del cuerpo con llamadas «⁽*⁾», notas) de una página."""
    cuerpo, _, _ = separar(n)
    notas = notas_de(n)
    quiere = sum(1 for ab, _ in notas if ab)
    plano = [(li, wi) for li, L in enumerate(cuerpo) for wi in range(len(L['w']))]
    indice = {pos: k for k, pos in enumerate(plano)}
    pos = [indice[(li, wi)] for li, wi in llamadas_de(n, cuerpo)]
    if len(pos) != quiere:
        capa = llamadas_de_capa(n, [cuerpo[li]['w'][wi][4] for li, wi in plano])
        if len(pos) < quiere:
            sucias = [k for k, (li, wi) in enumerate(plano) if re.search(r"[’'‘\"”“*]+[.,;:)]*$", cuerpo[li]['w'][wi][4])
                      and not re.search(r"^[«“\"']", cuerpo[li]['w'][wi][4])]
            flojas = [indice[q] for q in llamadas_de(n, cuerpo, flojo=True)]
            for k in capa + sucias + flojas:
                if all(abs(k - q) > 3 for q in pos) and len(pos) < quiere:
                    pos.append(k)
        else:
            pos.sort(key=lambda q: min((abs(q - k) for k in capa), default=99))   # se quedan las avaladas por la capa
            pos = pos[:quiere]
    for k in sorted(set(pos)):
        li, wi = plano[k]
        w = cuerpo[li]['w'][wi]
        t = w[4]
        if t.endswith('-') and wi == len(cuerpo[li]['w']) - 1 and li + 1 < len(cuerpo):
            li, wi = li + 1, 0                      # la llamada va al final de la palabra partida
            w = cuerpo[li]['w'][wi]
            t = w[4]
        # la llamada se reconoce como comillas o asteriscos sueltos: se quitan y se pone la marca antes de la puntuación
        m = re.match(r"^(.*?[\wáéíóúñü»)\]])['’‘\"”“*^º°]*([.,;:)\]]*)$", t)
        cuerpo[li]['w'][wi] = w[:4] + ((m.group(1) + '⁽*⁾' + m.group(2)) if m else t + '⁽*⁾', )
    for L in cuerpo:
        L['t'] = ' '.join(w[4] for w in L['w'])
    return cuerpo, notas


def ajustar_llamadas(cuerpo, llam, notas, primera_de_capitulo=False):
    """Si no coinciden llamadas y notas: se descartan las últimas sobrantes o las que faltan van al final de la página."""
    marca = '⁽*⁾'
    if llam > notas:
        sobran = llam - notas
        for L in reversed(cuerpo):
            while sobran and marca in L['t']:
                i = L['t'].rindex(marca)
                L['t'] = L['t'][:i] + L['t'][i + len(marca):]
                sobran -= 1
    elif llam < notas and cuerpo and primera_de_capitulo and llam == notas - 1:
        cuerpo[0]['t'] += marca       # llamada en el título del ensayo
    elif llam < notas and cuerpo:
        cuerpo[-1]['t'] += marca * (notas - llam)
    return cuerpo


def bloques_del_libro():
    por_cap: dict[str, dict] = {}
    avisos: list[str] = []
    paginas_cap = {c[0]: [p for p in range(c[3], c[4] + 1)] for c in CAPITULOS}
    for slug, titulo, sub, p0, p1 in CAPITULOS:
        bloques: list[dict] = []
        notas: list[dict] = []
        abierto = None
        ult_x1 = 0
        contador = 0
        for n in paginas_cap[slug]:
            if not (any(L for L in lineas_de(n)) and (n in FOLIO_MANUAL or separar(n)[2])):
                continue
            cuerpo, ns = bloques_de_pagina(n)
            fol = folio_de(n)
            # notas: continuación de la anterior + nuevas
            llam = sum(t.count('⁽*⁾') for t in (L['t'] for L in cuerpo))
            nuevas = [t for ab, t in ns if ab]
            for ab, t in ns:
                if not ab and notas:
                    notas[-1]['texto'] = limpiar(unir(notas[-1]['texto'], t))
            if llam != len(nuevas):
                avisos.append(f'PDF {n} (folio {fol}): {llam} llamadas y {len(nuevas)} notas')
                cuerpo = ajustar_llamadas(cuerpo, llam, len(nuevas), n == p0 and slug != 'prologo')
            nums = []
            for t in nuevas:
                contador += 1
                nums.append(contador)
                notas.append({'num': contador, 'texto': limpiar(t), 'pag': fol})
            it = iter(nums)
            primera = True
            # bloques: un renglón abre bloque si está sangrado o tras un hueco; el primero de la página puede continuar
            bl: list[list[dict]] = []
            for k, L in enumerate(cuerpo):
                sangrada = L['x0'] > MARGEN_IZQ + SANGRIA
                hueco = k and L['y0'] - cuerpo[k - 1]['y0'] > SALTO
                if k == 0 or sangrada or hueco:
                    bl.append([L])
                else:
                    bl[-1].append(L)
            for j, B in enumerate(bl):
                textos = [re.sub(r'⁽\*⁾', lambda m: f'⁽{next(it, 0)}⁾', L['t']) for L in B]
                es_titulo = n == p0 and j == 0
                if es_titulo and slug != 'prologo':
                    # título y subtítulo: renglones centrados sobre el cuerpo
                    k = 0
                    while k < len(B) and (k == 0 or B[k]['x0'] > 400 and len(textos[k]) < 60 and B[k]['y0'] - B[k - 1]['y0'] < 120):
                        bloques.append({'tipo': 'cab', 'texto': textos[k], 'pag': fol})
                        k += 1
                    B, textos = B[k:], textos[k:]
                    abierto = None
                    if not B:
                        continue
                elif es_titulo:
                    bloques.append({'tipo': 'cab', 'texto': textos[0], 'pag': fol})
                    B, textos = B[1:], textos[1:]
                    abierto = None
                    if not B:
                        continue
                    ult_x1 = 0
                continuacion = (j == 0 and not (n == p0) and abierto is not None and B[0]['x0'] <= MARGEN_IZQ + SANGRIA
                                and not (ult_x1 < DERECHA and re.search(r'[.:!?»”"]\s*$', abierto['texto'])))
                verso = (len(B) >= 2 and not continuacion and all(L['x1'] < DERECHA - 30 for L in B[:-1])
                         and all(L['x0'] <= MARGEN_IZQ + SANGRIA for L in B))
                if verso:
                    for t in textos:
                        bloques.append({'tipo': 'p', 'texto': t, 'pag': fol, 'verso': True})
                    abierto = None
                elif continuacion:
                    abierto['texto'] = unir(abierto['texto'], textos[0])
                    for t in textos[1:]:
                        abierto['texto'] = unir(abierto['texto'], t)
                    ult_x1 = B[-1]['x1']
                else:
                    abierto = {'tipo': 'p', 'texto': textos[0], 'pag': fol}
                    for t in textos[1:]:
                        abierto['texto'] = unir(abierto['texto'], t)
                    bloques.append(abierto)
                ult_x1 = B[-1]['x1']
        for b in bloques:
            b['texto'] = corregir(limpiar(b['texto']))
        for x in notas:
            x['texto'] = corregir(x['texto'])
        por_cap[slug] = {'bloques': bloques, 'notas': notas}
    return por_cap, avisos


# ───────────────────────────── correcciones de OCR ─────────────────────────────
# (patrón, reemplazo): errores de reconocimiento comprobados contra el escaneo y transcripción del sánscrito, que el OCR
# pierde (Śiva, Naṭarāja…). La transliteración es parcial: sólo se restituyen los nombres y términos más repetidos.
CORRECCIONES = [
    (r'\bvacio\b', 'vacío'), (r'\bfisic(o|a|as|os)\b', r'físic\1'), (r'\blingúiísticas\b', 'lingüísticas'),
    (r'\bantigiiedad\b', 'antigüedad'), (r'\btararcando\b', 'tarareando'), (r'\bserejante\b', 'semejante'),
    (r'\benténdemos\b', 'entendemos'), (r'\bperó\b', 'pero'), (r'\byogr\b', 'yogi'), (r'\bgracta\b', 'gracia'),
    (r'\bcimbalos\b', 'címbalos'), (r'\bsiécle\b', 'siècle'), (r'\bnotre ére\b', 'notre ère'), (r'\barriére\b', 'arrière'),
    (r'\bdéja\b', 'déjà'), (r'\bMiinsterberg\b', 'Münsterberg'), (r'\bEinfúhlung\b', 'Einfühlung'),
    (r'\bríis\b', 'ṛṣis'), (r'\bréis\b', 'ṛṣis'), (r'\brsis\b', 'ṛṣis'),
    (r'\$([Ss]|H)', lambda m: 'ś' if m.group(1) == 's' else ('Ś' if m.group(1) == 'S' else 'ś')),
    (r'śHnyata', 'śūnyatā'), (r'\bTsvaras\b', 'Īśvaras'), (r'\bAévaghosa\b', 'Aśvaghoṣa'), (r'\bBhuvaneévara\b', 'Bhuvaneśvara'),
    (r'\bDaía\b', 'Daśa'), (r'\bPradoía\b', 'Pradoṣa'), (r'\bGaneía\b', 'Gaṇeśa'), (r'\bVisvan(a|á|ai)tha\b', 'Viśvanātha'),
    (r'\bKumaárasvami\b', 'Kumārasvāmī'), (r'\bVigvakarma\b', 'Viśvakarma'), (r'\bVisvakarma\b', 'Viśvakarma'),
    (r'\bSarasvatt\b', 'Sarasvatī'), (r'\b[dD]tman\b', 'ātman'), (r'\bSíñtra\b', 'Sūtra'), (r'\bOmnkára\b', 'Oṃkāra'),
    (r'\bTurtyam\b', 'Turīyam'), (r'\bTaáragam\b', 'Táragam'), (r'\bAñoka\b', 'Aśoka'), (r'\bAsoka\b', 'Aśoka'),
    (r'\bSá?ñ?[ñn]ci\b', 'Sāñcī'), (r'\bSáñci\b', 'Sāñcī'), (r'\bBh[aá]+[ií]?rhut\b', 'Bhārhut'),
    (r'\bUpanisad(s?)\b', r'Upaniṣad\1'), (r'\bSiva\b', 'Śiva'), (r'\bSivá\b', 'Śiva'), (r'\bSíva\b', 'Śiva'),
    (r'\bNatar[aá]ja\b', 'Naṭarāja'), (r'\bVisnu\b', 'Viṣṇu'), (r'\bKrsna\b', 'Kṛṣṇa'),
    (r'\bDafarúpa\b', 'Daśarūpa'), (r'\bKafha\b', 'Kaṭha'), (r'\bSíitra\b', 'Sūtra'), (r'\bMaheévara\b', 'Maheśvara'),
    (r'\bpuwes\b', 'pues'), (r'\bríipa\b', 'rūpa'), (r'\bGriinwedel\b', 'Grünwedel'), (r'\bdificilmente\b', 'difícilmente'),
    (r'\$Hnyata', 'śūnyatā'), (r'\$(?=[A-Za-z])', 'ś'), (r'¿ruti\b', 'śruti'), (r'\bSruti\b', 'Śruti'), (r'\byogl\b', 'yogi'),
    (r'\byaksin[tí]\b', 'yaksiṇī'), (r'\bpadmisana\b', 'padmāsana'), (r'\bmaháayina\b', 'mahāyāna'), (r'\bAíoka\b', 'Aśoka'),
    (r'\blingúística\b', 'lingüística'), (r'\bTat tuam asi\b', 'Tat tvam asi'), (r'\ba mú»', 'a mí»'),
    (r'\bGandh[aá]+[ií]?ra\b', 'Gandhāra'), (r'\bS[aá]ñci\b', 'Sāñcī'),
    (r'Bhilsa>', 'Bhilsa»'), (r'\(N\. de la [“"]?T[".]*\.?\)', '(N. de la T.)'), (r'\bla/escuela\b', 'la escuela'),
    (r'\b1\)\. B\.', 'D. B.'), (r"\bL\*Origine\b", "L'Origine"), (r'\bMúnsterberg\b', 'Münsterberg'),
    (r'\bSarasvat[1t]\b', 'Sarasvatī'), (r'\(l1l3\)', '(līlā)'), (r'\(inanda\)', '(ānanda)'),
    (r'\bDasa?r[iaú]+pa\b', 'Daśarūpa'), (r'\by El mismo\b', 'y Él mismo'), (r'(⁽\d+⁾)\.\.', r'\1.'),
    (r'\b(Gita|Dasarūpa|Daśarūpa), (1V|11|XIl)\b', lambda m: f"{m.group(1)}, {romano(m.group(2))}"),
    (r'\b(siglos?) ([0-9IVXxlvi]+)(?: (y|o|al|a) ([0-9IVXxlvi]+))?\b',
     lambda m: f"{m.group(1)} {romano(m.group(2))}" + (f" {m.group(3)} {romano(m.group(4))}" if m.group(3) else '')),
    (r'(?<=[a-záéíóúñ]{2})\.(?=[a-záéíóúñ]{2})', ' '),
]


def romano(t: str) -> str:
    """Números romanos en versalitas, mal leídos como cifras o minúsculas: «11» → II, «1x» → IX."""
    return t.replace('1', 'I').replace('l', 'I').replace('i', 'I').replace('x', 'X').replace('v', 'V')


def corregir(t: str) -> str:
    for patron, rep in CORRECCIONES:
        t = re.sub(patron, rep, t)
    return t


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def con_llamadas(t: str) -> str:
    return re.sub(r'\s*⁽(\d+)⁾', r'<sup>\1</sup>', esc(t))


def mapa_de_paginas(datos) -> dict[str, str]:
    out = {}
    for c in CAPITULOS:
        for b in datos[c[0]]['bloques']:
            out[str(b['pag'])] = f'{c[0]}.html'
    return out


def pdf_de_folio(f: int) -> int:
    for n in range(1, 118):
        try:
            if folio_de(n) == f:
                return n
        except Exception:
            pass
    return 1


def indice_lateral(actual: str, datos) -> str:
    items = []
    for c in CAPITULOS:
        marca = ' aria-current="page"' if c[0] == actual else ''
        bs = datos[c[0]]['bloques']
        f0 = bs[0]['pag'] if bs else 0
        items.append(f'<li><a class="toc-heading" href="{c[0]}.html#p{f0}"{marca}>{esc(c[1])} <small>{f0}</small></a></li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, datos) -> str:
    slug, titulo, sub, p0, p1 = CAPITULOS[i]
    doc_id = f'{LIBRO}-{slug}'
    bloques = datos[slug]['bloques']
    mis_notas = datos[slug]['notas']
    folios = sorted({b['pag'] for b in bloques})
    palabras = sum(len(re.sub(r'⁽\d+⁾', '', b['texto']).split()) for b in bloques if b['tipo'] == 'p')
    por_pagina: dict[int, list[str]] = {f: [] for f in folios}
    cabecera_puesta = False
    for b in bloques:
        if b['tipo'] == 'cab':
            if not cabecera_puesta:
                t = re.sub(r'⁽\d+⁾', '', b['texto'])
                por_pagina[b['pag']].append(f'<h2>{esc(titulo)}{"".join(f"<sup>{m}</sup>" for m in re.findall(r"⁽(\d+)⁾", b["texto"]))}</h2>')
                cabecera_puesta = True
            continue
        clase = ' class="verso"' if b.get('verso') else ''
        por_pagina[b['pag']].append(f'<p{clase}>{con_llamadas(b["texto"])}</p>')
    cabs = [b for b in bloques if b['tipo'] == 'cab']
    if len(cabs) > 1:
        por_pagina[folios[0]].insert(1, f'<h3>{esc(sub or cabs[1]["texto"])}</h3>')
    if not cabecera_puesta:
        por_pagina[folios[0]].insert(0, f'<h2>{esc(titulo)}</h2>')
    secciones = []
    for f, partes in por_pagina.items():
        secciones.append(
            f'<section class="page" id="p{f}" data-page="{f}"><div class="page-label">Página {f} · '
            f'<a href="{PDF_URL}#page={pdf_de_folio(f)}">Ver página original</a></div>{"".join(partes)}</section>')
    if mis_notas:
        lista = ''.join(f'<div class="nota"><b>{x["num"]}</b> {esc(x["texto"])} <small>(p. {x["pag"]})</small></div>'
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
    nota = ('Ananda K. Coomaraswamy, «La danza de Śiva. Ensayos sobre arte y cultura india» (1918/1924), traducción de '
            'Eva Fernández del Campo y Pablo Giménez Dasí, Siruela, 1996. Texto reconocido (OCR) del escaneo, sin cotejar '
            'con el impreso: puede conservar errores de reconocimiento. Los números de página son los del libro. Las '
            'láminas no se incluyen. La posición de algunas llamadas de nota es aproximada y el sánscrito está transcrito sólo en '
            'parte, sin todos los signos diacríticos. Las notas al pie van plegadas al final de cada capítulo y no se leen en voz alta.')
    mapa = json.dumps(mapa_de_paginas(datos), separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.nota small{opacity:.7}.toc [aria-current=page]{color:var(--ink);'
        'font-weight:650}#reading h3{scroll-margin-top:105px}#reading p.verso{margin:0 0 0 2.5em;font-style:italic}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    todos = sorted({b['pag'] for c in CAPITULOS for b in datos[c[0]]['bloques']})
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, datos)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{todos[0]}" max="{todos[-1]}" placeholder="{folios[0]}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {AUTORIA}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {folios[0]}–{folios[-1]}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{folios[0]}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{folios[0]}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def catalogo(datos):
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    entrada = {
        'id': LIBRO,
        'title': 'La danza de Śiva',
        'author': 'Ananda K. Coomaraswamy',
        'file': f'textos/{LIBRO}/{CAPITULOS[0][0]}.html',
        'pdf': 'libros originales/coomaraswamy-la-danza-de-siva.pdf',
        'description': 'Siete ensayos sobre arte y cultura india: la visión hindú del arte, teoría de la belleza, el '
                       'arte como estado, los budistas primitivos, la danza de Śiva como símbolo del cosmos, las '
                       'imágenes de muchos brazos y la música. Traducción de Eva Fernández del Campo y Pablo Giménez '
                       'Dasí (Siruela, 1996). Edición por capítulos, con voz y notas plegadas. Texto de OCR del escaneo.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c[0]}', 'title': c[1], 'file': f'textos/{LIBRO}/{c[0]}.html',
                      'pages': [datos[c[0]]['bloques'][0]['pag'], datos[c[0]]['bloques'][-1]['pag']]} for c in CAPITULOS],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    if '--ids' in sys.argv:
        for c in CAPITULOS:
            print(f'{LIBRO}-{c[0]}')
        return
    if '--ocr' in sys.argv:
        hacer_ocr()
        return
    datos, avisos = bloques_del_libro()
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        fol = folio_de(n)
        for c in CAPITULOS:
            for b in datos[c[0]]['bloques']:
                if b['pag'] == fol:
                    print(f"[{b['tipo']}] {b['texto']}\n")
            for x in datos[c[0]]['notas']:
                if x['pag'] == fol:
                    print(f"[nota {x['num']}] {x['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c in CAPITULOS:
            d = datos[c[0]]
            print(f"{c[0]:<12} {len([b for b in d['bloques'] if b['tipo'] == 'p']):>4} párrafos "
                  f"{sum(len(b['texto'].split()) for b in d['bloques']):>6} pal. {len(d['notas'])} notas")
        print('\n'.join(avisos))
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(CAPITULOS):
        (SALIDA / f'{c[0]}.html').write_text(construir(i, datos), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo(datos)
    print('escritos', len(CAPITULOS), 'capítulos en', SALIDA)
    if avisos:
        print('AVISOS:\n' + '\n'.join(avisos))


if __name__ == '__main__':
    main()
