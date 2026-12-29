#!/usr/bin/env python3
"""Genera los datos del backtester de forma determinista.

Produce ejemplos/backtest/datos/funding.csv a partir de una semilla fija.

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

HEADER = "time_ms,exchange,symbol,rate_8h,price"

# Numero de lineas del CSV por trozo del literal de texto del modulo.
# Cada trozo va en su propia linea del fuente, para no hacer una linea de
# 130 kB.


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
                    # Cada exchange cotiza con su propio micro-spread: es lo
                    # que da lugar al arbitrage de la estrategia C.
                    spread = Decimal(str(rng.gauss(0.0, 0.000150)))
                    rate = q8(bias[symbol] + spread)
                    px = q2(price[symbol] * (Decimal("1")
                                             + Decimal(str(rng.gauss(0.0, 0.0004)))))
                    if px <= 0:
                        px = Decimal("0.01")
                    rows.append((t_ms, exchange, symbol, rate, px))

    # Orden estable: por tiempo, luego simbolo, luego exchange.
    rows.sort(key=lambda r: (r[0], r[2], r[1]))
    return rows[:TOTAL_FILAS]


def csv_text(rows):
    """El CSV completo como texto, con finales de linea CRLF."""
    lines = [HEADER]
    for t_ms, exchange, symbol, rate, px in rows:
        lines.append("%d,%s,%s,%s,%s" % (t_ms, exchange, symbol, plano(rate), plano(px)))
    return "\r\n".join(lines) + "\r\n"


def escribe_csv(rows, out_path):
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(csv_text(rows))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(here, "datos")
    os.makedirs(out_dir, exist_ok=True)

    rows = gen_rows()
    escribe_csv(rows, os.path.join(out_dir, "funding.csv"))

    print("escrito %s (%d filas)" % (os.path.join(out_dir, "funding.csv"), len(rows)))


if __name__ == "__main__":
    main()
