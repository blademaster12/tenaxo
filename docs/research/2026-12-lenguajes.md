# Novedades de otros lenguajes (diciembre de 2026)

Estas notas recogen lo que se ha visto en las versiones recientes de otros lenguajes y
compiladores y que encaja con Tenaxo. Cada punto cita su fuente primaria (notas de versión
o blog oficial). No es una lista de cosas que hacer: es el material del que salen las ideas
de `IDEAS.md` del agente autónomo.

Fuentes leídas: Rust 1.101.0, Zig 0.17.0, Go 1.25 y Go 1.26, Gleam v1.20.0.

## 1. Go 1.26: `go fix` reescrito como hogar de los «modernizers»

> The venerable go fix command has been completely revamped and is now the home of Go's
> modernizers. It provides a dependable, push-button way to update Go code bases to the latest
> idioms and core library APIs. […] These fixers should not change the behavior of your program.

Fuente: https://go.dev/doc/go1.26

`go fix` se apoya en el mismo framework de análisis que `go vet`, así que los analizadores que
diagnostican también pueden proponer y aplicar el arreglo. Añade además un analizador de
*inlining* que usa directivas `//go:fix inline` escritas por el propio usuario, para automatizar
migraciones de una API propia.

En Tenaxo no hay nada parecido: `tenaxo.py` comprueba tipos (`check`), formatea (`fmt`) y
documenta (`doc`), pero no hay ningún analizador que sugiera modernizar el código. Lo que ya
existe es la mitad del trabajo: los «¿quisiste decir…?» (`dym_hint` en `src/30_checker_codegen.py`)
y los avisos de deprecación `W1xx` (v0.11) ya saben qué está viejo; falta el paso de *proponer*
el arreglo y de *aplicarlo* sin cambiar el comportamiento.

## 2. Gleam v1.20.0: comprobar que el número de versión dice la verdad

> Gleam's package management system relies on semantic versioning […] we are introducing
> semantic version checking, a much loved feature of the Elm programming language. When running
> gleam publish, the build tool will compare the published version with the previous version of
> the library and print a warning if the change in package version (major, minor, or patch) does
> not reflect the change in the package's API.

El aviso que da enumera lo que cambió: una variante quitada de un `pub type Error`, la firma de
una `pub fn` cambiada, y los targets que ya no se compilan.

Fuente: https://gleam.run/news/banning-zerover-and-verifying-semver/
(versión: https://github.com/gleam-lang/gleam/releases/tag/v1.20.0, 30 de diciembre de 2026)

La misma release quita además el soporte para publicar paquetes `v0`: «All packages must be v1 or
higher and participate in semantic versioning to be published».

Tenaxo ya tiene rangos semver (`tnpkg add --version`, comparadores `^ ~ > >= < <= =`, lock con
versión y rango) pero no comprueba que el número diga la verdad: un paquete puede romper a sus
usuarios con un parche y nadie se entera. Los dos ingredientes ya existen: `tenaxo doc` produce la
superficie pública de cada módulo (la firma de cada `pub fn`, `pub struct` y `pub enum`) y
`tnpkg` ya sabe clonar dos tags y resolver rangos.

La release trae además dos cosas más que encajan con `tnpkg`: los enlaces al diff entre la
versión vieja y la nueva cuando cambian las dependencias (`gleam update` los imprime), y un
`gleam audit` que avisa de vulnerabilidades conocidas y sale con código distinto de cero, para
poder usarlo en la CI.

## 3. Zig 0.17: `zig fmt --complexity`

> It's a simple tool for counting tokens and AST nodes, which can be used to share how an edit to
> a source file increases or reduces complexity with a heuristic that is more insightful than line
> count.

El ejemplo de las notas de versión: un cambio con el mismo número de líneas baja de 11929
tokens/5900 nodos a 11832/5852.

Fuente: https://ziglang.org/download/0.17.0/release-notes.html#Added-code--complexitycode-Flag

El número de líneas no dice si un refactor simplificó o complicó el código. En Tenaxo el
formateador ya construye el AST (`fmt_parse` devuelve `items` y `comments`), así que contar
tokens y nodos es un paso.

## 4. Rust 1.101: lo que ya está hecho en Tenaxo (y lo que no)

Fuente: https://blog.rust-lang.org/2026/12/24/Rust-1.101.0/

- `split_once` / `rsplit_once` para `[T]`: **ya hecho** en `std/strings.tnax`.
- `trim-paths` de Cargo (rutas absolutas fuera del binario): **ya hecho**, las directivas `#line`
  llevan la ruta relativa.
- `#[optimize(size)]` / `#[optimize(speed)]` / `#[optimize(none)]`: pistas por función para que el
  compilador optimice una función para tamaño o para velocidad. Tenaxo compila a C y deja la
  optimización en el compilador de C; un equivalente podría ser una pista por función, pero
  hasta ahora no ha salido una necesidad concreta.
- `std::sync::SyncView`: acceso a un valor con mutabilidad interior solo cuando hay acceso
  exclusivo, sin coste en tiempo de ejecución. Encaja con el modelo de seguridad de Tenaxo, que no
  se toca sin motivo fuerte.

## 5. Zig 0.17: `@divCeil`, ya hecho

`@divCeil` hace la división entera redondeando hacia arriba, con el signo del divisor. Fuente:
https://ziglang.org/download/0.17.0/release-notes.html#Added-codedivCeilcode

Tenaxo ya lo tiene: `std/math.tnax` tiene `div_ceil`, `mod_ceil`, `div_floor`, `mod_floor` y
`div_round`.
