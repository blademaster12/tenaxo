#!/usr/bin/env python3
"""End-to-end test of the REPL (stdin not a terminal): definitions persist, expressions print once, errors drop the input."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
inp = "let x = 40\nx + 2\nfn doble(n: Int) -> Int {\n    return n * 2\n}\nprint(doble(x))\nlet y = 1 / 0\nprint(\"after\", x)\nzzz\n:undo\nprint(x)\n"
r = subprocess.run([sys.executable, os.path.join(HERE, "tenaxo_repl.py")], input=inp.encode(), capture_output=True, timeout=600,
                   env=dict(os.environ, TENAXO_LANG="en"))
out = r.stdout.decode()
want = ["42", "80", "tenaxo: error at line 8: division by zero", "after 40", "error K020", "40"]
pos, bad = 0, []
for w in want:
    j = out.find(w, pos)
    if j < 0:
        bad.append(w)
    else:
        pos = j + len(w)
if r.returncode != 0 or bad:
    print("REPL FAIL: missing", bad, "\n--- output:\n" + out + "\n--- stderr:\n" + r.stderr.decode())
    sys.exit(1)
print("REPL OK")
