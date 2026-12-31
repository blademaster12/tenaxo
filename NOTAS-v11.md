# v0.11 — sello de integridad en std/kv.tnax

- Formato nuevo: la primera línea es `tenaxo-kv 2 <suma>`, con `<suma>` = FNV-1a de 64 bits (16 hex minúsculas) de todo lo que va detrás de la cabecera.
- `encode` escribe la cabecera; `decode` la comprueba. Si no cuadra: `kv: archivo dañado (la suma no coincide)`. Si la versión no es la 2: `kv: versión de formato desconocida`.
- Compatibilidad: `decode` sigue aceptando el formato viejo `#tenaxo-kv 1` (sin sello), así que los archivos ya guardados cargan.
- El FNV-1a se calcula con `Int` en dos mitades de 32 bits, porque el desbordamiento de `Int` en Tenaxo es un error de ejecución (no envuelve). Multiplicación por partes con el primo 0x100000001b3; el mayor intermedio es 2967822401279.
- El XOR de byte se hace bit a bit (`xor8`), porque Tenaxo no tiene operadores de bits.
- El ejemplo del comentario de cabecera ya no sobrescribe un archivo dañado: imprime el error y sale con 1.
- Tests: `v11_kv` en `tests/run_tests.py` (ida y vuelta, formato viejo, byte cambiado dentro de un valor, archivo truncado, versión 9, y los casos leídos del disco), con la suma comprobada contra un oráculo en Python. El test del módulo (`tests/v05/std/kv_test.tnax`) y su oráculo (`tests/v05/std/kv_oracle.py`) se actualizaron al formato nuevo.
