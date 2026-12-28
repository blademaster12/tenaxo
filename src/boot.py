def _boot(g):
    """(v0.5) Arranque rápido. Python no guarda compilado el archivo que se ejecuta (`python3 tenaxo.py`): sin esto, cada orden
    compila otra vez las ~9.000 líneas del compilador (~90 ms, más que todo lo demás de un `check`). El código va en _TENAXO_SRC (un
    solo literal: leerlo no cuesta casi nada) y su compilación se guarda en ~/.cache/tenaxo-py/ (o $XDG_CACHE_HOME), con la misma
    regla que la caché de binarios: carpeta del usuario 0700, archivo regular suyo que nadie más puede escribir. La clave es el
    sha256 del código, la versión de Python y la ruta de tenaxo.py: otro tenaxo.py u otro Python no la reutilizan. Sin caché
    (TENAXO_NO_PYCACHE=1, sin HOME, carpeta ajena) se compila como siempre. Las líneas de una traza son las de este archivo."""
    import marshal, os as _os
    src, code, path, d = _TENAXO_SRC, None, None, None
    env = _os.environ
    if not env.get("TENAXO_NO_PYCACHE"):
        base = env.get("XDG_CACHE_HOME") or ""
        if not _os.path.isabs(base):
            home = env.get("HOME") or ""
            base = _os.path.join(home, ".cache") if _os.path.isabs(home) else ""
        if base:
            import hashlib, importlib.util, stat
            h = hashlib.sha256()
            for part in ("1", sys.version, importlib.util.MAGIC_NUMBER.hex(), _os.path.realpath(__file__), str(_TENAXO_LINE)):
                h.update(part.encode("utf-8", "surrogateescape") + b"\0")
            h.update(src.encode("utf-8", "surrogateescape"))
            d = _os.path.join(base, "tenaxo-py")
            path = _os.path.join(d, h.hexdigest())
            try:
                fd = _os.open(path, _os.O_RDONLY | _os.O_NOFOLLOW | _os.O_CLOEXEC)
                try:
                    st, dst = _os.fstat(fd), _os.lstat(d)
                    if (stat.S_ISREG(st.st_mode) and st.st_uid == _os.geteuid() and not st.st_mode & 0o022 and stat.S_ISDIR(dst.st_mode)
                            and dst.st_uid == _os.geteuid() and not dst.st_mode & 0o077):
                        data = b""
                        while len(data) < st.st_size:
                            b = _os.read(fd, st.st_size - len(data))
                            if not b:
                                break
                            data += b
                        code = marshal.loads(data)
                finally:
                    _os.close(fd)
            except (OSError, ValueError, EOFError, TypeError):
                code = None
    if code is None:
        code = compile("\n" * (_TENAXO_LINE - 2) + src, __file__, "exec", dont_inherit=True)
        if path:
            tmp = None
            try:
                import stat
                _os.makedirs(d, mode=0o700, exist_ok=True)
                dst = _os.lstat(d)
                if stat.S_ISDIR(dst.st_mode) and dst.st_uid == _os.geteuid() and not dst.st_mode & 0o077:
                    tmp = _os.path.join(d, ".w.%d.%s" % (_os.getpid(), _os.urandom(6).hex()))
                    fd = _os.open(tmp, _os.O_WRONLY | _os.O_CREAT | _os.O_EXCL | _os.O_NOFOLLOW | _os.O_CLOEXEC, 0o600)
                    try:
                        data = marshal.dumps(code)
                        while data:
                            data = data[_os.write(fd, data):]
                    finally:
                        _os.close(fd)
                    _os.replace(tmp, path)
                    tmp = None
                    old = sorted((e.stat(follow_symlinks=False).st_mtime, e.path) for e in _os.scandir(d)
                                 if e.is_file(follow_symlinks=False) and not e.name.startswith("."))
                    for _, p_ in old[:-16]:     # se guardan las 16 más recientes (varias versiones de tenaxo.py a la vez)
                        if p_ != path:
                            _os.unlink(p_)
            except OSError:
                if tmp:
                    try:
                        _os.unlink(tmp)
                    except OSError:
                        pass
    exec(code, g)
