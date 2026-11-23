# Brief F2 — Adaptador Codex

**Objetivo:** que las sesiones de Codex aparezcan en el monitor junto a las de Claude Code, con el mismo modelo
`SessionInfo`, las mismas columnas y las mismas reglas duras de `CLAUDE.md`.
**Lista cuando:** una sesión de Codex trabajando aparece como `trabajando` en la TUI y en `--once`.

Reemplaza al apéndice de `BRIEF_F0_F1.md` (relevamiento ampliado por el orquestador; solo claves, tipos y valores
de tipo, ningún contenido).

## Fuentes

### `~/.codex/session_index.jsonl`

Una línea por actualización: `{id: str (uuid), thread_name: str, updated_at: str ISO}`. Puede repetir el mismo
`id`: gana la última línea. Leerlo con la misma lectura de cola (puede crecer).

### `~/.codex/sessions/AAAA/MM/DD/rollout-AAAA-MM-DDTHH-MM-SS-<id>.jsonl`

El `<id>` del nombre del archivo es el mismo `id` del índice. Para ubicarlo, buscar primero en las carpetas de
fecha de la ventana (`codex_window_hours`) y, si no está, un glob recursivo **una sola vez por id** (cachearlo).

Cada línea: `{timestamp: str ISO, ordinal: int, type: str, payload: {...}}`.

| `type` | `payload.type` | Uso |
|---|---|---|
| `session_meta` | — | primera línea; `payload.cwd`, `payload.id`, `cli_version`. Trae `base_instructions` largo: **no** leer la cabeza del archivo para esto |
| `turn_context` | — | `payload.cwd`, `payload.model`, `payload.effort` → **cwd sale del último `turn_context` de la cola** |
| `event_msg` | `task_started` | `started_at: int`, `turn_id` |
| `event_msg` | `task_complete` | `completed_at: int`, `duration_ms`, `last_agent_message` (**no** mostrarlo) |
| `event_msg` | `turn_aborted` | `reason`, `completed_at: int` |
| `event_msg` | `item_completed`, `token_count`, `thread_settings_applied` | ignorar |
| `response_item` | `message` | `role` ∈ `user` / `assistant` / `developer`; bloques `input_text`, `output_text`, `input_image` (`{type, text}`) |
| `response_item` | `custom_tool_call` | `name` (observado: `exec`), `input: str`, `status` |
| `response_item` | `function_call` | `name` (observados: `wait`, `sleep`, `request_user_input_async`, `send_message_to_user_async`), `arguments: str JSON` |
| `response_item` | `reasoning`, `*_output`, `additional_tools`, `configuration_update` | ignorar |
| `token_usage_record`, `world_state` | — | ignorar |

Los `started_at` / `completed_at` int: misma regla ms/s que en Claude.

### Prohibido abrir

`~/.codex/auth.json`, cualquier `*.sqlite*`, `thread-writer-locks/*` (ni abrirlos ni bloquearlos), `cap_sid`,
`installation_id`, `config.toml`, `memories_*`, `attachments/`. Solo se leen `session_index.jsonl` y los rollouts.

## Reglas

**Candidatas:** las sesiones del índice con `updated_at` dentro de `codex_window_hours` (default 24) o cuyo rollout
cambió dentro de esa ventana.

**Proceso vivo y pid:** procesos cuyo nombre empiece con `codex` (sin distinguir mayúsculas), o `node`/`node.exe`
con algún argumento que contenga `codex`. Para asociar proceso ↔ sesión, en este orden:
1. la línea de comando contiene el `id` de la sesión → exacto;
2. `proc.open_files()` incluye el rollout (envolver en `try`: `AccessDenied` es normal) → exacto;
3. si hay procesos de Codex vivos pero no se pudo asociar: la sesión cuenta como viva si su rollout cambió hace menos
   de `codex_live_minutes` (default 120), con `via = "aprox"`; `pid` solo si hay exactamente un proceso de Codex, si
   no `None` (Enter avisa «no sé qué ventana es»);
4. sin ningún proceso de Codex → `cerrada` (oculta por defecto).

**Estado** (sesiones vivas):
- el último `task_started` no tiene un `task_complete` / `turn_aborted` posterior → `trabajando`;
- si no, pero el rollout cambió hace menos de 30 s → `trabajando` (respaldo);
- si no → `esperándote` / `inactiva` con el mismo `idle_after_minutes` de Claude.

**Hace:** desde el `task_started` abierto (trabajando) o desde el último `completed_at` (esperando); si falta, el
mtime del rollout.

**Título:** `thread_name` del índice; si falta, el pedido.

**Pedido:** el último `message` con `role == "user"` y un bloque `input_text` cuyo texto no empiece con `<`
(`<environment_context>`, `<image …>`…) ni con `# AGENTS.md` (instrucciones inyectadas). Una línea, 80 caracteres.

**Ahora:** el último `custom_tool_call` / `function_call` → `action_name = name`; objetivo: para `exec`, los primeros
60 caracteres de `input` en una línea; para `function_call`, sin objetivo. Si está esperando y después de la última
llamada hay un `output_text` del asistente → `respondió`.

**Herramienta:** columna `codex`. Aliases y redacción: los mismos de la config, aplicados igual que en Claude.

## Config nueva (con defaults; documentar en `config.example.toml`)

```toml
codex_window_hours = 24
codex_live_minutes = 120
```

## Tests (fixtures inventadas; nada del `~` real)

1. índice con id repetido → gana la última línea;
2. `task_started` abierto → trabajando; con `task_complete` o `turn_aborted` posterior → esperándote;
3. sin eventos de turno pero con mtime < 30 s → trabajando;
4. pedido: ignora `<environment_context>`, `# AGENTS.md`, `developer` e `input_image`;
5. «Ahora» para `exec` (input largo y multilínea) y para `function_call`;
6. asociación de proceso por línea de comando, por `open_files` y aproximada (psutil mockeado);
7. sin procesos de Codex → cerrada;
8. el adaptador nunca abre los archivos prohibidos (test con un home de fixtures que los contenga, espiando `open`);
9. rollout grande (≥ 5 MB) → solo se lee la cola.

## Al terminar

Commit local con el hook pasando. En el reporte, la salida de `--once --no-text` (con PID). Si en ese momento no
hay ningún Codex corriendo, decirlo: la verificación de «trabajando» la hace el orquestador con el usuario.
