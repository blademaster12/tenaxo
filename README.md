<p align="center">
  <img src="docs/assets/banner.svg" alt="Tenaxo: compiles to C, exact decimals, explicit errors, no ambient authority" width="100%">
</p>

<!-- llms-summary -->
**A small, statically typed language that compiles to native binaries through C, with exact decimals, explicit errors and no ambient authority.**

<p align="center">
  <a href="https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml"><img src="https://github.com/blademaster12/tenaxo/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/blademaster12/tenaxo/releases/latest"><img src="https://img.shields.io/github/v/release/blademaster12/tenaxo?color=f2b84b&label=release" alt="Latest release"></a>
  <a href="https://blademaster12.github.io/tenaxo/"><img src="https://img.shields.io/badge/try_it-in_your_browser-7bd88f" alt="Try it in your browser"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="https://blademaster12.github.io/tenaxo/"><b>Playground</b></a> ·
  <a href="docs/TUTORIAL.md"><b>Tutorial</b></a> ·
  <a href="SPEC.md">Spec</a> (<a href="docs/SPEC.en.md">English</a>) ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="README.es.md">Español</a>
</p>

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
- **Errors for people and tools.** Every error has a stable code, a position and a hint; `tenaxo explain K020` tells you what it means and how to fix it. `--json` gives the same thing to editors and agents.
- **Fast enough.** Faster than Node.js and Python in all five [benchmarks](docs/BENCHMARKS.md), and on par with C on loops, while checking every overflow, index and division.
- **One file.** The compiler is `tenaxo.py`: Python standard library and `gcc` (or `clang`), nothing else.

## Get started

**In your browser:** the [playground](https://blademaster12.github.io/tenaxo/) runs the examples compiled to WebAssembly, no install needed.

**With a coding agent** (Claude Code, Codex, Cursor…), paste this:

```text
Set up Tenaxo from https://github.com/blademaster12/tenaxo and read its skill (skills/tenaxo/SKILL.md).
```

**By hand.** You need Linux, Python 3.10+ and `gcc` (or `clang`).

```sh
git clone https://github.com/blademaster12/tenaxo.git
cd tenaxo
./tenaxo.py doctor                        # is this machine ready? says what is missing and how to fix it
./tenaxo.py run ejemplos/hola.tnax        # compile and run
./tenaxo.py build ejemplos/funding.tnax   # native binary (~26 KB): ejemplos/funding
./tenaxo.py new demo                      # a new project that runs and passes its tests
```

Or just the compiler, checked against the release's `SHA256SUMS`:

```sh
curl -LO https://github.com/blademaster12/tenaxo/releases/latest/download/tenaxo.py
curl -LO https://github.com/blademaster12/tenaxo/releases/latest/download/SHA256SUMS
sha256sum -c SHA256SUMS && python3 tenaxo.py self-update   # installs ~/.local/bin/tenaxo; later: tenaxo self-update
```

New to the language? Read [Tenaxo in 10 minutes](docs/TUTORIAL.md). Every program in [`ejemplos/`](ejemplos) runs.

## The toolbox

| Command | What it does |
|---|---|
| `tenaxo run FILE [--allow CAP]…` | Compile and run. Capabilities: `read`, `write`, `read:DIR`, `write:DIR`, `args`, `stderr`, `clock`, `net:HOST`, `serve:PORT` |
| `tenaxo build FILE [-o OUT] [--wasm]` | A hardened native binary, or WebAssembly (WASI) |
| `tenaxo check FILE [--json]` | Type-check only; `--json` for editors and agents |
| `tenaxo test FILE [--sandbox]` | Run the `test fn`s, including property tests with shrinking, each in its own process |
| `tenaxo fmt FILE [--check] [--write]` | Canonical formatting |
| `tenaxo doc FILE` | Markdown reference of a module's `pub` items |
| `tenaxo explain KNNN` | What an error code means, a wrong and a right example, and the fix |
| `tenaxo doctor` | Checks gcc, clang, WebAssembly, the cache and the temporary folder |
| `tenaxo new NAME` | A new project with a test |
| `tenaxo self-update [--rollback]` | Install the latest release (sha256-checked, smoke-tested) or go back |

Useful options: `--lang=en|es` (messages), `--timings` (time of each phase), `--debug-info` (gdb/lldb on `.tnax` lines), `--sanitize` (ASan + UBSan), `--fast`, `--deny-warnings`. Editor: VS Code extension in [`editors/textmate`](editors/textmate) (colours, live errors, formatting, outline). Packages: `python3 tools/tnpkg.py add URL`. A REPL: `python3 tools/repl/tenaxo_repl.py`.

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

Also in the language: structs, `Map[K, V]`, lambdas, generics, modules (`import "util.tnax" as u` with `pub` exports), checked contracts (`requires(n >= 0)`, `ensures(result >= 0)`), `deprecated("use new()")` warnings, and `par_map` on all CPU cores for pure functions.

<details>
<summary><b>Property tests and hermetic I/O tests</b></summary>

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

`tenaxo test` runs it with 100 generated values and shrinks the failure: `smallest case (…): rows = 1; repeat with --seed=0`. With `tenaxo test --sandbox`, a `test fn t(ctx: Ctx)` gets its own empty folder for `read_file`/`write_file`, a fixed clock and optional `--fixtures=DIR`.

</details>

<details>
<summary><b>Web programs</b></summary>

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

`./tenaxo.py run app.tnax --allow serve:8080`. The server is native HTTP/1.1 with limits against slow and malformed clients, and on SIGINT/SIGTERM it drains for up to 5 s. Complete apps: [`ejemplos/notas/`](ejemplos/notas/main.tnax) (HTML form, JSON API, file storage) and [`ejemplos/tienda/`](ejemplos/tienda/main.tnax) (sessions, cart and orders that survive a restart).

</details>

## Standard library

Written in Tenaxo, each module checked against Python. Copy one into your project or run `python3 tools/tnpkg.py std NAME`.

| Data | Text | Numbers | Web | Time and files |
|---|---|---|---|---|
| [`json`](std/json.tnax), [`csv`](std/csv.tnax), [`kv`](std/kv.tnax) | [`strings`](std/strings.tnax), [`regex`](std/regex.tnax) (linear time) | [`math`](std/math.tnax), [`money`](std/money.tnax), [`stats`](std/stats.tnax) | [`http`](std/http.tnax), [`url`](std/url.tnax), [`html`](std/html.tnax), [`template`](std/template.tnax) | [`time`](std/time.tnax), [`path`](std/path.tnax) |

## Good to know

- **Platforms.** Linux with glibc: x86-64 (gcc 11, 12, 13, 14, 16 and clang) and ARM64 (gcc 13). The full test battery runs in CI with gcc 16. macOS and Windows: through Docker or WSL. Android and iOS: not supported ([docs/PLATFORMS.md](docs/PLATFORMS.md)).
- **What it is for.** Command-line tools, data processing with exact money, small web services, and code whose I/O you want to limit. Not for mobile apps (no Android/iOS target or platform APIs) or GUIs, and not yet for anything where an unaudited compiler is a risk.
- **Messages in English or Spanish.** They follow `--lang`, `TENAXO_LANG` or your locale. The specification and the code comments are in Spanish; error codes are stable.
- **How it is checked.** Every feature goes through rounds of independent AI reviewers that try to break it, until they find nothing left to fix, plus a battery of about 4,700 tests with fuzzers, ASan and UBSan.
- **Known limits** are listed in `SPEC.md`, section 5 («Límites»). What changed in each version: [CHANGELOG.md](CHANGELOG.md).
- **Tenaxo was called Kilo** for its first hours in public. The language is the same; only the name, the file extension (`.tnax`) and the command changed.

## Tests

```sh
./test.sh                                 # quick check, a minute or two
python3 tests/run_tests.py --only v11_kv  # one section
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
