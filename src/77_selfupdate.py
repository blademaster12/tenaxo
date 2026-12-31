# ---------- (v0.11) tenaxo self-update: instala versiones publicadas (releases) y puede volver atrás
# Carpeta de datos: $TENAXO_HOME o ~/.local/share/tenaxo. Dentro:
#   releases/<versión>/tenaxo.py   el compilador de esa versión
#   current -> releases/<versión>  enlace simbólico a la versión activa
#   previous                     texto con la versión anterior (para --rollback)
#   launcher                     marca que dice si ~/.local/bin/tenaxo es nuestro
# Descargas: ${TENAXO_RELEASES_URL}/<tag>/tenaxo.py y .../SHA256SUMS
#             ${TENAXO_LATEST_URL} (JSON con "tag_name") para saber la última versión.
# Nunca se ejecuta un shell: todo con urllib y subprocess sin shell.

SU_TAG = re.compile(r"v\d+\.\d+\.\d+\Z")           # una etiqueta de versión válida
SU_MAX_DOWNLOAD = 32 * 1024 * 1024                # 32 MiB: ningún archivo de una release es mayor
SU_TIMEOUT = 30                                   # segundos por descarga
SU_KEEP = 3                                       # versiones guardadas (current y previous no se borran)
SU_LAUNCHER_MARK = "# tenaxo self-update launcher"  # la marca del lanzador que escribió self-update


class SUError(Exception):
    """Fallo de self-update: el mensaje va al usuario y el código de salida es 1."""


def su_home():
    """La carpeta de datos: $TENAXO_HOME o ~/.local/share/tenaxo."""
    env = os.environ.get("TENAXO_HOME", "")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(os.path.expanduser("~"), ".local", "share", "tenaxo")


def su_releases_url():
    return os.environ.get("TENAXO_RELEASES_URL", "https://github.com/blademaster12/tenaxo/releases/download").rstrip("/")


def su_latest_url():
    return os.environ.get("TENAXO_LATEST_URL", "https://api.github.com/repos/blademaster12/tenaxo/releases/latest")


def su_launcher_path():
    """El lanzador: $HOME/.local/bin/tenaxo (junto al binario del usuario)."""
    return os.path.join(os.path.expanduser("~"), ".local", "bin", "tenaxo")


def su_fetch(url, limit=SU_MAX_DOWNLOAD):
    """Descarga una URL (http, https o file) y devuelve los bytes. Límite de tamaño y de tiempo."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "tenaxo-self-update"})
    try:
        with urllib.request.urlopen(req, timeout=SU_TIMEOUT) as r:
            data = r.read(limit + 1)
    except Exception as e:
        raise SUError(f"no se puede descargar {url}: {e}") from None
    if len(data) > limit:
        raise SUError(f"la descarga de {url} es demasiado grande (más de {limit} bytes)")
    return data


def su_parse_sums(text):
    """SHA256SUMS: líneas «<hex>  <archivo>». Devuelve {archivo: hex} (solo los de 64 hex)."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        hexsum, name = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        if re.fullmatch(r"[0-9a-f]{64}", hexsum):
            out[name] = hexsum
    return out


def su_versions(home):
    """Las versiones guardadas en releases/, de la más nueva a la más vieja (orden numérico, no de texto:
    v0.11.10 es más nueva que v0.11.9)."""
    rel = os.path.join(home, "releases")
    try:
        names = os.listdir(rel)
    except OSError:
        return []
    return sorted((n for n in names if SU_TAG.match(n)), key=su_version_key, reverse=True)


def su_version_key(tag):
    """La clave de orden de una etiqueta vX.Y.Z: (X, Y, Z) como números."""
    m = SU_TAG.match(tag)
    return tuple(int(x) for x in m.group(0)[1:].split(".")) if m else (0, 0, 0)


def su_current(home):
    """La versión a la que apunta current (o None)."""
    link = os.path.join(home, "current")
    try:
        target = os.readlink(link)
    except OSError:
        return None
    name = os.path.basename(target.rstrip("/"))
    return name if SU_TAG.match(name) else None


def su_previous(home):
    """La versión guardada en el archivo previous (o None)."""
    try:
        with open(os.path.join(home, "previous"), encoding="utf-8") as fh:
            name = fh.read().strip()
    except OSError:
        return None
    return name if SU_TAG.match(name) else None


def su_latest():
    """La última versión publicada: el "tag_name" del JSON de ${TENAXO_LATEST_URL}."""
    data = su_fetch(su_latest_url())
    try:
        j = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise SUError("la respuesta de la última versión no es JSON válido") from None
    tag = j.get("tag_name") if isinstance(j, dict) else None
    if not isinstance(tag, str) or not SU_TAG.match(tag.strip()):
        raise SUError("la respuesta de la última versión no trae un 'tag_name' válido (vX.Y.Z)")
    return tag.strip()


def su_install(home, tag, base=None):
    """Descarga e instala la versión `tag` en releases/<tag>. Devuelve la carpeta instalada.
    Comprueba el sha256 contra SHA256SUMS y hace una prueba de humo; si algo falla, no instala nada."""
    import hashlib, shutil
    base = base or su_releases_url()
    url = f"{base}/{tag}/tenaxo.py"
    try:
        data = su_fetch(url)
    except SUError as e:
        raise SUError(str(e)) from None
    if not data:
        raise SUError(f"la descarga de {url} está vacía")
    try:
        sums_data = su_fetch(f"{base}/{tag}/SHA256SUMS")
    except SUError as e:
        raise SUError(str(e)) from None
    sums = su_parse_sums(sums_data.decode("utf-8", "replace"))
    want = sums.get("tenaxo.py")
    if not want:
        raise SUError(f"SHA256SUMS no trae la suma de tenaxo.py (versión {tag})")
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise SUError(f"la suma sha256 de tenaxo.py no coincide con SHA256SUMS (versión {tag}); no se instala nada")
    rel = os.path.join(home, "releases")
    try:
        os.makedirs(rel, exist_ok=True)
    except OSError as e:
        raise SUError(f"no se puede crear {rel}: {e.strerror or e}") from None
    final = os.path.join(rel, tag)
    if os.path.islink(final):
        raise SUError(f"releases/{tag} es un enlace simbólico: no se instala ahí")
    if os.path.exists(final):
        # la versión ya está guardada: no se vuelve a descargar (ya se comprobó su suma); solo se activa
        return final
    # se instala en una carpeta temporal dentro de releases/ y luego se renombra: nunca hay un releases/<tag> a medias
    tmp = os.path.join(rel, f".tmp-{tag}-{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        os.makedirs(tmp, mode=0o700)
        with open(os.path.join(tmp, "tenaxo.py"), "wb") as fh:
            fh.write(data)
        os.chmod(os.path.join(tmp, "tenaxo.py"), 0o755)
        su_smoke(os.path.join(tmp, "tenaxo.py"))
        os.rename(tmp, final)
    except SUError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise SUError(f"no se puede instalar la versión {tag}: {e.strerror or e}") from None
    return final


def su_smoke(path):
    """Prueba de humo: la versión nueva tiene que responder a --help (como hoy, con el código de salida del usage)."""
    import subprocess
    try:
        p = subprocess.run([sys.executable, path, "--help"], capture_output=True, timeout=SU_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise SUError("la versión descargada no responde a --help (plazo de 30 s agotado)") from None
    except OSError as e:
        raise SUError(f"no se puede ejecutar la versión descargada: {e.strerror or e}") from None
    out = (p.stdout or b"").decode("utf-8", "replace")
    if p.returncode not in (0, 2) or "Tenaxo" not in out:
        raise SUError(f"la versión descargada no supera la prueba de humo (--help: código {p.returncode})")


def su_switch(home, tag):
    """current -> releases/<tag>, de forma atómica (enlace temporal + os.replace)."""
    rel = os.path.join(home, "releases")
    target = os.path.join(rel, tag)
    if not os.path.isdir(target):
        raise SUError(f"no está instalada la versión {tag}")
    link = os.path.join(home, "current")
    tmp = os.path.join(home, f".current-{os.getpid()}")
    try:
        os.symlink(os.path.join("releases", tag), tmp)
        os.replace(tmp, link)
    except OSError as e:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise SUError(f"no se puede cambiar current: {e.strerror or e}") from None
    return target


def su_write_previous(home, tag):
    """El archivo previous: la versión anterior, para --rollback."""
    path = os.path.join(home, "previous")
    tmp = os.path.join(home, f".previous-{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(tag + "\n")
        os.replace(tmp, path)
    except OSError as e:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise SUError(f"no se puede guardar la versión anterior: {e.strerror or e}") from None


def su_prune(home):
    """Como mucho SU_KEEP versiones guardadas: se borran las más viejas que no sean current ni previous."""
    import shutil
    keep = {su_current(home), su_previous(home)}
    versions = su_versions(home)          # de la más nueva a la más vieja
    survivors = []
    for v in versions:
        if v in keep or len(survivors) < SU_KEEP:
            survivors.append(v)
    removed = []
    for v in versions:
        if v not in survivors:
            path = os.path.join(home, "releases", v)
            if not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            removed.append(v)
    return removed


def su_launcher_status(home):
    """(existe, es nuestro) para el lanzador ~/.local/bin/tenaxo."""
    path = su_launcher_path()
    if not os.path.exists(path) and not os.path.islink(path):
        return False, False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return True, False
    return True, SU_LAUNCHER_MARK in text


def su_write_launcher(home):
    """Escribe el lanzador ~/.local/bin/tenaxo (script sh con la ruta absoluta dentro)."""
    path = su_launcher_path()
    script = ("#!/bin/sh\n"
              f"{SU_LAUNCHER_MARK}\n"
              f'exec python3 "{os.path.join(home, "current", "tenaxo.py")}" "$@"\n')
    d = os.path.dirname(path)
    try:
        os.makedirs(d, exist_ok=True)
        tmp = path + f".tmp-{os.getpid()}"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(script)
        os.chmod(tmp, 0o755)
        os.replace(tmp, path)
    except OSError as e:
        raise SUError(f"no se puede escribir el lanzador {path}: {e.strerror or e}") from None
    return path


def run_selfupdate(raw):
    """tenaxo self-update [--version vX.Y.Z] [--rollback] [--list] [--json]: instala versiones publicadas y
    puede volver a la anterior. No compila nada. `raw` es la lista de argumentos ya sin el subcomando."""
    as_json = "--json" in raw          # se mira antes: el error de uso también sale en JSON
    version = None
    rollback = listing = False
    i = 0
    while i < len(raw):
        a = raw[i]
        if a == "--json":
            if as_json and raw.count("--json") > 1:
                return su_usage_error("tenaxo: opción repetida '--json'", True)
            as_json = True
        elif a == "--rollback":
            rollback = True
        elif a == "--list":
            listing = True
        elif a == "--version":
            if i + 1 >= len(raw):
                return su_usage_error("tenaxo: --version necesita un valor (--version=vX.Y.Z)", as_json)
            if version is not None:
                return su_usage_error("tenaxo: opción repetida '--version'", as_json)
            version = raw[i + 1]
            i += 1
        elif a.startswith("--version="):
            if version is not None:
                return su_usage_error("tenaxo: opción repetida '--version'", as_json)
            version = a[10:]
        else:
            return su_usage_error(f"tenaxo: opción desconocida '{safe_path(a[:60])}' "
                                  "(self-update solo admite --version, --rollback, --list y --json)", as_json)
        i += 1
    if version is not None and not SU_TAG.match(version):
        return su_usage_error(f"tenaxo: la versión '{safe_path(version[:40])}' no vale (formato vX.Y.Z, p. ej. v0.11.0)", as_json)
    if rollback and listing:
        return su_usage_error("tenaxo: --rollback y --list no se pueden combinar", as_json)
    if version is not None and (rollback or listing):
        return su_usage_error("tenaxo: --version no se puede combinar con --rollback ni con --list", as_json)
    home = su_home()
    try:
        if listing:
            return su_do_list(home, as_json)
        if rollback:
            return su_do_rollback(home, as_json)
        return su_do_install(home, version, as_json)
    except SUError as e:
        return su_fail(f"tenaxo: {e}", as_json)
    except OSError as e:
        return su_fail(f"tenaxo: no se puede actualizar: {e.strerror or e}", as_json)


def su_usage_error(msg, as_json=False):
    """Uso incorrecto (código 2)."""
    if as_json:
        print_json({"ok": False, "message": tr(msg)})
    print(tr(msg), file=sys.stderr)
    return 2


def su_fail(msg, as_json):
    """Fallo de self-update (código 1): el mensaje sale por stderr y, con --json, también en la salida JSON."""
    if as_json:
        print_json({"ok": False, "message": tr(msg)})
    print(tr(msg), file=sys.stderr)
    return 1


def su_do_list(home, as_json):
    """--list: las versiones guardadas y cuál está activa."""
    versions = su_versions(home)
    cur = su_current(home)
    prev = su_previous(home)
    if as_json:
        print_json({"ok": True, "current": cur, "previous": prev, "versions": versions,
                    "home": raw_path(home)})
        return 0
    if not versions:
        print(tr("tenaxo: no hay ninguna versión instalada"))
        return 0
    for v in versions:
        marks = []
        if v == cur:
            marks.append(tr("actual"))
        if v == prev:
            marks.append(tr("anterior"))
        suffix = f" ({', '.join(marks)})" if marks else ""
        print(tr_line(f"  {v}{suffix}"))
    return 0


def su_do_rollback(home, as_json):
    """--rollback: current pasa a la versión de previous."""
    cur = su_current(home)
    prev = su_previous(home)
    if not prev:
        return su_fail("tenaxo: no hay ninguna versión anterior guardada (no se puede volver atrás)", as_json)
    if not os.path.isdir(os.path.join(home, "releases", prev)):
        return su_fail(f"tenaxo: la versión anterior {prev} ya no está instalada (no se puede volver atrás)", as_json)
    try:
        su_switch(home, prev)
    except SUError as e:
        return su_fail(f"tenaxo: {e}", as_json)
    # la versión a la que se vuelve pasa a ser la anterior: así se puede deshacer el rollback
    if cur:
        su_write_previous(home, cur)
    launcher, ours = su_launcher_status(home)
    warning = None
    if launcher and not ours:
        warning = tr("tenaxo: aviso: el lanzador no lo creó self-update: no se toca")
    if as_json:
        obj = {"ok": True, "version": prev, "previous": cur, "home": raw_path(home)}
        if warning:
            obj["warning"] = warning
        print_json(obj)
    else:
        print(tr_line(f"versión activa: {prev}"))
    if warning:
        print(warning, file=sys.stderr)
    return 0


def su_do_install(home, version, as_json):
    """Instala una versión (la indicada o la última publicada) y la deja activa."""
    if version is None:
        try:
            version = su_latest()
        except SUError as e:
            return su_fail(f"tenaxo: {e}", as_json)
    cur = su_current(home)
    try:
        su_install(home, version)
    except SUError as e:
        return su_fail(f"tenaxo: {e}", as_json)
    try:
        su_switch(home, version)
    except SUError as e:
        return su_fail(f"tenaxo: {e}", as_json)
    if cur and cur != version:
        su_write_previous(home, cur)
    launcher, ours = su_launcher_status(home)
    warning = None
    if launcher and not ours:
        warning = tr("tenaxo: aviso: el lanzador no lo creó self-update: no se toca")
    elif not launcher:
        try:
            su_write_launcher(home)
        except SUError as e:
            warning = f"{tr('tenaxo: aviso: no se puede escribir el lanzador')}: {e}"
    removed = su_prune(home)
    if as_json:
        obj = {"ok": True, "version": version, "previous": cur if cur != version else su_previous(home),
               "home": raw_path(home), "removed": removed}
        if warning:
            obj["warning"] = warning
        print_json(obj)
    else:
        print(tr_line(f"versión activa: {version}"))
    if warning:
        print(warning, file=sys.stderr)
    return 0
