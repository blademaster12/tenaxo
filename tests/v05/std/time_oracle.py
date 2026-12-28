#!/usr/bin/env python3
"""Oráculo de std/time.tnax: compara el módulo de Tenaxo con el datetime de Python.

Genera casos aleatorios con semilla fija (instantes entre el año 1 y el 9999, con
milisegundos aleatorios), más un juego fijo de casos de borde, y compara TODOS los
campos, el weekday, el day_of_year y todas las cadenas producidas.

Uso:  python3 tests/v05/std/time_oracle.py
Sale con 0 y "time oracle: N casos, 0 diferencias" si todo coincide; con 1 si no.
"""

import os
import random
import subprocess
import sys
from datetime import datetime, timedelta, timezone

# --- dónde está el repositorio y el compilador ---------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
COMPILADOR = os.path.join(REPO, "tenaxo.py")
MODULO = os.path.join(REPO, "std", "time.tnax")
TMP = "/root/kilo-work/v05-tmp/time"

PATRON_A = "%Y-%m-%d %H:%M:%S %j %a %b %%"
PATRON_B = "%d/%m/%Y %H:%M"

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def a_ms(dt):
    """datetime UTC -> milisegundos Unix (cuenta entera exacta, sin coma flotante)."""
    delta = dt - EPOCH
    return delta.days * 86400000 + delta.seconds * 1000 + delta.microseconds // 1000


# --- referencia de calendario (para days_in_month / bisiesto) --------------------


def es_bisiesto(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def dias_en_mes(y, m):
    if m in (1, 3, 5, 7, 8, 10, 12):
        return 31
    if m in (4, 6, 9, 11):
        return 30
    if m == 2:
        return 29 if es_bisiesto(y) else 28
    return 0


# --- calendario gregoriano proléptico (referencia propia, independiente) ----------
# Sirve para los años que el datetime de Python no tiene (el 0 y los negativos).
# Se valida contra datetime para los años 1..9999 (ver comprueba_referencia()).


def dias_desde_civil(y, m, d):
    """Días desde 1970-01-01 (algoritmo de Howard Hinnant, con suelo)."""
    yy = y - (1 if m <= 2 else 0)
    era = yy // 400
    yoe = yy - era * 400
    mm = m - 3 if m > 2 else m + 9
    doy = (153 * mm + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_desde_dias(z):
    """(año, mes, día) a partir de los días desde 1970-01-01."""
    zz = z + 719468
    era = zz // 146097
    doe = zz - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    return (y + (1 if m <= 2 else 0), m, d)


def weekday_proleptic(y, m, d):
    """0 = lunes."""
    return (dias_desde_civil(y, m, d) + 3) % 7


def anio_texto(y):
    """El año con signo y al menos 4 dígitos, como el format_iso del módulo."""
    if 0 <= y <= 9999:
        return "%04d" % y
    if y < 0:
        return "-%04d" % (-y)
    return "+%d" % y


def iso_proleptic(y, m, d, h, mi, s, ms):
    return "%s-%02d-%02dT%02d:%02d:%02d.%03dZ" % (anio_texto(y), m, d, h, mi, s, ms)


def comprueba_referencia():
    """La referencia propia debe coincidir con datetime en los años 1..9999."""
    for y in (1, 2, 99, 100, 400, 1582, 1900, 1969, 1970, 1999, 2000, 2024, 9998, 9999):
        for m in range(1, 13):
            for d in (1, 15, dias_en_mes(y, m)):
                dt = datetime(y, m, d, tzinfo=timezone.utc)
                ms = a_ms(dt)
                z = dias_desde_civil(y, m, d)
                if civil_desde_dias(z) != (y, m, d):
                    raise AssertionError("civil_desde_dias no cuadra: %d-%02d-%02d" % (y, m, d))
                if ms != z * 86400000:
                    raise AssertionError("dias_desde_civil no cuadra: %d-%02d-%02d" % (y, m, d))
                if weekday_proleptic(y, m, d) != dt.weekday():
                    raise AssertionError("weekday no cuadra: %d-%02d-%02d" % (y, m, d))


# --- lo que el módulo de Tenaxo debe producir ----------------------------------


def iso_de(dt):
    """format_iso de Tenaxo (isoformat de Python con 'Z' en vez de '+00:00')."""
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def espera_tenaxo(ms):
    """Las 10 líneas del caso 'A'.

    Los instantes del caso 'A' están siempre dentro del rango que Python soporta
    (con un margen de 40 días en los extremos) para que +37 días y ±1234567 ms no
    se salgan del calendario de Python: así el oráculo es el datetime de Python,
    no una cuenta propia.
    """
    d = EPOCH + timedelta(milliseconds=ms)
    d2 = d + timedelta(days=37)
    d3 = d - timedelta(days=37)
    d4 = d + timedelta(milliseconds=1234567)
    d5 = d - timedelta(milliseconds=1234567)
    return [
        "%d | %d | %d | %d | %d | %d | %d"
        % (d.year, d.month, d.day, d.hour, d.minute, d.second, d.microsecond // 1000),
        "%d | %d" % (d.weekday(), d.timetuple().tm_yday),
        iso_de(d),
        d.strftime(PATRON_A),
        d.strftime(PATRON_B),
        "U| %d" % a_ms(d),
        "%s | %s" % (iso_de(d2), iso_de(d3)),
        "%s | %s" % (iso_de(d4), iso_de(d5)),
        "%d" % (a_ms(d2) - a_ms(d)),
        "%s | %d" % (str(es_bisiesto(d.year)).lower(), dias_en_mes(d.year, d.month)),
    ]


def espera_campos(ms):
    """Las 5 líneas del caso 'B': solo campos y cadenas (sin aritmética).

    Sirve para los instantes extremos (año 1 y año 9999), donde Python no puede
    calcular ±37 días sin salirse de su rango.
    """
    d = EPOCH + timedelta(milliseconds=ms)
    return [
        "%d | %d | %d | %d | %d | %d | %d"
        % (d.year, d.month, d.day, d.hour, d.minute, d.second, d.microsecond // 1000),
        "%d | %d" % (d.weekday(), d.timetuple().tm_yday),
        iso_de(d),
        d.strftime(PATRON_A),
        d.strftime(PATRON_B),
    ]


def espera_componentes(y, m, d, h, mi, s, ms):
    """Las 7 líneas del caso 'D': componentes explícitos -> todo lo derivado.

    Aquí la referencia es el calendario gregoriano proléptico propio (validado
    contra el datetime de Python en los años 1..9999), porque Python no tiene
    el año 0 ni los años negativos.
    """
    z = dias_desde_civil(y, m, d)
    unix_ms = z * 86400000 + h * 3600000 + mi * 60000 + s * 1000 + ms
    w = weekday_proleptic(y, m, d)
    yoy = dias_desde_civil(y, 1, 1)
    ydoy = z - yoy + 1
    y2 = civil_desde_dias(z + 400)
    z3 = civil_desde_dias(z + 1)
    return [
        "%d | %d" % (w, ydoy),
        iso_proleptic(y, m, d, h, mi, s, ms),
        "%s-%02d-%02d %02d:%02d:%02d %03d %s %s %%"
        % (anio_texto(y), m, d, h, mi, s, ydoy, nombre_dia(w), nombre_mes(m)),
        "%s | %d" % (str(es_bisiesto(y)).lower(), dias_en_mes(y, m)),
        "U| %d" % unix_ms,
        "%s | %s" % (iso_proleptic(y2[0], y2[1], y2[2], h, mi, s, ms),
                     iso_proleptic(z3[0], z3[1], z3[2], h, mi, s, ms)),
        "%d" % (400 * 86400000),
    ]


def nombre_dia(w):
    return ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[w]


def nombre_mes(m):
    return ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[m - 1]


def texto_aceptado(t):
    """¿El texto lo acepta el módulo? (las reglas que documenta std/time.tnax)."""
    if len(t) < 10 or len(t) > 30:
        return False
    for k in (0, 1, 2, 3, 5, 6, 8, 9):
        if not (t[k].isdigit() and t[k].isascii()):
            return False
    if t[4] != "-" or t[7] != "-":
        return False
    y = int(t[0:4])
    m = int(t[5:7])
    d = int(t[8:10])
    if m < 1 or m > 12:
        return False
    if d < 1 or d > dias_en_mes(y, m):
        return False
    if len(t) == 10:
        return True
    if t[10] != "T" or len(t) < 19:
        return False
    for k in (11, 12, 14, 15, 17, 18):
        if not (t[k].isdigit() and t[k].isascii()):
            return False
    if int(t[11:13]) > 23 or int(t[14:16]) > 59 or int(t[17:19]) > 59:
        return False
    pos = 19
    if len(t) > 19 and t[19] == ".":
        if len(t) < 23:
            return False
        for k in (20, 21, 22):
            if not (t[k].isdigit() and t[k].isascii()):
                return False
        pos = 23
    if len(t) > pos:
        if t[pos] != "Z":
            return False
        pos += 1
    return pos == len(t)


def espera_parse(t):
    """Lo que el módulo debe devolver al analizar t."""
    if not texto_aceptado(t):
        return "ERR"
    y = int(t[0:4])
    m = int(t[5:7])
    d = int(t[8:10])
    if len(t) == 10:
        return "OK| %d | %d | %d | 0 | 0 | 0 | 0" % (y, m, d)
    hh = int(t[11:13])
    mi = int(t[14:16])
    ss = int(t[17:19])
    ms = int(t[20:23]) if len(t) > 19 and t[19] == "." else 0
    return "OK| %d | %d | %d | %d | %d | %d | %d" % (y, m, d, hh, mi, ss, ms)


# --- generación de casos --------------------------------------------------------

MIN_MS = a_ms(datetime(1, 1, 1, tzinfo=timezone.utc))
MAX_MS = a_ms(datetime(9999, 12, 31, 23, 59, 59, 999000, tzinfo=timezone.utc))

# Rango de años que admite el módulo (el mismo que declara std/time.tnax).
MIN_YEAR = -999999
MAX_YEAR = 999999
# para el caso 'A' (con aritmética) el instante se queda a un margen de 40 días
# de los extremos, para que Python pueda calcular +37 días y ±1234567 ms
MIN_MS_A = MIN_MS + 40 * 86400000
MAX_MS_A = MAX_MS - 40 * 86400000


def instante_aleatorio(rng):
    """ms aleatorios dentro del rango del año 1..9999 (Python no soporta año 0)."""
    return rng.randint(MIN_MS_A, MAX_MS_A)


def texto_iso_aleatorio(rng):
    """Un texto ISO válido según las reglas del módulo."""
    y = rng.randint(1, 9999)
    m = rng.randint(1, 12)
    d = rng.randint(1, dias_en_mes(y, m))
    t = "%04d-%02d-%02d" % (y, m, d)
    estilo = rng.randrange(4)
    if estilo == 0:
        return t
    if estilo == 1:
        return t + "T%02d:%02d:%02d" % (rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59))
    if estilo == 2:
        return t + "T%02d:%02d:%02d.%03dZ" % (rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59), rng.randint(0, 999))
    return t + "T%02d:%02d:%02d.%03d" % (rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59), rng.randint(0, 999))


def texto_iso_malo(rng):
    """Un texto que el módulo DEBE rechazar."""
    while True:
        eleccion = rng.randrange(12)
        if eleccion == 0:
            return ""
        if eleccion == 1:
            return "2026-13-01"
        if eleccion == 2:
            return "2026-00-10"
        if eleccion == 3:
            return "2026-02-30"
        if eleccion == 4:
            return "2026-04-31"
        if eleccion == 5:
            return "2023-02-29"
        if eleccion == 6:
            return "2026-12-28T24:00:00"
        if eleccion == 7:
            return "2026-12-28T23:60:00"
        if eleccion == 8:
            return "2026-12-28T23:59:60"
        if eleccion == 9:
            return "2026-12-28 05:30:00"
        if eleccion == 10:
            return "2026-1-8"
        if eleccion == 11:
            return "2026-12-28T05:30"


def espera_saturacion(ms):
    """Las 8 líneas del caso 'S': saturación en los extremos del rango admitido.

    El módulo admite los años -999999..999999. `from_unix_ms` recorta al extremo
    cuando el instante cae fuera, `add_days` y `add_ms` también. Aquí la referencia
    es el calendario gregoriano proléptico propio, porque Python no llega tan lejos.
    """
    dias_min = dias_desde_civil(MIN_YEAR, 1, 1)
    dias_max = dias_desde_civil(MAX_YEAR, 12, 31)

    def de_unix_ms(x):
        """Equivalente a time.from_unix_ms, con saturación."""
        z, resto = divmod(x, 86400000)
        if z < dias_min:
            return (MIN_YEAR, 1, 1, 0, 0, 0, 0)
        if z > dias_max:
            return (MAX_YEAR, 12, 31, 23, 59, 59, 999)
        y, m, d = civil_desde_dias(z)
        h, r = divmod(resto, 3600000)
        mi, r = divmod(r, 60000)
        s, ms = divmod(r, 1000)
        return (y, m, d, h, mi, s, ms)

    d = de_unix_ms(ms)
    y, m, dd, h, mi, s, mseg = d

    def con_dias(n):
        z = dias_desde_civil(y, m, dd) + n
        if z < dias_min:
            return (MIN_YEAR, 1, 1, h, mi, s, mseg)
        if z > dias_max:
            return (MAX_YEAR, 12, 31, h, mi, s, mseg)
        yy, mm, ddd = civil_desde_dias(z)
        return (yy, mm, ddd, h, mi, s, mseg)

    def con_ms(n):
        return de_unix_ms(dias_desde_civil(y, m, dd) * 86400000
                          + h * 3600000 + mi * 60000 + s * 1000 + mseg + n)

    def txt(t):
        return iso_proleptic(t[0], t[1], t[2], t[3], t[4], t[5], t[6])

    d1 = con_dias(800000000)
    d2 = con_dias(-800000000)
    d3 = con_ms(50000000000000000)
    d4 = con_ms(-50000000000000000)
    d5 = con_dias(1)

    # diff_ms(d, add_days(d,1)): add_days conserva la hora del día, así que la
    # diferencia es exactamente un día (salvo que el resultado saturo).
    def unix_de(t):
        return (dias_desde_civil(t[0], t[1], t[2]) * 86400000
                + t[3] * 3600000 + t[4] * 60000 + t[5] * 1000 + t[6])

    w = weekday_proleptic(y, m, dd)
    ydoy = dias_desde_civil(y, m, dd) - dias_desde_civil(y, 1, 1) + 1

    # to_unix_ms solo es válido si el año está dentro del rango
    if MIN_YEAR <= y <= MAX_YEAR:
        unix = unix_de(d)
        linea_u = "U| %d" % unix
    else:
        linea_u = "E"

    return [
        txt(d),
        txt(d1),
        txt(d2),
        txt(d3),
        txt(d4),
        "%d" % (unix_de(d5) - unix_de(d)),
        "%d | %d" % (w, ydoy),
        linea_u,
    ]


def main():
    if not os.path.exists(COMPILADOR):
        print("no encuentro el compilador:", COMPILADOR, file=sys.stderr)
        return 2

    # prepara el proyecto temporal: copia el módulo a lib/
    os.makedirs(os.path.join(TMP, "lib"), exist_ok=True)
    with open(MODULO, "r", encoding="utf-8") as f:
        fuente = f.read()
    with open(os.path.join(TMP, "lib", "time.tnax"), "w", encoding="utf-8") as f:
        f.write(fuente)

    programa = os.path.join(TMP, "oracle.tnax")
    if not os.path.exists(programa):
        print("no encuentro el programa temporal:", programa, file=sys.stderr)
        return 2

    rng = random.Random(20261228)

    comprueba_referencia()

    entradas = []          # líneas para el programa Tenaxo
    esperadas = []         # lo que debe imprimir cada caso
    casos = []             # (entrada, línea de salida esperada) para el informe

    def anade_a(ms):
        entradas.append("A|%d" % ms)
        for l in espera_tenaxo(ms):
            esperadas.append(l)
            casos.append(("A|%d" % ms, l))

    def anade_b(ms):
        entradas.append("B|%d" % ms)
        for l in espera_campos(ms):
            esperadas.append(l)
            casos.append(("B|%d" % ms, l))

    def anade_s(ms):
        entradas.append("S|%d" % ms)
        for l in espera_saturacion(ms):
            esperadas.append(l)
            casos.append(("S|%d" % ms, l))

    def anade_p(t):
        entradas.append("P|%s" % t)
        l = espera_parse(t)
        esperadas.append(l)
        casos.append(("P|%s" % t, l))

    def anade_d(y, m, d, h, mi, s, ms):
        entradas.append("D|%d|%d|%d|%d|%d|%d|%d" % (y, m, d, h, mi, s, ms))
        for l in espera_componentes(y, m, d, h, mi, s, ms):
            esperadas.append(l)
            casos.append(("D|%d|%d|%d|%d|%d|%d|%d" % (y, m, d, h, mi, s, ms), l))

    # 1. casos de borde fijos
    for ms in (0, 1, -1, 999, 1000, -1000, 86399999, 86400000, -86400000,
               MIN_MS_A, MAX_MS_A, MIN_MS_A + 1, MAX_MS_A - 1,
               a_ms(datetime(2000, 1, 1, tzinfo=timezone.utc)),
               a_ms(datetime(2026, 12, 28, 5, 30, 0, 123000, tzinfo=timezone.utc))):
        anade_a(ms)

    # 1b. los extremos del rango (año 1 y año 9999): solo campos, sin aritmética
    for ms in (MIN_MS, MIN_MS + 1, MIN_MS + 999, MAX_MS, MAX_MS - 1, MAX_MS - 999,
               MIN_MS + 86400000, MAX_MS - 86400000):
        anade_b(ms)

    # 2. instantes en días concretos (cambios de mes, de año, bisiestos)
    for texto in ("1970-01-01", "2000-02-29", "1900-03-01", "2400-02-29", "1999-12-31",
                  "2000-01-01", "2001-01-01", "2024-02-29", "2023-02-28", "9998-12-31"):
        ms = a_ms(datetime.strptime(texto, "%Y-%m-%d").replace(tzinfo=timezone.utc))
        anade_a(ms)
        anade_a(ms + 1)
        anade_a(ms + 86399999)

    # 3. casos aleatorios (semilla fija)
    for _ in range(300):
        anade_a(instante_aleatorio(rng))

    # 3b. componentes explícitos, incluidos años que Python no tiene (0 y negativos)    for _ in range(120):
        y = rng.randint(-2000, 12000)
        m = rng.randint(1, 12)
        d = rng.randint(1, dias_en_mes(y, m))
        anade_d(y, m, d, rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59), rng.randint(0, 999))
    for y in (0, -1, 1, -4, 100, -100, 10000, -10000, 1582, -4713):
        for m in (1, 2, 3, 12):
            anade_d(y, m, dias_en_mes(y, m), 23, 59, 59, 999)
            anade_d(y, m, 1, 0, 0, 0, 0)

    # 3c. saturación en los extremos del rango admitido (y casos aleatorios)
    for ms in (0, 1, -1, 9223372036854775807, -9223372036854775807,
               9223372036854775800, -9223372036854775800,
               31556889899999999, -31556889899999999,
               31556889899999999 - 1, -31556889899999999 + 1,
               1000000000000000, -1000000000000000,
               31556889899999999 + 86400000, -31556889899999999 - 86400000):
        anade_s(ms)
    for _ in range(60):
        anade_s(rng.randint(-31556889899999999, 31556889899999999))

    # 4. análisis: textos válidos e inválidos
    for _ in range(120):
        anade_p(texto_iso_aleatorio(rng))
    for _ in range(120):
        anade_p(texto_iso_malo(rng))
    for t in ("2026-12-28", "2026-12-28T05:30:00", "2026-12-28T05:30:00.123",
              "2026-12-28T05:30:00.123Z", "0001-01-01", "9999-12-31T23:59:59.999Z",
              "2000-02-29", "1900-02-29", "0000-01-01", "2026-12-28T05:30:00.1",
              "2026-12-28T05:30:00.12", "2026-12-28T05:30:00.1234", "2026-12-28T05:30:00.123ZZ",
              "2026-12-28Z", "2026-12-28T", "20261228", "2026-12-28T05:30:00+00:00"):
        anade_p(t)

    # --- ejecuta el programa Tenaxo -------------------------------------------
    entrada = "\n".join(entradas) + "\n"
    env = dict(os.environ)
    env["TENAXO_LANG"] = "en"
    proc = subprocess.run(
        [sys.executable, COMPILADOR, "run", programa],
        input=entrada,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=TMP,
        env=env,
        text=True,
    )
    if proc.returncode != 0:
        print("el programa Tenaxo terminó con código", proc.returncode, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        return 2

    salida = proc.stdout.split("\n")
    if salida and salida[-1] == "":
        salida.pop()

    if len(salida) != len(esperadas):
        print("el número de líneas no coincide: Tenaxo %d, Python %d"
              % (len(salida), len(esperadas)), file=sys.stderr)
        for i in range(min(len(salida), len(esperadas))):
            if salida[i] != esperadas[i]:
                print("primera diferencia en la línea %d (caso %s):\n  tenaxo: %r\n  python: %r"
                      % (i + 1, casos[i][0], salida[i], esperadas[i]), file=sys.stderr)
                break
        return 1

    diferencias = 0
    for i in range(len(salida)):
        if salida[i] != esperadas[i]:
            diferencias += 1
            if diferencias <= 20:
                print("diferencia en la línea %d (caso %s):\n  tenaxo: %r\n  python: %r"
                      % (i + 1, casos[i][0], salida[i], esperadas[i]), file=sys.stderr)

    if diferencias:
        print("time oracle: %d casos, %d diferencias" % (len(entradas), diferencias), file=sys.stderr)
        return 1

    print("time oracle: %d casos, 0 diferencias" % len(entradas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
