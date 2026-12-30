#!/usr/bin/env python3
# Oráculo diferencial de std/html.tnax contra html.escape de Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (textos con "a", "B", " ", "<", ">", "&", '"', "'",
#     "=", "/", "ñ", "€", "𝄞", "\\") y añade casos fijos para cubrir los bordes;
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/html/ que copia std/html.tnax
#     a lib/ e imprime, por caso, escape, tag y page;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python:
#       escape -> html.escape(s, quote=True), PERO el apóstrofo escribe &#39; (nosotros), no &#x27;
#                 (Python); se traduce el &#x27; de Python a &#39; al comparar;
#       tag    -> "<name>" + escape(body) + "</name>" con el MISMO escape (nombre tal cual);
#       page   -> "<!doctype html><html><head><meta charset=\"utf-8\"><title>" + escape(title) +
#                 "</title></head><body>" + body_html + "</body></html>";
#  4. termina con código 0 si todo coincide ("html oracle: N casos, 0 diferencias") y con código 1
#     si hay diferencias.
#
# Uso: python3 tests/v05/std/html_oracle.py   (desde la raíz del repo)
import html
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "html.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/html"

SEED = 20261228
N_CASES = 320
# casos por programa Tenaxo: el programa generado no crece y la compilación no tarda.
POR_PROGRAMA = 25

ALFABETO = ["a", "B", " ", "<", ">", "&", '"', "'", "=", "/", "ñ", "€", "𝄞", "\\", "\t", "\n"]
NOMBRES = ["p", "div", "span", "h1", "a", "li"]


def rand_text(rng, n_max=14):
    n = rng.randint(0, n_max)
    return "".join(rng.choice(ALFABETO) for _ in range(n))


def esc(s):
    """Escapa como la función esc() del programa Tenaxo:\\ \\n \\r \\t y el resto de controles."""
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 32:
            out.append("?")
        else:
            out.append(ch)
    return "".join(out)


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


def py_escape(s):
    """escape de Python (quote=True) con el apóstrofo traducido a &#39; (el de Tenaxo).

    html.escape deja &#x27; para el apóstrofo; el módulo escribe la referencia decimal &#39;.
    & < > " coinciden (&#x2F; para / no se usa: Python tampoco escapa la barra).
    """
    return html.escape(s, quote=True).replace("&#x27;", "&#39;")


def py_tag(name, body):
    """tag de Python: nombre tal cual, cuerpo escapado."""
    return "<" + name + ">" + py_escape(body) + "</" + name + ">"


def py_page(title, body_html):
    """page de Python: documento HTML5 mínimo con el título escapado y body_html tal cual."""
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>" + py_escape(title)
            + "</title></head><body>" + body_html + "</body></html>")


def esperado(caso):
    """Las 3 líneas que Python calcula para un caso: escape, tag y page."""
    t, name, body = caso
    return [
        esc(py_escape(t)),
        esc(py_tag(name, body)),
        esc(py_page(t, body)),
    ]


def cuerpo(caso, k):
    """Las líneas de Tenaxo que imprimen un caso."""
    t, name, body = caso
    return [
        "    print(\"A\\t\" + esc(html.escape(%s)))" % lit(t),
        "    print(\"B\\t\" + esc(html.tag(%s, %s)))" % (lit(name), lit(body)),
        "    print(\"C\\t\" + esc(html.page(%s, %s)))" % (lit(t), lit(body)),
    ]


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        casos.append((rand_text(rng), rng.choice(NOMBRES), rand_text(rng)))
    # casos fijos, para que el programa nunca esté vacío y para cubrir los bordes
    for c in [("", "p", ""), ("a < b & c", "p", "x"), ("'\"", "div", "<b>"),
              ("ñ€𝄞", "span", "hola"), ("&amp;", "p", "&amp;")]:
        casos.append(c)

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="html-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "html.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/html.tnax"', HELPER, "fn main() {"]
            for k, c in enumerate(trozo):
                prog.extend(cuerpo(c, k))
            prog.append("}")
            with open(mainfile, "w", encoding="utf-8") as f:
                f.write("\n".join(prog) + "\n")
            proc = subprocess.run(
                [sys.executable, TENAXO, "run", mainfile],
                cwd=tmpdir, capture_output=True, text=True, env=env,
            )
            # La máquina puede estar saturada: un.signal 15 externo no es un fallo del módulo.
            if proc.returncode != 0 and proc.returncode != -15:
                for _ in range(3):
                    proc = subprocess.run(
                        [sys.executable, TENAXO, "run", mainfile],
                        cwd=tmpdir, capture_output=True, text=True, env=env,
                    )
                    if proc.returncode == 0:
                        break
            if proc.returncode != 0:
                sys.stderr.write(proc.stdout)
                sys.stderr.write(proc.stderr)
                print("html oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa exactamente 3 líneas: A, B y C
            if len(salida) != 3 * len(trozo):
                print("html oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)), file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[3 * j:3 * j + 3]
                if not got[0].startswith("A\t") or not got[1].startswith("B\t") or not got[2].startswith("C\t"):
                    print("html oracle: línea inesperada: %r" % got[0], file=sys.stderr)
                    return 1
                lineas_tenaxo.append([got[0][2:], got[1][2:], got[2][2:]])
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (t=%r name=%r body=%r)" % (i, casos[i][0], casos[i][1], casos[i][2]),
                          file=sys.stderr)
                    for z, (a, b) in enumerate(zip(g, e)):
                        if a != b:
                            print("    obtenida  : %r" % a, file=sys.stderr)
                            print("    esperada  : %r" % b, file=sys.stderr)
        if diffs:
            print("html oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("html oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


HELPER = "\n".join([
    "fn esc(s: Text) -> Text {",
    "    var parts: List[Text] = []",
    "    var start = 0",
    "    var i = 0",
    "    while i < len(s) {",
    "        let mb = byte_at(s, i)",
    "        var b = 0",
    "        match mb {",
    "            Some(v) => { b = v }",
    "            None => { b = 0 }",
    "        }",
    "        if b == 92 or b == 10 or b == 13 or b == 9 or b < 32 {",
    "            parts = push(parts, s[start..i])",
    "            if b == 92 {",
    "                parts = push(parts, chr(92) + chr(92))",
    "            } else if b == 10 {",
    "                parts = push(parts, chr(92) + \"n\")",
    "            } else if b == 13 {",
    "                parts = push(parts, chr(92) + \"r\")",
    "            } else if b == 9 {",
    "                parts = push(parts, chr(92) + \"t\")",
    "            } else {",
    "                parts = push(parts, \"?\")",
    "            }",
    "            start = i + 1",
    "        }",
    "        i = i + 1",
    "    }",
    "    parts = push(parts, s[start..len(s)])",
    "    return join(parts, \"\")",
    "}",
    "",
    "fn chr(c: Int) -> Text {",
    "    match from_code(c) {",
    "        Some(t) => { return t }",
    "        None => { return \"?\" }",
    "    }",
    "}",
])


if __name__ == "__main__":
    sys.exit(main())
