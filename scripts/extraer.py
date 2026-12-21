"""Extracción de las unidades de texto de los libros, idéntica a la de lector.js."""
from __future__ import annotations
import re
from html.parser import HTMLParser

# \s de JavaScript: incluye ﻿ y no incluye \x1c-\x1f ni \x85.
ESPACIOS = re.compile(r'[\t\n\v\f\r    -     　﻿]+')
FIN_DE_ORACION = re.compile(r'[.!?…:][»”"\')\]]*\s*$')
INICIO_CONTINUACION = re.compile(r'^[¿¡«“("\']')
DATA_URI = re.compile(r'data:[a-z/+.-]+;base64,[A-Za-z0-9+/=]+')
VOID = {'area','base','br','col','embed','hr','img','input','link','meta','source','track','wbr'}


def normalizar(texto: str) -> str:
    return ESPACIOS.sub(' ', texto).strip()


class _Lector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pila: list[str] = []
        self.bloques: list[dict] = []
        self.actual: dict | None = None
        self.pagina: str | None = None
        self.en_lectura = 0   # profundidad dentro de article#reading
        self.en_template = 0
        self.en_sup = 0
        self.nivel_pagina = -1

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in VOID:
            return
        self.pila.append(tag)
        if tag == 'template':
            self.en_template += 1
        if tag == 'article' and a.get('id') == 'reading':
            self.en_lectura = len(self.pila)
        if not self.en_lectura or self.en_template:
            return
        if tag == 'section' and 'page' in (a.get('class') or '').split():
            self.pagina = a.get('data-page')
            self.nivel_pagina = len(self.pila)
        if tag == 'sup':
            self.en_sup += 1
        if tag in ('h2', 'h3', 'p'):
            if self.actual is not None:  # el navegador cierra solo el bloque anterior
                self.actual['raw'] = normalizar(''.join(self.actual.pop('texto')))
                self.bloques.append(self.actual)
            self.actual = {'tag': tag, 'id': a.get('id'), 'pagina': self.pagina, 'texto': []}

    def handle_endtag(self, tag):
        if tag in VOID or tag not in self.pila:
            return
        while self.pila:
            cerrado = self.pila.pop()
            nivel = len(self.pila) + 1
            if cerrado == 'template':
                self.en_template -= 1
            if cerrado == 'sup' and self.en_lectura and not self.en_template:
                self.en_sup = max(0, self.en_sup - 1)
            if cerrado in ('h2', 'h3', 'p') and self.actual and self.actual['tag'] == cerrado:
                self.actual['raw'] = normalizar(''.join(self.actual.pop('texto')))
                self.bloques.append(self.actual)
                self.actual = None
            if cerrado == 'section' and nivel == self.nivel_pagina:
                self.pagina = None
            if cerrado == 'article' and nivel == self.en_lectura:
                self.en_lectura = 0
            if cerrado == tag:
                break

    def handle_data(self, data):
        if self.actual is not None and not self.en_sup and not self.en_template:
            self.actual['texto'].append(data)


def bloques(html: str) -> list[dict]:
    lector = _Lector()
    lector.feed(DATA_URI.sub('', html))
    lector.close()
    return lector.bloques


def _empieza_en_minuscula(texto: str) -> bool:
    # /^[\p{Ll}¿¡«“("']/u
    return bool(texto) and (texto[0].islower() and texto[0].isalpha() or bool(INICIO_CONTINUACION.match(texto)))


def numero_de_pagina(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def unir(partes: list[str]) -> str:
    """Une los bloques de un pasaje como lector.js: espacio, o sin guion si una palabra se corta."""
    texto = ''
    for parte in partes:
        if texto.endswith('-') and parte[:1].isalpha() and parte[:1].islower():
            texto = texto[:-1]
        elif texto:
            texto += ' '
        texto += parte
    return texto


MARCADOR_DE_LISTA = re.compile(r'^(\d{1,2}|[a-z])\s*[.)]\s+\S')
LARGO_MAXIMO_DE_ITEM = 1200


def _siguiente_marcador(marcador: str) -> str:
    return str(int(marcador) + 1) if marcador.isdigit() else chr(ord(marcador) + 1)


def unidades(html: str) -> list[dict]:
    """Pasajes locutables, cada uno con un solo audio y un solo botón.

    - Un párrafo y sus continuaciones en la página siguiente forman una unidad.
    - Una lista numerada (1) 2) 3)… o a) b) c)…, ítems en bloques contiguos) forma
      una sola unidad con 'items'.
    Cada unidad: indice (primer bloque, el del botón ▶), fin (último bloque), tag,
    pagina, partes (texto de cada bloque), texto (visible, unido) e items (o None).
    """
    bs = bloques(html)
    continuacion: set[int] = set()
    for i in range(1, len(bs)):
        antes, despues = bs[i - 1], bs[i]
        pa, pb = numero_de_pagina(antes['pagina']), numero_de_pagina(despues['pagina'])
        if (antes['tag'] == 'p' and despues['tag'] == 'p' and antes['pagina'] != despues['pagina']
                and pa is not None and pb == pa + 1
                and not FIN_DE_ORACION.search(antes['raw']) and _empieza_en_minuscula(despues['raw'])):
            continuacion.add(i)
    simples = []
    for i in range(len(bs)):
        if i in continuacion:
            simples[-1]['fin'] = i
            simples[-1]['partes'].append(bs[i]['raw'])
        else:
            simples.append({'indice': i, 'fin': i, 'tag': bs[i]['tag'], 'pagina': bs[i]['pagina'],
                            'partes': [bs[i]['raw']], 'items': None})
    # Listas numeradas: ítems de un solo bloque, consecutivos y en secuencia.
    salida = []
    k = 0
    while k < len(simples):
        u = simples[k]
        marcador = MARCADOR_DE_LISTA.match(u['partes'][0]) if u['tag'] == 'p' and len(u['partes']) == 1 else None
        if marcador and marcador.group(1) in ('1', 'a') and len(u['partes'][0]) <= LARGO_MAXIMO_DE_ITEM:
            run, esperado = [u], _siguiente_marcador(marcador.group(1))
            while k + len(run) < len(simples):
                v = simples[k + len(run)]
                m = MARCADOR_DE_LISTA.match(v['partes'][0]) if v['tag'] == 'p' and len(v['partes']) == 1 else None
                if not m or m.group(1) != esperado or len(v['partes'][0]) > LARGO_MAXIMO_DE_ITEM:
                    break
                run.append(v)
                esperado = _siguiente_marcador(esperado)
            if len(run) >= 2:
                u = {'indice': run[0]['indice'], 'fin': run[-1]['fin'], 'tag': 'p', 'pagina': run[0]['pagina'],
                     'partes': [x['partes'][0] for x in run], 'items': [x['partes'][0] for x in run]}
                k += len(run)
                salida.append(u)
                continue
        salida.append(u)
        k += 1
    for u in salida:
        u['texto'] = unir(u['partes'])
    return salida
