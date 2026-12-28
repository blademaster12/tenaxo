#!/usr/bin/env python3
"""Benchmark de Tenaxo: velocidad del compilador y de los binarios.

    python3 tools/bench/bench.py [--tenaxo RUTA] [--reps N] [--out f.json]
    python3 tools/bench/bench.py --compare base.json nuevo.json [--tol 0.05]

Mide, con la mediana de N repeticiones:
  front:<archivo>  tiempo de `tenaxo.py c` (lexer, parser, checker, generador de C)
  build:<archivo>  tiempo de `tenaxo.py build` sin caché (incluye gcc -O2)
  run:<archivo>    tiempo de ejecución del binario
--compare falla (código 1) si algo es más lento que la base en más de --tol (5 % por defecto).
"""
import json, os, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def timed(cmd, env=None):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
    dt = time.perf_counter() - t0
    if p.returncode != 0:
        sys.exit(f"bench: falló {' '.join(cmd)}: {p.stderr.decode()[:300]}")
    return dt


def med(cmd, reps, env=None):
    return statistics.median(timed(cmd, env) for _ in range(reps))


def main():
    args = sys.argv[1:]
    if args[:1] == ["--compare"]:
        base, new = (json.load(open(f)) for f in args[1:3])
        tol = float(args[args.index("--tol") + 1]) if "--tol" in args else 0.05
        bad = 0
        for k in sorted(base):
            if k not in new:
                continue
            r = new[k] / base[k] if base[k] > 0 else 1.0
            flag = "LENTO" if r > 1 + tol else "ok"
            if flag != "ok":
                bad += 1
            print(f"{flag:5} {k:42} {base[k]*1000:9.1f} ms -> {new[k]*1000:9.1f} ms  ({(r-1)*100:+.1f} %)")
        print("RESULTADO:", "más lento" if bad else "sin regresiones")
        return 1 if bad else 0
    tenaxo = os.path.join(ROOT, "tenaxo.py")
    reps, out = 5, None
    if "--tenaxo" in args:
        tenaxo = args[args.index("--tenaxo") + 1]
    if "--reps" in args:
        reps = int(args[args.index("--reps") + 1])
    if "--out" in args:
        out = args[args.index("--out") + 1]
    env = dict(os.environ, TENAXO_NO_CACHE="1")
    py = sys.executable
    res = {}
    progs = sorted(f for f in os.listdir(HERE) if f.endswith(".tnax"))
    fronts = [os.path.join(HERE, f) for f in progs]
    fronts += [os.path.join(ROOT, "tests/rendimiento", f) for f in sorted(os.listdir(os.path.join(ROOT, "tests/rendimiento"))) if f.endswith(".tnax")][:4]
    fronts += [os.path.join(ROOT, "ejemplos", f) for f in ("funcional.tnax", "palabras.tnax", "texto.tnax")]
    for f in fronts:
        res["front:" + os.path.relpath(f, ROOT)] = med([py, tenaxo, "c", f], reps, env)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as td:
        for f in progs:
            src, binp = os.path.join(HERE, f), os.path.join(td, f[:-5])
            res["build:" + f] = med([py, tenaxo, "build", src, "-o", binp], max(1, reps // 2), env)
            res["run:" + f] = med([binp], reps)
    txt = json.dumps(res, indent=1, sort_keys=True)
    if out:
        open(out, "w").write(txt + "\n")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
