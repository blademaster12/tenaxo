# Notas v0.11 — `llms.txt` y mapa de la documentación

`tools/docs_map.py` genera dos archivos para que los agentes de IA encuentren la documentación:
`docs/MAP.md` (la ruta de cada documento y sus títulos H1-H3) y `site/llms.txt` (formato
llmstxt.org: `# Tenaxo`, un `> resumen` con el primer párrafo del README y las secciones `## Docs`,
`## Standard library` y `## Examples`, con enlaces públicos a GitHub y a la web).

Uso:
```sh
python3 tools/docs_map.py            # escribe docs/MAP.md y site/llms.txt
python3 tools/docs_map.py --check    # sale 1 y dice qué archivo difiere (CI lo ejecuta)
python3 tools/docs_map.py --check --root DIR   # sobre otra copia del repo (tests)
```
CI lo comprueba junto a `tools/i18n/check.py`; `site/build.py` copia `llms.txt` a la raíz de la web
publicada (https://blademaster12.github.io/tenaxo/llms.txt).

Límites: la salida es determinista (orden estable, sin fechas) y nunca lleva rutas locales; los
títulos se leen solo fuera de los bloques de código ```; el resumen de un módulo `.tnax` es la
primera frase de su bloque de comentario `//` inicial (los ejemplos sin comentario usan un texto
genérico).
