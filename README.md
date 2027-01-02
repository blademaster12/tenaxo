<p align="center">
  <img src="docs/assets/banner.svg" alt="Tenaxo programming language: compiles to C, exact decimals, explicit errors, no ambient authority" width="100%">
</p>

# Tenaxo: a safe, statically typed programming language that compiles to C and WebAssembly

<!-- llms-summary -->
**A small, statically typed language that compiles to native binaries through C, with exact decimals, explicit errors and no ambient authority.**

<p align="center">
  <a href="https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml"><img src="https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/blademaster12/tenaxo/releases/latest"><img src="https://img.shields.io/github/v/release/blademaster12/tenaxo?color=f2b84b&label=release" alt="Latest Tenaxo release"></a>
  <a href="https://blademaster12.github.io/tenaxo/"><img src="https://img.shields.io/badge/try_it-in_your_browser-7bd88f" alt="Try Tenaxo in your browser"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://blademaster12.github.io/tenaxo/"><b>Playground</b></a> ·
  <a href="docs/TUTORIAL.md"><b>Tutorial</b></a> ·
  <a href="docs/SPEC.en.md">Language reference</a> ·
  <a href="docs/BENCHMARKS.md">Benchmarks</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="README.es.md">Español</a>
</p>

Tenaxo is an open-source programming language for writing command-line tools, data processing scripts and small web services that are **correct by default**. Money is an exact decimal, integer overflow stops the program, there is no `null` and no exceptions, and a program can only read files, use the network or see the clock if you grant it that permission when you run it. The compiler is a single Python file that turns `.tnax` source code into C, and then into a hardened native binary for Linux or a WebAssembly (WASI) module.

> [!WARNING]
> **Experimental (v0.11.0).** Linux only. Tenaxo was built with AI agents and tested adversarially by other AI agents. **No human security expert has audited it.** Don't use it yet for money, for production, or to compile code from people you don't trust.

## Contents

- [Hello, Tenaxo](#hello-tenaxo)
- [Why Tenaxo](#why-tenaxo)
- [Install Tenaxo](#install-tenaxo)
- [Commands](#commands)
- [Language tour](#language-tour)
- [Standard library](#standard-library)
- [Performance](#performance)
- [What Tenaxo is for](#what-tenaxo-is-for)
- [FAQ](#faq)
- [Roadmap](#roadmap) · [Contributing](#contributing) · [License](#license)

## Hello, Tenaxo

A small program that parses a CSV line, computes an annual rate with exact decimals and handles bad input without exceptions:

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

- **Exact decimal arithmetic.** `Dec` is a fixed-point decimal with 12 fractional digits, so `0.1 + 0.2` is exactly `0.3`: no floating-point surprises in prices, balances or rates. `Int` is 64-bit and overflow stops the program instead of wrapping. The two never mix implicitly.
- **No null, no exceptions.** A missing value is `Maybe[T]`, a failure is `Result[T]`, the `?` operator propagates both, and `match` must cover every case.
- **Checked purity.** A `pure fn` cannot perform side effects, not even through a generic function or a callback.
- **Capability-based security.** A program that declares `use io` can't touch files, arguments, stderr, the clock or the network until you grant it with `--allow` (for example `--allow read:data`). There is no process spawning and no access to environment variables. Calling C (`extern fn`) is the one way out, and it has to be accepted at compile time with `--ffi`.
- **Automatic memory management.** Reference counting without a garbage collector; values are updated in place when nobody else holds them.
- **Errors for people and AI agents.** Every compile error has a stable code, a position and a hint, and `tenaxo explain K020` shows a wrong and a right example. With `--json`, editors and coding agents get the same information.
- **Fast native code.** Faster than Node.js and Python in all five [benchmarks](docs/BENCHMARKS.md), and on par with C on loops, while still checking every overflow, index and division.
- **One file, no dependencies.** The compiler is `tenaxo.py`: it needs only the Python standard library and `gcc` (or `clang`).

## Install Tenaxo

**Try it first in your browser:** the [Tenaxo playground](https://blademaster12.github.io/tenaxo/) runs the examples compiled to WebAssembly, with nothing to install.

**Download the compiler** (Linux, Python 3.10+ and `gcc` or `clang`), checked against the release's `SHA256SUMS`:

```sh
curl -LO https://github.com/blademaster12/tenaxo/releases/latest/download/tenaxo.py
curl -LO https://github.com/blademaster12/tenaxo/releases/latest/download/SHA256SUMS
sha256sum -c SHA256SUMS && python3 tenaxo.py self-update   # installs ~/.local/bin/tenaxo; later: tenaxo self-update
tenaxo doctor                                              # is this machine ready? says what is missing and how to fix it
```

**Or clone the repository**, with the examples and the standard library:

```sh
git clone https://github.com/blademaster12/tenaxo.git
cd tenaxo
./tenaxo.py run ejemplos/hola.tnax        # compile and run
./tenaxo.py build ejemplos/funding.tnax   # native binary (~26 KB): ejemplos/funding
./tenaxo.py new demo                      # a new project that runs and passes its tests
```

**With a coding agent** (Claude Code, Codex, Cursor…), paste this:

```text
Set up Tenaxo from https://github.com/blademaster12/tenaxo and read its skill (skills/tenaxo/SKILL.md).
```

macOS and Windows work through Docker or WSL; see [docs/PLATFORMS.md](docs/PLATFORMS.md). New to the language? Read [Tenaxo in 10 minutes](docs/TUTORIAL.md).

## Commands

| Command | What it does |
|---|---|
| `tenaxo run FILE [--allow CAP]…` | Compile and run. Capabilities: `read`, `write`, `read:DIR`, `write:DIR`, `args`, `stderr`, `clock`, `net:HOST`, `serve:PORT` |
| `tenaxo build FILE [-o OUT] [--wasm]` | Build a hardened native binary, or a WebAssembly (WASI) module |
| `tenaxo check FILE [--json]` | Type-check only; `--json` for editors and agents |
| `tenaxo test FILE [--sandbox]` | Run the `test fn`s, including property-based tests with shrinking, each in its own process |
| `tenaxo fmt FILE [--check] [--write]` | Format the code in the canonical style |
| `tenaxo fix FILE [--check] [--write]` | Modernize the code without changing what it does (`not (a == b)` → `a != b`) |
| `tenaxo doc FILE` | Generate a Markdown reference of a module's `pub` items |
| `tenaxo c FILE` | Show the generated C, to read it or to audit it |
| `tenaxo explain KNNN` | Explain an error code with a wrong and a right example |
| `tenaxo doctor` | Check gcc, clang, WebAssembly, the cache and the temporary folder |
| `tenaxo new NAME` | Create a new project with a test |
| `tenaxo self-update [--rollback]` | Install the latest release (sha256-checked, smoke-tested) or go back |

Useful options: `--lang=en|es` (message language), `--timings` (time of each compiler phase), `--debug-info` (debug `.tnax` lines in gdb or lldb), `--sanitize` (ASan and UBSan), `--fast`, `--deny-warnings`. Tooling: a VS Code extension in [`editors/textmate`](editors/textmate) (syntax highlighting, live errors, formatting, outline), a package manager (`python3 tools/tnpkg.py add URL`) and a REPL (`python3 tools/repl/tenaxo_repl.py`).

## Language tour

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

The language also has structs, `Map[K, V]`, lambdas, generics, modules (`import "util.tnax" as u` with `pub` exports), checked contracts (`requires(n >= 0)`, `ensures(result >= 0)`), `deprecated("use new()")` warnings, and `par_map` to run a pure function on all CPU cores.

<details>
<summary><b>Property-based testing and hermetic I/O tests</b></summary>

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

`tenaxo test` runs it with 100 generated values and shrinks a failure to the smallest case: `smallest case (…): rows = 1; repeat with --seed=0`. With `tenaxo test --sandbox`, a `test fn t(ctx: Ctx)` gets its own empty folder for `read_file`/`write_file`, a fixed clock and optional `--fixtures=DIR`.

</details>

<details>
<summary><b>Web servers and web apps</b></summary>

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

Run it with `./tenaxo.py run app.tnax --allow serve:8080`. `serve` is a native HTTP/1.1 server with limits against slow and malformed clients, and on SIGINT/SIGTERM it drains open requests for up to 5 seconds. Two complete web apps are included: [`ejemplos/notas/`](ejemplos/notas/main.tnax) (HTML form, JSON API, file storage) and [`ejemplos/tienda/`](ejemplos/tienda/main.tnax) (sessions, shopping cart and orders that survive a restart).

</details>

## Standard library

Written in Tenaxo itself, and each module is checked against Python's behaviour. Copy one into your project or run `python3 tools/tnpkg.py std NAME`.

| Data | Text | Numbers | Web | Time and files |
|---|---|---|---|---|
| [`json`](std/json.tnax), [`csv`](std/csv.tnax), [`kv`](std/kv.tnax), [`lists`](std/lists.tnax) | [`strings`](std/strings.tnax), [`regex`](std/regex.tnax) (linear time) | [`math`](std/math.tnax), [`money`](std/money.tnax), [`stats`](std/stats.tnax) | [`http`](std/http.tnax), [`url`](std/url.tnax), [`html`](std/html.tnax), [`template`](std/template.tnax) | [`time`](std/time.tnax), [`path`](std/path.tnax) |

## Performance

Same algorithm and same output in every language, on a 2-core x86-64 server with gcc 16 `-O2`. Tenaxo checks every integer operation for overflow, every index and every division; the C versions do not. Lower is better.

| Benchmark | Tenaxo | C | Node.js | Python |
|---|---:|---:|---:|---:|
| fib | 217 ms | 62 ms | 469 ms | 4,827 ms |
| loops | 742 ms | 738 ms | 1,347 ms | 70,818 ms |
| lists | 411 ms | 608 ms | 1,665 ms | 4,417 ms |
| maps | 195 ms | — | 362 ms | 542 ms |
| text | 154 ms | — | 254 ms | 405 ms |

Details and how to reproduce them: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## What Tenaxo is for

- **Good fit:** command-line tools, data processing (CSV, JSON, exact money with `Dec`), small web services on Linux, code whose file and network access you want to limit, and checking another implementation by writing the same logic in Tenaxo and comparing the outputs.
- **Not a fit:** mobile apps (there is no Android or iOS target and no access to platform APIs: use Kotlin or Swift), graphical user interfaces, and, for now, anything where an unaudited compiler is a risk.

## FAQ

**Is Tenaxo ready for production?**
Not yet. It is experimental, and no human security expert has audited it. It has a large automated test battery (about 4,700 tests with fuzzers, ASan and UBSan) and every feature goes through rounds of independent AI reviewers that try to break it, but that is not a substitute for a human audit.

**Which platforms does Tenaxo support?**
Linux with glibc on x86-64 (gcc 11, 12, 13, 14, 16 and clang) and ARM64 (gcc 13). macOS and Windows work through Docker or WSL. Android and iOS are not supported. Any program can also be compiled to WebAssembly (WASI) and run in Node.js, wasmtime or a browser.

**How does Tenaxo handle money and decimals?**
With `Dec`, a fixed-point decimal type with 12 fractional digits: `0.1 + 0.2 == 0.3` is `true`. [`std/money`](std/money.tnax) adds rounding modes, money formatting and parsing, and fair allocation of amounts.

**Is Tenaxo memory safe?**
It has no pointers and no manual memory management: values are reference-counted, indexes are checked and integer overflow stops the program. Only `extern fn` (calling C, behind `--ffi`) can break those guarantees.

**Why compile to C?**
C runs everywhere and gcc and clang produce fast, hardened binaries. It also keeps the compiler small enough to fit in one Python file.

**Can AI coding agents write Tenaxo?**
Yes. Errors come with stable codes and hints (also as JSON), `tenaxo explain` teaches each error, and [`skills/tenaxo/SKILL.md`](skills/tenaxo/SKILL.md) tells an agent how to set up, write, check and test Tenaxo code. There is also an [`llms.txt`](site/llms.txt).

**Where is the full documentation?**
The [tutorial](docs/TUTORIAL.md), the [language reference](docs/SPEC.en.md) (original in Spanish: [`SPEC.md`](SPEC.md)), the [Spanish guide](README.es.md) and the [changelog](CHANGELOG.md). Known limits are listed in `SPEC.md`, section 5 («Límites»). Messages are available in English and Spanish (`--lang`, `TENAXO_LANG` or your locale).

## Roadmap

Ideas, not promises. Open an issue if you want to take one:

- Native macOS support (the file sandbox needs a port of `O_PATH` and `/proc/self/fd`)

## Tests

```sh
./test.sh                                 # quick check, a minute or two
python3 tests/run_tests.py --only v11_kv  # one section
python3 tests/run_tests.py --fuzz 300     # everything: fuzzers, ASan and UBSan; about two hours on 2 cores
python3 tests/run_tests.py --shard 2/6    # one sixth of it (CI runs the six shards in parallel)
```

## Contributing

Bug reports, small programs that break the compiler, documentation and features are all welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). For security problems, please follow [SECURITY.md](SECURITY.md) instead of opening an issue.

Tenaxo was called Kilo for its first hours in public. The language is the same; only the name, the file extension (`.tnax`) and the command changed.

## License

Tenaxo is free and open-source software under the [MIT license](LICENSE).
