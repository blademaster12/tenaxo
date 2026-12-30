#!/usr/bin/env python3
# Oráculo diferencial de std/strings.tnax contra las funciones str de Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (textos formados con "a", "B", " ", "\t", "\n",
#     "ñ", "€", "𝄞", "1" y ",");
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/strings/ que copia
#     std/strings.tnax a lib/ e imprime una línea por caso con todas las funciones;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python;
#  4. termina con código 0 si todo coincide ("strings oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/strings_oracle.py   (desde la raíz del repo)
import os
import random
import shutil
import subprocess
import sys
import tempfile
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "strings.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/strings"

SEED = 20261228
N_CASES = 320
# casos por programa Tenaxo: el programa generado no crece y la compilación no tarda.
POR_PROGRAMA = 25

ALFABETO = ["a", "B", " ", "\t", "\n", "ñ", "€", "𝄞", "1", ","]
SUBCADENAS = ["a", "B", " ", "\t", "\n", "ñ", "€", "𝄞", "1", ",", "", "ab", "aB", "ñ€", "𝄞1"]
PREFIJOS = ["", "a", " ", "ñ", "aB"]
SUFIJOS = ["", "a", " ", "ñ", "B1"]
ANCHOS = [1, 2, 3, 5, 8, 20]
FILLERS = ["*", "-", "x", "ñ", "€"]


def rand_text(rng):
    n = rng.randint(0, 12)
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


def esc_list(xs):
    return "|".join(esc(x) for x in xs)


def byte_index(s, char_index):
    """El índice, en BYTES UTF-8, del carácter número char_index de s."""
    return len(s[:char_index].encode("utf-8"))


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


def lit_list(xs):
    return "[" + ", ".join(lit(x) for x in xs) + "]"


def py_center(t, w, fill):
    """str.center de Python: rellena hasta w CARACTERES; si w <= len no hace nada.

    El reparto es el de CPython: left = total // 2 + (total & w & 1), o sea, el sobrante
    va a la IZQUIERDA solo si total y w son ambos impares. `fill` se recorta a su primer
    caracter (Python exige uno solo) y, si esta vacio, se usa el espacio.
    """
    if len(t) >= w:
        return t
    f = fill[0] if fill else " "
    total = w - len(t)
    left = total // 2 + (total & w & 1)
    right = total - left
    return f * left + t + f * right


def py_lines(t):
    """str.splitlines() pero SOLO con \\n, \\r\\n y \\r (como hace la SPEC)."""
    out = []
    cur = []
    i = 0
    n = len(t)
    while i < n:
        c = t[i]
        if c == "\n":
            out.append("".join(cur))
            cur = []
            i += 1
        elif c == "\r":
            out.append("".join(cur))
            cur = []
            i += 1
            if i < n and t[i] == "\n":
                i += 1
        else:
            cur.append(c)
            i += 1
    if cur:
        out.append("".join(cur))
    return out


def py_words(t):
    """str.split() sin argumentos: reparte por cualquier racha de espacios."""
    return t.split()


def py_levenshtein(a, b):
    la, lb = len(a), len(b)
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i]
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[lb]


def py_split_once(s, sep):
    """Como split_once/rsplit_once de Rust: None con sep "" o si no aparece."""
    if sep == "":
        return None
    if sep not in s:
        return None
    return s.split(sep, 1)


def py_rsplit_once(s, sep):
    if sep == "":
        return None
    if sep not in s:
        return None
    return s.rsplit(sep, 1)


def py_replace_first(s, old, new):
    """str.replace(old, new, 1), pero con old == "" deja s sin cambios (como Rust)."""
    if old == "":
        return s
    return s.replace(old, new, 1)


def fmt_part(x, k):
    """Una parte de split_once: "None" o "A|B" (esc), con k piezas si Some."""
    if x is None:
        return "None"
    return "|".join(esc(v) for v in x)


def esperado(caso):
    """La línea que Python calcula para un caso."""
    t, sub, pre, suf, w, fill, b = caso
    partes = [
        str(t.count(sub)) if sub else str(len(t) + 1),   # count
        str(byte_index(t, t.find(sub))) if t.find(sub) >= 0 else "None",  # index_of
        str(byte_index(t, t.rfind(sub))) if t.rfind(sub) >= 0 else "None",  # last_index_of
        esc(t[::-1]),                                    # reverse
        "true" if t and t.isdigit() else "false",          # is_digit_str
        "true" if t and t.isascii() and t.isalpha() else "false",  # is_alpha_ascii
        "true" if t and t.isspace() else "false",          # is_space_str
        esc(py_title_ascii(t)),                           # title_ascii
        esc(py_capitalize_ascii(t)),                      # capitalize_ascii
        esc(py_center(t, w, fill)),                       # center
        esc_list(textwrap.wrap(t, w)),                    # wrap
        str(py_levenshtein(t, sub)),                      # levenshtein
        esc(t.removeprefix(pre)),                        # remove_prefix
        esc(t.removesuffix(suf)),                       # remove_suffix
        esc(py_zfill(t, w)),                              # zfill
        esc_list(py_lines(t)),                            # lines
        esc_list(py_words(t)),                            # words
        esc(common_prefix(t, b)),                         # common_prefix
        fmt_part(py_split_once(t, sub), 2),               # split_once
        fmt_part(py_rsplit_once(t, sub), 2),              # rsplit_once
        esc(py_replace_first(t, sub, pre)),               # replace_first
    ]
    return "\t".join(partes)


def py_title_ascii(t):
    """Equivalente a str.title() pero con el mapeo de mayúsculas ASCII."""
    out = []
    prev_alpha = False
    for ch in t:
        if ch.isascii() and ch.isalpha():
            out.append(ch.upper() if not prev_alpha else ch.lower())
            prev_alpha = True
        else:
            out.append(ch)
            prev_alpha = False
    return "".join(out)


def py_capitalize_ascii(t):
    """Equivalente a str.capitalize() pero con el mapeo de mayúsculas ASCII."""
    if not t:
        return t
    first = t[0]
    rest = "".join(c.lower() if c.isascii() and c.isalpha() else c for c in t[1:])
    if first.isascii() and first.isalpha():
        return first.upper() + rest
    return first + rest


def py_zfill(s, w):
    """str.zfill: rellena con ceros por la izquierda, respetando el signo."""
    if len(s) >= w:
        return s
    sign = ""
    body = s
    if body[:1] in ("+", "-"):
        sign = body[0]
        body = body[1:]
    return sign + "0" * (w - len(s)) + body


def common_prefix(a, b):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return a[:i]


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
    "",
    "fn esc_list(xs: List[Text]) -> Text {",
    "    var parts: List[Text] = []",
    "    for i in 0..len(xs) {",
    "        if i > 0 {",
    "            parts = push(parts, \"|\")",
    "        }",
    "        parts = push(parts, esc(xs[i]))",
    "    }",
    "    return join(parts, \"\")",
    "}",
])

def cuerpo(caso, k):
    """Las líneas de Tenaxo que imprimen un caso."""
    t, sub, pre, suf, w, fill, b = caso
    return [
        "    print(strings.count(%s, %s))" % (lit(t), lit(sub)),
        "    match strings.index_of(%s, %s) {" % (lit(t), lit(sub)),
        "        Some(x) => { print(x) }",
        "        None => { print(\"None\") }",
        "    }",
        "    match strings.last_index_of(%s, %s) {" % (lit(t), lit(sub)),
        "        Some(x) => { print(x) }",
        "        None => { print(\"None\") }",
        "    }",
        "    print(esc(strings.reverse(%s)))" % lit(t),
        "    print(strings.is_digit_str(%s))" % lit(t),
        "    print(strings.is_alpha_ascii(%s))" % lit(t),
        "    print(strings.is_space_str(%s))" % lit(t),
        "    print(esc(strings.title_ascii(%s)))" % lit(t),
        "    print(esc(strings.capitalize_ascii(%s)))" % lit(t),
        "    print(esc(strings.center(%s, %d, %s)))" % (lit(t), w, lit(fill)),
        "    print(esc_list(strings.wrap(%s, %d)))" % (lit(t), w),
        "    print(strings.levenshtein(%s, %s))" % (lit(t), lit(sub)),
        "    print(esc(strings.remove_prefix(%s, %s)))" % (lit(t), lit(pre)),
        "    print(esc(strings.remove_suffix(%s, %s)))" % (lit(t), lit(suf)),
        "    print(esc(strings.zfill(%s, %d)))" % (lit(t), w),
        "    print(esc_list(strings.lines(%s)))" % lit(t),
        "    print(esc_list(strings.words(%s)))" % lit(t),
        "    print(esc(strings.common_prefix(%s, %s)))" % (lit(t), lit(b)),
        "    match strings.split_once(%s, %s) {" % (lit(t), lit(sub)),
        "        Some(p) => { print(esc(p[0]) + \"|\" + esc(p[1])) }",
        "        None => { print(\"None\") }",
        "    }",
        "    match strings.rsplit_once(%s, %s) {" % (lit(t), lit(sub)),
        "        Some(p) => { print(esc(p[0]) + \"|\" + esc(p[1])) }",
        "        None => { print(\"None\") }",
        "    }",
        "    print(esc(strings.replace_first(%s, %s, %s)))" % (lit(t), lit(sub), lit(pre)),
    ]


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        casos.append((
            rand_text(rng),
            rng.choice(SUBCADENAS),
            rng.choice(PREFIJOS),
            rng.choice(SUFIJOS),
            rng.choice(ANCHOS),
            rng.choice(FILLERS),
            rand_text(rng),
        ))
    # casos fijos, para que el programa nunca esté vacío y para cubrir los bordes
    casos.append(("", "", "", "", 5, "*", ""))
    casos.append(("a", "", "", "", 1, "-", "a"))
    casos.append(("hola mundo cruel", "o", "hola", "cruel", 6, "*", "hola mundo"))
    casos.append(("  espacios  ", " ", "", "", 4, ".", "  x  "))
    casos.append(("ñ€𝄞", "ñ", "ñ", "𝄞", 2, "€", "ñ€"))

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="strings-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "strings.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/strings.tnax"', HELPER, "fn main() {"]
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
                print("strings oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa 21 líneas de salida
            if len(salida) != 21 * len(trozo):
                print("strings oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)), file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[21 * j:21 * j + 21]
                lineas_tenaxo.append("\t".join(got))
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (t=%r sub=%r pre=%r suf=%r w=%d fill=%r b=%r)"
                          % (i, casos[i][0], casos[i][1], casos[i][2], casos[i][3], casos[i][4], casos[i][5], casos[i][6]),
                          file=sys.stderr)
                    print("    obtenida  : %r" % g, file=sys.stderr)
                    print("    esperada  : %r" % e, file=sys.stderr)
        if diffs:
            print("strings oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("strings oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
