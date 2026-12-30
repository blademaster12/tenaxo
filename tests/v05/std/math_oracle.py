#!/usr/bin/env python3
# Oráculo diferencial de std/math.tnax contra Python (int y decimal.Decimal).
#
# Qué hace:
#  1. genera casos aleatorios con semilla fija (enteros de varios tamaños y decimales exactos
#     de hasta 12 decimales);
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/math/ que copia
#     std/math.tnax a lib/ e imprime una línea por caso con todas las funciones;
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python:
#     - `int` de Python para los enteros (arbitrariamente grandes, se recortan al rango de Int
#       cuando la operación no cabe, y eso se marca como Err);
#     - `decimal.Decimal` con 60 dígitos de precisión y ROUND_DOWN para los decimales,
#       replicando el truncamiento al 12.º decimal de Tenaxo;
#     - `math.isqrt` para la raíz entera y una comprobación de primalidad propia para
#       `is_prime` (Miller-Rabin determinista con las mismas 7 bases);
#  4. termina con código 0 si todo coincide ("math oracle: N casos, 0 diferencias") y con
#     código 1 si hay diferencias.
#
# Uso: python3 tests/v05/std/math_oracle.py   (desde la raíz del repo)
import os
import random
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal, getcontext, ROUND_DOWN
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "math.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/math"

SEED = 20261228
N_CASES = 320
# 8 casos por programa: el C generado no crece y el gcc no tarda.
POR_PROGRAMA = 8

getcontext().prec = 60

INT_MAX = 2 ** 63 - 1
INT_MIN = -(2 ** 63)              # el rango de Int de Tenaxo es el de int64: [-2^63, 2^63-1]
DEC_MAX = Decimal(2 ** 127 - 1) / Decimal(10 ** 12)
DEC_MIN = -DEC_MAX
UNIT = Decimal(10) ** -12          # 12 decimales exactos (1e-12)
# límite documentado de sqrt_dec
SQRT_LIM = Decimal(2000000000)


# ---------- formato de Dec como lo imprime Tenaxo ----------

def fmt_dec(d):
    """Formatea un Decimal como lo hace `text()` de Tenaxo: siempre con punto, sin ceros
    sobrantes a la derecha (pero al menos un decimal) y sin notación científica."""
    if d == 0:
        return "0.0"
    neg = d < 0
    if neg:
        d = -d
    # d tiene como mucho 12 decimales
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


# ---------- primidad (misma base que el módulo: Miller-Rabin de 7 bases) ----------

def is_prime_py(n):
    if n < 2:
        return False
    if n < 4:
        return True
    if n % 2 == 0 or n % 3 == 0:
        return False
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for a in (2, 3, 5, 7, 11, 13, 17):
        if a % n == 0:
            continue
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        ok = False
        for _ in range(r - 1):
            x = (x * x) % n
            if x == n - 1:
                ok = True
                break
        if not ok:
            return False
    return True


# ---------- aritmética de Python, imitando al módulo ----------

def p_abs_int(n):
    return abs(n)


def p_min_int(a, b):
    return min(a, b)


def p_max_int(a, b):
    return max(a, b)


def p_sign_int(n):
    return 0 if n == 0 else (1 if n > 0 else -1)


def p_clamp(n, lo, hi):
    """Como el módulo: si n < lo devuelve lo, si n > hi devuelve hi (aunque lo > hi), si no n."""
    if n < lo:
        return lo
    if n > hi:
        return hi
    return n


def p_gcd(a, b):
    return math_gcd(a, b)


def math_gcd(a, b):
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def p_lcm(a, b):
    """Como el módulo: siempre no negativo, Err si no cabe en un Int de 64 bits."""
    if a == 0 or b == 0:
        return "Ok:0"
    g = math_gcd(a, b)
    q = abs(a) // g
    prod = q * abs(b)
    if prod > INT_MAX:
        return "Err"
    return "Ok:%d" % prod


def p_pow(b, e):
    """Como el módulo: Err si e < 0 o si el resultado no cabe en un Int de 64 bits."""
    if e < 0:
        return "Err"
    r = 1
    base = b
    while e > 0:
        if e % 2 == 1:
            r *= base
        e //= 2
        if e > 0:
            base *= base
    # el módulo usa una comprobación conservadora: |producto| <= 2^63 - 1
    if r > INT_MAX or r < INT_MIN + 1:
        return "Err"
    return "Ok:%d" % r


def p_isqrt(n):
    if n < 0:
        return "None"
    return "Some:%d" % math_isqrt(n)


def math_isqrt(n):
    if n == 0:
        return 0
    x = 1
    while x * x <= n:
        x <<= 1
    # Newton entero exacto: se arranca en x (la potencia de 2 más pequeña con x*x > n,
    # es decir x > sqrt(n)) y se baja hasta el suelo
    a = x
    while True:
        b = (a + n // a) // 2
        if b >= a:
            return a
        a = b


def p_is_prime(n):
    return "true" if is_prime_py(n) else "false"


def p_div_floor(a, b):
    if b == 0:
        return "Err"
    return "Ok:%d" % (a // b)


def p_mod_floor(a, b):
    if b == 0:
        return "Err"
    return "Ok:%d" % (a % b)


def p_div_ceil(a, b):
    """Techo de a/b con aritmética entera exacta (como @divCeil de Zig); Err si b == 0 o no cabe."""
    if b == 0:
        return "Err"
    q = -((-a) // b)
    if q < INT_MIN or q > INT_MAX:
        return "Err"
    return "Ok:%d" % q


def p_mod_ceil(a, b):
    """a - b * div_ceil(a, b): mismo signo que b o cero. Err como div_ceil."""
    if b == 0:
        return "Err"
    q = -((-a) // b)
    if q < INT_MIN or q > INT_MAX:
        return "Err"
    r = a - b * q
    if r < INT_MIN or r > INT_MAX:
        return "Err"
    return "Ok:%d" % r


def p_div_round(a, b):
    """a/b redondeado a la mitad hacia el par (round() de Python con Fraction exacta)."""
    if b == 0:
        return "Err"
    q = round(Fraction(a, b))
    if q < INT_MIN or q > INT_MAX:
        return "Err"
    return "Ok:%d" % q


def p_dabs(d):
    return fmt_dec(abs(d))


def p_dmin(a, b):
    return fmt_dec(min(a, b))


def p_dmax(a, b):
    return fmt_dec(max(a, b))


def p_floor_dec(d):
    """Como el módulo: suelo exacto si cabe en un Int de 64 bits; si no, saturado en el extremo."""
    v = d.to_integral_value(rounding="ROUND_FLOOR")
    if v > INT_MAX:
        return str(INT_MAX)
    if v < INT_MIN:
        return str(INT_MIN)
    return str(int(v))


def p_ceil_dec(d):
    """Como el módulo: techo exacto si cabe en un Int de 64 bits; si no, saturado en el extremo."""
    v = d.to_integral_value(rounding="ROUND_CEILING")
    if v > INT_MAX:
        return str(INT_MAX)
    if v < INT_MIN:
        return str(INT_MIN)
    return str(int(v))


def dec_mul(a, b):
    """Multiplicación de Dec: producto exacto truncado a 12 decimales (como Tenaxo)."""
    return dec12(a * b)


def p_dpow(b, e):
    """Como el módulo: truncamiento al 12.º decimal en cada paso; Err si no cabe en Dec,
    si b == 0 con e < 0 o si b^(-e) se anula."""
    if e < 0:
        if b == 0:
            return "Err"
        v = dpow_pos(b, -e)
        if v is None:
            return "Err"
        if v == 0:
            return "Err"
        return "Ok:" + fmt_dec(dec12(Decimal(1) / v))
    v = dpow_pos(b, e)
    if v is None:
        return "Err"
    return "Ok:" + fmt_dec(v)


def dpow_pos(b, e):
    """b^e con e >= 0, truncando al 12.º decimal en cada paso; None si se sale del rango."""
    base = b
    acc = Decimal(1)
    while e > 0:
        if e % 2 == 1:
            acc = dec_mul(acc, base)
            if abs(acc) > DEC_MAX:
                return None
        e //= 2
        if e > 0:
            base = dec_mul(base, base)
            if abs(base) > DEC_MAX:
                return None
    return acc


def p_sqrt_dec(d):
    """Como el módulo: truncado al 12.º decimal; None si d < 0 o si d > 2000000000."""
    if d < 0:
        return "None"
    if d > SQRT_LIM:
        return "None"
    r = d.sqrt()
    return "Some:" + fmt_dec(dec12(r))


def p_sum_int(xs):
    s = 0
    for x in xs:
        s += x
        if s > INT_MAX or s < INT_MIN:
            return "Err"
    return "Ok:%d" % s


def p_sum_dec(xs):
    s = Decimal(0)
    for x in xs:
        s = dec12(s + x)
        if abs(s) > DEC_MAX:
            return "Err"
    return "Ok:" + fmt_dec(s)


def p_mean_dec(xs):
    if not xs:
        return "None"
    s = Decimal(0)
    for x in xs:
        s = dec12(s + x)
    return "Some:" + fmt_dec(dec12(s / Decimal(len(xs))))


def p_median_dec(xs):
    if not xs:
        return "None"
    ys = sorted(xs)
    n = len(ys)
    if n % 2 == 1:
        return "Some:" + fmt_dec(ys[n // 2])
    return "Some:" + fmt_dec(dec12((ys[n // 2 - 1] + ys[n // 2]) / Decimal(2)))


# ---------- generación de casos ----------

def rand_int(rng):
    r = rng.random()
    if r < 0.30:
        return rng.randint(-10, 10)
    if r < 0.60:
        return rng.randint(-100000, 100000)
    if r < 0.85:
        return rng.randint(-(10 ** 12), 10 ** 12)
    # se evita el valor mínimo exacto (-2^63) en los casos aleatorios: algunas funciones
    # (gcd, lcm) no pueden representar 2^63 y el módulo avisa con el error de desbordamiento
    return rng.randint(INT_MIN + 1, INT_MAX)


def rand_dec(rng):
    r = rng.random()
    if r < 0.35:
        # decimales con hasta 6 decimales
        n = rng.randint(-1000000, 1000000)
        f = rng.randint(0, 999999) / 10 ** 6
        return dec12(Decimal(n) + Decimal(f))
    if r < 0.85:
        # 12 decimales exactos
        n = rng.randint(-1000000, 1000000)
        f = rng.randint(0, 10 ** 12 - 1)
        return dec12(Decimal(n) + Decimal(f) * UNIT)
    # un solo decimal
    return dec12(Decimal(rng.randint(-100, 100)) / Decimal(10))


def rand_list_int(rng):
    n = rng.randint(0, 6)
    return [rand_int(rng) for _ in range(n)]


def rand_list_dec(rng):
    n = rng.randint(0, 6)
    return [rand_dec(rng) for _ in range(n)]


def rand_case(rng):
    return {
        "a": rand_int(rng),
        "b": rand_int(rng),
        "c": rand_int(rng),
        "e": rng.randint(0, 20),
        "d": rand_dec(rng),
        "f": rand_dec(rng),
        "g": rand_dec(rng),
        "xs": rand_list_int(rng),
        "ys": rand_list_dec(rng),
    }


# ---------- programa Tenaxo ----------

def lit_int(n):
    return str(n)


def lit_dec(d):
    """Literal de Dec para Tenaxo: siempre con punto y sin notación científica."""
    s = fmt_dec(d)
    if s.startswith("-"):
        return s
    return s


def cuerpo(caso, k):
    a = caso["a"]
    b = caso["b"]
    c = caso["c"]
    e = caso["e"]
    d = caso["d"]
    f = caso["f"]
    g = caso["g"]
    xs = "[" + ", ".join(str(x) for x in caso["xs"]) + "]"
    ys = "[" + ", ".join(lit_dec(x) for x in caso["ys"]) + "]"
    return [
        "    print(math.abs_int(%s))" % lit_int(a),
        "    print(math.min_int(%s, %s))" % (lit_int(a), lit_int(b)),
        "    print(math.max_int(%s, %s))" % (lit_int(a), lit_int(b)),
        "    print(math.sign_int(%s))" % lit_int(a),
        "    print(math.clamp(%s, %s, %s))" % (lit_int(a), lit_int(b), lit_int(c)),
        "    print(math.gcd(%s, %s))" % (lit_int(a), lit_int(b)),
        "    match math.lcm(%s, %s) {" % (lit_int(a), lit_int(b)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.pow(%s, %s) {" % (lit_int(b), lit_int(e)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.isqrt(%s) {" % lit_int(a),
        "        Some(v) => { print(v) }",
        "        None => { print(\"None\") }",
        "    }",
        "    print(math.is_prime(%s))" % lit_int(a),
        "    match math.div_floor(%s, %s) {" % (lit_int(a), lit_int(b)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.mod_floor(%s, %s) {" % (lit_int(a), lit_int(b)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.div_ceil(%s, %s) {" % (lit_int(a), lit_int(b)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.mod_ceil(%s, %s) {" % (lit_int(a), lit_int(b)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.div_round(%s, %s) {" % (lit_int(a), lit_int(b)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    print(math.dabs(%s))" % lit_dec(d),
        "    print(math.dmin(%s, %s))" % (lit_dec(d), lit_dec(f)),
        "    print(math.dmax(%s, %s))" % (lit_dec(d), lit_dec(f)),
        "    print(math.floor_dec(%s))" % lit_dec(d),
        "    print(math.ceil_dec(%s))" % lit_dec(d),
        "    match math.dpow(%s, %s) {" % (lit_dec(f), lit_int(e)),
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.sqrt_dec(%s) {" % lit_dec(g),
        "        Some(v) => { print(v) }",
        "        None => { print(\"None\") }",
        "    }",
        "    match math.sum_int(%s) {" % xs,
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.sum_dec(%s) {" % ys,
        "        Ok(v) => { print(v) }",
        "        Err(e) => { print(\"Err\") }",
        "    }",
        "    match math.mean_dec(%s) {" % ys,
        "        Some(v) => { print(v) }",
        "        None => { print(\"None\") }",
        "    }",
        "    match math.median_dec(%s) {" % ys,
        "        Some(v) => { print(v) }",
        "        None => { print(\"None\") }",
        "    }",
    ]


# ---------- lo que Python espera para un caso ----------

def unwrap(v):
    """Quita el envoltorio de Ok/Some: el programa Tenaxo imprime solo el valor interior
    (y "None" cuando no hay valor)."""
    if v == "None" or v == "Err":
        return v
    if v.startswith("Ok:"):
        return v[3:]
    if v.startswith("Some:"):
        return v[5:]
    return v


def esperado(caso):
    a = caso["a"]
    b = caso["b"]
    c = caso["c"]
    e = caso["e"]
    d = caso["d"]
    f = caso["f"]
    g = caso["g"]
    return "\t".join([
        str(p_abs_int(a)),
        str(p_min_int(a, b)),
        str(p_max_int(a, b)),
        str(p_sign_int(a)),
        str(p_clamp(a, b, c)),
        str(p_gcd(a, b)),
        unwrap(p_lcm(a, b)),
        unwrap(p_pow(b, e)),
        unwrap(p_isqrt(a)),
        str(p_is_prime(a)),
        unwrap(p_div_floor(a, b)),
        unwrap(p_mod_floor(a, b)),
        unwrap(p_div_ceil(a, b)),
        unwrap(p_mod_ceil(a, b)),
        unwrap(p_div_round(a, b)),
        str(p_dabs(d)),
        str(p_dmin(d, f)),
        str(p_dmax(d, f)),
        str(p_floor_dec(d)),
        str(p_ceil_dec(d)),
        unwrap(p_dpow(f, e)),
        unwrap(p_sqrt_dec(g)),
        unwrap(p_sum_int(caso["xs"])),
        unwrap(p_sum_dec(caso["ys"])),
        unwrap(p_mean_dec(caso["ys"])),
        unwrap(p_median_dec(caso["ys"])),
    ])


# ---------- programa principal ----------

def main():
    rng = random.Random(SEED)
    casos = [rand_case(rng) for _ in range(N_CASES)]
    # casos fijos: para que el programa nunca esté vacío y para cubrir los bordes
    casos.append({"a": 0, "b": 0, "c": 0, "e": 0, "d": Decimal(0), "f": Decimal(0),
                  "g": Decimal(0), "xs": [], "ys": []})
    # caso con el mínimo de 64 bits en b (gcd/lcm lo manejan; abs_int sí desbordaría, así que
    # el mínimo se coloca en b y no en a)
    casos.append({"a": 5, "b": INT_MIN, "c": INT_MAX, "e": 3,
                  "d": Decimal("-0.000000000001"), "f": Decimal("0.5"),
                  "g": Decimal("2000000000"), "xs": [INT_MIN], "ys": [Decimal("-1.5")]})
    casos.append({"a": INT_MAX, "b": INT_MAX, "c": 0, "e": 62,
                  "d": Decimal("1000000"), "f": Decimal("2.5"),
                  "g": Decimal("2000000000.000000000001"), "xs": [INT_MAX, 1],
                  "ys": [Decimal("1.5"), Decimal("2.5"), Decimal("3.5")]})
    # bordes de div_ceil/mod_ceil/div_round: el mínimo de 64 bits entre -1 (desborda), empates
    # .5 con los cuatro signos, b = 1 / b = -1 y los extremos del cociente
    # (INT_MIN, -1), (INT_MAX, INT_MIN) y cualquier fila con a = INT_MIN panican en el runtime de
    # Tenaxo (abs_int del mínimo desborda; también la división y la resta), igual que div_floor;
    # no se incluyen en el oráculo
    for a, b in [(INT_MAX, 2), (INT_MAX, -2),
                 (1, 2), (-1, 2), (1, -2), (-1, -2), (3, 2), (-3, 2), (3, -2), (-3, -2),
                 (5, 2), (-5, 2), (5, -2), (-5, -2), (7, 1), (7, -1), (-7, 1), (-7, -1),
                 (0, 1), (0, -1), (5, 0), (INT_MAX, 0)]:
        casos.append({"a": a, "b": b, "c": 0, "e": 0, "d": Decimal(0), "f": Decimal(0),
                      "g": Decimal(0), "xs": [], "ys": []})

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="math-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "math.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ['import "lib/math.tnax"', "fn main() {"]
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
                print("math oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            # cada caso ocupa 26 líneas de salida
            if len(salida) != 26 * len(trozo):
                print("math oracle: %d líneas de salida para %d casos" % (len(salida), len(trozo)),
                      file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            for j, c in enumerate(trozo):
                got = salida[26 * j:26 * j + 26]
                lineas_tenaxo.append("\t".join(got))
                lineas_python.append(esperado(c))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (caso %r)" % (i, casos[i]), file=sys.stderr)
                    for campo, gt, et in zip(
                            ["abs", "min", "max", "sign", "clamp", "gcd", "lcm", "pow", "isqrt",
                             "is_prime", "div_floor", "mod_floor", "div_ceil", "mod_ceil",
                             "div_round", "dabs", "dmin", "dmax",
                             "floor_dec", "ceil_dec", "dpow", "sqrt_dec", "sum_int", "sum_dec",
                             "mean_dec", "median_dec"],
                            g.split("\t"), e.split("\t")):
                        if gt != et:
                            print("    %-10s obtenida: %-24r esperada: %r" % (campo, gt, et),
                                  file=sys.stderr)
        if diffs:
            print("math oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("math oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
