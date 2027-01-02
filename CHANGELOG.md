# Changelog

The detailed history, in Spanish, is in section 7 of [`SPEC.md`](SPEC.md).

## Unreleased

New
- `std/lists`: list operations written in Tenaxo, next to the ones the internal library already has (`map`, `filter`, `fold`, `sort`, `push`…). `chunks(xs, n)` splits into pieces of n; `flatten(xss)` joins a list of lists into one (one level only); `take(xs, n)` and `drop(xs, n)` cut from the ends (n <= 0 gives an empty list or the whole list, never an error); `reverse(xs)` turns it around; `zip(xs, ys)` pairs them and stops at the shorter one (each pair is a list of two, because there are no generic structs); `zip_with(xs, ys, f)` combines each pair with a function; `interleave(xs, ys)` alternates them; `unique_by(xs, eq)` drops the repeats (the equality is a function, because `==` does not exist for a generic type), with `unique_text` and `unique_int` as shortcuts. All of them are pure and generic, and they work with any element type.
- `tenaxo fix FILE [--check] [--write] [--json]`: a modernizer that writes more modern code that does exactly the same thing (inspired by the Go 1.26 "modernizers"). The modernizers are syntactic, so the result can be checked: the rewritten file has to produce exactly the same output as the original. `not (a == b)` → `a != b` (M001–M006), `not (X)` → `not X` when X is a postfix expression (M007). `--check` never writes and exits 1 if there is anything to fix; `--write` rewrites the file atomically. It does not touch what it cannot prove safe: the rule is that removing the parentheses must not change the syntactic tree, so it skips a `not (...)` with an `and`/`or` inside, more than one comparison inside, a comparison next to it (that would chain comparisons), an operator inside (that would change the grouping), a prefix unary in front of it (`not not (a == b)`, where the unary would apply only to the first operand) or an operator that binds tighter than a comparison in front of it (`a + not (b == c)`, where the `!=` would sink below the `+`).

## 0.11.0 — 2026-12-31

New: tools (ideas taken from OpenClaw)
- `tenaxo explain KNNN`: what every error code means, a wrong and a right example (checked by the tests) and how to fix it, in English and Spanish. Compile errors in `--json` point to it (`"explain"`).
- `tenaxo doctor`: checks gcc, clang, WebAssembly (by compiling a tiny program, so a missing `wasi-libc` is caught and named), the binary cache, a temporary folder in RAM, free space, the locale and Python, and says how to fix each problem (`--json` too).
- Known C compiler issues (`cc/known-issues` in `tenaxo doctor`): gcc older than 11, and gcc older than 15 on arm64 (deep mutual recursion is not a tail call there).
- `--timings` for check, c, run, build and test: the time of each phase.
- Every `--json` object has `"schemaVersion": 1`.
- `tenaxo self-update`: versioned installs with a sha256 check, a smoke test, an atomic switch and `--rollback`. Releases now ship `tenaxo.py` and `SHA256SUMS`.
- `llms.txt` and a documentation map (`docs/MAP.md`), generated and checked in CI.
- `deprecated("use new(); removed in 0.13")` as the first statement of a function: every call warns (`W001`, with file:line:col), the program and its C stay the same; `--deny-warnings` turns warnings into exit 1 (for CI).
Incompatible
- `fnv1a64` and `deprecated` are new built-in names: a program that declared its own function, variable or parameter with one of these names must rename it (K011/K023).

Fixed
- The landing page (`site/index.html`) no longer hides two commands that exist: its «Tools» section listed the commands by hand and `tenaxo fix` (since v0.12) and `tenaxo c` were missing, so a visitor who discovers the commands on the page never learned they existed. The same bug the `--help` had (fixed in the previous cycle) was in the page. The page now also has a «Standard library» section with the 15 modules of `std/`.
- The README tables of commands (English and Spanish) now include `tenaxo c FILE`, which showed the generated C and was in `--help` but in no table.
- The English messages no longer translate the parts that are the user's own data (a test name, a path, a version, an alias). A test called `actual` used to be reported as `current` and a path containing `nada` as `nothing`; now the name the user wrote is the name that is shown. The text of the message itself is still translated, and so is a message nested inside another one.

Changed
- `std/kv`: files carry an integrity seal (FNV-1a 64); a changed or truncated file is an `Err` instead of loading silently. Old files still load. New built-in `fnv1a64(text)` (FNV-1a 64 in hex) computes the seal in C, so saving and loading are as fast as before.
- `serve`/`serve_state`: SIGINT/SIGTERM now drain for up to 5 s from the signal (half-sent responses finish, no new connections); a second signal exits at once. A handler already running is not interrupted: the server exits when it returns.

## 0.10.0 — 2026-12-30

New: web programs
- `serve(ctx, port, handler)`: an HTTP/1.1 server in the native binary (`--allow serve:PORT` on 127.0.0.1, `serve:0.0.0.0:PORT` on all interfaces). The handler is `fn(Ctx, HttpRequest) -> HttpResponse` and can read and write files with the Ctx. One thread with `poll`, up to 256 connections, 10 s per connection, limits on headers (16 KiB, 64) and body (1 MiB); malformed or ambiguous requests (bare LF, folded headers, `Transfer-Encoding`, conflicting `Content-Length`, non-UTF-8, pipelining) are refused before the handler; invalid responses (CR/LF in headers, framing headers, bad status) become a 500. SIGINT/SIGTERM stop it cleanly with `Ok(requests served)`.
- `serve_state(ctx, port, initial, handler)`: the same with a `Map[Text, Text]` state that the handler receives and returns (`HttpState { response, state }`), kept in memory between requests.
- `std/http` (responses, redirects, headers, routing with `/users/:id`), `std/url` (`url_decode`, `url_encode`, `parse_query`) `std/html` (`escape`, `tag`, `page`) and `std/template` (`{{name}}` escaped for HTML, `{{{name}}}` raw, `render_list`).
- `random_token(ctx)`: 128 random bits as 32 hex digits from the system generator, for session ids and tokens.
- `std/kv`: a persistent key-value store in a text file (`load`, `save`, `encode`, `decode`), to keep `serve_state` across restarts.
- `ejemplos/tienda/`: a shop with sessions (cookie), cart, exact totals, orders and state that survives a restart.
- `ejemplos/notas/`: a complete web app (HTML form, JSON API, one page per note, file storage).

## 0.9.0 — 2026-12-30

New
- Checked contracts: `requires(cond)` and `ensures(cond)` as the first statements of a function body. `requires` is checked on entry, `ensures` at every `return` with `result` = the returned value; a broken contract is a runtime error (exit 70) naming the function and the contract. `tenaxo doc` shows them next to the signature. Programs without contracts compile to the same binary.

## 0.8.0 — 2026-12-30

New
- `par_map` returns any type (texts, lists, structs, `Maybe`…): an object allocated in one thread can be released by another (the live-object count is atomic too in programs that use `par_map`). Checked with ThreadSanitizer and the leak check of `--sanitize`.
- `tenaxo doc FILE`: a Markdown reference of the module's `pub` items, with their signatures and the comment above each one (`--json` too).
- `std/strings`: `split_once`, `rsplit_once`, `replace_first`. `std/math`: `div_ceil`, `mod_ceil`, `div_round`. Checked against Python.

Fixed
- `--debug-info` no longer puts the absolute path of the source (and so the user name) or of the temporary build folder into the binary: `#line` paths are relative to the main file's folder (like Cargo's `trim-paths`).
- The nightly fuzz no longer reports a test file whose `main` was mutated away (it passes `check` by design).

## 0.7.0 — 2026-12-29

New
- `par_map` over lists of any type, with pure lambdas that capture texts, lists, Maps and structs (threads only read them). In programs that use `par_map`, reference counts are atomic, a `push` or concatenation that shares a buffer claims its slot atomically, and all threads share one memory limit (the same as `map`). Results are still `Int`, `Dec` or `Bool`. Programs without `par_map` compile to the same binary as before. Checked with ThreadSanitizer (gcc and clang).
- `use io` in WebAssembly: files, arguments and clock through WASI preopens (`node tools/run-wasm.mjs prog.wasm --allow read:DIR …`). Symbolic links, `..`, absolute paths, FIFOs and devices are refused as in the native binary; only `http_get`/`http_post` are refused at compile time.
- `tenaxo new NAME`: a minimal project (program, library, tests with a property test, README, .gitignore) that runs and passes its tests, in English or Spanish.
- `std/money` (exact rounding modes, money formatting and parsing, largest-remainder allocation) and `std/stats` (mean, median, variance, stddev, percentile; never aborts on overflow), each checked against Python's `decimal`.
- `ejemplos/backtest/`: a funding-rate strategy backtester (CSV with `use io`, 200-point parallel sweep with `par_map`), checked number by number against an independent Python reference.
- Tests for every compile error code that had none.

Fixed (found by adversarial referees)
- WebAssembly: reading or writing a FIFO inside an allowed folder hung forever; large reads and writes through pipes failed (Node gives non-blocking pipes).
- The exit-74 message ("error writing the output") was written with a fixed length: in English it printed 3 bytes past the string.
- `par_map` gave each thread a fixed share of the memory limit (1/(n+1) each), so it ran out of memory long before the limit.
- Runtime messages that were still in Spanish with `--lang=en` (disk full, too many open files, the binary's usage line, the leak check), and the i18n check that could not see them.

## 0.6.0 — 2026-12-29

New
- Property tests: a `test fn` with parameters (`Int`, `Dec`, `Bool`, `Text`, `List[Int]`, `List[Text]`) runs with generated values and shrinks a failure to the smallest case (`--cases=N`, `--seed=S`).
- `tenaxo test --sandbox`: each test gets a fresh folder for its files, a fixed clock (`--clock=MS`) and optional starting files (`--fixtures=DIR`).
- `skills/tenaxo/SKILL.md` and `AGENTS.md`: instructions for coding agents ("Set up Tenaxo … and read its skill").
- `docs/SPEC.en.md`: the specification in English.

Fixed
- `tnpkg remove std/NAME` now works, and removes `deps/std/` with the last module (#7).

## 0.5.0 — 2026-12-28

New
- Error messages in English or Spanish (#1): `--lang=en|es`, `TENAXO_LANG`, or the locale (Spanish for `es_*`, English otherwise). Runtime errors follow the language the program was compiled with.
- `extern fn`: call C functions (`Int`, `Bool`, `Dec` as `double`, `Text` as `const char *`). Needs `--ffi`; `--link=NAME` links a library.
- `par_map(xs, f)`: `map` on all cores for pure functions over `Int`, `Dec` or `Bool`. Programs that don't use it compile to the same binary as before.
- `--debug-info`: gdb and lldb stop and step on `.tnax` lines.
- Standard library modules written in Tenaxo, each checked against Python: `std/csv`, `std/math`, `std/path`, `std/time`, `std/regex` (linear time), `std/strings`.
- REPL: `tools/repl/tenaxo_repl.py`.
- Benchmarks: `tools/bench/bench.py` (the compiler itself, with `--compare`) and `tools/bench/compare/compare.py` (Tenaxo vs C, Node.js and Python).
- `docs/TUTORIAL.md` (Tenaxo in 10 minutes), six more browser examples (#9), `docs/PLATFORMS.md` (WSL, Docker, dev container) and a `Dockerfile`.

Faster
- The compiler starts about 2.5× faster (`check` 150 ms → 60 ms, `build` about 30 % faster): its compiled code is kept in `~/.cache/tenaxo-py`. `TENAXO_NO_PYCACHE=1` turns it off.

Fixed
- Deep mutual tail recursion no longer depends on gcc 16's optimizer: it works with gcc 11-16 on x86-64, clang (`musttail`) and WebAssembly (#10). Still not on arm64 with gcc 13 or 14, nor when a borrowed `Text`/`Maybe` argument is passed (SPEC §4).
- Three valid generic programs the checker rejected now compile (#2).
- Language server formatting edits now end at the actual end of the original document, using UTF-16 character offsets (#11, thanks @THEclaudi1).

Changed
- `par_map` is a new reserved name.
- The test scripts pin `TENAXO_LANG=es` (the expected messages are Spanish); CI also checks that every message has a translation.

## 0.4.0 — 2026-12-26

New
- `std/json.tnax`: strict JSON parser and printer written in Tenaxo (checked against Python's `json` on 820 random documents), plus `from_code()` for `\uXXXX`.
- `http_get` / `http_post` (libcurl). A program reaches only the hosts given with `--allow net:HOST` (or any host with `--allow net`).
- `tenaxo.py build --wasm`: WebAssembly (wasm32-wasi) with clang. `node tools/run-wasm.mjs prog.wasm` runs it; the website runs the examples in the browser.
- Build cache in `~/.cache/tenaxo`: rebuilding an unchanged program does not call gcc (0.66 s → 0.16 s). `TENAXO_NO_CACHE=1` turns it off.
- `--fast` (no optimisation, for development), `TENAXO_CC=clang`, and `tenaxo test --jobs=N` (tests in parallel, same report).
- Language server (`tools/lsp/tenaxo_lsp.py`): live errors, formatting, outline. The VS Code extension (0.2) uses it.
- Package manager `tools/tnpkg.py`: `add` from a git URL pinned to a commit, `install`, `verify` (sha256 of every file), `remove`, `std`.
- `src/`: the compiler split by stage; `tools/bundle.py` rebuilds the single `tenaxo.py`.

Fixed
- With clang: `--sanitize` reported a stack overflow as an ASan error instead of exit 70, and a C compiler killed by the CPU limit was reported as an internal error instead of K902.

Tests and CI
- Full battery in CI, in 6 parallel shards (gcc 16 container), core sections with clang, nightly fuzzing.
- The test harness handles SIGINT itself (a battery started with `nohup` no longer fails the SIGINT cases).

## 0.3.1 — 2026-12-25

- The language is now called **Tenaxo**. It was published as Kilo a few hours earlier.
- The compiler is `tenaxo.py`, source files end in `.tnax` and environment variables start with `TENAXO_`.
- Nothing else changes: apart from the name, the generated C is the same.

## 0.3 — 2026-12-25

First public release.

- Reference-counted memory with in-place updates
- `enum` with data, exhaustive `match`, `Map[K, V]`
- Functions as values, lambdas, generic functions, `map` / `filter` / `fold` / `sort` / `sort_by`
- `?` for `Maybe` and `Result`
- Text library with UTF-8 support, string interpolation and slices
- Capability-based I/O: files, arguments, stderr, clock and exit codes
- Modules with `pub` exports, confined to the project directory
- `tenaxo fmt`, `tenaxo test` and "did you mean" suggestions
- Works where gcc already defines `_FORTIFY_SOURCE` (Ubuntu 22.04)

Versions 0.1 and 0.2 were internal.
