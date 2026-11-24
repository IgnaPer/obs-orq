# Brief F6 — Instalador único (`ObsOrq-Setup.exe`)

**Pedido del usuario:** un solo instalador, medianamente bonito y minimalista, que genere directamente la carpeta de
la app. Sin Python ni internet en la máquina de destino. Valen las reglas de `CLAUDE.md` (nada de datos reales ni
nombres de empresa: el publicador es genérico).

## Resultado esperado

`dist/ObsOrq-Setup-<versión>.exe`: un archivo. Al ejecutarlo:
1. muestra un asistente corto, con la marca de Obs.Orq (grafito + luna naranja), en español o inglés según el sistema;
2. instala **sin pedir administrador** en `%LOCALAPPDATA%\Programs\Obs.Orq` (se puede cambiar);
3. crea el acceso en el menú Inicio, el del escritorio (opcional, marcado) y, si se elige, «Iniciar Obs.Orq con
   Windows» (opcional, desmarcado);
4. termina con «Abrir Obs.Orq» marcado;
5. se desinstala desde Configuración → Aplicaciones. La desinstalación borra la carpeta de la app y deja
   `%APPDATA%\orqobs` (config y preferencias del usuario), y eso se documenta.

## Construcción

1. **PyInstaller en modo onedir** (no onefile: onefile se descomprime en temp en cada arranque, tarda más y dispara
   antivirus). Dentro del instalador queda una carpeta con:
   - `Obs.Orq.exe`: ventana, sin consola, con `assets/orqobs.ico` embebido. Abre el dashboard;
   - si es viable en el mismo onedir, `orqobs.exe` de consola para `--tui` / `--once` (sirve también para verificar).
   Incluí `src/orqobs/web/` (con las fuentes) y lo que necesiten pywebview y pythonnet (`collect_all`, hooks).
   PyInstaller va como extra de desarrollo (`build`), no como dependencia de la app.
2. **Inno Setup 6** (`installer/obsorq.iss`):
   - `PrivilegesRequired=lowest`, `WizardStyle=modern`, `AppId` con un GUID fijo, `AppPublisher` genérico
     («Obs.Orq contributors»), `AppVersion` tomado de `pyproject.toml`;
   - asistente mínimo: bienvenida con la imagen de marca → carpeta y opciones → instalación → final. Sin página de
     grupo de programas (`DisableProgramGroupPage=yes`) y sin página «Listo para instalar» (`DisableReadyPage=yes`);
   - idiomas: español e inglés con los `.isl` que trae el compilador;
   - accesos (`[Icons]`) con `AppUserModelID: "ObsOrq.Dashboard"`, el mismo que usa la app, para que la barra de
     tareas muestre la luna también al fijar el acceso;
   - `AppMutex=Local\ObsOrq.Dashboard`: si la app está abierta, el instalador o el desinstalador piden cerrarla;
   - `SetupIconFile` y `UninstallDisplayIcon` con la luna;
   - WebView2: Windows 11 lo trae. Si no está instalado (detectarlo por registro), mostrar un aviso con el enlace de
     descarga, sin empaquetarlo;
   - compresión `lzma2/ultra64`, `SolidCompression=yes`.
3. **Arte del asistente:** `tools/make_installer_art.py` (Pillow, solo en desarrollo) genera la imagen grande y la chica
   del asistente con la paleta del dashboard (grafito `#0b0c0f` / `#121419`, naranja de la luna, texto claro). Mirá en
   la documentación de Inno los tamaños exactos y sus variantes de alta resolución: el usuario usa 150 %, así que
   incluí las variantes escaladas. Minimalista: la luna, «Obs.Orq», el subtítulo y nada más.
4. **Script de build:** `tools/build_installer.ps1` corre PyInstaller, genera el arte y llama a `ISCC.exe`. Si Inno
   Setup no está instalado, indica cómo instalarlo (`winget install -e --id JRSoftware.InnoSetup --scope user`).
   `build/` y `dist/` en `.gitignore`.

**Instalar Inno Setup en esta máquina es un cambio de sistema:** antes de hacerlo, pedile permiso al usuario en tu
ventana.

## Verificación (sin tocar la instalación de desarrollo del usuario)

1. El build termina y reporta el tamaño del setup.
2. El `orqobs.exe` (o el equivalente) de `dist/` corre `--once --no-text` y lista las sesiones reales.
3. Instalación silenciosa en una carpeta de prueba:
   `ObsOrq-Setup-*.exe /VERYSILENT /SUPPRESSMSGBOXES /DIR="<carpeta de prueba>" /TASKS=""`. Después correr el exe de
   consola instalado con `--once --no-text`, y desinstalar en silencio (`unins000.exe /VERYSILENT`). Comprobá que no
   queden la carpeta ni los accesos, y que `%APPDATA%\orqobs` siga intacto.
4. Pantallas del asistente: abrilo **una vez** en modo interactivo, capturá cada página con PrintWindow y cancelá antes
   de instalar. Avisale al usuario antes, porque la ventana del asistente aparece en pantalla.
5. La ventana del `Obs.Orq.exe` instalado, en la barra de tareas, muestra la luna. Ojo: con el dashboard de desarrollo
   abierto, la guarda de instancia única solo lo va a traer al frente. Para probar la GUI instalada, pedile al usuario
   que cierre el dashboard abierto.
6. pytest sigue en verde, el hook pasa y `check_leaks --all` sale limpio. El `.iss` y el arte no nombran empresas ni
   personas.

## Documentación

README: sección «Instalar» con el setup como camino principal. `instalar.bat` queda como instalación para desarrollo.

## Al terminar

Commits por bloque. Reportale a la sesión orquestadora: tamaño del setup, rutas de las capturas del asistente (locales,
fuera del repo), resultado de la instalación y desinstalación silenciosas, y cualquier problema de PyInstaller con
pywebview o pythonnet.
