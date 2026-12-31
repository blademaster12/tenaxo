#!/usr/bin/env python3
# Oráculo diferencial de std/url.tnax contra urllib.parse de Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (textos con "a", "B", " ", "+", "&", "=", "%", "%2",
#     "%zz", "%00", "%C3", "%C3%B1", "%E2%82%AC", "%F0%9D%84%9E", "%FF", "%80", "ñ", "€", "𝄞", "-",
#     "_", ".", "~") y añade casos fijos para cubrir los bordes;
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/url/ que copia std/url.tnax a
#     lib/ e imprime, por caso, url_decode, url_encode y parse_query;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python:
#       url_decode  -> urllib.parse.unquote_plus(..., encoding='utf-8', errors='strict') sobre los
#                      bytes del texto, con dos reglas del enunciado que Python no tiene: un %
#                      mal formado es None (unquote_plus lo deja literal) y un byte nulo es None
#                      (unquote_plus lo deja pasar como '\x00');
#       url_encode  -> urllib.parse.quote(s, safe='-_.~');
#       parse_query -> urllib.parse.parse_qsl(..., keep_blank_values=True) con dos reglas del
#                      enunciado: un par que no decodifica se ignora (Python lanza) y, con un
#                      nombre repetido, gana el ÚLTIMO valor (dict(parse_qsl(...))); "" es {};
#  4. termina con código 0 si todo coincide ("url oracle: N casos, 0 diferencias") y con código 1
#     si hay diferencias.
#
# Uso: python3 tests/v05/std/url_oracle.py   (desde la raíz del repo)
import os
import random
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "url.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/url"

SEED = 20261228
N_CASES = 320
# casos por programa Tenaxo: el programa generado no crece y la compilación no tarda.
POR_PROGRAMA = 25

# piezas con las que se forma el texto de entrada (percent-encoding a medias, +, &, = y multibyte)
PIEZAS = [
    "a", "B", " ", "+", "&", "=", "%", "%2", "%zz", "%00", "%C3", "%C3%B1",
    "%E2%82%AC", "%F0%9D%84%9E", "%FF", "%80", "%41", "%2b", "%2B", "ñ", "€", "𝄞",
    "-", "_", ".", "~", "/", "?", "#", "!", "'", "\"", ":", ";",
]
# piezas más cortas para las query strings (menos ruido, más pares nombre=valor)
Q_PIEZAS = [
    "a", "b", "c", "=", "&", "1", "2", " ", "+", "%20", "%2B", "%C3%B1", "%E2%82%AC",
    "%zz", "%", "%00", "ñ", "€", "x", "y", "-", "_", ".", "~", "/",
]


def rand_text(rng, piezas=PIEZAS, n_max=8):
    n = rng.randint(0, n_max)
    return "".join(rng.choice(piezas) for _ in range(n))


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


def py_decode(s):
    """url_decode de Python: None si hay un % mal formado, si los bytes no son UTF-8 o si hay un 0.

    Se decodifica a mano byte a byte: un '+' es 0x20, un '%' con dos dígitos hexadecimales es ese
    byte, un '%' mal formado es None (urllib.parse.unquote lo dejaría literal: aquí no); luego se
    decodifica el UTF-8 con errors='strict' (UnicodeDecodeError -> None) y se rechaza el byte 0
    (unquote_plus deja pasar '\x00'). El resultado es el mismo que unquote_plus con errors='strict'
    para todo lo que no sea un % mal formado o un byte nulo.
    """
    raw = bytearray()
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "%":
            if i + 2 >= n:
                return None
            h = s[i + 1:i + 3]
            if len(h) != 2 or any(c not in "0123456789abcdefABCDEF" for c in h):
                return None
            raw.append(int(h, 16))
            i += 3
        elif ch == "+":
            raw.append(0x20)
            i += 1
        else:
            raw.extend(ch.encode("utf-8"))
            i += 1
    try:
        out = raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        return None
    if "\x00" in out:
        return None
    return out


def py_encode(s):
    """url_encode de Python: quote con safe='-_.~' (deja A-Z a-z 0-9 - _ . ~)."""
    return urllib.parse.quote(s, safe="-_.~")


def py_parse_query(q):
    """parse_query de Python: como parse_qsl con keep_blank_values, pero SIN lanzar cuando un
    nombre o un valor no decodifica: ese par se ignora (Python lanza UnicodeDecodeError; aquí se
    aplica la regla del módulo). Un nombre repetido conserva el ÚLTIMO valor y la posición de la
    primera aparición. Devuelve la lista de (nombre, valor)."""
    out = []
    index = {}
    if q == "":
        return out
    for par in q.split("&"):
        if "=" not in par:
            k, v = par, ""
        else:
            k, v = par.split("=", 1)
        k = py_decode(k)
        v = py_decode(v)
        if k is None or v is None:
            continue
        if k in index:
            out[index[k]] = (k, v)
        else:
            index[k] = len(out)
            out.append((k, v))
    return out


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
    "fn str_int(x: Int) -> Text {",
    "    return text(x)",
    "}",
    "",
    "fn repl_nl(s: Text) -> Text {",
    "    return replace(s, chr(10), chr(14))",
    "}",
    "",
    "fn join_pairs(m: Map[Text, Text]) -> Text {",
    "    let ks = keys(m)",
    "    let vs = values(m)",
    "    var parts: List[Text] = []",
    "    for i in 0..len(ks) {",
    "        parts = push(parts, esc(ks[i]) + \"\\t\" + esc(vs[i]))",
    "    }",
    "    return join(parts, \"\\n\")",
    "}",
])


def esperado(caso):
    """Las 4 líneas que Python calcula para un caso: decode, encode, n pares y las parejas."""
    d = py_decode(caso)
    pares = py_parse_query(caso)
    return [
        "None" if d is None else esc(d),
        esc(py_encode(caso)),
        str(len(pares)),
        "\n".join(esc(k) + "\t" + esc(v) for k, v in pares),
    ]


def cuerpo(caso, k):
    """Las líneas de Tenaxo que imprimen un caso."""
    return [
        "    match url.url_decode(%s) {" % lit(caso),
        "        Some(t) => { print(\"D\\t\" + esc(t)) }",
        "        None => { print(\"D\\tNone\") }",
        "    }",
        "    print(\"E\\t\" + esc(url.url_encode(%s)))" % lit(caso),
        "    let q_%d = url.parse_query(%s)" % (k, lit(caso)),
        "    print(\"P\\t\" + str_int(len(q_%d)))" % k,
        "    print(\"Q\\t\" + repl_nl(join_pairs(q_%d)))" % k,
    ]


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        if rng.random() < 0.5:
            casos.append(rand_text(rng))
        else:
            casos.append(rand_text(rng, Q_PIEZAS, 10))
    # casos fijos, para que el programa nunca esté vacío y para cubrir los bordes
    for c in ["", "a", "a b", "a+b", "%C3%B1", "%C3%41", "%00", "%zz", "%", "%2", "a%",
              "ñ€𝄞", "a=1&a=2&b", "=x&&a=", "a=1=2", "%F0%9D%84%9E+%E2%82%AC"]:
        casos.append(c)

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="url-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "url.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/url.tnax"', HELPER, "fn main() {"]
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
                print("url oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa exactamente 4 líneas: D, E, P y Q (las parejas, unidas por \n)
            pos = 0
            for j, c in enumerate(trozo):
                if pos + 4 > len(salida):
                    print("url oracle: salida cortada en el caso %d" % (i + j), file=sys.stderr)
                    print(proc.stdout, file=sys.stderr)
                    return 1
                d_line = salida[pos]; pos += 1
                e_line = salida[pos]; pos += 1
                p_line = salida[pos]; pos += 1
                q_line = salida[pos]; pos += 1
                if not d_line.startswith("D\t") or not e_line.startswith("E\t") or not p_line.startswith("P\t") or not q_line.startswith("Q\t"):
                    print("url oracle: línea inesperada: %r" % d_line, file=sys.stderr)
                    return 1
                n = int(p_line[2:])
                lineas_tenaxo.append([d_line[2:], e_line[2:], str(n), q_line[2:].replace("\x0e", "\n")])
                lineas_python.append(esperado(c))
            if pos != len(salida):
                print("url oracle: sobran líneas de salida (%d de %d)" % (pos, len(salida)), file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (q=%r)" % (i, casos[i]), file=sys.stderr)
                    for z, (a, b) in enumerate(zip(g, e)):
                        if a != b:
                            print("    campo %d obtenido : %r" % (z, a), file=sys.stderr)
                            print("    campo %d esperado : %r" % (z, b), file=sys.stderr)
        if diffs:
            print("url oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("url oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
