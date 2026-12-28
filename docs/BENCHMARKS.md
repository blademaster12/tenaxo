# Benchmarks

Same algorithm and same output in every language (`tools/bench/compare/compare.py`), on a 2-core x86-64 server, gcc 16 -O2. Tenaxo checks every Int operation for overflow, every index and every division; the C versions do not. Lower is better.

| program | Tenaxo | C | Node | Python |
|---|---:|---:|---:|---:|
| fib | 217 ms | 62 ms | 469 ms | 4827 ms |
| bucles | 742 ms | 738 ms | 1347 ms | 70818 ms |
| listas | 411 ms | 608 ms | 1665 ms | 4417 ms |
| mapas | 195 ms | — | 362 ms | 542 ms |
| texto | 154 ms | — | 254 ms | 405 ms |

Compiler speed (`tools/bench/bench.py --compare`, 0.4.0 → 0.5.0): `tenaxo check` about 150 → 60 ms, `tenaxo build` about 25–35 % faster. Programs that don't use the new features compile to byte-identical binaries.
