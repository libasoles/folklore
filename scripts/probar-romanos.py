#!/usr/bin/env python3
"""Prueba la lectura de números romanos de generar-audios.py:  python3 scripts/probar-romanos.py"""
import importlib.util
from pathlib import Path

ruta = Path(__file__).resolve().parent / 'generar-audios.py'
spec = importlib.util.spec_from_file_location('generar_audios', ruta)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

CASOS = [  # (etiqueta, visible, locución)
    ('h2', 'I. El espacio sagrado y la sacralización del mundo', 'uno. El espacio sagrado y la sacralización del mundo.'),
    ('h2', 'V. Claves del Raja Yoga', 'cinco. Claves del Raja Yoga.'),
    ('h2', 'VI. La práctica', 'seis. La práctica.'),
    ('h2', 'X. Errores', 'diez. Errores.'),
    ('h3', 'I', 'uno'),
    ('h3', 'FASE I', 'fase uno.'),
    ('p', 'Rig Veda (X, 149)', 'Rig Veda, diez, ciento cuarenta y nueve.'),
    ('p', 'Rig Veda, I, 105', 'Rig Veda, uno, ciento cinco.'),
    ('p', 'A partir del siglo IX o X se produjo', 'A partir del siglo nueve o diez se produjo.'),
    ('p', 'Carlos I de España y Napoleón I era', 'Carlos primero de España y Napoleón primero era.'),
    ('p', 'el papa Pablo VI', 'el papa Pablo sexto.'),
    ('p', 'Atti del I Congreso', 'Atti del primer Congreso.'),
    ('p', 'el compás de 2 X 4', 'el compás de dos por cuatro.'),
    ('p', 'son 3X4,4X4,3X8', 'son tres por cuatro, cuatro por cuatro, tres por ocho.'),
    # Letras de verdad
    ('p', 'visión de rayos X, no se aferra', 'visión de rayos X, no se aferra.'),
    ('p', 'el doctor X, en la calle X', 'el doctor X, en la calle X.'),
    ('p', 'entre el hablante (X) y la audiencia', 'entre el hablante, X, y la audiencia.'),
    ('p', 'las letras griegas I y X', 'las letras griegas I y X.'),
    ('p', 'transformar el I en P', 'transformar el I en P.'),
    ('p', 'Según W. I. Thomas', 'Según doble ve i Thomas.'),
    ('p', 'la edición francesa, de I. Meyerson', 'la edición francesa, de i Meyerson.'),
    ('p', 'Joaquín V. González', 'Joaquín uve González.'),
    ('p', 'una fantasía de “I Puritani”', 'una fantasía de I Puritani.'),
    ('p', 'How many years I have to live', 'How many years I have to live.'),
    ('p', 'C. Se asume la idea', 'ce Se asume la idea.'),
]

fallos = 0
for tag, visible, esperado in CASOS:
    dicho = g.locucion({'tag': tag, 'texto': visible})
    if dicho != esperado:
        fallos += 1
        print(f'✗ «{visible}»\n    esperado: {esperado}\n    obtenido: {dicho}')
print(f'{len(CASOS) - fallos}/{len(CASOS)} casos bien')
raise SystemExit(bool(fallos))
