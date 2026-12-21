#!/bin/zsh
cd -- "$(dirname -- "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo 'No se encontró python3 en este equipo.'
  read '?Presioná Enter para cerrar.'
  exit 1
fi
python3 server.py --background --open
