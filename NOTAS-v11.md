# v0.11 — sello de integridad en std/kv.tnax

- Formato nuevo: la primera línea es `tenaxo-kv 2 <suma>`, con `<suma>` = FNV-1a de 64 bits (16 hex minúsculas) de todo lo que va detrás de la cabecera.
- `encode` escribe la cabecera; `decode` la comprueba. Si no cuadra: `kv: archivo dañado (la suma no coincide)`. Si la versión no es la 2: `kv: versión de formato desconocida`.
- Compatibilidad: `decode` sigue aceptando el formato viejo `#tenaxo-kv 1` (sin sello), así que los archivos ya guardados cargan.
- El FNV-1a se calcula con `Int` en dos mitades de 32 bits, porque el desbordamiento de `Int` en Tenaxo es un error de ejecución (no envuelve). Multiplicación por partes con el primo 0x100000001b3; el mayor intermedio es 2967822401279.
- El XOR de byte se hace bit a bit (`xor8`), porque Tenaxo no tiene operadores de bits.
- El ejemplo del comentario de cabecera ya no sobrescribe un archivo dañado: imprime el error y sale con 1.
- Tests: `v11_kv` en `tests/run_tests.py` (ida y vuelta, formato viejo, byte cambiado dentro de un valor, archivo truncado, versión 9, y los casos leídos del disco), con la suma comprobada contra un oráculo en Python. El test del módulo (`tests/v05/std/kv_test.tnax`) y su oráculo (`tests/v05/std/kv_oracle.py`) se actualizaron al formato nuevo.
# v11 — Apagado ordenado de `serve`/`serve_state`

Qué hace: al recibir la **primera** señal (SIGINT o SIGTERM), el servidor deja de aceptar conexiones
(cierra el socket de escucha) y **drena** hasta 5 s (`K_SRV_DRAIN_MS 5000`): las respuestas ya medio
enviar terminan de salir, una petición a medias (cabecera con `Content-Length` sin el cuerpo) puede
terminar de llegar y se atiende con `Connection: close`, y las conexiones abiertas **sin bytes** se
cierran ya. Al quedar 0 conexiones o vencer el plazo, se cierra lo que quede y `serve`/`serve_state`
devuelve `Ok(peticiones atendidas)` como antes. Una **segunda** señal durante el drenaje sale al
instante (como antes). Sin señal, el comportamiento no cambia.

Cómo se usa: nada nuevo en el programa; es el mismo `serve(ctx, puerto, manejador)` y
`serve_state(ctx, puerto, inicial, manejador)`. Solo cambia el apagado: `SIGINT`/`SIGTERM` ahora
drenan 5 s en vez de cortar las conexiones de golpe.

Límites: el plazo del drenaje son 5 s (constante `K_SRV_DRAIN_MS` en el preámbulo C de `serve`); una
petición a medias que no se completa se corta al vencer el plazo (no se responde); la respuesta a una
petición completada durante el drenaje se envía con `Connection: close` como siempre; el estado de
`serve_state` que no se haya guardado se pierde igual (está en memoria).
# Notas v0.11 — `llms.txt` y mapa de la documentación

`tools/docs_map.py` genera dos archivos para que los agentes de IA encuentren la documentación:
`docs/MAP.md` (la ruta de cada documento y sus títulos H1-H3) y `site/llms.txt` (formato
llmstxt.org: `# Tenaxo`, un `> resumen` con el primer párrafo del README y las secciones `## Docs`,
`## Standard library` y `## Examples`, con enlaces públicos a GitHub y a la web).

Uso:
```sh
python3 tools/docs_map.py            # escribe docs/MAP.md y site/llms.txt
python3 tools/docs_map.py --check    # sale 1 y dice qué archivo difiere (CI lo ejecuta)
python3 tools/docs_map.py --check --root DIR   # sobre otra copia del repo (tests)
```
CI lo comprueba junto a `tools/i18n/check.py`; `site/build.py` copia `llms.txt` a la raíz de la web
publicada (https://blademaster12.github.io/tenaxo/llms.txt).

Límites: la salida es determinista (orden estable, sin fechas) y nunca lleva rutas locales; los
títulos se leen solo fuera de los bloques de código ```; el resumen de un módulo `.tnax` es la
primera frase de su bloque de comentario `//` inicial (los ejemplos sin comentario usan un texto
genérico).
# Notas v0.11 — `tenaxo doctor`

Nuevo subcomando `tenaxo doctor [--json]`: revisa el equipo y dice qué falta para compilar con Tenaxo
y cómo arreglarlo (idea de `openclaw doctor --lint`). No compila, no crea carpetas y no cambia nada.

Uso: `tenaxo doctor` (una línea por comprobación: `[ok]`, `[aviso]` o `[error]`, con el checkId, el
mensaje y el arreglo) o `tenaxo doctor --json` (una línea JSON con `ok`, `checks` y `summary`; cada
comprobación trae `checkId`, `severity` —`ok`|`warning`|`error`—, `message` y `fix`). Con `--lang=en`
los mensajes salen en inglés.

Comprobaciones: `cc/gcc` (el compilador de C que se usará: falta → error), `cc/clang` y `wasm/clang`
(opcionales: solo hacen falta para `TENAXO_CC=clang` y para `build --wasm` → aviso si faltan),
`cache/dir` (la caché de binarios tiene que ser una carpeta real y privada: enlace simbólico, otro
usuario o permisos abiertos a otros → error), `tmp/ram` (el temporal en tmpfs → aviso), `tmp/space`
(menos de 512 MiB libres → aviso; menos de 64 MiB → error), `locale` (el idioma de los mensajes) y
`python` (3.10 o más → aviso si es más antiguo).

Códigos de salida: 0 si no hay errores, 1 si hay alguno (los avisos no cuentan), 2 si se usa mal.

Límites: solo mira (no instala ni arregla nada); la comprobación de la caché mira la carpeta que se
usaría, pero no la crea; en Linux lee `/proc/mounts` para saber si el temporal está en RAM, así que en
otros sistemas esa comprobación no dice nada; no comprueba wasi-libc ni el destino wasm32-wasi de clang
(solo que clang esté).
# v0.11 — `--timings`: los tiempos de cada fase

`tenaxo.py check|c|run|build|test ARCHIVO --timings` mide con `time.perf_counter()` el tiempo de
cada fase y lo escribe **al final, en stderr**:

    tiempos: lex 0.1 ms · parse 0.1 ms · check+codegen 4.6 ms · cc 277.6 ms · run 0.0 ms · total 288.4 ms

Fases: `lex`, `parse`, `modules` (solo si hay `import`), `check+codegen`, `cc` (gcc/clang; `cache`
si el binario salió de la caché de `~/.cache/tenaxo`), `install` (solo `build`), `run` (solo
`run`), `tests` (solo `test`) y `total` (desde que empieza `main()` hasta antes de salir).

Con `--json`, el objeto JSON final lleva además `"timings": {"lex": 0.1, ...}` (milisegundos con
un decimal). Sin la opción no cambia nada: ni la salida ni el rendimiento (el registro está
apagado y no se llama a `perf_counter`).

Los cronómetros del lexer, el parser, los módulos y el codegen se enganchan desde el driver
(`src/78_timings.py`), así que el lexer, el parser, los módulos y el formateador no cambian.

Límites: solo vale en `check`, `c`, `run`, `build` y `test` (con `fmt`, `doc` o `new` da error
de uso); el `total` de la línea humana es un poco mayor que el del JSON (se mide un instante
distinto); `install` solo existe en `build` y `run`/`tests` solo en su subcomando; el `lex` de
cada módulo cuenta en `lex` y su lectura en `modules`.
# Notas v0.11 — avisos de versiones de compilador de C (src/79_ccissues.py)

## Qué hace

`tenaxo` avisa (una vez por versión de compilador) cuando el compilador de C que va a usar
tiene un problema conocido **documentado en este propio repositorio**. El aviso sale por stderr
y **nunca** cambia el código de salida ni el C generado.

- `CC_ISSUES`: tabla de problemas con su versión (`below`), su texto (`risk`) y la versión en la que
  se arregla (`fixedIn`). Cada entrada dice de dónde sale (comentario en el código).
- `CC_MINIMUM` / `CC_RECOMMENDED`: versión mínima (documentada) y recomendada (la más vieja que prueba la CI).
- `cc_version(ruta)`: versión del compilador como `(mayor, menor, parche)` (`-dumpfullversion` en gcc,
  `--version` en clang; 10 s de plazo; si falla, `None`).
- `cc_known_issues(nombre, versión)`: los problemas que aplican a esa versión (y a esa arquitectura).
- `cc_doctor_checks()`: hallazgos `{checkId: "cc/known-issues", severity, message, fix}` para que el
  coordinator los enganche en `tenaxo doctor`.

## Contenido (todo sale del repo, no hay CVEs inventados)

| compilador | versión | problema | arreglado en | fuente |
|---|---|---|---|---|
| gcc | < 11 | el proyecto solo admite gcc 11 o posterior | gcc 11 | `docs/PLATFORMS.md:3` |
| gcc (arm64) | < 15 | la recursión mutua con structs cedidos no es llamada de cola: la pila desborda | gcc 15 | `SPEC.md:94`, `CHANGELOG.md:75` |
| gcc | < 16 | lo mismo, en cualquier arquitectura (lo decide el optimizador) | gcc 16 | `.github/workflows/full.yml:24` |

`below` es el **límite superior exclusivo** del problema (afecta a las versiones por debajo de esa);
`fixedIn` es la versión en la que se arregla. Si el compilador está por debajo de la versión mínima
solo se dice eso (un gcc 10 no necesita cinco avisos).

La versión mínima de gcc (11) sale de la documentación del proyecto; la recomendada (13) de lo que
prueba la CI (`.github/workflows/ci.yml:19-23`: gcc 11, 13 y 14 en x86-64, gcc 13 en arm64, clang).
De clang el repositorio no fija ninguna versión mínima: no se inventa.

## Cómo se usa

Automático: al compilar (`run`, `build`, `test`), si la versión del compilador cae en alguna entrada,
sale una línea en stderr:

```
aviso: gcc 13.2.0: la recursión mutua con structs cedidos a la llamada no es llamada de cola ...
```

Sale **una vez por versión**: el marcador `ccwarn-<nombre>-<versión>` se deja en la carpeta de caché
(`$XDG_CACHE_HOME/tenaxo` o `~/.cache/tenaxo`). Con `TENAXO_NO_CACHE=1` (o si la caché no se puede
escribir) el aviso sale siempre. En inglés (`--lang=en`) sale como `warning: gcc 13.2.0: ...`.

## Límites

- El aviso es informativo: no bloquea la compilación ni cambia nada del programa.
- El riesgo de arm64 solo se avisa en arm64 (`uname -m` = `aarch64`/`arm64`).
- La versión se lee del binario que se va a usar; si no se puede saber, no se avisa de nada.
- Leer la versión lanza el compilador una vez más (`gcc -dumpfullversion`): en `tests/run_tests.py` el gcc
  falso de `v04_cache` cuenta solo las llamadas que compilan, no las que preguntan la versión.
- `cc_doctor_checks()` todavía no está enganchado a `tenaxo doctor`: lo hace el coordinator.
# v11 — `tenaxo self-update`: instalar por versiones y volver atrás

`tenaxo self-update [--version vX.Y.Z] [--rollback] [--list] [--json]` (funciona sin argumentos).
Guarda cada versión publicada en `$TENAXO_HOME` (o `~/.local/share/tenaxo`): `releases/<versión>/tenaxo.py`
y un enlace `current -> releases/<versión>`; el archivo `previous` guarda la versión anterior.
Descarga `${TENAXO_RELEASES_URL}/<tag>/tenaxo.py` y `.../SHA256SUMS` (por defecto, las releases de GitHub);
sin `--version` usa el `tag_name` de `${TENAXO_LATEST_URL}` (por defecto, la API de GitHub). Acepta `file://` (tests).
Comprueba el sha256 contra SHA256SUMS y hace una prueba de humo (`tenaxo.py --help`): si algo falla, no instala
nada y `current` no cambia (código 1). `current` se cambia de forma atómica (enlace temporal + `os.replace`).
`--rollback` vuelve a la versión de `previous`; `--list` muestra las versiones guardadas y la activa.
Se guardan como mucho 3 versiones (las más viejas que no sean `current` ni `previous` se borran).
Crea el lanzador `~/.local/bin/tenaxo` (script `sh` con la ruta absoluta dentro) si no existe; si ya existe y no lo
creó self-update, no lo pisa y avisa.
Límites: descarga de 32 MiB máximo y 30 s de plazo por descarga; solo se admiten etiquetas `vX.Y.Z`;
`releases/<v>` no puede ser un enlace simbólico; no se ejecuta ningún shell.
Variables: `TENAXO_HOME`, `TENAXO_RELEASES_URL`, `TENAXO_LATEST_URL`.
