#!/usr/bin/env -S python3 -I -S
"""Tenaxo v0.10.0 (H1-H8, v0.4–v0.10) - compilador de Tenaxo a C (binario nativo endurecido).

Uso:
  tenaxo.py run   archivo.tnax [--allow CAP]... [-- ARG...]   compila y ejecuta (CAP: read, write, stderr, args, clock,
                                       net, net:HOST, read:DIR, write:DIR, serve:PUERTO; ARG... son los argumentos del programa, solo visibles con --allow args)
  tenaxo.py build archivo.tnax [-o x]    compila a binario nativo
  tenaxo.py check archivo.tnax [--json]  solo comprueba (humanos o IAs)
  tenaxo.py c     archivo.tnax           muestra el C generado
  tenaxo.py fmt   archivo.tnax [--check] [--write]   formatea (stdout; --check: código 1 si cambiaría; --write: atómico)
  tenaxo.py fix   archivo.tnax [--check] [--write]   moderniza sin cambiar lo que hace el programa (stdout; --check: código 1
                                       si hay algo que arreglar; --write: atómico; p. ej. `not (a == b)` -> `a != b`)
  tenaxo.py test  archivo.tnax [--allow CAP]... [--filter=TEXTO] [--jobs=N]   ejecuta los `test fn` (un proceso por test; N a la vez)
  tenaxo.py doc   archivo.tnax [--json]  referencia en Markdown de lo `pub` del módulo (firmas y comentarios)
  tenaxo.py explain KNNN [--json]       qué significa un código de error, un ejemplo mal y bien, y cómo arreglarlo
  tenaxo.py doctor [--json]   revisa el equipo: qué falta para compilar y cómo arreglarlo (no compila nada)
  tenaxo.py new   NOMBRE   crea la carpeta NOMBRE con un proyecto mínimo (main.tnax, lib.tnax, tests.tnax, README.md, .gitignore)
  tenaxo.py self-update [--version vX.Y.Z] [--rollback] [--list] [--json]   instala la última versión publicada (o la indicada) en
                                       $TENAXO_HOME (o ~/.local/share/tenaxo) y deja current apuntando a ella; --rollback vuelve a la anterior
  tenaxo.py check|test DIR/lib/m.tnax --root DIR   el archivo es un módulo del proyecto DIR: sus `import` se buscan desde DIR
Opciones: --sanitize (ASan+UBSan, para pruebas), --mem-limit=MB (16..1024, por defecto 1024; solo run, build y test),
          --debug (con run, build y test: muestra la salida de gcc si falla el C generado y los avisos de gcc que no son error), --json (todos los subcomandos),
          --fast (run, build y test: compila sin optimizar, para ir más rápido mientras se desarrolla),
          --deny-warnings (run, build, check y test: si hay avisos del compilador, se escriben y el código de salida es 1),
          --wasm (build: WebAssembly WASI con clang, p. ej. node tools/run-wasm.mjs o wasmtime; con `use io`, sin http),
          --timings (check, c, run, build y test: mide el tiempo de cada fase y lo escribe al final en stderr: «tiempos: lex 1.2 ms · ...»),
          --lang=en|es (idioma de los mensajes; por defecto TENAXO_LANG o, si no, el locale: español con es_*, inglés con los demás)
Entorno: TENAXO_CC=gcc|clang (compilador de C; gcc por defecto), TENAXO_NO_CACHE=1 (no usar la caché de binarios de ~/.cache/tenaxo),
          TENAXO_LANG=en|es
Códigos de salida: 0 bien; 1 error de compilación o test fallido; 2 uso incorrecto; 3 fallo interno de Tenaxo; 69 falta algo en el equipo (K903: gcc,
          carpeta temporal); 70 error de ejecución; 74 no se pudo escribir la salida; 75 programa muerto por una señal; 128+N señal N a tenaxo.py. SPEC §6.
"""
try:        # (v0.11, batería g2/m6) un Ctrl-C mientras se ponen los manejadores (antes de `_signal.signal(SIGINT, …)`) también
    # sale con 130 y el aviso, no con una traza de KeyboardInterrupt
    import _signal, posix, sys


    def _early(sig, _frame):
        """(m6 de la auditoría global r2) Señal mientras aún se cargan los módulos: no hay hijos ni temporales, se sale sin más."""
        try:
            posix.write(2, f"tenaxo: interrumpido por la señal {sig}\n".encode())
        except OSError:
            pass
        posix._exit(128 + sig)


    if __name__ == "__main__":      # lo primero que se ejecuta: ni una importación antes (cada una es una ocasión para un KeyboardInterrupt)
        for _s in (_signal.SIGINT, _signal.SIGTERM, _signal.SIGHUP, _signal.SIGQUIT):
            if _signal.getsignal(_s) != _signal.SIG_IGN:        # (nohup: una señal ignorada se sigue ignorando)
                _signal.signal(_s, _early)

except KeyboardInterrupt:
    import posix as _posix
    try:
        _posix.write(2, "tenaxo: interrumpido por la señal 2\n".encode())
    except OSError:
        pass
    _posix._exit(130)

def _std_only():
    """(r5) Solo se importa de la biblioteca estándar: ni de la carpeta de tenaxo.py, ni de PYTHONPATH (una entrada vacía o relativa es la
    carpeta actual: un `json.py` del proyecto se ejecutaría al compilarlo), ni un .pyc de PYTHONPYCACHEPREFIX. `./tenaxo.py` ya arranca con
    -I -S; con `python3 tenaxo.py`, lo que Python carga antes de esta línea no está en manos de Tenaxo (SPEC §5.5)."""
    ver = "python%d.%d" % sys.version_info[:2]
    dirs = [f"{p}/{lib}" for p in (sys.base_prefix, sys.base_exec_prefix) for lib in (sys.platlibdir, "lib")]
    std = {f"{d}/{x}" for d in dirs for x in (ver, ver + "/lib-dynload", "python%d%d.zip" % sys.version_info[:2])}
    own = getattr(sys, "_stdlib_dir", None)     # (una instalación con otra disposición)
    if own:
        std |= {own, own + "/lib-dynload"}
    sys.pycache_prefix = None
    keep = [p for p in sys.path if p in std]
    if not any(not p.endswith((".zip", "/lib-dynload")) for p in keep):
        posix.write(2, "tenaxo: no se encuentra la biblioteca estándar de Python (¿PYTHONHOME?); usa ./tenaxo.py o python3 -I tenaxo.py\n".encode())
        posix._exit(69)
    sys.path[:] = keep


if __name__ == "__main__":      # antes de la primera importación que no es interna del intérprete
    _std_only()

# ----8<---- (v0.5) tools/bundle.py: lo que sigue va dentro de _TENAXO_SRC (ver _boot) ----8<----
import json, os, re, subprocess, tempfile

VERSION = "0.11.0"
DEC_SCALE = 10 ** 12
DEC_DIGITS = 12
INT_MAX = 2 ** 63 - 1
INT_MIN = -2 ** 63
DEC_RAW_MAX = 2 ** 127 - 1
MAX_SOURCE_BYTES = 1_000_000
# Límite del parser: cuenta bloques Y niveles de expresión (la recursión real del parser).
# La SPEC garantiza bloques anidados hasta 120; cada programa legal añade niveles de expresión
# encima (condiciones, argumentos), así que el límite del parser es bloques(120) + margen de expresión.
MAX_DEPTH = 260
MAX_BLOCKS = 120
MAX_CHAIN = 500
MAX_AST_DEPTH = 1500
MAX_TOKENS = 120_000
RESERVED = {"None", "Some", "Ok", "Err", "print", "read_line", "text", "dec", "int", "len", "get",
            "push", "set", "parse_int", "parse_dec", "round", "main",
            # (v0.11) deprecated("texto"): el aviso de que una fn está obsoleta (como requires/ensures, al principio del cuerpo)
            "deprecated"}


class TenaxoError(Exception):
    def __init__(self, code, msg, line, col, hint=""):
        super().__init__(msg)
        self.code, self.msg, self.line, self.col, self.hint = code, msg, line, col, hint


