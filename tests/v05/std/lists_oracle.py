#!/usr/bin/env python3
# Oráculo diferencial de std/lists.tnax contra Python (la semántica de itertools y de las listas).
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (listas de Int y de Text, con longitudes de 0 a 6, y
#     tamaños de trozo de -1 a 4) y añade una lista de casos fijos para cubrir los bordes;
#  2. escribe un programa Tenaxo temporal en una carpeta de trabajo que copia
#     std/lists.tnax a lib/ e imprime, por caso, el resultado de chunks, flatten, take, drop,
#     reverse, zip, zip_with, interleave, unique_by, unique_text y unique_int;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python:
#     - chunks son trozos de n elementos, con el último más corto (n <= 0 -> sin trozos);
#     - flatten aplana UN nivel;
#     - take/drop/reverse/zip/interleave/unique tienen la semántica de las listas de Python;
#  4. termina con código 0 si todo coincide ("lists oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/lists_oracle.py   (desde la raíz del repo)
import itertools
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "lists.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/lists"

SEED = 20270102
N_CASES = 400
# casos por programa: el C generado crece, pero el gcc no tarda (20 programas).
POR_PROGRAMA = 20


def lit_text(s):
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


def lista_int(xs):
    """La lista de enteros; la vacía se escribe con la variable tipada `vacia_i` (K047 si no)."""
    if not xs:
        return "vacia_i"
    return "[" + ", ".join(str(x) for x in xs) + "]"


def lista_text(xs):
    """La lista de textos; la vacía se escribe con la variable tipada `vacia_t` (K047 si no)."""
    if not xs:
        return "vacia_t"
    return "[" + ", ".join(lit_text(x) for x in xs) + "]"


def lista_listas_int(xss):
    """La lista de listas; la vacía se escribe con la variable tipada `vacia_ll` (K047 si no)."""
    if not xss:
        return "vacia_ll"
    return "[" + ", ".join(lista_int(xs) for xs in xss) + "]"


def esperado(caso):
    """La línea que Python calcula para un caso."""
    xs, ys, n, txts, xss = caso
    if n > 0:
        trozos = [xs[i:i + n] for i in range(0, len(xs), n)]
    else:
        trozos = []
    plano = [x for sub in xss for x in sub]
    z = [[a, b] for a, b in zip(xs, ys)]
    inter = []
    for a, b in itertools.zip_longest(xs, ys):
        if a is not None:
            inter.append(a)
        if b is not None:
            inter.append(b)
    uniq = list(dict.fromkeys(xs))
    uniq_t = list(dict.fromkeys(txts))
    partes = [
        "|".join(str(len(t)) for t in trozos),                   # chunks: los tamaños
        "|".join(",".join(str(x) for x in t) for t in trozos),    # chunks: el contenido
        ",".join(str(x) for x in plano),                          # flatten
        ",".join(str(x) for x in (xs[:n] if n > 0 else [])),      # take
        ",".join(str(x) for x in (xs[n:] if n > 0 else xs)),      # drop
        ",".join(str(x) for x in reversed(xs)),                   # reverse
        "|".join("%d:%d" % (p[0], p[1]) for p in z),               # zip
        ",".join(str(a + b) for a, b in zip(xs, ys)),             # zip_with (suma)
        ",".join(str(x) for x in inter),                          # interleave
        ",".join(str(x) for x in uniq),                           # unique_int
        ",".join(uniq_t),                                         # unique_text
    ]
    return "\t".join(partes)


def cuerpo(caso, k):
    """Las líneas de Tenaxo que imprimen un caso."""
    xs, ys, n, txts, xss = caso
    l = []
    l.append("    let c%d = lists.chunks(%s, %d)" % (k, lista_int(xs), n))
    l.append("    var sz%d = \"\"" % k)
    l.append("    var sc%d = \"\"" % k)
    l.append("    for t in c%d {" % k)
    l.append("        if len(sz%d) > 0 { sz%d = sz%d + \"|\" }" % (k, k, k))
    l.append("        if len(sc%d) > 0 { sc%d = sc%d + \"|\" }" % (k, k, k))
    l.append("        var inner%d = \"\"" % k)
    l.append("        var primero%d = true" % k)
    l.append("        for x in t {")
    l.append("            if not primero%d { inner%d = inner%d + \",\" }" % (k, k, k))
    l.append("            inner%d = inner%d + text(x)" % (k, k))
    l.append("            primero%d = false" % k)
    l.append("        }")
    l.append("        sz%d = sz%d + text(len(t))" % (k, k))
    l.append("        sc%d = sc%d + inner%d" % (k, k, k))
    l.append("    }")
    l.append("    print(sz%d)" % k)
    l.append("    print(sc%d)" % k)
    l.append("    let f%d = lists.flatten(%s)" % (k, lista_listas_int(xss)))
    l.append("    print(texto_de_ints(f%d))" % k)
    l.append("    let t%d = lists.take(%s, %d)" % (k, lista_int(xs), n))
    l.append("    print(texto_de_ints(t%d))" % k)
    l.append("    let d%d = lists.drop(%s, %d)" % (k, lista_int(xs), n))
    l.append("    print(texto_de_ints(d%d))" % k)
    l.append("    let r%d = lists.reverse(%s)" % (k, lista_int(xs)))
    l.append("    print(texto_de_ints(r%d))" % k)
    l.append("    let z%d = lists.zip(%s, %s)" % (k, lista_int(xs), lista_int(ys)))
    l.append("    var zs%d = \"\"" % k)
    l.append("    var zp%d = true" % k)
    l.append("    for p in z%d {" % k)
    l.append("        if not zp%d { zs%d = zs%d + \"|\" }" % (k, k, k))
    l.append("        zs%d = zs%d + text(p[0]) + \":\" + text(p[1])" % (k, k))
    l.append("        zp%d = false" % k)
    l.append("    }")
    l.append("    print(zs%d)" % k)
    l.append("    let zw%d = lists.zip_with(%s, %s, pure fn(a: Int, b: Int) -> Int { return a + b })"
             % (k, lista_int(xs), lista_int(ys)))
    l.append("    print(texto_de_ints(zw%d))" % k)
    l.append("    let il%d = lists.interleave(%s, %s)" % (k, lista_int(xs), lista_int(ys)))
    l.append("    print(texto_de_ints(il%d))" % k)
    l.append("    let u%d = lists.unique_int(%s)" % (k, lista_int(xs)))
    l.append("    print(texto_de_ints(u%d))" % k)
    l.append("    let ut%d = lists.unique_text(%s)" % (k, lista_text(txts)))
    l.append("    print(texto_de_textos(ut%d))" % k)
    return l


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        xs = [rng.randint(-9, 9) for _ in range(rng.randint(0, 6))]
        ys = [rng.randint(-9, 9) for _ in range(rng.randint(0, 6))]
        n = rng.choice([-1, 0, 1, 2, 3, 4, 7])
        txts = [rng.choice(["a", "b", "", "ñ", "c"]) for _ in range(rng.randint(0, 5))]
        xss = [[rng.randint(-9, 9) for _ in range(rng.randint(0, 3))]
               for _ in range(rng.randint(0, 3))]
        casos.append((xs, ys, n, txts, xss))
    # casos fijos, para que el programa nunca esté vacío y para cubrir los bordes
    casos.append(([], [], 3, [], []))
    casos.append(([1], [2], 1, ["a"], [[1]]))
    casos.append(([1, 2, 3], [], 2, ["a", "a"], [[], [1, 2], []]))
    casos.append(([5, 5, 5], [7, 7], 0, ["z", "y", "z"], [[1, 1], [2]]))
    casos.append(([1, 2, 3, 4, 5], [10, 20, 30], 2, ["a", "b", "a", "c"], [[1], [2, 3], [4, 5]]))

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="lists-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "lists.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/lists.tnax"',
                    "pure fn texto_de_ints(xs: List[Int]) -> Text {",
                    "    var s = \"\"",
                    "    var primero = true",
                    "    for x in xs {",
                    "        if not primero { s = s + \",\" }",
                    "        s = s + text(x)",
                    "        primero = false",
                    "    }",
                    "    return s",
                    "}",
                    "pure fn texto_de_textos(xs: List[Text]) -> Text {",
                    "    var s = \"\"",
                    "    var primero = true",
                    "    for x in xs {",
                    "        if not primero { s = s + \",\" }",
                    "        s = s + x",
                    "        primero = false",
                    "    }",
                    "    return s",
                    "}",
                    "fn main() {",
                    "    let vacia_ll: List[List[Int]] = []",
                    "    let vacia_i: List[Int] = []",
                    "    let vacia_t: List[Text] = []"]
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
                print("lists oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa 11 líneas de salida
            if len(salida) != 11 * len(trozo):
                print("lists oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)), file=sys.stderr)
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
                    print("  diferencia %d (xs=%r ys=%r n=%r)" % (i, casos[i][0], casos[i][1], casos[i][2]), file=sys.stderr)
                    print("    obtenida  : %r" % g, file=sys.stderr)
                    print("    esperada  : %r" % e, file=sys.stderr)
        if diffs:
            print("lists oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("lists oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
