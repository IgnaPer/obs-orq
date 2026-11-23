# Brief F5 — Front de escritorio (dashboard aprobado)

**Referencia visual aprobada por el usuario:** `docs/mockup/dashboard.html` (versión 4). Reproducila con fidelidad:
tokens de color, layout, tipografía, textos ES/EN y comportamiento. Los datos del mockup son simulados; en la app
vienen de los adaptadores reales. Las reglas de `CLAUDE.md` siguen valiendo, con el cambio de «Escritura permitida».

## Tecnología

- **pywebview** (WebView2 en Windows): ventana nativa con marco normal, título `Obs.Orq`, ícono
  `assets/orqobs.ico`, tamaño inicial 1440×900, mínimo 1000×640, redimensionable.
- **Puente sin servidor:** `js_api` de pywebview. Sin servidor HTTP ni puerto abierto. Métodos sugeridos:
  - `snapshot()` → sesiones (tool, clave, pid, título, alias, estado, desde, pedido, acción, objetivo), historial
    reciente para la línea de tiempo, últimos eventos y la serie de acciones por minuto;
  - `focus(clave)` → resultado del auxiliar (reusa `launch_focus`); con una sesión cerrada no lanza nada;
  - `prefs()` / `set_pref(nombre, valor)` → idioma, privacidad, compacto, cerradas, siempre visible.
- **Estáticos** en `src/orqobs/web/` (por ejemplo `index.html`, `app.css`, `app.js`), incluidos como package-data.
- **Sin red en tiempo de ejecución:** sacá el link a Google Fonts. Empaquetá Inter e IBM Plex Mono en woff2 (licencia
  OFL, con su archivo de licencia) en `src/orqobs/web/fonts/`; si no podés traerlas, usá la pila de respaldo
  (`Segoe UI` / `Consolas`). Decidilo y reportalo.
- **Dependencia nueva:** `pywebview`. Verificá que instale y abra en Python 3.13 sobre Windows. Si su backend falla (por
  ejemplo por `pythonnet`), reportalo antes de buscar alternativas.

## Qué dato real hay detrás de cada elemento

- **Estados:** el mismo mapeo que la TUI (trabajando / corriendo comando / esperándote / inactiva / cerrada).
- **Tabla:** las columnas del mockup, con el mismo orden de filas que la TUI.
- **Historial** (línea de tiempo, eventos, sparklines): buffer en memoria desde que se abrió la app. No se persiste y no
  se reconstruye desde los transcripts. Si todavía no hay 30 min de historia, se muestra lo que hay y el subtítulo
  del panel lo dice («desde las HH:MM» / «since HH:MM»).
- **Acciones / min:** acciones nuevas observadas por minuto (cambio de acción u objetivo entre refrescos). El subtítulo
  tiene que describir eso con verdad en ES y EN.
- **Cerradas:** el subtítulo del mockup dice «últimas 24 h». Si con los datos reales no se puede afirmar eso, cambialo
  por algo verdadero (por ejemplo «detectadas en esta corrida» / «seen this run»).
- **Espera máxima:** umbral configurable en `config.toml` (`wait_alert_minutes`, default 5) y documentado en
  `config.example.toml`.
- **Privacidad:** con privacidad activa, el puente **no manda** pedido ni objetivo al JS (se filtra en Python), no
  alcanza con ocultarlos en pantalla. La redacción de la config se aplica antes de cruzar el puente.
- **Foco:** clic en la fila, Enter sobre la fila o el botón de la fila → `focus`. El aviso muestra el resultado (éxito
  o error) en el idioma elegido.
- **Siempre visible:** `window.on_top`; por defecto **apagado**.
- **Ajustes:** abre la carpeta de config local en el Explorador (o muestra su ruta).
- **Idioma:** selector ES/EN arriba a la derecha, como en el mockup; se guarda en las preferencias; por defecto ES.
  Todas las cadenas en un único diccionario con las mismas claves en los dos idiomas. El contenido de las sesiones
  (títulos, pedidos) no se traduce.

## Escritura permitida (cambio de regla)

La app puede escribir **solo** `prefs.json` dentro de su directorio de config (`%APPDATA%\orqobs\` o equivalente).
Nada más, y nunca en `~/.claude` ni `~/.codex`. Agregá esa línea a la regla 1 de `CLAUDE.md` y `AGENTS.md`.
`prefs.json` corrupto o ilegible → defaults, sin romper.

## Arranque

- `python -m orqobs` abre el dashboard. `--tui` abre la TUI de siempre. `--once` sigue igual.
- El acceso directo `Obs.Orq` y `observar.bat` abren el dashboard **sin dejar una consola abierta** (`pythonw` o
  `start`). `observar.bat --tui` mantiene la TUI.
- Ajustá `instalar.bat` y `tools/crear_acceso_directo.ps1` si hace falta.

## Tests (sin abrir ventanas)

1. Paridad de claves ES/EN del diccionario.
2. `snapshot()` con privacidad activa no incluye pedido ni objetivo.
3. Historial: un cambio de estado genera un evento y un segmento; el buffer recorta a 30 min.
4. `focus` sobre una sesión cerrada no lanza el auxiliar.
5. Preferencias: se guardan solo en el directorio de config; archivo corrupto → defaults.
6. Ningún archivo de `src/orqobs/web/` referencia hosts externos (`http://` o `https://`).
7. La TUI y `--once` siguen pasando sus tests.

## Al terminar

Commits por bloque, con el hook pasando. Abrí el dashboard **una vez** al final para que el usuario lo vea, y
reportale a la sesión orquestadora: commits, pytest, la decisión sobre las fuentes, si pywebview instaló sin
problemas, y cualquier texto del mockup que hayas cambiado para que diga la verdad con datos reales.
