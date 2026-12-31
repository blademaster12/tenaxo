# ---------------------------------------------------------------- (v0.11) avisos de versiones de compilador de C
# Tabla de compiladores de C con problemas conocidos. NO es una lista de CVEs: son cosas que este proyecto sabe de su propio
# compilador y que están escritas en sus propios archivos. Cada entrada dice de dónde sale (comentario).
#
# La idea (como la de OpenClaw con las versiones de Node): separar la versión MÍNIMA (por debajo no se puede ni intentar) de la
# recomendada (la más vieja que la CI prueba). Aquí la mínima sale de docs/PLATFORMS.md («gcc 11 or later, or clang») y la
# recomendada de la CI (.github/workflows/ci.yml: gcc 11, 13 y 14 en x86-64; gcc 13 en arm64; clang en Ubuntu 24.04).
#
# Un aviso NUNCA cambia el código de salida ni el C generado: solo escribe una línea en stderr.

# (v0.11) Problemas conocidos por versión de compilador.
#
# «below» (mayor, menor, parche) es el LÍMITE SUPERIOR EXCLUSIVO del problema: afecta a las versiones POR DEBAJO de esa
# (si el problema empieza en la 13 y se arregla en la 16, «below» es (16, 0, 0)). «fixedIn» es la versión en la que deja de
# aparecer; si es None, no hay arreglo conocido. «arch» (opcional) acota el aviso a una arquitectura: None = todas.
#
# Fuentes (todo está escrito en el propio repositorio; no hay CVEs inventados):
#   - docs/PLATFORMS.md:3 — «gcc 11 or later, or clang»: por debajo de gcc 11 no está soportado (y es la versión mínima).
#   - SPEC.md:94 y docs/SPEC.en.md:94 — con gcc, la recursión mutua es llamada de cola solo si el optimizador la hace; «gcc 13 en
#     arm64 no la hace»: ahí la recursión mutua de 10^6 niveles da «desbordamiento de pila»; «usa clang o gcc 15+».
#   - CHANGELOG.md:75 — «it works with gcc 11-16 on x86-64, clang (musttail) and WebAssembly (#10). Still not on arm64 with gcc 13
#     or 14» → en arm64 el problema llega hasta gcc 15 (exclusive) y lo arregla gcc 15.#   - .github/workflows/full.yml:24 — «Con gcc 13-15 la recursión mutua con structs cedidos no es llamada de cola (SPEC §5)» →
#     con gcc 13, 14 y 15 el optimizador no hace la llamada de cola mutua con structs cedidos (lo arregla gcc 16).
#   - src/40_c_runtime.py:66-71 — con clang la llamada lleva `musttail`; el `musttail` de gcc falla con ASan («su musttail falla
#     con ASan»): la decide su optimizador.
#   - src/30_checker_codegen.py:2454 — «es una llamada de cola real con gcc 11-16 y clang»: gcc 11 es la más vieja documentada.
CC_ISSUES = [
    {"cc": "gcc", "below": (11, 0, 0), "risk": "este proyecto solo admite gcc 11 o posterior",
     "fixedIn": (11, 0, 0), "build": True,     # (v0.11) el único que avisa al compilar; los demás, solo en `tenaxo doctor`
     "src": "docs/PLATFORMS.md:3"},
    {"cc": "gcc", "below": (15, 0, 0), "arch": "arm64",
     "risk": "en arm64 la recursión mutua (con structs cedidos a la llamada) no es llamada de cola: con 10^6 niveles la pila "
             "desborda; usa clang o gcc 15 o posterior",
     "fixedIn": (15, 0, 0),
     "src": "SPEC.md:94 y CHANGELOG.md:75"},
    {"cc": "gcc", "below": (16, 0, 0),
     "risk": "la recursión mutua con structs cedidos a la llamada no es llamada de cola (la decide el optimizador): con 10^6 "
             "niveles la pila desborda; usa clang",
     "fixedIn": (16, 0, 0),
     "src": ".github/workflows/full.yml:24 y CHANGELOG.md:75"},
]

# (v0.11) Versión mínima (por debajo no se soporta) y recomendada (la más vieja que la CI prueba) de cada compilador.
# La mínima sale de la documentación del proyecto; la recomendada, de lo que la CI ejecuta de verdad.
CC_MINIMUM = {"gcc": (11, 0, 0), "clang": None}
CC_RECOMMENDED = {"gcc": (13, 0, 0), "clang": None}      # CI: gcc 11, 13 y 14 en x86-64 (.github/workflows/ci.yml:19-23)

# (v0.11) Plantilla del aviso (traducible): «aviso: gcc 13.2.0: <riesgo> (arreglado en gcc 15)».
CC_WARN_TMPL = "aviso: {0} {1}: {2} (arreglado en {0} {3})"
CC_WARN_TMPL_NOFIX = "aviso: {0} {1}: {2}"


# (v0.11) Versión del compilador: se lee una vez por proceso (un solo hijo más).
_CC_VER_CACHE = {}


def cc_version(cc_path):
    """Versión de un compilador de C como (mayor, menor, parche), o None si no se puede saber.

    gcc: `-dumpfullversion` (devuelve «13.2.0»). clang: `--version` (la primera línea trae «clang version 21.1.8»).
    Con un plazo de 10 s: si el compilador se cuelga o no existe, None (nunca rompe la compilación)."""
    if not cc_path:
        return None
    if cc_path in _CC_VER_CACHE:
        return _CC_VER_CACHE[cc_path]
    name = os.path.basename(cc_path)
    # gcc: `-dumpfullversion` («13.2.0»). clang: `--version» («clang version 21.1.8»). Si el que se pide no lo entiende, se
    # prueba el otro: un compilador con otro nombre nunca rompe la compilación por esto.
    arglists = [["--version"], ["-dumpfullversion"]] if "clang" in name else [["-dumpfullversion"], ["--version"]]
    for args in arglists:
        try:
            p = subprocess.run([cc_path, *args], capture_output=True, timeout=10)
            out = p.stdout + p.stderr
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", out.decode("utf-8", "replace"))
        if m:
            ver = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
            _CC_VER_CACHE[cc_path] = ver
            return ver
    _CC_VER_CACHE[cc_path] = None
    return None


def cc_known_issues(name, ver):
    """Problemas conocidos del compilador `name` en la versión `ver`: lista de dicts (copias de CC_ISSUES con la versión
    añadida). Solo los que aplican a esa versión y a esta arquitectura. `ver` None (no se sabe la versión) → []."""
    if not name or not ver:
        return []
    ver = tuple(ver) + (0,) * (3 - len(ver))
    arch = _cc_arch()
    minimum = CC_MINIMUM.get(name)
    out = []
    for iss in CC_ISSUES:
        if iss["cc"] != name:
            continue
        a = iss.get("arch")
        if a and a != arch:
            continue
        if ver >= tuple(iss["below"]):
            continue           # el problema es de las versiones por debajo de `below`
        fixed = iss.get("fixedIn")
        if fixed and ver >= tuple(fixed):
            continue
        # por debajo de la versión mínima solo se dice eso (un compilador no soportado no necesita más avisos)
        if minimum and ver < tuple(minimum) and tuple(iss["below"]) != tuple(minimum):
            continue
        out.append({**iss, "version": ver})
    return out


def _cc_arch():
    """Arquitectura de la máquina: «arm64» o None (lo demás)."""
    try:
        m = os.uname().machine
    except (AttributeError, OSError):
        return None
    return "arm64" if m in ("aarch64", "arm64") else None


def _cc_ver_text(ver, full=True):
    """Versión como texto: «13.2.0» (full) o «15» si el parche es 0 y «15.1» si lo es (full=False)."""
    t = tuple(ver) + (0,) * (3 - len(ver))
    if full:
        return ".".join(str(x) for x in t)
    s = str(t[0])
    if t[1]:
        s += "." + str(t[1])
        if t[2]:
            s += "." + str(t[2])
    return s


def cc_issue_text(name, ver, iss):
    """Texto del aviso de un problema conocido: «gcc 13.2.0: <riesgo> (arreglado en gcc 16)». Traducible."""
    vs = _cc_ver_text(ver)
    risk = tr(iss.get("risk", ""))
    fixed = iss.get("fixedIn")
    if fixed:
        return tr(CC_WARN_TMPL).format(name, vs, risk, _cc_ver_text(fixed, full=False))
    return tr(CC_WARN_TMPL_NOFIX).format(name, vs, risk)


def cc_warn_marker(name, ver):
    """Nombre del marcador en la carpeta de caché: una vez por versión de compilador."""
    return "ccwarn-%s-%s" % (name, ".".join(str(x) for x in ver))


def cc_warn_once(name, ver, issues):
    """Escribe el aviso de los problemas conocidos en stderr, UNA vez por versión de compilador.

    El marcador va en la carpeta de caché (_cache_dir): si no se puede escribir (o si TENAXO_NO_CACHE=1), el aviso sale siempre.
    Nunca cambia el código de salida ni el C generado: solo escribe en stderr."""
    if not issues:
        return False
    cdir = _cache_dir()
    marker = None
    if cdir:
        marker = os.path.join(cdir, cc_warn_marker(name, ver))
        if os.path.exists(marker):
            return False        # ya se avisó de esta versión
    for iss in issues:
        print(cc_issue_text(name, ver, iss), file=sys.stderr)
    if cdir and marker:
        try:
            fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            os.close(fd)
        except OSError:
            pass        # no se pudo marcar: se avisará otra vez (mejor que perder el aviso)
    return True


def _cc_version_cached(path):
    """cc_version(path) recordada en la caché (`ccver-<huella>`, huella = ruta real + tamaño + fecha del ejecutable): así cada
    compilación no lanza un proceso más para preguntar la versión. Sin caché (TENAXO_NO_CACHE=1 o no se puede escribir), se
    pregunta cada vez."""
    import hashlib
    try:
        real = os.path.realpath(path)
        st = os.stat(real)
        key = hashlib.sha256(f"{real}\0{st.st_size}\0{st.st_mtime_ns}\0{st.st_ino}".encode()).hexdigest()[:24]
    except (OSError, TypeError, ValueError):
        return cc_version(path)
    cdir = _cache_dir()
    f = os.path.join(cdir, "ccver-" + key) if cdir else None
    if f:
        try:
            fd = os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                txt = os.read(fd, 64).decode("ascii")
            finally:
                os.close(fd)
            if re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", txt):
                return tuple(int(x) for x in txt.split("."))
        except (OSError, UnicodeDecodeError):
            pass
    ver = cc_version(path)
    if f and ver:
        try:
            tmp = f + ".%d" % os.getpid()
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            try:
                os.write(fd, ".".join(str(x) for x in ver).encode())
            finally:
                os.close(fd)
            os.replace(tmp, f)
        except OSError:
            pass
    return ver


def cc_warn_now(path=None):
    """Avisa de los problemas conocidos del compilador que se va a usar (si los hay). Nunca falla."""
    try:
        name = cc_name()
        path = path or find_gcc()
        ver = _cc_version_cached(path)
        issues = [i for i in cc_known_issues(name, ver) if i.get("build")]
        if issues:
            cc_warn_once(name, ver, issues)
    except (EnvProblem, OSError):
        pass        # si no hay compilador, lo dirá el propio `tenaxo`


def cc_doctor_checks():
    """Hallazgos para `tenaxo doctor` (el coordinator los engancha): lista de dicts con checkId, severity, message y fix.

    Aquí solo los problemas conocidos de la VERSIÓN del compilador: no comprueba que gcc exista ni que el programa compile."""
    out = []
    try:
        name = cc_name()
        path = find_gcc()
    except EnvProblem as e:
        out.append({"checkId": "cc/known-issues", "severity": "error",
                    "message": f"no se encuentra el compilador de C: {e}",
                    "fix": "instala gcc o clang (p. ej. apt install gcc) y pon su carpeta en PATH"})
        return out
    ver = cc_version(path)
    if ver is None:
        out.append({"checkId": "cc/known-issues", "severity": "warning",
                    "message": f"no se ha podido saber la versión de {name}",
                    "fix": f"comprueba la versión a mano: {name} --version"})
        return out
    for iss in cc_known_issues(name, ver):
        fixed = iss.get("fixedIn")
        out.append({"checkId": "cc/known-issues", "severity": "warning",
                    "message": cc_issue_text(name, ver, iss),
                    "fix": (f"actualiza a {name} {_cc_ver_text(fixed, full=False)} o posterior" if fixed
                            else "usa otra versión del compilador")})
    if not out:
        out.append({"checkId": "cc/known-issues", "severity": "ok",
                    "message": f"{name} {_cc_ver_text(ver)}: sin problemas conocidos", "fix": ""})
    return out
