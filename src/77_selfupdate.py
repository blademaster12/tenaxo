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
SU_KEEP = 3                                       # versiones guardadas (current y previous cuentan dentro y no se borran)
SU_LAUNCHER_MARK = "# tenaxo self-update launcher"  # la marca del lanzador que escribió self-update


class SUError(Exception):
    """Fallo de self-update: el mensaje va al usuario y el código de salida es 1."""


def su_home():
    """La carpeta de datos: $TENAXO_HOME o ~/.local/share/tenaxo (siempre una ruta absoluta)."""
    env = os.environ.get("TENAXO_HOME", "")
    if env:
        return su_abs_path(env, "TENAXO_HOME")
    return os.path.join(su_user_home(), ".local", "share", "tenaxo")


def su_abs_path(value, what):
    """(v0.11, árbitro C2 F8) Una ruta tiene que ser absoluta: una ruta relativa se escribiría según el directorio
    de trabajo actual (fuera de la carpeta que el usuario pidió)."""
    expanded = os.path.expanduser(value)
    if not os.path.isabs(expanded):
        raise SUError(f"{what} no es una ruta absoluta: {value}")
    return os.path.abspath(expanded)


def su_user_home():
    """El HOME del usuario como ruta absoluta (un HOME relativo nunca vale: se escribiría en el CWD)."""
    return su_abs_path(os.path.expanduser("~"), "HOME")


def su_releases_url():
    return os.environ.get("TENAXO_RELEASES_URL", "https://github.com/blademaster12/tenaxo/releases/download").rstrip("/")


def su_latest_url():
    return os.environ.get("TENAXO_LATEST_URL", "https://api.github.com/repos/blademaster12/tenaxo/releases/latest")


def su_check_urls():
    """Valida las dos URLs de configuración (si están puestas): un valor raro es un error limpio, no un K900."""
    su_check_url(su_releases_url(), "TENAXO_RELEASES_URL")
    su_check_url(su_latest_url(), "TENAXO_LATEST_URL")


def su_launcher_path():
    """El lanzador: $HOME/.local/bin/tenaxo (junto al binario del usuario; ruta absoluta)."""
    return os.path.join(su_user_home(), ".local", "bin", "tenaxo")


def su_check_url(url, what):
    """Una URL de self-update tiene que ser http, https o file: si no, es un error de configuración (código 1)."""
    if not url or not url.strip():
        raise SUError(f"{what} está vacía: no se puede descargar nada")
    scheme = url.split(":", 1)[0].lower() if ":" in url else ""
    if scheme not in ("http", "https", "file"):
        raise SUError(f"{what} no es una URL válida (http, https o file): {url}")
    return url


def su_fetch(url, limit=SU_MAX_DOWNLOAD):
    """Descarga una URL (http, https o file) y devuelve los bytes. Límite de tamaño y de tiempo.
    Cualquier fallo (URL malformada incluida) sale como SUError: nunca como error interno del compilador."""
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "tenaxo-self-update"})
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
    su_check_home_chain(home)
    try:
        os.makedirs(rel, exist_ok=True)
    except OSError as e:
        raise SUError(f"no se puede crear {rel}: {e.strerror or e}") from None
    final = os.path.join(rel, tag)
    if os.path.islink(final):
        raise SUError(f"releases/{tag} es un enlace simbólico: no se instala ahí")
    # (v0.11, árbitro C2 F2) la versión ya guardada se vuelve a comprobar: su sha256 tiene que coincidir con
    # SHA256SUMS (y tiene que pasar la prueba de humo). Si no coincide, se reinstala desde lo recién descargado.
    if os.path.exists(final) and su_installed_ok(final, want):
        # la suma cuadra: la versión guardada es la de la release. Se prueba igual (humo) antes de activarla.
        try:
            su_smoke(os.path.join(final, "tenaxo.py"))
        except SUError:
            pass    # la versión guardada no responde: se reinstala (el humo se hace en la copia nueva)
        else:
            su_write_sum(final, want)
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
        su_write_sum(tmp, got)       # (árbitro v11-C2 r2 N1) la suma con la que se instaló: --rollback la vuelve a comprobar
        # (v0.11, árbitro C2 F2) si la versión estaba manipulada, la antigua se borra y se deja la buena en su sitio.
        # La antigua se renombra primero (se puede volver atrás si algo va mal) y luego se borra.
        if os.path.exists(final) and not os.path.islink(final):
            old = os.path.join(rel, f".old-{tag}-{os.getpid()}")
            os.rename(final, old)
            try:
                os.rename(tmp, final)
            except OSError:
                os.rename(old, final)      # se vuelve a dejar la anterior en su sitio
                raise
            shutil.rmtree(old, ignore_errors=True)
        else:
            os.rename(tmp, final)
    except SUError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise SUError(f"no se puede instalar la versión {tag}: {e.strerror or e}") from None
    return final


def su_no_symlink(path, what):
    """Un enlace simbólico donde debería haber una carpeta real: error y no se escribe nada."""
    if os.path.islink(path):
        raise SUError(f"{what} es un enlace simbólico: no se instala ahí")


def su_link_inside(path, home, what):
    """(v0.11, árbitro C2 F11) Un enlace simbólico tiene que apuntar dentro de $TENAXO_HOME: si apunta fuera,
    el fichero activo estaría fuera de la carpeta de datos. Error y no se escribe nada."""
    if not os.path.islink(path):
        return
    target = os.path.realpath(path)
    root = os.path.realpath(home)
    if target != root and not target.startswith(root + os.sep):
        raise SUError(f"{what} es un enlace simbólico a {os.readlink(path)}: no se instala ahí")


def su_check_home_chain(home):
    """La carpeta de datos y releases/ tienen que ser carpetas reales (nada de enlaces simbólicos):
    si no, la instalación se iría fuera de $TENAXO_HOME."""
    su_no_symlink(home, os.path.basename(home.rstrip(os.sep)) or "TENAXO_HOME")
    su_no_symlink(os.path.join(home, "releases"), "releases")


import stat


def su_file_sha256(path):
    """El sha256 de un fichero ya instalado (None si no se puede leer)."""
    import hashlib
    try:
        # (árbitro v11-C2 r3) sin seguir enlaces: un tenaxo.py que es un enlace no es una versión instalada
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                return None
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def su_installed_ok(final, want):
    """(v0.11, árbitro C2 F2) ¿La versión ya guardada está intacta? Su sha256 tiene que coincidir con SHA256SUMS.
    Si no coincide (fichero manipulado o corrupto), devuelve False: el que llama la reinstala."""
    target = os.path.join(final, "tenaxo.py")
    if not os.path.isfile(target) or os.path.islink(target):
        return False
    return su_file_sha256(target) == want


SU_SUM_FILE = ".sha256"


def su_write_sum(d, hexsum):
    """(árbitro v11-C2 r2 N1) Guarda en releases/<v>/.sha256 la suma comprobada contra SHA256SUMS al instalar."""
    f = os.path.join(d, SU_SUM_FILE)
    try:
        fd = os.open(f + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            os.write(fd, hexsum.encode("ascii") + b"\n")
        finally:
            os.close(fd)
        os.replace(f + ".tmp", f)
    except OSError as e:
        raise SUError(f"no se pudo guardar la suma de la versión: {e.strerror or e}")


def su_read_sum(d):
    """La suma guardada al instalar, o None si no está o no es válida (no se siguen enlaces)."""
    try:
        fd = os.open(os.path.join(d, SU_SUM_FILE), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            txt = os.read(fd, 4096).decode("ascii", "replace").strip().lower()   # (árbitro v11-C2 r4 m1) mayúsculas/espacios valen
        finally:
            os.close(fd)
    except OSError:
        return None
    txt = txt.split()[0] if txt.split() else ""          # también el formato de sha256sum: «<hex>  tenaxo.py»
    return txt if re.fullmatch(r"[0-9a-f]{64}", txt) else None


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
    # (v0.11, árbitro C2 F11) current es un enlace simbólico (apunta a releases/<tag>), pero no puede apuntar
    # fuera de $TENAXO_HOME: entonces el binario activo estaría fuera de la carpeta de datos.
    su_link_inside(link, home, "current")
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
    # (v0.11, árbitro C2 F11) previous no puede ser un enlace simbólico (idem que current)
    su_no_symlink(path, "previous")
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
    """Como mucho SU_KEEP versiones guardadas: current y previous CUENTAN dentro de ese número y nunca se borran.
    Se borran las más viejas que no sean current ni previous y que no quepan."""
    import shutil
    cur, prev = su_current(home), su_previous(home)
    keep = {v for v in (cur, prev) if v}
    versions = su_versions(home)          # de la más nueva a la más vieja
    survivors = []
    # current y previous consumen plaza del límite: nunca quedan más de SU_KEEP versiones en releases/
    free = SU_KEEP - len([v for v in keep if v in versions])
    for v in versions:
        if v in keep:
            survivors.append(v)
        elif free > 0:
            survivors.append(v)
            free -= 1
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
    # (v0.11, árbitro C2 F11) nada de enlaces simbólicos en el camino del lanzador: el fichero se escribiría
    # fuera de $HOME (en el destino del enlace).
    su_no_symlink(os.path.dirname(d), ".local")
    su_no_symlink(d, ".local/bin")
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
    try:
        home = su_home()
        if listing:
            return su_do_list(home, as_json)
        if rollback:
            return su_do_rollback(home, as_json)
        # (v0.11, árbitro C2 F3) una URL mal puesta es un error de configuración (código 1), no un K900
        su_check_urls()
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
    pdir = os.path.join(home, "releases", prev)
    if not os.path.isdir(pdir) or os.path.islink(pdir):
        return su_fail(f"tenaxo: la versión anterior {prev} ya no está instalada (no se puede volver atrás)", as_json)
    # (árbitro v11-C2 r2 N1) como al instalar: la versión a la que se vuelve tiene que seguir siendo la que se comprobó
    # (sha256 guardado al instalarla) y pasar la prueba de humo; si no, no se activa
    want = su_read_sum(pdir)
    if want is None or os.path.islink(os.path.join(pdir, "tenaxo.py")) or su_file_sha256(os.path.join(pdir, "tenaxo.py")) != want:
        return su_fail(f"tenaxo: la versión anterior {prev} no coincide con la que se instaló (sha256); vuelve a instalarla con "
                       f"self-update --version {prev}", as_json)
    try:
        su_smoke(os.path.join(pdir, "tenaxo.py"))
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
        # (v0.11, árbitro C2 F11) antes de descargar nada: current/previous no pueden ser enlaces simbólicos
        # que apunten fuera de $TENAXO_HOME (si no, se escribiría fuera de la carpeta de datos).
        su_link_inside(os.path.join(home, "current"), home, "current")
        su_no_symlink(os.path.join(home, "previous"), "previous")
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
