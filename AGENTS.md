# Instrucciones para agentes (Codex)

Las reglas de este repo están en `CLAUDE.md` y valen igual para Codex: **leelo antes de actuar**. En resumen:

1. Solo lectura sobre `~/.claude` y `~/.codex`; nunca abrir `*.key`, `auth.json`, `*.sqlite*` ni archivos de
   bloqueo. La única escritura permitida de la app es `prefs.json` en su propio directorio de config
   (`%APPDATA%\orqobs\`), nunca en esas carpetas.
2. La app no interrumpe sesiones: la única acción permitida es traer al frente una ventana cuando el usuario lo pide
   (Enter o clic sobre la fila/tarjeta).
3. Sin datos reales en el repo (fixtures inventadas, sin rutas con nombres de usuario, hosts, IPs ni empresas). Para
   verificar contra sesiones reales: `python -m orqobs --once --no-text`.
4. Commits locales con el hook `.githooks/pre-commit` pasando; nunca un remoto ni push.
5. Puede haber otro agente trabajando en este repo al mismo tiempo: antes de editar, mirá `git status` y no toques
   archivos modificados sin commitear salvo pedido explícito del usuario.

Diseño y alcance: `docs/BRIEF_*.md`.
