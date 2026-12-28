#!/usr/bin/env python3
# Oráculo diferencial de std/path.tnax contra el módulo posixpath de Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (rutas formadas con "a", "bb", ".", "..",
#     "", "/", "//", ".x", "x.tar.gz" y "ñ");
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/path/ que copia
#     std/path.tnax a lib/ e imprime una línea por caso con todas las funciones;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python;
#  4. termina con código 0 si todo coincide ("path oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/path_oracle.py   (desde la raíz del repo)
import os
import posixpath
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "path.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/path"

SEED = 20261228
N_CASES = 320
# 8 casos por programa: el C generado no crece y el gcc no tarda.
POR_PROGRAMA = 8

TOKENS = ["a", "bb", ".", "..", "", "/", "//", ".x", "x.tar.gz", "ñ"]
SEPS = ["/", "//", "/./", "/../", ""]
# extensiones con las que se prueba with_ext (la última es "")
EXTS = ["rs", "", "tar.gz", ".x", "ñ"]


def rand_path(rng):
    n = rng.randint(0, 4)
    parts = [rng.choice(TOKENS) for _ in range(n)]
    s = rng.choice(SEPS).join(parts)
    r = rng.random()
    if r < 0.15:
        s = "/" + s
    elif r < 0.22:
        s = "//" + s
    elif r < 0.28:
        s = s + "/"
    elif r < 0.33:
        s = "/" + s + "/"
    return s


def lit(s):
    """Escapa una cadena de Python a un literal de Tenaxo (una sola línea)."""
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\0":
            out.append("\\0")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def py_split_components(p):
    return [c for c in p.split("/") if c != "" and c != "."]


def py_relative_to(p, base):
    """La semántica de path.relative_to: prefijo por componentes, None si p no está en base."""
    pc = py_split_components(p)
    bc = py_split_components(base)
    if p.startswith("/") != base.startswith("/"):
        return None
    if len(pc) < len(bc):
        return None
    if pc[: len(bc)] != bc:
        return None
    rest = pc[len(bc):]
    return "." if not rest else "/".join(rest)


def py_with_ext(p, e):
    root = posixpath.splitext(p)[0]
    return root if e == "" else root + "." + e


def esperado(caso):
    """La línea que Python calcula para un caso (p, base, extra, ext)."""
    p, base, extra, ext = caso
    comps = py_split_components(p)
    r = py_relative_to(p, base)
    partes = [
        posixpath.join(p, base),                      # join_path(p, base)
        posixpath.join(p, base, extra),               # join_all([p, base, extra])
        posixpath.dirname(p),
        posixpath.basename(p),
        posixpath.splitext(p)[1],                     # ext
        posixpath.splitext(p)[0],                     # stem
        posixpath.normpath(p),
        "abs" if posixpath.isabs(p) else "rel",       # is_abs
        "|".join(comps),                              # split_path
        "None" if r is None else r,                   # relative_to
        py_with_ext(p, ext),                          # with_ext
    ]
    return "\t".join(partes)


def cuerpo(caso, k):
    """Las líneas de Tenaxo que imprimen un caso."""
    p, base, extra, ext = caso
    return [
        "    print(path.join_path(%s, %s))" % (lit(p), lit(base)),
        "    print(path.join_all([%s, %s, %s]))" % (lit(p), lit(base), lit(extra)),
        "    print(path.dirname(%s))" % lit(p),
        "    print(path.basename(%s))" % lit(p),
        "    print(path.ext(%s))" % lit(p),
        "    print(path.stem(%s))" % lit(p),
        "    print(path.normalize(%s))" % lit(p),
        "    if path.is_abs(%s) { print(\"abs\") } else { print(\"rel\") }" % lit(p),
        "    let cs%d = path.split_path(%s)" % (k, lit(p)),
        "    var acc%d = \"\"" % k,
        "    for ci%d in 0..len(cs%d) {" % (k, k),
        "        if ci%d > 0 { acc%d = acc%d + \"|\" }" % (k, k, k),
        "        acc%d = acc%d + cs%d[ci%d]" % (k, k, k, k),
        "    }",
        "    print(acc%d)" % k,
        "    match path.relative_to(%s, %s) {" % (lit(p), lit(base)),
        "        Some(x) => { print(x) }",
        "        None => { print(\"None\") }",
        "    }",
        "    print(path.with_ext(%s, %s))" % (lit(p), lit(ext)),
    ]


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        casos.append((rand_path(rng), rand_path(rng), rand_path(rng), rng.choice(EXTS)))
    # casos fijos, para que el programa nunca esté vacío y para cubrir los bordes
    casos.append(("/a/b/c.tar.gz", "/a", "d", "rs"))
    casos.append(("", "", "", ""))
    casos.append(("///", "//", "/x", "ñ"))
    casos.append(("..", ".", "../..", ".x"))

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="path-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "path.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/path.tnax"', "fn main() {"]
            for k, c in enumerate(trozo):
                prog.extend(cuerpo(c, k))
            prog.append("}")
            with open(mainfile, "w", encoding="utf-8") as f:
                f.write("\n".join(prog) + "\n")
            proc = subprocess.run(
                [sys.executable, TENAXO, "run", mainfile],
                cwd=tmpdir, capture_output=True, text=True, env=env,
            )
            if proc.returncode != 0:
                sys.stderr.write(proc.stdout)
                sys.stderr.write(proc.stderr)
                print("path oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa 11 líneas de salida
            if len(salida) != 11 * len(trozo):
                print("path oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)), file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[11 * j:11 * j + 11]
                lineas_tenaxo.append("\t".join(got))
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (p=%r base=%r extra=%r ext=%r)" % (i, casos[i][0], casos[i][1], casos[i][2], casos[i][3]), file=sys.stderr)
                    print("    obtenida  : %r" % g, file=sys.stderr)
                    print("    esperada  : %r" % e, file=sys.stderr)
        if diffs:
            print("path oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("path oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
