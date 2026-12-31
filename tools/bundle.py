#!/usr/bin/env python3
"""Builds tenaxo.py from the parts in src/ (in name order).

tenaxo.py stays a single file for users: copy it and run it. The parts in src/
are the same code split by stage (lexer, parser, checker and C generator, C
runtime, text library, modules, formatter, driver) so it is easier to read and
review. Edit src/, then run:

    python3 tools/bundle.py          # writes tenaxo.py
    python3 tools/bundle.py --check  # exit 1 if tenaxo.py is out of date (CI)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


MARK = b"# ----8<---- (v0.5) tools/bundle.py:"
BOOT = b"\n\n" + open(os.path.join(ROOT, "src", "boot.py"), "rb").read() + b"\n"


def build():
    """tenaxo.py = la cabecera de 00_head.py (hasta la marca ----8<----) + _boot + el resto del código dentro de un literal
    _TENAXO_SRC = r'''...''' que _boot compila (o toma ya compilado de la caché). Ver _boot en tenaxo.py."""
    d = os.path.join(ROOT, "src")
    names = sorted(n for n in os.listdir(d) if n.endswith(".py") and n[:2].isdigit())
    whole = b"".join(open(os.path.join(d, n), "rb").read() for n in names)
    # (v0.5) las traducciones viven en src/i18n_en.json (legible); en tenaxo.py van compactas dentro de un literal
    tr = json.dumps(json.load(open(os.path.join(d, "i18n_en.json"), encoding="utf-8")), ensure_ascii=False, separators=(",", ":"),
                    sort_keys=True).encode()
    if b'"""' in tr or tr.endswith(b"\\"):
        raise SystemExit("tools/bundle.py: src/i18n_en.json cannot contain three double quotes in a row")
    whole = whole.replace(b"@I18N_EN_JSON@", tr, 1)
    # (v0.11) las explicaciones de `tenaxo explain` viven en src/explain.json; en tenaxo.py van compactas en _EXPLAIN_DATA
    ex = json.dumps(json.load(open(os.path.join(d, "explain.json"), encoding="utf-8")), ensure_ascii=False, separators=(",", ":"),
                    sort_keys=True).encode()
    if b'"""' in ex or ex.endswith(b"\\") or b"'''" in ex:
        raise SystemExit("tools/bundle.py: src/explain.json cannot contain three quotes in a row")
    whole = whole.replace(b"@EXPLAIN_JSON@", ex, 1)
    i = whole.index(MARK)
    i = whole.index(b"\n", i) + 1
    head, rest = whole[:i], whole[i:]
    if b"'''" in rest or rest.endswith(b"\\"):
        raise SystemExit("tools/bundle.py: the code after the mark cannot contain three single quotes in a row")
    pre = head + BOOT + b"_TENAXO_SRC = r'''\n"
    line = pre.count(b"\n") + 1
    return pre + rest + b"'''\n_TENAXO_LINE = " + str(line).encode() + b"\n_boot(globals())\n"


def main(argv):
    out = os.path.join(ROOT, "tenaxo.py")
    data = build()
    if argv[1:] == ["--check"]:
        cur = open(out, "rb").read()
        if cur != data:
            print("tools/bundle.py: tenaxo.py is not the bundle of src/ (run python3 tools/bundle.py)", file=sys.stderr)
            return 1
        print("tenaxo.py == bundle of src/")
        return 0
    if argv[1:]:
        print(__doc__, file=sys.stderr)
        return 2
    tmp = out + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.chmod(tmp, os.stat(out).st_mode & 0o777 if os.path.exists(out) else 0o755)
    os.replace(tmp, out)
    print(f"tenaxo.py written ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
