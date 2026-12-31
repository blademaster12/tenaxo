# ---------------------------------------------------------------- tiempos de las fases (v0.11)
# (v0.11) `--timings`: mide con time.perf_counter() cada fase del compilador (idea de las «startup phase» del Gateway de
# OpenClaw). El registro es global y pequeño: sin la opción no se mide nada (ni se nota: el coste es un `if` por fase).
# Fases: lex, parse, modules (si hay imports), check+codegen, cc (gcc/clang; `cache` si el binario salió de la caché),
# install (build), run (run), tests (test) y total (desde que empieza main() hasta antes de salir).
import time

TIMINGS_ON = False        # ¿está activo `--timings`?
TIMINGS = {}              # fase -> milisegundos (acumulado)
_T0 = [0.0]              # instante de arranque (perf_counter)
_PATCHED = [False]       # ¿ya están puestos los cronómetros? (timings_patch)


def timings_start():
    """Arranca el reloj de `total`: se llama al principio de main()."""
    global TIMINGS_ON
    TIMINGS_ON = True
    TIMINGS.clear()
    _T0[0] = time.perf_counter()


def timings_stop():
    """Apaga el registro (al salir de main()): sin --timings no se mide ni se escribe nada."""
    global TIMINGS_ON
    TIMINGS_ON = False
    TIMINGS.clear()


def timings_add(name, ms):
    """Suma `ms` a la fase `name`."""
    if TIMINGS_ON:
        TIMINGS[name] = TIMINGS.get(name, 0.0) + ms


def timings_total():
    """Milisegundos desde que empezó main() (o 0 si no está activo)."""
    if not TIMINGS_ON:
        return 0.0
    return (time.perf_counter() - _T0[0]) * 1000.0


def timings_line():
    """La línea humana: `tiempos: lex 1.2 ms · parse 3.4 ms · ... · total 812.0 ms`."""
    parts = [f"{k} {v:.1f} ms" for k, v in TIMINGS.items()]
    parts.append(f"total {timings_total():.1f} ms")
    return tr("tiempos: " + " · ".join(parts))


def timings_json():
    """El objeto JSON: {"lex": 1.2, ...} en milisegundos con un decimal (más `total`)."""
    out = {k: round(v, 1) for k, v in TIMINGS.items()}
    out["total"] = round(timings_total(), 1)
    return out


class Phase:
    """Cronómetro de una fase: `with Phase("lex"): ...` suma el tiempo a la fase.

    Sin `--timings` no hace casi nada (un `if` y la salida del `with`): no se llama ni a perf_counter."""

    __slots__ = ("name", "t0")

    def __init__(self, name):
        self.name = name
        self.t0 = 0.0

    def __enter__(self):
        if TIMINGS_ON:
            self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        if TIMINGS_ON:
            timings_add(self.name, (time.perf_counter() - self.t0) * 1000.0)
        return False


def _timed(name, fn):
    """Envuelve `fn` para que su tiempo vaya a la fase `name` (el resto de argumentos se pasa tal cual)."""
    def wrapper(*a, **kw):
        with Phase(name):
            return fn(*a, **kw)
    wrapper.__name__ = getattr(fn, "__name__", name)
    wrapper.__doc__ = getattr(fn, "__doc__", None)
    return wrapper


def timings_patch():
    """Engancha los cronómetros del lexer, el parser, los módulos y el codegen.

    Se hace aquí, y no dentro de cada módulo, para que `10_lexer.py`, `20_parser.py`, `60_modules.py` y `70_fmt.py`
    no cambien: se envuelven sus funciones desde fuera (solo cuando `--timings` está activo).

    `compile_src` abarca las otras tres fases, así que su tiempo se mide entero y se le resta lo ya medido:
    la fase `check+codegen` es lo que queda (comprobación de tipos y generación del C)."""
    global lex, Parser, read_confined, compile_src
    if not TIMINGS_ON or _PATCHED[0]:      # (árbitro v11-B F1) una sola vez por proceso: sin envolver dos veces
        return
    _PATCHED[0] = True
    lex = _timed("lex", lex)
    Parser.program = _timed("parse", Parser.program)
    read_confined = _timed("modules", read_confined)

    _orig = compile_src

    def wrapper(*a, **kw):
        t0 = time.perf_counter()
        try:
            return _orig(*a, **kw)
        finally:
            todo = (time.perf_counter() - t0) * 1000.0
            dentro = TIMINGS.get("lex", 0.0) + TIMINGS.get("parse", 0.0) + TIMINGS.get("modules", 0.0)
            timings_add("check+codegen", max(0.0, todo - dentro))
    wrapper.__name__ = getattr(_orig, "__name__", "compile_src")
    wrapper.__doc__ = getattr(_orig, "__doc__", None)
    compile_src = wrapper
