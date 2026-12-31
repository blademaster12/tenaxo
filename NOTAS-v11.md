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
