---
name: tenaxo
description: Write, check, test and run Tenaxo (.tnax) programs: exact decimals, explicit errors, capabilities. Use when a task mentions Tenaxo or .tnax files.
---

# Tenaxo for coding agents

Tenaxo compiles `.tnax` to C and then to a native binary (or WebAssembly). The compiler is one file, `tenaxo.py`.

## 1. Set up (once)
```sh
git clone https://github.com/blademaster12/tenaxo && cd tenaxo
./tenaxo.py doctor   # checks gcc, clang, WebAssembly (it really compiles a tiny program), cache and temp folder; each problem comes with its fix
./test.sh            # needs Linux, python3 and gcc (or clang); prints "tests: N OK, 0 fallos"
export TENAXO_LANG=en
```
If `build --wasm` fails, run `./tenaxo.py doctor`: it says which package is missing (usually `wasi-libc`, `lld` or `libclang-rt-dev-wasm32`). That is the machine, not the program.
macOS/Windows: use the `Dockerfile` or WSL (`docs/PLATFORMS.md`). Use `./tenaxo.py` from the repo or copy that single file.

## 2. The loop
1. Write the program. Read `docs/TUTORIAL.md` once; the full reference is `docs/SPEC.en.md`.
2. `./tenaxo.py check prog.tnax --json` until it prints `"ok": true`. Every error has a stable `code` (Kxxx), `line`, `col`, `message` and `hint`: fix exactly what the hint says. `./tenaxo.py explain Kxxx` shows a wrong and a right example.
3. `./tenaxo.py fmt prog.tnax --write` (canonical formatting).
4. `./tenaxo.py fix prog.tnax --write` (modernizes without changing what the program does: `not (a == b)` → `a != b`; `--check` reports without writing).
5. `./tenaxo.py test prog.tnax` runs each `test fn` in its own process (`--filter=TEXT` to select, `--jobs=N` in parallel).
6. `./tenaxo.py run prog.tnax [--allow CAP]... [-- ARGS]`.

## 3. Rules that surprise other languages' habits
- One statement per line, no `;`. A function signature fits on one line.
- `let` is immutable, `var` mutable; no shadowing (K021). Lists and Maps are values: `xs = push(xs, v)`, `m = put(m, k, v)`.
- No null, no exceptions: `Maybe[T]` (`Some`/`None`), `Result[T]` (`Ok`/`Err(text)`); `?` propagates; `match` must cover every case, no `_ =>` catch-all.
- `Int` overflow and division by zero stop the program (exit 70). `Dec` is exact decimal (12 places): `0.1 + 0.2 == 0.3`. No implicit conversion: `dec(x)`, `int(d)`, `text(x)`.
- `pure fn` cannot do effects nor call impure functions. A lambda cannot capture a `var`.
- Effects need `use io` and `fn main(ctx: Ctx)`: files (`read_file(ctx, path)`), stdout (`write_line(ctx, t)`), args, clock, network; each must be granted with `--allow` at run time (`read:DIR`, `write:DIR`, `args`, `clock`, `stderr`, `net:HOST`). Without `use io`, only `print` and `read_line()`.
- Names of the built-in library are reserved: `join`, `split`, `find`, `map`, `len`, `get`… cannot be redeclared (K011).
- `for i in 0..n` excludes `n`. No `break`: use a `while` with a flag.
- `print` shows a `Dec` with its significant decimals (`1.0`, `1.23`); for a fixed number use `fmt_dec(d, 2)` (`"1.00"`).

## 4. Tests
- `test fn name() { assert(cond) assert_eq(a, b) }`.
- Property tests: give the test parameters (`Int`, `Dec`, `Bool`, `Text`, `List[Int]`, `List[Text]`, up to 4, after an optional `ctx: Ctx`; any other type is K013): `tenaxo test` runs it with generated values (`--cases=N`, default 100) and shrinks a failure to the smallest case, printed with `--seed=S` to repeat it. Guard the inputs you don't care about with an `if` (e.g. `if amount >= 0.0 { ... }`).
- Hermetic I/O tests: `test fn t(ctx: Ctx)` with `tenaxo test --sandbox`: each test gets a fresh empty folder (paths are relative to it), a fixed clock (`--clock=MS`) and optional starting files (`--fixtures=DIR`).

## 5. Libraries
Standard modules in `std/` (json, csv, math, path, time, regex, strings, lists, money, stats, url, html, http, template, kv): `python3 tools/tnpkg.py std json` copies one to `deps/std/`, then `import "deps/std/json.tnax"` and call `json.parse(...)`.

## 6. What Tenaxo is for (tell the user before you start)
- Good fit: command-line programs, data processing (CSV/JSON, exact money with `Dec`), small web services on Linux, code whose I/O you want to limit with `--allow`, and checking another implementation (same logic in Tenaxo and elsewhere, compare the outputs).
- Not a fit: mobile apps (there is no Android or iOS target and no access to platform APIs such as installed apps, permissions, USB or the keystore: use Kotlin/Swift), GUIs, and anything where an unaudited compiler is a risk (it is experimental; no human security expert has audited it).
- WebAssembly (`build --wasm`) runs in node, wasmtime or a browser, but only with WASI: files, args and clock, no sockets and no platform APIs.

## 7. Don't
- Don't edit `tenaxo.py` if you are changing the compiler: edit `src/` and run `python3 tools/bundle.py` (CI checks `--check`).
- Don't pass `--ffi` (calling C) unless the task needs C: it turns off Tenaxo's guarantees for that call.
- Don't trust a passing `run` alone: add a `test fn` for the behaviour you changed.
