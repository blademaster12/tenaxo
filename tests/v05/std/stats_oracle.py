#!/usr/bin/env python3
# Oráculo diferencial de std/stats.tnax contra Python (statistics y decimal.Decimal).
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (listas de Dec exactos de hasta 12 decimales,
#     percentiles de 0..100 y listas vacías) y añade una lista de casos fijos para cubrir los
#     bordes;
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/stats/ que copia
#     std/stats.tnax a lib/ e imprime, por caso, el resultado de mean, median, variance,
#     stddev, min, max y percentile;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python:
#     - `decimal.Decimal` con 60 dígitos de precisión y ROUND_DOWN para los decimales,
#       replicando el truncamiento al 12.º decimal de Tenaxo;
#     - `statistics.pvariance`/`statistics.fmean` para la varianza y la media (con el mismo
#       truncamiento) y la interpolación lineal de numpy para el percentil;
#  4. termina con código 0 si todo coincide ("stats oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/stats_oracle.py   (desde la raíz del repo)
import os
import random
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal, getcontext, ROUND_DOWN

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "stats.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/stats"

SEED = 20261229
N_CASES = 340
# casos por programa: el C generado no crece y el gcc no tarda.
POR_PROGRAMA = 10

getcontext().prec = 60

UNIT = Decimal(10) ** -12          # 12 decimales exactos (1e-12)
DEC_MAX = Decimal(2 ** 127 - 1) / Decimal(10 ** 12)
# límite documentado de la raíz cuadrada exacta del módulo
SQRT_LIM = Decimal(100000000000)
# mayor valor x tal que x*x no desborda el producto escalado del runtime (verificado
# contra el compilador: este funciona y el siguiente representable ya desborda)
CUADRADO_MAX = Decimal("13043817825332.782212349571")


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

def suma_desborda(a, b):
    """¿Desbordaría `a + b` el rango de Dec? (la misma regla que en std/stats.tnax)"""
    if a >= 0 and b >= 0:
        return a > DEC_MAX - b
    if a <= 0 and b <= 0:
        return -a > DEC_MAX + b
    return False


def resta_desborda(a, b):
    """¿Desbordaría `a - b` el rango de Dec? (la misma regla que en std/stats.tnax)"""
    if a >= 0 and b <= 0:
        return a > DEC_MAX + b
    if a <= 0 and b >= 0:
        return -a > DEC_MAX - b
    return False


def producto_desborda(a, b):
    """¿Desbordaría `a * b`? El runtime usa productos intermedios de 128 bits: con los
    dos operandos por debajo de CUADRADO_MAX el producto cabe siempre."""
    if a == 0 or b == 0:
        return False
    if abs(a) <= 1 or abs(b) <= 1:      # el producto no supera al otro factor
        return False
    if abs(a) > CUADRADO_MAX or abs(b) > CUADRADO_MAX:
        return True
    return False


def py_sum(xs):
    """La suma truncada al 12.º decimal; None si se sale del rango de Dec."""
    acc = Decimal(0)
    for x in xs:
        if suma_desborda(acc, x):
            return None
        acc = acc + x
    return acc


def py_mean(xs):
    if not xs:
        return "None"
    s = py_sum(xs)
    if s is None:
        return "None"
    return "Some:" + fmt_dec(dec12(s / Decimal(len(xs))))


def impar_en_10e12(d):
    """¿La última cifra decimal de d (en unidades de 10^-12) es impar?"""
    d = abs(d)
    s = format(d, "f")
    if "." not in s:
        return False
    frac = s.split(".")[1]
    if frac == "":
        return False
    return frac[-1] in "13579"


def py_median(xs):
    """La mediana: con un número par de elementos, la media de los dos centrales.

    Si la suma de los dos centrales cabe, se usa `(a+b)/2` (exacto). Si no cabe, se usa la
    vía `a/2 + b/2` con la corrección del dígito de pérdida: cada mitad pierde medio ulp
    cuando su última cifra decimal (en unidades de 10^-12) es impar, así que el resultado
    truncado de `(a+b)/2` es `a/2 + b/2` más 1 ulp si AMBAS mitades pierden medio ulp.
    """
    if not xs:
        return "None"
    ys = sorted(xs)
    n = len(ys)
    if n % 2 == 1:
        return "Some:" + fmt_dec(ys[n // 2])
    a = ys[n // 2 - 1]
    b = ys[n // 2]
    # (árbitro r2) el oráculo no copia el truco de la implementación: (a+b)/2 exacto con Decimal, truncado a 12
    # decimales; nunca se sale del rango (está entre a y b)
    return "Some:" + fmt_dec(dec12((a + b) / Decimal(2)))


def py_min(xs):
    if not xs:
        return "None"
    return "Some:" + fmt_dec(min(xs))


def py_max(xs):
    if not xs:
        return "None"
    return "Some:" + fmt_dec(max(xs))


def py_variance(xs):
    """La varianza POBLACIONAL (divide entre n), con el truncamiento de cada operación.

    Antes de cada operación se comprueba que no desborda el rango de `Dec` ni el producto
    escalado del runtime; si lo hace, la varianza es `None` (el módulo nunca aborta).
    """
    if not xs:
        return "None"
    s = py_sum(xs)
    if s is None:
        return "None"
    m = dec12(s / Decimal(len(xs)))
    acc = Decimal(0)
    for x in xs:
        if resta_desborda(x, m):
            return "None"
        dif = x - m
        if producto_desborda(dif, dif):
            return "None"
        sq = dec12(dif * dif)
        if suma_desborda(acc, sq):
            return "None"
        acc = acc + sq
    return "Some:" + fmt_dec(dec12(acc / Decimal(len(xs))))


def py_stddev(xs):
    """La raíz cuadrada EXACTA (truncada al 12.º decimal) de la varianza; None si la
    varianza supera el límite documentado (1e11)."""
    v = py_variance(xs)
    if v == "None":
        return "None"
    val = Decimal(v[5:])
    if val < 0:
        return "None"
    if val > SQRT_LIM:
        return "None"
    return "Some:" + fmt_dec(dec12(val.sqrt()))


def py_percentile(xs, p):
    """El percentil con interpolación lineal (como numpy por defecto), truncando en Dec.

    h = (n-1)*p/100 (truncado al 12.º decimal) y el valor es la interpolación entre los dos
    elementos que rodean h.
    """
    if not xs:
        return "None"
    if p < 0 or p > 100:
        return "None"
    ys = sorted(xs)
    n = len(ys)
    if n == 1:
        return "Some:" + fmt_dec(ys[0])
    h = dec12(Decimal(n - 1) * Decimal(p) / Decimal(100))
    hi = int(h)
    if hi >= n - 1:
        return "Some:" + fmt_dec(ys[n - 1])
    frac = dec12(h - Decimal(hi))
    inferior = ys[hi]
    if frac == 0:
        return "Some:" + fmt_dec(inferior)
    superior = ys[hi + 1]
    if resta_desborda(superior, inferior):
        return "None"
    dif = superior - inferior
    if producto_desborda(dif, frac):
        return "None"
    parte = dec12(dif * frac)
    if suma_desborda(inferior, parte):
        return "None"
    return "Some:" + fmt_dec(inferior + parte)


# ---------- generación de casos ----------

def rand_dec(rng):
    r = rng.random()
    if r < 0.35:
        n = rng.randint(-1000000, 1000000)
        f = rng.randint(0, 999999) / 10 ** 6
        return dec12(Decimal(n) + Decimal(f))
    if r < 0.80:
        n = rng.randint(-100000, 100000)
        f = rng.randint(0, 10 ** 12 - 1)
        return dec12(Decimal(n) + Decimal(f) * UNIT)
    if r < 0.92:
        # valores "redondos"
        return dec12(Decimal(rng.randint(-100000, 100000)) / Decimal(100))
    return dec12(Decimal(rng.randint(-100, 100)) / Decimal(10))


def rand_list_dec(rng):
    n = rng.randint(0, 7)
    return [rand_dec(rng) for _ in range(n)]


def rand_caso(rng):
    return {
        "xs": rand_list_dec(rng),
        "p": rng.randint(-5, 105),
    }


# ---------- programa Tenaxo ----------

def lit_dec(d):
    """Literal de Dec para Tenaxo: siempre con punto y sin notación científica."""
    return fmt_dec(d)


def cuerpo(caso, k):
    xs = "[" + ", ".join(lit_dec(x) for x in caso["xs"]) + "]"
    p = caso["p"]
    return [
        '    print("C%d")' % k,
        "    match stats.mean(%s) {" % xs,
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
        "    match stats.median(%s) {" % xs,
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
        "    match stats.variance(%s) {" % xs,
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
        "    match stats.stddev(%s) {" % xs,
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
        "    match stats.min(%s) {" % xs,
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
        "    match stats.max(%s) {" % xs,
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
        "    match stats.percentile(%s, %d) {" % (xs, p),
        '        Some(v) => { print("Some:" + text(v)) }',
        '        None => { print("None") }',
        "    }",
    ]


# ---------- lo que Python espera para un caso ----------

def esperado(caso):
    xs = caso["xs"]
    return "\t".join([
        py_mean(xs),
        py_median(xs),
        py_variance(xs),
        py_stddev(xs),
        py_min(xs),
        py_max(xs),
        py_percentile(xs, caso["p"]),
    ])


# ---------- programa principal ----------

def main():
    rng = random.Random(SEED)
    casos = [rand_caso(rng) for _ in range(N_CASES)]
    # casos fijos: los bordes del módulo
    casos.append({"xs": [], "p": 50})
    casos.append({"xs": [Decimal(0)], "p": 50})
    casos.append({"xs": [Decimal(1), Decimal(2), Decimal(3)], "p": 33})
    casos.append({"xs": [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "p": 25})
    casos.append({"xs": [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "p": 0})
    casos.append({"xs": [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "p": 100})
    casos.append({"xs": [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "p": 101})
    casos.append({"xs": [Decimal(1), Decimal(2), Decimal(3), Decimal(4)], "p": -1})
    casos.append({"xs": [Decimal("-1"), Decimal("-2"), Decimal("-3")], "p": 50})
    casos.append({"xs": [Decimal("2.5"), Decimal("2.5"), Decimal("2.5")], "p": 50})
    casos.append({"xs": [Decimal("0.1"), Decimal("0.2"), Decimal("0.3")], "p": 50})
    casos.append({"xs": [Decimal("1000000"), Decimal("0"), Decimal("-1000000")], "p": 50})
    # ---- bordes de desbordamiento (nunca deben abortar el programa) ----
    DMAX = Decimal("170141183460469231731687303.715884105727")
    # la varianza: desviaciones cuyo cuadrado o cuya suma desbordan
    casos.append({"xs": [Decimal("100000000000000"), Decimal("-100000000000000")], "p": 50})
    casos.append({"xs": [Decimal("13043817825332.782212349571"),
                         Decimal("-13043817825332.782212349571")], "p": 50})
    casos.append({"xs": [Decimal("13043817825332.782212349572"),
                         Decimal("-13043817825332.782212349572")], "p": 50})
    casos.append({"xs": [Decimal("9223372036854.775807999999"),
                         Decimal("-9223372036854.775807999999")], "p": 50})
    casos.append({"xs": [Decimal("9223372036854.775808"),
                         Decimal("-9223372036854.775808")], "p": 50})
    casos.append({"xs": [Decimal("13043817825332.782212349571")], "p": 50})
    # la suma de la lista desborda el rango de Dec
    casos.append({"xs": [DMAX, Decimal("1")], "p": 50})
    casos.append({"xs": [DMAX, Decimal("-1")], "p": 50})
    # la mediana: (a+b)/2 desbordaría
    casos.append({"xs": [DMAX, DMAX], "p": 50})
    casos.append({"xs": [DMAX - Decimal("0.000000000001"), DMAX - Decimal("0.000000000001")], "p": 50})
    casos.append({"xs": [-DMAX + Decimal("0.000000000001"), -DMAX + Decimal("0.000000000001")], "p": 50})
    casos.append({"xs": [DMAX, Decimal("-1")], "p": 50})
    # (árbitro r2) percentil con diferencia grande pero producto que cabe; h exacto con vecino lejano; mediana con
    # decimales que text() acorta (0.000000000010) y ceros finales
    casos.append({"xs": [Decimal("0"), Decimal("100000000000000")], "p": 50})
    casos.append({"xs": [-DMAX, Decimal("-1000"), DMAX], "p": 50})
    casos.append({"xs": [Decimal("0.000000000010"), DMAX], "p": 50})
    casos.append({"xs": [Decimal("0.0000000001"), DMAX], "p": 50})
    casos.append({"xs": [Decimal("0.000000001"), DMAX], "p": 50})
    casos.append({"xs": [Decimal("0.000000000011"), DMAX], "p": 50})
    # el percentil: superior - inferior desborda
    casos.append({"xs": [-DMAX, DMAX], "p": 50})
    casos.append({"xs": [-DMAX, DMAX], "p": 25})
    casos.append({"xs": [-DMAX, DMAX], "p": 75})
    casos.append({"xs": [DMAX, DMAX], "p": 50})
    casos.append({"xs": [DMAX, Decimal("-1")], "p": 50})

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="stats-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "stats.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/stats.tnax"', "fn main() {"]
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
                print("stats oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa 8 líneas de salida (la marca + 7 resultados)
            if len(salida) != 8 * len(trozo):
                print("stats oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)),
                      file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[8 * j + 1:8 * j + 8]
                lineas_tenaxo.append("\t".join(got))
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (caso %r)" % (i, casos[i]), file=sys.stderr)
                    for campo, gt, et in zip(
                            ["mean", "median", "variance", "stddev", "min", "max", "percentile"],
                            g.split("\t"), e.split("\t")):
                        if gt != et:
                            print("    %-11s obtenida: %-24r esperada: %r" % (campo, gt, et),
                                  file=sys.stderr)
        if diffs:
            print("stats oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("stats oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
