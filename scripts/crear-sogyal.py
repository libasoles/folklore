#!/usr/bin/env python3
"""Crea la edición de lectura de «El libro tibetano de la vida y de la muerte» de Sogyal Rimpoché.

Edición de Círculo de Lectores (1994; trad. Jorge Luis Mustieles), a partir de la copia digital con texto OCR
(ABBYY FineReader) que está en ~/Documents/libros/Espiritualidad/Sogyal_Rimpoche_vidamuerte.pdf (474 páginas, una
columna). Necesita `pdftotext` (poppler) y sólo usa la biblioteca estándar.

    python3 scripts/crear-sogyal.py              # escribe textos/sogyal-vida-muerte/*.html y el catálogo
    python3 scripts/crear-sogyal.py --resumen    # capítulos, bloques y palabras
    python3 scripts/crear-sogyal.py --volcar 30  # bloques extraídos de una página
    python3 scripts/crear-sogyal.py --titulos    # títulos de sección detectados (para completar TITULOS)

Después, los audios de cada unidad:
    python3 scripts/crear-sogyal.py --ids
    uv run --no-project --with edge-tts scripts/generar-audios.py $(python3 scripts/crear-sogyal.py --ids)

Números de página: los del PDF (coinciden con los impresos hasta la p. 468; el PDF no trae las notas, la bibliografía
ni el índice alfabético —pp. 469-488 del impreso— y «Agradecimientos» sigue en la p. 469 del PDF, que corresponde a la
489 impresa). Las llamadas de nota (superíndices) se omiten: sus notas no están en el PDF.
Quedan fuera: carátula, créditos, dedicatoria, «Acerca del autor», índice impreso (lo reemplaza el índice lateral),
páginas de portadilla de cada parte y fotografías.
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

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = Path.home() / 'Documents' / 'libros' / 'Espiritualidad' / 'Sogyal_Rimpoche_vidamuerte.pdf'
NOMBRE_PDF = 'Sogyal_Rimpoche_vidamuerte.pdf'
PDF = RAIZ / 'libros originales' / NOMBRE_PDF
PDF_URL = '/libros%20originales/' + NOMBRE_PDF
LIBRO = 'sogyal-vida-muerte'
SALIDA = RAIZ / 'textos' / LIBRO
PLANTILLA = Path(__file__).resolve().parent / 'plantilla'
CACHE = RAIZ / '.revision' / 'sogyal'
TITULO_LIBRO = 'El libro tibetano de la vida y de la muerte'
AUTORIA = 'Sogyal Rimpoché'
EDICION = 'Traducción de Jorge Luis Mustieles · Círculo de Lectores, 1994'
SECCION = 'espiritualidad'

# (archivo, título, página inicial, página final, parte)
PARTES = {
    'I': 'Primera parte: La vida',
    'II': 'Segunda parte: La muerte',
    'III': 'Tercera parte: Muerte y renacimiento',
    'IV': 'Cuarta parte: Conclusión',
    'A': 'Apéndices',
}
CAPITULOS = [
    ('prologo', 'Prólogo de Su Santidad el Dalai Lama', 11, 14, None),
    ('prefacio', 'Prefacio', 15, 18, None),
    ('capitulo-1', '1. En el espejo de la muerte', 21, 34, 'I'),
    ('capitulo-2', '2. La impermanencia', 35, 50, 'I'),
    ('capitulo-3', '3. Reflexión y cambio', 51, 66, 'I'),
    ('capitulo-4', '4. La naturaleza de la mente', 67, 84, 'I'),
    ('capitulo-5', '5. Llevar la mente a casa', 85, 114, 'I'),
    ('capitulo-6', '6. Evolución, karma y renacimiento', 115, 138, 'I'),
    ('capitulo-7', '7. Los bardos y las otras realidades', 139, 148, 'I'),
    ('capitulo-8', '8. Esta vida: el bardo natural', 149, 166, 'I'),
    ('capitulo-9', '9. La senda espiritual', 167, 192, 'I'),
    ('capitulo-10', '10. La esencia íntima', 193, 214, 'I'),
    ('capitulo-11', '11. Consejo de corazón sobre la asistencia a los moribundos', 217, 232, 'II'),
    ('capitulo-12', '12. Compasión: la joya que concede los deseos', 233, 256, 'II'),
    ('capitulo-13', '13. Ayuda espiritual para los moribundos', 257, 272, 'II'),
    ('capitulo-14', '14. Prácticas para morir', 273, 296, 'II'),
    ('capitulo-15', '15. El proceso de morir', 297, 312, 'II'),
    ('capitulo-16', '16. La base', 315, 330, 'III'),
    ('capitulo-17', '17. El resplandor intrínseco', 331, 344, 'III'),
    ('capitulo-18', '18. El bardo del devenir', 345, 358, 'III'),
    ('capitulo-19', '19. Ayudar después de la muerte', 359, 380, 'III'),
    ('capitulo-20', '20. La experiencia de casi muerte: ¿una escalera hacia el cielo?', 381, 402, 'III'),
    ('capitulo-21', '21. El proceso universal', 405, 424, 'IV'),
    ('capitulo-22', '22. Servidores de la paz', 425, 436, 'IV'),
    ('apendice-1', 'Apéndice 1: Mis maestros', 437, 440, 'A'),
    ('apendice-2', 'Apéndice 2: Preguntas acerca de la muerte', 441, 450, 'A'),
    ('apendice-3', 'Apéndice 3: Dos historias', 451, 460, 'A'),
    ('apendice-4', 'Apéndice 4: Dos mantras', 461, 468, 'A'),
    ('agradecimientos', 'Agradecimientos', 469, 474, None),
]
# Páginas que no son de lectura (portadillas de parte, en blanco, o cabeceras de título ya cubiertas por el <h2>).
SIN_CUERPO = {14, 19, 20, 215, 216, 313, 314, 403, 404}

# Títulos de sección impresos en mayúsculas (OCR sin tildes y con erratas) → título de lectura.
TITULOS: dict[str, str] = {
    'DOROTHY': 'Dorothy', 'RICK.': 'Rick', 'OM AH HUM': 'Om Ah Hum', 'S1DDHI HUM': 'Siddhi Hum',
    'LA MUERTE EN EL MUNDO MODERNO': 'La muerte en el mundo moderno',
    'EL VIAJE POR LA VIDA Y LA MUERTE': 'El viaje por la vida y la muerte',
    'EL GRAN ENGAÑO': 'El gran engaño',
    'LA PEREZA ACTIVA': 'La pereza activa',
    'AFRONTAR LA MUERTE': 'Afrontar la muerte',
    'TOMARSE LA VIDA EN SERIO': 'Tomarse la vida en serio',
    'NUBES DE OTOÑO': 'Nubes de otoño',
    'ACEPTACIÓN DE LA MUERTE': 'Aceptación de la muerte',
    'UN CAMBIO EN LO MÁS HONDO DEL CORAZÓN': 'Un cambio en lo más hondo del corazón',
    'EL LATIDO DE LA MUERTE': 'El latido de la muerte',
    'TRABAJAR CON LOS CAMBIOS': 'Trabajar con los cambios',
    'EL ESPÍRITU DEL GUERRERO': 'El espíritu del guerrero',
    'EL MENSAJE DE LA IMPERMANENCIA: LA ESPERANZA QUE HAY EN LA MUERTE': 'El mensaje de la impermanencia: la esperanza que hay en la muerte',
    'LO INMUTABLE': 'Lo inmutable',
    'LA MENTE Y LA NATURALEZA DE LA MENTE': 'La mente y la naturaleza de la mente',
    'EL CIELO Y LAS NUBES': 'El cielo y las nubes',
    'LOS CUATRO DEFECTOS': 'Los cuatro defectos',
    'MIRAR HACIA DENTRO': 'Mirar hacia dentro',
    'LA PROMESA DE LA ILUMINACIÓN': 'La promesa de la Iluminación',
    'ENTRENAMIENTO DE LA MENTE': 'Entrenamiento de la mente',
    'EL CORAZÓN DE LA MEDITACIÓN': 'El corazón de la meditación',
    'LA PRACTICA DE LA PRESENCIA MENTAL': 'La práctica de la presencia mental',
    'LA GRAN PAZ NATURAL': 'La gran paz natural',
    'MÉTODOS DE MEDITACIÓN': 'Métodos de meditación',
    'LA POSTURA': 'La postura',
    'TRES MÉTODOS DE MEDITACIÓN': 'Tres métodos de meditación',
    'LA MENTE EN MEDITACIÓN': 'La mente en meditación',
    'UN EQUILIBRIO DELICADO': 'Un equilibrio delicado',
    'PENSAMIENTOS Y EMOCIONES: LAS OLAS DEL OCÉANO': 'Pensamientos y emociones: las olas del océano',
    'LAS EXPERIENCIAS': 'Las experiencias',
    'HAGA PAUSAS': 'Haga pausas',
    'INTEGRACIÓN: MEDITACIÓN EN ACCIÓN': 'Integración: meditación en acción',
    'IA INSPIRACIÓN': 'La inspiración',
    'ALGUNAS «PRUEBAS» INTERESANTES DE LA REENCARNACIÓN': 'Algunas «pruebas» interesantes de la reencarnación',
    'LA CONTINUIDAD DE LA MENTE': 'La continuidad de la mente',
    'EL KARMA': 'El karma',
    'EL BUEN CORAZÓN': 'El buen corazón',
    'LA CREATIVIDAD': 'La creatividad',
    'LA RESPONSABILIDAD': 'La responsabilidad',
    'LAS REENCARNACIONES EN TIBET': 'Las reencarnaciones en Tíbet',
    'LOS BARDOS': 'Los bardos',
    'INCERTIDUMBRE Y OPORTUNIDAD': 'Incertidumbre y oportunidad',
    'I AS OTRAS REALIDADES': 'Las otras realidades',
    'LA VIDA Y LA MUERTE EN LA PALMA DE LA MANO': 'La vida y la muerte en la palma de la mano',
    'VISION KARMICA': 'Vision kármica',
    'LOS SEIS REINOS': 'Los seis reinos',
    'LAS PUERTAS DE LA PERCEPCIÓN': 'Las puertas de la percepción',
    'LA SABIDURÍA DE LA AUSENCIA DE EGO': 'La sabiduría de la ausencia de ego',
    'EL EGO EN EL CAMINO ESPIRITUAL': 'El ego en el camino espiritual',
    'EL GUIA SABIO': 'El guía sabio',
    'LAS TRES HERRAMIENTAS DE SABIDURÍA': 'Las tres herramientas de sabiduría',
    'DUDAS EN EL CAMINO': 'Dudas en el camino',
    'ENCONTRAR EL CAMINO': 'Encontrar el camino',
    'COMO SEGUIR EL CAMINO': 'Como seguir el camino',
    'EL MAESTRO': 'El maestro',
    'IA ALQUIMIA DE LA DEVOCIÓN': 'La alquimia de la devoción',
    'LA CORRIENTE DE BENDICIONES': 'La corriente de bendiciones',
    'YOGA GURÚ: FUNDIRSE CON LA MENTE DE SABIDURÍA DEL MAESTRO': 'Yoga gurú: fundirse con la mente de sabiduría del maestro',
    'LA VISION': 'La visión',
    'LA MEDITACIÓN': 'La meditación',
    'LA ACCIÓN': 'La acción',
    'EL CUERPO DE ARCO IRIS': 'El cuerpo de arco iris',
    'MANIFESTAR AMOR INCONDICIONAL': 'Manifestar amor incondicional',
    'DECIR LA VERDAD': 'Decir la verdad',
    'EL MIEDO A MORIR': 'El miedo a morir',
    'LOS ASUNTOS POR RESOLVER': 'Los asuntos por resolver',
    'LA DESPEDIDA': 'La despedida',
    'POR UNA MUERTE EN PAZ': 'Por una muerte en paz',
    'LA LÓGICA DE LA COMPASIÓN': 'La lógica de la compasión',
    'LA HISTORIA DE TONGLEN Y EL PODER DE LA COMPASIÓN': 'La historia de Tonglen y el poder de la compasión',
    'COMO DESPERTAR EL AMOR Y LA COMPASIÓN': 'Como despertar el amor y la compasión',
    'LAS ETAPAS DE TONGLEN': 'Las etapas de Tonglen',
    'LA PRACTICA PRELIMINAR DE TONGLEN': 'La práctica preliminar de Tonglen',
    'I.A PRACTICA PRINCIPAL DE TONGLEN': 'La práctica principal de Tonglen',
    'TONGLEN PARA UNA PERSONA MORIBUNDA': 'Tonglen para una persona moribunda',
    'EL SECRETO SAGRADO': 'El secreto sagrado',
    'JUNTO A LA CABECERA DEL MORIBUNDO': 'Junto a la cabecera del moribundo',
    'DAR ESPERANZA Y ENCONTRAR PERDÓN': 'Dar esperanza y encontrar perdón',
    'ENCONTRAR UNA PRACTICA ESPIRITUAL': 'Encontrar una práctica espiritual',
    'IA PRACTICA ESENCIAL DE PHOWA': 'La práctica esencial de Phowa',
    'UTILIZAR LA PRACTICA ESENCIAL DE PHOWA PARA AYUDAR A LOS MORIBUNDOS': 'Utilizar la práctica esencial de Phowa para ayudar a los moribundos',
    'DEDICAR NUESTRA MUERTE': 'Dedicar nuestra muerte',
    'EL MOMENTO DE LA MUERTE': 'El momento de la muerte',
    'LIBERACIÓN DEL APEGO': 'Liberación del apego',
    'ENTRAR EN LA CONCIENCIA CIARA': 'Entrar en la conciencia clara',
    'LAS INSTRUCCIONES PARA MORIR': 'Las instrucciones para morir',
    'LAS PRACTICAS PARA MORIR': 'Las prácticas para morir',
    'PHOWA: LA TRANSFERENCIA DE LA CONCIENCIA': 'Phowa: la transferencia de la conciencia',
    'LA GRACIA DE LA ORACIÓN EN EL MOMENTO DE LA MUERTE': 'La gracia de la oración en el momento de la muerte',
    'LA ATMOSFERA PARA MORIR': 'La atmósfera para morir',
    'DEJAR EL CUERPO': 'Dejar el cuerpo',
    'EL AGOTAMIENTO DEL TIEMPO DE VIDA': 'El agotamiento del tiempo de vida',
    'IA MUERTE PREMATURA': 'La muerte prematura',
    'EL BARDO «DOLOROSO» DEL MORIR': 'El bardo «doloroso» del morir',
    'EL PROCESO DE MORIR': 'El proceso de morir',
    'LA POSTURA PARA MORIR': 'La postura para morir',
    'LA DISOLUCIÓN EXTERNA: LOS SENTIDOS Y LOS ELEMENTOS': 'La disolución externa: los sentidos y los elementos',
    'LA DISOLUCIÓN INTERNA': 'La disolución interna',
    'LA MUERTE DE «LOS VENENOS»»': 'La muerte de «los venenos»',
    'LA BASE DE LA MENTE ORDINARIA': 'La base de la mente ordinaria',
    'EL ENCUENTRO DE MADRE E HIJA': 'El encuentro de madre e hija',
    'LA DURACIÓN DE LA LUMINOSIDAD BASE': 'La duración de la luminosidad base',
    'LA MUERTE DE UN MAESTRO': 'La muerte de un maestro',
    'LAS CUATRO FASES DE DHARMATA': 'Las cuatro fases de dharmata',
    'LA COMPRENSIÓN DE DHARMATA': 'La comprensión de dharmata',
    'EL RECONOCIMIENTO': 'El reconocimiento',
    'EL CUERPO MENTAL': 'El cuerpo mental',
    'LAS EXPERIENCIAS DEL BARDO': 'Las experiencias del bardo',
    'LA DURACIÓN DEL BARDO DEL DEVENIR': 'La duración del bardo del devenir',
    'EL JUICIO': 'El juicio',
    'EL PODER DE LA MENTE': 'El poder de la mente',
    'EL RENACIMIENTO': 'El renacimiento',
    'CUANDO PODEMOS AYUDAR': 'Cuando podemos ayudar',
    'COMO PODEMOS AYUDAR': 'Como podemos ayudar',
    'I.A CLARIVIDENCIA DEL MUERTO': 'La clarividencia del muerto',
    'LAS PRACTICAS PARA LOS MUERTOS EN EL BUDISMO TIBETANO': 'Las prácticas para los muertos en el budismo tibetano',
    'LA AYUDA A LOS SOBREVIVIENTES': 'La ayuda a los sobrevivientes',
    'UNA PRACTICA DE CORAZÓN': 'Una práctica de corazón',
    'MANTENER ABIERTO EL CORAZÓN': 'Mantener abierto el corazón',
    'DAR FIN A LA AFLICCIÓN Y APRENDER DE ELLA': 'Dar fin a la aflicción y aprender de ella',
    'LA OSCURIDAD Y EL TÚNEL': 'La oscuridad y el túnel',
    'LA LUZ': 'La luz',
    'SEMEJANZAS CON EL BARDO DEL DEVENIR': 'Semejanzas con el bardo del devenir',
    'EL DÉLOK: LA EXPERIENCIA DE CASI MUERTE EN TIBET': 'El délok: la experiencia de casi muerte en Tíbet',
    'EL MENSAJE DE LA EXPERIENCIA DE CASI MUERTE': 'El mensaje de la experiencia de casi muerte',
    'EL SENTIDO DE LA EXPERIENCIA DE CASI MUERTE': 'El sentido de la experiencia de casi muerte',
    'LA REVELACIÓN DE LOS BARDOS': 'La revelación de los bardos',
    'EL PROCESO DURANTE EL SUEÑO': 'El proceso durante el sueño',
    'EL PROCESO EN LOS PENSAMIENTOS Y EMOCIONES': 'El proceso en los pensamientos y emociones',
    'EL PROCESO EN LA VIDA COTIDIANA': 'El proceso en la vida cotidiana',
    'LA ENERGÍA DEL GOZO': 'La energía del gozo',
    'VISION DE LA TOTALIDAD EN DESPLIEGUE': 'Vision de la totalidad en despliegue',
    'SEGUIR CON VIDA': 'Seguir con vida',
    'DEJAR QUE SE PRODUZCA LA MUERTE': 'Dejar que se produzca la muerte',
    'LA DECISIÓN DE MORIR': 'La decisión de morir',
    'ALGUNAS OTRAS PREGUNTAS': 'Algunas otras preguntas',
    'EL MANTRA VAJRA GURÚ': 'El mantra Vajra Gurú',
    'VAJRA GURÚ PADMA': 'Vajra Gurú Padma',
    'EL MANTRA DE LA COMPASIÓN': 'El mantra de la compasión',
}
# Líneas en mayúsculas que no son títulos (mantras, nombres propios en solitario…): se tratan como texto.
NO_TITULO: set[str] = set()

# Erratas del OCR (reconocidas leyendo el PDF): (patrón, reemplazo). Los patrones de una palabra se anclan a límites de palabra.
CORRECCIONES = [
    ('procece', 'procede'), ('aqueUo', 'aquello'), ('muñéndose', 'muriéndose'), ('muñéndote', 'muriéndote'),
    ('muñéndome', 'muriéndome'), ('desarollado', 'desarrollado'), ('helécho', 'helecho'), ('exactamento', 'exactamente'),
    ('umversalmente', 'universalmente'), ('preuntó', 'preguntó'), ('étre', 'être'), ('anteñores', 'anteriores'),
    ('vanaseis', 'veintiséis'), ('sene de renacimientos', 'serie de renacimientos'), ('corrresponden', 'corresponden'),
    ('con/u- [sión', 'confusión'), ('mundañas', 'mundanas'), ('picaro', 'pícaro'), ('Confio', 'Confío'),
    ('confio', 'confío'), ('contemplaciociones', 'contemplaciones'), ('podria', 'podría'), ('Podria', 'Podría'),
    ('diferene', 'diferente'), ('todos ios maestros', 'todos los maestros'), ('sufrimiendo', 'sufrimiento'),
    ('corazóa Por', 'corazón. Por'), ('bienester', 'bienestar'), ('núestra', 'nuestra'), ('en íu cuerpo', 'en su cuerpo'),
    ('úbetano', 'tibetano'), ('ubetano', 'tibetano'), ('díficil', 'difícil'), ('hoyh>', 'hoy?»'), ('deterioron', 'deterioraron'),
    ('e]emplo', 'ejemplo'), ('signficado', 'significado'), ('tibe taño', 'tibetano'), ('Manten la', 'Mantén la'),
    ('manten la', 'mantén la'), ('na turaleza', 'naturaleza'), ('mucre', 'muere'), ('neu tral', 'neutral'),
    ('sufrimicntos', 'sufrimientos'), ('arnba', 'arriba'), ('lancé un alando', 'lancé un alarido'), ('fisico', 'físico'),
    ('enseñanzan', 'enseñanzas'), ('siglo xvn', 'siglo XVII'), ('entralazadas', 'entrelazadas'), ('contituyen', 'constituyen'),
    ('somasigmficación', 'somasignificación'), ('la firmación espiritual', 'la afirmación espiritual'),
    ('prolifico', 'prolífico'), ('déterioro', 'deterioro'), ('actos mentónos', 'actos meritorios'),
    ('purifica ción', 'purificación'), ('M.uitra', 'mantra'), ('ridicula', 'ridícula'), ('ridiculas', 'ridículas'),
    ('Learning jrom Chüdren\'s Ncar-Death', "Learning from Children's Near-Death"), ('Ineluso', 'Incluso'),
    ('Onginación ínter dependiente', 'Originación interdependiente'), ('Asi pues', 'Así pues'),
    ('Rimpooché,,,', 'Rimpoché...'), ('Khyentsc', 'Khyentse'), ('Dzgochen', 'Dzogchen'), ('Dzogchcn', 'Dzogchen'),
    ('Dzogehen', 'Dzogchen'), ('monasterio de Dzongchen', 'monasterio de Dzogchen'), ('Kliandro', 'Khandro'),
    ('Bodicbita', 'Bodichita'), ('Chokdcn', 'Chokden'), ('conciencia ccn el', 'conciencia con el'), ('sin ia menor', 'sin la menor'),
    ('Dugo Khyentse', 'Dilgo Khyentse'), ('Vajra Gura,', 'Vajra Gurú,'), ('Chokyi Eodró', 'Chokyi Lodró'),
    ('Didjom', 'Dudjom'), ('Maudgalyalyana', 'Maudgalyayana'), ('Rim- < poché', 'Rimpoché'), ('dakinv"', 'dakini»'),
    ('espiritualidad^ La', 'espiritualidad. La'), ('¥M lugar', 'En lugar'), ('del solTodo', 'del sol. Todo'),
    ('decírRecuerdo', 'decírselo... Recuerdo'), ('F.l Libro tibetano', 'El Libro tibetano'), ('Los distintos remos', 'Los distintos reinos'),
    ('Luminosidad- el', 'Luminosidad: el'),
]

MARGEN_SANGRIA = 10      # un renglón sangrado empieza a más de 10 pt del margen izquierdo de su página
FIRMA_DESDE = 60         # un renglón en mayúsculas a más de 60 pt del margen es la firma de una cita
ALTURA_RUIDO = 6.0       # renglones más bajos son ruido del OCR sobre fotografías
ALTURA_LLAMADA = 6.6     # palabras más bajas dentro de un renglón normal son llamadas de nota


# ───────────────────────────── lectura del PDF ─────────────────────────────

def bbox() -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / 'bbox.html'
    if not cache.exists() or cache.stat().st_mtime < PDF.stat().st_mtime:
        subprocess.run(['pdftotext', '-bbox-layout', str(PDF), str(cache)], check=True)
    return cache.read_text(encoding='utf-8')


def renglones_por_pagina() -> dict[int, list[dict]]:
    """Renglones de cada página sin cabecera/folio (y < 32), ruido de OCR sobre fotos ni llamadas de nota."""
    out = {}
    pal = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
    lin = re.compile(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', re.S)
    for n, pg in enumerate(re.split(r'<page ', bbox())[1:], 1):
        crudos = []
        for x0, y0, x1, y1, cuerpo in lin.findall(pg):
            if float(y0) < 32:
                continue
            ws = [(float(d) - float(b), html.unescape(w)) for a, b, c, d, w in pal.findall(cuerpo)]
            if ws:
                crudos.append({'x0': float(x0), 'x1': float(x1), 'y0': float(y0), 'ws': ws})
        crudos.sort(key=lambda r: (r['y0'], r['x0']))
        # Un renglón que el PDF parte en dos (misma línea base) se vuelve a unir.
        unidos: list[dict] = []
        for r in crudos:
            if unidos and abs(r['y0'] - unidos[-1]['y0']) < 3.5 and r['x0'] >= unidos[-1]['x0']:
                unidos[-1]['ws'] += r['ws']
                unidos[-1]['x1'] = max(unidos[-1]['x1'], r['x1'])
            else:
                unidos.append(r)
        rs = []
        for r in unidos:
            ws = r['ws']
            alto = max(h for h, _ in ws)
            if alto < ALTURA_RUIDO:
                continue
            if alto >= 8:        # llamadas de nota: dígitos (o su ruido) en cuerpo menor dentro del renglón
                ws = [(h, w) for h, w in ws if h >= ALTURA_LLAMADA]
            ws = [(h, w) for h, w in ws if not re.fullmatch(r"['’*]{1,3}", w)]
            texto = ' '.join(w for _, w in ws)
            util = len(re.findall(r'[\wÁÉÍÓÚÑÜáéíóúñü]', texto))
            if not ws or util < 2 or (len(texto) >= 6 and util / len(texto) < 0.6):
                continue         # ruido del OCR sobre fotografías
            rs.append({'x0': r['x0'], 'x1': r['x1'], 'y0': r['y0'], 'h': alto, 't': texto})
        out[n] = rs
    return out


VOCAB: collections.Counter = collections.Counter()
COMPUESTOS: set[str] = set()
LETRA = r'[\wÁÉÍÓÚÑÜáéíóúñü]'


def unir(a: str, b: str) -> str:
    """Une dos renglones. Un guion final se suprime salvo que el compuesto con guion exista en el libro."""
    a = a.rstrip()
    m = re.search(rf'({LETRA}+)-$', a)
    if m and b[:1].isalpha():
        sig = re.match(rf'{LETRA}+', b).group(0)
        comp = f'{m.group(1)}-{sig}'.lower()
        if comp in COMPUESTOS and VOCAB[(m.group(1) + sig).lower()] == 0:
            return a + b
        return a[:-1] + b
    return f'{a} {b}'


def limpiar(t: str) -> str:
    t = re.sub(r'\s+', ' ', t).strip()
    for malo, bueno in CORRECCIONES:
        t = re.sub(rf'(?<![\wáéíóúñ]){re.escape(malo)}(?![\wáéíóúñ])', bueno, t) if malo.isalpha() else t.replace(malo, bueno)
    t = re.sub(r'\bl\)', '1)', t)                   # «l)» por «1)» en enumeraciones
    t = re.sub(r"(?<=[\wáéíóúñ.»”)\]])\s+'+(?=\s|$)", '', t)   # comillas sueltas que dejó una llamada de nota
    t = re.sub(r"(?<=[\wáéíóúñ.?!…»”])\s*['’*]+$", '', t)          # restos de llamadas de nota al final del párrafo
    t = re.sub(r'\s+([,.;:!?»”)\]])', r'\1', t)
    t = re.sub(r'([¿¡«“(\[])\s+', r'\1', t)
    return t.strip()


def sin_tildes(t: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', t) if unicodedata.category(c) != 'Mn')


def es_mayuscula(t: str) -> bool:
    letras = re.sub(r'[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]', '', t)
    return len(letras) >= 4 and letras.isupper()


def clave_titulo(t: str) -> str:
    return re.sub(r'\s+', ' ', t).strip()


def bloques_del_libro():
    rs = renglones_por_pagina()
    primera, ultima = CAPITULOS[0][2], CAPITULOS[-1][3]
    for n in range(primera, ultima + 1):
        for r in rs[n]:
            t = r['t']
            for w in re.findall(rf'{LETRA}+(?:-{LETRA}+)*', t.rstrip('-')):
                if '-' in w:
                    COMPUESTOS.update('-'.join(p) for p in zip(w.lower().split('-'), w.lower().split('-')[1:]))
                VOCAB[w.lower()] += 1
    bloques: list[dict] = []
    abierto = None            # párrafo en curso
    ult = None                # último renglón de cuerpo (con su página, para el margen y borde derecho)
    for n in range(primera, ultima + 1):
        cuerpo = rs[n]
        # Título de apertura (CAPÍTULO …, nombre del capítulo, apéndice): renglones altos de las primeras páginas.
        if any(c[2] == n for c in CAPITULOS):
            cuerpo = [r for r in cuerpo if not (r['h'] >= 10.5 and r['y0'] < 190)]
        if n in SIN_CUERPO or not cuerpo:
            continue
        # Borde izquierdo de la página: el más frecuente (en cubetas de 3 pt). Se mueve con citas y deriva del escaneo.
        cubetas = collections.Counter(round(r['x0'] / 3) for r in cuerpo)
        borde = statistics.mean(r['x0'] for r in cuerpo if round(r['x0'] / 3) == cubetas.most_common(1)[0][0])
        derecha = sorted(r['x1'] for r in cuerpo)[max(0, len(cuerpo) - 3)]   # borde derecho: 3.er renglón más ancho
        pasos = [b['y0'] - a['y0'] for a, b in zip(cuerpo, cuerpo[1:]) if 0 < b['y0'] - a['y0'] < 30]
        paso = statistics.median(pasos) if pasos else 12.5
        prev = ult if ult and ult['pag'] != n else None
        titulo_pend = None
        salto_previo = False
        for r in cuerpo:
            t = r['t']
            gap = r['y0'] - prev['y0'] if prev and prev['pag'] == n else 99
            r.update(pag=n, derecha=derecha)
            d = r['x0'] - borde
            clave_c = clave_titulo(t)
            es_t = es_mayuscula(t) and clave_c not in NO_TITULO
            if es_t and d > FIRMA_DESDE:                                  # firma de una cita
                bloques.append({'tipo': 'p', 'texto': t, 'pag': n, 'firma': True})
                abierto = None
                prev = ult = r
                titulo_pend = None
                salto_previo = False
                continue
            if es_t and (titulo_pend is not None or gap > 18):
                if titulo_pend is not None and gap < 18:
                    titulo_pend['texto'] += ' ' + t
                else:
                    titulo_pend = {'tipo': 'h3', 'texto': t, 'pag': n}
                    bloques.append(titulo_pend)
                abierto = None
                prev = ult = r
                salto_previo = False
                borde = r['x0'] if d < MARGEN_SANGRIA else borde
                continue
            titulo_pend = None
            if (re.match(r'\d{1,2}\.\s+\S', t) and not re.search(r'[.?!:;,»”)\]]\s*$', t)
                    and r['x1'] < derecha - 25 and d < 40):
                # Subtítulo numérico corto («1. La invocación»): título menor, fuera del índice lateral.
                bloques.append({'tipo': 'h3', 'texto': t, 'pag': n, 'menor': True})
                abierto = None
                prev = ult = r
                salto_previo = False
                continue
            nuevo = abierto is None
            if d > MARGEN_SANGRIA:
                if salto_previo and prev is not None and abs(r['x0'] - prev['x0']) < 6:
                    borde = r['x0']          # varios renglones seguidos con la misma sangría: bloque citado
                    salto_previo = False
                elif abierto is None or re.search(r'[.?!»”:;)\]…]\s*$', abierto['texto']):
                    nuevo = True             # sangría de primer renglón (o inicio de un bloque citado)
                    salto_previo = True
                else:
                    salto_previo = False     # renglón final de una cita, sangrado a otro nivel: sigue el párrafo
            else:
                borde = r['x0']
                salto_previo = False
                if not nuevo and prev is not None and abierto is not None:
                    termina = re.search(r'[.?!»”:)\]…]\s*$', abierto['texto'])
                    if termina and prev['x1'] < prev['derecha'] - 25:
                        nuevo = True         # renglón corto que cierra frase
            if (not nuevo and abierto is not None and prev is not None and prev['pag'] == n
                    and gap > paso * 1.45):
                nuevo = True                 # hueco vertical: párrafo nuevo (así separan las citas sus párrafos)
            if t.startswith(('•', '¥ ')):    # viñeta: abre párrafo si el renglón anterior cerró; si no, es ruido del OCR
                if (abierto is None or prev is None or prev['x1'] < prev['derecha'] - 25
                        or re.search(r'[.?!»”:;)\]…]\s*$', abierto['texto'])):
                    nuevo = True
                    r['t'] = t = '• ' + t.lstrip('•¥ ').strip()
                else:
                    r['t'] = t = t.lstrip('•¥ ').strip()
            if nuevo:
                abierto = {'tipo': 'p', 'texto': t, 'pag': n}
                bloques.append(abierto)
            else:
                abierto['texto'] = unir(abierto['texto'], t)
            prev = ult = r
    for b in bloques:
        b['texto'] = limpiar(b['texto'])
        if b.get('firma'):
            b['texto'] = re.sub(r"['’]+$", '', b['texto'])
        if b['tipo'] == 'h3':
            clave = clave_titulo(b['texto'])
            if b.get('menor'):
                b['titulo'] = b['texto']
            elif clave not in TITULOS:
                b['sin_mapa'] = True
            else:
                b['titulo'] = TITULOS[clave]
    return bloques


# ───────────────────────────── HTML ─────────────────────────────

def esc(t: str) -> str:
    return html.escape(t, quote=False)


def slug_titulo(t: str) -> str:
    s = sin_tildes(t.lower())
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def mapa_de_paginas() -> dict[str, str]:
    out = {}
    for i, c in enumerate(CAPITULOS):
        fin = CAPITULOS[i + 1][2] - 1 if i + 1 < len(CAPITULOS) else c[3]
        for n in range(c[2], fin + 1):
            out[str(n)] = f'{c[0]}.html'
    return out


def indice_lateral(actual: str, bloques: list[dict]) -> str:
    items = []
    parte = None
    for c in CAPITULOS:
        if c[4] != parte and c[4]:
            parte = c[4]
            items.append(f'<li><span class="toc-group">{esc(PARTES[parte])}</span></li>')
        elif c[4] is None:
            parte = None
        marca = ' aria-current="page"' if c[0] == actual else ''
        subs = [b for b in bloques if b['tipo'] == 'h3' and c[2] <= b['pag'] <= c[3]]
        vistos: collections.Counter = collections.Counter()
        lis = ''
        for b in subs:
            s = slug_titulo(b['titulo'])
            vistos[s] += 1
            if vistos[s] > 1:
                s = f'{s}-{vistos[s]}'
            if b.get('menor'):
                continue
            lis += f'<li><a href="{c[0]}.html#{s}">{esc(b["titulo"])} <small>{b["pag"]}</small></a></li>'
        items.append(f'<li><a class="toc-heading" href="{c[0]}.html#p{c[2]}"{marca}>{esc(c[1])} <small>{c[2]}</small></a>'
                     + (f'<ul>{lis}</ul>' if lis else '') + '</li>')
    return f'<ul class="toc">{"".join(items)}</ul>'


def construir(i: int, bloques: list[dict]) -> str:
    slug, titulo, p0, p1, parte = CAPITULOS[i]
    doc_id = f'{LIBRO}-{slug}'
    mios = [b for b in bloques if p0 <= b['pag'] <= p1]
    palabras = sum(len((b.get('titulo') or b['texto']).split()) for b in mios)
    por_pagina: dict[int, list[str]] = {n: [] for n in range(p0, p1 + 1)}
    vistos: collections.Counter = collections.Counter()
    for b in mios:
        if b['tipo'] == 'h3':
            s = slug_titulo(b['titulo'])
            vistos[s] += 1
            if vistos[s] > 1:
                s = f'{s}-{vistos[s]}'
            por_pagina[b['pag']].append(f'<h3 id="{s}">{esc(b["titulo"])}</h3>')
        else:
            clase = ' class="firma"' if b.get('firma') else ''
            por_pagina[b['pag']].append(f'<p{clase}>{esc(b["texto"])}</p>')
    secciones = []
    for n, partes in por_pagina.items():
        if not partes and n != p0:
            continue
        cabeza = f'<h2>{esc(titulo)}</h2>' if n == p0 else ''
        secciones.append(
            f'<section class="page" id="p{n}" data-page="{n}"><div class="page-label">Página {n} · '
            f'<a href="{PDF_URL}#page={n}">Ver página original</a></div>{cabeza}{"".join(partes)}</section>')
    anterior = CAPITULOS[i - 1] if i else None
    siguiente = CAPITULOS[i + 1] if i + 1 < len(CAPITULOS) else None
    enlaces = ''
    if anterior:
        enlaces += f'<a rel="prev" href="{anterior[0]}.html"><span>← Anterior</span>{esc(anterior[1])}</a>'
    if siguiente:
        enlaces += f'<a rel="next" href="{siguiente[0]}.html"><span>Siguiente →</span>{esc(siguiente[1])}</a>'
    nota = ('Sogyal Rimpoché, «El libro tibetano de la vida y de la muerte» (1992), edición de Patrick Gaffney y '
            'Andrew Harvey, traducción de Jorge Luis Mustieles, Círculo de Lectores, 1994. Texto del reconocimiento '
            'automático (OCR) de una copia digital, sin cotejar con el impreso: puede tener erratas. Los números de '
            'página son los del PDF. Esa copia no incluye las notas, la bibliografía ni el índice alfabético, así que '
            'se omiten también las llamadas de nota.')
    mapa = json.dumps(mapa_de_paginas(), separators=(',', ':'))
    css = (PLANTILLA / 'capitulos.css').read_text(encoding='utf-8') + (
        '\n.toc [aria-current=page]{color:var(--ink);font-weight:650}#reading p.firma{text-align:right;'
        'font-style:italic}#reading h3{scroll-margin-top:105px}')
    js = (PLANTILLA / 'capitulo-lectura.js').read_text(encoding='utf-8').replace('@PREFS@', f'{LIBRO}-prefs') \
        .replace('@ID@', doc_id).replace('@MAPA@', mapa)
    ultimo = (PLANTILLA / 'capitulo-ultimo.js').read_text(encoding='utf-8').replace('@ULTIMO@', f'{LIBRO}-ultimo-capitulo') \
        .replace('@MAPA@', mapa)
    primera, ultima = CAPITULOS[0][2], CAPITULOS[-1][3]
    contexto = f'{TITULO_LIBRO} · {AUTORIA}' + (f' · {PARTES[parte].split(":")[0]}' if parte and parte != 'A' else '')
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{esc(titulo)} · {TITULO_LIBRO}</title>
<style>
{css}
</style><link rel="stylesheet" href="../../lector.css?v=3"><link rel="manifest" href="../../manifest.webmanifest"><meta name="theme-color" content="#254f3b"><link rel="icon" href="../../icon-192.png"><link rel="apple-touch-icon" href="../../icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"></head><body data-audio-prefix="../../audio/" id="top" data-document-id="{doc_id}"><header data-reader-header></header><aside aria-label="Índice del libro"><h2>ÍNDICE DEL LIBRO</h2><nav aria-label="Contenido del libro">{indice_lateral(slug, bloques)}</nav><form class="jumper" id="jump"><input type="number" id="pageNumber" min="{primera}" max="{ultima}" placeholder="{p0}" aria-label="Número de página"><button>Ir a página</button></form><div class="sidebar-foot">{TITULO_LIBRO} · {AUTORIA}<br>Tu avance se guarda en este navegador.</div></aside><main><div class="book"><section class="cover"><div class="eyebrow">{esc(contexto)}</div><h1>{esc(titulo)}</h1><p class="author">{AUTORIA} · {esc(EDICION)}</p><div class="meta"><span>PÁGINAS {p0}–{p1}</span><span>{palabras:,} PALABRAS</span></div><div class="cover-bottom"><a class="start" href="#p{p0}">Empezar a leer ↘</a></div><a class="resume" id="resume" href="#p{p0}">Continuar leyendo →</a></section><div class="note">{esc(nota)}</div><article id="reading">{"".join(secciones)}</article><footer><nav class="chapter-links" aria-label="Capítulos">{enlaces}</nav><div class="footer-links"><a href="../../">Biblioteca</a><a href="#top">Volver al comienzo ↑</a></div></footer></div></main><a class="toplink" href="#top" aria-label="Volver arriba">↑</a><dialog id="scanDialog"><div class="dialogbar"><span id="scanTitle">Escaneo original</span><button id="closeDialog">Cerrar ✕</button></div><div id="scanContent"></div></dialog><script src="../../biblioteca.js?v=3"></script><script>document.querySelector("header .brand").href="../../";</script><script>
{js}
</script><script>{ultimo}</script><script src="../../lector.js?v=3"></script></body></html>
'''


def catalogo():
    ruta = RAIZ / 'catalogo.json'
    cat = json.loads(ruta.read_text(encoding='utf-8'))
    if not any(s['id'] == SECCION for s in cat.get('sections', [])):
        cat.setdefault('sections', []).append({'id': SECCION, 'title': 'Espiritualidad'})
    entrada = {
        'id': LIBRO,
        'title': TITULO_LIBRO,
        'author': AUTORIA,
        'file': f'textos/{LIBRO}/{CAPITULOS[0][0]}.html',
        'pdf': f'libros originales/{NOMBRE_PDF}',
        'description': 'Una exposición completa de la visión budista tibetana de la vida y la muerte: la naturaleza de '
                       'la mente, la meditación, el karma y los bardos; cómo acompañar a los moribundos y ayudar a los '
                       'muertos; y qué significa el proceso del morir para el mundo. Edición de Patrick Gaffney y '
                       'Andrew Harvey, traducción de Jorge Luis Mustieles (Círculo de Lectores, 1994). Dividida en 29 '
                       'partes, con voz. OCR sin cotejar; la copia no trae notas ni bibliografía.',
        'section': SECCION,
        'chapters': [{'id': f'{LIBRO}-{c[0]}', 'title': c[1], 'file': f'textos/{LIBRO}/{c[0]}.html',
                      'pages': [c[2], c[3]]} for c in CAPITULOS],
    }
    cat['texts'] = [t for t in cat['texts'] if t['id'] != LIBRO] + [entrada]
    ruta.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    if '--ids' in sys.argv:
        for c in CAPITULOS:
            print(f'{LIBRO}-{c[0]}')
        return
    if not PDF.exists():
        PDF.write_bytes(FUENTE.read_bytes())
    bloques = bloques_del_libro()
    if '--titulos' in sys.argv:
        for b in bloques:
            if b['tipo'] == 'h3':
                print(f"{b['pag']:>4}  {b['texto']!r}")
        return
    sin = [b for b in bloques if b.get('sin_mapa')]
    if sin:
        raise SystemExit('Títulos sin mapear (agregarlos a TITULOS):\n' + '\n'.join(
            f"  p. {b['pag']}: {b['texto']!r}" for b in sin))
    if '--volcar' in sys.argv:
        n = int(sys.argv[sys.argv.index('--volcar') + 1])
        for b in bloques:
            if b['pag'] == n:
                print(f"[{b['tipo']}] {b.get('titulo') or b['texto']}\n")
        return
    if '--resumen' in sys.argv:
        for c in CAPITULOS:
            bs = [b for b in bloques if c[2] <= b['pag'] <= c[3]]
            print(f"{c[0]:<16} pp.{c[2]}-{c[3]} {len(bs):>4} bloques {sum(len(b['texto'].split()) for b in bs):>6} pal.")
        return
    SALIDA.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(CAPITULOS):
        (SALIDA / f'{c[0]}.html').write_text(construir(i, bloques), encoding='utf-8')
    if '--sin-catalogo' not in sys.argv:
        catalogo()
    print('escritos', len(CAPITULOS), 'capítulos en', SALIDA)


if __name__ == '__main__':
    main()
