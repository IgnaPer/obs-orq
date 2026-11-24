# Obs.Orq — Observabilidad en orquestación de IA

Monitor de terminal (Textual), **solo lectura**, que muestra qué sesiones locales de IA están vivas y qué está
haciendo cada una. Soporta Claude Code y Codex.

## Qué lee y qué no

- Codex: lee solo `~/.codex/session_index.jsonl` y los `rollout-*.jsonl` de `~/.codex/sessions/` (cola del archivo).
  Nunca abre `auth.json`, `*.sqlite*`, `thread-writer-locks`, `config.toml` ni otros archivos de credenciales.
- Lee `~/.claude/sessions/<pid>.json` (registro de procesos vivos) y la cola de
  `~/.claude/projects/*/<sessionId>.jsonl` (transcripts).
- Todo se abre en modo lectura; nunca escribe, renombra, borra ni bloquea archivos de `~/.claude` ni `~/.codex`.
- **No** lee archivos `*.key`, `auth.json` ni nada parecido a credenciales, ni los identificadores de cuenta de los
  transcripts.
- No envía mensajes, no usa sockets, stdin ni señales sobre las sesiones, y no usa la red.

## Privacidad

- Tecla `p` (o `privacy_mode = true`): oculta Pedido y Ahora, útil al compartir pantalla.
- `[redact]` en la config aplica expresiones regulares al título, pedido y acción antes de mostrarlos.
- `python -m orqobs --once --no-text` imprime solo herramienta, id corto, estado, hace y nombre de acción.
- El repo no contiene datos personales: lo personal vive en la config local.

## Instalar

Camino principal (Windows, sin Python ni internet en el equipo de destino): ejecutar `ObsOrq-Setup-<versión>.exe`.
Instala sin administrador en `%LOCALAPPDATA%\Programs\Obs.Orq` (se puede cambiar), crea el acceso en el menú Inicio y,
a elección, en el Escritorio y «Iniciar con Windows». Incluye `Obs.Orq.exe` (dashboard) y `orqobs.exe` (consola:
`--tui`, `--once`). Se desinstala desde Configuración → Aplicaciones; la desinstalación borra la carpeta de la app y
**deja** `%APPDATA%\orqobs` (configuración y preferencias). El dashboard necesita WebView2 (Windows 11 lo trae); si
falta, el asistente avisa dónde descargarlo.

Para generar el setup: `powershell -ExecutionPolicy Bypass -File toolsuild_installer.ps1` (PyInstaller + Inno Setup 6;
`winget install -e --id JRSoftware.InnoSetup --scope user`). Sale en `dist\`.

## Cómo correr (desarrollo)

Instalación para desarrollo (Windows): ejecutar `instalar.bat`. Busca Python (o lo instala con winget), crea `.venv`,
instala las dependencias y deja un acceso directo con icono en el Escritorio.

```
observar.bat                          # crea .venv la primera vez y abre el monitor
python -m orqobs                      # dashboard de escritorio (ventana, sin consola con pythonw)
python -m orqobs --tui                # TUI de terminal
python -m orqobs --once               # tabla en texto
python -m orqobs --once --no-text     # sin títulos, alias, rutas ni pedidos
python -m orqobs --config RUTA --home RUTA
python -m pytest
```

Acceso directo con icono en el Escritorio: `powershell -ExecutionPolicy Bypass -File tools\crear_acceso_directo.ps1`
(el icono es `assets/orqobs.ico`; se regenera con `tools/make_icon.py`, que necesita Pillow solo para eso).

Dashboard (pywebview, WebView2): ventana nativa en modo oscuro con resumen, tabla de sesiones, línea de tiempo y
eventos; selector ES/EN, privacidad, compacto, cerradas y siempre visible. Clic en una fila (o Enter / botón) trae su
ventana al frente. Sin servidor ni puerto y sin red: las fuentes (Inter, IBM Plex Mono, licencia OFL) van
empaquetadas. Con privacidad activa el pedido y el objetivo ni siquiera cruzan el puente hacia la página. El
historial (línea de tiempo, eventos, sparklines) vive en memoria desde que se abre la app.

Preferencias: `prefs.json` en la carpeta de config (`%APPDATA%\orqobs\`), el único archivo que escribe la app.
`wait_alert_minutes` en `config.toml` define el umbral naranja de «Espera máxima».

Teclas de la TUI: `q` salir, `r` refrescar, `c` mostrar/ocultar cerradas, `p` modo privacidad, `enter` traer al frente la
ventana de la sesión seleccionada.

### Enter: traer la ventana al frente (única acción de la app)

Es lo único que la app hace sobre una sesión: trae su ventana a primer plano, sin escribirle ni enviarle teclas o
entrada. Corre en un proceso auxiliar sin consola (`python -m orqobs.focus <pid> [--dry-run]`, solo Windows, solo
`ctypes` y `psutil`). `--dry-run` resuelve la ventana y la reporta sin tocarla.

Limitación conocida: si la sesión está en una pestaña no activa de Windows Terminal, se trae la ventana pero no se
cambia de pestaña.

## Configuración

Ruta: `%APPDATA%\orqobs\config.toml` (Windows) o `$XDG_CONFIG_HOME/orqobs/config.toml` /
`~/.config/orqobs/config.toml`; `--config` la reemplaza. Sin archivo se usan los valores por defecto.
Ver `config.example.toml`.

## Desarrollo

Hook de fugas: `git config core.hooksPath .githooks`. `python tools/check_leaks.py --all` revisa todo lo versionado.
Una lista local de términos (`blocklist.txt` junto a la config) se usa solo en el hook y no se imprime.

Licencia MIT.
