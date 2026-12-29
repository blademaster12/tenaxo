#!/usr/bin/env python3
"""Comprueba que el backtester de Tenaxo da los mismos numeros que la referencia.

Ejecuta `ejemplos/backtest/main.tnax` (que necesita `--allow write` para
escribir en la salida estandar y `--allow read:ejemplos/backtest/datos` para
leer el CSV) y compara su salida linea a linea con la referencia en Python
(`ref.py`, la misma aritmetica Dec de Tenaxo: 12 decimales, truncados).

Si todo cuadra, imprime `backtest: igual` y sale con codigo 0. Si no, imprime
la diferencia y sale con codigo 1.

Uso:
    python3 ejemplos/backtest/check.py
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(HERE, "..", ".."))
PROGRAMA = os.path.join(HERE, "main.tnax")
DATOS = "ejemplos/backtest/datos"

sys.path.insert(0, HERE)

import ref  # noqa: E402  (despues de ajustar sys.path)


def ejecuta_programa():
    """Ejecuta main.tnax y devuelve (codigo, salida, error)."""
    cmd = [
        os.path.join(RAIZ, "tenaxo.py"), "run", PROGRAMA,
        "--allow", "write",
        "--allow", "read:" + DATOS,
    ]
    env = dict(os.environ)
    env["TENAXO_LANG"] = env.get("TENAXO_LANG", "es")
    p = subprocess.run(cmd, cwd=RAIZ, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def linea_combo(num, i, pnl_x100, pnl, dd, trades):
    """La linea de la tabla que imprime main.tnax."""
    u, f = ref.parametros(i)
    return ("  %d  %s  %s  %s  %s  %d"
            % (num, ref.fmt(u, 8), ref.fmt(f, 8), ref.fmt(pnl, 10),
               ref.fmt(dd, 10), trades))


def esperado():
    """Las lineas que el programa deberia imprimir."""
    filas = ref.lee_csv()
    lineas = []

    lineas.append("datos: %d filas" % len(filas))
    lineas.append("datos: coinciden con el snapshot lib/datos.tnax")
    lineas.append("combinaciones: 200")

    lineas.append("")
    lineas.append("top 5 combinaciones (estrategia B)")
    lineas.append("  #  umbral      fee        pnl            max_dd        trades")

    combos = ref.top5(filas)
    for num, (i, _x100) in enumerate(combos, 1):
        u, f = ref.parametros(i)
        pnl, dd, trades = ref.estrategia_b(filas, u, f)
        lineas.append(linea_combo(num, i, _x100, pnl, dd, trades))

    mejor = combos[0][0]
    u, fee = ref.parametros(mejor)
    pnl_a, dd_a, n_a = ref.estrategia_a(filas, fee)
    pnl_c, dd_c, n_c = ref.estrategia_c(filas, fee)

    lineas.append("")
    lineas.append("mejor: umbral=%s fee=%s" % (ref.fmt(u, 8), ref.fmt(fee, 8)))
    lineas.append("estrategia_a: pnl=%s max_dd=%s trades=%d"
                  % (ref.fmt(pnl_a, 10), ref.fmt(dd_a, 10), n_a))
    lineas.append("estrategia_c: pnl=%s max_dd=%s trades=%d"
                  % (ref.fmt(pnl_c, 10), ref.fmt(dd_c, 10), n_c))
    return lineas


def main():
    codigo, salida, error = ejecuta_programa()
    if codigo != 0:
        sys.stderr.write("el programa fallo con codigo %d\n" % codigo)
        if error:
            sys.stderr.write(error)
        return 1

    lineas_programa = salida.split("\n")
    if lineas_programa and lineas_programa[-1] == "":
        lineas_programa.pop()
    lineas_ref = esperado()

    if len(lineas_programa) != len(lineas_ref):
        sys.stderr.write("distinto numero de lineas: programa %d, referencia %d\n"
                         % (len(lineas_programa), len(lineas_ref)))
        for i in range(max(len(lineas_programa), len(lineas_ref))):
            a = lineas_programa[i] if i < len(lineas_programa) else "<falta>"
            b = lineas_ref[i] if i < len(lineas_ref) else "<falta>"
            if a != b:
                sys.stderr.write("linea %d:\n  programa:   %s\n  referencia: %s\n"
                                 % (i + 1, a, b))
        return 1

    for i, (a, b) in enumerate(zip(lineas_programa, lineas_ref)):
        if a != b:
            sys.stderr.write("linea %d distinta:\n  programa:   %s\n  referencia: %s\n"
                             % (i + 1, a, b))
            return 1

    # La salida del programa se enseña tal cual: asi el comando de
    # verificacion muestra la tabla del backtest.
    sys.stdout.write(salida)
    if not salida.endswith("\n"):
        sys.stdout.write("\n")
    print("backtest: igual")
    return 0


if __name__ == "__main__":
    sys.exit(main())
