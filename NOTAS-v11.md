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
