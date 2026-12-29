#!/usr/bin/env python3
"""Referencia en Python del backtester de funding (origen de la verdad).

Este modulo es la implementacion de referencia: lee el CSV, aplica las tres
estrategias con `decimal.Decimal` (aritmetica exacta) y produce las mismas
lineas que imprime `ejemplos/backtest/main.tnax`.

Lo usan `check.py` (que compara la salida del programa con esta) y quien quiera
reproducir los numeros a mano.

Las reglas (identicas a las del README):

- Cada fila del CSV es un pago de funding cada 8 h. La posicion es de 1 unidad
  de nocional, valorada a `price` en ese instante.
- Una tasa positiva significa que el largo paga; una negativa, que paga el corto.
- El lado que cobra es el contrario de quien paga.
- Estrategia A: siempre en el lado que cobra. Comision (fee * price) en la
  primera fila de cada simbolo y en cada cambio de signo de la tasa.
- Estrategia B: solo cobra cuando |rate| > umbral. La posicion objetivo es
  corto si rate > 0, largo si rate < 0, y plano si |rate| <= umbral. Cada
  cambio de estado cuesta una comision (fee * price).
- Estrategia C: por cada (time_ms, symbol) se toma la diferencia entre la tasa
  maxima y la minima de los exchanges, por el precio medio; se pagan 2
  comisiones (fee * precio_medio) por operacion, y solo se opera si el spread
  es estrictamente positivo.
- Equity: la suma acumulada del funding cobrado menos las comisiones pagadas.
  El maximo drawdown es la mayor caida de esa equity desde su maximo anterior
  (que empieza en 0).
- La barrida prueba 200 combinaciones: umbral = (i % 20) * 0.00001 y
  fee = (i / 20 + 1) * 0.0001, con i en 0..199 (division entera). Ninguna
  comision es gratis: el rango va de 0.0001 a 0.0010 del nocional.
"""

import csv
import os
from decimal import Decimal, ROUND_DOWN

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "datos", "funding.csv")

SIMBOLOS = ["BTC", "ETH", "SOL"]

D = Decimal

# ---------------------------------------------------------------------------
# Aritmetica Dec de Tenaxo, replicada exactamente.
#
# Un Dec de Tenaxo es un Int64 con 12 decimales (escala 10^12). El producto
# |a|*|b|/10^12 se TRUNCa, y la division |a|/|b| se trunca a 12 decimales. No
# hay redondeo. Python no hace eso por defecto (su contexto usa 28 digitos
# significativos y redondea), asi que aqui se define una aritmetica propia.
# ---------------------------------------------------------------------------

UNIDAD = D("0.000000000001")


def d_mul(a, b):
    """El producto de dos Dec como lo hace Tenaxo: truncado a 12 decimales."""
    return (a * b).quantize(UNIDAD, rounding=ROUND_DOWN)


def d_div(a, b):
    """La division de dos Dec como la hace Tenaxo: truncada a 12 decimales."""
    return (a / b).quantize(UNIDAD, rounding=ROUND_DOWN)


def d_suma(xs):
    """La suma de Dec es exacta (no hay truncado al sumar)."""
    total = D(0)
    for x in xs:
        total = total + x
    return total


def lee_csv(ruta=CSV_PATH):
    """Devuelve la lista de filas: (time_ms, exchange, symbol, rate, price)."""
    filas = []
    with open(ruta, "r", encoding="utf-8", newline="") as fh:
        lector = csv.reader(fh)
        cabecera = next(lector)
        if cabecera != ["time_ms", "exchange", "symbol", "rate_8h", "price"]:
            raise ValueError("cabecera inesperada: %r" % (cabecera,))
        for f in lector:
            filas.append((int(f[0]), f[1], f[2], D(f[3]), D(f[4])))
    return filas


def estrategia_a(filas, fee):
    """Siempre en el lado que cobra. Devuelve (pnl, max_dd, trades)."""
    pnl = D(0)
    pico = D(0)
    max_dd = D(0)
    trades = 0
    signo = {}  # simbolo -> ultimo signo de la tasa visto (+1, -1, 0)
    for (_t, _ex, sym, rate, precio) in filas:
        s = 1 if rate > 0 else (-1 if rate < 0 else 0)
        anterior = signo.get(sym, 0)
        if s != 0:
            if anterior != s:
                # entrada (primera fila del simbolo) o cambio de lado
                pnl = pnl - d_mul(fee, precio)
                trades = trades + 1
            signo[sym] = s
            pnl = pnl + d_mul(abs(rate), precio)
        if pnl > pico:
            pico = pnl
        if pico - pnl > max_dd:
            max_dd = pico - pnl
    return pnl, max_dd, trades


def estrategia_b(filas, umbral, fee):
    """Solo cobra cuando |rate| > umbral. Devuelve (pnl, max_dd, trades)."""
    pnl = D(0)
    pico = D(0)
    max_dd = D(0)
    trades = 0
    estado = {}  # simbolo -> 0 plano, 1 largo, -1 corto
    for (_t, _ex, sym, rate, precio) in filas:
        if abs(rate) > umbral:
            objetivo = -1 if rate > 0 else 1
        else:
            objetivo = 0
        actual = estado.get(sym, 0)
        if objetivo != actual:
            pnl = pnl - d_mul(fee, precio)
            trades = trades + 1
            estado[sym] = objetivo
        if objetivo != 0:
            pnl = pnl + d_mul(abs(rate), precio)
        if pnl > pico:
            pico = pnl
        if pico - pnl > max_dd:
            max_dd = pico - pnl
    return pnl, max_dd, trades


def estrategia_c(filas, fee):
    """Arbitraje entre exchanges. Devuelve (pnl, max_dd, trades)."""
    grupos = {}
    orden = []
    for (t, ex, sym, rate, precio) in filas:
        clave = (t, sym)
        if clave not in grupos:
            grupos[clave] = []
            orden.append(clave)
        grupos[clave].append((rate, precio))

    pnl = D(0)
    pico = D(0)
    max_dd = D(0)
    trades = 0
    for clave in orden:
        grupo = grupos[clave]
        max_rate = max(r for (r, _p) in grupo)
        min_rate = min(r for (r, _p) in grupo)
        media = d_div(d_suma(p for (_r, p) in grupo), D(len(grupo)))
        spread = max_rate - min_rate
        if spread > 0:
            pnl = pnl + d_mul(spread, media) - d_mul(D(2) * fee, media)
            trades = trades + 1
        if pnl > pico:
            pico = pnl
        if pico - pnl > max_dd:
            max_dd = pico - pnl
    return pnl, max_dd, trades


def parametros(i):
    """(umbral, fee) de la combinacion i."""
    return D(i % 20) * D("0.00001"), D(i // 20 + 1) * D("0.0001")


def barrida(filas):
    """Las 200 combinaciones: lista de (i, pnl)."""
    salida = []
    for i in range(200):
        umbral, fee = parametros(i)
        pnl, _dd, _n = estrategia_b(filas, umbral, fee)
        salida.append((i, pnl))
    return salida


def top5(filas):
    """Las 5 mejores combinaciones, ordenadas por el PnL (de mayor a menor).

    `sort_by` de Tenaxo es estable y su comparador es estricto, asi que los
    empates conservan el orden del indice: aqui se ordena por (-pnl, i), que
    es el mismo criterio.
    """
    res = barrida(filas)
    orden = sorted(res, key=lambda par: (-par[1], par[0]))
    return orden[:5]


def fmt(d, decimales):
    """Como fmt_dec de Tenaxo: exactamente `decimales` decimales, half-even.

    Python escribe los ceros de una forma distinta ("0E-8"), asi que el texto
    se arma a mano: parte entera, punto y parte decimal (sin punto si no hay
    decimales que pedir).
    """
    q = D(1).scaleb(-decimales)
    v = d.quantize(q, rounding="ROUND_HALF_EVEN")
    if v == 0:
        # fmt_dec de Tenaxo no pone el signo en un resultado que redondea a cero
        return "0" if decimales <= 0 else "0." + "0" * decimales
    signo = "-" if v < 0 else ""
    v = abs(v)
    entero = int(v)
    frac = v - D(entero)
    if decimales <= 0:
        return "%s%d" % (signo, entero)
    digitos = str(frac.scaleb(decimales).to_integral_value())
    digitos = digitos.rjust(decimales + 1, "0")
    return "%s%s.%s" % (signo, entero, digitos[-decimales:])


def principal():
    filas = lee_csv()
    print("datos: %d filas" % len(filas))
    combos = top5(filas)
    mejor_i = combos[0][0]
    umbral, fee = parametros(mejor_i)
    pnl_a, dd_a, n_a = estrategia_a(filas, fee)
    pnl_c, dd_c, n_c = estrategia_c(filas, fee)
    print("combinaciones: %d" % len(barrida(filas)))
    for (rango, (i, pnl)) in enumerate(combos, 1):
        u, f = parametros(i)
        print("combo %d: umbral=%s fee=%s pnl=%s" % (rango, u, f, fmt(pnl, 10)))
    print("estrategia_a: pnl=%s max_dd=%s trades=%d" % (fmt(pnl_a, 10), fmt(dd_a, 10), n_a))
    print("estrategia_c: pnl=%s max_dd=%s trades=%d" % (fmt(pnl_c, 10), fmt(dd_c, 10), n_c))


if __name__ == "__main__":
    principal()
