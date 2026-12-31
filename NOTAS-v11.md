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
