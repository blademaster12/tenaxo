#!/usr/bin/env python3
# Oráculo diferencial de std/money.tnax contra el módulo decimal de Python.
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (importes exactos de hasta 12 decimales, pesos
#     enteros, los seis modos de redondeo, separadores propios y textos de importe) y añade una
#     lista de casos fijos para cubrir los bordes;
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/money/ que copia
#     std/money.tnax a lib/ e imprime, por caso, el resultado de round_to, format_money,
#     parse_money, allocate y percent;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python
#     (decimal.Decimal con 60 dígitos de precisión y los seis modos de redondeo de ROUND_*,
#     replicando el truncamiento al 12.º decimal de Tenaxo);
#  4. termina con código 0 si todo coincide ("money oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/money_oracle.py   (desde la raíz del repo)
import os
import random
import shutil
import subprocess
import sys
import tempfile
from decimal import (Decimal, getcontext, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP,
                     ROUND_DOWN, ROUND_UP, ROUND_CEILING, ROUND_FLOOR)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "money.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/money"

SEED = 20261229
N_CASES = 340
# casos por programa: el C generado no crece y el gcc no tarda.
POR_PROGRAMA = 10

getcontext().prec = 60

UNIT = Decimal(10) ** -12          # 12 decimales exactos (1e-12)
DEC_MAX = Decimal(2 ** 127 - 1) / Decimal(10 ** 12)
INT_MAX = 2 ** 63 - 1

# los seis modos de redondeo del módulo, con su equivalente de Python
MODOS = [
    ("half_even", ROUND_HALF_EVEN),
    ("half_up", ROUND_HALF_UP),
    ("down", ROUND_DOWN),
    ("up", ROUND_UP),
    ("ceiling", ROUND_CEILING),
    ("floor", ROUND_FLOOR),
]

# separadores con los que se prueba format_money/parse_money (texto, no bytes)
SEPARADORES = [
    (".", ","),
    (",", "."),
    (" ", ","),
    ("'", "."),
    ("", ","),
]


# ---------- formato de Dec como lo imprime Tenaxo ----------

def fmt_dec(d):
    """Formatea un Decimal como lo hace `text()` de Tenaxo: siempre con punto, sin ceros
    sobrantes a la derecha (pero al menos un decimal) y sin notación científica."""
    if d == 0:
        return "0.0"
    neg = d < 0
    if neg:
        d = -d
    s = format(d.quantize(UNIT, rounding=ROUND_DOWN), "f")
    if "." not in s:
        s += ".0"
    ent, _, frac = s.partition(".")
    frac = frac.rstrip("0")
    if frac == "":
        frac = "0"
    return ("-" if neg else "") + ent + "." + frac


def dec12(d):
    """Trunca un Decimal a 12 decimales con ROUND_DOWN (como hace Tenaxo al multiplicar/dividir)."""
    return d.quantize(UNIT, rounding=ROUND_DOWN)


# ---------- lo que Python espera ----------

def py_round_to(d, places, modo):
    """El redondeo del módulo, con el modo equivalente de Python.

    El módulo trabaja con el texto del Dec (que tiene como mucho 12 decimales) y redondea a
    `places` decimales; Python hace lo mismo con `quantize`, salvo que el módulo redondea un
    valor exacto sin tocarlo (no hay decimales que quitar) y que no propaga el "-0".
    """
    if places < 0 or places > 12:
        return "Err"
    modo = dict(MODOS).get(modo)
    if modo is None:
        return "Err"
    q = Decimal(1).scaleb(-places)
    v = d.quantize(q, rounding=modo)
    # el módulo no distingue el -0 del 0
    if v == 0:
        v = Decimal(0)
    return "Ok:" + fmt_dec(v)


def py_format_money(d, places, miles, dec):
    """El texto que devuelve format_money.

    - `places < 0` cuenta como 0; `places > 12` rellena con ceros a la derecha;
    - el redondeo es half_even (el del módulo);
    - la parte entera se agrupa de tres en tres con el separador de miles;
    - con `places == 0` no hay separador decimal;
    - el cero no lleva signo.
    """
    if places < 0:
        places = 0
    # format_money no rechaza separadores: uno vacío de miles simply no agrupa
    # el módulo redondea a un máximo de 12 decimales y luego rellena con ceros hasta `places`
    pr = min(places, 12)
    v = d.quantize(Decimal(1).scaleb(-pr), rounding=ROUND_HALF_EVEN)
    if v == 0:
        v = Decimal(0)
    neg = v < 0
    if neg:
        v = -v
    s = format(v, "f")
    if "." in s:
        ent, _, frac = s.partition(".")
    else:
        ent, frac = s, ""
    frac = frac.rstrip("0")
    if places > 0:
        frac = (frac + "0" * places)[:places]
    else:
        frac = ""
    # agrupación de la parte entera de tres en tres
    if miles:
        grupos = []
        while len(ent) > 3:
            grupos.insert(0, ent[-3:])
            ent = ent[:-3]
        grupos.insert(0, ent)
        ent = miles.join(grupos)
    if places > 0:
        res = ent + dec + frac
    else:
        res = ent
    if neg and v != 0:
        res = "-" + res
    return res


def py_parse_money(t, miles, dec):
    """Lo que devuelve parse_money: el valor o None si hay error.

    El módulo es estricto: el primer grupo tiene 1..3 dígitos y los siguientes exactamente 3,
    unidos por el separador de miles; después, opcionalmente, el separador decimal y 1..12
    dígitos. Los separadores no pueden estar vacíos, ni ser iguales, ni contener dígitos.
    """
    if miles == "" or dec == "":
        return None
    if miles == dec:
        return None
    for ch in miles + dec:
        if ch.isdigit():
            return None
    s = t.strip()
    neg = False
    if s[:1] == "-":
        neg = True
        s = s[1:]
    elif s[:1] == "+":
        s = s[1:]
    # parte entera: primer grupo de 1..3, los siguientes de exactamente 3
    i = 0
    ent = ""
    primero = True
    while True:
        j = i
        while j < len(s) and s[j].isdigit():
            j += 1
        n = j - i
        if n == 0:
            break
        if primero:
            if n > 3:
                return None
            primero = False
        else:
            if n != 3:
                return None
        ent += s[i:j]
        i = j
        if i >= len(s):
            break
        if not s.startswith(miles, i):
            break
        i += len(miles)
        if i >= len(s):
            return None
    frac = ""
    if i < len(s):
        if not s.startswith(dec, i):
            return None
        i += len(dec)
        j = i
        while j < len(s) and s[j].isdigit():
            j += 1
        frac = s[i:j]
        if len(frac) == 0 or len(frac) > 12:
            return None
        i = j
    if i < len(s):
        return None
    if ent == "" and frac == "":
        return None
    cuerpo = ent if ent else "0"
    if frac:
        cuerpo += "." + frac
    if neg:
        cuerpo = "-" + cuerpo
    try:
        v = Decimal(cuerpo)
    except Exception:
        return None
    if abs(v) > DEC_MAX:
        return None
    return "Ok:" + fmt_dec(v)


def py_allocate(total, pesos, places):
    """El reparto del módulo: mayor resto sobre el valor absoluto y luego el signo.

    - `places` debe estar en 0..12;
    - los pesos deben ser >= 0, la lista no vacía y su suma distinta de 0;
    - el importe se redondea a `places` decimales (half_even) y se convierte a unidades;
    - el reparto es por mayor resto (empate: el índice menor) y la suma es EXACTAMENTE el total.
    """
    if places < 0 or places > 12:
        return "Err"
    if len(pesos) == 0:
        return "Err"
    if any(w < 0 for w in pesos):
        return "Err"
    suma = 0
    saturado = False
    for w in pesos:
        if suma > 9000000000000000000 - w:
            saturado = True
            break
        suma += w
    if not saturado and suma == 0:
        return "Err"
    redondeado = total.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
    factor = 10 ** places
    unidades_dec = redondeado * factor
    if abs(unidades_dec) > 9000000000000000000:
        return "Err"
    if saturado:
        return "Err"
    negativo = unidades_dec < 0
    unidades = int(abs(unidades_dec))
    partes = []
    restos = []
    repartidas = 0
    for w in pesos:
        if unidades != 0 and w > 9000000000000000000 // unidades:
            return "Err"
        exacta = unidades * w
        entera = exacta // suma
        resto = exacta % suma
        partes.append(entera)
        restos.append(resto)
        repartidas += entera
    sobrante = unidades - repartidas
    quedan = len(pesos)
    while sobrante > 0 and quedan > 0:
        mejor = -1
        mejor_resto = -1
        for i, r in enumerate(restos):
            if r > mejor_resto:
                mejor_resto = r
                mejor = i
        if mejor >= 0:
            partes[mejor] += 1
            restos[mejor] = -1
            sobrante -= 1
            quedan -= 1
        else:
            quedan = 0
    salida = []
    for p in partes:
        if negativo:
            p = -p
        salida.append(dec12(Decimal(p) / Decimal(factor)))
    return "Ok:" + "|".join(fmt_dec(x) for x in salida)


def py_percent(d, p):
    """El p por ciento de d, truncado al 12.º decimal."""
    return fmt_dec(dec12(d * p / Decimal(100)))


# ---------- generación de casos ----------

def rand_dec(rng):
    r = rng.random()
    if r < 0.30:
        n = rng.randint(-100000, 100000)
        f = rng.randint(0, 999999) / 10 ** 6
        return dec12(Decimal(n) + Decimal(f))
    if r < 0.75:
        n = rng.randint(-1000000, 1000000)
        f = rng.randint(0, 10 ** 12 - 1)
        return dec12(Decimal(n) + Decimal(f) * UNIT)
    if r < 0.90:
        # valores "redondos" de dinero
        return dec12(Decimal(rng.randint(-100000, 100000)) / Decimal(100))
    return dec12(Decimal(rng.randint(-100, 100)) / Decimal(10))


def rand_pesos(rng):
    n = rng.randint(0, 5)
    pesos = []
    for _ in range(n):
        r = rng.random()
        if r < 0.55:
            pesos.append(rng.randint(0, 10))
        elif r < 0.85:
            pesos.append(rng.randint(0, 1000))
        else:
            pesos.append(rng.randint(0, 100000))
    return pesos


def rand_texto_importe(rng):
    """Un texto de importe con la forma que acepta el módulo (o no)."""
    grupos = []
    n = rng.randint(1, 4)
    grupos.append(str(rng.randint(0, 999)))
    for _ in range(n - 1):
        grupos.append(str(rng.randint(0, 999)).rjust(3, "0"))
    ent = ".".join(grupos)
    s = ent
    if rng.random() < 0.6:
        s += "," + str(rng.randint(0, 999999)).rjust(rng.randint(1, 6), "0")
    if rng.random() < 0.3:
        s = "-" + s
    elif rng.random() < 0.1:
        s = "+" + s
    if rng.random() < 0.2:
        s = "  " + s + " "
    return s


def rand_caso(rng):
    return {
        "d": rand_dec(rng),
        "e": rand_dec(rng),
        "lugares": rng.randint(0, 12),
        "modo": rng.choice(MODOS)[0],
        "lugares2": rng.randint(0, 12),
        "modo2": rng.choice(MODOS)[0],
        "sep": rng.choice(SEPARADORES),
        "texto": rand_texto_importe(rng),
        "total": rand_dec(rng),
        "pesos": rand_pesos(rng),
        "lugares3": rng.randint(0, 12),
    }


# ---------- programa Tenaxo ----------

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
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def lit_dec(d):
    """Literal de Dec para Tenaxo: siempre con punto y sin notación científica."""
    return fmt_dec(d)


def cuerpo(caso, k):
    d = caso["d"]
    e = caso["e"]
    lugares = caso["lugares"]
    modo = caso["modo"]
    lugares2 = caso["lugares2"]
    modo2 = caso["modo2"]
    miles, dec = caso["sep"]
    texto = caso["texto"]
    total = caso["total"]
    pesos = caso["pesos"]
    lugares3 = caso["lugares3"]
    return [
        '    print("C%d")' % k,
        "    match money.round_to(%s, %d, %s) {" % (lit_dec(d), lugares, lit(modo)),
        '        Ok(v) => { print("Ok:" + text(v)) }',
        '        Err(e) => { print("Err") }',
        "    }",
        "    match money.round_to(%s, %d, %s) {" % (lit_dec(e), lugares2, lit(modo2)),
        '        Ok(v) => { print("Ok:" + text(v)) }',
        '        Err(e) => { print("Err") }',
        "    }",
        '    print("F:" + money.format_money(%s, %d, %s, %s))' % (lit_dec(d), lugares,
                                                                 lit(miles), lit(dec)),
        "    match money.parse_money(%s, %s, %s) {" % (lit(texto), lit(miles), lit(dec)),
        '        Ok(v) => { print("Ok:" + text(v)) }',
        '        Err(e) => { print("Err") }',
        "    }",
        "    match money.allocate(%s, [%s], %d) {" % (
            lit_dec(total), ", ".join(str(w) for w in pesos), lugares3),
        '        Ok(v) => { print("Ok:" + join(map(v, pure fn(x: Dec) -> Text { return text(x) }), "|")) }',
        '        Err(e) => { print("Err") }',
        "    }",
        '    print("P:" + text(money.percent(%s, %s)))' % (lit_dec(d), lit_dec(e)),
    ]


# ---------- lo que Python espera para un caso ----------

def esperado(caso):
    d = caso["d"]
    e = caso["e"]
    miles, dec = caso["sep"]
    return "\t".join([
        py_round_to(d, caso["lugares"], caso["modo"]),
        py_round_to(e, caso["lugares2"], caso["modo2"]),
        "F:" + py_format_money(d, caso["lugares"], miles, dec),
        py_parse_money(caso["texto"], miles, dec) or "Err",
        py_allocate(caso["total"], caso["pesos"], caso["lugares3"]),
        "P:" + py_percent(d, e),
    ])


# ---------- programa principal ----------

def main():
    rng = random.Random(SEED)
    casos = [rand_caso(rng) for _ in range(N_CASES)]
    # casos fijos: los bordes del módulo
    fijos = [
        {"d": Decimal(0), "e": Decimal(0), "lugares": 0, "modo": "half_even",
         "lugares2": 2, "modo2": "half_up", "sep": (".", ","), "texto": "0",
         "total": Decimal(0), "pesos": [1, 1, 1], "lugares3": 2},
        {"d": Decimal("-0.001"), "e": Decimal("0.5"), "lugares": 2, "modo": "half_even",
         "lugares2": 0, "modo2": "floor", "sep": (".", ","), "texto": "-1.234,50",
         "total": Decimal("-10.00"), "pesos": [1, 1, 1], "lugares3": 2},
        {"d": Decimal("2.5"), "e": Decimal("-2.5"), "lugares": 0, "modo": "half_even",
         "lugares2": 0, "modo2": "half_up", "sep": (",", "."), "texto": "1,234.56",
         "total": Decimal("100.00"), "pesos": [1, 2, 3], "lugares3": 2},
        {"d": Decimal("9.999"), "e": Decimal("0.15"), "lugares": 2, "modo": "up",
         "lugares2": 1, "modo2": "half_even", "sep": (" ", ","), "texto": "1 234 567,89",
         "total": Decimal("10.00"), "pesos": [7], "lugares3": 2},
        {"d": Decimal("1234567.5"), "e": Decimal("12.5"), "lugares": 14, "modo": "ceiling",
         "lugares2": 2, "modo2": "down", "sep": ("", ","), "texto": "1234567,89",
         "total": Decimal("1.00"), "pesos": [0, 1], "lugares3": 2},
        {"d": Decimal("-0.4"), "e": Decimal("100"), "lugares": 0, "modo": "floor",
         "lugares2": 0, "modo2": "up", "sep": (".", ","), "texto": "  12,50  ",
         "total": Decimal("-1.00"), "pesos": [1, 2], "lugares3": 2},
        {"d": Decimal("0.05"), "e": Decimal("0"), "lugares": 1, "modo": "half_even",
         "lugares2": 2, "modo2": "half_even", "sep": (".", ","), "texto": "abc",
         "total": Decimal("0.00"), "pesos": [0, 0], "lugares3": 2},
        {"d": Decimal("1"), "e": Decimal("1"), "lugares": 13, "modo": "half_even",
         "lugares2": -1, "modo2": "half_even", "sep": (".", "."), "texto": "1234",
         "total": Decimal("1.00"), "pesos": [], "lugares3": 2},
        {"d": Decimal("1"), "e": Decimal("1"), "lugares": 0, "modo": "redondear",
         "lugares2": 0, "modo2": "half_even", "sep": ("0", ","), "texto": "1.234.567,50",
         "total": Decimal("10.00"), "pesos": [-1, 2], "lugares3": 13},
    ]
    casos.extend(fijos)

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="money-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "money.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/money.tnax"', "fn main() {"]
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
                print("money oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa 7 líneas de salida (la marca + 6 resultados)
            if len(salida) != 7 * len(trozo):
                print("money oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)),
                      file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[7 * j + 1:7 * j + 7]
                lineas_tenaxo.append("\t".join(got))
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (caso %r)" % (i, casos[i]), file=sys.stderr)
                    for campo, gt, et in zip(
                            ["round_to1", "round_to2", "format", "parse", "allocate", "percent"],
                            g.split("\t"), e.split("\t")):
                        if gt != et:
                            print("    %-10s obtenida: %-30r esperada: %r" % (campo, gt, et),
                                  file=sys.stderr)
        if diffs:
            print("money oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("money oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
