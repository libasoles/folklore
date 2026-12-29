#!/usr/bin/env bash
# Deja el worktree actual sin audio/ en disco (sparse-checkout), para que pese ~250 MB en vez de ~1.5 GB.
# Uso (desde dentro del worktree):
#   scripts/worktree-liviano.sh                 # excluye todo audio/
#   scripts/worktree-liviano.sh <id> [<id>...]  # excluye audio/ pero deja audio/<id>/ (para agregar o editar audios)
# Para sumar más carpetas después: git sparse-checkout add audio/<id>
# Commit, merge y push funcionan igual: lo no descargado no se toca.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

patterns=('/*' '!/audio/')
for id in "$@"; do patterns+=("/audio/$id/"); done

git sparse-checkout set --no-cone "${patterns[@]}"
echo "Listo. Tamaño en disco: $(du -sh . | cut -f1)"
