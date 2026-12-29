#!/usr/bin/env python3
"""Genera los datos del backtester de forma determinista.

Produce dos ficheros a partir de la MISMA semilla:

  ejemplos/backtest/datos/funding.csv   el CSV con el dataset
  ejemplos/backtest/lib/datos.tnax       un modulo de Tenaxo con el mismo CSV dentro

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

Por que hay dos ficheros:

- El CSV es la fuente de verdad: se lee, se documenta y se puede abrir con
  cualquier herramienta.
- El modulo de Tenaxo lleva el mismo CSV incrustado como texto, para que
  `main.tnax` pueda trabajar sin `use io` (y por tanto sin capacidades de
  escritura: `print` es suficiente para la salida). Es el camino que sigue
  `ejemplos/funding.tnax`, que tambien lleva su CSV incrustado.

Los dos se generan con la misma semilla y el programa comprueba en tiempo de
ejecucion que el CSV incrustado tiene las mismas filas que el CSV del disco.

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
FILAS_POR_TROZO = 50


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


def escapa(text):
    """Escapa un texto para que quepa en un literal de una linea de Tenaxo."""
    out = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    return "".join(out)


def escribe_modulo(rows, out_path):
    """Escribe lib/datos.tnax: el CSV incrustado como texto.

    El texto va partido en trozos, cada uno en su linea del fuente, y `texto()`
    los concatena. El parser de CSV de la biblioteca estandar (`std/csv.tnax`)
    entiende los finales de linea CRLF.
    """
    lineas = csv_text(rows).split("\r\n")
    # La ultima particion es "" (el texto acaba en CRLF).
    if lineas and lineas[-1] == "":
        lineas.pop()
    trozos = []
    for i in range(0, len(lineas), FILAS_POR_TROZO):
        trozo = "\r\n".join(lineas[i:i + FILAS_POR_TROZO]) + "\r\n"
        trozos.append(escapa(trozo))

    partes = []
    for i, t in enumerate(trozos):
        # El `+` va al final de la linea: Tenaxo no admite un operador al
        # principio de la linea (K010).
        sufijo = " +" if i + 1 < len(trozos) else ""
        partes.append('        "%s"%s' % (t, sufijo))

    # El numero de filas de datos es el numero de lineas del CSV menos la cabecera.
    n_filas = len(lineas) - 1

    texto = (
        "// lib/datos.tnax: el dataset del backtest incrustado como texto.\n"
        "// Generado por ejemplos/backtest/gen_datos.py -- NO editar a mano.\n"
        "//\n"
        "// El mismo CSV que esta en ejemplos/backtest/datos/funding.csv, con los mismos\n"
        "// finales de linea CRLF. Va incrustado para que main.tnax no necesite `use io`:\n"
        "// asi el programa imprime con `print` y no hace falta ningun `--allow write`.\n"
        "//\n"
        "// El texto va en varios trozos (uno por linea) porque un literal de un solo\n"
        "// renglon de 130 kB no es comodo de leer ni de revisar en un diff.\n"
        "\n"
        "// El numero de filas de datos (sin la cabecera).\n"
        "pub pure fn num_filas() -> Int {\n"
        "    return %d\n"
        "}\n"
        "\n"
        "// El CSV completo, con su cabecera y sus finales de linea CRLF.\n"
        "pub pure fn texto() -> Text {\n"
        "    return %s\n"
        "}\n"
    ) % (n_filas, "\n".join(partes))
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
