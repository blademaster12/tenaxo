# ---------- (v0.12) tenaxo fix: modernizadores que cambian el CÓDIGO sin cambiar lo que hace
# Como el `go fix` reescrito de Go 1.26 (https://go.dev/doc/go1.26), que "sugiere arreglos seguros" con los
# "modernizers" del framework de análisis: "These fixers should not change the behavior of your program".
# Aquí los modernizadores son SINTÁCTICOS: seasthetic sobre las piezas (tokens) del programa, sin tipos ni
# inferencia, así que se puede PROBAR que el arreglo da el mismo resultado que el original.
#
# Cada modernizador es una regla (código, mensaje, función que propone el arreglo). La regla recibe las piezas
# y devuelve (texto nuevo, desde, hasta) — un tramo del fuente que se sustituye por otro — o None si no aplica.
# Los tramos NO se solapan: el que se aplica primero (el más a la izquierda) se aplica y el resto se recalcula
# sobre el fuente ya cambiado, de modo que el resultado es el mismo que si se aplicaran todos a la vez.
#
# El fuente se lee entero y se escribe entero (nunca a trozos): así no hay riesgo de dejar el archivo a medias.

# Códigos de los modernizadores (M0xx). El número no significa nada más que eso: la lista crece.
FIX_CODES = {
    "M001": "not (a == b) se escribe a != b",
    "M002": "not (a != b) se escribe a == b",
    "M003": "not (a < b) se escribe a >= b",
    "M004": "not (a > b) se escribe a <= b",
    "M005": "not (a <= b) se escribe a > b",
    "M006": "not (a >= b) se escribe a < b",
    "M007": "not (X) se escribe not X",
}

# El operador que aparece DENTRO del `not` y el código del modernizador que lo niega.
FIX_NEGATED_OP = {"==": "!=", "!=": "==", "<": ">=", ">": "<=", "<=": ">", ">=": "<"}
# El operador contrario -> el código del modernizador que lo niega (el operador DENTRO del `not`).
FIX_CODE_FOR_OP = {"==": "M001", "!=": "M002", "<": "M003", ">": "M004", "<=": "M005", ">=": "M006"}

# Piezas que pueden ser una comparación: `not` y su paréntesis, la comparación y su paréntesis.
FIX_CMP_OPS = frozenset(FIX_NEGATED_OP)


def fix_offsets(src):
    """ beginnings de cada línea: para pasar de (línea, columna) a un índice del texto.
    La columna del lexer es un índice de CARACTERES dentro de la línea (el fuente está decodificado)."""
    offs = [0]
    for line in src.split("\n"):
        offs.append(offs[-1] + len(line) + 1)
    return offs


def fix_tok_pos(offs, tok):
    """(inicio, fin) del texto de una pieza dentro del fuente."""
    i = offs[tok.line - 1] + tok.col - 1
    return i, i + len(tok.val)


def fix_match_paren(toks, i):
    """Índice de la pieza que cierra el paréntesis que abre toks[i] (o None si no está)."""
    depth = 0
    for j in range(i, len(toks)):
        k = toks[j].kind
        if k == "op" and toks[j].val == "(":
            depth += 1
        elif k == "op" and toks[j].val == ")":
            depth -= 1
            if depth == 0:
                return j
    return None


def fix_operand_text(src, offs, toks, i, j):
    """Texto de las piezas toks[i:j] tal como estaban en el fuente, sin los paréntesis de más.
    None si el tramo no es apto (contiene algo raro)."""
    if j <= i:
        return None
    # un paréntesis que envuelve todo: se quita (el operador contrario no necesita paréntesis)
    if toks[i].kind == "op" and toks[i].val == "(" and fix_match_paren(toks, i) == j - 1:
        return fix_operand_text(src, offs, toks, i + 1, j - 1)
    # los paréntesis de más dentro: no se tocan (el texto se copia tal cual)
    a = fix_tok_pos(offs, toks[i])[0]
    b = fix_tok_pos(offs, toks[j - 1])[1]
    return src[a:b]


def fix_is_prefix_unary(toks, i):
    """¿La pieza toks[i] es un operador UNARIO (prefijo) que se aplica a la expresión que viene detrás?
    `not` siempre es unario. El `-` solo lo es si NO está en posición infija: `-` es infijo cuando la pieza
    anterior termina una expresión (un nombre, un literal, un `)` o un `]`), y unario cuando no (o cuando no
    hay pieza anterior). Sin esto, `a - not (b == c)` (el `-` es infijo) se confundiría con `-not (b == c)`
    (el `-` es unario) y el modernizador se saltaría un arreglo que SÍ es válido."""
    if i < 0 or i >= len(toks):
        return False
    t = toks[i]
    if t.kind == "kw" and t.val == "not":
        return True
    if not (t.kind == "op" and t.val == "-"):
        return False
    if i == 0:
        return True
    p = toks[i - 1]
    # la pieza anterior termina una expresión: el `-` es infijo (un menos binario)
    if p.kind in ("name", "int", "dec", "str"):
        return False
    if p.kind == "kw" and p.val in ("true", "false", "not"):
        return False
    if p.kind == "op" and p.val in (")", "]"):
        return False
    return True


# (v0.12) Los operadores que se unen MÁS fuerte que una comparación: `* / %` y `+ -` (y los unarios `not -`).
# En el parser: unary > mul_e(* / %) > add_e(+ -) > cmp_e(== != < <= > >=) > and_e > or_e.
# Si un `not (...)` es el operando derecho de uno de ellos, quitar los paréntesis cambia el agrupamiento:
# `a + not (b == c)` -> `a + b != c` = `(a + b) != c`, que es OTRO programa.
FIX_TIGHT_OPS = frozenset({"*", "/", "%", "+", "-"})


def fix_is_postfix(toks, i, j):
    """¿Las piezas toks[i:j] son UNA expresión postfij (un nombre o un literal y sus accesos: llamadas,
    índices y campos)? Si lo son, `not (X)` se puede escribir `not X`: los postfijos se unen más fuerte que
    el `not`, así que el agrupamiento es el mismo. Si hay un operador de rango dentro, NO: `not (a + b)` sería
    `(not a) + b`, que no es lo mismo.
    Grammar: `primario postfij*`, con `postfij` = `(` args `)` | `[` expr `]` | `.` nombre. Los operadores
    que aparecen DENTRO de los argumentos de una llamada o de un índice no cambian el agrupamiento."""
    if j <= i:
        return False
    # el principio: un nombre o un literal (un `(` abre una expresión entre paréntesis: vale como principio)
    t = toks[i]
    if not (t.kind in ("name", "int", "dec", "str") or (t.kind == "kw" and t.val in ("true", "false"))
            or (t.kind == "op" and t.val == "(")):
        return False
    p = i
    # el primario: un `(` abre un grupo que se salta entero (con su paréntesis de cierre)
    if toks[p].kind == "op" and toks[p].val == "(":
        c = fix_match_paren(toks, p)
        if c is None:
            return False
        p = c + 1
    else:
        p += 1
    # los postfijos: `(...`, `[...]`, `.nombre`
    while p < j:
        x = toks[p]
        if x.kind == "op" and x.val == "(":
            c = fix_match_paren(toks, p)
            if c is None:
                return False
            p = c + 1
        elif x.kind == "op" and x.val == "[":
            c = fix_match_bracket(toks, p)
            if c is None:
                return False
            p = c + 1
        elif x.kind == "op" and x.val == ".":
            if p + 1 >= j or toks[p + 1].kind != "name":
                return False
            p += 2
        else:
            return False        # un operador (o algo raro): no es una expresión postfij
    return p == j


def fix_match_bracket(toks, i):
    """Índice de la-piece que cierra el `[` de la pieza i (None si no cierra)."""
    depth = 0
    for k in range(i, len(toks)):
        t = toks[k]
        if t.kind == "op":
            if t.val == "[":
                depth += 1
            elif t.val == "]":
                depth -= 1
                if depth == 0:
                    return k
    return None


def fix_modernizers(src, toks):
    """Modernizadores sobre el fuente: lista de dicts {code, line, col, message, old, new}.
    Solo se devuelven los hallazgos del PRIMER modernizador que aplica en cada punto (los tramos no se solapan)."""
    offs = fix_offsets(src)
    out = []
    i = 0
    n = len(toks)
    while i < n:
        t = toks[i]
        # `not ( ... )`: el `not` es una palabra clave y detrás va un paréntesis
        if not (t.kind == "kw" and t.val == "not" and i + 1 < n
                and toks[i + 1].kind == "op" and toks[i + 1].val == "("):
            i += 1
            continue
        close = fix_match_paren(toks, i + 1)
        if close is None:
            i += 1
            continue
        inner = toks[i + 2:close]
        # Si hay un `and`/`or` dentro, el `not` no se puede pasar al operador (cambiaría el agrupamiento).
        if not inner or any(x.kind == "kw" and x.val in ("and", "or") for x in inner):
            i = close + 1
            continue
        ops = [x for x in inner if x.kind == "op" and x.val in FIX_CMP_OPS]
        # (v0.12) el arreglo cambia el agrupamiento: `not (a == b)` es UNA comparación, pero `a != b` al lado de
        # otra comparación se ENCADENA (`a == not (b == c)` -> `a == b != c` = K007, y el programa ya no compila).
        # Por eso el modernizador no toca un `not (...)` que tenga una comparación al lado (delante o detrás):
        # ahí el agrupamiento depende del `not` y cambiarlo cambiaría el programa.
        antes = toks[i - 1] if i > 0 else None
        despues = toks[close + 1] if close + 1 < n else None
        pegado = ((antes is not None and antes.kind == "op" and antes.val in FIX_CMP_OPS) or
                  (despues is not None and despues.kind == "op" and despues.val in FIX_CMP_OPS))
        # (v0.12) otro caso de agrupamiento: si el `not` está PRECEDIDO de un operador unario (`not` o `-`),
        # quitar los paréntesis haría que ese unario se aplicara solo al PRIMER operando:
        # `not not (a == b)` -> `not a != b` = `(not a) != b`, que es OTRO programa (con operandos Int, ni
        # siquiera compila: el `not` pide Bool). Por eso aquí el modernizador no toca nada.
        # Ojo: el M007 (`not (X)` -> `not X`, con X postfij) SÍ vale con un `not` delante, porque los postfijos
        # se unen MÁS fuerte que el `not`: `not not (f(1))` -> `not not f(1)` es el mismo programa.
        unario_delante = fix_is_prefix_unary(toks, i - 1) if i > 0 else False
        # (v0.12) y lo mismo si el `not (...)` es el operando DERECHO de un operador que se une más fuerte
        # que una comparación (`+ - * / %`): `a + not (b == c)` -> `a + b != c` = `(a + b) != c`, otro programa.
        # (Los `and`/`or` y las comparaciones ya quedan fuera por el `pegado` de arriba.)
        # Este `not (...)` sigue siendo el operando DERECHO del `+` (que se une más fuerte que una
        # comparación), así que quitar los paréntesis mete al `!=` por debajo del `+`: otro programa.
        pegado_tight = (antes is not None and antes.kind == "op" and antes.val in FIX_TIGHT_OPS
                        and not unario_delante)
        if len(ops) == 1:
            op = ops[0]
            k = inner.index(op)
            if k > 0 and k < len(inner) - 1 and not pegado and not unario_delante and not pegado_tight:
                left = fix_operand_text(src, offs, inner, 0, k)
                right = fix_operand_text(src, offs, inner, k + 1, len(inner))
                if left is not None and right is not None:
                    nuevo_op = FIX_NEGATED_OP[op.val]
                    code = FIX_CODE_FOR_OP[op.val]
                    # el texto nuevo: el operador contrario, con los mismos operandos
                    new = f"{left} {nuevo_op} {right}"
                    old = src[fix_tok_pos(offs, t)[0]:fix_tok_pos(offs, toks[close])[1]]
                    out.append({"code": code, "line": t.line, "col": t.col, "message": tr(FIX_CODES[code]),
                                "old": old, "new": new})
                    i = close + 1
                    continue
        elif not ops and not pegado and fix_is_postfix(toks, i + 2, close):
            # M007: `not (X)` -> `not X`, cuando X es una expresión postfij (los paréntesis sobran:
            # los postfijos se unen más fuerte que el `not`, así que el agrupamiento es el mismo).
            inside = src[fix_tok_pos(offs, inner[0])[0]:fix_tok_pos(offs, inner[-1])[1]]
            old = src[fix_tok_pos(offs, t)[0]:fix_tok_pos(offs, toks[close])[1]]
            out.append({"code": "M007", "line": t.line, "col": t.col, "message": tr(FIX_CODES["M007"]),
                        "old": old, "new": f"not {inside}"})
            i = close + 1
            continue
        i = close + 1
    return out


def fix_apply(src, fixes):
    """Fuente con los arreglos aplicados. Los tramos van de derecha a izquierda para que los índices
    de los que quedan no cambien."""
    lines = src.split("\n")
    offs = fix_offsets(src)
    plan = []
    for f in fixes:
        a = offs[f["line"] - 1] + f["col"] - 1
        b = a + len(f["old"])
        if src[a:b] != f["old"]:
            raise ValueError("el tramo a arreglar ya no es el que se vio")
        plan.append((a, b, f["new"]))
    plan.sort()
    for x, y in zip(plan, plan[1:]):
        if y[0] < x[1]:
            raise ValueError("los arreglos se solapan")
    res = src
    for a, b, new in reversed(plan):
        res = res[:a] + new + res[b:]
    return res


def fix_findings(src):
    """(hallazgos, error) para un fuente: los modernizadores sobre el fuente, o el error de sintaxis."""
    comments = []
    toks = lex(src, 0, comments)
    return fix_modernizers(src, toks), None


def run_fix(path, flags, flag_list, allows, prog_args):
    """tenaxo fix ARCHIVO [--check] [--write] [--json]: MODERNIZA el código sin cambiar lo que hace.
    Sin opciones escribe los hallazgos en stdout; --check sale con 1 si hay alguno (no escribe nada);
    --write aplica los arreglos de forma atómica. Un archivo con errores de sintaxis da su K0## y no se toca nada."""
    as_json = "--json" in flags
    check_only, write = "--check" in flags, "--write" in flags
    if allows or prog_args is not None:
        print("tenaxo: --allow y los argumentos no tienen efecto con `fix`", file=sys.stderr)
        return 2
    if check_only and write:
        print("tenaxo: --check y --write no se combinan (--check no escribe nada)", file=sys.stderr)
        return 2
    dfd = None
    try:
        dfd = open_dir(path)
        return _run_fix(dfd, path, as_json, check_only, write)
    except OSError as e:
        unreadable(path, e.strerror or "error", as_json)
        return 1
    finally:
        if dfd is not None:
            os.close(dfd)


def _run_fix(dfd, path, as_json, check_only, write):
    import stat
    base = os.path.basename(path)
    try:
        got = open_regular(dfd, base, nofollow=write)
        if isinstance(got, str):
            print(f"tenaxo: no se puede arreglar {safe_path(path)}: {got}", file=sys.stderr)
            return 2
        src, st = got
        text = src.decode("utf-8")
    except TenaxoError as e:
        report(e, path, as_json)
        return 1
    except UnicodeDecodeError as e:
        report(TenaxoError("K000", f"el archivo no es UTF-8 válido (byte {e.start})", 1, 1), path, as_json)
        return 1
    except OSError as e:
        unreadable(path, e.strerror or "error", as_json)
        return 1
    except StdoutError:
        raise
    except Exception as e:  # nunca mostrar trazas internas
        report_k900(e, path, as_json)
        return 3
    # el archivo tiene que COMPILAR: si no, no hay nada que modernizar (el error es suyo, no del analizador)
    try:
        toks = lex(text, 0, [])
        table = skeleton_table(toks, 0)
        Parser(toks, None, table).program()      # el mismo parser del compilador: si el archivo no compila, su error es el suyo
        fixes = fix_modernizers(text, toks)
    except TenaxoError as e:
        report(e, path, as_json)
        return 1
    except (MemoryError, RecursionError):
        report(TenaxoError("K025", "el programa es demasiado complejo para analizarlo dentro de los límites", 1, 1), path, as_json)
        return 1
    except StdoutError:
        raise
    except Exception as e:
        report_k900(e, path, as_json)
        return 3
    if as_json:
        print_json({"ok": True, "file": raw_path(path), "fixes": fixes, "count": len(fixes)})
    else:
        for f in fixes:
            print(f"{safe_path(path)}:{f['line']}:{f['col']}: {f['code']}: {f['message']}")
            print(f"    {f['old']}")
            print(f"  -> {f['new']}")
    if check_only:
        return 1 if fixes else 0
    if not write or not fixes:
        return 0
    new = fix_apply(text, fixes)
    data = new.encode("utf-8")
    if not (st.st_mode & 0o222) or not os.access(base, os.W_OK, dir_fd=dfd, effective_ids=True):
        print(f"tenaxo: no se reescribe {safe_path(path)}: es de solo lectura (modo {stat.S_IMODE(st.st_mode):04o}); "
              "dale permiso de escritura (chmod u+w) o usa tenaxo fix sin --write", file=sys.stderr)
        return 2
    d = os.path.dirname(path) or "."
    if not os.access(".", os.W_OK | os.X_OK, dir_fd=dfd, effective_ids=True):
        print(f"tenaxo: no se reescribe {safe_path(path)}: no hay permiso de escritura en la carpeta {safe_path(d)} "
              "(--write crea un temporal ahí y lo renombra); dale permiso de escritura (chmod u+w) o usa tenaxo fix sin --write",
              file=sys.stderr)
        return 2
    try:
        atomic_write(dfd, base, data, st)
    except OSError as e:
        print(f"tenaxo: no se puede reescribir {safe_path(path)}: {e.strerror or 'error'}", file=sys.stderr)
        return 2
    return 0
