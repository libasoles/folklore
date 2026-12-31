# Instrucciones para agentes

## PDF originales

Los PDF originales no se versionan (`.gitignore` excluye `*.pdf` y `libros originales/`) ni se enlazan: nada de «PDF original» o «Ver página original» en los HTML, en `catalogo.json` (sin campo `pdf`) ni en los scripts `crear-*.py`.

## Worktrees

Cada worktree completo duplica `audio/` (~1.2 GB) y pesa ~1.5 GB, así que hay que mantenerlos livianos y no acumularlos.

### Al crear un worktree

Ejecutar de inmediato, desde dentro del worktree:

```
scripts/worktree-liviano.sh            # sin audio/ en disco (~250 MB)
scripts/worktree-liviano.sh <id>       # solo si la tarea agrega o edita audio/<id>/
```

`audio/` sigue en git y en `main` (el deploy a GitHub Pages lo necesita): el sparse-checkout solo evita descargarlo en el worktree. Commit, merge y push funcionan igual. Para sumar más carpetas luego: `git sparse-checkout add audio/<id>`.

Si hay que probar la app con audios, usar el checkout principal (`~/Projects/playground/Lector`) o agregar solo el `<id>` necesario.

### Al terminar

1. **Commitear** todo lo pendiente (revisar que no queden archivos sin versionar que importen).
2. **Mergear a `main`** la rama del worktree.
3. **Pushear `main`** a `origin`.
4. **Borrar el worktree y su rama**, solo después de confirmar que el push salió bien:
   `git worktree remove .claude/worktrees/<nombre>` y `git branch -d <rama>`.

No borrar un worktree con cambios sin commitear ni con ramas sin mergear.
