#!/usr/bin/env python3
"""Checks that every runnable block of docs/TUTORIAL.md really runs.

The tutorial marks the blocks that can be executed with a first line `// run`.
The line may carry the capabilities the program needs, like
`// run --allow stderr`. Each of those blocks is compiled and run with the
Tenaxo compiler, and its output is compared with the ```text block that comes
right after it.

    python3 tests/v05/tutorial_check.py

Prints `tutorial: N ejemplos, 0 diferencias` and exits 0 when everything
matches; prints the differences and exits 1 otherwise.
"""
import os
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TUTORIAL = os.path.join(ROOT, "docs", "TUTORIAL.md")
COMPILER = os.path.join(ROOT, "tenaxo.py")

# ```tenaxo ... ``` and the ```text ... ``` that follows it.
BLOCK_RE = re.compile(r"^```tenaxo[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
TEXT_RE = re.compile(r"^```text[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
RUN_RE = re.compile(r"^// run(?:[ \t]+(.*))?$", re.M)


def blocks(md):
    """Yields (code, expected, flags) for each ```tenaxo block with its twin."""
    out = []
    pos = 0
    while True:
        m = BLOCK_RE.search(md, pos)
        if not m:
            break
        pos = m.end()
        code = m.group(1)
        r = RUN_RE.match(code)
        if not r:
            continue
        t = TEXT_RE.search(md, pos)
        if not t:
            raise SystemExit("tutorial: a `// run` block has no ```text block after it")
        out.append((code, t.group(1), shlex.split(r.group(1) or "")))
    return out


def run(code, flags, tmpdir):
    src = os.path.join(tmpdir, "ejemplo.tnax")
    with open(src, "w", encoding="utf-8") as f:
        f.write(code)
    env = dict(os.environ, TENAXO_LANG="en")
    p = subprocess.run([sys.executable, COMPILER, "run", src] + flags,
                       capture_output=True, text=True, env=env, cwd=ROOT)
    return p.stdout, p.stderr, p.returncode


def main():
    if not os.path.exists(TUTORIAL):
        print("tutorial: docs/TUTORIAL.md not found", file=sys.stderr)
        return 1
    md = open(TUTORIAL, encoding="utf-8").read()
    examples = blocks(md)
    if not examples:
        print("tutorial: no `// run` blocks found", file=sys.stderr)
        return 1

    diffs = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        for i, (code, expected, flags) in enumerate(examples, 1):
            got, err, rc = run(code, flags, tmpdir)
            if got != expected:
                diffs += 1
                print(f"--- difference in example {i} ---", file=sys.stderr)
                print("expected:", repr(expected), file=sys.stderr)
                print("got:     ", repr(got), file=sys.stderr)
                if err.strip():
                    print("stderr:", err.strip()[:500], file=sys.stderr)
    print(f"tutorial: {len(examples)} ejemplos, {diffs} diferencias")
    return 0 if diffs == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
