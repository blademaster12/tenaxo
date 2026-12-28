#!/usr/bin/env python3
"""Tenaxo vs C (gcc -O2), Node.js and Python on the same programs (tools/bench/*.tnax and their twins here).

    python3 tools/bench/compare/compare.py [--reps N] [--out RESULTS.md]

Same algorithm and the same output in every language. Tenaxo checks every Int operation for overflow, every index and
every division; C here does not. Missing languages are skipped. Times are wall-clock medians of N runs (default 3).
"""
import os, shutil, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(BENCH))
PROGS = ["fib", "bucles", "listas", "mapas", "texto"]


def t(cmd, reps):
    xs, out = [], None
    for _ in range(reps):
        s = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True, timeout=900)
        xs.append(time.perf_counter() - s)
        if r.returncode != 0:
            return None, r.stderr.decode()[:200]
        out = r.stdout.decode().split()
    return statistics.median(xs), out


def main(argv):
    reps = int(argv[argv.index("--reps") + 1]) if "--reps" in argv else 3
    outf = argv[argv.index("--out") + 1] if "--out" in argv else None
    tmp = tempfile.mkdtemp(prefix="tenaxo-cmp-")
    node, py = shutil.which("node"), sys.executable
    rows = []
    for p in PROGS:
        row = {"program": p}
        exe = os.path.join(tmp, p)
        subprocess.run([py, os.path.join(ROOT, "tenaxo.py"), "build", os.path.join(BENCH, p + ".tnax"), "-o", exe], check=True,
                       capture_output=True)
        row["Tenaxo"], ref = t([exe], reps)
        c = os.path.join(HERE, p + ".c")
        if os.path.exists(c) and shutil.which("gcc"):
            subprocess.run(["gcc", "-O2", "-o", exe + "_c", c], check=True)
            row["C"], o = t([exe + "_c"], reps)
            row["C_ok"] = o == ref
        js = os.path.join(HERE, p + ".js")
        if node and os.path.exists(js):
            row["Node"], o = t([node, js], reps)
            row["Node_ok"] = o == ref
        pyf = os.path.join(HERE, p + ".py")
        if os.path.exists(pyf):
            row["Python"], o = t([py, pyf], 1)
            row["Python_ok"] = o == ref
        rows.append(row)
        print(p, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    langs = ["Tenaxo", "C", "Node", "Python"]
    md = ["| program | " + " | ".join(langs) + " |", "|---|" + "---:|" * len(langs)]
    for r in rows:
        cells = []
        for l in langs:
            v = r.get(l)
            if v is None:
                cells.append("—")
            else:
                mark = "" if r.get(l + "_ok", True) else " (different output)"
                cells.append(f"{v * 1000:.0f} ms{mark}")
        md.append(f"| {r['program']} | " + " | ".join(cells) + " |")
    text = "\n".join(md) + "\n"
    print(text)
    if outf:
        open(outf, "w").write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
