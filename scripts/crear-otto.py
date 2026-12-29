#!/usr/bin/env python3
"""Crea la edición de lectura de «Lo santo» (Das Heilige, 1917) de Rudolf Otto, traducción de Fernando Vela
(Alianza Editorial, «El libro de bolsillo», 1980; reimpresión de 2005, edición de Acceso Abierto de 2001).

Fuente: archive.org, ítem «otto-r.-lo-santo.-lo-racional-y-lo-irracional-en-la-idea-de-dios-ocr-2001» (descarga libre).
    libros originales/otto-r-lo-santo.pdf   PDF (224 páginas; la página del PDF coincide con el folio impreso)
    libros originales/otto-r-lo-santo.txt   texto OCR de archive.org (*_djvu.txt), mucho más limpio que la capa de texto
                                            del PDF, y con párrafos y notas al pie separados.
Sólo usa la biblioteca estándar de Python.

    python3 scripts/crear-otto.py              # escribe textos/otto-lo-santo/*.html y la entrada del catálogo
    python3 scripts/crear-otto.py --resumen    # capítulos, páginas, párrafos y notas
    python3 scripts/crear-otto.py --volcar 21  # bloques extraídos de un folio
    python3 scripts/crear-otto.py --ids        # ids de capítulo (para generar-audios.py)

Quedan fuera: carátula, páginas legales, el epígrafe de Goethe y el índice impreso (lo reemplaza el índice lateral).
Las notas al pie van plegadas al final de cada capítulo y no se leen en voz alta.
"""
from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TXT = RAIZ / 'libros originales' / 'otto-r-lo-santo.txt'
PDF_URL = '/libros%20originales/otto-r-lo-santo.pdf'
PDF_REL = 'libros originales/otto-r-lo-santo.pdf'
LIBRO = 'otto-lo-santo'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
TITULO_LIBRO = 'Lo santo'
AUTORIA = 'Rudolf Otto'
EDICION = 'Traducción de Fernando Vela · Alianza Editorial, 1980 (ed. 2005)'
SECCION = 'simbolos'

# (archivo, título impreso, título de lectura, folio inicial, folio final)  ← folios se calculan; aquí sólo títulos
TITULOS = [
    ('capitulo-1', '1. Racional e irracional'),
    ('capitulo-2', '2. Lo numinoso'),
    ('capitulo-3', '3. Los aspectos de lo numinoso'),
    ('capitulo-4', '4. Mysterium tremendum'),
    ('capitulo-5', '5. El misterio'),
    ('capitulo-6', '6. Himnos numinosos'),
    ('capitulo-7', '7. El aspecto fascinante'),
    ('capitulo-8', '8. Correspondencias'),
    ('capitulo-9', '9. Lo santo como valor numinoso'),
    ('capitulo-10', '10. Medios de expresión de lo numinoso'),
    ('capitulo-11', '11. Lo numinoso en el Antiguo Testamento'),
    ('capitulo-12', '12. Lo numinoso en el Nuevo Testamento'),
    ('capitulo-13', '13. Lo numinoso en Lutero'),
    ('capitulo-14', '14. Evoluciones'),
    ('capitulo-15', '15. Lo santo como categoría a priori (primera parte)'),
    ('capitulo-16', '16. Su aparición histórica'),
    ('capitulo-17', '17. El aspecto de la rudeza'),
    ('capitulo-18', '18. Lo santo como categoría a priori (segunda parte)'),
    ('capitulo-19', '19. La manifestación de lo santo'),
    ('capitulo-20', '20. La intuición divinatoria en el cristianismo primitivo'),
    ('capitulo-21', '21. La intuición divinatoria en el cristianismo actual'),
    ('capitulo-22', '22. El apriorismo religioso y la historia'),
    ('apendice', 'Apéndice. Significado de algunas expresiones en lenguas extrañas y de algunos términos empleados en el texto'),
]
# Cómo aparece cada encabezado de capítulo en el OCR (línea completa)
ENCABEZADO = {t: re.sub(r' \((primera|segunda) parte\)$', '', t) for _, t in TITULOS}
ENCABEZADO[TITULOS[-1][1]] = 'Apéndice'

PRIMER_FOLIO = 9
PRIMERA_LINEA = 86          # «1. Racional e irracional» (folio 9)
FIN_LIBRO_MARCA = 'Índice'  # el índice impreso cierra el archivo
# Cabeceras corridas con el OCR dañado que no se reconocen por patrón
CABECERAS_EXTRA = {'8. CORRESPONDENCIAS La', 'Fa LO SANTO'}

# Correcciones puntuales del OCR (texto erróneo → texto correcto). Se aplican al texto ya unido y limpio.
CORRECCIONES: list[tuple[str, str]] = [
    ('silo santo se siente', 'si lo santo se siente'),
    ('lo naminoso', 'lo numinoso'), ('fuerza maravillosa del namen', 'fuerza maravillosa del numen'),
    ('aalgún', 'a algún'), ('Y aesos pocos', 'Y a esos pocos'), ('este mismo enla: ce', 'este mismo enlace'),
    ('milagro dela divinidad', 'milagro de la divinidad'), ('dioses grandes, alos que', 'dioses grandes, a los que'),
    ('espirituab', 'espiritual'), ('religlosa', 'religiosa'), ('religloso', 'religioso'),
    ('circustancias', 'circunstancias'), ('porterior', 'posterior'), ('sptritus', 'spiritus'),
    ('festimonium', 'testimonium'), ('comprenjer', 'comprender'), ('majestal divina', 'majestad divina'),
    ('¡ustitia', 'iustitia'),
    ('moAha tá dema xoódev dvdporos deLvótepov méhel', 'πολλὰ τὰ δεινά, κοὐδὲν ἀνθρώπου δεινότερον πέλει'),
    (' - ', ' —'),
    (' DURA hn', ''), ('p. 210.. Idem', 'p. 210. Ídem'), ('Tdem,', 'Ídem,'),
    ('IL. El aspecto de lo tremendo', 'I. El aspecto de lo tremendo'),
    ('IL. El aspecto de la prepotencia', 'II. El aspecto de la prepotencia'),
    ('Un Dios que concebimos no es dios, TERSTEEGEN', 'Un Dios que concebimos no es dios. —Tersteegen'),
    (', Pues ', '. Pues '), (', Pero ', '. Pero '), (', Y es notable', '. Y es notable'),
    (', Y en el mismo San Pab', '. Y en el mismo San Pab'), (', Y en su constante', '. Y en su constante'),
    (', Por encima de nosotros', '. Por encima de nosotros'), (', Lo dicho acerca', '. Lo dicho acerca'),
    (', Es más, todavía', '. Es más, todavía'),
]


# ───────────────────────────── lectura ─────────────────────────────

def es_cabecera(s: str) -> bool:
    s = s.strip()
    if s in CABECERAS_EXTRA:
        return True
    if re.fullmatch(r'LO SANTO', s):
        return True
    if re.fullmatch(r'\S{0,3}\s*\d{1,3}\s+\S?\s*LO\s*SANTO\S{0,2}', s):
        return True
    if len(s) <= 90:
        al = [c for c in s if c.isalpha()]
        if len(al) >= 6 and sum(c.isupper() for c in al) / len(al) > 0.75 and s != 'TERSTEEGEN':
            if re.search(r'(\d{1,3}|[+£]|\bl|8l)$', s) and re.match(r'^\S{1,4}[.,]?\s', s):
                return True
    return False


def folio_solo(s: str) -> int | None:
    m = re.fullmatch(r'(\d{1,3})', s.strip())
    return int(m.group(1)) if m else None


def paginas() -> tuple[dict[int, list[str]], dict[str, int]]:
    """Folio → líneas de esa página (sin cabeza ni folio) y folio inicial de cada capítulo.
    Cada página empieza en una cabecera corrida o en el título de un capítulo (las aperturas no llevan cabecera);
    los folios se cuentan por secuencia y se comprueban contra los folios pares que el OCR sí leyó."""
    L = TXT.read_text(encoding='utf-8').split('\n')
    fin = next(i for i in range(len(L) - 1, 0, -1) if L[i].strip() == FIN_LIBRO_MARCA)
    pags: dict[int, list[str]] = {}
    inicio: dict[str, int] = {}
    titulo_a_cap = {ENCABEZADO[t]: a for a, t in TITULOS}
    folio = PRIMER_FOLIO - 1
    actual = None
    esperado = 0                                  # índice del próximo capítulo
    saltar = 0
    for i in range(PRIMERA_LINEA - 1, fin):
        if saltar:
            saltar -= 1
            continue
        s = L[i].rstrip()
        t = s.strip()
        if esperado < len(TITULOS) and t != ENCABEZADO[TITULOS[esperado][1]] and ENCABEZADO[TITULOS[esperado][1]].startswith(t) and len(t) > 5:
            sig = next((L[k].strip() for k in range(i + 1, i + 4) if L[k].strip()), '')
            if f'{t} {sig}' == ENCABEZADO[TITULOS[esperado][1]]:
                saltar = next(k for k in range(i + 1, i + 4) if L[k].strip()) - i
                t = f'{t} {sig}'
        if esperado < len(TITULOS) and t == ENCABEZADO[TITULOS[esperado][1]] and (actual is None or len(actual) > 3 or t == 'Apéndice'):
            folio += 1
            actual = pags.setdefault(folio, [])
            inicio[TITULOS[esperado][0]] = folio
            esperado += 1
            if TITULOS[esperado - 1][0] != 'apendice':
                actual.append('«CAP»')
            else:
                actual.append('«CAP»')
                break
            continue
        if es_cabecera(t):
            m = re.match(r'^(\d{1,3})\s+\S?\s*LO\s*SANTO', t)
            folio += 1
            if m and int(m.group(1)) != folio:
                raise SystemExit(f'Folio desfasado en línea {i+1}: esperaba {folio}, leí {m.group(1)}')
            actual = pags.setdefault(folio, [])
            continue
        if folio_solo(t) in (folio, folio + 1) and actual is not None and len(actual) > 3:
            continue                              # folio al pie de una página de apertura
        if actual is not None:
            actual.append(s)
    # Apéndice: texto corrido hasta el índice impreso, una sola sección (los folios del OCR no son fiables)
    resto = []
    for k in range(i + 1, fin):
        t = L[k].strip()
        if t == 'LO SANTO' or re.fullmatch(r'22\d', t):
            continue
        resto.append(L[k].rstrip())
    pags[folio] += resto
    return pags, inicio


def bloques_de(lineas: list[str]) -> list[str]:
    out, cur = [], []
    for l in lineas:
        if l.strip():
            cur.append(l.strip())
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


LETRA = 'A-Za-zÁÉÍÓÚÑÜáéíóúñü'
NOTA_INICIO = re.compile(r'^(\d{1,2})[.,]\s+(?=\S)|^[.,]\s+(?=[A-ZÁÉÍÓÚ])')
ROMANO = re.compile(r'^(?:[IVXL]{1,4})\.\s+[A-ZÁÉÍÓÚ¿«]')
VOCAB: dict[str, int] = {}
SUBTITULOS = {'Ley de la asociación de sentimientos', 'Esquematización', 'La facultad divinatoria'}


def vocabulario(lineas_todas: list[str]) -> None:
    for l in lineas_todas:
        for w in re.findall(rf'[{LETRA}]+', l):
            VOCAB[w.lower()] = VOCAB.get(w.lower(), 0) + 1


def unir(a: str, b: str) -> str:
    """Une dos renglones. El guion final se suprime salvo que sea un compuesto con guion que el libro usa."""
    a = a.rstrip()
    m = re.search(rf'([{LETRA}]+)-$', a)
    if m and b[:1].isalpha():
        sig = re.match(rf'[{LETRA}]+', b).group(0)
        if VOCAB.get(f'{m.group(1)}{sig}'.lower(), 0) == 0 and VOCAB.get(sig.lower(), 0) and VOCAB.get(m.group(1).lower(), 0) \
                and f'{m.group(1)}-{sig}'.lower() in COMPUESTOS:
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


COMPUESTOS = {'judeo-cristiano', 'greco-romano', 'indo-europeo', 'ético-religioso'}


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s+([,.;:!?»”)\]])', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    # rayas: el OCR las lee como guion corto
    t = re.sub(r'(?<=\s)-(?=\S)', '—', t)
    t = re.sub(r'^-(?=\S)', '—', t)
    t = re.sub(r'(?<=[\S])-(?=[\s,.;:)»])', '—', t)
    t = re.sub(r'(?<=[.,;:])—(?=[A-Za-zÁÉÍÓÚáéíóú¿¡«])', ' —', t)
    return t


def unir_bloque(lineas: list[str]) -> str:
    t = ''
    for l in lineas:
        t = unir(t, l) if t else l
    return t


def dividir_notas(t: str, n: int) -> list[tuple[int, str]]:
    """Una nota puede traer pegadas las siguientes («… niño. 2. Para ambos…»): se separan por su número correlativo."""
    out, resto = [], t
    while True:
        m = re.search(rf'(?<=[.:»”)\]]) {n + 1}\. (?=[A-ZÁÉÍÓÚ])', resto)
        if not m:
            out.append((n, resto))
            return out
        out.append((n, resto[:m.start()]))
        resto, n = resto[m.end():], n + 1


def separar_notas(bloques: list[list[str]]) -> tuple[list[list[str]], list[list[str]]]:
    """Cuerpo y notas al pie de una página (las notas van al final, tras el cuerpo, y la primera es la «1.»)."""
    for j, b in enumerate(bloques):
        m = NOTA_INICIO.match(b[0])
        if m and (j > 0) and (m.group(1) in ('1', None) or m.group(1) is None):
            return bloques[:j], bloques[j:]
    return bloques, []


def llamadas(texto: str, n: int) -> tuple[str, list[int]]:
    """Marca las llamadas de nota: el OCR las lee como signo suelto pegado a una palabra (!, ", ', dígito)."""
    pos = [m for m in re.finditer(rf'(?<=[{LETRA}])([!"\'’”*]|\d{{1,2}})(?=[\s,.;:)»]|$)', texto)]
    return texto, [m.start(1) for m in pos]


def leer_libro():
    pags, inicio = paginas()
    vocabulario([l for ls in pags.values() for l in ls])
    bloques: list[dict] = []
    notas: list[dict] = []
    abierto = None
    for folio in sorted(pags):
        bs = bloques_de(pags[folio])
        cuerpo, pie = separar_notas(bs)
        # Una nota que seguía en la página anterior vuelve a aparecer al pie de ésta, tras el cuerpo, en minúscula inicial
        while (notas and cuerpo and len(cuerpo) > 1 and not re.search(r'[.!?»”)\]:]$', notas[-1]['texto'])
               and cuerpo[-1][0][:1].islower()):
            notas[-1]['texto'] = limpiar(unir(notas[-1]['texto'], unir_bloque(cuerpo.pop())))
        # notas: una por bloque que empieza con «n.»; el resto continúa la anterior
        lista: list[dict] = []
        for b in pie:
            m = NOTA_INICIO.match(b[0])
            txt = unir_bloque(b)
            if m:
                partes = dividir_notas(NOTA_INICIO.sub('', txt, 1), int(m.group(1)) if m.group(1) else len(lista) + 1)
                for num, parte in partes:
                    lista.append({'num': num, 'texto': limpiar(parte), 'pag': folio})
                continue
            if False:
                lista.append({'num': int(m.group(1)) if m.group(1) else len(lista) + 1,
                              'texto': limpiar(NOTA_INICIO.sub('', txt, 1)), 'pag': folio})
            elif lista:
                lista[-1]['texto'] = limpiar(unir(lista[-1]['texto'], txt))
            elif notas:
                notas[-1]['texto'] = limpiar(unir(notas[-1]['texto'], txt))
        marcas_pagina: list[tuple[dict, int]] = []
        primero = True
        tocados: list[dict] = []
        cand = [folio < 219 and len(b) >= 1 and all(len(l) <= 54 for l in b) and not b[-1].endswith('-')
                and not ROMANO.match(b[0]) and b[0] != '«CAP»' and not re.fullmatch(r'\(?(Primera|Segunda) parte\)?', ' '.join(b))
                for b in cuerpo]
        versos = [False] * len(cuerpo)
        k0 = 0
        while k0 < len(cand):
            if cand[k0]:
                k1 = k0
                while k1 < len(cand) and cand[k1]:
                    k1 += 1
                if k1 - k0 >= 2:
                    versos[k0:k1] = [True] * (k1 - k0)
                k0 = k1
            else:
                k0 += 1
        for k, b in enumerate(cuerpo):
            txt = unir_bloque(b)
            prev = bloques[-1] if bloques else None
            if txt == '«CAP»':
                abierto = None
                bloques.append({'tipo': 'cap', 'texto': '', 'pag': folio})
                continue
            if txt == '*':
                abierto = None
                continue
            if len(b) == 1 and (ROMANO.match(txt) or txt in SUBTITULOS) and len(txt) < 70:
                bloques.append({'tipo': 'h3', 'texto': limpiar(txt), 'pag': folio})
                abierto = None
                continue
            if folio >= 219 and txt.startswith(('Significado de algunas', 'términos empleados en el texto')):
                continue        # subtítulo del apéndice (ya está en el título del capítulo)
            if len(b) <= 2 and re.fullmatch(r'\(?(Primera|Segunda) parte\)?', txt):
                continue
            continua = (primero and abierto is not None and not versos[k] and (txt[:1].islower() or abierto['texto'].endswith('-')
                                                            or not re.search(r'[.!?:;»”)\]]$', abierto['texto'])))
            if folio >= 219 and abierto is not None and abierto['tipo'] == 'p' and abierto['texto'].endswith('-'):
                continua = True
            if (abierto is not None and abierto['tipo'] == 'p' and not abierto.get('verso') and not versos[k]
                    and folio < 219 and txt[:1].islower() and not re.search(r'[.!?:»”)\]]$', abierto['texto'])):
                continua = True       # fragmento suelto que el OCR separó del párrafo («…tiem-» / «bla: …»)
            if continua:
                abierto['texto'] = unir(abierto['texto'], txt)
                abierto['fin'] = folio
                tocados.append(abierto)
            else:
                tipo = 'resumen' if prev is not None and prev['tipo'] == 'cap' else 'p'
                abierto = {'tipo': tipo, 'texto': txt, 'pag': folio, 'verso': versos[k]}
                bloques.append(abierto)
                tocados.append(abierto)
            primero = False
        notas += lista
        # Llamadas: se marcan sobre los bloques de esta página, en orden, si coinciden con las notas
        propios = [b for b in tocados if b['tipo'] in ('p', 'resumen')]
        cands = []
        for b in propios:
            for m in re.finditer(rf'(?<=[{LETRA}])(!(?=[.,;:)]| +[a-záéíóúñ])|["*]|\d{{1,2}}(?=[\s,.;:)»?]|$)|\'(?=[.,;:]))', b['texto']):
                previo = b['texto'][:m.start(1)]
                if m.group(1) == '!' and previo.count('¡') > previo.count('!'):
                    continue          # cierra una exclamación abierta con «¡», no es una llamada
                cands.append((b, m.start(1), m.end(1)))
        if lista and len(cands) == len(lista):
            for (b, a, z), nota in reversed(list(zip(cands, lista))):
                b['texto'] = b['texto'][:a] + f'⁽{nota["num"]}⁾' + b['texto'][z:]
        elif lista:
            ADVERTENCIAS.append(f'p. {folio}: {len(lista)} notas, {len(cands)} llamadas candidatas')
    for b in bloques:
        if b['tipo'] != 'cap':
            b['texto'] = limpiar(b['texto'])
    bloques = arreglar_apendice(bloques)
    for x in bloques + notas:
        for a, z in CORRECCIONES:
            x['texto'] = x['texto'].replace(a, z)
    return bloques, notas, inicio


def arreglar_apendice(bloques: list[dict]) -> list[dict]:
    """El glosario sale del OCR con entradas partidas por la cabecera corrida y un par de líneas descolocadas."""
    out: list[dict] = []
    for b in bloques:
        if b['pag'] < 219 or b['tipo'] == 'cap':
            out.append(b)
            continue
        t = b['texto']
        if t in ('APENDICE', 'contradicción'):
            continue
        if t == 'Dysteleologia, con los fines.':
            t = 'Dysteleologia, contradicción con los fines.'
        t = re.sub(r'(arreton, inefable|hagios, santo),$', r'\1.', t)
        if t == 'El Schaddaj, Eljon, denominación hebraica de Dios':
            t += '.'
        b['tipo'], b['texto'] = 'p', t
        if out and out[-1]['tipo'] == 'p' and out[-1]['pag'] >= 219 and not re.search(r'[.!?)»]$', out[-1]['texto']) \
                and t[:1].islower() and t.startswith('por el mundo'):
            out[-1]['texto'] += ' ' + t
            continue
        m = re.match(r'(facies Dei revelata, el rostro descubierto de Dios\.) (fos, luz\.)$', t)
        if m:
            b['texto'] = m.group(1)
            out.append(b)
            out.append({'tipo': 'p', 'texto': m.group(2), 'pag': 219})
            continue
        out.append(b)
    return out


ADVERTENCIAS: list[str] = []


# ───────────────────────────── HTML ─────────────────────────────

def capitulos(inicio: dict[str, int]) -> list[tuple[str, str, int, int]]:
    out = []
    for k, (arch, titulo) in enumerate(TITULOS):
        p0 = inicio[arch]
        p1 = inicio[TITULOS[k + 1][0]] - 1 if k + 1 < len(TITULOS) else 223
        out.append((arch, titulo, p0, p1))
    return out


def esc(t: str) -> str:
    return html.escape(t, quote=False)


def con_llamadas(t: str) -> str:
    return re.sub(r'\s*⁽(\d+)⁾', r'<sup>\1</sup>', esc(t))


def slug_titulo(t: str) -> str:
    s = unicodedata.normalize('NFD', t.lower())
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def corto(titulo: str) -> str:
    """Título para la lista: sin «1. » ni «Apéndice. …»."""
    return titulo.split('. Significado')[0] if titulo.startswith('Apéndice') else titulo


def mapa_de_paginas(caps) -> dict[str, str]:
    return {str(n): f'{c[0]}.html' for c in caps for n in range(c[2], c[3] + 1)}


def indice_lateral(actual: str, caps, bloques: list[dict]) -> str:
    items = []
    for c in caps:
        marca = ' aria-current="page"' if c[0] == actual else ''
        subs = [b for b in bloques if b['tipo'] == 'h3' and c[2] <= b['pag'] <= c[3]]
        lis = ''.join(f'<li><a href="{c[0]}.html#{slug_titulo(b["texto"])}">{esc(b["texto"])} <small>{b["pag"]}</small></a></li>'
                      for b in subs)
        items.append(f'<li><a class="toc-heading" href="{c[0]}.html#p{c[2]}"{marca}>{esc(corto(c[1]))} <small>{c[2]}</small></a>'
                     + (f'<ul>{lis}</ul>' if lis else '') + '</li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, caps, bloques: list[dict], notas: list[dict]) -> str:
    slug, titulo, p0, p1 = caps[i]
    doc_id = f'{LIBRO}-{slug}'
    apendice = slug == 'apendice'
    mios = [b for b in bloques if p0 <= b['pag'] <= p1 and b['tipo'] != 'cap']
    mis_notas = [x for x in notas if p0 <= x['pag'] <= p1]
    palabras = sum(len(re.sub(r'⁽\d+⁾', '', b['texto']).split()) for b in mios)
    paginas_ids = [p0] if apendice else list(range(p0, p1 + 1))
    por_pagina: dict[int, list[str]] = {n: [] for n in paginas_ids}
    for b in mios:
        if b['tipo'] == 'h3':
            html_b = f'<h3 id="{slug_titulo(b["texto"])}">{esc(b["texto"])}</h3>'
        elif b['tipo'] == 'resumen':
            html_b = f'<p class="resumen">{con_llamadas(b["texto"])}</p>'
        elif b.get('verso'):
            html_b = f'<p class="verso">{con_llamadas(b["texto"])}</p>'
        else:
            html_b = f'<p>{con_llamadas(b["texto"])}</p>'
        por_pagina[b['pag'] if b['pag'] in por_pagina else p0].append(html_b)
    secciones = []
    for n, partes in por_pagina.items():
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == p0 else ''
        etiqueta = f'Páginas {p0}–{p1}' if apendice else f'Página {n}'
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">{etiqueta} · '
            f'<a href="{PDF_URL}#page={n}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    if mis_notas:
        lista = ''.join(f'<div class="nota"><b>{x["num"]}</b> {esc(x["texto"])} <small>(p. {x["pag"]})</small></div>'
                        for x in mis_notas)
        secciones[-1] = secciones[-1][:-len('</section>')] + (
            f'<details class="notas-capitulo"><summary>Notas ({len(mis_notas)})</summary>{lista}</details></section>')
    anterior = caps[i - 1] if i else None
    siguiente = caps[i + 1] if i + 1 < len(caps) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior[0]}.html"><span>← Anterior</span>{esc(corto(anterior[1]))}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente[0]}.html"><span>Siguiente →</span>{esc(corto(siguiente[1]))}</a>'
    nota = ('Rudolf Otto, «Lo santo. Lo racional y lo irracional en la idea de Dios» (Das Heilige, 1917), traducción de '
            'Fernando Vela, Alianza Editorial, «El libro de bolsillo», 1980 (reimpresión de 2005, edición digital de acceso '
            'abierto). Texto reconocido por OCR del escaneo, sin cotejar con el impreso: puede conservar errores. Los números '
            'de página son los folios impresos, que coinciden con el PDF. Las notas al pie van plegadas al final de cada '
            'capítulo y no se leen en voz alta; en algunas páginas el OCR no distinguió la llamada en el texto.'
            + (' El glosario se muestra como una sola sección (páginas 219–223).' if apendice else ''))
    mapa = json.dumps(mapa_de_paginas(caps), separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--muted);'
        'border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}.notas-capitulo summary{cursor:pointer;'
        'font-weight:600}.nota{margin:10px 0}.nota small{opacity:.7}.toc [aria-current=page]{color:var(--ink);'
        'font-weight:650}#reading p.resumen{font-style:italic;color:var(--muted)}#reading p.verso{margin:0 0 0 2.5em;font-style:italic}#reading h3{scroll-margin-top:105px}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    primera, ultima = caps[0][2], caps[-1][3]
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(corto(titulo))} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, caps, bloques)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{primera}" max="{ultima}" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{TITULO_LIBRO} · {AUTORIA}</div><h1>{esc(corto(titulo))}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def catalogo(caps):
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    entrada = {
        'id': LIBRO,
        'title': 'Lo santo',
        'author': 'Rudolf Otto',
        'file': f'textos/{LIBRO}/{caps[0][0]}.html',
        'pdf': PDF_REL,
        'description': 'Lo racional y lo irracional en la idea de Dios: el clásico de Otto (Das Heilige, 1917) sobre lo '
                       'numinoso, el mysterium tremendum et fascinans y la experiencia de lo santo como categoría a priori. '
                       'Traducción de Fernando Vela (Alianza Editorial, 1980). Edición dividida en 22 capítulos y un '
                       'glosario, con voz y notas plegadas. Texto OCR sin cotejar.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c[0]}', 'title': corto(c[1]), 'file': f'textos/{LIBRO}/{c[0]}.html',
                      'pages': [c[2], c[3]]} for c in caps],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    bloques, notas, inicio = leer_libro()
    caps = capitulos(inicio)
    if '--ids' in sys.argv:
        for c in caps:
            print(f'{LIBRO}-{c[0]}')
        return
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pag'] == n:
                print(f"[{b['tipo']}{' verso' if b.get('verso') else ''}] {b['texto']}\n")
        for x in notas:
            if x['pag'] == n:
                print(f"[nota {x['num']}] {x['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c in caps:
            bs = [b for b in bloques if c[2] <= b['pag'] <= c[3]]
            ns = [x for x in notas if c[2] <= x['pag'] <= c[3]]
            print(f"{c[0]:<12} pp.{c[2]}-{c[3]} {len(bs):>4} bloques {sum(len(b['texto'].split()) for b in bs):>6} pal. "
                  f"{len(ns)} notas")
        print('Páginas con notas sin llamada identificada:', ', '.join(a.split(':')[0][3:] for a in ADVERTENCIAS))
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(caps):
        (SALIDA / f'{c[0]}.html').write_text(construir(i, caps, bloques, notas), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo(caps)
    print('escritos', len(caps), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
