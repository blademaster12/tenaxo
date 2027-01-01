#!/usr/bin/env python3
"""Genera el mapa de la documentación y llms.txt para que los agentes de IA la encuentren.

    python3 tools/docs_map.py            # escribe docs/MAP.md y site/llms.txt
    python3 tools/docs_map.py --check    # sale 1 y lista los archivos que difieren (CI)

Lee: README.md, README.es.md, SPEC.md, DISENO.md, CONTRIBUTING.md, SECURITY.md, CHANGELOG.md,
AGENTS.md, skills/**/*.md, docs/**/*.md (menos docs/MAP.md) y std/*.tnax (el resumen de un módulo
es la primera frase de su bloque de comentario "//" inicial). Escribe:

  - docs/MAP.md: por archivo, su ruta y sus títulos H1-H3 (sangrados por nivel).
  - site/llms.txt: con el formato de llmstxt.org: "# Tenaxo", un "> resumen" (el primer párrafo
    del README) y las secciones "## Docs", "## Standard library" y "## Examples".

La salida es determinista (orden estable, sin fechas) y termina en \\n. Las URL son públicas:
https://github.com/blademaster12/tenaxo/blob/main/<ruta>.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_URL = "https://github.com/blademaster12/tenaxo/blob/main"
SITE_URL = "https://blademaster12.github.io/tenaxo/"
PROJECT = "Tenaxo"

# Archivos de la raíz que se leen siempre (en este orden).
ROOT_FILES = ("README.md", "README.es.md", "SPEC.md", "DISENO.md", "CONTRIBUTING.md",
              "SECURITY.md", "CHANGELOG.md", "AGENTS.md")
# Carpetas de documentación: (prefijo de ruta, sufijo que se incluye).
DOC_GLOBS = (("skills", ".md"), ("docs", ".md"))
# Módulos de la biblioteca estándar.
STD_DIR = "std"

MAP_PATH = "docs/MAP.md"
LLMS_PATH = "site/llms.txt"

AVISO = ("<!-- Generado por tools/docs_map.py, no editar a mano. "
         "Regenera con: python3 tools/docs_map.py -->")


# --- utilidades -----------------------------------------------------------------

def listar(rel_dir, ext):
    """Rutas relativas de los archivos con esa extensión, en orden estable."""
    base = os.path.join(ROOT, rel_dir)
    if not os.path.isdir(base):
        return []
    out = []
    for d, dirs, files in os.walk(base):
        dirs.sort()
        for f in sorted(files):
            if f.endswith(ext):
                out.append(os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/"))
    return sorted(out)


def titulos(texto):
    """Títulos H1-H3 de un Markdown, ignorando los '#' dentro de bloques de código."""
    out = []
    dentro = False
    previa = ""             # (árbitro v11-C1 7) la línea anterior: con `===`/`---` debajo es un título setext (H1/H2)
    antes_vacia = True      # (árbitro v11-C1 r2 R2-3) ¿la línea de antes de `previa` estaba vacía? (párrafo de una línea)
    lineas = texto.splitlines()
    if lineas and lineas[0].strip() == "---":        # (árbitro v11-C1 r2 R2-4) frontmatter YAML: no es Markdown
        fin = next((i for i in range(1, len(lineas)) if lineas[i].strip() in ("---", "...")), None)
        if fin is not None:
            lineas = lineas[fin + 1:]
    for linea in lineas:
        s = linea.strip()
        if s.startswith("```") or s.startswith("~~~"):
            dentro = not dentro
            previa = ""
            continue
        if dentro:
            continue
        m = re.match(r"^(#{1,3})\s+(\S.*?)\s*#*\s*$", linea)
        if m:
            out.append((len(m.group(1)), m.group(2).strip()))
            previa = ""
            continue
        if previa and antes_vacia and re.match(r"^(=+|-+)\s*$", linea) and not re.match(r"^\s{4,}|^\s*[-*+>|]\s", previa):
            out.append((1 if linea.lstrip()[0] == "=" else 2, previa.strip()))
            previa = ""
            continue
        antes_vacia = not previa
        previa = linea if s else ""
    return out


def resumen_tnax(texto):
    """El resumen de un módulo .tnax: su bloque de comentario inicial "//" (la primera frase)."""
    lineas = []
    for linea in texto.splitlines():
        s = linea.strip()
        if s.startswith("//"):
            lineas.append(s.lstrip("/").strip())
            continue
        if lineas and not s:
            continue                      # un blanco dentro del bloque no lo corta
        if lineas:
            break                        # el bloque de comentario ya terminó
        break                            # el archivo no empieza con comentarios
    return primera_frase(" ".join(lineas))


def primera_frase(texto):
    """La primera frase de un texto (termina en un punto seguido de espacio), sin cortarla a media palabra."""
    texto = texto.strip()
    if not texto:
        return ""
    m = re.search(r"\.(?:\s|$)", texto)
    if m:
        return texto[:m.end()].strip()
    return texto


def primer_parrafo(texto):
    """El primer párrafo de prosa de un Markdown (ignora títulos, listas, código, badges y blockquotes)."""
    candidatos = []
    parrafo = []
    dentro = False
    for linea in texto.splitlines():
        s = linea.strip()
        if s.startswith("```") or s.startswith("~~~"):
            dentro = not dentro
            continue
        if dentro:
            continue
        if not s:
            if parrafo:
                candidatos.append(parrafo)
                parrafo = []
            continue
        if s.startswith("#"):
            continue                    # un título no corta el párrafo: es otro bloque
        if s.startswith(">") or s.startswith("|") or re.match(r"^\*\s", s) \
                or re.match(r"^\d+[.)]\s", s) or re.match(r"^[-+]\s", s):
            continue                    # blockquote, tabla o lista
        if s.startswith("![") or s.startswith("[!["):
            continue                    # badge
        if re.search(r"\]\(", s) and not re.search(r"[.:] [A-ZÁÉÍÓÚÑ]", s):
            continue                    # línea de enlaces (navegación)
        parrafo.append(s)
    if parrafo:
        candidatos.append(parrafo)
    if not candidatos:
        return ""
    # el primer párrafo de prosa: si el primero es solo un remate en cursiva, se busca el siguiente
    for p in candidatos:
        t = " ".join(p).strip()
        if not re.match(r"^(\*|_)[^*_]", t) and not t.endswith(":"):     # (árbitro v11-C1 8) «…? Paste this:» presenta otra cosa
            return t
    return " ".join(candidatos[0]).strip()


def descripcion_tnax(texto, rel):
    """La descripción de un módulo .tnax: su comentario inicial, sin el prefijo "ruta.tnax: "."""
    d = resumen_tnax(texto)
    nombre = rel.rsplit("/", 1)[-1]
    for prefijo in (rel + ": ", nombre + ": "):
        if d.startswith(prefijo):
            d = d[len(prefijo):].strip()
            break
    if d.startswith("std/" + nombre + ": "):
        d = d[len("std/" + nombre + ": "):].strip()
    return d


def leer(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


# --- mapa de la documentación ---------------------------------------------------

def docs_lectos():
    """Los archivos Markdown que se leen (rutas relativas), en orden estable."""
    out = []
    for rel in ROOT_FILES:
        if os.path.isfile(os.path.join(ROOT, rel)):
            out.append(rel)
    for prefijo, ext in DOC_GLOBS:
        for rel in listar(prefijo, ext):
            if rel == MAP_PATH:
                continue
            out.append(rel)
    return out


def generar_mapa():
    lineas = [AVISO, "", "# Mapa de la documentación", "",
              "Los títulos de cada archivo, generados por `tools/docs_map.py`.", ""]
    for rel in docs_lectos():
        lineas.append("## `" + rel + "`")
        lineas.append("")
        ts = titulos(leer(rel))
        if not ts:
            lineas.append("_(sin títulos)_")
            lineas.append("")
            continue
        for nivel, texto in ts:
            lineas.append("  " * (nivel - 1) + "- " + texto)
        lineas.append("")
    return "\n".join(lineas).rstrip("\n") + "\n"


# --- llms.txt -------------------------------------------------------------------

def limpiar_enfasis(texto):
    """Quita los asteriscos/guiones bajos del Markdown de un texto suelto."""
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", texto).strip()


MARCA_RESUMEN = "<!-- llms-summary -->"


def resumen_readme(readme):
    """(árbitro v11-C1 r2 R2-5 / r3 R3-2) El resumen de llms.txt es el párrafo que sigue a la marca `<!-- llms-summary -->`
    del README: elegido a propósito, no adivinado. Sin la marca (o sin párrafo detrás) es un error: --check falla en la CI."""
    if MARCA_RESUMEN not in readme:
        raise SystemExit(f"docs_map: README.md necesita la marca {MARCA_RESUMEN} justo antes de la frase de resumen")
    resto = readme.split(MARCA_RESUMEN, 1)[1].lstrip("\n")
    parrafo = []
    for linea in resto.splitlines():
        if not linea.strip():
            break
        parrafo.append(linea.strip())
    if not parrafo:
        raise SystemExit(f"docs_map: no hay ningún párrafo detrás de {MARCA_RESUMEN} en README.md")
    texto = " ".join(parrafo)
    # (árbitro v11-final2) tiene que ser una frase: no una insignia, un título, una lista, una cita, código ni solo enlaces
    plano = re.sub(r"!?\[[^\]]*\]\([^)]*\)", "", texto).strip(" *_")
    if (re.match(r"^(#|[-*+>|]\s|```|<)", texto) or len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", plano)) < 4):
        raise SystemExit(f"docs_map: lo que sigue a {MARCA_RESUMEN} en README.md no es una frase de resumen: {texto[:80]!r}")
    return texto


def generar_llms():
    readme = leer("README.md")
    resumen = limpiar_enfasis(resumen_readme(readme))
    lineas = ["# " + PROJECT, ""]
    if resumen:
        lineas.append("> " + resumen)
        lineas.append("")
    lineas.append("## Docs")
    lineas.append("")
    descripciones = {
        "README.md": "Introduction, examples and the quick start.",
        "README.es.md": "The same guide in Spanish.",
        "SPEC.md": "The full specification and security model.",
        "DISENO.md": "The original language design document.",
        "CONTRIBUTING.md": "How to report bugs and send changes.",
        "SECURITY.md": "How to report a vulnerability.",
        "CHANGELOG.md": "What changed in every release.",
        "AGENTS.md": "Instructions for coding agents working on the compiler.",
        "docs/TUTORIAL.md": "Tenaxo in 10 minutes.",
        "docs/SPEC.en.md": "The specification in English.",
        "docs/BENCHMARKS.md": "Tenaxo compared with C, Node.js and Python.",
        "docs/PLATFORMS.md": "Linux, macOS, Windows and WebAssembly.",
        "skills/tenaxo/SKILL.md": "The skill for coding agents: the loop, the rules and the traps.",
    }
    for rel in docs_lectos():
        d = descripciones.get(rel)
        if d is None:
            ts = titulos(leer(rel))
            d = ts[0][1] if ts else rel
        lineas.append("- [" + rel + "](" + REPO_URL + "/" + rel + "): " + d)
    lineas.append("")
    lineas.append("## Standard library")
    lineas.append("")
    for rel in listar(STD_DIR, ".tnax"):
        d = descripcion_tnax(leer(rel), rel)
        lineas.append("- [" + rel + "](" + REPO_URL + "/" + rel + "): " + d)
    lineas.append("")
    lineas.append("## Examples")
    lineas.append("")
    for rel in listar("ejemplos", ".tnax"):
        d = descripcion_tnax(leer(rel), rel)
        if not d:
            d = "A Tenaxo example program (" + rel.rsplit("/", 1)[-1] + ")."
        lineas.append("- [" + rel + "](" + REPO_URL + "/" + rel + "): " + d)
    lineas.append("")
    lineas.append("## Web")
    lineas.append("")
    lineas.append("- [Tenaxo in the browser](" + SITE_URL + "): Run the examples compiled to WebAssembly.")
    return "\n".join(lineas).rstrip("\n") + "\n"


# --- principal ------------------------------------------------------------------

def main(argv):
    global ROOT
    root = ROOT
    check = "--check" in argv
    i = 0
    while i < len(argv):
        if argv[i] == "--root":
            if i + 1 >= len(argv):
                print("--root necesita una carpeta", file=sys.stderr)
                return 2
            root = os.path.abspath(argv[i + 1])
            i += 2
            continue
        i += 1
    if not os.path.isfile(os.path.join(root, "README.md")):
        print(f"no hay README.md en {root}", file=sys.stderr)
        return 2
    ROOT = root
    salidas = (MAP_PATH, LLMS_PATH)
    generadas = (generar_mapa(), generar_llms())
    if check:
        malos = []
        for rel, contenido in zip(salidas, generadas):
            path = os.path.join(root, rel)
            actual = ""
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    actual = f.read()
            if actual != contenido:
                malos.append(rel)
        if malos:
            for rel in malos:
                print(f"{rel}: desactualizado (regenera con: python3 tools/docs_map.py)")
            return 1
        print("docs_map: docs/MAP.md y site/llms.txt al día")
        return 0
    for rel, contenido in zip(salidas, generadas):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(contenido)
        print(f"escrito {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
