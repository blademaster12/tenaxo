#!/usr/bin/env python3
# Oráculo diferencial de std/json.tnax contra el módulo json de Python.
#
# Qué hace:
#  1. genera casos con semilla fija: documentos JSON válidos, documentos casi válidos
#     (claves repetidas, comas sobrantes, números raros, escapes, UTF-8) y textos cualesquiera;
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/json/ que copia
#     std/json.tnax a lib/ e imprime UNA LÍNEA por caso con el resultado de:
#       json.parse (Ok/Err), json.stringify, json.quote, as_int, as_dec, as_text, as_bool,
#       as_list, as_map, is_null;
#  3. compila con tenaxo.py run y compara cada línea con la que calcula Python;
#  4. termina con código 0 si todo coincide ("json oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Decisiones (por qué se comparan así) — son las de std/json.tnax y la SPEC:
#  - Los NÚMEROS se guardan EXACTOS como texto ("JNum(\"1e2\")"): Python se lee con
#    parse_int/parse_float=str y se rehace el volcado con ese texto (sin redondear).
#  - Una CLAVE REPETIDA es un Err en Tenaxo (Python se queda con la última): aquí Python
#    también da error.
#  - Un SUSTITUTO UTF-16 SIN PAREJA (alto sin bajo o al revés) es un Err en Tenaxo (la SPEC
#    pide UTF-8 válido RFC 3629, sin sustitutos); Python los acepta: aquí Python también da error.
#  - as_dec no admite exponente ni más de 12 decimales, y el texto es el FORMATO CANÓNICO
#    de Dec (sin ceros sobrantes a la derecha: "1.500" sale como "1.5", "0.0" como "0.0").
#  - Dec no tiene cero negativo: "-0.0" sale como "0.0".
#  - as_int solo acepta enteros sin exponente que quepan en Int (64 bits con signo).
#  - La ORDEN de las claves: Tenaxo conserva el de inserción; Python con object_pairs_hook.
#
# Uso: python3 tests/v05/std/json_oracle.py   (desde la raíz del repo)
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "json.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/json"

SEED = 20270102
N_CASES = 1200
POR_PROGRAMA = 25

# Textos (para json.quote).
TEXTOS = [
    "", "a", "hola mundo", "con \"comillas\"", "con \\ barra", "tab\there",
    "nueva\nlinea", "retorno\r", "ñ", "€", "𝄞", "😀", "emoji \U0001F600 mixto",
    "línea\ncon\nsaltos", "tab\ty\ttabs", "\\",
]
# Documentos JSON válidos y casi válidos.
DOCS = [
    'null', 'true', 'false', '0', '-0', '1', '-1', '3.14', '-3.14', '1e3', '1E3',
    '1e+3', '1e-3', '1.5e10', '12345678901234567890', '0.1', '1.0', '-0.0',
    '""', '"a"', '"\\u0041"', '"\\u00e9"', '"\\ud834\\udd1e"', '"\\ud834"', '"\\udd1e"',
    '"\\n\\t\\r\\b\\f\\/"', '"\\x"', '"\\u12"', '"\\uZZZZ"', '"\\ud834\\udd1e\\ud834\\udd1e"',
    '[]', '{}', '[1,2,3]', '{"a":1}', '{"a":1,"b":2}', '{"b":2,"a":1}',
    '{"a":1,"a":2}', '[1,2,]', '[,1]', '{"a"}', '{"a":}', '{:1}', '{"a":1,}',
    '  {"a" : 1 }  ', '[1 2]', 'nul', 'tru', '01', '+1', '.5', '1.', '1e', '1e+',
    '"unterminated', '"\\u0000"', '[[[[1]]]]', '{"nested":{"deep":{"x":[1,{"y":null}]}}}',
    '[1.5,"a",true,null,{"k":[]}]', '[1.0,2.0,-0.0,1e2]', '  ', '\t\n\r ', '{"":""}',
    '{"a":1,"":2}', '[1,2,3,4,5,6,7,8,9,10]',
    '9223372036854775807', '-9223372036854775808', '9223372036854775808',
    '0.000000000001', '0.0000000000001', '123456789012345678901234567890',
]


def gen_json(rng, prof=0):
    """Un documento JSON aleatorio (a veces válido, a veces no)."""
    r = rng.random()
    if prof > 3:
        r = min(r, 0.39)
    if r < 0.10:
        return rng.choice(["null", "true", "false"])
    if r < 0.30:
        return rng.choice(["0", "-0", "1", "-1", "42", "3.14", "-0.5", "1e3", "1E-2",
                           "1.5e+10", "0.000000000001", "0.0000000000001",
                           "12345678901234567890", "9223372036854775807",
                           "9223372036854775808", "-9223372036854775808",
                           "123456789012345678901234567890", "1.", ".5", "01", "-",
                           "1e", "1e+", "0x10", "1_000"])
    if r < 0.45:
        return '"%s"' % rng.choice(
            ["", "a", "hola", 'con "comillas"', "\\u0041", "\\u00e9",
             "\\ud834\\udd1e", "\\ud834", "\\udd1e", "\\n\\t\\r\\b\\f\\/",
             "\\x", "\\u12", "\\uZZZZ", "\\u0000", "ñ", "€", "𝄞"])
    if r < 0.60:
        n = rng.randint(0, 4)
        return "[" + ",".join(gen_json(rng, prof + 1) for _ in range(n)) + "]"
    if r < 0.75:
        n = rng.randint(0, 4)
        claves = rng.sample(["a", "b", "c", "d", ""], min(n, 5))
        return "{" + ",".join('"%s":%s' % (k, gen_json(rng, prof + 1)) for k in claves) + "}"
    # un documento CORTADO o con basura: a propósito
    base = gen_json(rng, prof + 1)
    return rng.choice([base + "x", base + ",", " " + base, base + " ", "[" + base,
                       "{" + base, base[:-1] if base else base, "null" + base])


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
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\0":
            out.append("\\0")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def esc(s):
    """Escapa un texto para imprimirlo en una línea (igual que el helper del programa Tenaxo)."""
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
        else:
            out.append(ch)
    return "".join(out)


HELPER = '\n'.join([
    'fn esc(t: Text) -> Text {',
    '    var parts: List[Text] = []',
    '    for c in chars(t) {',
    '        if c == "\\\\" { parts = push(parts, "\\\\\\\\") }',
    '        else if c == "\\n" { parts = push(parts, "\\\\n") }',
    '        else if c == "\\r" { parts = push(parts, "\\\\r") }',
    '        else if c == "\\t" { parts = push(parts, "\\\\t") }',
    '        else { parts = push(parts, c) }',
    '    }',
    '    return join(parts, "")',
    '}',
    '',
    'fn opt(m: Maybe[Text]) -> Text {',
    '    match m {',
    '        Some(x) => { return "S" + esc(x) }',
    '        None => { return "N" }',
    '    }',
    '}',
    '',
    'fn optd(m: Maybe[Dec]) -> Text {',
    '    match m {',
    '        Some(x) => { return "S" + text(x) }',
    '        None => { return "N" }',
    '    }',
    '}',
    '',
    'fn opti(m: Maybe[Int]) -> Text {',
    '    match m {',
    '        Some(x) => { return "S" + text(x) }',
    '        None => { return "N" }',
    '    }',
    '}',
    '',
    'fn optb(m: Maybe[Bool]) -> Text {',
    '    match m {',
    '        Some(x) => {',
    '            if x {',
    '                return "Strue"',
    '            }',
    '            return "Sfalse"',
    '        }',
    '        None => { return "N" }',
    '    }',
    '}',
    '',
    'fn optl(m: Maybe[List[json.Json]]) -> Text {',
    '    match m {',
    '        Some(x) => { return "S" + text(len(x)) }',
    '        None => { return "N" }',
    '    }',
    '}',
    '',
    'fn optm(m: Maybe[Map[Text, json.Json]]) -> Text {',
    '    match m {',
    '        Some(x) => { return "S" + text(len(x)) }',
    '        None => { return "N" }',
    '    }',
    '}',
    '',
    'fn caso(doc: Text) -> Text {',
    '    var partes: List[Text] = []',
    '    match json.parse(doc) {',
    '        Ok(j) => {',
    '            partes = push(partes, "OK|" + esc(json.stringify(j)))',
    '            partes = push(partes, "Q|" + esc(json.quote(doc)))',
    '            partes = push(partes, "i|" + opti(json.as_int(j)))',
    '            partes = push(partes, "d|" + optd(json.as_dec(j)))',
    '            partes = push(partes, "t|" + opt(json.as_text(j)))',
    '            partes = push(partes, "b|" + optb(json.as_bool(j)))',
    '            partes = push(partes, "l|" + optl(json.as_list(j)))',
    '            partes = push(partes, "m|" + optm(json.as_map(j)))',
    '            partes = push(partes, "z|" + text(json.is_null(j)))',
    '        }',
    '        Err(e) => {',
    '            partes = push(partes, "ERR|" + esc(e))',
    '        }',
    '    }',
    '    return join(partes, " ")',
    '}',
])


class Num(str):
    """El texto EXACTO de un número (parse_int/parse_float=str) para no perderlo."""
    __slots__ = ()


class Obj(list):
    """Un objeto JSON como lista de pares (para conservar el orden de las claves)."""
    __slots__ = ()


def py_canon(v):
    """El JSON compacto con el texto EXACTO de los números y el orden de las claves."""
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, Num):            # un número: su texto EXACTO, sin comillas
        return str(v)
    if isinstance(v, Obj):            # un objeto: lista de pares, en orden
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + py_canon(x) for k, x in v) + "}"
    if isinstance(v, list):
        return "[" + ",".join(py_canon(x) for x in v) + "]"
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    return v


INT_MAX = 2 ** 63 - 1
INT_MIN = -(2 ** 63)
# Rango de Dec (SPEC §1): decimal de punto fijo exacto con 12 decimales, rango simétrico
# ±170141183460469231731687303.715884105727.
DEC_MAX = 170141183460469231731687303

from decimal import Decimal as _Dec, getcontext as _getcontext, ROUND_DOWN as _ROUND_DOWN
_getcontext().prec = 80
UNIT = _Dec(10) ** -12          # 12 decimales exactos (1e-12)


def _es_entero(t):
    if t.startswith("-"):
        t = t[1:]
    return t.isdigit() and t != ""


def py_as_int(v):
    """Solo un número JSON entero (sin exponente) que quepa en Int (64 bits con signo)."""
    if not isinstance(v, Num) or not _es_entero(v):
        return None
    n = int(v)
    if n < INT_MIN or n > INT_MAX:
        return None
    return str(n)


def fmt_dec(d):
    """Formatea un Decimal como lo hace `text()` de Tenaxo: siempre con punto, sin ceros
    sobrantes a la derecha (pero al menos un decimal) y sin notación científica.
    Es el mismo formato que usan math_oracle.py y money_oracle.py."""
    if d == 0:
        return "0.0"
    neg = d < 0
    if neg:
        d = -d
    s = format(d.quantize(UNIT, rounding=_ROUND_DOWN), "f")
    if "." not in s:
        s += ".0"
    ent, _, frac = s.partition(".")
    frac = frac.rstrip("0")
    if frac == "":
        frac = "0"
    return ("-" if neg else "") + ent + "." + frac


def py_as_dec(v):
    """Un número JSON sin exponente y con 12 decimales o menos, como texto (formato Dec)."""
    if not isinstance(v, Num):
        return None
    t = v
    if "e" in t or "E" in t:
        return None                      # as_dec no acepta exponente
    neg = t.startswith("-")
    if neg:
        t = t[1:]
    if "." in t:
        ent, frac = t.split(".", 1)
        if len(frac) > 12:               # más de 12 decimales no cabe exacto
            return None
    else:
        ent, frac = t, ""
    if ent == "":
        ent = "0"
    # ¿cabe en el rango de Dec?
    valor = _Dec(ent + ("." + frac if frac else ""))
    if abs(valor) > _Dec(DEC_MAX):
        return None
    if valor == 0:
        return "0.0"                    # Dec no tiene cero negativo
    return fmt_dec(-valor if neg else valor)


def _sustituto_suelto(s):
    """True si el texto tiene un escape de un sustituto UTF-16 SIN pareja.

    Tenaxo los rechaza (SPEC: los textos son UTF-8 valido RFC 3629, sin sustitutos), y Python
    los acepta. Es una diferencia DELIBERADA: aqui se modela como error en los dos lados.
    """
    # Se quitan primero las parejas válidas (alto seguido de bajo): lo que queda es un
    # sustituto SIN pareja, que Tenaxo rechaza.
    s = re.sub(r"\\u([Dd][89ABab][0-9A-Fa-f]{2})\\u([Dd][C-Fc-f][0-9A-Fa-f]{2})", "", s)
    return bool(re.search(r"\\u([Dd][89ABabC-Fc-f][0-9A-Fa-f]{2})", s))


def _clave_repetida(v):
    """True si el documento tiene una clave repetida (Tenaxo da error; Python, no)."""
    if isinstance(v, Obj):
        claves = [k for k, _ in v]
        if len(claves) != len(set(claves)):
            return True
        return any(_clave_repetida(x) for _, x in v)
    if isinstance(v, list):
        return any(_clave_repetida(x) for x in v)
    return False


def py_caso(doc):
    """La línea que Python espera; None si Python da error (y Tenaxo también)."""
    if _sustituto_suelto(doc):
        return None
    try:
        v = json.loads(doc, parse_int=Num, parse_float=Num, object_pairs_hook=Obj)
    except Exception:
        return None
    if _clave_repetida(v):
        return None                      # Tenaxo: Err ("clave repetida")
    partes = []
    partes.append("OK|" + esc(py_canon(v)))
    partes.append("Q|" + esc(json.dumps(doc, ensure_ascii=False)))
    i = py_as_int(v)
    partes.append("i|" + ("S" + i if i is not None else "N"))
    d = py_as_dec(v)
    partes.append("d|" + ("S" + esc(d) if d is not None else "N"))
    if isinstance(v, str) and not isinstance(v, Num):
        partes.append("t|" + "S" + esc(v))
    else:
        partes.append("t|N")
    if isinstance(v, bool):
        partes.append("b|" + ("Strue" if v else "Sfalse"))
    else:
        partes.append("b|N")
    if isinstance(v, list) and not isinstance(v, Obj):
        partes.append("l|S" + str(len(v)))
    else:
        partes.append("l|N")
    if isinstance(v, Obj):
        partes.append("m|S" + str(len(v)))
    else:
        partes.append("m|N")
    partes.append("z|" + ("true" if v is None else "false"))
    return " ".join(partes)


def main():
    rng = random.Random(SEED)
    casos = []
    for _ in range(N_CASES):
        r = rng.random()
        if r < 0.45:
            casos.append(rng.choice(DOCS))
        elif r < 0.6:
            casos.append(rng.choice(TEXTOS))
        else:
            casos.append(gen_json(rng))
    casos.extend(DOCS)
    casos.extend(TEXTOS)

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="json-oracle-", dir=TMPROOT)
    difs = 0
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "json.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/json.tnax"', HELPER, "fn main() {"]
            for c in trozo:
                prog.append("    print(caso(%s))" % lit(c))
            prog.append("}")
            with open(mainfile, "w", encoding="utf-8") as f:
                f.write("\n".join(prog) + "\n")
            proc = subprocess.run(
                [sys.executable, TENAXO, "run", mainfile],
                cwd=tmpdir, capture_output=True, text=True, env=env,
            )
            if proc.returncode != 0:
                print("json oracle: el programa no compila (trozo %d): %s" % (i, proc.stderr[-800:]))
                return 1
            salidas = proc.stdout.split("\n")
            for k, c in enumerate(trozo):
                got = salidas[k] if k < len(salidas) else "<sin salida>"
                esperado = py_caso(c)
                if esperado is None:
                    # Python da error: Tenaxo tiene que dar Err (el texto exacto no se compara).
                    if not got.startswith("ERR|"):
                        print("DIFERENCIA (documento %r):\n  tenaxo:  %r\n  python: error" % (c, got))
                        difs += 1
                    continue
                if got != esperado:
                    print("DIFERENCIA (documento %r):\n  tenaxo:  %r\n  python: %r" % (c, got, esperado))
                    difs += 1
        print("json oracle: %d casos, %d diferencias" % (len(casos), difs))
        return 0 if difs == 0 else 1
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
