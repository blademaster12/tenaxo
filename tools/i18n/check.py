#!/usr/bin/env python3
"""Every message in src/ has its English translation in src/i18n_en.json.

    python3 tools/i18n/check.py          # exit 1 and list the Spanish texts without translation

A message is a string passed to TenaxoError/err/report_fault (with its f-string holes as {0}, {1}...) or a string printed
with print(..., file=sys.stderr). Translations live in src/i18n_en.json ("m": compiler messages, "c": C runtime literals): add the missing ones there.
"""
import ast, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SP = re.compile(r"[áéíóúñ¿¡]|\b(de|la|el|en|que|no|se|una|un|los|las|con|por|para|es|del|usa|esperaba|tipo|función|variable|línea|texto|lista)\b")


def tmpl(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.replace("{", "{{").replace("}", "}}") if re.search(r"\{\d+\}", node.value) else node.value
    if isinstance(node, ast.JoinedStr):
        s, i = "", 0
        for v in node.values:
            if isinstance(v, ast.Constant):
                s += v.value.replace("{", "{{").replace("}", "}}")
            else:
                s += "{%d}" % i
                i += 1
        return s
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = tmpl(node.left), tmpl(node.right)
        if a is not None and b is not None:
            n = len(re.findall(r"(?<!\{)\{\d+\}", a))
            return a + re.sub(r"(?<!\{)\{(\d+)\}", lambda m: "{%d}" % (int(m.group(1)) + n), b)
    return None


def messages():
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "src", "*.py"))):
        if f.endswith("75_i18n.py"):
            continue
        tree = ast.parse(open(f, encoding="utf-8").read())
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else ""
            cands = []
            if name == "TenaxoError":
                cands = n.args[1:2] + n.args[4:5] + [k.value for k in n.keywords if k.arg == "hint"]
            elif name in ("err", "report_fault"):
                cands = n.args[1:2] + n.args[3:4] + [k.value for k in n.keywords if k.arg == "hint"]
            elif name == "print" and n.args and any(k.arg == "file" for k in n.keywords):
                a = n.args[0]
                cands = [a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]
            for c in cands:
                if isinstance(c, ast.IfExp):
                    c = [c.body, c.orelse]
                for x in (c if isinstance(c, list) else [c]):
                    t = tmpl(x)
                    if t and SP.search(t):
                        out.setdefault(t, f"{os.path.relpath(f, ROOT)}:{n.lineno}")
    return out


def table():
    return json.load(open(os.path.join(ROOT, "src", "i18n_en.json"), encoding="utf-8"))["m"]


def main():
    tab = table()
    miss = {k: v for k, v in messages().items() if k not in tab}
    for k, where in sorted(miss.items(), key=lambda x: x[1]):
        print(f"{where}: sin traducción: {k!r}")
    print(f"i18n: {len(miss)} mensajes sin traducción")
    return 1 if miss else 0


if __name__ == "__main__":
    sys.exit(main())
