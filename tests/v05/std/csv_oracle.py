#!/usr/bin/env python3
# Oráculo diferencial de std/csv.tnax contra el módulo csv de Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (texto CSV con comas, comillas, saltos de línea
#     y algún UTF-8) y añade una lista de casos fijos para cubrir los bordes;
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/csv/ que copia
#     std/csv.tnax a lib/ e imprime, por caso, el resultado de parse (o el error) y, en los
#     casos de escritura, el resultado de field, row y stringify;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python
#     (csv.reader con strict=True y newline='', csv.writer con QUOTE_MINIMAL y
#     lineterminator='\r\n');
#  4. termina con código 0 si todo coincide ("csv oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/csv_oracle.py   (desde la raíz del repo)
import csv
import io
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "csv.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/csv"

SEED = 20261228
N_CASES = 320
# casos por programa: el C generado no crece y el gcc no tarda.
POR_PROGRAMA = 20

BS = chr(92)
# separadores propios con los que se prueba parse_sep/row_sep (bytes)
SEPS = [59, 9, 124]

# piezas con las que se forma el texto CSV aleatorio
PIEZAS = ["a", "bb", ",", '"', "\n", "\r\n", "\r", " ", "ñ", "", ";", "\t", "x"]
# campos con los que se forma el texto CSV de la parte de escritura
CAMPOS = ["a", "b,c", 'c"d', "e\nf", "g\rh", "", " lead", "trail ", "ñé", "a\\b", '""']


def lit(s):
    """Escapa una cadena de Python a un literal de Tenaxo (una sola línea)."""
    out = []
    for ch in s:
        if ch == BS:
            out.append(BS + BS)
        elif ch == '"':
            out.append(BS + '"')
        elif ch == "\n":
            out.append(BS + "n")
        elif ch == "\t":
            out.append(BS + "t")
        elif ch == "\r":
            out.append(BS + "r")
        elif ch == "\0":
            out.append(BS + "0")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def rand_text(rng):
    n = rng.randint(0, 8)
    return "".join(rng.choice(PIEZAS) for _ in range(n))


def rand_row(rng):
    n = rng.randint(0, 4)
    return [rng.choice(CAMPOS) for _ in range(n)]


# ---- el oráculo de Python


def py_parse(t):
    """(estado, filas) como las ve el csv de Python: strict=True, newline=''."""
    try:
        filas = list(csv.reader(io.StringIO(t, newline=""), strict=True))
    except csv.Error:
        return ("ERR", None)
    return ("OK", filas)


def py_write(filas):
    """El texto que escribe csv.writer con QUOTE_MINIMAL y lineterminator='\\r\\n'."""
    buf = io.StringIO()
    csv.writer(buf, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n").writerows(filas)
    return buf.getvalue()


def py_write_sep(filas, sep):
    buf = io.StringIO()
    csv.writer(buf, delimiter=chr(sep), quoting=csv.QUOTE_MINIMAL,
               lineterminator="\r\n").writerows(filas)
    return buf.getvalue()


# ---- el programa Tenaxo

# escapa un texto para que ocupe una sola línea y se pueda separar por "|"
ESC_TENAXO = r'''
pure fn esc(s: Text) -> Text {
    var r = s
    r = replace(r, "\\", "\\\\")
    r = replace(r, "\n", "\\n")
    r = replace(r, "\r", "\\r")
    r = replace(r, "|", "\\p")
    r = replace(r, "\t", "\\t")
    return r
}
'''


def unesc(s):
    """Lo inverso de esc (en Python)."""
    out = []
    i = 0
    while i < len(s):
        if s[i] == BS and i + 1 < len(s):
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n"); i += 2; continue
            if nxt == "r":
                out.append("\r"); i += 2; continue
            if nxt == "p":
                out.append("|"); i += 2; continue
            if nxt == "t":
                out.append("\t"); i += 2; continue
            if nxt == BS:
                out.append(BS); i += 2; continue
        out.append(s[i]); i += 1
    return "".join(out)


def cuerpo_parse(t, k):
    """Las líneas de Tenaxo que imprimen el resultado de parse de un texto."""
    return [
        '    print("P%d")' % k,
        "    match csv.parse(%s) {" % lit(t),
        '        Ok(filas) => {',
        '            print("OK" + text(len(filas)))',
        "            for i in 0..len(filas) {",
        '                print("R" + text(i) + ":" + text(len(filas[i])) + ":" + join(map(filas[i], pure fn(x: Text) -> Text { return esc(x) }), "|"))',
        "            }",
        "        }",
        '        Err(e) => { print("ERR") }',
        "    }",
    ]


def cuerpo_parse_sep(t, sep, k):
    """Lo mismo, pero con un separador propio."""
    return [
        '    print("S%d")' % k,
        "    match csv.parse_sep(%s, %d) {" % (lit(t), sep),
        '        Ok(filas) => {',
        '            print("OK" + text(len(filas)))',
        "            for i in 0..len(filas) {",
        '                print("R" + text(i) + ":" + text(len(filas[i])) + ":" + join(map(filas[i], pure fn(x: Text) -> Text { return esc(x) }), "|"))',
        "            }",
        "        }",
        '        Err(e) => { print("ERR") }',
        "    }",
    ]


def cuerpo_una_fila(fs, k):
    """Las líneas de Tenaxo que imprimen field y row de una fila."""
    lista = "[" + ", ".join(lit(f) for f in fs) + "]"
    return [
        '    print("W%d")' % k,
        "    print(esc(csv.field(%s)))" % lit(fs[0] if fs else ""),
        "    print(esc(csv.row(%s)))" % lista,
    ]


def cuerpo_filas(filas, k):
    """Las líneas de Tenaxo que imprimen stringify de unas filas."""
    lista = "[" + ", ".join("[" + ", ".join(lit(f) for f in fila) + "]" for fila in filas) + "]"
    return [
        '    print("T%d")' % k,
        "    print(esc(csv.stringify(%s)))" % lista,
    ]


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        casos.append(("parse", rand_text(rng)))
    # casos fijos: los bordes del formato
    fijos = [
        "", "\r\n", "\n", "\n\n", "\r", "a", "a,b", "a,b\r\nc,d", "a,b\r\nc,d\r\n",
        "a,b\r\nc,d\r\n\r\n", "a,", ",", ",,", "a,,b", "a,\"\",b", "\"\"", "\"\"\"\"\"",
        "a,\"b,c\",d", "a,\"b\"\"c\",d", "a,\"b\nc\",d", "a,\"b\r\nc\",d", "a,\"b\rc\",d",
        "a, \"b\",c", "a,\" b\",c", "ab\"cd\"", "a,b\"c", "\"a\"x", "a,\"b\"x", "\"abc",
        "\"", "a\n\nb", "ñ,é", "a,\"ñé\",z", "a\\b,c", "\"a\"\"b\"", "a,\"b\"\"\",c",
    ]
    for t in fijos:
        casos.append(("parse", t))
    # los separadores propios
    for _ in range(60):
        casos.append(("sep", rand_text(rng)))
    for t in ["a;b;c", "a\tb\tc", "a,b;c", "\"a;b\";c", "a;b\r\nc;d", ";", "a;;"]:
        casos.append(("sep", t))
    # la parte de escritura
    for _ in range(120):
        casos.append(("row", rand_row(rng)))
    for fs in [["a"], [], [""], ["a", "b,c"], ["a", 'c"d'], ["e\nf"], ["g\rh"],
               ["a", ""], [" lead", "trail "], ["ñé"], ["a\\b"], ['""'],
               ["a,b", 'c"d', "e\nf", "g\rh", "", " lead"]]:
        casos.append(("row", fs))
    for _ in range(60):
        casos.append(("filas", [rand_row(rng) for _ in range(rng.randint(0, 3))]))
    for filas in [[], [[]], [["a", "b"]], [["a", "b"], ["c", "d"]], [[""]], [["a", ""]],
                  [["a,b", 'c"d'], ["e\nf", "g\rh"]]]:
        casos.append(("filas", filas))

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="csv-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "csv.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/csv.tnax"', ESC_TENAXO, "fn main() {"]
            for k, c in enumerate(trozo):
                tipo = c[0]
                if tipo == "parse":
                    prog.extend(cuerpo_parse(c[1], k))
                elif tipo == "sep":
                    sep = SEPS[k % len(SEPS)]
                    prog.extend(cuerpo_parse_sep(c[1], sep, k))
                elif tipo == "row":
                    prog.extend(cuerpo_una_fila(c[1], k))
                else:
                    prog.extend(cuerpo_filas(c[1], k))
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
                print("csv oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            got = leer_salida(salida, trozo)
            if got is None:
                print("csv oracle: no se pudo leer la salida del programa Tenaxo", file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            lineas_tenaxo.extend(got)
            lineas_python.extend(esperado(trozo))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (%r)" % (i, casos[i]), file=sys.stderr)
                    print("    obtenida  : %r" % g, file=sys.stderr)
                    print("    esperada  : %r" % e, file=sys.stderr)
        if diffs:
            print("csv oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("csv oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def leer_salida(salida, trozo):
    """Convierte la salida del programa Tenaxo en una línea por caso."""
    partes = []
    for ln in salida:
        if len(ln) >= 2 and ln[0] in "PSTW" and ln[1:].isdigit():
            partes.append([])
        elif partes:
            partes[-1].append(ln)
    if len(partes) != len(trozo):
        return None
    return ["\n".join(p) for p in partes]


def esperado(trozo):
    """La línea que Python calcula para cada caso."""
    out = []
    for k, c in enumerate(trozo):
        tipo = c[0]
        if tipo == "parse":
            out.append(esperado_parse(c[1], 44))
        elif tipo == "sep":
            out.append(esperado_parse(c[1], SEPS[k % len(SEPS)]))
        elif tipo == "row":
            fs = c[1]
            out.append(esc_py(csv_field(fs[0] if fs else "", 44)) + "\n" +
                       esc_py(csv_row(fs, 44)))
        else:
            out.append(esc_py(csv_row_filas(c[1], 44)))
    return out


def esperado_parse(t, sep):
    """El texto que Python da para parse (con separador propio si sep != 44)."""
    if sep == 44:
        estado, filas = py_parse(t)
    else:
        try:
            filas = list(csv.reader(io.StringIO(t, newline=""), delimiter=chr(sep), strict=True))
        except csv.Error:
            estado = "ERR"
            filas = None
        else:
            estado = "OK"
    if estado == "ERR":
        return "ERR"
    partes = ["OK" + str(len(filas))]
    for i, fila in enumerate(filas):
        partes.append("R%d:%d:%s" % (i, len(fila), "|".join(esc_py(f) for f in fila)))
    return "\n".join(partes)


def esc_py(s):
    """El texto de Python que corresponde a esc de Tenaxo."""
    return (s.replace(BS, BS + BS).replace("\n", BS + "n").replace("\r", BS + "r")
             .replace("|", BS + "p").replace("\t", BS + "t"))


def csv_field(s, sep):
    """Lo que Python escribiría para un solo campo (QUOTE_MINIMAL).

    El escritor de Python entrecomilla un campo vacío cuando es el ÚNICO campo del registro (para
    que la fila no se relea como una fila sin campos); la función field del módulo no entrecomilla
    un campo vacío (la regla del enunciado: solo si contiene el separador, ", \r o \n). Por eso aquí
    se compara el campo vacío con el texto sin comillas, y el resto con el escritor de Python.
    """
    if s == "":
        return ""
    buf = io.StringIO()
    csv.writer(buf, delimiter=chr(sep), quoting=csv.QUOTE_MINIMAL,
               lineterminator="\r\n").writerow([s])
    return buf.getvalue()[:-2]


def csv_row(fs, sep):
    """Lo que Python escribiría para una fila (QUOTE_MINIMAL, sin el fin de línea)."""
    buf = io.StringIO()
    csv.writer(buf, delimiter=chr(sep), quoting=csv.QUOTE_MINIMAL,
               lineterminator="\r\n").writerow(fs)
    return buf.getvalue()[:-2]


def csv_row_filas(filas, sep):
    """Lo que Python escribiría para unas filas (QUOTE_MINIMAL, lineterminator='\\r\\n')."""
    return py_write_sep(filas, sep)


if __name__ == "__main__":
    sys.exit(main())
