#!/usr/bin/env python3
"""Genera los datos del backtester de forma determinista.

Produce dos ficheros a partir de la MISMA semilla:

  ejemplos/backtest/datos/funding.csv   el CSV que lee main.tnax en tiempo de ejecucion
  ejemplos/backtest/lib/datos.tnax       un modulo con el mismo dataset, empaquetado

Los datos son SINTETICOS: no provienen de ningun exchange real. La semilla es fija,
asi que volver a ejecutar este script produce siempre los mismos ficheros.

Formato del CSV (RFC 4180, coma como separador, finales de linea CRLF):
    time_ms,exchange,symbol,rate_8h,price

- time_ms : marca de tiempo en milisegundos (epoch UTC), incrementos de 8 h.
- exchange: binance | bybit | okx
- symbol  : BTC | ETH | SOL
- rate_8h : tasa de funding de 8 h con signo (8 decimales). Positiva = el que
            tiene el perp largo paga; negativa = paga el que esta en corto.
- price   : precio del perp en ese instante (2 decimales).

El modulo lib/datos.tnax existe porque una funcion `pure` no puede leer ficheros ni
tener estado global, y `par_map` solo admite funciones puras. Cada fila del CSV se
empaqueta en un Int (un unico literal por fila) para que la funcion pura de la
barrida parallel pueda leer los datos que necesita sin efectos.

Empaquetado (un Int por fila):

    packed = simbolo * 10^16 + (precio_x100 + 10^7) * 10^8 + (tasa_x1e8 + 10^7)

con simbolo en {0, 1, 2} (BTC, ETH, SOL). Todos los campos son no negativos, asi que
el unpack es exacto con divisiones enteras.

Uso:
    python3 ejemplos/backtest/gen_datos.py
"""

import os
import random
from decimal import Decimal, ROUND_HALF_EVEN

SEED = 20240617
START_MS = 1704067200000  # 2024-01-01T00:00:00Z
STEP_MS = 8 * 60 * 60 * 1000  # 8 horas

EXCHANGES = ["binance", "bybit", "okx"]
SYMBOLS = ["BTC", "ETH", "SOL"]

# Precio inicial y volatilidad diaria por simbolo.
BASE_PRICE = {"BTC": Decimal("64250.00"), "ETH": Decimal("3510.00"), "SOL": Decimal("98.40")}
DAILY_VOL = {"BTC": Decimal("0.021"), "ETH": Decimal("0.031"), "SOL": Decimal("0.048")}

# Numero de periodos de 8 h por tanda. 3 simbolos x 3 exchanges = 9 filas por
# periodo; 100 periodos = 900 filas por tanda; 3 tandas + un resto = 3000 filas.
PERIODS = 100
TANDAS = 4
TOTAL_FILAS = 3000

# Desplazamientos del empaquetado.
OFF_PRICE = 10 ** 7
OFF_TASA = 10 ** 7
ESCALA_PRICE = 10 ** 2  # el precio se guarda con 2 decimales
ESCALA_TASA = 10 ** 8  # la tasa se guarda con 8 decimales

HEADER = "time_ms,exchange,symbol,rate_8h,price"


def q8(value):
    """Redondea a 8 decimales (half-even)."""
    return value.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_EVEN)


def q2(value):
    """Redondea a 2 decimales (half-even)."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def plano(d):
    """El texto de un Decimal en notacion normal (nunca cientifica).

    `parse_dec` de Tenaxo es estricto: no admite notacion cientifica, asi que
    el CSV tiene que llevar los decimales a mano.
    """
    return format(d, "f")


def gen_rows():
    """Genera el dataset.

    El funding no es ruido blanco: cambia de "regimen" cada pocos periodos
    (alcista o bajista), como en un mercado real. Asi hay tramos donde cobrar
    el funding todo el tiempo sale a cuenta y otros donde sale a perder, que es
    justo lo que hace interesante un umbral.
    """
    rng = random.Random(SEED)
    rows = []

    price = {s: BASE_PRICE[s] for s in SYMBOLS}
    bias = {s: Decimal("0.0") for s in SYMBOLS}
    # el regimen de cada simbolo: +1 o -1 (alcista / bajista)
    regimen = {s: 1 for s in SYMBOLS}
    # los periodos que quedan del regimen actual
    restante = {s: 0 for s in SYMBOLS}

    for tanda in range(TANDAS):
        for step in range(PERIODS):
            t_ms = START_MS + (tanda * PERIODS + step) * STEP_MS
            for symbol in SYMBOLS:
                ret = Decimal(str(rng.gauss(0.0, float(DAILY_VOL[symbol]))))
                price[symbol] = q2(price[symbol] * (Decimal("1") + ret))

                # ¿cambia de regimen?
                if restante[symbol] <= 0:
                    regimen[symbol] = -regimen[symbol] if rng.random() < 0.45 else regimen[symbol]
                    restante[symbol] = rng.randint(6, 26)
                restante[symbol] = restante[symbol] - 1

                # El regimen mueve el sesgo del funding; dentro de el, el
                # funding se mantiene pegado a ese sesgo (es un AR(1) rapido).
                objetivo = Decimal("0.00028") * Decimal(regimen[symbol])
                peso = Decimal("0.30")
                bias[symbol] = q8(bias[symbol] * (Decimal("1") - peso)
                                  + objetivo * peso
                                  + Decimal(str(rng.gauss(0.0, 0.000055))))

                for exchange in EXCHANGES:
                    # Cada exchange cotiza con su propio micro-spread.
                    spread = Decimal(str(rng.gauss(0.0, 0.000030)))
                    rate = q8(bias[symbol] + spread)
                    px = q2(price[symbol] * (Decimal("1")
                                             + Decimal(str(rng.gauss(0.0, 0.0004)))))
                    if px <= 0:
                        px = Decimal("0.01")
                    rows.append((t_ms, exchange, symbol, rate, px))

    # Orden estable: por tiempo, luego simbolo, luego exchange.
    rows.sort(key=lambda r: (r[0], r[2], r[1]))
    return rows[:TOTAL_FILAS]


def empaqueta(symbol, rate, px):
    """Empaqueta una fila en un Int (ver la cabecera del fichero)."""
    idx = SYMBOLS.index(symbol)
    tasa = int((rate * ESCALA_TASA).to_integral_value(rounding=ROUND_HALF_EVEN))
    precio = int((px * ESCALA_PRICE).to_integral_value(rounding=ROUND_HALF_EVEN))
    return idx * 10 ** 16 + (precio + OFF_PRICE) * 10 ** 8 + (tasa + OFF_TASA)


def escribe_csv(rows, out_path):
    lines = [HEADER]
    for t_ms, exchange, symbol, rate, px in rows:
        lines.append("%d,%s,%s,%s,%s" % (t_ms, exchange, symbol, plano(rate), plano(px)))
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        fh.write("\r\n".join(lines) + "\r\n")


def escribe_modulo(rows, out_path):
    """Escribe lib/datos.tnax: un Int empaquetado por fila."""
    valores = [empaqueta(sym, rate, px) for (_t, _ex, sym, rate, px) in rows]
    partes = []
    for i in range(0, len(valores), 4):
        trozo = valores[i:i + 4]
        partes.append("        " + ", ".join(str(v) for v in trozo) + ",")
    cuerpo = "\n".join(partes)
    texto = (
        "// lib/datos.tnax: snapshot empaquetado del dataset del backtest.\n"
        "// Generado por ejemplos/backtest/gen_datos.py -- NO editar a mano.\n"
        "//\n"
        "// Cada Int codifica una fila del CSV (ver gen_datos.py):\n"
        "//   simbolo * 10^16 + (precio_x100 + 10^7) * 10^8 + (tasa_x1e8 + 10^7)\n"
        "//\n"
        "// Existe porque `par_map` solo admite funciones `pure`, y una funcion pura no\n"
        "// puede leer un fichero (eso es un efecto) ni usar estado global.\n"
        "\n"
        "// El numero de filas del dataset.\n"
        "pub pure fn num_filas() -> Int {\n"
        "    return %d\n"
        "}\n"
        "\n"
        "// El dataset completo: un Int empaquetado por fila.\n"
        "pub pure fn filas() -> List[Int] {\n"
        "    return [\n"
        "%s\n"
        "    ]\n"
        "}\n"
        "\n"
        "// El simbolo de una fila empaquetada: 0 = BTC, 1 = ETH, 2 = SOL.\n"
        "pub pure fn simbolo(p: Int) -> Int {\n"
        "    return p / 10000000000000000\n"
        "}\n"
        "\n"
        "// La tasa de funding de 8 h de una fila empaquetada (con signo, 8 decimales).\n"
        "pub pure fn tasa(p: Int) -> Dec {\n"
        "    let v = p %% 10000000000000000\n"
        "    let t = (v / 100000000) %% 100000000\n"
        "    return (dec(t) - 10000000.0) / 100000000.0\n"
        "}\n"
        "\n"
        "// El precio de una fila empaquetada (2 decimales).\n"
        "pub pure fn precio(p: Int) -> Dec {\n"
        "    let v = p %% 10000000000000000\n"
        "    let pr = v / 100000000\n"
        "    return (dec(pr) - 10000000.0) / 100.0\n"
        "}\n"
    ) % (len(valores), cuerpo)
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(texto)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(here, "datos")
    lib_dir = os.path.join(here, "lib")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(lib_dir, exist_ok=True)

    rows = gen_rows()
    escribe_csv(rows, os.path.join(out_dir, "funding.csv"))
    escribe_modulo(rows, os.path.join(lib_dir, "datos.tnax"))

    print("escrito %s y %s (%d filas)"
          % (os.path.join(out_dir, "funding.csv"),
             os.path.join(lib_dir, "datos.tnax"),
             len(rows)))


if __name__ == "__main__":
    main()
