#!/usr/bin/env python3
"""Builds the static site in site/_out: index.html + every example without `use io` compiled to WebAssembly.

    python3 site/build.py      # needs clang with wasm32-wasi and wasi-libc (see README)
"""
import html, json, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "site", "_out")
STDIN = {"entrada.tnax": "1.5\n2.25\nhola\n-0.75\n", "palabras.tnax": "btc\neth\nbtc\nsol\nbtc\neth\n"}
# The examples of examples/web/ are also part of the site: the same format, in the same list.
WEB = "web"


def main():
    shutil.rmtree(OUT, True)
    os.makedirs(os.path.join(OUT, "wasm"))
    examples = []
    fuentes = [(f, os.path.join(ROOT, "ejemplos", f), f) for f in sorted(os.listdir(os.path.join(ROOT, "ejemplos")))]
    web = os.path.join(ROOT, "ejemplos", WEB)
    if os.path.isdir(web):
        fuentes += [(WEB + "/" + f, os.path.join(web, f), f) for f in sorted(os.listdir(web))]
    for nombre, p, f in fuentes:
        if not f.endswith(".tnax") or not os.path.isfile(p):
            continue
        src = open(p, encoding="utf-8").read()
        if "use io" in src:
            continue
        w = os.path.join(OUT, "wasm", f[:-5] + ".wasm")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tenaxo.py"), "build", p, "--wasm", "-o", w], capture_output=True, text=True)
        if r.returncode:
            print(f"skip {nombre}: {r.stderr.strip()[:200]}", file=sys.stderr)
            continue
        examples.append({"name": nombre, "wasm": "wasm/" + f[:-5] + ".wasm", "source": src, "stdin": STDIN.get(f, "")})
    page = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
    data = json.dumps(examples, ensure_ascii=False).replace("</", "<\\/")
    page = page.replace("/*EXAMPLES*/[]", data)
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(page)
    shutil.copy(os.path.join(ROOT, "site", "wasi.js"), OUT)
    for extra in ("favicon.svg", "og.png"):        # icono y la imagen para compartir el enlace (og:image)
        shutil.copy(os.path.join(ROOT, "site", extra), OUT)
    # llms.txt va en la raíz de la web publicada: los agentes de IA lo leen desde https://blademaster12.github.io/tenaxo/llms.txt
    llms = os.path.join(ROOT, "site", "llms.txt")
    if os.path.isfile(llms):
        shutil.copy(llms, OUT)
    print(f"site/_out: {len(examples)} examples")


if __name__ == "__main__":
    main()
