#!/usr/bin/env python3
# Oráculo diferencial de std/kv.tnax contra una implementación Python del formato.
#
# Qué hace:
#  1. genera Map[Text, Text] aleatorios (claves y valores con letras, cifras, espacios, barras,
#     tabuladores, saltos de línea, CR, Unicode, claves/valores vacíos) y añade casos fijos;
#     además genera textos de entrada válidos e inválidos (cabecera mal, sin tabulador, dos
#     tabuladores, escape desconocido, barra final, clave repetida, líneas vacías al final, …);
#  2. escribe un programa Tenaxo temporal en /root/kilo-work/v05-tmp/kv/ que copia std/kv.tnax a
#     lib/ e imprime, por caso, kv.encode del Map y el resultado de kv.decode (o el texto del Err);
#  3. lo compila con tenaxo.py run y compara cada línea con lo que calcula Python: encode y
#     decode según las reglas del formato, y comprueba que decode(encode(m)) es m;
#  4. termina con código 0 si todo coincide ("kv oracle: N casos, 0 diferencias") y con código 1
#     si hay diferencias.
#
# Uso: python3 tests/v05/std/kv_oracle.py   (desde la raíz del repo)
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STD = os.path.join(REPO, "std", "kv.tnax")
TENAXO = os.path.join(REPO, "tenaxo.py")
TMPROOT = "/root/kilo-work/v05-tmp/kv"

SEED = 20261230
N_CASES = 320
# casos por programa: el C generado no crece y el gcc no tarda.
POR_PROGRAMA = 25

BS = chr(92)
CAB = "#tenaxo-kv 1\n"          # formato viejo (sin sello): los archivos ya guardados
CAB_PREFIJO = "tenaxo-kv "      # formato nuevo (con sello): "tenaxo-kv 2 <suma>"
CAB2 = "tenaxo-kv 2 "           # la cabecera nueva, sin la suma todavia

M64 = (1 << 64) - 1
FNV_OFF = 0xcbf29ce484222325
FNV_PRIME = 0x100000001b3


def fnv1a64(b):
    """El FNV-1a de 64 bits de los bytes b: el mismo que calcula std/kv.tnax."""
    h = FNV_OFF
    for x in b:
        h ^= x
        h = (h * FNV_PRIME) & M64
    return h


def cab_con_sello(cuerpo):
    """La cabecera nueva con la suma del cuerpo (que va detrás de la cabecera)."""
    return CAB2 + "%016x" % fnv1a64(cuerpo.encode("utf-8")) + "\n"

# piezas con las que se forman claves y valores aleatorios
PIEZAS = ["a", "bb", " ", "\\", "\t", "\n", "\r", "ñ", "€", "𝄞", "x", "0", "=", "#", "-", ""]
# piezas para los textos de entrada del decode (incluye secuencias de escape ya escritas)
ENT_PIEZAS = ["a", "b", "\\", "\\t", "\\n", "\\r", "\\\\", "\\x", "\\q", "\\0", "\t", "\n", " ",
              "ñ", "€", "|", "k", "v", "0"]


def lit(s):
    """Escapa una cadena de Python a un literal de Tenaxo (una sola línea)."""
    out = []
    for ch in s:
        if ch == BS:
            out.append(BS + BS)
        elif ch == '"':
            out.append(BS + '"')
        elif ch == "\n":
            out.append(BS + "n")
        elif ch == "\t":
            out.append(BS + "t")
        elif ch == "\r":
            out.append(BS + "r")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def esc_py(s):
    """El texto de Python que corresponde al esc de Tenaxo (una línea por campo, '|' y separadores)."""
    return (s.replace(BS, BS + BS).replace("\n", BS + "n").replace("\r", BS + "r")
             .replace("|", BS + "p").replace("\t", BS + "t"))


def rand_txt(rng, piezas=PIEZAS, n_max=5):
    n = rng.randint(0, n_max)
    return "".join(rng.choice(piezas) for _ in range(n))


def rand_map(rng):
    """Un Map[Text, Text] aleatorio (las claves repetidas se quedan con el último valor)."""
    n = rng.randint(0, 4)
    m = {}
    for _ in range(n):
        m[rand_txt(rng)] = rand_txt(rng)
    return m


def rand_ent(rng):
    """Un texto de entrada para decode: a veces bien, a veces roto por completo."""
    modo = rng.random()
    if modo < 0.45:
        return rand_texto_valido(rng)
    # texto mutado: cabecera sí/no y líneas construidas a trozos
    partes = []
    if rng.random() < 0.85:
        partes.append(CAB)
    for _ in range(rng.randint(1, 4)):
        partes.append(rand_txt(rng, ENT_PIEZAS, 8) + rng.choice(["\t", "\t", " ", ""]) +
                      rand_txt(rng, ENT_PIEZAS, 8) + rng.choice(["\n", "\n", "\n", ""]))
    if rng.random() < 0.2:
        partes.append(rng.choice(["\n", "\n\n", "\n\n\n"]))
    return "".join(partes)


def rand_texto_valido(rng):
    """Un texto que encode(m) produce para un Map aleatorio: la forma válida."""
    return py_encode(rand_map(rng))


# ---- el oráculo de Python


def py_escapa(s):
    return (s.replace(BS, BS + BS).replace("\t", BS + "t")
             .replace("\n", BS + "n").replace("\r", BS + "r"))


def py_encode(m):
    """El texto de encode: cabecera con sello y una entrada por clave ordenada por bytes."""
    partes = []
    for k in sorted(m, key=lambda s: s.encode("utf-8")):
        partes.append(py_escapa(k) + "\t" + py_escapa(m[k]) + "\n")
    cuerpo = "".join(partes)
    return cab_con_sello(cuerpo) + cuerpo


def py_desescapa(s, linea, que):
    """(texto, error) de desescapar una clave/valor de una línea."""
    out = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == BS:
            if i + 1 >= n:
                return None, "KV: barra invertida suelta al final %s (línea %d)" % ("del valor" if que == "el valor" else "de " + que, linea)
            d = s[i + 1]
            if d == BS:
                out.append(BS)
            elif d == "t":
                out.append("\t")
            elif d == "n":
                out.append("\n")
            elif d == "r":
                out.append("\r")
            else:
                return None, "KV: escape desconocido '\\%s' en %s (línea %d)" % (d, que, linea)
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out), ""


def py_decode(t):
    """(estado, mapa_o_error): OK con el mapa (lista de pares en orden de inserción) o ERR con el texto."""
    ns = len(t)
    fin_cab = t.find("\n")
    if fin_cab < 0:
        return "ERR", "KV: falta la cabecera '#tenaxo-kv 1' (línea 1)"
    cabecera = t[:fin_cab]
    pos = fin_cab + 1
    if cabecera.startswith(CAB_PREFIJO):
        # formato con sello: "tenaxo-kv <versión> <suma>"
        resto = cabecera[len(CAB2):]
        version = cabecera[len(CAB_PREFIJO):].split(" ")[0]
        if version != "2":
            return "ERR", "kv: versión de formato desconocida"
        if len(resto) != 16 or any(c not in "0123456789abcdefABCDEF" for c in resto):
            return "ERR", "kv: archivo dañado (la suma no coincide)"
        if "%016x" % fnv1a64(t[pos:].encode("utf-8")) != resto.lower():
            return "ERR", "kv: archivo dañado (la suma no coincide)"
    elif cabecera.startswith("#tenaxo-kv "):
        # formato viejo, sin sello: la versión tiene que ser la 1
        if cabecera != "#tenaxo-kv 1":
            return "ERR", "kv: versión de formato desconocida"
    else:
        return "ERR", "KV: falta la cabecera '#tenaxo-kv 1' (línea 1)"
    m = {}
    orden = []
    linea = 2
    while pos < ns:
        nl = t.find("\n", pos)
        if nl < 0:
            fin, hay_nl = ns, False
        else:
            fin, hay_nl = nl, True
        fila = t[pos:fin]
        if len(fila) == 0:
            if not hay_nl:
                return "ERR", "KV: línea vacía sin tabulador (línea %d)" % linea
            queda = fin + 1
            while queda < ns and t[queda] == "\n":
                queda += 1
            if queda < ns:
                return "ERR", "KV: línea vacía en medio del archivo (línea %d)" % linea
            return "OK", (m, orden)
        if "\t" not in fila:
            return "ERR", "KV: la línea no tiene tabulador (clave<TAB>valor) (línea %d)" % linea
        tab = fila.index("\t")
        resto = fila[tab + 1:]
        if "\t" in resto:
            return "ERR", "KV: la línea tiene más de un tabulador (línea %d)" % linea
        k, err = py_desescapa(fila[:tab], linea, "la clave")
        if err:
            return "ERR", err
        v, err = py_desescapa(resto, linea, "el valor")
        if err:
            return "ERR", err
        if k in m:
            return "ERR", "KV: clave repetida '%s' (línea %d)" % (k, linea)
        m[k] = v
        orden.append(k)
        pos = fin + 1
        linea += 1
        if not hay_nl:
            return "ERR", "KV: falta el salto de línea al final de la entrada (línea %d)" % (linea - 1)
    return "OK", (m, orden)


# ---- el programa Tenaxo

# escapa un texto para que ocupe una sola línea y se pueda separar por "|" (igual que en csv_oracle)
ESC_TENAXO = r'''
pure fn esc(s: Text) -> Text {
    var r = s
    r = replace(r, "\\", "\\\\")
    r = replace(r, "\n", "\\n")
    r = replace(r, "\r", "\\r")
    r = replace(r, "|", "\\p")
    r = replace(r, "\t", "\\t")
    return r
}
'''


def cuerpo_encode(m, k):
    """Las líneas de Tenaxo que imprimen kv.encode del Map."""
    pares = ", ".join("%s: %s" % (lit(kk), lit(vv)) for kk, vv in m.items())
    return [
        '    match write_line(ctx, "E%d") { Ok(_) => { } Err(_) => { } }' % k,
        "    match write_line(ctx, esc(kv.encode({%s}))) { Ok(_) => { } Err(_) => { } }" % pares,
    ]


def cuerpo_decode(t, k):
    """Las líneas de Tenaxo que imprimen el resultado de kv.decode de un texto."""
    return [
        '    match write_line(ctx, "D%d") { Ok(_) => { } Err(_) => { } }' % k,
        "    match kv.decode(%s) {" % lit(t),
        '        Ok(m) => {',
        '            var ks = sort(keys(m))',
        '            var partes: List[Text] = []',
        "            for i in 0..len(ks) {",
        '                var v = ""',
        '                match get(m, ks[i]) {',
        '                    Some(x) => { v = x }',
        '                    None => { v = "" }',
        "                }",
        '                partes = push(partes, "K" + esc(ks[i]) + "=" + esc(v))',
        "            }",
        '            match write_line(ctx, "OK" + text(len(ks)) + ":" + join(partes, ";")) { Ok(_) => { } Err(_) => { } }',

        "        }",
        "        Err(e) => {",
        '            match write_line(ctx, esc(e)) { Ok(_) => { } Err(_) => { } }',

        "        }",
        "    }",
    ]


def main():
    rng = random.Random(SEED)
    casos = []
    # encode de Map aleatorios
    for _ in range(N_CASES):
        casos.append(("enc", rand_map(rng)))
    fijos = [{}, {"a": "1"}, {"b": "2", "a": "1"}, {"": ""}, {"": "v"}, {"k": ""},
             {"ñ": "€ 𝄞"}, {"a\tb": "1"}, {"a\nb": "1"}, {"a\rb": "1"}, {"a\\b": "1"},
             {"k": "a\tb\nc\rd\\e"}, {"z": "1", "a": "2", "M": "3", "m": "4", "0": "5"},
             {"clave con espacios": "valor con espacios"},
             {"k": "linea1\nlinea2\nlinea3", "otra": "x\ty\tz"}]
    for m in fijos:
        casos.append(("enc", m))
    # decode de textos válidos (encode de un Map) y de textos mutados
    for _ in range(N_CASES):
        casos.append(("dec", rand_texto_valido(rng)))
    for _ in range(N_CASES):
        casos.append(("dec", rand_ent(rng)))
    fijos_dec = [
        CAB, CAB + "a\t1\n", CAB + "a\t1\n\n", CAB + "a\t1\n\n\n", CAB + "\t\n",
        CAB + "\t\n\n", CAB + "ñ\t€\n", "no cabe\n", "", CAB[:13], "x" + CAB,
        CAB + "a b\n", CAB + "a\t1\t2\n", CAB + "a\t\\x\n", CAB + "a\\q\t1\n",
        CAB + "a\t\\\n", CAB + "a\t\\", CAB + "a\t1\na\t2\n", CAB + "a\t1\n\nb\t2\n",
        CAB + "a\t1" , CAB + "a\t1\nb\t2\nc\t3\nd\n", CAB + "\n",
        CAB + "a\t1\n\n\n", CAB + "a\\tb\t1\n", CAB + "k\t\\\\\n",
        CAB + "k\ta\\tb\n", CAB + "k\ta\\nb\n", CAB + "k\ta\\rb\n",
        CAB + "k\ta\\\\b\n", CAB + "k\ta\\\n", CAB + "k\ta\\",
    ]
    # formato nuevo (con sello): bien, con la suma mal, con la version mal y truncado
    CAB2 = cab_con_sello("")
    fijos_dec += [
        CAB2, CAB2 + "a\t1\n", CAB2 + "a\t1\n\n", CAB2 + "\t\n",
        cab_con_sello("a\t1\n"), cab_con_sello("a\t1\nb\t2\n"),
        CAB2 + "a\t2\n",                              # la suma no cuadra
        "tenaxo-kv 9 " + "0" * 16 + "\na\t1\n",      # version desconocida
        "#tenaxo-kv 2\na\t1\n",                      # version vieja desconocida
        "tenaxo-kv 2\na\t1\n",                       # cabecera sin suma
        "tenaxo-kv 2 zzzzzzzzzzzzzzzz\na\t1\n",     # suma que no es hexadecimal
        cab_con_sello("a\t1\n")[:-20],                # truncada
    ]
    for t in fijos_dec:
        casos.append(("dec", t))

    os.makedirs(TMPROOT, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="kv-oracle-", dir=TMPROOT)
    try:
        libdir = os.path.join(tmpdir, "lib")
        os.makedirs(libdir, exist_ok=True)
        shutil.copyfile(STD, os.path.join(libdir, "kv.tnax"))
        mainfile = os.path.join(tmpdir, "main.tnax")

        env = dict(os.environ)
        env["TENAXO_LANG"] = "en"

        lineas_tenaxo = []
        lineas_python = []
        for i in range(0, len(casos), POR_PROGRAMA):
            trozo = casos[i:i + POR_PROGRAMA]
            prog = ["use io", 'import "lib/kv.tnax"', ESC_TENAXO, "fn main(ctx: Ctx) {"]
            for k, c in enumerate(trozo):
                if c[0] == "enc":
                    prog.extend(cuerpo_encode(c[1], k))
                else:
                    prog.extend(cuerpo_decode(c[1], k))
            prog.append("}")
            with open(mainfile, "w", encoding="utf-8") as f:
                f.write("\n".join(prog) + "\n")
            proc = subprocess.run(
                [sys.executable, TENAXO, "run", mainfile, "--allow", "write"],
                cwd=tmpdir, capture_output=True, text=True, env=env,
            )
            if proc.returncode != 0:
                sys.stderr.write(proc.stdout)
                sys.stderr.write(proc.stderr)
                print("kv oracle: fallo al ejecutar el programa Tenaxo", file=sys.stderr)
                return 1
            salida = proc.stdout.split("\n")
            if salida and salida[-1] == "":
                salida.pop()
            got = leer_salida(salida, trozo)
            if got is None:
                print("kv oracle: no se pudo leer la salida del programa Tenaxo", file=sys.stderr)
                print(proc.stdout, file=sys.stderr)
                return 1
            lineas_tenaxo.extend(got)
            lineas_python.extend(esperado(trozo))

        diffs = 0
        for i, (g, e) in enumerate(zip(lineas_tenaxo, lineas_python)):
            if g != e:
                diffs += 1
                if diffs <= 20:
                    print("  diferencia %d (%r)" % (i, casos[i]), file=sys.stderr)
                    print("    obtenida  : %r" % g, file=sys.stderr)
                    print("    esperada  : %r" % e, file=sys.stderr)
        if diffs:
            print("kv oracle: %d diferencias" % diffs, file=sys.stderr)
            return 1
        print("kv oracle: %d casos, 0 diferencias" % len(casos))
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def leer_salida(salida, trozo):
    """Convierte la salida del programa Tenaxo en una línea por caso."""
    partes = []
    for ln in salida:
        if len(ln) >= 2 and ln[0] in "ED" and ln[1:].isdigit():
            partes.append([])
        elif partes:
            partes[-1].append(ln)
    if len(partes) != len(trozo):
        return None
    return ["\n".join(p) for p in partes]


def esperado(trozo):
    """La línea que Python calcula para cada caso."""
    out = []
    for c in trozo:
        if c[0] == "enc":
            out.append(esc_py(py_encode(c[1])))
        else:
            estado, valor = py_decode(c[1])
            if estado == "ERR":
                out.append(esc_py(valor))
            else:
                m, orden = valor
                partes = ["K%s=%s" % (esc_py(k), esc_py(m[k])) for k in sorted(orden, key=lambda s: s.encode("utf-8"))]
                out.append("OK%d:%s" % (len(orden), ";".join(partes)))
    return out


if __name__ == "__main__":
    sys.exit(main())
