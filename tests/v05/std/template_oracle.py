#!/usr/bin/env python3
# Oráculo diferencial de std/template.tnax contra una especificación propia en Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (plantillas con "{{x}}", "{{{y}}}", llaves sueltas,
#     espacios, nombres raros, multibyte, valores con HTML/XSS y con "{{y}}") y añade casos fijos
#     para cubrir los bordes (vacío, sin llaves, "{" y "}}" sueltas, "{{{x}}" mal cerrado, multibyte,
#     valor con "{{y}}", XSS, nombre inválido, nombre con espacios);
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/template/ que copia
#     std/template.tnax a lib/ e imprime, por caso, render y render_list (Ok o Err) escapados;
#  3. compila con tenaxo.py run y compara cada línea con lo que calcula Python con la MISMA
#     especificación (regex para los nombres, búsqueda literal para las llaves):
#       escape   -> los cinco caracteres & < > " ' como &amp; &lt; &gt; &quot; &#39;;
#       render   -> Ok(s) o Err("template: ..."); el índice de byte se cuenta sobre bytes UTF-8;
#       render_list -> render de cada elemento, concatenado, o el primer Err;
#  4. termina con código 0 si todo coincide ("template oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/template_oracle.py   (desde la raíz del repo)
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "template.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/template"

SEED = 20261230
N_CASES = 320
# casos por programa Tenaxo: el programa generado no crece y la compilación no tarda.
POR_PROGRAMA = 20

# Nombre válido: [A-Za-z_][A-Za-z0-9_.]* (las letras son ASCII; se valida ya recortado de espacios).
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*\Z")

# Trozos para tejer plantillas aleatorias.
TPL_ALFABETO = [
    "a", "hola", " ", "{", "}", "{{", "}}", "{{{", "}}}", "{{x}}", "{{{y}}}", "{{ x }}",
    "{{x", "{{{y}}", "{{}}", "{{1z}}", "{{a b}}", "{{ñ}}", "{{a-b}}", "{{a.b_c}}", "{{_}}",
    "{{zz}}", "{{{zz}}}", "{{nope}}", "ñ", "€", "𝄞", "<", "&", "\"", "'", "\t", "\n", "é",
]
VALORES = [
    "", "Ana", "<b>hola</b>", "<script>alert('x')</script>", "\"><img src=x onerror=alert(1)>",
    "&amp;", "{{y}}", "{{{y}}}", "ñ€𝄞", "a & b < c > d \" '", "x", "línea\nnueva",
]
NOMBRES = ["x", "y", "a.b_c", "_", "A9.z", "zz"]
CLAVES_RARAS = ["ñ", "a-b", "1x", "a b"]


def rand_tpl(rng):
    return "".join(rng.choice(TPL_ALFABETO) for _ in range(rng.randint(0, 10)))


def rand_vars(rng):
    v = {}
    for k in rng.sample(NOMBRES, rng.randint(0, len(NOMBRES))):
        v[k] = rng.choice(VALORES)
    if rng.random() < 0.3:
        v[rng.choice(CLAVES_RARAS)] = rng.choice(VALORES)
    return v


def rand_items(rng):
    n = rng.randint(0, 3)
    out = []
    for _ in range(n):
        m = {}
        for k in rng.sample(NOMBRES, rng.randint(0, len(NOMBRES))):
            m[k] = rng.choice(VALORES)
        out.append(m)
    return out


def py_escape(s):
    """Los cinco caracteres de std/html.tnax: & < > " ' (el apóstrofo es &#39;)."""
    out = []
    for ch in s:
        if ch == "&":
            out.append("&amp;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch == "\"":
            out.append("&quot;")
        elif ch == "'":
            out.append("&#39;")
        else:
            out.append(ch)
    return "".join(out)


def blen(s):
    return len(s.encode("utf-8"))


def py_render(tpl, vs):
    """La especificación de render(tpl, vars), en Python, sin copiar el Tenaxo.

    Devuelve ("Ok", texto) o ("Err", mensaje). Los índices son en BYTES.
    """
    out = []
    i = 0
    n = len(tpl)
    while i < n:
        off = tpl.find("{{", i)
        if off < 0:
            out.append(tpl[i:])
            break
        out.append(tpl[i:off])
        triple = tpl.startswith("{{{", off)
        start = off + (3 if triple else 2)
        close = tpl.find("}}", start)
        if close < 0:
            return ("Err", "template: llave sin cerrar en el byte %d" % blen(tpl[:off]))
        name = tpl[start:close].strip(" \t\n\r")
        if not NAME_RE.match(name):
            return ("Err", "template: nombre no válido en el byte %d" % blen(tpl[:start]))
        if name not in vs:
            return ("Err", "template: falta la variable '%s'" % name)
        v = vs[name]
        out.append(v if triple else py_escape(v))
        if triple:
            if not tpl.startswith("}", close + 2):
                return ("Err", "template: llave sin cerrar en el byte %d" % blen(tpl[:off]))
            i = close + 3
        else:
            i = close + 2
    return ("Ok", "".join(out))


def py_render_list(tpl, items):
    parts = []
    for m in items:
        r = py_render(tpl, m)
        if r[0] == "Err":
            return r
        parts.append(r[1])
    return ("Ok", "".join(parts))


def esc(s):
    """Escapa la SALIDA del caso (Ok/Err) para que quepa en una línea de Tenaxo."""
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


def lit_map(m):
    return "{" + ", ".join("%s: %s" % (lit(k), lit(v)) for k, v in m.items()) + "}"


def lit_items(items):
    return "[" + ", ".join(lit_map(m) for m in items) + "]"


def esperado(caso):
    """Las 2 líneas que Python calcula para un caso: render y render_list."""
    tpl, vs, items = caso
    r1 = py_render(tpl, vs)
    r2 = py_render_list(tpl, items)
    return [esc(r1[0]) + "\t" + esc(r1[1]), esc(r2[0]) + "\t" + esc(r2[1])]


def cuerpo(caso):
    tpl, vs, items = caso
    return [
        "    match template.render(%s, %s) {" % (lit(tpl), lit_map(vs)),
        "        Ok(r) => { print(\"A\\tOk\\t\" + esc(r)) }",
        "        Err(e) => { print(\"A\\tErr\\t\" + esc(e)) }",
        "    }",
        "    match template.render_list(%s, %s) {" % (lit(tpl), lit_items(items)),
        "        Ok(r) => { print(\"B\\tOk\\t\" + esc(r)) }",
        "        Err(e) => { print(\"B\\tErr\\t\" + esc(e)) }",
        "    }",
    ]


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


FIJOS = [
    ("", {}, []),
    ("sin llaves", {"x": "v"}, [{"x": "1"}, {"x": "2"}]),
    ("{ suelta } y } }", {"x": "v"}, []),
    ("}} suelta }}", {"x": "v"}, []),
    ("{{{x}}", {"x": "v"}, []),           # triple mal cerrado
    ("{{x}}", {"x": "v"}, []),
    ("{{ x }}", {"x": "<b>"}, []),
    ("{{{x}}}", {"x": "<b>"}, []),
    ("{{x}}", {"x": "{{y}}", "y": "MAL"}, []),
    ("{{x}}", {"x": "<b>", "y": "z"}, [{"x": "<a>"}, {"x": "&"}]),
    ("<input value=\"{{q}}\">", {"q": "\"><script>alert('x')</script>"}, []),
    ("ñ€𝄞 {{x}}", {"x": "ñ€𝄞"}, [{"x": "ñ"}, {"x": "€"}]),
    ("ñ{{x}}", {"x": "v"}, []),
    ("ñ{{ñ}}", {"ñ": "n"}, []),
    ("{{a b}}", {"a": "1"}, []),
    ("{{1x}}", {"1x": "1"}, []),
    ("{{a-b}}", {"a-b": "1"}, []),
    ("{{}}", {}, []),
    ("{{   }}", {}, []),
    ("{{x", {"x": "v"}, []),
    ("{{x}}}}}", {"x": "v"}, []),
    ("{{a.b_c}}", {"a.b_c": "punto"}, []),
    ("{{{x}}", {"x": "v"}, []),
    ("{{x}}}", {"x": "v"}, []),
    ("{{zz}}", {"x": "v"}, []),
    ("{{{zz}}}", {"x": "v"}, []),
    ("{{x}} y {{y}}", {"x": "1"}, []),
]


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        casos.append((rand_tpl(rng), rand_vars(rng), rand_items(rng)))
    # casos fijos, para que el programa nunca esté vacío y para cubrir los bordes
    for c in FIJOS:
        casos.append(c)

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="template-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "template.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/template.tnax"', HELPER, "fn main() {"]
            for c in trozo:
                prog.extend(cuerpo(c))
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
                print("template oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa exactamente 2 líneas: A y B
            if len(salida) != 2 * len(trozo):
                print("template oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)), file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[2 * j:2 * j + 2]
                if not got[0].startswith("A\t") or not got[1].startswith("B\t"):
                    print("template oracle: línea inesperada: %r" % got[0], file=sys.stderr)
                    return 1
                lineas_tenaxo.append([got[0][2:], got[1][2:]])
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (tpl=%r vars=%r items=%r)" % (i, casos[i][0], casos[i][1], casos[i][2]),
                          file=sys.stderr)
                    for z, (a, b) in enumerate(zip(g, e)):
                        if a != b:
                            print("    obtenida  : %r" % a, file=sys.stderr)
                            print("    esperada  : %r" % b, file=sys.stderr)
        if diffs:
            print("template oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("template oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
