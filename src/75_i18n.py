# ---------------------------------------------------------------- idioma de los mensajes (v0.5)
# Los mensajes del compilador se escriben en español en el código; en inglés se traducen AL MOSTRARLOS (solo cuando hay algo que
# decir: un programa sin errores no pasa por aquí, así que compilar no es más lento). Idioma: --lang=en|es, si no TENAXO_LANG, si
# no el locale (LC_ALL, LC_MESSAGES, LANG): «es…» → español; cualquier otro → inglés. El C de un programa en inglés lleva sus
# mensajes de ejecución en inglés (el idioma queda fijado al compilar; la caché distingue los dos porque el C es distinto).
LANG = None


def lang():
    global LANG
    if LANG is None:
        v = os.environ.get("TENAXO_LANG", "")
        if v not in ("en", "es"):
            v = next((os.environ[k] for k in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(k)), "")
            v = "es" if v.lower().startswith("es") else "en"
        LANG = v
    return LANG


HELP_EN = """Tenaxo v""" + VERSION + """ - compiler from Tenaxo to C (hardened native binary).

Usage:
  tenaxo.py run   file.tnax [--allow CAP]... [-- ARG...]   compile and run (CAP: read, write, stderr, args, clock,
                                       net, net:HOST, read:DIR, write:DIR, serve:PORT; ARG... are the program arguments, visible only with --allow args)
  tenaxo.py build file.tnax [-o x]       compile to a native binary
  tenaxo.py check file.tnax [--json]     only check (for humans or AIs)
  tenaxo.py c     file.tnax              show the generated C
  tenaxo.py fmt   file.tnax [--check] [--write]   format (stdout; --check: exit 1 if it would change; --write: atomic)
  tenaxo.py fix   file.tnax [--check] [--write]   modernize without changing what the program does (stdout; --check: exit 1
                                       if there is something to fix; --write: atomic; e.g. `not (a == b)` -> `a != b`)
  tenaxo.py test  file.tnax [--allow CAP]... [--filter=TEXT] [--jobs=N]   run the `test fn`s (one process per test; N at a time)
  tenaxo.py doc   file.tnax [--json]     Markdown reference of the module's `pub` items (signatures and comments)
  tenaxo.py explain KNNN [--json]       what an error code means, a wrong and a right example, and how to fix it
  tenaxo.py doctor [--json]     check the machine: what is missing to compile and how to fix it (compiles nothing)
  tenaxo.py new   NAME   create the folder NAME with a minimal project (main.tnax, lib.tnax, tests.tnax, README.md, .gitignore)
  tenaxo.py self-update [--version vX.Y.Z] [--rollback] [--list] [--json]   install the latest published version (or the given one) in
                                       $TENAXO_HOME (or ~/.local/share/tenaxo) and point current at it; --rollback goes back to the previous one
  tenaxo.py check|test DIR/lib/m.tnax --root DIR   the file is a module of project DIR: its `import`s are looked up from DIR
Options: --sanitize (ASan+UBSan, for testing), --mem-limit=MB (16..1024, default 1024; only run, build and test),
          --debug (with run, build and test: show gcc's output if the generated C fails, and gcc warnings that are not errors), --json (all subcommands),
          --fast (run, build and test: compile without optimizing, faster while developing),
          --deny-warnings (run, build, check and test: if there are compiler warnings, they are printed and the exit code is 1),
          --wasm (build: WebAssembly WASI with clang, e.g. node tools/run-wasm.mjs or wasmtime; `use io` works, http does not),
          --timings (check, c, run, build and test: measures the time of each phase and writes it at the end to stderr: "timings: lex 1.2 ms · ..."),
          --lang=en|es (language of the messages; default: TENAXO_LANG, else the locale: Spanish for es_*, English otherwise)
Environment: TENAXO_CC=gcc|clang (C compiler; gcc by default), TENAXO_NO_CACHE=1 (do not use the binary cache in ~/.cache/tenaxo),
          TENAXO_LANG=en|es
Exit codes: 0 ok; 1 compile error or failed test; 2 wrong usage; 3 internal Tenaxo failure; 69 something missing on the machine (K903: gcc,
          temporary folder); 70 runtime error; 74 could not write the output; 75 program killed by a signal; 128+N signal N to tenaxo.py. SPEC §6.
"""
_TR = None
# tools/bundle.py pone aquí src/i18n_en.json (compacto): {"m": mensajes del compilador, "c": literales del C de ejecución}
_TR_DATA = r"""@I18N_EN_JSON@"""


def _tr_tables():
    global _TR
    if _TR is None:
        data = json.loads(_TR_DATA)
        exact, tmpl, frag = data["m"], [], []
        for es, en in exact.items():
            if re.search(r"(?<!\{)\{\d+\}", es):
                parts = re.split(r"(?<!\{)\{(\d+)\}", es.replace("{{", "\0").replace("}}", "\1"))
                lit = lambda t: re.escape(t.replace("\0", "{").replace("\1", "}"))
                rx = "".join(lit(p) if i % 2 == 0 else "(.*?)" for i, p in enumerate(parts))
                nlit = sum(len(p) for p in parts[::2])
                tmpl.append((nlit, re.compile(rx, re.S), es, en, parts[0] != "" and parts[-1] != "" and nlit >= 8))
            elif len(es) >= 4:
                frag.append((es, en))
        tmpl.sort(key=lambda x: -x[0])
        frag.sort(key=lambda x: -len(x[0]))
        _TR = (exact, tmpl, frag, data["c"])
    return _TR


def _fill(en, groups):
    out = en.replace("{{", "\0").replace("}}", "\1")
    out = re.sub(r"\{(\d+)\}", lambda m: groups[int(m.group(1))] if int(m.group(1)) < len(groups) else m.group(0), out)
    return out.replace("\0", "{").replace("\1", "}")


def _tr_hole(x, tmpl):
    """Un hueco de una plantilla: por defecto son DATOS DEL USUARIO (un nombre de test, una ruta, una version, un alias) y
    se copian TAL CUAL. Solo se traducen si el hueco es por si mismo un MENSAJE completo del compilador (una plantilla con
    huecos, p. ej. el envoltorio 'tenaxo: {0}' con dentro otro mensaje): asi se traduce el mensaje anidado y no se corrompe
    el dato del usuario. Nunca se usa la tabla de palabras sueltas (`exact`): por eso un test llamado `actual` salia como
    `current` y una ruta con `nada` como `nothing`."""
    if not x or not isinstance(x, str):
        return x
    for _, rx, es, en, _inner in tmpl:
        m = rx.fullmatch(x)
        if m:
            return _fill(en, list(m.groups()))
    return x


def tr(s, depth=0):
    """Texto de un mensaje en el idioma elegido (en español, tal cual).

    (v0.11, revisión) Los HUECOS de una plantilla son DATOS DEL USUARIO (rutas, nombres de test, versiones, alias, tipos):
    se copian tal cual, SIN traducir. Traducirlos hacía que un test llamado `actual` saliera como `current` y una ruta
    con `nada` como `nothing`: el mensaje en inglés ya no hablaba del nombre que el usuario escribió. Solo se traduce el
    texto literal de la plantilla (y el mensaje anidado, si el hueco es un mensaje completo: `_tr_hole`).
    `depth` ya no se usa: antes servía para traducir los huecos recursivamente (y de ahí el defecto)."""
    if not s or not isinstance(s, str) or lang() == "es":
        return s
    exact, tmpl, frag, _ = _tr_tables()
    if s in exact:
        return exact[s]
    for _, rx, es, en, _inner in tmpl:
        m = rx.fullmatch(s)
        if m:
            return _fill(en, [_tr_hole(x, tmpl) for x in m.groups()])   # huecos: dato del usuario o mensaje anidado
    for _, rx, es, en, inner in tmpl:
        if inner:
            s = rx.sub(lambda m: _fill(en, [_tr_hole(x, tmpl) for x in m.groups()]), s)
    for es, en in frag:
        if es in s:
            s = s.replace(es, en)
    return s


def tr_line(s):
    """Una línea ya compuesta (stderr de Tenaxo): solo plantillas completas; lo que va en los huecos (rutas, nombres de
    test, versiones) es dato del usuario y se copia tal cual, salvo que sea un mensaje completo del compilador."""
    if not s or lang() == "es":
        return s
    exact, tmpl, _, _ = _tr_tables()
    if s in exact:
        return exact[s]
    for _, rx, es, en, _inner in tmpl:
        m = rx.fullmatch(s)
        if m:
            return _fill(en, [_tr_hole(x, tmpl) for x in m.groups()])   # huecos: dato del usuario o mensaje anidado
    return s


_TR_C = None


def tr_c(csrc):
    """C de un programa con los mensajes de ejecución en el idioma elegido: cada literal C que es un mensaje conocido, entero.
    Una sola pasada (sin las tablas de mensajes del compilador, que solo se preparan si hay un error que mostrar)."""
    global _TR_C
    if lang() == "es":
        return csrc
    if _TR_C is None:
        tab = json.loads(_TR_DATA)["c"]
        _TR_C = (tab, re.compile(r'"(' + "|".join(re.escape(k) for k in sorted(tab, key=len, reverse=True)) + r')"'))
    tab, rx = _TR_C
    return rx.sub(lambda m: '"' + tab[m.group(1)] + '"', csrc)


