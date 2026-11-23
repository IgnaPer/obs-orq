# Brief F0 + F1 — Orquestador de Observabilidad

**Quién hace qué:** la implementación la hace la sesión de este repo (Sonnet). Una sesión orquestadora revisa y
verifica; su nombre viene en el mensaje de encargo y al terminar se le reporta por `SendMessage`.

## Objetivo

Monitor de terminal (Textual) que muestra qué sesiones locales de Claude Code están vivas y qué está haciendo cada
una, leyendo sus archivos **en solo lectura** y sin interrumpirlas. F1 = solo Claude Code. Codex = F2 (apéndice:
**no implementar**, solo dejar la interfaz de adaptador lista).

Las reglas duras están en `CLAUDE.md` y valen para todo este brief.

---

## F0 — Esqueleto

1. `git init` (rama `main`).
2. `.gitignore`: `.venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `*.jsonl`, `config.toml`,
   `Orquestador de Observabilidad.bat`.
3. `LICENSE` MIT con titular `Orquestador de Observabilidad contributors` (sin nombres personales).
4. `pyproject.toml`: layout `src/`, paquete `orqobs`, `requires-python >= 3.11`, deps `textual`, `psutil`;
   extra `dev` = `pytest`; script `orqobs = orqobs.__main__:main`.
5. `observar.bat`: `chcp 65001`, `cd /d "%~dp0"`, crea `.venv` si no existe (`py -3 -m venv` con fallback a
   `python -m venv`), instala `-e .[dev]` solo la primera vez (archivo marcador dentro de `.venv`), y corre
   `.venv\Scripts\python -m orqobs %*`. Las rutas tienen espacios: comillas en todo.
6. Hook de fugas (no hay gitleaks instalado): `tools/check_leaks.py` + `.githooks/pre-commit` (sh que lo llama con
   el python de `.venv` o el del sistema) + `git config core.hooksPath .githooks`. Revisa los archivos *staged*
   (contenido del índice, no del disco) y falla si encuentra:
   - secretos genéricos: prefijos de clave de API (Anthropic y `sk` genérico), tokens de GitHub, claves de AWS y cabeceras de clave privada PEM,
     `password\s*[=:]`;
   - IPv4 privadas (10/8, 172.16/12, 192.168/16; se permite `127.0.0.1`);
   - emails (se permiten `example.com`/`example.org` y `noreply@`);
   - rutas `C:\Users\<usuario>` o `/home/<usuario>` con un nombre real (se permiten los literales `<usuario>`,
     `usuario`, `demo`);
   - el propio `check_leaks.py` y este brief nombran los patrones: armalos de forma que el hook no se marque a sí
     mismo (por ejemplo concatenando las partes del patrón), sin excluir archivos enteros del chequeo;
   - términos de una **lista local fuera del repo**: `%APPDATA%\orqobs\blocklist.txt` (o
     `$XDG_CONFIG_HOME/orqobs/blocklist.txt`), un término por línea, sin distinguir mayúsculas. **Ya existe.**
     **No la abras ni la imprimas:** el hook informa `archivo:línea → término #N` sin mostrar el término. Si la lista
     no existe, el hook avisa y sigue.
   - `tools/check_leaks.py --all` revisa todos los archivos versionados (para la fase de publicación).
7. `README.md`: qué es, qué lee y qué no, privacidad, cómo correr, `config.example.toml`.
8. Primer commit.

## F1 — Adaptador Claude Code + TUI

### Estructura

```
src/orqobs/__init__.py
src/orqobs/__main__.py      # argparse: TUI por defecto; --once, --no-text, --config, --home
src/orqobs/model.py         # dataclass SessionInfo
src/orqobs/config.py        # carga TOML (tomllib), aliases, redacción, defaults
src/orqobs/tailread.py      # lectura de cola de archivo en modo 'rb', tolerante a líneas cortadas
src/orqobs/adapters/base.py # Protocol Adapter: sessions() -> list[SessionInfo]
src/orqobs/adapters/claude.py
src/orqobs/tui.py
tests/fixtures/...          # 100 % inventadas
tests/test_*.py
```

`SessionInfo`: `tool`, `session_id`, `pid`, `title`, `alias`, `cwd`, `state`, `raw_status`, `since` (datetime),
`last_prompt`, `action_name`, `action_target`.

### Fuentes (relevadas por el orquestador: solo claves y tipos, ningún valor)

**1. Registro vivo — `~/.claude/sessions/<pid>.json`** (uno por proceso de Claude Code).
Al lado hay archivos `<pid>.<hash>.key`: **ignorarlos, no leerlos.**

| Clave | Tipo | Uso |
|---|---|---|
| `pid` | int | validar proceso vivo |
| `sessionId` | str | ubicar el transcript |
| `cwd` | str | alias |
| `name` | str | título |
| `nameSource` | str | observado: `"user"`, `"derived"` |
| `status` | str | observado: `"idle"`, `"busy"`, `"shell"` |
| `statusUpdatedAt`, `updatedAt`, `startedAt`, `nameSince` | int | tiempos |
| `kind` / `entrypoint` | str | observado: `"interactive"` / `"cli"` |
| `procStart`, `version` | str | opcional |
| `peerProtocol`, `peerFeatures`, `pidDomain`, `messagingSocketPath`, `asksForConvertedSkills` | — | **ignorar** |

- Los tiempos int: si el valor es > 10^12 son milisegundos, si no, segundos.
- Puede quedar el archivo de un proceso que ya murió: validar con `psutil.pid_exists`. Comparar `create_time` con
  `procStart` solo si el formato lo permite sin adivinar; si no, alcanza con `pid_exists`.
- Un JSON a medio escribir o inválido se saltea en ese ciclo, sin romper.

**2. Transcript — `~/.claude/projects/<carpeta>/<sessionId>.jsonl`.**
Ubicarlo con un glob `projects/*/<sessionId>.jsonl` (no derivar el nombre de la carpeta). Un JSON por línea, solo
se agregan líneas; la última puede estar a medio escribir.

Tipos de línea (`type`) observados: `user`, `assistant`, `system`, `attachment`, `ai-title`, `last-prompt`,
`tools-used`, `mode`, `permission-mode`, `session-owner`, `file-history-snapshot`, `file-history-delta`,
`api-request`, `api-request-shape`, `api-request-blob`, `atis-latch`. **Ignorar todo lo que no se use**, y los tipos
desconocidos.

- `ai-title`: `{type, aiTitle: str, sessionId}` → título que genera Claude Code; gana el último.
- `user`: `{type, message: {role, content: str | [bloques]}, timestamp: str ISO, isSidechain: bool,
  isMeta?: bool, uuid, parentUuid, cwd, sessionId, ...}`. Bloques: `{type: "text", text}`,
  `{type: "tool_result", ...}`, `{type: "image", ...}`.
- `assistant`: `{type, message: {model, role, content: [bloques], stop_reason, usage}, timestamp,
  isSidechain, ...}`. Bloques: `thinking`, `text`, `tool_use {type, id, name, input: {...}}`.
- `session-owner` trae identificadores de cuenta: **no leerlos ni mostrarlos.**

### Reglas

**Título:** `name` si `nameSource == "user"`; si no, el último `aiTitle` si existe; si no, `name`.

**Pedido (último pedido del usuario):** el último `user` con `isSidechain` falso, sin `isMeta`, cuyo `content` sea
str o tenga un bloque `text`, que **no** sea solo `tool_result` y cuyo texto no empiece con `<` (texto inyectado por
el sistema: `<system-reminder>`, `<command-name>`, `<local-command-stdout>`…). Una sola línea, recortado a 80
caracteres.

**Ahora (última acción):** el último bloque `tool_use` del último `assistant` que no sea sidechain →
`action_name = name`; `action_target` = la primera clave presente en `input` entre:
`file_path` (solo `carpeta/archivo`), `command` (60 caracteres, una línea), `pattern`, `url` (solo el host),
`description`, `query`, `prompt` (60 caracteres). Si no hay ninguna, solo el nombre. Si el estado es `idle` y el
último `assistant` tiene `text` sin `tool_use` → `respondió`.

**Estado:**

| `status` | Estado | Color |
|---|---|---|
| `busy` | trabajando | verde |
| `shell` | corriendo comando | verde |
| `idle`, hace < `idle_after_minutes` | esperándote | amarillo |
| `idle`, hace ≥ `idle_after_minutes` | inactiva | gris |
| pid muerto | cerrada (oculta por defecto) | — |
| otro valor | `?<valor>` | — |

**Hace** = ahora − `statusUpdatedAt` (si falta: `updatedAt`; si falta: mtime del transcript).

### Lectura eficiente

- Abrir siempre en modo `'rb'`. Leer los últimos 256 KB; si no aparece un pedido, duplicar la ventana hasta 4 MB
  como máximo. Nunca leer entero un archivo más grande que eso.
- Descartar la primera línea de la ventana (puede estar cortada) y la última si no parsea.
- Cache por `(ruta, tamaño, mtime)`: si no cambió, no se vuelve a parsear.
- Refresco cada `refresh_seconds`; el parseo en un worker de Textual o por debajo de ~50 ms por sesión.

### Config

Ruta: `%APPDATA%\orqobs\config.toml` (Windows) o `$XDG_CONFIG_HOME/orqobs/config.toml` /
`~/.config/orqobs/config.toml`; `--config RUTA` la reemplaza. Sin archivo → defaults. En F1 la app **no escribe
nada**.

```toml
refresh_seconds = 2
idle_after_minutes = 30
show_closed = false
privacy_mode = false   # oculta Pedido y Ahora (para compartir pantalla)

[aliases]              # prefijo de cwd → alias (en Windows sin distinguir mayúsculas)
'C:\demo\proyecto' = "Proyecto demo"

[redact]               # regex aplicadas a título, pedido y acción antes de mostrar
patterns = ['[\w.+-]+@[\w-]+\.[\w.]+', '\b\d{1,3}(\.\d{1,3}){3}\b', '\d{8,}']
```

### TUI

Tabla: **Herramienta · Sesión** (alias · título) **· Estado · Hace · Pedido · Ahora**.
Orden: trabajando / corriendo comando, luego esperándote (la más antigua primero), luego inactivas.
Teclas: `q` salir, `r` refrescar, `c` mostrar/ocultar cerradas, `p` modo privacidad.
Pie: `N activas · M esperándote · actualizado HH:MM:SS`.

### CLI

- `python -m orqobs` → TUI.
- `--once` → imprime la tabla en texto y sale.
- `--once --no-text` → solo herramienta, id corto (8 caracteres), estado, hace y `action_name`; **sin** título,
  alias, cwd, pedido ni objetivo. Es el modo de verificación que no expone datos.
- `--config RUTA`; `--home RUTA` (raíz alternativa en lugar de `~`; la usan los tests con fixtures).

### Tests (pytest; sin red; sin tocar el `~` real; todo con `--home` / `tmp_path`)

Fixtures inventadas (por ejemplo cwd `C:\demo\proyecto`, pedido "Arreglar el parser de fechas"). Casos mínimos:

1. registro con status `idle` / `busy` / `shell` / desconocido → estado correcto;
2. pid muerto → cerrada (mock de psutil);
3. transcript con la última línea cortada → no falla;
4. tipos de línea desconocidos → ignorados;
5. pedido: ignora `tool_result`, `isMeta`, sidechain y textos que empiezan con `<`;
6. «Ahora» con `file_path`, `command` largo y multilínea, `url`, `input` vacío;
7. archivo grande (generado en `tmp_path`, ≥ 5 MB) → se lee solo la cola (medir los bytes leídos);
8. alias por prefijo sin distinguir mayúsculas, y redacción;
9. timestamps en ms y en s;
10. `--once --no-text` no imprime cwd, título, alias ni pedido;
11. archivos `.key` del directorio de sesiones nunca se abren.

### Criterios de aceptación (los verifica la sesión orquestadora)

- `observar.bat` desde cero crea `.venv` e inicia la TUI.
- `python -m pytest` en verde.
- `python -m orqobs --once --no-text` lista las mismas sesiones vivas que ve el orquestador, con estados correctos.
- Ningún `open` en modo escritura ni borrado sobre rutas de `~/.claude` o `~/.codex`; nada de red.
- Hook de fugas instalado y pasando; `check_leaks.py --all` limpio; commits locales; sin remoto.

### Al terminar

Reportá por `SendMessage` a la sesión orquestadora: commits, archivos, resultado de pytest, salida de
`--once --no-text`, decisiones y dudas. **No pegues** pedidos, títulos, alias ni rutas reales.

---

## Apéndice — F2 Codex (NO implementar en F1; solo la interfaz de adaptador)

- `~/.codex/session_index.jsonl`: `{id, thread_name, updated_at: str}`.
- `~/.codex/sessions/AAAA/MM/DD/rollout-*.jsonl`: líneas `{timestamp, ordinal, type, payload}`.
  - `session_meta` → `payload.session_id`, `payload.id`, `payload.cwd`, `payload.cli_version`…
  - `turn_context` → `payload.cwd`, `payload.model`, `payload.effort`…
  - `event_msg` → `payload.type`: `task_started`, `task_complete {last_agent_message, duration_ms}`,
    `turn_aborted {reason}`, `item_completed`, `token_count`, `thread_settings_applied`.
  - `response_item` → `payload.type`: `message {role, content[]}`, `custom_tool_call {name, input: str, status}`,
    `custom_tool_call_output`, `reasoning`.
  - También `token_usage_record` y `world_state` (ignorar).
- Estado: hay un `task_started` sin un `task_complete` / `turn_aborted` posterior → trabajando; si no → esperándote.
  Proceso vivo: buscar procesos de Codex.
- **Nunca** abrir `~/.codex/auth.json` ni otros archivos de credenciales.
