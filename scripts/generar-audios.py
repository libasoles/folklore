#!/usr/bin/env python3
"""Genera los audios MP3 de lectura con la voz neural de Microsoft Edge (paquete edge-tts).

Uso (sin instalar nada de forma permanente):

    uv run --no-project --with edge-tts scripts/generar-audios.py                 # todo el catálogo
    uv run --no-project --with edge-tts scripts/generar-audios.py "Libro.html"    # un libro
    uv run --no-project --with edge-tts scripts/generar-audios.py --verificar     # sólo comprobar
    uv run --no-project --with edge-tts scripts/generar-audios.py --voz es-MX-JorgeNeural

Un MP3 por unidad de texto (párrafo, título o lista numerada completa), en
audio/<id-del-texto>/<huella>.mp3, más audio/<id-del-texto>/manifest.json, que
lee lector.js. La huella es el SHA-256 (20 primeros caracteres) del texto que se
locuta; si no cambia, el audio se reutiliza y no se vuelve a sintetizar.

Texto visible ≠ texto de locución: lo visible es lo que está en pantalla; lo que se
manda al sintetizador sale de locucion(), con las sustituciones puntuales de
scripts/sustituciones.json (indexadas por la huella del texto visible) aplicadas
antes de la expansión automática.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extraer  # noqa: E402

# Única fuente de verdad de la voz: Jorge (México). No usar otra ni la voz por defecto.
vozDeLectura = 'es-MX-JorgeNeural'
NOMBRE_DE_LA_VOZ = 'Jorge · México'

RAIZ = Path(__file__).resolve().parent.parent
SUSTITUCIONES = Path(__file__).resolve().parent / 'sustituciones.json'
VERSION_DEL_MANIFEST = 2


# ───────────────────────────── huellas ─────────────────────────────

def huella(texto: str) -> str:
    return hashlib.sha256(extraer.normalizar(texto).encode('utf-8')).hexdigest()[:20]


# ───────────────────────── números en palabras ─────────────────────────

_UNIDADES = ['cero', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez', 'once',
             'doce', 'trece', 'catorce', 'quince', 'dieciséis', 'diecisiete', 'dieciocho', 'diecinueve', 'veinte',
             'veintiuno', 'veintidós', 'veintitrés', 'veinticuatro', 'veinticinco', 'veintiséis', 'veintisiete',
             'veintiocho', 'veintinueve']
_DECENAS = ['', '', '', 'treinta', 'cuarenta', 'cincuenta', 'sesenta', 'setenta', 'ochenta', 'noventa']
_CENTENAS = ['', 'ciento', 'doscientos', 'trescientos', 'cuatrocientos', 'quinientos', 'seiscientos',
             'setecientos', 'ochocientos', 'novecientos']


def palabras(n: int) -> str:
    if n < 30:
        return _UNIDADES[n]
    if n < 100:
        return _DECENAS[n // 10] + (' y ' + _UNIDADES[n % 10] if n % 10 else '')
    if n == 100:
        return 'cien'
    if n < 1000:
        return _CENTENAS[n // 100] + (' ' + palabras(n % 100) if n % 100 else '')
    if n < 1_000_000:
        if n < 2000:
            miles = 'mil'
        else:
            miles = palabras(n // 1000)
            miles = re.sub(r'veintiuno$', 'veintiún', miles) if miles.endswith('veintiuno') else re.sub(r'uno$', 'un', miles)
            miles += ' mil'
        return miles + (' ' + palabras(n % 1000) if n % 1000 else '')
    if n < 1_000_000_000_000:
        millones = n // 1_000_000
        if millones == 1:
            cabeza = 'un millón'
        else:
            cabeza = re.sub(r'uno$', 'ún' if palabras(millones).endswith('veintiuno') else 'un', palabras(millones)) + ' millones'
        return cabeza + (' ' + palabras(n % 1_000_000) if n % 1_000_000 else '')
    return ' '.join(palabras(int(d)) for d in str(n))


_ORDINALES = {1: 'primero', 2: 'segundo', 3: 'tercero', 4: 'cuarto', 5: 'quinto', 6: 'sexto', 7: 'séptimo',
              8: 'octavo', 9: 'noveno', 10: 'décimo', 11: 'undécimo', 12: 'duodécimo', 13: 'decimotercero',
              14: 'decimocuarto', 15: 'decimoquinto', 16: 'decimosexto', 17: 'decimoséptimo',
              18: 'decimoctavo', 19: 'decimonoveno', 20: 'vigésimo'}


def ordinal(n: int, femenino: bool) -> str:
    palabra = _ORDINALES.get(n)
    if not palabra:
        return palabras(n)
    return palabra[:-1] + 'a' if femenino else palabra


def digitos(token: str) -> str:
    """Lee un número cualquiera: enteros normales en palabras; ceros a la izquierda dígito a dígito."""
    if len(token) > 1 and token.startswith('0'):
        return ' '.join(palabras(int(d)) for d in token)
    return palabras(int(token))


# ───────────────────────────── locución ─────────────────────────────

_ROMANOS_VALIDOS = re.compile(r'^(?=.)M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$')
_ROMANOS_AMBIGUOS = {'MI', 'DI', 'LI', 'CI', 'MC', 'DC', 'CD', 'MD', 'DM', 'MM', 'CM', 'MIX', 'DIV', 'CIV', 'LIV'}
_CONTEXTO_ROMANO = re.compile(r'(?<![\w])(?:siglos?|s\.|capítulos?|tomos?|volúmenes?|volumen|parte|libro|canto|año|sección|título|t\.|a\.|'
                              r'partes|libros|secciones|actos?|escenas?|fases?|técnicas?|vers\.|versículos?|apéndices?|láminas?|'
                              r'figuras?|tablas?|cuadros?)\s*$', re.I)
_LETRAS = {'A': 'a', 'B': 'be', 'C': 'ce', 'D': 'de', 'E': 'e', 'F': 'efe', 'G': 'ge', 'H': 'hache', 'I': 'i',
           'J': 'jota', 'K': 'ka', 'L': 'ele', 'M': 'eme', 'N': 'ene', 'Ñ': 'eñe', 'O': 'o', 'P': 'pe', 'Q': 'cu',
           'R': 'erre', 'S': 'ese', 'T': 'te', 'U': 'u', 'V': 'uve', 'W': 'doble ve', 'X': 'equis', 'Y': 'ye',
           'Z': 'zeta'}
# Siglas que se deletrean; el resto de las palabras en mayúsculas se dice como palabra.
_SIGLAS_DELETREADAS = {'OMT', 'RCA', 'FNA', 'CDE', 'UN', 'ONU', 'DNI', 'CGT', 'UCR', 'OCR', 'PDF'}
_MAY = 'A-ZÁÉÍÓÚÑÜ'
_MIN = 'a-záéíóúñü'


_CIERRAN_ORACION = {'etcétera', 'obra citada', 'artículo citado', 'lugar citado', 'citado', 'ibídem', 'ídem',
                    'sin fecha', 'sin lugar', 'siguientes', 'Buenos Aires', 'Estados Unidos', 'varios autores'}


def _con_punto(rx_o_texto: str, expansion: str, texto: str, flags: int = 0) -> str:
    """Sustituye una abreviatura; el punto sólo se conserva si la abreviatura suele cerrar la oración."""
    def cambio(m: re.Match) -> str:
        resto = texto[m.end():]
        cierra = (expansion in _CIERRAN_ORACION and m.group(0).endswith('.')
                  and (not resto.strip() or re.match(r'^\s+[' + _MAY + r'¿¡«“"]', resto)))
        return expansion + ('.' if cierra else '')
    return re.sub(rx_o_texto, cambio, texto, flags=flags)


def _abreviaturas(t: str) -> str:
    reglas = [
        (r'\bAA\.\s?VV\.?', 'varios autores'),
        (r'\ba\.\s?C\.', 'antes de Cristo'),
        (r'\bd\.\s?C\.', 'después de Cristo'),
        (r'\bEE\.\s?UU\.?', 'Estados Unidos'),
        (r'\bBs\.?,?\s+As\.?', 'Buenos Aires'),
        (r'\bop\.\s*cit\b\.?', 'obra citada'),
        (r'\bart\.\s*cit\b\.?', 'artículo citado'),
        (r'\bloc\.\s*cit\b\.?', 'lugar citado'),
        (r'\bcit\b\.?', 'citado'),
        (r'\bIbíd\b\.?|\bIbid\b\.?|\bIb\.(?=\s|,)', 'ibídem'),
        (r'\bId\b[.,]+(?=\s|,)', 'ídem'),
        (r'\bCfr\b\.*|\bcf\b\.', 'véase'),
        (r'\bp\.\s*e\.', 'por ejemplo'),
        (r'\betc\b\.?', 'etcétera'),
        (r'\bs\.\s?d\.', 'sin fecha'),
        (r'\bs\.\s?f\.', 'sin fecha'),
        (r'\bs\.\s?l\.', 'sin lugar'),
        (r'\bvs\.', 'versus'),
        (r'\bsigs?\.', 'siguientes'),
        (r'\bss\.', 'siguientes'),
        (r'\b[Pp]p\.\s*(?=\d)', 'páginas '),
        (r'\bpágs\.\s*', 'páginas '),
        (r'\bpags\.\s*', 'páginas '),
        (r'\bpág\.\s*', 'página '),
        (r'\bpag\.\s*', 'página '),
        (r'\b[Pp]\.\s*(?=\d)', 'página '),
        (r'\b[Vv]ols\.', 'volúmenes'),
        (r'\b[Vv]ol\.', 'volumen'),
        (r'\b[Cc]aps\.', 'capítulos'),
        (r'\b[Cc]ap\.', 'capítulo'),
        (r'\bart\.\s*(?=\d)', 'artículo '),
        (r'\bart\.', 'artículo'),
        (r'\bt\.\s*(?=\d|[IVXLC]+\b)', 'tomo '),
        (r'\bn\.\s*(?=\d)', 'número '),
        (r'\ba\.\s*(?=[IVXLC]+\b|\d)', 'año '),
        (r'\bEd\.\s*(?=[' + _MAY + r'])', 'Editorial '),
        (r'\bEd,\s*(?=[' + _MAY + r'])', 'Editorial '),
        (r'\bed\.', 'edición'),
        (r'\btrad\.', 'traducción'),
        (r'\bcomp\.', 'compilador'),
        (r'\bcoord\.', 'coordinador'),
        (r'\bDra\.', 'doctora'),
        (r'\bDr\.', 'doctor'),
        (r'\bLic\.', 'licenciado'),
        (r'\bProf\.', 'profesor'),
        (r'\bSra\.', 'señora'),
        (r'\bSr\.', 'señor'),
        (r'\bUds?\.', 'usted'),
        (r'\b[Ss]\.\s*(?=[IVXLCDM]+\b)', 'siglo '),
        (r'\bS\.\s*(?=Constantino|Accut[iu]fatu)', 'San '),
        (r'\bNº\.?\s*(?=\d)|\bN°\.?\s*(?=\d)|\bn\.º\s*(?=\d)|\bnº\.?\s*(?=\d)|\bn°\.?\s*(?=\d)', 'número '),
        (r'\(V\.\s', '(véase '),
        (r'\bv\.\s*(?=[' + _MAY + r'])', 'véase '),
    ]
    for rx, expansion in reglas:
        t = _con_punto(rx, expansion, t)
    return t


# Reyes, papas y emperadores: hasta diez se dicen con ordinal (Carlos V → Carlos quinto).
_REYES = re.compile(r'\b(?:Alejandro|Alfonso|Carlos|Catalina|Enrique|Federico|Felipe|Fernando|Francisco|Guillermo|Isabel|'
                    r'Jacobo|Jorge|Juan|Pablo|León|Luis|Napoleón|Nicolás|Pedro|Pío|Ramsés)\s+$')
_REINAS = re.compile(r'\b(?:Catalina|Isabel)\s+$')
_CONGRESOS = re.compile(r'\s+(?:Congreso|Encuentro|Simposio|Coloquio|Concilio)\b')
_LIBROS_BIBLICOS = re.compile(r'\.?\s+(?:Samuel|Reyes|Crónicas|Cor[ií]n?t|Tesal|Timoteo|Macabeos)')
_FIN_DE_FRASE = re.compile(r'(?:^|[.:;!?…—–-])\s*$')
_OTRO_ROMANO = r'(?:[IVXLC]+|[ivxlc]+)(?![\w])'


def _iniciales(t: str) -> str:
    def cambio(m: re.Match) -> str:
        # «I. El espacio…», «X. Errores»: numeración de un apartado, no la inicial de un nombre.
        if re.fullmatch(r'[IVX]\.\s*', m.group(0)):
            antes = t[:m.start()]
            if (not antes.strip() or (m.group(0)[0] == 'I' and _FIN_DE_FRASE.search(antes))
                    or _LIBROS_BIBLICOS.match(t[m.start() + 1:])):
                return m.group(0)
        return re.sub(r'([A-ZÑ])\.\s*', lambda x: _LETRAS[x.group(1)] + ' ', m.group(0))
    return re.sub(r'(?<![\w.])(?:[A-ZÑ]\.\s*)+(?=[' + _MAY + r'][' + _MIN + r'])', cambio, t)


def _es_romano(romano: str, antes: str, despues: str) -> bool:
    """Distingue un número romano de una letra (rayos X, el doctor X.), una sigla o una palabra de otro idioma."""
    if _CONTEXTO_ROMANO.search(antes):
        return True
    if re.match(r"['’]\w|[.,]\w", despues) or re.search(r'\bletras?(?:\s+\w+)?\s+(?:[A-Z]\s+y\s+)?$', antes):
        return False  # I'm, l'esprit mal reconocido, «las letras griegas I y X»
    if re.search(r'\b(?:señor|señora|señorita|doctor|doctora)\s+$', antes) or re.match(r'\s+en\s+[A-Z](?!\w)', despues):
        return False  # la señorita I. von K.; «transformar el I en P»
    if len(romano) > 1 and romano not in _ROMANOS_AMBIGUOS:
        # «LO QUE VI AYER»: dentro de un texto en mayúsculas es una palabra.
        return romano != 'VI' or not (re.search(r'[' + _MAY + r']{2,}\s+$', antes)
                                      or re.match(r'\s+[' + _MAY + r']{2,}', despues))
    if romano == 'I':
        # En español la I suelta es casi siempre un número; las excepciones son el artículo
        # italiano y el pronombre inglés («I Puritani», «I proverbi», «I have»).
        if re.search(r'[“«"‘\']\s*$', antes) and re.match(r'\s+\w', despues):
            return False
        if re.match(r'\s+[' + _MIN + r'ò]', despues):
            return bool(_REYES.search(antes) or re.match(r'\s+(?:y|e|o|u|a|al|de|del|en)\b', despues))
        return True
    # X, V y siglas ambiguas también son letras o nombres: hace falta una señal de que son números.
    if _REYES.search(antes):
        return True
    if romano not in 'LCDM' and not antes.strip() and re.match(r'[.)]\s+[' + _MAY + r'¿¡«“"]', despues):
        return True  # encabezado o ítem numerado
    if re.search(r'(?<![\w])[IVXLC]+\s*(?:,|-|–|y|e|o|a|al)\s*$', antes) and re.search(r'[IVXLC]{2,}\W+\w*\W*$|[IV]\s*[-–,]\s*$', antes):
        return True  # serie: siglos IX o X
    # Citas: (X, 149) · Rig Veda, X, 89 · De bapt., V) · LI (1949)
    return bool((re.search(r'[,(;]\s*$', antes)
                 and re.match(r'\s*,\s*(?:\d|' + _OTRO_ROMANO + r')|\s+\(\d', despues))
                or (re.search(r',\s*$', antes) and re.match(r'\s*\)', despues)))


def _romanos(t: str) -> str:
    def cambio(m: re.Match) -> str:
        romano = m.group(1)
        antes, despues = t[:m.start()], t[m.end():]
        if not _ROMANOS_VALIDOS.match(romano) or not _es_romano(romano, antes, despues):
            return romano
        valores = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
        n = 0
        for j, c in enumerate(romano):
            siguiente = valores.get(romano[j + 1]) if j + 1 < len(romano) else None
            n += -valores[c] if siguiente and valores[c] < siguiente else valores[c]
        if n <= 10 and _REYES.search(antes):
            return ordinal(n, bool(_REINAS.search(antes)))
        if n <= 10 and _CONGRESOS.match(despues):
            return {1: 'primer', 3: 'tercer'}.get(n) or ordinal(n, False)
        return palabras(n)
    # Compases y medidas: 2 X 4 → dos por cuatro (y «3X4,4X4» son dos, no un decimal).
    t = re.sub(r'(\d)\s?[xX×]\s?(\d+)(,(?=\d+\s?[xX×]))?', lambda m: f'{m[1]} por {m[2]}' + (', ' if m[3] else ''), t)
    return re.sub(r'(?<![\w])([IVXLCDM]+)(?![\w])', cambio, t)


def _siglas_y_mayusculas(t: str) -> str:
    def cambio(m: re.Match) -> str:
        palabra = m.group(0)
        if palabra in _SIGLAS_DELETREADAS:
            return ' '.join(_LETRAS.get(c, c) for c in palabra)
        return palabra.lower()
    return re.sub(r'(?<![\w])[' + _MAY + r']{2,}(?![\w])', cambio, t)


def _numeros(t: str) -> str:
    # Ordinales: 2ª → segunda, 8º → octavo, 1.º → primero.
    t = re.sub(r'(?<![\w.,])(\d{1,3})\s?\.?\s?([ºª°])(?![\w])',
               lambda m: ordinal(int(m.group(1)), m.group(2) == 'ª'), t)
    # Décadas abreviadas: ’30 → treinta.
    t = re.sub(r'[’\'](\d{2})(?![\w])', lambda m: palabras(int(m.group(1))), t)
    # Miles con punto: 1.250.000 → 1250000.
    t = re.sub(r'(?<![\w.,])\d{1,3}(?:\.\d{3})+(?![\w]|[.,]\d)', lambda m: m.group(0).replace('.', ''), t)
    # Números pegados a una palabra o a unas comillas de cierre (llamadas a nota que el OCR no
    # marcó como superíndice): no se leen.
    t = re.sub(r'(?<=[^\W\d_”"»])\d{1,2}(?![\w])|(?<=[^\W\d_]\.)\d{1,2}(?![\w])', '', t)
    # Rangos: 17-18 → diecisiete a dieciocho; 476/8 → cuatrocientos setenta y seis a ocho.
    t = re.sub(r'(?<![\w.,])(\d+)\s?[-–—/]\s?(\d+)(?![\w]|[.,]\d)',
               lambda m: digitos(m.group(1)) + ' a ' + digitos(m.group(2)), t)
    # Decimales: 3,5 → tres coma cinco.
    t = re.sub(r'(?<![\w.,])(\d+),(\d+)(?![\w]|[.,]\d)',
               lambda m: digitos(m.group(1)) + ' coma ' + (digitos(m.group(2)) if m.group(2)[0] != '0' or len(m.group(2)) == 1 else ' '.join(palabras(int(d)) for d in m.group(2))), t)
    # Enteros.
    t = re.sub(r'\d+', lambda m: digitos(m.group(0)) + (' ' if re.match(r'[^\W\d_]', t[m.end():m.end() + 1]) else ''), t)
    return t


def _simbolos(t: str) -> str:
    t = re.sub(r'(\w)\s*%', r'\1 por ciento', t)
    t = t.replace('%', ' por ciento ')
    t = re.sub(r'(?<=\w)@(?=\w)', ' arroba ', t)
    t = re.sub(r'\s&\s', ' y ', t)
    t = re.sub(r'&(?=\S)', '', t)  # restos de OCR (&Os ruego…)
    t = re.sub(r'(?<=\d)\s?\+\s?(?=\d)', ' más ', t)
    t = re.sub(r'\s\+\s', ', ', t)
    t = t.replace('+', '')
    t = re.sub(r'\s=\s', ' igual a ', t)
    t = re.sub(r'(?<=\w)=\s+', '', t)  # palabra cortada por «=» al final de línea
    t = t.replace('=', ' ')
    t = re.sub(r'(?<=[' + _MIN + r'])/(?=[' + _MIN + r'])', ' o ', t, flags=re.I)
    t = re.sub(r'\s/\s|/', ', ', t)
    t = re.sub(r'[*#|_~\\<>§]', ' ', t)
    return t


def _direcciones(t: str) -> str:
    """Correos y enlaces: se dice la dirección del sitio, sin el camino ni el protocolo."""
    t = re.sub(r'\b([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)',
               lambda m: m.group(1).replace('.', ' punto ') + ' arroba ' + m.group(2).replace('.', ' punto '), t)

    def sitio(m: re.Match) -> str:
        dominio = re.sub(r'^www\.', '', m.group(2) or m.group(1)).split('/')[0]
        return 'enlace a ' + dominio.replace('.', ' punto ').replace('-', ' ')
    t = re.sub(r'https?://(?:www\.)?([^\s/]+)\S*|\bwww\.([^\s/]+)\S*', sitio, t)
    return t


def _editoriales(t: str) -> str:
    """Marcas de edición entre corchetes: las de revisión no se leen; los demás corchetes sólo se quitan."""
    t = re.sub(r'\[(?:lectura (?:incierta|dudosa)|palabra (?:parcialmente )?(?:cortada|borrada)|texto cortado|'
               r'inicio cortado|título cortado|línea cortada|fragmento)[^\]]*\]', '', t, flags=re.I)
    t = re.sub(r'\[\s*\.{2,3}\s*\]|\[\s*…\s*\]', ' … ', t)
    return t.replace('[', '').replace(']', '')


def _pausas(t: str) -> str:
    """Incisos entre paréntesis o rayas → comas, para que el oyente note el inciso."""
    t = re.sub(r'\s*[—–]\s*', ', ', t)                 # raya de inciso
    t = re.sub(r'\s+-\s+', ', ', t)                     # guion suelto con espacios
    t = re.sub(r'\s*\(\s*', ', ', t)
    t = re.sub(r'\s*\)\s*', ', ', t)
    t = re.sub(r'[“”«»"]', '', t)
    t = re.sub(r'\s*,(?:\s*,)+', ',', t)
    t = re.sub(r'([.!?…])\s*,', r'\1', t)
    t = re.sub(r'^[\s,;:]+', '', t)
    t = re.sub(r'\s+([,;:.!?…])', r'\1', t)
    t = re.sub(r',\s*([.;:!?…])', r'\1', t)
    t = re.sub(r',\s*$', '', t)
    return t


def _expandir(t: str, es_titulo: bool = False) -> str:
    t = _editoriales(t)
    t = _direcciones(t)
    t = _abreviaturas(t)
    t = _iniciales(t)
    t = _romanos(t)
    t = _numeros(t)
    t = _simbolos(t)
    t = _siglas_y_mayusculas(t)
    t = _pausas(t)
    t = re.sub(r'\s+', ' ', t).strip()
    if t and not re.search(r'[.!?…,;:]$', t):
        t += '.'
    return t


_RE_MARCADOR = re.compile(r'^(?:[•·*]\s*|(?:\d{1,2}|[a-z])\s*[.)]\s+(?=[' + _MAY + r'¿¡“"«\'‘(]))')
_RE_NUMERO_DE_NOTA = re.compile(r'^\d{1,3}\s+(?=[' + _MAY + r'])')
_RE_SECCION = re.compile(r'^(\d+(?:\.\d+)+)\.?\s+(?=\S)')


def sin_marca_de_lista(texto: str) -> str:
    """Quita lo que no se lee en voz alta: viñetas, «a)», «1.» al comienzo del ítem, número de nota."""
    texto = _RE_MARCADOR.sub('', texto, count=1)
    return _RE_NUMERO_DE_NOTA.sub('', texto, count=1)


def locucion(unidad: dict, sustituciones: dict[str, str] | None = None) -> str:
    """Texto que se le manda al sintetizador para una unidad (visible → locución)."""
    visible = unidad['texto']
    sustituidas = sustituciones or {}
    if huella(visible) in sustituidas:  # a mano, antes de la expansión automática
        return _expandir(sustituidas[huella(visible)])
    es_titulo = unidad['tag'] in ('h2', 'h3')
    if unidad.get('items'):
        # Una lista numerada se dice entera, con una pausa entre ítems y sin sus números.
        frases = []
        for item in unidad['items']:
            frase = _expandir(sin_marca_de_lista(item))
            if frase and not re.search(r'[.!?…]$', frase):
                frase = re.sub(r'[,;:]$', '', frase) + '.'
            frases.append(frase)
        return ' '.join(f for f in frases if f)
    if es_titulo:
        if _ROMANOS_VALIDOS.fullmatch(visible) and re.fullmatch(r'[IVXLCDM]+', visible):
            return _romanos('sección ' + visible).removeprefix('sección ')
        visible = re.sub(r'^[a-z]\s*[.)]\s+(?=\S)', '', visible)  # «a) Título»: la letra no se lee
        m = _RE_SECCION.match(visible)
        if m:
            numero = ' punto '.join(digitos(p) for p in m.group(1).split('.'))
            visible = numero + ', ' + visible[m.end():]
        return _expandir(visible, es_titulo=True)
    return _expandir(sin_marca_de_lista(visible))


def es_locutable(texto: str) -> bool:
    return bool(re.search(r'[^\W_]', texto))


# ──────────────────────────── manifest / disco ────────────────────────────

def cargar_sustituciones() -> dict[str, str]:
    if not SUSTITUCIONES.exists():
        return {}
    datos = json.loads(SUSTITUCIONES.read_text(encoding='utf-8'))
    return {k: v for k, v in datos.items() if not k.startswith('_') and isinstance(v, str)}


def catalogo() -> list[dict]:
    libros = json.loads((RAIZ / 'catalogo.json').read_text(encoding='utf-8'))['texts']
    return [cap for libro in libros for cap in (libro.get('chapters') or [libro])]


def resolver_entradas(entradas: list[str]) -> list[dict]:
    todos = catalogo()
    if not entradas:
        return todos
    elegidos = []
    for entrada in entradas:
        nombre = Path(entrada).name
        hallado = [t for t in todos if entrada == t['id'] or nombre == Path(t['file']).name or t['id'].startswith(entrada + '-')]
        if not hallado:
            raise SystemExit(f'«{entrada}» no está en catalogo.json (se acepta el id o el nombre del HTML).')
        elegidos.extend(hallado)
    return elegidos


def plan_de(texto_catalogo: dict, sustituciones: dict[str, str]) -> list[dict]:
    """Unidades del libro con su huella visible, su locución y el nombre de su MP3."""
    html = (RAIZ / texto_catalogo['file']).read_text(encoding='utf-8')
    plan = []
    for unidad in extraer.unidades(html):
        locuta = locucion(unidad, sustituciones)
        plan.append({
            'inicio': unidad['indice'], 'fin': unidad['fin'], 'visible': huella(unidad['texto']),
            'locucion': locuta, 'elegible': es_locutable(locuta), 'texto': unidad['texto'],
            'archivo': huella(locuta) + '.mp3' if es_locutable(locuta) else None,
        })
    return plan


def mp3_valido(ruta: Path) -> bool:
    try:
        if ruta.stat().st_size < 1024:
            return False
        with ruta.open('rb') as f:
            cabecera = f.read(3)
        return cabecera == b'ID3' or (cabecera[0] == 0xFF and cabecera[1] & 0xE0 == 0xE0)
    except (OSError, IndexError):
        return False


async def sintetizar(locuta: str, voz: str, destino: Path, reintentos: int = 5) -> None:
    import edge_tts
    ultimo: Exception | None = None
    for intento in range(1, reintentos + 1):
        temporal = destino.with_suffix('.tmp')
        try:
            # Sin tope, una conexión colgada detiene toda la generación.
            await asyncio.wait_for(edge_tts.Communicate(locuta, voz).save(str(temporal)), timeout=180)
            if not mp3_valido(temporal):
                raise RuntimeError('el MP3 salió vacío o inválido')
            temporal.replace(destino)
            return
        except Exception as error:  # red, servicio, audio vacío…
            ultimo = error
            temporal.unlink(missing_ok=True)
            await asyncio.sleep(min(30, 2 ** intento))
    raise RuntimeError(f'no se pudo sintetizar tras {reintentos} intentos: {ultimo}')


def escribir_manifest(carpeta: Path, texto_catalogo: dict, voz: str, plan: list[dict], completo: bool) -> None:
    manifest = {
        'version': VERSION_DEL_MANIFEST, 'documento': texto_catalogo['id'], 'voz': voz,
        'nombre': NOMBRE_DE_LA_VOZ, 'formato': 'mp3', 'completo': completo,
        'unidades': [{'inicio': p['inicio'], 'fin': p['fin'], 'visible': p['visible'], 'archivo': p['archivo'],
                      'caracteres': len(p['locucion'])} for p in plan if p['elegible']],
        'omitidas': [p['inicio'] for p in plan if not p['elegible']],
    }
    temporal = carpeta / 'manifest.json.tmp'
    temporal.write_text(json.dumps(manifest, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    temporal.replace(carpeta / 'manifest.json')


def archivos_vigentes(carpeta: Path, voz: str) -> set[str]:
    """Si el manifest es de otra voz, nada de lo que hay se reutiliza."""
    ruta = carpeta / 'manifest.json'
    try:
        if json.loads(ruta.read_text(encoding='utf-8')).get('voz') != voz:
            return set()
    except (OSError, ValueError):
        pass  # sin manifest todavía: los MP3 por huella se pueden reutilizar
    return {p.name for p in carpeta.glob('*.mp3')}


async def generar(texto_catalogo: dict, voz: str, salida: Path, concurrencia: int,
                  sustituciones: dict[str, str], forzar: bool) -> dict:
    carpeta = salida / texto_catalogo['id']
    carpeta.mkdir(parents=True, exist_ok=True)
    for resto in carpeta.glob('*.tmp'):
        resto.unlink()  # síntesis interrumpida
    plan = plan_de(texto_catalogo, sustituciones)
    existentes = set() if forzar else archivos_vigentes(carpeta, voz)
    pendientes = {}
    for p in plan:
        if p['elegible'] and (p['archivo'] not in existentes or not mp3_valido(carpeta / p['archivo'])):
            pendientes[p['archivo']] = p['locucion']
    total_unicos = len({p['archivo'] for p in plan if p['elegible']})
    print(f"{texto_catalogo['id']}: {len(plan)} unidades, {total_unicos} audios; "
          f"{total_unicos - len(pendientes)} reutilizados, {len(pendientes)} por generar", flush=True)
    cola = list(pendientes.items())
    hechos = 0
    fallos: list[str] = []
    semaforo = asyncio.Semaphore(concurrencia)
    inicio = time.time()

    async def uno(archivo: str, locuta: str) -> None:
        nonlocal hechos
        async with semaforo:
            try:
                await sintetizar(locuta, voz, carpeta / archivo)
            except Exception as error:
                fallos.append(f'{archivo}: {error}')
                return
            hechos += 1
            if hechos % 25 == 0 or hechos == len(cola):
                print(f'  {hechos}/{len(cola)} · {time.time() - inicio:.0f} s', flush=True)

    await asyncio.gather(*(uno(a, l) for a, l in cola))
    completo = not fallos
    # Sólo el manifest que describe los archivos que existen de verdad.
    if completo:
        escribir_manifest(carpeta, texto_catalogo, voz, plan, True)
        vigentes = {p['archivo'] for p in plan if p['elegible']}
        for viejo in carpeta.glob('*.mp3'):
            if viejo.name not in vigentes:
                viejo.unlink()  # audio de un texto que cambió: ya nadie lo referencia
    for fallo in fallos:
        print('  ✗ ' + fallo, flush=True)
    return {'id': texto_catalogo['id'], 'unidades': len(plan), 'generados': hechos, 'fallos': len(fallos)}


def verificar(texto_catalogo: dict, voz: str, salida: Path, sustituciones: dict[str, str]) -> list[str]:
    """Cada unidad elegible debe tener su MP3 (válido) y su entrada en el manifest, con el texto vigente."""
    carpeta = salida / texto_catalogo['id']
    problemas = []
    plan = plan_de(texto_catalogo, sustituciones)
    try:
        manifest = json.loads((carpeta / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return [f"{texto_catalogo['id']}: falta manifest.json"]
    if manifest.get('voz') != voz:
        problemas.append(f"{texto_catalogo['id']}: el manifest es de la voz {manifest.get('voz')}, no de {voz}")
    por_inicio = {u['inicio']: u for u in manifest.get('unidades', [])}
    for p in plan:
        if not p['elegible']:
            continue
        entrada = por_inicio.get(p['inicio'])
        etiqueta = f"{texto_catalogo['id']} bloque {p['inicio']} «{p['texto'][:40]}»"
        if not entrada:
            problemas.append(f'{etiqueta}: sin entrada en el manifest')
        elif entrada['visible'] != p['visible'] or entrada['archivo'] != p['archivo'] or entrada['fin'] != p['fin']:
            problemas.append(f'{etiqueta}: el texto cambió desde la generación')
        if not mp3_valido(carpeta / (p['archivo'] or '')):
            problemas.append(f"{etiqueta}: MP3 ausente o vacío ({p['archivo']})")
    return problemas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('entradas', nargs='*', help='id o HTML de catalogo.json; sin argumentos, todo el catálogo')
    parser.add_argument('--voz', default=vozDeLectura, help=f'voz de Edge (por defecto {vozDeLectura})')
    parser.add_argument('--salida', default=str(RAIZ / 'audio'), help='carpeta de salida (por defecto audio/)')
    parser.add_argument('--concurrencia', type=int, default=4)
    parser.add_argument('--forzar', action='store_true', help='volver a sintetizar aunque el MP3 exista')
    parser.add_argument('--verificar', action='store_true', help='sólo comprobar; no sintetiza')
    parser.add_argument('--mostrar', action='store_true', help='imprimir la locución de cada unidad y salir')
    args = parser.parse_args()

    elegidos = resolver_entradas(args.entradas)
    sustituciones = cargar_sustituciones()
    salida = Path(args.salida)
    if args.mostrar:
        for t in elegidos:
            for p in plan_de(t, sustituciones):
                print(f"[{t['id']} #{p['inicio']} huella-visible={p['visible']}] {p['locucion']}")
        return
    if not args.verificar:
        resultados = [asyncio.run(generar(t, args.voz, salida, args.concurrencia, sustituciones, args.forzar))
                      for t in elegidos]
        if any(r['fallos'] for r in resultados):
            print('Hubo fallos; volvé a ejecutar el script para completar lo que falta.')
            sys.exit(1)
    problemas = [p for t in elegidos for p in verificar(t, args.voz, salida, sustituciones)]
    for p in problemas:
        print('✗ ' + p)
    if problemas:
        sys.exit(1)
    total = sum(len(extraer.unidades((RAIZ / t['file']).read_text(encoding='utf-8'))) for t in elegidos)
    print(f'✓ Verificado: {total} unidades revisadas, cada unidad elegible tiene su MP3 y su entrada en el manifest.')


if __name__ == '__main__':
    main()
