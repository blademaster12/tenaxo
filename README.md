# Tenaxo

*From Latin **tenax**: holding fast.*

<!-- llms-summary -->
**A small, statically typed language that compiles to native binaries through C, with exact decimals, explicit errors and no ambient authority.**

[![CI](https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml/badge.svg)](https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**English** · [Español](README.es.md)

> [!WARNING]
> **Experimental (v0.11.0).** Linux only. Tenaxo was built with AI agents and tested adversarially by other AI agents. **No human security expert has audited it.** Don't use it yet for money, for production, or to compile code from people you don't trust.

```tenaxo
pure fn apr(rate8h: Dec) -> Dec {
    return rate8h * 3.0 * 365.0
}

fn parse(line: Text) -> Maybe[Text] {
    let cols = split(line, ",")
    if len(cols) != 2 { return None }
    let rate = parse_dec(trim(cols[1]))?
    return Some("\(cols[0]): \(apr(rate))")
}

fn main() {
    for line in ["BTC,0.0001", "oops"] {
        match parse(line) {
            Some(t) => { print(t) }
            None => { print("bad line:", line) }
        }
    }
    print(0.1 + 0.2 == 0.3)
}
```

```text
BTC: 0.1095
bad line: oops
true
```

## Why Tenaxo

- **Honest numbers.** `Int` is 64-bit and overflow stops the program instead of wrapping. `Dec` is an exact decimal with 12 fractional digits, so `0.1 + 0.2` is `0.3`. The two never mix implicitly.
- **No null, no exceptions.** A missing value is `Maybe[T]`, a failure is `Result[T]`, `?` propagates both, and `match` must cover every case.
- **Purity is checked.** A `pure fn` cannot perform effects, not even through a generic function or a callback.
- **Capabilities, not ambient authority.** A program that declares `use io` can't touch files, arguments, stderr, the clock or the network until you grant it with `--allow`. There is no process spawning and no access to environment variables. Calling C (`extern fn`) is the one way out, and it has to be accepted at compile time with `--ffi`.
- **Memory is managed for you.** Reference counting without a garbage collector. Updates happen in place when nobody else holds the value.
- **Errors for people and tools.** Every error has a stable code, a position and a hint. `--json` gives the same thing to editors and agents.
- **One file.** The compiler is `tenaxo.py`: Python standard library and `gcc`, nothing else.

## Quick start

Using a coding agent (Claude Code, Codex, Cursor…)? Paste this:

```text
Set up Tenaxo from https://github.com/blademaster12/tenaxo and read its skill (skills/tenaxo/SKILL.md).
```

Or by hand:

You need Linux, Python 3 and `gcc`.

```sh
git clone https://github.com/blademaster12/tenaxo.git
cd tenaxo
./tenaxo.py run ejemplos/hola.tnax        # compile and run
./tenaxo.py build ejemplos/funding.tnax   # native binary: ejemplos/funding
./tenaxo.py check ejemplos/funding.tnax   # type-check only (add --json for tools)
./tenaxo.py test ejemplos/pruebas.tnax    # run its `test fn`
./tenaxo.py fmt ejemplos/pruebas.tnax     # canonical formatting
```

Granting capabilities:

```sh
./tenaxo.py run ejemplos/cli_args.tnax --allow args --allow write --allow stderr --allow read:ejemplos/datos -- funding.csv
```

Run `./tenaxo.py` directly when you can: it starts Python in isolated mode, which `python3 tenaxo.py` does not.

New in 0.4:

```sh
./tenaxo.py build ejemplos/hola.tnax --wasm      # WebAssembly; run it with: node tools/run-wasm.mjs ejemplos/hola.wasm
./tenaxo.py run prog.tnax --allow net:api.example.com   # http_get / http_post, only to that host
./tenaxo.py run ejemplos/hola.tnax --fast        # no optimisation, faster compile while developing
./tenaxo.py test ejemplos/pruebas.tnax --jobs=4  # tests in parallel
TENAXO_CC=clang ./tenaxo.py run ejemplos/hola.tnax
python3 tools/tnpkg.py std json                  # JSON from the standard library into deps/
python3 tools/tnpkg.py add https://github.com/USER/REPO --as lib   # a package pinned to a commit
```

New in 0.5:

```sh
./tenaxo.py check prog.tnax --lang=en           # messages in English (also TENAXO_LANG=en, or any non-Spanish locale)
./tenaxo.py build prog.tnax --debug-info        # gdb/lldb stop and step on .tnax lines: gdb -ex 'break prog.tnax:12' ./prog
./tenaxo.py run prog.tnax --ffi --link=m        # extern fn sqrt(x: Dec) -> Dec: call C libraries
python3 tools/repl/tenaxo_repl.py               # try the language line by line
python3 tools/bench/compare/compare.py          # Tenaxo vs C, Node.js and Python (results: docs/BENCHMARKS.md)
```

- `par_map(xs, f)`: `map` on all CPU cores for pure functions (any element type since 0.7, any result type since 0.8).
- Standard library modules written in Tenaxo, each checked against Python: `std/json`, `std/csv`, `std/math`, `std/path`, `std/time`, `std/regex` (linear time), `std/strings`. Copy one into your project or use `python3 tools/tnpkg.py std NAME`.
- Starts about 2.5× faster: the compiled compiler is kept in `~/.cache/tenaxo-py` (`TENAXO_NO_PYCACHE=1` turns it off).
- Deep mutual tail recursion works with gcc on x86-64, clang and WebAssembly (#10); three generic programs the checker used to reject now compile (#2).
- macOS and Windows: through Docker or WSL, see [docs/PLATFORMS.md](docs/PLATFORMS.md). New to the language? [Tenaxo in 10 minutes](docs/TUTORIAL.md).

New in 0.6: property tests (`test fn t(x: Int)`, shrinking), `tenaxo test --sandbox`, and `skills/tenaxo/SKILL.md` for coding agents.

New in 0.7:

```sh
./tenaxo.py new demo                             # a project that runs and passes its tests
./tenaxo.py build prog.tnax --wasm               # `use io` works in WebAssembly too (files, args, clock; not http):
node tools/run-wasm.mjs prog.wasm --allow read:datos --allow write
python3 ejemplos/backtest/check.py               # funding-rate backtester, checked against Python number by number
```

- `par_map` over lists of any type, with pure lambdas that capture texts, lists, maps and structs (atomic reference counts only in programs that use it; checked with ThreadSanitizer). Results of any type since 0.8.
- `std/money` (exact rounding modes, money formatting and parsing, largest-remainder allocation) and `std/stats` (mean, median, variance, stddev, percentile; never aborts on overflow).

New in 0.11:

```sh
./tenaxo.py explain K020                         # what an error code means, a wrong and a right example, and the fix
./tenaxo.py doctor                               # is this machine ready? (gcc, clang, wasm, cache, temp folder, space)
./tenaxo.py build prog.tnax --timings            # time of each phase: lex, parse, check+codegen, cc, ...
./tenaxo.py self-update                          # install the latest release (sha256-checked); --rollback goes back
```

New in 0.8:

```sh
./tenaxo.py doc std/money.tnax                   # Markdown reference of a module's pub items (signatures + comments)
./tenaxo.py build prog.tnax --debug-info         # no absolute host path in the binary any more (like Cargo's trim-paths)
```

- `par_map` returns any type: texts, lists, structs, `Maybe`… (`par_map(xs, pure fn(x: Int) -> Text { ... })`).
- `std/strings`: `split_once`, `rsplit_once`, `replace_first`. `std/math`: `div_ceil`, `mod_ceil`, `div_round`.

New in 0.9: checked contracts.

```tenaxo
pure fn isqrt(n: Int) -> Int {
    requires(n >= 0)
    ensures(result * result <= n)
    ...
}
```

A broken contract stops the program (exit 70) with `contract broken in 'isqrt': requires(n >= 0)`; `tenaxo doc` lists the contracts with the signature.

New in 0.10: web programs.

```tenaxo
use io

import "std/http.tnax" as http

fn handle(ctx: Ctx, req: HttpRequest) -> HttpResponse {
    match http.match_route("/hello/:name", req.path) {
        Some(p) => { return http.text_ok("hello") }
        None => { return http.not_found() }
    }
}

fn main(ctx: Ctx) -> Int {
    match serve(ctx, 8080, handle) {
        Ok(_) => { return 0 }
        Err(_) => { return 1 }
    }
}
```

`./tenaxo.py run app.tnax --allow serve:8080`. A complete app with an HTML form, a JSON API and file storage: [`ejemplos/notas/`](ejemplos/notas/main.tnax). Also `serve_state` (in-memory state between requests), `std/url`, `std/html`, `std/template` (HTML templates escaped against XSS) and `std/kv` (persistent key-value store). A shop with sessions, cart and orders that survive a restart: [`ejemplos/tienda/`](ejemplos/tienda/main.tnax).

Rebuilding an unchanged program reuses the binary from `~/.cache/tenaxo` (`TENAXO_NO_CACHE=1` turns it off).
Editor: VS Code extension in [`editors/textmate`](editors/textmate) (colours, live errors, formatting, outline).

## A quick tour

```tenaxo
enum Shape {
    Circle(Dec)
    Rect(Dec, Dec)
}

pure fn area(s: Shape) -> Dec {
    match s {
        Circle(r) => { return 3.14159 * r * r }
        Rect(w, h) => { return w * h }
    }
}

fn largest[T](xs: List[T], score: pure fn(T) -> Dec) -> Maybe[T] {
    var best = get(xs, 0)?
    for x in xs {
        if score(x) > score(best) { best = x }
    }
    return Some(best)
}

test fn rect_area() {
    assert_eq(area(Rect(2.0, 3.5)), 7.0)
}

fn main() {
    let shapes = [Circle(1.0), Rect(2.0, 3.5)]
    print(largest(shapes, area))
    print(map(shapes, area))
}
```

### Property tests and hermetic I/O tests

```tenaxo
pure fn pages(rows: Int) -> Int {
    return rows / 25
}

test fn all_rows_fit(rows: Int) {
    if rows >= 0 and rows < 100000 {
        assert(pages(rows) * 25 >= rows)
    }
}
```

`tenaxo test` runs it with 100 generated values and shrinks the failure: `smallest case (…): rows = 1; repeat with --seed=0`.
With `tenaxo test --sandbox`, a `test fn t(ctx: Ctx)` gets its own empty folder for `read_file`/`write_file`, a fixed clock and optional `--fixtures=DIR`.

There are also structs, `Map[K, V]`, lambdas, modules (`import "util.tnax" as u`, with `pub` exports) and a text library. The [Spanish guide](README.es.md) is a longer tutorial, and [`SPEC.md`](SPEC.md) is the full reference ([English translation](docs/SPEC.en.md)). Every program in [`ejemplos/`](ejemplos) runs.

## Good to know

- **Messages in English or Spanish.** Error messages follow `--lang`, `TENAXO_LANG` or your locale (Spanish for `es_*`, English otherwise). The specification and the code comments are in Spanish; error codes are stable.
- **Tested on Linux with glibc**: x86-64 with gcc 11, 12, 13, 14 and 16, and ARM64 with gcc 13. The full test battery runs in CI on x86-64 with gcc 16 (Kali rolling container); the core sections also run with clang. musl is untested; macOS and Windows run it through Docker or WSL ([docs/PLATFORMS.md](docs/PLATFORMS.md)).
- **Known limits** are listed in `SPEC.md`, section 5 («Límites»).
- **Tenaxo was called Kilo** for its first hours in public. The language is the same; only the name, the file extension (`.tnax`) and the command changed.

## Tests

```sh
./test.sh                                 # quick check, under a minute or two
python3 tests/run_tests.py --only special # one section
python3 tests/run_tests.py --fuzz 300     # everything: fuzzers, ASan and UBSan; about two hours on 2 cores
python3 tests/run_tests.py --shard 2/6    # one sixth of it (CI runs the six shards in parallel)
```

## Roadmap

Ideas, not promises. Open an issue if you want to take one:

- Native macOS support (the file sandbox needs a port of `O_PATH` and `/proc/self/fd`)

## Contributing

Bug reports, small programs that break the compiler, documentation and features are all welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). For security problems, please follow [SECURITY.md](SECURITY.md) instead of opening an issue.

## License

[MIT](LICENSE)
