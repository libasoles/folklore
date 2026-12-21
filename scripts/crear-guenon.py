#!/usr/bin/env python3
"""Crea la edición de lectura de «Símbolos fundamentales de la Ciencia Sagrada» (René Guénon).

Fuente: .revision/guenon/fuente-archive-org.txt (OCR de archive.org, edición Paidós Orientalia 1995,
compilación de Michel Válsan). Sólo usa la biblioteca estándar.

    python3 scripts/crear-guenon.py            # escribe textos/René Guénon - Símbolos fundamentales….html
    python3 scripts/crear-guenon.py --resumen  # sólo muestra capítulos y párrafos, sin escribir

El libro tiene 75 capítulos más la introducción de Válsan. El índice los lista todos; sólo los de
SELECCION (los más cercanos al folklore) llevan el texto completo. Para sumar otro capítulo, agregar su
número a SELECCION y volver a ejecutar; después regenerar los audios.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / '.revision' / 'guenon' / 'fuente-archive-org.txt'
SALIDA = RAIZ / 'textos' / 'René Guénon - Símbolos fundamentales de la Ciencia Sagrada.html'
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
ID = 'guenon-simbolos-ciencia-sagrada'

# Capítulos con texto completo: temas de fiestas, creencias, leyendas, objetos y signos populares.
SELECCION = {2, 5, 7, 9, 18, 21, 25, 28, 35, 37, 38, 51, 67, 68}

# (línea del número romano en la fuente, título) — títulos corregidos contra el cuerpo del texto.
# El OCR rompe muchos números romanos; el orden de las líneas es la referencia. La línea 0 es la introducción.
CAPITULOS = [
    (1829, 'Introducción (de Michel Válsan)'),
    (2446, 'La reforma de la mentalidad moderna'), (2657, 'El Verbo y el símbolo'),
    (2903, 'El Sagrado Corazón y la leyenda del Santo Graal'), (3344, 'El Santo Graal'),
    (3896, 'Tradición e «inconsciente»'), (4072, 'La ciencia de las letras'),
    (4348, 'El lenguaje de los pájaros'), (4572, 'La idea del centro en las tradiciones antiguas'),
    (5103, 'Las flores simbólicas'), (5298, 'El triple recinto druídico'),
    (5610, 'Los guardianes de Tierra Santa'), (6015, 'La Tierra del Sol'),
    (6284, 'El zodiaco y los puntos cardinales'), (6492, 'La Tetraktys y el «cuadrado de cuatro»'),
    (6699, 'Un jeroglífico del Polo'), (6827, 'Las «cabezas negras»'), (6967, 'La letra G y el svástika'),
    (7180, 'Algunos aspectos del simbolismo de Jano'), (7532, 'El jeroglífico de Cáncer'), (7767, 'Shêt'),
    (8036, 'Sobre la significación de las fiestas «carnavalescas»'),
    (8272, 'Algunos aspectos del simbolismo del pez'), (8527, 'Los misterios de la letra Nûn'),
    (8741, 'El jabalí y la osa'), (9058, 'Las «piedras del rayo»'), (9276, 'Las armas simbólicas'),
    (9535, 'Sayfu-l-Islâm'), (9783, 'El simbolismo de los cuernos'), (10029, 'La caverna y el laberinto'),
    (10394, 'El corazón y la caverna'), (10587, 'La montaña y la caverna'),
    (10763, 'El corazón y «el huevo del mundo»'), (10930, 'La caverna y «el huevo del mundo»'),
    (11105, 'La salida de la caverna'), (11251, 'Las puertas solsticiales'),
    (11470, 'El simbolismo del zodiaco entre los pitagóricos'), (11686, 'El simbolismo solsticial de Jano'),
    (11868, 'Acerca de los dos San Juan'), (12045, 'El simbolismo de la cúpula'), (12289, 'La cúpula y la rueda'),
    (12473, 'La puerta estrecha'), (12654, 'El octógono'), (12833, 'La «piedra angular»'),
    (13490, '«Lapsit exillis»'), (13740, 'El-Arkân'), (13926, '«Reunir lo disperso»'),
    (14121, 'El blanco y el negro'), (14254, 'Piedra negra y piedra cúbica'),
    (14408, 'Piedra bruta y piedra tallada'), (14558, 'Los símbolos de la analogía'),
    (14739, 'El «árbol del mundo»'), (14972, 'El árbol y el vajra'),
    (15083, 'El «árbol de vida» y el licor de inmortalidad'), (15233, 'El simbolismo de la escala'),
    (15411, 'El «ojo de la aguja»'), (15539, '«El paso de las aguas»'), (15662, 'Los siete rayos y el arco iris'),
    (15881, 'Ianua Caeli'), (16102, '«Kâla-mukha»'), (16352, 'La luz y la lluvia'),
    (16554, 'La cadena de los mundos'), (16995, 'Las «raíces de las plantas»'), (17226, 'El simbolismo del puente'),
    (17385, 'El puente y el arco iris'), (17579, 'La cadena de unión'), (17715, 'Encuadres y laberintos'),
    (17939, 'El «cuatro de cifra»'), (18136, 'Ligaduras y nudos'),
    (18307, 'El corazón irradiante y el corazón en llamas'), (18562, 'Corazón y cerebro'),
    (19052, 'El emblema del Sagrado Corazón en una sociedad secreta americana'),
    (19310, '«El ojo que lo ve todo»'), (19461, 'El grano de mostaza'), (19931, 'El éter en el corazón'),
    (20268, 'La Ciudad divina'),
]
# Líneas de los títulos de parte (se descartan del cuerpo del capítulo anterior) y primer capítulo de cada una.
PARTES = [
    (2436, 1, 'El simbolismo tradicional y algunas de sus aplicaciones'), (4562, 8, 'Símbolos del centro y del mundo'),
    (7171, 18, 'Símbolos de la manifestación cíclica'), (9049, 25, 'Algunas armas simbólicas'),
    (10020, 29, 'Simbolismo de la forma cósmica'), (12036, 39, 'Simbolismo constructivo'),
    (14549, 50, 'Simbolismo axial y simbolismo de pasaje'), (18298, 69, 'Simbolismo del corazón'),
]
FIN_DEL_TEXTO = 20513  # «ANEXO»: notas y apéndices de la compilación, fuera de esta edición
ENCABEZADO = re.compile(r'SÍMBOLOS FUNDAMENTALES DE LA CIENCIA SAGRADA')
SOLO_NUMERO = re.compile(r'^\s*(\d{1,3})\s*$')
FIN_DE_ORACION = re.compile(r'[.!?…:;»”"\')\]]\s*$')
ROMANOS = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']


def romano(n: int) -> str:
    valores = [(50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]
    r = ''
    for v, s in valores:
        while n >= v:
            r += s
            n -= v
    return r


def es_mayuscula(t: str) -> bool:
    letras = [c for c in t if c.isalpha()]
    return bool(letras) and sum(c.isupper() for c in letras) > 0.7 * len(letras)


def limpiar(t: str) -> str:
    return re.sub(r'\s+', ' ', t).strip()


def unir_lineas(lineas: list[str]) -> str:
    texto = ''
    for l in lineas:
        l = l.strip()
        if not l:
            continue
        if texto.endswith('-') and l[:1].islower():
            texto = texto[:-1] + l
        else:
            texto = (texto + ' ' + l) if texto else l
    return limpiar(texto)


def basura(t: str) -> bool:
    letras = sum(c.isalpha() for c in t)
    return letras < 4 or letras < 0.5 * len(t)


PAGINAS = {2: 55, 5: 81, 7: 91, 9: 107, 18: 151, 21: 168, 25: 189, 28: 203, 35: 235, 37: 244, 38: 248,
           51: 310, 67: 375, 68: 379}  # páginas de inicio, leídas del índice impreso del libro
MARCA_DE_NOTA = re.compile(r'^(?:[*?%$:]|\d{1,2}\s?[%*?]?|j)\s+\S')


def paginas_del_capitulo(lineas: list[str]) -> list[list[str]]:
    """Corta en páginas por los encabezados corrientes (los números de página quedan pegados a ellos)."""
    paginas, actual = [], []
    for i, l in enumerate(lineas):
        if ENCABEZADO.search(l):
            paginas.append(actual)
            actual = []
            continue
        if SOLO_NUMERO.match(l):
            sig = next((lineas[j] for j in range(i + 1, min(len(lineas), i + 6)) if lineas[j].strip()), '')
            if ENCABEZADO.search(sig) or not any(x.strip() for x in lineas[i + 1:]):
                continue
        actual.append(l)
    paginas.append(actual)
    return [p for p in paginas if any(x.strip() for x in p)]


def bloques(texto: str) -> list[str]:
    out, actual = [], []
    for l in texto.split('\n'):
        if l.strip():
            actual.append(l)
        elif actual:
            out.append(unir_lineas(actual))
            actual = []
    if actual:
        out.append(unir_lineas(actual))
    return [b for b in out if not basura(b)]


def separar(pagina: list[str]):
    """Cuerpo y notas al pie de una página. Las notas empiezan tras 3 o más líneas en blanco seguidas o
    en el primer bloque con marcador de nota (*, ?, %, un número corto…)."""
    texto = '\n'.join(pagina).strip('\n')
    partes = re.split(r'\n[ \t]*(?:\n[ \t]*){3,}', texto, maxsplit=1)
    cuerpo = bloques(partes[0])
    notas = bloques(partes[1]) if len(partes) > 1 else []
    for i, b in enumerate(cuerpo):
        if i > 0 and MARCA_DE_NOTA.match(b):
            notas = cuerpo[i:] + notas
            cuerpo = cuerpo[:i]
            break
    return cuerpo, notas


def limpiar_marcas(t: str) -> str:
    """Las llamadas de nota llegan del OCR como «?» o «'» pegados a la palabra: se quitan si siguen minúsculas."""
    return re.sub(r"(?<=\w)[?'*]+(?=\s+[a-záéíóúñü])", '', t)


def procesar(lineas: list[str]) -> dict:
    parrafos: list[str] = []
    notas: list[str] = []
    for pag in paginas_del_capitulo(lineas):
        cuerpo, pie = separar(pag)
        for b in cuerpo:
            b = limpiar_marcas(b)
            if parrafos and (b[:1] in ';,.' or (not FIN_DE_ORACION.search(parrafos[-1]) and b[:1].islower()
                                                  and not es_mayuscula(parrafos[-1]))):
                parrafos[-1] = (parrafos[-1] + b) if b[:1] in ';,.' else unir_lineas([parrafos[-1], b])
            else:
                parrafos.append(b)
        for b in pie:
            if notas and not FIN_DE_ORACION.search(notas[-1]) and b[:1].islower():
                notas[-1] = unir_lineas([notas[-1], b])
            else:
                notas.append(b)
    return {'pagina': None, 'parrafos': parrafos, 'notas': notas}


def cargar():
    L = FUENTE.read_text(encoding='utf-8').split('\n')
    inicios = [c[0] for c in CAPITULOS]
    cortes = sorted(set(inicios + [p[0] for p in PARTES] + [FIN_DEL_TEXTO]))
    caps = []
    for k, (ini, titulo) in enumerate(CAPITULOS):
        fin = next(c for c in cortes if c > ini)
        j = ini + 1  # saltar el número romano y el título (en mayúsculas, a veces en varias líneas)
        while j < fin and (not L[j].strip() or (es_mayuscula(L[j].strip()) and len(L[j].strip()) < 90)
                           or len(L[j].strip()) < 4):
            j += 1
        caps.append({'n': k, 'titulo': titulo, 'inicio': ini, 'datos': None, 'cuerpo': L[j:fin],
                     'pagina': PAGINAS.get(k)})
    return caps


def parte_de(n: int):
    actual = None
    for _, primero, nombre in PARTES:
        if n >= primero:
            actual = nombre
    return actual if n else 'Presentación'


def esc(t: str) -> str:
    return html.escape(t, quote=False)


def construir(caps) -> str:
    incluidos = [c for c in caps if c['n'] in SELECCION]
    for c in incluidos:
        c['datos'] = procesar(c['cuerpo'])
        c['datos']['pagina'] = c['pagina'] or c['datos']['pagina']
    palabras = sum(len(p.split()) for c in incluidos for p in c['datos']['parrafos'])
    # ── índice lateral
    nav, ultima = [], None
    for c in caps:
        parte = parte_de(c['n'])
        if parte != ultima:
            nav.append(f'<div class="parte">{esc(parte)}</div>')
            ultima = parte
        etiqueta = (f'{romano(c["n"])} · ' if c['n'] else '') + c['titulo']
        if c['n'] in SELECCION:
            pag = c['datos']['pagina']
            nav.append(f'<a class="minor" href="#p{c["n"]}"><span>{esc(etiqueta)}</span>'
                       f'<small>{pag if pag else ""}</small></a>')
        else:
            nav.append(f'<span class="minor off" title="No incluido en esta edición"><span>{esc(etiqueta)}</span></span>')
    # ── cuerpo
    secciones = []
    for c in incluidos:
        n, d = c['n'], c['datos']
        pag = f' · PÁGINA {d["pagina"]} DEL LIBRO' if d['pagina'] else ''
        bloques_html = [f'<h2 id="sec-{n}-0">{esc(romano(n) + ". " + c["titulo"])}</h2>']
        for i, p in enumerate(d['parrafos'], 1):
            bloques_html.append(f'<p id="sec-{n}-{i}">{esc(p)}</p>')
        if d['notas']:
            items = ''.join(f'<div class="nota">{esc(x)}</div>' for x in d['notas'])
            bloques_html.append(f'<details class="notas-capitulo"><summary>Notas del capítulo ({len(d["notas"])})'
                                f'</summary>{items}</details>')
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label"><span>CAPÍTULO {romano(n)}{pag}'
            f'</span><span>{esc(parte_de(n)).upper()}</span></div>{"".join(bloques_html)}</section>')
    nombres_no = '; '.join(f'{romano(c["n"]) if c["n"] else "Introducción"}' for c in caps if c['n'] not in SELECCION)
    nota = (f'Selección de {len(incluidos)} de los 75 capítulos del libro, la más cercana a los temas del folklore: fiestas, '
            f'creencias, leyendas, objetos y signos populares. El índice lista todos; los capítulos sin enlace no están '
            f'incluidos en esta edición. Texto obtenido de un OCR automático de la edición en español de Paidós '
            f'Orientalia (1995, compilación póstuma de Michel Válsan, copia pública de archive.org): puede contener '
            f'errores, sobre todo en las llamadas de nota, que el OCR convirtió en signos sueltos. No se cotejó con el '
            f'original. Las notas al pie de cada capítulo están al final, plegadas, y no se leen en voz alta.')
    css = (PLANTILLA / 'lectura.css').read_text(encoding='utf-8') + (
        '\n.parte{font:600 10px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;letter-spacing:.14em;'
        'text-transform:uppercase;color:var(--accent);margin:22px 0 4px}nav .off{display:flex;font-size:12px;'
        'line-height:1.45;padding:6px 0 6px 11px;color:var(--muted);opacity:.55;font-family:-apple-system,'
        'BlinkMacSystemFont,"Segoe UI",sans-serif}.notas-capitulo{font:13px/1.65 -apple-system,BlinkMacSystemFont,'
        '"Segoe UI",sans-serif;color:var(--muted);border-top:1px solid var(--line);margin:30px 0 10px;padding-top:12px}'
        '.notas-capitulo summary{cursor:pointer;font-weight:600}.nota{margin:10px 0}')
    js = (PLANTILLA / 'lectura.js').read_text(encoding='utf-8').replace('@ID@', ID)
    primero = min(SELECCION)
    titulo_completo = 'Símbolos fundamentales de la Ciencia Sagrada'
    return f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><title>{titulo_completo} · René Guénon</title>
<style>
{css}
</style><link rel="stylesheet" href="../lector.css?v=3"></head><body id="top" data-document-id="{ID}"><header data-reader-header></header>
<aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav>{"".join(nav)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="1" max="75" placeholder="{primero}" aria-label="Número de capítulo"><button>Ir al capítulo</button></form><div class="sidebar-foot">René Guénon<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">Tradición · simbolismo · folklore</div><h1>{titulo_completo}</h1><p class="author">René Guénon</p><div class="meta sans"><span>COMPILACIÓN DE MICHEL VÁLSAN</span><span>{len(incluidos)} DE 75 CAPÍTULOS</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{primero}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{primero}">Continuar donde dejaste →</a></section><div class="note" id="aviso-seleccion">{esc(nota)}</div><article id="reading" aria-label="Texto de la selección">{"".join(secciones)}</article><footer>Fin de la selección.<br>René Guénon · {titulo_completo}<br><a href="/">Biblioteca</a> · <a href="#top">Volver al comienzo ↑</a></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog" aria-labelledby="scanTitle"><div class="dialogbar"><span id="scanTitle"></span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../biblioteca.js?v=3"></script><script>
{js}
</script><script src="../lector.js?v=3"></script></body></html>
'''


def main():
    caps = cargar()
    if '--resumen' in sys.argv:
        for c in caps:
            if c['n'] in SELECCION:
                d = procesar(c['cuerpo'])
                d['pagina'] = c['pagina']
                print(f"{c['n']:>2} p.{d['pagina']} {c['titulo'][:50]:<50} {len(d['parrafos']):>3} párr. "
                      f"{sum(len(p.split()) for p in d['parrafos']):>5} pal. {len(d['notas']):>2} notas")
        return
    SALIDA.write_text(construir(caps), encoding='utf-8')
    print('escrito', SALIDA)


if __name__ == '__main__':
    main()
