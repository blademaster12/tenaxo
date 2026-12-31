# ---------------------------------------------------------------- doctor (v0.11): el equipo, ¿listo para Tenaxo?
# `tenaxo doctor` revisa la máquina y dice qué falta y cómo arreglarlo (idea de `openclaw doctor --lint`). No compila nada,
# no crea carpetas y no cambia nada: solo mira. Cada comprobación da un hallazgo con su checkId, su gravedad (ok | warning |
# error), un mensaje y, si algo falta, cómo se arregla. Código de salida: 0 si no hay errores, 1 si hay alguno (los avisos
# no cuentan). Con --json: una sola línea con "ok", "checks" y "summary".
DOCTOR_SPACE_WARN = 512 * 1024 * 1024      # menos de 512 MiB libres: aviso
DOCTOR_SPACE_ERR = 64 * 1024 * 1024        # menos de 64 MiB libres: error


def _doctor_mount(path):
    """(punto de montaje, tipo) del sistema de archivos donde está `path`: el punto de montaje más largo que lo contiene
    (/proc/mounts). (None, None) si no se puede saber."""
    try:
        target = os.path.realpath(path)
    except OSError:
        target = path
    best = None
    try:
        with open("/proc/mounts", "r", errors="replace") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mp = parts[1].replace("\\040", " ")
                if target == mp or target.startswith(mp.rstrip("/") + "/"):
                    if best is None or len(mp) > len(best[0]):
                        best = (mp, parts[2])
    except OSError:
        return None, None
    return best if best else (None, None)


def _doctor_cache_path():
    """La carpeta que usaría la caché de binarios, calculada como `_cache_dir()` pero SIN crearla: el doctor no toca nada.
    None si la caché está apagada (TENAXO_NO_CACHE) o no hay dónde ponerla (sin HOME ni XDG_CACHE_HOME)."""
    if os.environ.get("TENAXO_NO_CACHE"):
        return None
    base = os.environ.get("XDG_CACHE_HOME") or ""
    if not os.path.isabs(base):
        home = os.environ.get("HOME") or ""
        if not os.path.isabs(home):
            return None
        base = os.path.join(home, ".cache")
    return os.path.join(base, "tenaxo")


def _doctor_cc_version(path):
    """Versión de un compilador de C: `gcc -dumpfullversion` (o `-version` si no lo entiende). "" si no se puede saber."""
    for args in (["-dumpfullversion"], ["--version"]):
        try:
            r = subprocess.run([path, *args], capture_output=True, timeout=20, env=_c_env())
        except (OSError, subprocess.SubprocessError):
            return ""
        out = (r.stdout or b"").decode("utf-8", "replace").strip()
        if r.returncode == 0 and out:
            first = out.splitlines()[0].strip()
            m = re.search(r"\b(\d+\.\d+(?:\.\d+)?)\b", first)       # «Debian clang version 21.1.8 (15)» -> 21.1.8
            return m.group(1) if m else first[:80]
    return ""


def _doctor_check_cc_gcc():
    """cc/gcc: el compilador de C que Tenaxo usa por defecto (o el que diga TENAXO_CC)."""
    try:
        name = cc_name()
    except EnvProblem as e:
        return ("error", str(e), "TENAXO_CC solo admite gcc o clang: ponlo a gcc o quita la variable")
    try:
        gcc = find_gcc()
    except EnvProblem:
        return ("error", f"no se encuentra {name}: Tenaxo lo necesita para compilar",
                f"instala {name} (apt install {name})")
    ver = _doctor_cc_version(gcc)
    return ("ok", f"{name} {ver}" if ver else f"{name} está instalado", "")


def _doctor_check_cc_clang():
    """cc/clang: opcional; solo hace falta con TENAXO_CC=clang (y para --wasm, que es otra comprobación)."""
    import shutil
    clang = shutil.which("clang", path=_safe_path_var())
    if clang is None:
        return ("warning", "no se encuentra clang",
                "solo hace falta para TENAXO_CC=clang: instálalo (apt install clang) o usa TENAXO_CC=gcc")
    ver = _doctor_cc_version(clang)
    return ("ok", f"clang {ver}" if ver else "clang está instalado", "")


def _doctor_check_wasm_clang():
    """wasm/clang: para `build --wasm` hace falta clang con el destino wasm32-wasi y wasi-libc."""
    import shutil
    clang = shutil.which("clang", path=_safe_path_var())
    if clang is None:
        return ("warning", "no se encuentra clang",
                "para `build --wasm` hace falta clang: instálalo (apt install clang lld wasi-libc libclang-rt-dev-wasm32)")
    ver = _doctor_cc_version(clang)
    return ("ok", f"clang {ver}" if ver else "clang está instalado", "")


def _doctor_check_cache():
    """cache/dir: la carpeta de la caché de binarios tiene que ser privada (0700) y del usuario; si no, Tenaxo la ignora."""
    path = _doctor_cache_path()
    if path is None:
        return ("ok", "la caché de binarios está apagada (o no hay HOME)", "")
    import stat
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return ("ok", f"la caché de binarios se creará en {path}", "")
    except OSError as e:
        return ("error", f"no se puede mirar {path}: {e.strerror or e}", f"revisa los permisos de {path}")
    if stat.S_ISLNK(st.st_mode):
        return ("error", f"{path} es un enlace simbólico", "quita el enlace: la caché tiene que ser una carpeta real")
    if not stat.S_ISDIR(st.st_mode):
        return ("error", f"{path} no es una carpeta", f"quita {path}: la caché tiene que ser una carpeta")
    if st.st_uid != os.geteuid():
        return ("error", f"{path} es de otro usuario", f"borra {path}: la caché tiene que ser del usuario actual")
    if st.st_mode & 0o077:
        return ("error", f"{path} está abierta a otros (permisos {oct(st.st_mode & 0o777)[2:]})",
                f"corrige los permisos: chmod 700 {path}")
    return ("ok", f"{path} es privada", "")


def _doctor_check_tmp_ram():
    """tmp/ram: si la carpeta temporal está en RAM (tmpfs), las pruebas grandes pueden agotar la memoria."""
    import tempfile
    tmp = tempfile.gettempdir()
    fstype = _doctor_mount(tmp)[1]
    if fstype in ("tmpfs", "ramfs"):
        return ("warning", f"la carpeta temporal está en RAM ({tmp})",
                "el temporal está en RAM: pruebas grandes pueden agotar la memoria; usa TMPDIR=<carpeta en disco>")
    return ("ok", f"la carpeta temporal está en disco ({tmp})", "")


def _doctor_check_tmp_space():
    """tmp/space: espacio libre en la carpeta temporal (statvfs)."""
    import tempfile
    tmp = tempfile.gettempdir()
    try:
        st = os.statvfs(tmp)
    except OSError as e:
        return ("warning", f"no se puede saber el espacio libre de {tmp}: {e.strerror or e}", "")
    free = st.f_bavail * st.f_frsize
    mib = free // (1024 * 1024)
    if free < DOCTOR_SPACE_ERR:
        return ("error", f"quedan {mib} MiB libres en la carpeta temporal",
                "libera espacio o usa TMPDIR=<carpeta con más espacio>")
    if free < DOCTOR_SPACE_WARN:
        return ("warning", f"quedan {mib} MiB libres en la carpeta temporal",
                "libera espacio o usa TMPDIR=<carpeta con más espacio>")
    return ("ok", f"quedan {mib} MiB libres en la carpeta temporal", "")


def _doctor_check_locale():
    """locale: el idioma de los mensajes (siempre bien: solo se informa)."""
    return ("ok", f"el idioma de los mensajes es {lang()}", "")


def _doctor_check_python():
    """python: la versión de Python que ejecuta el compilador (3.10 o más)."""
    ver = "%d.%d.%d" % sys.version_info[:3]
    if sys.version_info[:2] < (3, 10):
        return ("warning", f"Python {ver} es antiguo", "usa Python 3.10 o más nuevo")
    return ("ok", f"Python {ver}", "")


def doctor_checks():
    """Todas las comprobaciones del doctor, en orden. Cada una: (checkId, severity, message, fix)."""
    out = []
    for cid, fn in (("cc/gcc", _doctor_check_cc_gcc), ("cc/clang", _doctor_check_cc_clang),
                    ("wasm/clang", _doctor_check_wasm_clang), ("cache/dir", _doctor_check_cache),
                    ("tmp/ram", _doctor_check_tmp_ram), ("tmp/space", _doctor_check_tmp_space),
                    ("locale", _doctor_check_locale), ("python", _doctor_check_python)):
        try:
            sev, msg, fix = fn()
        except Exception as e:      # una comprobación rota no debe tumbar el doctor: se dice y se sigue
            sev, msg, fix = "error", f"no se pudo comprobar ({type(e).__name__})", "repórtalo: es un fallo de Tenaxo"
        out.append({"checkId": cid, "severity": sev, "message": tr(msg), "fix": tr(fix) if fix else ""})
        if cid == "cc/gcc" and sev == "ok":
            # (v0.11) versiones del compilador con problemas conocidos (src/79_ccissues.py): solo si el compilador está
            try:
                for c in cc_doctor_checks():
                    if c["severity"] != "error":
                        out.append({**c, "message": tr(c["message"]), "fix": tr(c["fix"]) if c["fix"] else ""})
            except Exception as e:
                out.append({"checkId": "cc/known-issues", "severity": "warning",
                            "message": tr(f"no se pudo comprobar ({type(e).__name__})"), "fix": ""})
    return out


def run_doctor(flags, flag_list, allows, prog_args):
    """tenaxo doctor [--json]: revisa el equipo y dice qué falta y cómo arreglarlo. No compila ni crea nada. Salida 1 si hay
    algún error (los avisos no cuentan)."""
    as_json = "--json" in flags
    if allows or prog_args is not None:
        print("tenaxo: --allow y los argumentos no tienen efecto con `doctor`", file=sys.stderr)
        return 2
    checks = doctor_checks()
    n_err = sum(1 for c in checks if c["severity"] == "error")
    n_warn = sum(1 for c in checks if c["severity"] == "warning")
    n_ok = sum(1 for c in checks if c["severity"] == "ok")
    if as_json:
        print_json({"ok": n_err == 0, "checks": checks,
                    "summary": {"ok": n_ok, "warning": n_warn, "error": n_err}})
        return 1 if n_err else 0
    for c in checks:
        tag = {"ok": "[ok]", "warning": "[aviso]" if lang() == "es" else "[warning]", "error": "[error]"}[c["severity"]]
        line = f"{tag} {c['checkId']}: {c['message']}"
        if c["fix"]:
            line += f" — {c['fix']}"
        print(line)
    return 1 if n_err else 0
