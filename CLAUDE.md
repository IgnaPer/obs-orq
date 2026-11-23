# Orquestador de Observabilidad — instrucciones para agentes

Monitor de terminal, **solo lectura**, de las sesiones locales de IA (Claude Code en F1; Codex en F2).
El repo está pensado para publicarse: el código es genérico y todo lo personal vive en la config local.

## Reglas duras

1. **Solo lectura** sobre `~/.claude` y `~/.codex`: abrir siempre en modo lectura; jamás escribir, renombrar,
   borrar ni bloquear archivos ahí. **No leer** `*.key`, `auth.json` ni nada que parezca credencial.
   **Única escritura permitida de la app:** `prefs.json` dentro de su propio directorio de config
   (`%APPDATA%\orqobs\` o equivalente), nunca en `~/.claude` ni `~/.codex`. `prefs.json` ilegible → defaults.
   (El motor WebView2 de la ventana mantiene su propia caché; no es una escritura de la app.)
2. **No interrumpir sesiones:** nada de mensajes, sockets (`messagingSocketPath`), stdin, señales ni hooks que
   bloqueen. La app observa; la **única** acción permitida es traer al frente la ventana de una sesión cuando el
   usuario lo pide (Enter o clic sobre la fila/tarjeta), sin escribirle, sin enviarle teclas ni entrada (ver `docs/BRIEF_F1b_foco.md`).
3. **Sin datos reales en el repo:** fixtures inventadas; sin rutas absolutas con nombres de usuario, hosts, IPs
   privadas, nombres de empresas ni contenido copiado de transcripts reales. Para verificar contra sesiones reales
   usar `--once --no-text` y no copiar a archivos del repo ninguna salida que tenga texto de sesiones.
4. **Lo personal va en la config local** (`%APPDATA%\orqobs\config.toml`), nunca en el repo; el repo trae
   `config.example.toml`.
5. `Orquestador de Observabilidad.bat` es el lanzador personal de Claude en esta carpeta: **no tocarlo** (va en
   `.gitignore`).
6. Git: commits locales sí, con el hook `.githooks/pre-commit` pasando (nunca `--no-verify`). **Nunca** agregar un
   remoto ni hacer push.
7. Los formatos de `~/.claude` y `~/.codex` **no están documentados** y cambian con las versiones: todo el parseo
   vive en `src/orqobs/adapters/`, tolera líneas cortadas y tipos desconocidos, y nunca lee entero un archivo grande.

## Comandos

- `observar.bat` — crea `.venv` si falta y abre el monitor
- `python -m orqobs --once --no-text` — foto sin texto de sesiones (para verificar)
- `python -m pytest` — tests
- Diseño y alcance vigentes: `docs/BRIEF_F0_F1.md`
