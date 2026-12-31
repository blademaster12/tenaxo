# v11 — `tenaxo self-update`: instalar por versiones y volver atrás

`tenaxo self-update [--version vX.Y.Z] [--rollback] [--list] [--json]` (funciona sin argumentos).
Guarda cada versión publicada en `$TENAXO_HOME` (o `~/.local/share/tenaxo`): `releases/<versión>/tenaxo.py`
y un enlace `current -> releases/<versión>`; el archivo `previous` guarda la versión anterior.
Descarga `${TENAXO_RELEASES_URL}/<tag>/tenaxo.py` y `.../SHA256SUMS` (por defecto, las releases de GitHub);
sin `--version` usa el `tag_name` de `${TENAXO_LATEST_URL}` (por defecto, la API de GitHub). Acepta `file://` (tests).
Comprueba el sha256 contra SHA256SUMS y hace una prueba de humo (`tenaxo.py --help`): si algo falla, no instala
nada y `current` no cambia (código 1). `current` se cambia de forma atómica (enlace temporal + `os.replace`).
`--rollback` vuelve a la versión de `previous`; `--list` muestra las versiones guardadas y la activa.
Se guardan como mucho 3 versiones (las más viejas que no sean `current` ni `previous` se borran).
Crea el lanzador `~/.local/bin/tenaxo` (script `sh` con la ruta absoluta dentro) si no existe; si ya existe y no lo
creó self-update, no lo pisa y avisa.
Límites: descarga de 32 MiB máximo y 30 s de plazo por descarga; solo se admiten etiquetas `vX.Y.Z`;
`releases/<v>` no puede ser un enlace simbólico; no se ejecuta ningún shell.
Variables: `TENAXO_HOME`, `TENAXO_RELEASES_URL`, `TENAXO_LATEST_URL`.
