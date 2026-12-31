#!/usr/bin/env python3
"""Every message in src/ has its English translation in src/i18n_en.json.

    python3 tools/i18n/check.py          # exit 1 and list the Spanish texts without translation

A message is a string passed to TenaxoError/err/report_fault/SUError/su_fail/su_usage_error (with its f-string holes as
{0}, {1}...) or a string printed with print(..., file=sys.stderr). The C runtime literals (src/40_c_runtime.py, src/50_textlib.py) are checked too: the ones
that are a Spanish message need a translation in the "c" table of src/i18n_en.json (tr_c swaps the whole literal).
Translations live in src/i18n_en.json ("m": compiler messages, "c": C runtime literals): add the missing ones there.
"""
import ast, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SP = re.compile(r"[áéíóúñ¿¡]|\b(de|la|el|en|que|no|se|una|un|los|las|con|por|para|es|del|usa|esperaba|tipo|función|variable|línea|texto|lista)\b")
C_SOURCES = ("src/40_c_runtime.py", "src/50_textlib.py")
C_OK = set(['No Content', 'Moved Permanently', 'See Other', 'Not Modified', 'Temporary Redirect', 'Permanent Redirect', 'Bad Request', 'Not Found', 'Method Not Allowed', 'Request Timeout', 'Length Required', 'Content Too Large', 'Unsupported Media Type', 'Unprocessable Content', 'Too Many Requests', 'Request Header Fields Too Large', 'Internal Server Error', 'Not Implemented', 'Service Unavailable', 'HTTP Version Not Supported', '500 internal server error: invalid response\\n', '413 content too large\\n', '408 request timeout\\n'])    # (v0.10) frases del protocolo HTTP (van en la respuesta, en inglés en los dos idiomas)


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
            elif name == "SUError":
                # (v0.11) los fallos de self-update: su mensaje se muestra con tr() y tiene que estar traducido
                cands = n.args[0:1]
            elif name in ("su_fail", "su_usage_error"):
                # (v0.11) los mensajes de estado de self-update (también van con tr())
                cands = n.args[0:1]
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


def c_code(path):
    """El C de un archivo del runtime: las cadenas de Python que lo contienen, sin comentarios C."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    chunks = [n.value for n in ast.walk(tree)
              if isinstance(n, ast.Constant) and isinstance(n.value, str)
              and ("static " in n.value or "#include" in n.value or "k_panic" in n.value)]
    text = "\n".join(chunks)
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def c_literals():
    """Los literales C con texto en español del runtime: clave (forma del fuente, con \\n) -> archivo."""
    out = {}
    for rel in C_SOURCES:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"', c_code(path)):
            lit = m.group(1)
            # (v0.7, árbitro r1) no basta con buscar palabras españolas frecuentes: «K092: disco lleno» o «uso: programa» no
            # tienen ninguna. Cuenta todo literal con dos palabras seguidas; los que son texto inglés o técnico van en C_OK
            if not (SP.search(lit) or re.search(r"[A-Za-zñáéíóú]{2,}[ :][A-Za-zñáéíóú]{2,}", lit)) or lit in C_OK:
                continue
            # la tabla "c" guarda el literal tal cual aparece en el fuente (\\n, no un salto de línea)
            out.setdefault(lit.replace("\n", "\\n"), []).append(rel)
    return out


def table():
    return json.load(open(os.path.join(ROOT, "src", "i18n_en.json"), encoding="utf-8"))["m"]


def table_c():
    return json.load(open(os.path.join(ROOT, "src", "i18n_en.json"), encoding="utf-8"))["c"]


def main():
    tab = table()
    miss = {k: v for k, v in messages().items() if k not in tab}
    for k, where in sorted(miss.items(), key=lambda x: x[1]):
        print(f"{where}: sin traducción: {k!r}")
    n_m = len(miss)
    tabc = table_c()
    missc = {k: v for k, v in c_literals().items() if k not in tabc}
    for k, where in sorted(missc.items(), key=lambda x: x[1][0]):
        print(f"{where[0]}: literal C sin traducción: {k!r}")
    n_c = len(missc)
    print(f"i18n: {n_m + n_c} mensajes sin traducción ({n_m} del compilador, {n_c} del runtime en C)")
    return 1 if (n_m or n_c) else 0


if __name__ == "__main__":
    sys.exit(main())
