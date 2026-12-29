#!/usr/bin/env python3
"""Comprueba que el backtester de Tenaxo da los mismos numeros que la referencia.

Ejecuta `ejemplos/backtest/main.tnax` (que no necesita `use io`, asi que no
hace falta ningun `--allow`) y compara su salida linea a linea con la
referencia en Python (`ref.py`, la misma aritmetica Dec de Tenaxo: 12
decimales, truncados).

Ademas comprueba que el CSV del disco (`datos/funding.csv`) y el CSV
incrustado en el modulo (`lib/datos.tnax`) son el mismo dataset: el
generador los escribe con la misma semilla y no tienen por que divergir.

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

sys.path.insert(0, HERE)

import ref  # noqa: E402  (despues de ajustar sys.path)


def ejecuta_programa():
    """Ejecuta main.tnax y devuelve (codigo, salida, error)."""
    cmd = [os.path.join(RAIZ, "tenaxo.py"), "run", PROGRAMA]
    env = dict(os.environ)
    env["TENAXO_LANG"] = env.get("TENAXO_LANG", "es")
    p = subprocess.run(cmd, cwd=RAIZ, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def lineas_programa(salida):
    """La salida del programa, sin la linea final vacia."""
    lineas = salida.split("\n")
    if lineas and lineas[-1] == "":
        lineas.pop()
    return lineas


def esperado():
    """Las lineas que el programa deberia imprimir."""
    filas = ref.lee_csv()
    lineas = []

    lineas.append("datos: %d filas" % len(filas))
    lineas.append("datos: coinciden con el snapshot lib/datos.tnax")
    lineas.append("par_map == map: true")

    lineas.append("")
    lineas.append("top 5 combinaciones (estrategia B)")
    lineas.append("  #  umbral      fee        pnl            max_dd        trades")

    for num, (i, pnl) in enumerate(ref.top5(filas), 1):
        u, f = ref.parametros(i)
        pnl_b, dd, trades = ref.estrategia_b(filas, u, f)
        lineas.append("  %d  %s  %s  %s  %s  %d"
                      % (num, ref.fmt(u, 8), ref.fmt(f, 8), ref.fmt(pnl_b, 10),
                         ref.fmt(dd, 10), trades))

    mejor = ref.top5(filas)[0][0]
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


ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "0": "\0",
    "\\": "\\",
    '"': '"',
}


def comprueba_csv_incrustado():
    """El CSV del disco y el del modulo tienen que ser el mismo dataset.

    El modulo esta generado, asi que se lee su texto de la fuente y se
    comparan las filas con las del CSV del disco.
    """
    modulo = os.path.join(HERE, "lib", "datos.tnax")
    with open(modulo, "r", encoding="utf-8") as fh:
        fuente = fh.read()

    # Las lineas del literal: entrecomilladas, con los escapes de Tenaxo.
    trozos = []
    dentro = False
    actual = []
    i = 0
    while i < len(fuente):
        c = fuente[i]
        if c == '"' and (i == 0 or fuente[i - 1] != "\\"):
            if dentro:
                trozos.append("".join(actual))
                actual = []
                dentro = False
            else:
                dentro = True
            i = i + 1
            continue
        if dentro:
            if c == "\\" and i + 1 < len(fuente):
                actual.append(ESCAPES.get(fuente[i + 1], fuente[i + 1]))
                i = i + 2
                continue
            actual.append(c)
        i = i + 1
    if not trozos:
        return False, "no se ha encontrado ningun literal en lib/datos.tnax"

    incrustado = "".join(trozos)
    with open(ref.CSV_PATH, "r", encoding="utf-8", newline="") as fh:
        disco = fh.read()

    if incrustado != disco:
        return False, ("el CSV incrustado en lib/datos.tnax no es igual al de "
                       "datos/funding.csv")
    return True, ""


def main():
    codigo, salida, error = ejecuta_programa()
    if codigo != 0:
        sys.stderr.write("el programa fallo con codigo %d\n" % codigo)
        if error:
            sys.stderr.write(error)
        return 1

    ok, motivo = comprueba_csv_incrustado()
    if not ok:
        sys.stderr.write(motivo + "\n")
        return 1

    lineas_prog = lineas_programa(salida)
    lineas_ref = esperado()

    if len(lineas_prog) != len(lineas_ref):
        sys.stderr.write("distinto numero de lineas: programa %d, referencia %d\n"
                         % (len(lineas_prog), len(lineas_ref)))
        for i in range(max(len(lineas_prog), len(lineas_ref))):
            a = lineas_prog[i] if i < len(lineas_prog) else "<falta>"
            b = lineas_ref[i] if i < len(lineas_ref) else "<falta>"
            if a != b:
                sys.stderr.write("linea %d:\n  programa:   %s\n  referencia: %s\n"
                                 % (i + 1, a, b))
        return 1

    for i, (a, b) in enumerate(zip(lineas_prog, lineas_ref)):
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
