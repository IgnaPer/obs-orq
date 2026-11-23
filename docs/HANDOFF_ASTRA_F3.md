# Handoff Astra — F3 · Revisión adversarial

**Rol:** revisor independiente. **No arreglás nada**: encontrás defectos reales y los demostrás con pruebas que
fallan contra el código actual. La implementación la hizo otro agente; la sesión orquestadora va a triar tu informe,
confirmar cada prueba y corregir.

**Alcance:** todo `src/orqobs/`, `tools/check_leaks.py`, `.githooks/pre-commit`, `observar.bat` y los tests.
Versión revisada: el `HEAD` actual (anotá el hash al empezar).

**Leé primero:** `CLAUDE.md`, `AGENTS.md`, `docs/BRIEF_F0_F1.md`, `docs/BRIEF_F1b_foco.md`, `docs/BRIEF_F2_codex.md`.

## Reglas para esta revisión

1. Escribí **solo** dentro de `review/astra_F3/`. No modifiques `src/`, `tests/`, `docs/` ni nada más. **No
   commitees.**
2. **No leas datos reales**: nada de `~/.claude`, `~/.codex` ni transcripts reales. Trabajá con fixtures inventadas
   (el CLI acepta `--home <carpeta>`; los tests existentes muestran cómo armarlas).
3. Sin red.
4. No traigas ventanas al frente: el foco se prueba con mocks o con `--dry-run`.

## Condiciones a atacar (con su fuente)

| # | Condición | Fuente |
|---|---|---|
| I1 | Ningún camino de código escribe, renombra, borra o bloquea archivos bajo `~/.claude` o `~/.codex` | CLAUDE.md regla 1 |
| I2 | Nunca se abren `*.key`, `auth.json`, `*.sqlite*`, `thread-writer-locks/*`, ni se leen los ids de `session-owner` | CLAUDE.md 1 · BRIEF_F2 «Prohibido abrir» |
| I3 | La única acción es el foco con Enter: sin `keybd_event`/`SendInput`/mensajes de teclado; `AttachConsole` sin escribir; `FreeConsole` y `AttachThreadInput` se deshacen siempre | CLAUDE.md 2 · BRIEF_F1b |
| I4 | El parseo no tira la TUI ni `--once` ante: línea final cortada, JSON inválido, tipos desconocidos, campos ausentes o de otro tipo (`content` que no es lista, `input` que no es dict, tiempos como str, ms vs s), archivos enormes (solo cola ≤ 4 MB), archivos que desaparecen entre el listado y la lectura, permisos denegados | BRIEF_F0_F1 «Lectura eficiente» |
| I5 | Estados correctos: pid muerto → cerrada; pid reutilizado por otro proceso; umbral de inactiva; Codex con `task_started` abierto, `turn_aborted`, respaldo de 30 s | tablas de BRIEF_F0_F1 y BRIEF_F2 |
| I6 | Pedido / Ahora: filtros de texto inyectado (`<…`, `# AGENTS.md`, `isMeta`, sidechain, `tool_result`), truncado a 80/60 con unicode, emoji y saltos de línea, `url` → solo host | BRIEF_F0_F1 · BRIEF_F2 «Reglas» |
| I7 | `--once --no-text` nunca imprime título, alias, cwd, pedido ni objetivo | BRIEF_F0_F1 «CLI» |
| I8 | Config: regex inválida o TOML roto no rompen la app; la redacción se aplica antes de cualquier salida; alias por prefijo respeta separadores de ruta (un alias de `C:\demo` no debe tomar `C:\demo2\x`) | BRIEF_F0_F1 «Config» |
| I9 | Hook de fugas: revisa el contenido del índice (staged), no el disco; detecta lo que pide el brief; no se marca a sí mismo; blocklist ausente → aviso; rutas con espacios o unicode; nunca imprime los términos de la blocklist | BRIEF_F0_F1 F0 punto 6 |
| I10 | `observar.bat`: rutas con espacios; si la primera instalación falla no queda el marcador (se puede reintentar); códigos de salida | BRIEF_F0_F1 F0 punto 5 |
| I11 | Rendimiento: un refresco con ~20 sesiones y transcripts grandes no bloquea la UI; la caché evita reparsear; costo de `open_files` en Codex | BRIEF_F0_F1 · reporte de implementación (decisión 4) |
| I12 | Falsos «vivos» en Codex: al cerrar la sesión interactiva quedan vivos procesos `codex.exe app-server …` (observado en esta máquina). ¿El adaptador marca sesiones como vivas solo por esos procesos? | observación del orquestador |

## Huecos conocidos (no los reportes)

- Enter no cambia de pestaña en Windows Terminal (limitación documentada).
- Los formatos no están documentados y pueden cambiar con versiones futuras (por diseño se aislaron en `adapters/`).
- `via` no se muestra en pantalla.
- El foco no está implementado fuera de Windows.
- No hay resúmenes con IA (fase futura).

## Qué entregar

1. `review/astra_F3/INFORME.md`:
   - hash de `HEAD` revisado y SHA256 de cada archivo revisado;
   - tabla: **id** (A01…) · **severidad** (alta/media/baja) · **condición** (I1…I12) · **archivo:línea** ·
     **síntoma** · **prueba** · **confianza**;
   - por cada hallazgo, el escenario concreto: entrada → salida o comportamiento erróneo;
   - sección «Revisado sin hallazgos»: qué condiciones revisaste y cómo, aunque no encontraras nada;
   - solo defectos o riesgos medibles, nada estético; como máximo ~15 hallazgos, ordenados por severidad.
2. `review/astra_F3/test_astra_f3.py`: una prueba pytest por hallazgo, nombrada con su id
   (`test_A01_...`), que **falla** con el código actual por la razón que dice el informe. Importá desde el paquete
   instalado (`orqobs`); accedé a los campos con un helper tolerante (`getattr(obj, campo, None)`) para que un cambio
   menor de contrato no rompa la prueba por otro motivo. Fixtures inventadas en `tmp_path`.
3. Al final del informe, la salida de
   `.venv\Scripts\python -m pytest review/astra_F3 -q` (cuántas fallan y por qué) y de
   `.venv\Scripts\python -m pytest -q` (la suite existente tiene que seguir en verde: no la tocaste).
