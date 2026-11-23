# Revisión Astra F3

HEAD revisado `67e8db3a5302110f98199bae9498acd2270abc30`. La versión en disco coincide con ese HEAD tras normalizar los finales de línea. El handoff estaba sin seguimiento al comenzar.

**15 hallazgos** (7 altos, 6 medios y 2 bajos). Se verificaron con fixtures inventadas, procesos simulados, una TUI sin terminal interactiva y un lanzador con la instalación simulada. Todas las invocaciones de foco se interceptaron.

## Hallazgos

| ID | Severidad | Condición | Archivo:línea | Síntoma | Prueba | Confianza |
| --- | --- | --- | --- | --- | --- | --- |
| A01 | Alta | I3 | `src/orqobs/tui.py:128` | Un clic en la tabla inicia el auxiliar de foco. | `test_A01_click_on_row_does_not_request_focus` | Alta |
| A02 | Alta | I5, I3 | `src/orqobs/adapters/claude.py:226` | Un proceso ajeno con un PID reutilizado mantiene viva una sesión de Claude y queda disponible para el foco. | `test_A02_claude_pid_reused_by_another_process` | Alta |
| A03 | Alta | I4 | `src/orqobs/adapters/codex.py:180`, `src/orqobs/__main__.py:32` | Una carga con tipo inesperado vacía la salida de Codex, incluidas las sesiones sanas. | `test_A03_codex_malformed_payload_does_not_hide_sessions` | Alta |
| A04 | Alta | I4 | `src/orqobs/adapters/claude.py:179`, `src/orqobs/__main__.py:32` | El borrado de un transcript entre el listado y el stat oculta todas las sesiones de Claude. | `test_A04_claude_transcript_disappears_after_glob` | Alta |
| A05 | Alta | I4, I5 | `src/orqobs/tui.py:21`, `src/orqobs/tui.py:106`, `src/orqobs/adapters/codex.py:266` | Dos sesiones Codex con el mismo PID producen una clave duplicada y tumban la TUI. | `test_A05_codex_two_sessions_with_same_pid_render_as_two_rows` | Alta |
| A06 | Alta | I9 | `tools/check_leaks.py:35` | El control del índice acepta rutas Windows con nombre de usuario. | `test_A06_leak_hook_rejects_staged_windows_user_path` | Alta |
| A07 | Alta | I6 | `src/orqobs/adapters/claude.py:79` | «Ahora» incorpora credenciales y puerto de una URL. | `test_A07_claude_url_action_contains_only_hostname` | Alta |
| A08 | Media | I8 | `src/orqobs/adapters/claude.py:249`, `src/orqobs/adapters/codex.py:300`, `src/orqobs/view.py:56` | El nombre de la acción elude la redacción configurada. | `test_A08_action_name_redacted_in_cli` | Alta |
| A09 | Media | I8 | `src/orqobs/config.py:70` | Una configuración con bytes inválidos para UTF-8 aborta el inicio. | `test_A09_non_utf8_config_keeps_cli_available` | Alta |
| A10 | Media | I12 | `src/orqobs/adapters/codex.py:197`, `src/orqobs/adapters/codex.py:266` | Un `app-server` huérfano mantiene viva una sesión y le asigna su PID. | `test_A10_codex_orphan_app_server_is_not_interactive` | Alta |
| A11 | Media | I11 | `src/orqobs/adapters/codex.py:243`, `src/orqobs/adapters/codex.py:262` | El refresco consulta los archivos abiertos de cada proceso por cada sesión sin asociación exacta. | `test_A11_open_files_is_shared_across_rollouts_in_each_refresh` | Alta |
| A12 | Media | I5 | `src/orqobs/adapters/codex.py:177`, `src/orqobs/tailread.py:52` | Un turno abierto fuera de la ventana inicial se muestra como «esperándote». | `test_A12_codex_open_task_before_initial_tail_is_still_working` | Alta |
| A13 | Media | I5 | `src/orqobs/adapters/codex.py:139`, `src/orqobs/adapters/codex.py:221` | Un rollout con escritura reciente se omite si su carpeta y su entrada de índice quedaron antiguas. | `test_A13_recent_rollout_in_old_folder_remains_candidate` | Alta |
| A14 | Baja | I10 | `observar.bat:13` | Cuando falla la instalación, una invocación directa desde `cmd /c` devuelve éxito. | `test_A14_launcher_propagates_failed_install_to_cmd` | Alta |
| A15 | Baja | I2 | `src/orqobs/tailread.py:37`, `src/orqobs/adapters/claude.py:190` | El lector deserializa identificadores de cuenta en registros `session-owner` antes de descartarlos. | `test_A15_claude_session_owner_id_is_not_deserialized` | Alta |

## Escenarios reproducidos

**A01.** Con una fila activa, un clic de ratón sobre la primera fila emite `RowSelected`. El espía registra una llamada a `launch_focus(21)`. El contrato reserva esa acción para Enter.

**A02.** Un registro `busy` contiene un `procStart` numérico y un `startedAt` en milisegundos de una hora antes. El PID figura vivo y el proceso simulado es un editor creado una hora después de esos tiempos. La sesión queda «trabajando» porque se verifica únicamente la existencia del PID. Enter podría resolver la ventana del proceso que lo reutilizó.

**A03.** Dos rollouts candidatos incluyen uno de más de 256 KiB con `turn_context`, un `response_item` cuyo `payload` es una lista no vacía y un pedido válido posterior. El criterio de fin de lectura pasa la lista a `_prompt_from`, que intenta usar `.get`. `--once --no-text` termina con código 0 y cero filas de Codex. El worker de la TUI aplica la misma captura por adaptador.

**A04.** Hay dos registros. El listado devuelve un transcript que se borra inmediatamente después. El `getmtime` usado para elegir transcript levanta `FileNotFoundError` y `--once --no-text` imprime cero filas de Claude. La segunda sesión sigue teniendo tanto registro como transcript.

**A05.** Un proceso Codex se asocia de forma exacta con un rollout y de forma aproximada con otro reciente. Ambos quedan con PID 21. El primer refresco de la TUI intenta insertar dos filas con clave `codex:21` y Textual termina el worker con `WorkerFailed` causado por `DuplicateKey`.

**A06.** El índice de un repositorio temporal contiene una ruta Windows de perfil de usuario inventada en un archivo con espacios y Unicode en el nombre. El archivo en disco tiene texto inocuo. El patrón usa `\+` en los separadores, que coincide con un signo más literal. El chequeo devuelve 0 y solo emite el aviso de que falta la blocklist.

**A07.** Una acción `WebFetch` usa una URL con usuario, contraseña inventada, puerto y ruta. Con una lista de redacción vacía, `action_target` conserva todo lo que hay entre el esquema y la ruta, incluidas las credenciales. El contrato del campo pide guardar solo `example.com`.

**A08.** Una configuración válida incluye el patrón `MARCADEMO` y el transcript contiene una herramienta llamada `Tool-MARCADEMO`. `--once` imprime el nombre íntegro en «Ahora». La redacción se invoca para el objetivo de la acción y se omite para el nombre. Se reprodujo en Claude. El constructor de Codex tiene la misma omisión por inspección.

**A09.** Un TOML por lo demás válido contiene el byte `0xff` dentro de un alias. `tomllib.load` lanza `UnicodeDecodeError` y el CLI aborta antes de mostrar una sesión válida. Un error de sintaxis TOML corriente sí activa los valores por defecto.

**A10.** El único proceso detectado es `codex.exe app-server` sin el ID de sesión en la línea de comando y sin rollouts abiertos. Un rollout cuyo turno terminó tiene un mtime de hace 60 segundos. El adaptador devuelve «esperándote» con PID 21 por asociación aproximada. La prueba simula el caso de un servidor remanente tras el cierre de la sesión interactiva.

**A11.** Veinte rollouts de más de 5 MiB, tres procesos y `open_files` simulado con `PermissionError` generan 60 consultas al refrescar en frío y otras 60 en caliente. La segunda pasada lee cero bytes de los rollouts. La relación actual es 20 por 3. Una consulta por proceso alcanzaría para comparar todos los rollouts del refresco.

**A12.** Un `task_started` sin evento de cierre precede a una línea de 300 000 caracteres, seguida de un contexto y un pedido. El rollout se modificó hace 60 segundos. Contexto y pedido satisfacen el criterio de fin a 256 KiB, aunque el inicio de turno queda dentro de los 512 KiB que se podrían leer al crecer la ventana. El resultado es «esperándote».

**A13.** El rollout vive en una carpeta de hace cuatro días y su entrada en el índice tiene la misma antigüedad. El archivo se modificó hace un minuto. Con la ventana de 24 h y un proceso que contiene el ID, `sessions()` devuelve una lista vacía. El criterio de mtime solo se aplica a rutas ya descubiertas en carpetas recientes.

**A14.** Se ejecuta el batch mediante `cmd.exe /d /s /c` desde otro directorio, con una ruta absoluta que contiene espacios y un intérprete sustituto que devuelve un código de fallo. El marcador sigue ausente, pero el proceso externo devuelve 0. Con una instalación simulada que devuelve 9, se observó también que un batch envolvente con `call` recibe 1. El siguiente arranque, con una instalación simulada correcta, crea el marcador y propaga el 7 del monitor.

**A15.** Un transcript incluye un `session-owner` con un ID de cuenta inventado y luego un pedido válido. El espía de `json.loads` observa el ID materializado en el diccionario del primer registro. El adaptador descarta ese registro después de la deserialización. El ID jamás salió a la tabla durante la prueba.

## Revisado sin hallazgos

| Condición | Alcance y resultado de la comprobación |
| --- | --- |
| I1 | Inspección de las llamadas de E/S en adaptadores, CLI, configuración y foco. Los spies de la suite comprobaron `rb` en las lecturas de registros, índice y rollouts de prueba. No se encontró una ruta de escritura, renombrado, borrado o bloqueo por el monitor sobre las raíces de sesión. |
| I2 | Las pruebas de exclusión espían aperturas en raíces inventadas con los nombres prohibidos. Solo se abrieron los registros, el índice y los transcripts esperados. La deserialización de `session-owner` quedó en A15. |
| I3 | Se inspeccionaron las llamadas Win32 y pasaron las pruebas con mocks de selección, `--dry-run`, `FreeConsole` y desenganche de `AttachThreadInput` tras excepciones. También pasaron los casos de Enter en sesión viva y cerrada. Los mocks sustituyeron todo contacto con ventanas. |
| I4 | Pasaron los casos de JSON inválido, última línea cortada, tipos desconocidos, tiempos en ms y s y fallback ante campo ausente. Se simularon permisos de lectura denegados en ambos adaptadores. Se comprobó con archivos de más de 5 MiB que la ventana máxima de lectura queda en 4 MiB, con ventanas sucesivas superpuestas. |
| I5 | Pasaron los estados de Claude, el caso de PID muerto, los umbrales de inactividad, `task_started` en la cola inicial, `task_complete`, `turn_aborted` y el respaldo de 30 s. |
| I6 | Pasaron los filtros de Claude para `isMeta`, sidechain, `tool_result` y texto que empieza con `<`, y los de Codex para `# AGENTS.md`, mensajes de desarrollo e imágenes. Con Unicode, emoji y salto de línea se observaron 80 caracteres para el pedido y 60 para un objetivo `exec`. También se probaron `content` con un número e `input` con una lista. |
| I7 | Se verificaron las seis columnas del modo `--once --no-text` y la ausencia de título, alias, cwd, pedido y objetivo con valores distintos de prueba. La inclusión del nombre de acción es parte del contrato. Su redacción se revisó en A08. |
| I8 | Pasaron la redacción de título, pedido y objetivo por inspección de sus llamadas y las pruebas de la suite, la expresión inválida `[` junto a una expresión válida, el TOML con error de sintaxis y los alias de prefijo con separador, mayúsculas y elección del prefijo más largo. |
| I9 | `--all` pasó contra el índice original con blocklist ausente simulada y emitió el aviso. En un índice temporal se detectaron 12 coincidencias de prueba con espacios y Unicode en la ruta. Se revisó que el texto de la blocklist quede fuera del aviso y que invertir índice y disco cambie el resultado. Se ejecutó el hook `sh` en el repositorio temporal. |
| I10 | Con `cmd.exe`, una ruta absoluta con espacios y módulos de instalación y monitor simulados, se comprobó el reintento sin marcador tras fallar y la propagación del código del monitor. Se inspeccionó el fallback de creación de `.venv`. En la prueba dinámica se suministró el intérprete del entorno simulado. |
| I11 | La UI procesó `p` con el worker detenido en un `open_files` simulado y mostró 20 filas al liberarlo. Una medición de referencia con mocks dio 6,6 ms y 5 MiB de lecturas en frío, y 1,4 ms y cero lecturas en caliente. Estos tiempos corresponden a los fixtures y excluyen la latencia real de `open_files`. |
| I12 | Las pruebas de asociación exacta por línea de comando y archivos abiertos pasaron, igual que el estado «cerrada» en ausencia total de procesos Codex. El caso del servidor remanente quedó en A10. |

## SHA256

Se calcularon sobre los bytes del blob en HEAD y sobre los bytes leídos del árbol de trabajo. Las diferencias en archivos versionados corresponden a CRLF en disco. Se incluyó todo lo versionado porque el chequeo `--all` cubrió el índice completo.

| Archivo | SHA256 de HEAD | SHA256 en disco |
| --- | --- | --- |
| .gitattributes | 0c99f800da994c857e4cde6835f2f4fbf941f8ce94463492f3aacda94def27e6 | 0c99f800da994c857e4cde6835f2f4fbf941f8ce94463492f3aacda94def27e6 |
| .githooks/pre-commit | 8bd120768cf129857208c844489029a59ba591e0140211aa151dfd020ee4816b | 8bd120768cf129857208c844489029a59ba591e0140211aa151dfd020ee4816b |
| .gitignore | 483f9feab0bf93a49e66a6df270732b4fd71313ee9fb69a9a5a06679a2b46f87 | 483f9feab0bf93a49e66a6df270732b4fd71313ee9fb69a9a5a06679a2b46f87 |
| AGENTS.md | e1b780c40ccc4a4f32646f8f4068108f15d1b8183360ff217778d7b42dd84775 | e1b780c40ccc4a4f32646f8f4068108f15d1b8183360ff217778d7b42dd84775 |
| CLAUDE.md | 8a03d86827175b48918ad0499995c3c02115a8c0f553b983f750723e51eb1c96 | 8a03d86827175b48918ad0499995c3c02115a8c0f553b983f750723e51eb1c96 |
| LICENSE | d013211551c88e62009ce4c7f9b4b119c91496d43370a1f857fe5128cceed7e7 | d013211551c88e62009ce4c7f9b4b119c91496d43370a1f857fe5128cceed7e7 |
| README.md | 1e3e485843c076e1eb0c9a07cff3c445d8a067b893f7fe85eb52e72690eb7140 | c0d281da16d88422288b11fded25360bdbbb8ef2b42261a081a36f1bb4d2a8d3 |
| config.example.toml | cee15ce9d87f3f2e0028fe1a8ca7eae600f7953c07311af052d7bc3b753aa577 | f53dabd99ccaa7d821f89d642d43f7b4621e88a0988178d40a1de397e57dd3da |
| docs/BRIEF_F0_F1.md | 619fc38723928230bfb5e82d31e73819a49322ec7cc16e9da5abb4d5df482806 | 619fc38723928230bfb5e82d31e73819a49322ec7cc16e9da5abb4d5df482806 |
| docs/BRIEF_F1b_foco.md | d07f37fad0cf19dbc89adb805454e2ffd4b504af71c6bf320fba6932de1283dd | d07f37fad0cf19dbc89adb805454e2ffd4b504af71c6bf320fba6932de1283dd |
| docs/BRIEF_F2_codex.md | c4d29fe659c9d4bb313396ca5ef561bd19bc74f0339855fab0d2311f3cba12dd | c4d29fe659c9d4bb313396ca5ef561bd19bc74f0339855fab0d2311f3cba12dd |
| docs/HANDOFF_ASTRA_F3.md | — | 3b6e333793fc15a5a265568d1bfc8dfee9615c5e327cb6ec77592c5cf6ded508 |
| observar.bat | bae05ca09aa2308091d4f0141d94471ef14916933d2be5d6757d7d5439e50747 | 3067e0ea40c5ffab9108cb51e9082267a375636067627a78a400e9efb1b68a3c |
| pyproject.toml | 822ea31579638d929b95ea425b5fd3383e5ea707dfb0ee150e9fd67ee50d6699 | 822ea31579638d929b95ea425b5fd3383e5ea707dfb0ee150e9fd67ee50d6699 |
| src/orqobs/__init__.py | 8e8ca2754319ca52b93a10f6ccba3ecc4ca9b58811d7a3e2ffeed8a73b050573 | 8e8ca2754319ca52b93a10f6ccba3ecc4ca9b58811d7a3e2ffeed8a73b050573 |
| src/orqobs/__main__.py | 2d9cd845bef4d3ace1fe0bfa86196d8c760c712af26e0fbc3f7380ccc6af64ed | 678d6a8aabafe58d16de9125b15aa5b3219cde9a61874e63d4a257ed75b20986 |
| src/orqobs/adapters/__init__.py | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |
| src/orqobs/adapters/base.py | 44cd3b2f2c7aa4236204efd9dcd0c9cf888bd9dfc62f93e8d69d193665483bec | 44cd3b2f2c7aa4236204efd9dcd0c9cf888bd9dfc62f93e8d69d193665483bec |
| src/orqobs/adapters/claude.py | b2a85d0d63b6c03903359a80b86964cbc0fd1ab6457a2ab2168888f2dae57f9f | b2a85d0d63b6c03903359a80b86964cbc0fd1ab6457a2ab2168888f2dae57f9f |
| src/orqobs/adapters/codex.py | b87ea8ee2e9c0a25cac33a8e5418bbc4a1a9b79a41ae96f0d5fcefeb8de20f47 | f2630fc9f119f84917eb37a5f4ded201adb1dc9869438d07c81224739440f3bc |
| src/orqobs/config.py | 08bc12fb753c70b4dfce73ba7c18f234e2e9f96ffc484899951f47d399893ac0 | bd837c24c42cbecb4b28be5cb5663b359f2f79a5810a42051f6eac01cc9329ee |
| src/orqobs/focus.py | dcce82e5a74808188dd441e66cf5c705587e2d5bdf6ab31ae49cdd9ced0dc01a | 8602a9dac23f2bb5ecc07de1bc30e6ad9f6884cc42d8a110400691be5285d39f |
| src/orqobs/model.py | 3cb8c6e038dd012f8b355073f660e75036c87a389a05c7d669090f7596ac44ca | f74f75fcaeed96c480da105ef2bbe08726c78ddc63ddb760eed93b9809dcfb60 |
| src/orqobs/tailread.py | 76fefe2815b0ac32e4e2e46a5baeee75fd8f697e958678f0c03a4eb448a7dc64 | 76fefe2815b0ac32e4e2e46a5baeee75fd8f697e958678f0c03a4eb448a7dc64 |
| src/orqobs/tui.py | ab87f20782b930f0a39f536498d9bd03a4776d439ce179ddcf806af74cda174a | ab87f20782b930f0a39f536498d9bd03a4776d439ce179ddcf806af74cda174a |
| src/orqobs/view.py | f7f1bca7530df94c254981fe15196dd2cd4de11475b668c09d9cf77546d7fc79 | f52a521d8dbffdc8949d6c869991b2c23ce722b95ee7cdb3138f0a2c2161f932 |
| tests/conftest.py | cf8b48ccf4a43109b425326e9e7730cb8e121714e6b2a57132250167cfc9c801 | cf8b48ccf4a43109b425326e9e7730cb8e121714e6b2a57132250167cfc9c801 |
| tests/test_claude.py | 3cd79555b9b4ddeaf84166f7ad156d46cbd7c1ef4ab2957e5437e3439d656c0c | 3cd79555b9b4ddeaf84166f7ad156d46cbd7c1ef4ab2957e5437e3439d656c0c |
| tests/test_codex.py | d48b6d88faaf930c831ba0a3a88c8e54d2db2c1303b5890cb31faffafcad8ade | 1672464c88dba14947c256303018564656f96da4f84ce91f8caf7d9b33561110 |
| tests/test_focus.py | 5b3f0ffb9dde80be6539bddaa00ad37e42f3e4b4efbf36991944601df5586ddb | e5eabf2829eddaa78707fe735ad1adf21b561a09035d93c1512d7277d725a4c4 |
| tests/test_tui.py | b3d0051126432583bb6d90b18f39811058a7b93d7fdeea7b83b7f9fbf819c99a | b3d0051126432583bb6d90b18f39811058a7b93d7fdeea7b83b7f9fbf819c99a |
| tools/check_leaks.py | 8d91039db132ffa8853ffb2b8917fe3d8f17a45819d5d4e2a6cb6ebb34380906 | 8d91039db132ffa8853ffb2b8917fe3d8f17a45819d5d4e2a6cb6ebb34380906 |

## Ejecución de pytest

Las invocaciones `.venv\Scripts\python -m pytest review/astra_F3 -q` y `.venv\Scripts\python -m pytest -q` fallaron antes de iniciar pytest. El lanzador de `.venv` devolvió «El sistema no tiene acceso al archivo». Se repitieron con una copia local temporal de CPython 3.13.14 y los paquetes ya instalados en `.venv`, incluido el vínculo editable de `orqobs`. Los temporales de pytest quedaron dentro de la carpeta de revisión y se desactivó su caché. En la suite de Astra se vació además la opción `pythonpath` de pytest para comprobar que el paquete se importaba por la instalación editable.

```text
> python -m pytest review/astra_F3 -q
FAILED review/astra_F3/test_astra_f3.py::test_A01_click_on_row_does_not_request_focus
FAILED review/astra_F3/test_astra_f3.py::test_A02_claude_pid_reused_by_another_process
FAILED review/astra_F3/test_astra_f3.py::test_A03_codex_malformed_payload_does_not_hide_sessions
FAILED review/astra_F3/test_astra_f3.py::test_A04_claude_transcript_disappears_after_glob
FAILED review/astra_F3/test_astra_f3.py::test_A05_codex_two_sessions_with_same_pid_render_as_two_rows
FAILED review/astra_F3/test_astra_f3.py::test_A06_leak_hook_rejects_staged_windows_user_path
FAILED review/astra_F3/test_astra_f3.py::test_A07_claude_url_action_contains_only_hostname
FAILED review/astra_F3/test_astra_f3.py::test_A08_action_name_redacted_in_cli
FAILED review/astra_F3/test_astra_f3.py::test_A09_non_utf8_config_keeps_cli_available
FAILED review/astra_F3/test_astra_f3.py::test_A10_codex_orphan_app_server_is_not_interactive
FAILED review/astra_F3/test_astra_f3.py::test_A11_open_files_is_shared_across_rollouts_in_each_refresh
FAILED review/astra_F3/test_astra_f3.py::test_A12_codex_open_task_before_initial_tail_is_still_working
FAILED review/astra_F3/test_astra_f3.py::test_A13_recent_rollout_in_old_folder_remains_candidate
FAILED review/astra_F3/test_astra_f3.py::test_A14_launcher_propagates_failed_install_to_cmd
FAILED review/astra_F3/test_astra_f3.py::test_A15_claude_session_owner_id_is_not_deserialized
15 failed in 1.86s

> python -m pytest -q
.................................................................        [100%]
65 passed in 5.31s
```

Cada fallo corresponde al escenario del mismo ID arriba. La suite de Astra salió con código 1 y la original con código 0.

