
# ---------- (v0.11) tenaxo explain KNNN: qué significa un código de error, un ejemplo que falla, el mismo arreglado y cómo arreglarlo
# Los textos viven en src/explain.json (legible); tools/bundle.py los mete compactos en _EXPLAIN_DATA. Cada código:
#   {"es": {"title", "meaning", "fix", "bad"?, "good"?}, "en": {...}, "bad": programa, "good": programa, "check": bool}
#   (los "bad"/"good" de "es" son los mismos programas con los comentarios en español; si faltan, se usan los generales)
# "check": true = `tenaxo check` sobre "bad" da ese código y sobre "good" da ok (lo comprueba tests/run_tests.py v11_explain).

_EXPLAIN_DATA = r"""@EXPLAIN_JSON@"""
_EXPLAIN = None


def explain_table():
    global _EXPLAIN
    if _EXPLAIN is None:
        _EXPLAIN = json.loads(_EXPLAIN_DATA) if not _EXPLAIN_DATA.startswith("@") else {}
    return _EXPLAIN


def _explain_near(code, table):
    """Códigos parecidos a uno que no existe: mismo número con otra letra/ceros (k20, K20, 020) o una sola cifra distinta."""
    digits = re.sub(r"\D", "", code)
    if re.fullmatch(r"[Kk]?\d{1,3}", code):
        exact = "K" + digits.zfill(3)
        if exact in table:
            return [exact]
    out = []
    if len(digits) == 3:
        for c in sorted(table):
            if sum(a != b for a, b in zip(c[1:], digits)) == 1:
                out.append(c)
    return out[:5]


def run_explain(args, flag_list):
    as_json = "--json" in flag_list
    bad_flags = [f for f in flag_list if f != "--json"]
    if bad_flags or len(args) != 1 or flag_list.count("--json") > 1:
        what = safe_path(bad_flags[0][:60]) if bad_flags else ""
        msg = (f"tenaxo: opción desconocida '{what}' (explain solo admite --json y --lang)" if bad_flags
               else "tenaxo: uso: tenaxo explain KNNN [--json]")
        print(tr(msg), file=sys.stderr)
        return 2
    code = args[0].strip()
    table = explain_table()
    e = table.get(code.upper()) if re.fullmatch(r"[Kk]\d{3}", code) else None
    if e is None:
        near = _explain_near(code, table)
        if near:
            msg = f"tenaxo: no hay ningún código '{safe_path(code[:20])}'; ¿querías decir {', '.join(near)}?"
        else:
            msg = f"tenaxo: no hay ningún código '{safe_path(code[:20])}' (los códigos son K seguida de tres cifras, p. ej. K020)"
        if as_json:
            print_json({"ok": False, "code": None, "message": tr(msg), "suggestions": near})
        print(tr(msg), file=sys.stderr)
        return 2
    code = code.upper()
    t = e["en"] if lang() == "en" else e["es"]
    # (árbitro v11-C1 r3 R3-1) los ejemplos pueden tener su versión en español (mismo código, comentarios traducidos)
    bad, good = t.get("bad") or e["bad"], t.get("good") or e["good"]
    if as_json:
        print_json({"ok": True, "code": code, "title": t["title"], "meaning": t["meaning"], "bad": bad, "good": good,
                    "fix": t["fix"], "check": e.get("check", True)})
        return 0
    es = lang() != "en"
    ind = lambda s: "\n".join(("    " + ln) if ln else "" for ln in s.rstrip("\n").split("\n"))
    print(f"{code}: {t['title']}\n")
    print(t["meaning"] + "\n")
    print(("Mal:" if es else "Wrong:") + "\n" + ind(bad) + "\n")
    print(("Bien:" if es else "Right:") + "\n" + ind(good) + "\n")
    print(("Arreglo: " if es else "Fix: ") + t["fix"])
    return 0
