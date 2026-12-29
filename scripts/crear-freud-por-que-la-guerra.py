#!/usr/bin/env python3
"""Crea la edición de lectura de «¿Por qué la guerra?» (1933 [1932]), la carta de Freud a Einstein, con la carta de Einstein.

Fuente: libros originales/freud-por-que-la-guerra.pdf (20 páginas; escaneo de las pp. 181-198 de las Obras completas de
Amorrortu, vol. 22, con la capa de texto OCR de archive.org: https://archive.org/details/por-que-la-guerra-freud-1).
Traducción de Amorrortu, con las notas de James Strachey. Necesita `pdftotext` (poppler).

    python3 scripts/crear-freud-por-que-la-guerra.py             # escribe textos/freud-por-que-la-guerra/texto.html y
                                                                 #   .revision/freud-por-que-la-guerra-entrada.json
    python3 scripts/crear-freud-por-que-la-guerra.py --resumen
    python3 scripts/crear-freud-por-que-la-guerra.py --volcar 9  # bloques extraídos de una página del PDF
    python3 scripts/crear-freud-por-que-la-guerra.py --ids

Un solo documento con tres secciones: «Nota introductoria» (James Strachey, sin su lista bibliográfica de ediciones),
«Carta de Einstein» (Caputh, 30 de julio de 1932) y «Respuesta de Freud» (Viena, septiembre de 1932). Las 9 notas al pie
(la de la carta de Einstein, la de la nota introductoria y las 7 de la carta de Freud) van plegadas al final, numeradas
de nuevo; sus llamadas, perdidas o deformadas por el OCR («*», «?», «6»), se restituyen como superíndices.
El texto viene de un OCR: ERRATAS lista cada corrección (unas 80, sobre todo r→t, e→c y comas por puntos).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import freud_corto as fc  # noqa: E402

NOMBRE_PDF = 'freud-por-que-la-guerra.pdf'
PDF = fc.RAIZ / 'libros originales' / NOMBRE_PDF
CACHE = fc.RAIZ / '.revision' / 'freud-por-que-la-guerra-dl' / 'layout.txt'
CFG = {
    'libro': 'freud-por-que-la-guerra', 'titulo': '¿Por qué la guerra?', 'autoria': 'Sigmund Freud', 'anio': '1933 [1932]',
    'pdf': NOMBRE_PDF, 'edicion': 'Carta a Albert Einstein · traducción de Amorrortu · ordenamiento de James Strachey',
    'descripcion': 'Carta abierta de Freud a Einstein (1932, publicada en 1933): el derecho y la violencia, la pulsión de '
                   'destrucción y el proceso cultural como camino contra la guerra. Incluye la carta de Einstein y la '
                   'nota introductoria de James Strachey. Traducción de Amorrortu. Con voz. Texto OCR del PDF.',
    'nota': 'Sigmund Freud, «¿Por qué la guerra? (Einstein y Freud)» (1933 [1932]), traducción de Amorrortu con '
            'ordenamiento de James Strachey (Obras completas, vol. 22, pp. 181-198). Incluye la carta de Einstein. '
            'Texto reconocido por OCR de un escaneo y corregido a mano, sin cotejar con el impreso: puede conservar '
            'erratas. Las páginas son las del PDF; cada una enlaza con su página original. Las notas al pie van '
            'plegadas al final.',
}
FIN = re.compile(r'[.?!:»…)\]"]\s*$')
# (mal, bien): erratas del OCR; se aplican al texto ya unido de cada bloque (y de cada nota).
ERRATAS = [
    # --- nota introductoria
    ('Tntercam- biaron', 'Intercambiaron'), ('Tntercambiaron', 'Intercambiaron'), ('El ma lestar', 'El malestar'),
    ('psicoamálisis', 'psicoanálisis'), ('Mundial, Pero si bien', 'Mundial. Pero si bien'), ('[ Einstein]', '[Einstein]'), ('(1915%)', '(1915b)'), ('(19270)', '(1927c)'),
    ('(19304)', '(1930a)'), ('(19334)', '(1933a)'), ('(19394)', '(1939a)'), ('¡nfra', 'infra'), ('1. 14', 'n. 14'), ('m. 14', 'n. 14'),
    
    ('135 y sigs.).! Retoma', '135 y sigs.).⟦1⟧ Retoma'), 
    ('Tótem y tabá', 'Tótem y tabú'), ('lá religión', 'la religión'), ('tastreada', 'rastreada'),
    # --- carta de Einstein
    ('vislumbrat', 'vislumbrar'), ('resul. ta', 'resulta'), ('gtupo', 'grupo'), ('económicas, Pienso', 'económicas. Pienso'),
    ('«masas ¡letradas»', '«masas iletradas»'), ('porque es: exposición', 'porque esa exposición'),
    ('Einstein.;', 'Einstein.)'), ('de julio de 1932 *', 'de julio de 1932⟦2⟧'),
    # --- carta de Freud
    ('atetré', 'aterré'), ('dela Liga', 'de la Liga'), ('según mi mejor saber -—o con- jeturar—', 'según mi mejor saber —o conjeturar—'),
    ('detecho', 'derecho'), ('[«Getwalt»)', '[«Gewalt»]'), ('otígenes', 'orígenes'), ('atmas', 'armas'), ('pot la vida', 'por la vida'),
    ('cual. quier', 'cualquier'), ('cfectivamente', 'efectivamente'), ('organizatsc', 'organizarse'), ('Órganos', 'órganos'),
    ('Peto semejante', 'Pero semejante'), ('[Rubezustand)', '[Ruhezustand]'), ('[Recbtsunrube)', '[Rechtsunruhe]'),
    ('cantinuos', 'continuos'), ('cortiente', 'corriente'), ('al. canzan', 'alcanzan'), ('al. teraciones', 'alteraciones'),
    ('sobte ', 'sobre '), ('otden', 'orden'), ('guetras', 'guerras'), ('requetido', 'requerido'), ('Gabe preguntar', 'Cabe preguntar'),
    ('etóticas', 'eróticas'), ('Gotinga;?', 'Gotinga;⟦4⟧'), ('(Bewegungsgriúnde)', '(Bewegungsgründe)'), ('Ratísima', 'Rarísima'),
    ('[reprásentiereny', '[repräsentieren]'), ('conciencia motal', 'conciencia moral'), ('toda una seríe', 'toda una serie'),
    ('Ácaso', 'Acaso'), ('desviatla', 'desviarla'), ('combatir la guerra, Si', 'combatir la guerra. Si'),
    ('contrario a la guerra, Tales', 'contrario a la guerra. Tales'), ('cumplirlo.*', 'cumplirlo.⟦5⟧'),
    ('[Staatsgerwalty', '[Staatsgewalt]'), ('entre ellos.*', 'entre ellos.⟦6⟧'), ('éxito rápido, No', 'éxito rápido. No'),
    ('intetesa', 'interesa'), ('los hombres, Sin embargo', 'los hombres. Sin embargo'), ('«civilización».)?', '«civilización».)⟦7⟧'),
    ('familiar. 6 Las', 'familiar.⟦8⟧ Las'), ('Á este', 'A este'), ('acaso ño sea', 'acaso no sea'), ('poner fín', 'poner fin'),
    ('el proceso cultural, y por eso', 'el proceso cultural⟦9⟧, y por eso'), ('horda* de', 'horda⟦3⟧ de'),
    ('la 35* de', 'la 35ª de'), ('Tótem y tabá', 'Tótem y tabú'), ('[Cf. mi «Nota introductoria», supra, pág. 182.1', '[Cf. mi «Nota introductoria», supra, pág. 182.]'),
    ('«Getwalt»', '«Gewalt»'), ('rmalestar', 'malestar'), ('psicológica. - La unión', 'psicológica. La unión'),
]
ERRATAS = [e for e in ERRATAS if e[0] != e[1]]


def paginas_pdf() -> list[list[str]]:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    if not CACHE.exists() or CACHE.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-layout', str(PDF), str(CACHE)], check=True)
    return [p.split('\n') for p in CACHE.read_text(encoding='utf-8').split('\f')][:-1]


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for mal, bien in ERRATAS:
        t = t.replace(mal, bien)
    t = t.replace('— —', '—')
    return fc.rayas(t)


def juntar(lineas: list[str]) -> str:
    t = lineas[0].strip()
    for l in lineas[1:]:
        t = fc.unir(t, l.strip())
    return t


INICIO_NOTA = re.compile(r'^\s{2,6}(\*|\d{1,2}|%)\s+\S')


def leer():
    paginas = paginas_pdf()
    bloques: list[dict] = []
    notas: list[tuple[int, str]] = []
    abierto = None
    for n, lineas in enumerate(paginas, 1):
        if n < 3:
            continue
        util = [l.rstrip() for l in lineas]
        while util and not util[-1].strip():
            util.pop()
        if util and re.fullmatch(r'\s*\d{3}\s*', util[-1]):
            util.pop()                                       # número de página de la edición impresa
        while util and not util[-1].strip():
            util.pop()
        # notas al pie: desde la primera línea «  1 […]» / «  * (…)» de las últimas 12
        cola = max(0, len(util) - 12)
        ini = next((i for i in range(cola, len(util)) if INICIO_NOTA.match(util[i])), None)
        pie: list[str] = []
        if ini is not None:
            pie, util = util[ini:], util[:ini]
        if pie and n != 3:
            actual: list[str] = []
            for l in pie:
                if INICIO_NOTA.match(l) and actual:
                    notas.append((len(notas) + 1, juntar(actual)))
                    actual = []
                actual.append(re.sub(r'^\s*(\*|\d{1,2}|%)\s+', '', l) if INICIO_NOTA.match(l) else l)
            notas.append((len(notas) + 1, juntar(actual)))
        cuerpo = [l for l in util if l.strip()]
        if n == 3:
            i0 = next(i for i, l in enumerate(cuerpo) if l.strip().startswith('Esta carta de Freud'))
            cuerpo = cuerpo[i0:]
            bloques.append({'tipo': 'h3', 'texto': 'Nota introductoria', 'pdf': 3})
            abierto = None
        if not cuerpo:
            continue
        minimo = min(len(l) - len(l.lstrip()) for l in cuerpo)
        primero = True
        for l in cuerpo:
            t = l.strip()
            rel = len(l) - len(l.lstrip()) - minimo
            if t.startswith('Caputh, cerca de Potsdam'):
                bloques.append({'tipo': 'h3', 'texto': 'Carta de Einstein', 'pdf': n})
            if t.startswith('Viena, setiembre'):
                bloques.append({'tipo': 'h3', 'texto': 'Respuesta de Freud', 'pdf': n})
            aparte = rel >= 8 or t.startswith(('Estimado profesor', 'Muy atentamente', 'Tames Strachey'))
            if aparte:
                if t != 'Tames Strachey':
                    bloques.append({'tipo': 'p', 'texto': t, 'pdf': n})
                abierto = None
                primero = False
                continue
            if t.startswith('- ') and primero:               # marca suelta del OCR al comienzo de la línea
                t = t[2:]
            nuevo = abierto is None or (rel >= 2 and not (primero and rel < 2))
            if primero and rel < 2 and abierto is not None:
                nuevo = False
            if nuevo:
                abierto = {'tipo': 'p', 'texto': t, 'pdf': n}
                bloques.append(abierto)
            else:
                abierto['texto'] = fc.unir(abierto['texto'], t)
            primero = False
    for b in bloques:
        if b['tipo'] == 'p':
            b['texto'] = limpiar(b['texto'])
    # El saludo «Estimado profesor Einstein:» queda tras la fecha: ya es un bloque aparte.
    notas = [(k, limpiar(t)) for k, t in notas]
    return bloques, notas


if __name__ == '__main__':
    fc.main(CFG, leer)
