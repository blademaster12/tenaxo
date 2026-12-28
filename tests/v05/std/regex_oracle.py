#!/usr/bin/env python3
"""std/regex.tnax against Python's re (bytes patterns): is_match, full_match, find_re, find_all_re, replace_all_re, split_re
on random patterns of the supported subset and random texts over a small alphabet; plus compile errors and a timing test."""
import os, random, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
TENAXO = os.path.join(ROOT, "tenaxo.py")
WORK = os.path.join(os.environ.get("TENAXO_ORACLE_TMP", "/tmp"), "tenaxo-regex-oracle-%d" % os.getpid())
rnd = random.Random(20261228)
LIT = ["a", "b", "0", "1", " ", "\\.", "\\n"]
CLS_ITEMS = ["a", "b", "0-1", "a-b", "\\d", "\\s", " ", ".", "\\w", "\\n"]


def atom(d):
    k = rnd.randrange(6 if d < 3 else 4)
    if k == 0:
        return rnd.choice(LIT)
    if k == 1:
        return "."
    if k == 2:
        return "[" + rnd.choice(["", "^"]) + "".join(rnd.choice(CLS_ITEMS) for _ in range(rnd.randint(1, 3))) + "]"
    if k == 3:
        return rnd.choice(["\\d", "\\w", "\\s", "\\D", "\\W", "\\S"])
    return "(" + rnd.choice(["", "?:"]) + alt(d + 1) + ")"


def quant():
    return rnd.choice(["*", "+", "?", "{2}", "{1,}", "{0,2}", "{1,3}"])


def piece(d):
    a = atom(d)
    if rnd.random() < 0.4:
        a += quant()
    return a


def cat(d):
    n = rnd.randint(0 if d else 1, 3)
    s = "".join(piece(d) for _ in range(n))
    if rnd.random() < 0.08:
        s = "^" + s
    if rnd.random() < 0.08:
        s = s + "$"
    return s


def alt(d):
    return "|".join(cat(d) for _ in range(rnd.choice([1, 1, 1, 2, 3])))


def text():
    return "".join(rnd.choice("ab01 \n.") for _ in range(rnd.randint(0, 12)))


def tlit(s):
    out = []
    for ch in s:
        out.append({"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t"}.get(ch, ch))
    return '"' + "".join(out) + '"'


def ptext(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def plist(xs):
    return "[" + ", ".join(xs) + "]"


UNSUPPORTED = {"a+?", "(?=a)", "a{1001}"}     # válidos en Python, rechazados a propósito (perezosos, lookahead, >1000)


def expect(p, t):
    if p in UNSUPPORTED:
        return "ERR"
    try:
        r = re.compile(p.encode())
    except re.error:
        return "ERR"
    b = t.encode()
    m = r.search(b)
    sp = "None" if m is None else "Some([%d, %d])" % m.span()
    spans = plist("[%d, %d]" % x.span() for x in r.finditer(b))
    sub = r.sub(lambda _m: b"-", b).decode()
    # re.split añade los grupos de captura a la lista; split_re no tiene grupos: trozos entre las coincidencias
    pieces, prev = [], 0
    for x in r.finditer(b):
        pieces.append(b[prev:x.start()])
        prev = x.end()
    pieces.append(b[prev:])
    if not r.groups:
        assert pieces == r.split(b)
    split = plist(ptext(x.decode()) for x in pieces)
    return " ".join(["true" if m else "false", "true" if r.fullmatch(b) else "false", sp, spans, plist([ptext(sub)]), split])


def program(cases):
    lines = ['import "lib/regex.tnax"', "", "fn one(p: Text, t: Text) {", "    match regex.compile(p) {", "        Ok(r) => {",
             '            print(regex.is_match(r, t), regex.full_match(r, t), regex.find_re(r, t), regex.find_all_re(r, t), [regex.replace_all_re(r, t, "-")], regex.split_re(r, t))',
             "        }", "        Err(_) => {", '            print("ERR")', "        }", "    }", "}", "", "fn main() {"]
    for p, t in cases:
        lines.append(f"    one({tlit(p)}, {tlit(t)})")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main():
    cases = []
    for _ in range(400):
        p = alt(0)
        cases.append((p, text()))
    for p in ["(", ")", "[a", "a**", "*a", "a{3,2}", "\\q", "a+?", "(?=a)", "[b-a]", "a{1001}"]:
        cases.append((p, "ab"))
    for p, t in [("a*", "aaa"), ("a|ab", "ab"), ("(a|ab)(c|bcd)", "abcd"), (".*", "abc\ndef"), ("x*", "axb"), ("a*|b", "b"),
                 ("$", "a\n"), ("a$", "a\n"), ("^", ""), ("", ""), ("(a*)*", "aab"), ("(a|b)*b", "abab")]:
        cases.append((p, t))
    os.makedirs(os.path.join(WORK, "lib"), exist_ok=True)
    shutil.copy(os.path.join(ROOT, "std", "regex.tnax"), os.path.join(WORK, "lib", "regex.tnax"))
    bad, done = 0, 0
    try:
        for k in range(0, len(cases), 60):
            chunk = cases[k:k + 60]
            src = os.path.join(WORK, "prog.tnax")
            with open(src, "w") as fh:
                fh.write(program(chunk))
            r = subprocess.run([sys.executable, TENAXO, "run", src], capture_output=True, timeout=900,
                               env=dict(os.environ, TENAXO_LANG="en"))
            got = r.stdout.decode().split("\n")
            if r.returncode != 0:
                print("FAIL: tenaxo run", r.returncode, r.stderr.decode()[-500:])
                return 1
            for i, (p, t) in enumerate(chunk):
                want = expect(p, t)
                done += 1
                if got[i] != want:
                    bad += 1
                    if bad <= 15:
                        print(f"DIFF pattern={p!r} text={t!r}\n  tenaxo: {got[i]}\n  python: {want}")
        # tiempo lineal: (a*)*b contra 5000 «a»
        with open(os.path.join(WORK, "prog.tnax"), "w") as fh:
            fh.write('import "lib/regex.tnax"\n\nfn main() {\n    match regex.compile("(a*)*b") {\n        Ok(r) => {\n'
                     '            print(regex.is_match(r, repeat("a", 5000)))\n        }\n        Err(e) => {\n            print(e)\n        }\n    }\n}\n')
        subprocess.run([sys.executable, TENAXO, "build", os.path.join(WORK, "prog.tnax"), "-o", os.path.join(WORK, "p")], check=True,
                       capture_output=True)
        t0 = time.time()
        r = subprocess.run([os.path.join(WORK, "p")], capture_output=True, timeout=60)
        dt = time.time() - t0
        done += 1
        if r.stdout != b"false\n" or dt > 5:
            bad += 1
            print(f"DIFF timing: {r.stdout!r} in {dt:.2f} s")
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"regex oracle: {done} casos, {bad} diferencias")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
