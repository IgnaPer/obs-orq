# Brief F1b — Enter trae al frente la ventana de la sesión

**Pedido del usuario:** en la TUI, al moverse con las flechas y apretar Enter sobre una fila, la ventana de esa
sesión pasa a primer plano.

## Diseño

### Proceso auxiliar (para no tocar la consola de la TUI)

- Módulo nuevo `src/orqobs/focus.py`, solo Windows. En otros sistemas devuelve `no soportado` y no hace nada.
- Se ejecuta como `python -m orqobs.focus <pid> [--dry-run]`, lanzado desde la TUI con
  `subprocess.run([...], creationflags=DETACHED_PROCESS, capture_output=True, timeout=5)`. El auxiliar arranca
  **sin consola** propia; por eso puede adjuntarse a la de la sesión sin desarmar la de la TUI.
- Resultado: una línea JSON por stdout `{ok, hwnd, cls, via, visible, error}` y código de salida 0/1.
- Solo `ctypes` (user32/kernel32) y `psutil`: ninguna dependencia nueva.

### Resolución de la ventana

1. `AttachConsole(pid)` → `GetConsoleWindow()` → `FreeConsole()` **inmediatamente**. Mientras está adjunto no
   escribe, no lee entrada y no genera eventos.
2. Si esa ventana no es visible (Windows Terminal / ConPTY devuelve una pseudoventana oculta): usar
   `GetWindow(hwnd, GW_OWNER)`; si no hay, `GetAncestor(hwnd, GA_ROOTOWNER)`. Clases esperadas:
   `CASCADIA_HOSTING_WINDOW_CLASS` (Windows Terminal) o `ConsoleWindowClass` (consola clásica).
   `via = "consola"`.
3. Si `AttachConsole` falla: buscar por ancestros con psutil (pid → padres) + `EnumWindows` /
   `GetWindowThreadProcessId`, y tomar la primera ventana visible de nivel superior cuyo proceso sea un ancestro.
   `via = "ancestros"` (puede ser ambiguo si varias ventanas comparten proceso: reportarlo así).

### Traer al frente

- Si `IsIconic` → `ShowWindow(SW_RESTORE)`. Después `SetForegroundWindow`.
- Si devuelve 0: `AttachThreadInput` con el hilo de la ventana que está en primer plano → `SetForegroundWindow` +
  `BringWindowToTop` → desadjuntar siempre (en `finally`). Último recurso: `SwitchToThisWindow(hwnd, True)`.
- **Prohibido** simular teclas (`keybd_event`, `SendInput`) o mandar mensajes de teclado/entrada a cualquier ventana.
- `--dry-run`: resuelve y reporta, **sin** traer nada al frente y **sin** imprimir el título de la ventana.

### Limitación conocida (documentar en el README)

Si la sesión está en una pestaña no activa de Windows Terminal, se trae la ventana pero no se cambia de pestaña.

## TUI

- Clave de fila estable (`tool:pid`) y el cursor se queda sobre la misma sesión entre refrescos; si esa sesión
  desaparece, el cursor queda en la fila más cercana.
- Enter (`DataTable.RowSelected`) → worker que corre el auxiliar; notificación breve: «Ventana al frente» o
  «No pude traer la ventana: <error>». Sesión cerrada → «La sesión está cerrada», sin lanzar el auxiliar.
- Agregar `enter` a la ayuda de teclas.
- `--once` (con y sin `--no-text`) suma una columna `PID`, para distinguir filas que comparten id de sesión.

## Tests (ningún test trae ventanas reales al frente)

1. Elección de ventana con las llamadas Win32 inyectadas o mockeadas: pseudoventana oculta → owner; consola
   clásica → la propia; `AttachConsole` falla → ancestros.
2. `FreeConsole` y el desadjuntado de `AttachThreadInput` se llaman siempre, aunque haya excepciones.
3. La TUI lanza el auxiliar con `DETACHED_PROCESS` y el pid de la fila; con una sesión cerrada no lanza nada.
4. El cursor se mantiene sobre la misma sesión entre dos refrescos con el orden cambiado.
5. En un sistema que no es Windows → `no soportado`, sin errores.
6. El código no usa `keybd_event` ni `SendInput` (test que hace grep del fuente).

## Al terminar

Commit local con el hook pasando. Reporte por `SendMessage` a la sesión orquestadora: commit, resultado de pytest,
salida de `--once --no-text` (con PID) y la salida de `python -m orqobs.focus <pid> --dry-run` para cada pid vivo.
La verificación real es **solo** con `--dry-run`: no robar el foco del usuario.
