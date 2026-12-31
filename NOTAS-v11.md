# self-update:Txn — notas para la documentación (v0.11)

Qué hace: `tenaxo self-update` instala versiones publicadas en `$TENAXO_HOME`
(por defecto `~/.local/share/tenaxo`), comprueba el sha256 contra `SHA256SUMS`, hace
una prueba de humo y activa la versión cambiando `current` de forma atómica. Además
puede volver atrás (`--rollback`), listar lo guardado (`--list`) y salir en JSON
(`--json`).

Cómo se usa:
- `tenaxo self-update` — instala la última publicada (según `TENAXO_LATEST_URL`).
- `tenaxo self-update --version vX.Y.Z` — instala esa versión concreta.
- `tenaxo self-update --rollback` — vuelve a la versión anterior.
- Variables: `TENAXO_HOME`, `TENAXO_RELEASES_URL`, `TENAXO_LATEST_URL` (solo `http`,
  `https` o `file`).

Límites y garantías (v0.11, árbitro C2):
- Una versión **ya instalada** se vuelve a comprobar: si su sha256 no coincide con
  `SHA256SUMS`, se reinstala desde lo recién descargado; no se activa un fichero manipulado.
- Una URL mal formada es un error limpio (código de salida 1), nunca un error interno.
- `HOME` y `TENAXO_HOME` tienen que ser rutas absolutas: una ruta relativa se rechazaría
  (se escribiría según el directorio actual).
- Se guardan **3 versiones como mucho**, contando `current` y `previous` (que nunca se borran).
- Nada se escribe fuera de `$TENAXO_HOME` ni de `$HOME`: `releases`, `current`, `previous`
  y `~/.local/bin` no pueden ser enlaces simbólicos que apunten fuera.
- Todos los mensajes de error y estado tienen traducción en inglés (`--lang=en`).
