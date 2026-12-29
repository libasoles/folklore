# Instrucciones para agentes

## Worktrees

Cada worktree duplica `audio/` (~1.2 GB) y pesa ~1.5 GB, así que no deben acumularse.

Al terminar el trabajo en un worktree, en este orden:

1. **Commitear** todo lo pendiente (revisar que no queden archivos sin versionar que importen).
2. **Mergear a `main`** la rama del worktree.
3. **Pushear `main`** a `origin`.
4. **Borrar el worktree y su rama**, solo después de confirmar que el push salió bien:
   `git worktree remove .claude/worktrees/<nombre>` y `git branch -d <rama>`.

No borrar un worktree con cambios sin commitear ni con ramas sin mergear.
