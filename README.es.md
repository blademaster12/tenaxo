<p align="center">
  <img src="docs/assets/banner.svg" alt="Lenguaje de programación Tenaxo: compila a C, decimales exactos, errores explícitos, sin autoridad ambiental" width="100%">
</p>

# Tenaxo: lenguaje de programación seguro, con tipos estáticos, que compila a C y WebAssembly

**Un lenguaje pequeño, con tipos estáticos, que compila a binarios nativos a través de C: decimales exactos, errores explícitos y sin autoridad ambiental.**

<p align="center">
  <a href="https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml"><img src="https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/blademaster12/tenaxo/releases/latest"><img src="https://img.shields.io/github/v/release/blademaster12/tenaxo?color=f2b84b&label=versi%C3%B3n" alt="Última versión"></a>
  <a href="https://blademaster12.github.io/tenaxo/"><img src="https://img.shields.io/badge/pru%C3%A9balo-en_el_navegador-7bd88f" alt="Pruébalo en el navegador"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-blue.svg" alt="Licencia MIT"></a>
</p>

<p align="center">
  <a href="https://blademaster12.github.io/tenaxo/"><b>Pruébalo</b></a> ·
  <a href="#tutorial-corto"><b>Tutorial</b></a> ·
  <a href="SPEC.md">Especificación</a> ·
  <a href="CHANGELOG.md">Cambios</a> ·
  <a href="README.md">English</a>
</p>

> [!WARNING]
> **Experimental (v0.11.0).** Solo Linux. Desarrollado con agentes de IA y revisado por otros agentes de IA; **ninguna persona experta en seguridad lo ha auditado.** No lo uses todavía para dinero, producción ni para compilar código de gente en la que no confías.

## Por qué Tenaxo

- **Números honrados.** `Int` es de 64 bits y desbordarse para el programa en vez de dar la vuelta. `Dec` es decimal exacto con 12 decimales: `0.1 + 0.2` es `0.3`. Nunca se mezclan sin que lo pidas.
- **Sin null ni excepciones.** Lo que puede faltar es `Maybe[T]`, lo que puede fallar es `Result[T]`, `?` los propaga y `match` tiene que cubrir todos los casos.
- **Pureza comprobada.** Una `pure fn` no puede tener efectos, tampoco a través de una genérica o de una función recibida como valor.
- **Capacidades, no autoridad ambiental.** Un programa con `use io` no toca archivos, argumentos, stderr, el reloj ni la red hasta que se lo das con `--allow`. No lanza procesos ni lee variables de entorno.
- **Memoria sin preocuparte.** Conteo de referencias sin recolector; se modifica en el sitio si nadie más tiene el valor.
- **Errores para personas y herramientas.** Cada error tiene código estable, posición y ayuda; `tenaxo explain K020` te dice qué significa y cómo arreglarlo. Con `--json`, lo mismo para editores y agentes.
- **Rápido.** Más que Node.js y Python en los cinco [benchmarks](docs/BENCHMARKS.md), y como C en bucles, comprobando cada desbordamiento, índice y división.
- **Un solo archivo.** El compilador es `tenaxo.py`: biblioteca estándar de Python y `gcc` (o `clang`).

## Empezar

**En el navegador:** la [página del proyecto](https://blademaster12.github.io/tenaxo/) ejecuta los ejemplos compilados a WebAssembly, sin instalar nada.

**A mano.** Necesitas Linux, Python 3.10+ y `gcc` (o `clang`).

```sh
git clone https://github.com/blademaster12/tenaxo.git
cd tenaxo
./tenaxo.py doctor                        # ¿está listo el equipo? dice qué falta y cómo arreglarlo
./tenaxo.py run ejemplos/hola.tnax        # compila y ejecuta
./tenaxo.py build ejemplos/funding.tnax   # binario nativo (~26 KB): ejemplos/funding
./tenaxo.py new demo                      # un proyecto nuevo que funciona y pasa sus tests
```

Solo el compilador, comprobado con el `SHA256SUMS` de la versión:

```sh
curl -LO https://github.com/blademaster12/tenaxo/releases/latest/download/tenaxo.py
curl -LO https://github.com/blademaster12/tenaxo/releases/latest/download/SHA256SUMS
sha256sum -c SHA256SUMS && python3 tenaxo.py self-update   # instala ~/.local/bin/tenaxo; luego: tenaxo self-update
```

## Las órdenes

| Orden | Qué hace |
|---|---|
| `tenaxo run ARCHIVO [--allow CAP]…` | Compila y ejecuta. Capacidades: `read`, `write`, `read:CARPETA`, `write:CARPETA`, `args`, `stderr`, `clock`, `net:HOST`, `serve:PUERTO` |
| `tenaxo build ARCHIVO [-o SALIDA] [--wasm]` | Binario nativo endurecido, o WebAssembly (WASI) |
| `tenaxo check ARCHIVO [--json]` | Solo comprueba; `--json` para editores y agentes |
| `tenaxo test ARCHIVO [--sandbox]` | Ejecuta los `test fn`, también tests por propiedades con reducción, cada uno en su proceso |
| `tenaxo fmt ARCHIVO [--check] [--write]` | Formato canónico |
| `tenaxo fix ARCHIVO [--check] [--write]` | Moderniza el código sin cambiar lo que hace (`not (a == b)` → `a != b`) |
| `tenaxo doc ARCHIVO` | Referencia en Markdown de lo `pub` de un módulo |
| `tenaxo c ARCHIVO` | Muestra el C generado, para leerlo o auditarlo |
| `tenaxo explain KNNN` | Qué significa un código de error, un ejemplo mal y bien, y el arreglo |
| `tenaxo doctor` | Revisa gcc, clang, WebAssembly, la caché y la carpeta temporal |
| `tenaxo new NOMBRE` | Un proyecto nuevo con un test |
| `tenaxo self-update [--rollback]` | Instala la última versión (sha256 comprobado, prueba de humo) o vuelve atrás |

Opciones útiles: `--lang=es|en`, `--timings` (tiempo de cada fase), `--debug-info` (gdb/lldb en líneas `.tnax`), `--sanitize` (ASan + UBSan), `--fast`, `--deny-warnings`. Biblioteca estándar en [`std/`](std) (json, csv, kv, lists, strings, regex, math, money, stats, http, url, html, template, time, path), cada módulo comprobado contra Python. Ejemplos que funcionan en [`ejemplos/`](ejemplos), incluidas dos apps web completas ([`notas`](ejemplos/notas/main.tnax) y [`tienda`](ejemplos/tienda/main.tnax)). Lo que cambia en cada versión: [CHANGELOG.md](CHANGELOG.md). Diseño y estudio: [`DISENO.md`](DISENO.md).

**Para qué sirve.** Programas de línea de órdenes, procesar datos con dinero exacto, servicios web pequeños en Linux y código cuya E/S quieres limitar. **Para qué no:** apps de móvil (no hay destino Android ni iOS ni acceso a sus APIs: usa Kotlin o Swift), interfaces gráficas y, de momento, nada en lo que un compilador sin auditar sea un riesgo. Plataformas: Linux; macOS y Windows con Docker o WSL; Android e iOS no ([docs/PLATFORMS.md](docs/PLATFORMS.md)).

Requisitos exactos: `./tenaxo.py` usa `env -S` (coreutils 8.30 o posterior); `python3 tenaxo.py` no lo necesita. Si falta algo en el equipo, Tenaxo lo dice con K903 y código 69 (y `tenaxo doctor` explica cómo arreglarlo); los códigos de salida están en `SPEC.md` §6. Los datos de ejemplo están en `ejemplos/datos/`.

<a id="tutorial-corto"></a>
## Tutorial corto

Todo se hace con `./tenaxo.py ORDEN archivo.tnax`. Detalle y garantías en `SPEC.md` (§5c módulos, §5b E/S, §5d herramientas).

### 1. Hola mundo
```tenaxo
fn main() {
    print("Hola, soy Tenaxo")
}
```
```sh
./tenaxo.py run ejemplos/hola.tnax      # compila a C, enlaza y ejecuta
./tenaxo.py check ejemplos/hola.tnax    # solo comprueba (añade --json para máquinas)
./tenaxo.py build ejemplos/hola.tnax    # deja un binario nativo: ejemplos/hola (otro sitio: -o RUTA); necesita permiso de escritura en la carpeta
```
Si te equivocas, el error trae código estable y una ayuda, a veces con sugerencia:
```
hola.tnax:3:11: error K020: la variable 'contado' no existe
  ayuda: declárala antes con let o var. ¿quisiste decir 'contador'?
```

### 2. Módulos
Cada archivo es un módulo; `import` usa una ruta entre comillas relativa a la carpeta del archivo principal, y lo que se exporta se marca `pub`:
```tenaxo
// util.tnax
pub fn doble(x: Int) -> Int { return x * 2 }
fn auxiliar() -> Int { return 1 }       // privado: nadie de fuera lo ve (ni se sugiere)

// main.tnax
import "util.tnax" as u
fn main() { print(u.doble(21)) }        // 42
```
Ejemplo completo: `./tenaxo.py run ejemplos/finanzas/main.tnax`.

### 3. E/S con capacidades
Un programa no toca archivos, argumentos, stderr ni reloj salvo que lo declare (`use io`) **y** se le conceda al ejecutarlo:
```tenaxo
use io

fn di(ctx: Ctx, s: Text) {
    match write_line(ctx, s) {      // escribir devuelve un Result: no se ignora
        Ok(n) => { }
        Err(e) => { }
    }
}

fn main(ctx: Ctx) {
    match read_file(ctx, "datos.txt") {
        Ok(t) => { di(ctx, "bytes: \(len(t))") }
        Err(e) => { di(ctx, "no se pudo leer: \(e)") }
    }
}
```
Sin `--allow` no hay E/S: `read_file` da un `Err` (K090) y, como `write_line` tampoco está concedido, el programa no muestra nada (código 0). Con las capacidades que pide cada ejemplo:
```sh
./tenaxo.py run ejemplos/cli_args.tnax --allow args --allow write --allow stderr --allow read:ejemplos/datos -- funding.csv 5   # «MOVR»
mkdir -p /tmp/tenaxo-salida
./tenaxo.py run ejemplos/io_csv.tnax --allow write --allow read:ejemplos/datos --allow write:/tmp/tenaxo-salida   # «total 118343.5»
```
(`MIN_APR`, el segundo argumento, es una fracción —`5` = 500 %— y la tabla muestra porcentajes; con `--allow stderr` los errores salen por stderr.)

### 4. Tests (`tenaxo test`)
`test fn` + `assert(cond)` / `assert_eq(a, b)` (solo dentro de un test). Cada test corre en su propio proceso: un fallo o un error de ejecución en uno no impide los demás. `run` y `build` ignoran los tests.
```tenaxo
pure fn limita(x: Int, lo: Int, hi: Int) -> Int {
    if x < lo { return lo }
    if x > hi { return hi }
    return x
}
test fn limita_dentro_del_rango() {
    assert_eq(limita(15, 0, 10), 10)
}
```
```sh
./tenaxo.py test ejemplos/pruebas.tnax        # «3 pasados, 0 fallados»; código 0 si todos pasan, 1 si no
./tenaxo.py test ejemplos/pruebas.tnax --filter=media        # «2 pasados, 0 fallados»: solo los tests cuyo nombre contiene «media»
```
Los tests de un módulo en una subcarpeta que importa otros módulos necesitan la raíz del proyecto: `./tenaxo.py test proy/lib/a.tnax --root proy`.
Un fallo se ve así: `t.tnax:9: assert_eq(double(2), 5): izquierda: 4  derecha: 5`. Los tests no tienen E/S salvo `--allow` explícitos (y `use io` + `test fn x(ctx: Ctx)`).

### 5. Formateador (`tenaxo fmt`)
```sh
./tenaxo.py fmt ejemplos/pruebas.tnax              # escribe el programa formateado en stdout
./tenaxo.py fmt ejemplos/pruebas.tnax --check      # código 1 si cambiaría (para CI), no escribe nada
./tenaxo.py fmt ejemplos/pruebas.tnax --write      # lo reemplaza de forma atómica (no sigue enlaces simbólicos)
```
Es idempotente (formatear lo formateado no cambia nada) y conserva los saltos de línea que el autor puso dentro de listas, llamadas y literales y además los parte en una línea por elemento cuando pasan de 100 columnas (no reajusta expresiones largas ni listas de parámetros), conserva todos los comentarios y **comprueba antes de escribir** que el AST no cambió; si no puede garantizarlo (K910) no toca nada.
