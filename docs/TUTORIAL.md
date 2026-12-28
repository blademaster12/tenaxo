# Tenaxo in 10 minutes

Tenaxo is a small, statically typed language that compiles to native binaries
through C. It has exact decimals, no `null`, no exceptions, checked purity and
no ambient authority: a program that wants to touch the outside world must ask
for it explicitly.

This tutorial goes from nothing to a working program in about ten minutes.
Every block marked `// run` is a complete program that you can save in a
`.tnax` file and run:

```sh
./tenaxo.py run hola.tnax
```

The expected output of each runnable block is shown right below it.

---

## 1. Install

You need **Linux**, **Python 3** and **gcc** (or `clang`).

```sh
git clone https://github.com/blademaster12/tenaxo.git
cd tenaxo
./tenaxo.py run ejemplos/hola.tnax
```

The compiler is a single file, `tenaxo.py`. It uses only the Python standard
library and a C compiler — nothing else to install.

The commands you will use:

| Command | What it does |
|---|---|
| `./tenaxo.py run file.tnax` | compile and run |
| `./tenaxo.py build file.tnax -o prog` | compile to a native binary |
| `./tenaxo.py check file.tnax` | type-check only |
| `./tenaxo.py test file.tnax` | run the `test fn` blocks of the file |
| `./tenaxo.py fmt file.tnax` | canonical formatting |

Add `--lang=en` (or `TENAXO_LANG=en`) to get the compiler messages in English.

## 2. Hello world

A program is a file with one `main` function. `print` writes to the standard
output and accepts several values at once.

```tenaxo
// run
fn main() {
    print("Hello, Tenaxo!")
    print("2 + 3 =", 2 + 3)
}
```

```text
Hello, Tenaxo!
2 + 3 = 5
```

One statement per line, no semicolons. Comments start with `//`.

## 3. Types

Tenaxo has four basic types, and it never converts between them implicitly.

| Type | What it is |
|---|---|
| `Int` | 64-bit signed integer. Overflow stops the program instead of wrapping. |
| `Dec` | exact decimal with 12 fractional digits: `0.1 + 0.2` is exactly `0.3`. |
| `Text` | immutable UTF-8 text. `len` counts **bytes**. |
| `Bool` | `true` or `false`. |

```tenaxo
// run
fn main() {
    let i: Int = 42
    let d: Dec = 0.1 + 0.2
    let t: Text = "hello"
    let b: Bool = true
    print(i, d, t, b)
    print(d == 0.3)
    print("bytes of 'ñ':", len("ñ"))
}
```

```text
42 0.3 hello true
true
bytes of 'ñ': 2
```

`Int` and `Dec` are different types: `1 + 1.5` is a compile error, not a silent
conversion. Use `dec(x)` to turn an `Int` into a `Dec` and `int(x)` for the
other way.

Decimals are exact but not infinite: `Dec` holds 12 fractional digits, and
`round(d, n)` rounds to `n` of them (banker's rounding).

```tenaxo
// run
fn main() {
    print(round(3.14159, 2))
    print(round(2.5, 0))
    print(round(3.5, 0))
    print(fmt_dec(1.5, 3))
}
```

```text
3.14
2.0
4.0
1.500
```

## 4. `let` and `var`

`let` binds a value that never changes. `var` holds a mutable value that you
assign to later.

```tenaxo
// run
fn main() {
    let name = "Tenaxo"
    var count = 0
    count = count + 1
    count = count + 1
    print(name, "->", count)
}
```

```text
Tenaxo -> 2
```

You cannot shadow a name that already exists, and you cannot assign to a
`let`. A variable that is declared but never read is an error, so the compiler
never lets you leave dead code behind.

```tenaxo
// run
fn main() {
    var total = 0
    for i in [1, 2, 3, 4] {
        total = total + i
    }
    print("sum:", total)
    var i = 0
    while i < 3 {
        print("i =", i)
        i = i + 1
    }
}
```

```text
sum: 10
i = 0
i = 1
i = 2
```

## 5. Functions and `pure`

A function declares its parameter types and its return type. `return` always
leaves it.

```tenaxo
// run
fn suma(a: Int, b: Int) -> Int {
    return a + b
}

fn doble(x: Int) -> Int {
    return x * 2
}

fn main() {
    print(suma(3, 4))
    print(doble(21))
}
```

```text
7
42
```

A `pure fn` is a function the compiler proves has no side effects: it cannot
print, read files or mutate anything outside itself. The compiler checks it,
including through callbacks and generic functions.

```tenaxo
// run
pure fn promedio(xs: List[Int]) -> Dec {
    if len(xs) == 0 {
        return 0.0
    }
    return dec(fold(xs, 0, pure fn(a: Int, b: Int) -> Int { return a + b })) / dec(len(xs))
}

fn main() {
    print(promedio([2, 4, 6]))
    print(promedio([]))
}
```

```text
4.0
0.0
```

A `pure fn` is accepted anywhere a normal function is expected, but not the
other way around: a `pure fn` may not call an impure one.

## 6. Lists and Maps

A `List[T]` is immutable by value. `push` and `set` return a **new** list, so
you have to keep the result.

```tenaxo
// run
fn main() {
    let xs = [1, 2, 3]
    let ys = push(xs, 4)
    print(xs, "->", ys)
    print("first:", ys[0])
    print("length:", len(ys))
    let zs = set(ys, 0, 99)
    print(zs)
}
```

```text
[1, 2, 3] -> [1, 2, 3, 4]
first: 1
length: 4
[99, 2, 3, 4]
```

An index that is out of bounds stops the program instead of reading whatever is
next to it:

```tenaxo
fn main() {
    let xs = [1, 2, 3]
    print(xs[5])
}
```

```text
tenaxo: error at line 3: index 5 out of the list (size 3)
```

A `Map[K, V]` is a dictionary. `K` is `Int` or `Text`. The keys keep their
insertion order.

```tenaxo
// run
fn main() {
    var m: Map[Text, Int] = {}
    m = put(m, "uno", 1)
    m = put(m, "dos", 2)
    m = put(m, "uno", 11)
    print(m)
    print(keys(m))
    match get(m, "dos") {
        Some(v) => { print("dos =", v) }
        None => { print("no existe") }
    }
}
```

```text
{"uno": 11, "dos": 2}
["uno", "dos"]
dos = 2
```

## 7. `struct`, `enum` and `match`

A `struct` is an immutable record with all its fields required. An `enum` is a
sum type: a value is one of its variants, optionally carrying data.

`match` reads a value and has to cover **every** case. There is no wildcard:
if you add a variant, the compiler tells you every `match` that is now
incomplete.

```tenaxo
// run
struct Punto {
    x: Int
    y: Int
}

enum Forma {
    Circulo(Int)
    Rectangulo(Int, Int)
    Vacia
}

pure fn area(f: Forma) -> Int {
    match f {
        Circulo(r) => { return r * r * 3 }
        Rectangulo(w, h) => { return w * h }
        Vacia => { return 0 }
    }
}

fn main() {
    let p = Punto { x: 1, y: 2 }
    print(p)
    print(area(Circulo(2)))
    print(area(Rectangulo(3, 4)))
    print(area(Vacia))
}
```

```text
Punto{x: 1, y: 2}
12
12
0
```

A `match` also works on `Maybe` and `Result`, which is how you read a value
that may be missing.

## 8. `Maybe`, `Result` and `?`

There is no `null`. A missing value is `Maybe[T]`: `Some(x)` or `None`. A
failure is `Result[T]`: `Ok(x)` or `Err(message)`.

```tenaxo
// run
fn parse(s: Text) -> Result[Int] {
    match parse_int(s) {
        Some(n) => { return Ok(n) }
        None => { return Err("not a number: \(s)") }
    }
}

fn main() {
    match parse("42") {
        Ok(n) => { print("got", n) }
        Err(e) => { print("error:", e) }
    }
    match parse("hola") {
        Ok(n) => { print("got", n) }
        Err(e) => { print("error:", e) }
    }
}
```

```text
got 42
error: not a number: hola
```

The `?` operator propagates the failure to the caller: if the value is `None`
or `Err`, the function returns right away with the same message. It only
works inside a function that returns a `Maybe` or a `Result`, and only on a
value that is already a `Maybe` or a `Result`.

```tenaxo
// run
fn parse(s: Text) -> Result[Int] {
    match parse_int(s) {
        Some(n) => { return Ok(n) }
        None => { return Err("not a number: \(s)") }
    }
}

fn doble(s: Text) -> Result[Int] {
    let n = parse(s)?
    return Ok(n * 2)
}

fn main() {
    match doble("21") {
        Ok(n) => { print("doubled:", n) }
        Err(e) => { print("error:", e) }
    }
    match doble("x") {
        Ok(n) => { print("doubled:", n) }
        Err(e) => { print("error:", e) }
    }
}
```

```text
doubled: 42
error: not a number: x
```

The `Err` message is the one `parse` built: `?` carries the original message,
it does not invent one. The same works with `Maybe`, where `None` travels
upwards:

```tenaxo
// run
fn primero(xs: List[Int]) -> Maybe[Int] {
    let n = get(xs, 0)?
    return Some(n * 10)
}

fn main() {
    match primero([4, 5]) {
        Some(n) => { print("got:", n) }
        None => { print("empty") }
    }
    match primero([]) {
        Some(n) => { print("got:", n) }
        None => { print("empty") }
    }
}
```

```text
got: 40
empty
```

## 9. Generics and lambdas

A generic function declares type parameters in capitals: `fn f[T](x: T)`. They
are deduced from the arguments; you never write them at the call site.

```tenaxo
// run
fn primero[T](xs: List[T]) -> Maybe[T] {
    return get(xs, 0)
}

fn main() {
    print(primero([1, 2, 3]))
    print(primero(["a", "b"]))
    print(primero([1.5]))
}
```

```text
Some(1)
Some("a")
Some(1.5)
```

A lambda is a function written as a value: `fn(x: Int) -> Int { ... }`. It can
capture the `let` variables around it.

```tenaxo
// run
fn main() {
    let limite = 10
    let grandes = filter([1, 5, 20, 50], fn(x: Int) -> Bool { return x > limite })
    print(grandes)
    let dobles = map([1, 2, 3], fn(x: Int) -> Int { return x * 2 })
    print(dobles)
    let suma = fold([1, 2, 3], 0, fn(a: Int, b: Int) -> Int { return a + b })
    print(suma)
}
```

```text
[20, 50]
[2, 4, 6]
6
```

A function can also return a function, which is how you build closures.

```tenaxo
// run
fn multiplicador(factor: Int) -> fn(Int) -> Int {
    return fn(x: Int) -> Int { return x * factor }
}

fn main() {
    let por10 = multiplicador(10)
    print(por10(7))
}
```

```text
70
```

## 10. Modules: `import` and `pub`

Every file is a module. The file you pass to the compiler is the main one; the
others are loaded with `import`. By default everything is private; `pub`
exports a function, a struct or an enum.

`ejemplos/finanzas/`:

```tenaxo
// apr.tnax
pub fn apr(rate8h: Dec) -> Dec {
    return rate8h * 3.0 * 365.0
}
```

```tenaxo
// main.tnax
import "apr.tnax"

fn main() {
    print(apr.apr(0.0001))
}
```

```text
0.1095
```

The imported module is used with its name as a prefix: `apr.apr(...)`. A module
can also export types, and the variant of an exported enum is used the same
way.

```tenaxo
// main.tnax
import "formas.tnax"

fn main() {
    print(formas.area(formas.Rect(3, 4)))
}
```

```tenaxo
// formas.tnax
pub enum Forma {
    Circulo(Int)
    Rect(Int, Int)
}

pub fn area(f: Forma) -> Int {
    match f {
        Circulo(r) => { return r * r * 3 }
        Rect(w, h) => { return w * h }
    }
}
```

```text
12
```

The imports are looked up relative to the folder of the main file. Use
`--root DIR` to point the compiler at the root of the project instead.

## 11. Tests

A `test fn` is a function the compiler checks and `tenaxo.py test` runs, one
process per test. `run` and `build` ignore them.

```tenaxo
// run
pure fn limita(x: Int, lo: Int, hi: Int) -> Int {
    if x < lo {
        return lo
    }
    if x > hi {
        return hi
    }
    return x
}

fn main() {
    print(limita(15, 0, 10))
}

test fn limites() {
    assert_eq(limita(5, 0, 10), 5)
    assert_eq(limita(-3, 0, 10), 0)
    assert_eq(limita(15, 0, 10), 10)
}
```

```text
10
```

```sh
./tenaxo.py test ejemplos/pruebas.tnax
```

```text
  ok      limites
1 passed, 0 failed
```

`assert` checks a condition and `assert_eq` compares two values. A failing
test names the file, the line and both sides of the comparison.

## 12. I/O with capabilities

A program that declares `use io` gets **no** access to anything by default.
The caller grants it with `--allow`: `read`, `write`, `stderr`, `args`,
`clock`, `net`, `read:DIR` and `write:DIR`.

With `use io` the program talks to the world through the `Ctx` that `main`
receives: `print` is not available any more, and `read_line(ctx)` and
`write_line(ctx, ...)` are the way in and out. Both return a `Result`, never
an exception.

```tenaxo
// run --allow write
use io

// a helper that discards the result on purpose: the arms are empty
fn dice(ctx: Ctx, s: Text) {
    match write_line(ctx, s) {
        Ok(n) => { }
        Err(e) => { }
    }
}

fn main(ctx: Ctx) {
    match read_line(ctx) {
        Ok(m) => {
            match m {
                Some(l) => { dice(ctx, "you said: \(l)") }
                None => { dice(ctx, "no input") }
            }
        }
        Err(e) => { dice(ctx, "denied: \(e)") }
    }
}
```

```text
denied: K090: capability denied: the program did not get --allow read
```

That program was given `--allow write` but not `--allow read`, so the read was
denied and the program said so on the standard output. With `--allow read` it
reads a line instead:

```sh
echo hola | ./tenaxo.py run eco.tnax --allow read --allow write
```

```text
you said: hola
```

A `Result` that nobody reads is a compile error (K055): a denied capability or
a failed write must never be lost silently. Look at it with `match`, with `?`,
or by returning it.

`main` can return an `Int` to set the exit code, between 0 and 63.

```tenaxo
// run --allow write
use io

fn main(ctx: Ctx) -> Int {
    match write_line(ctx, "done") {
        Ok(n) => { return 0 }
        Err(e) => { return 1 }
    }
}
```

```text
done
```

## 13. Errors in English

The compiler messages come in Spanish or English. Use `--lang=en` or the
environment variable `TENAXO_LANG=en`.

```sh
TENAXO_LANG=en ./tenaxo.py check errores.tnax
```

```text
errores.tnax:2:11: error K020: the variable 'no_existe' does not exist
  help: declare it first with let or var
```

Every error has a stable code (`K020` here), a position and, most of the
time, a hint about how to fix it. `--json` gives the same information in a
machine-readable form, for editors and tools.

## 14. Where to go next

The full language is described in [`SPEC.md`](../SPEC.md): the lexical rules,
the type system, the security model, the modules and the tools. The
[`README.md`](../README.md) has the design notes and the reasons behind them.

The `ejemplos/` folder has more programs to read, and `ejemplos/web/` has the
ones that also run in the browser, compiled to WebAssembly:

```sh
./tenaxo.py build --wasm ejemplos/web/primos.tnax -o primos.wasm
node --no-warnings tools/run-wasm.mjs primos.wasm
```

A good next step is to write a small program with a `struct` and an `enum`,
give it a `test fn` for each case, and then split it into two modules.
