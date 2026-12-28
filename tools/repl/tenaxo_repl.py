#!/usr/bin/env python3
"""Tenaxo REPL: try the language line by line.

    python3 tools/repl/tenaxo_repl.py [--tenaxo PATH] [--allow CAP]...

How it works: Tenaxo is compiled, so the REPL keeps a small program and rebuilds it after every input.
  * declarations (fn, pure fn, struct, enum, import, use io, pub ...) are kept at the top level;
  * statements (let, var, assignments, if/while/for/match, print(...)) are appended to main();
  * a bare expression `1 + 2` is shown as `print(1 + 2)` and is NOT kept (it runs once).
Only the output produced by the new input is shown (the program is deterministic: what earlier lines
printed is skipped). An input that does not compile is dropped and its error is shown; nothing else changes.
Blocks can span several lines: the REPL waits until the braces are balanced.
Commands: :help, :show (the current program), :reset, :undo, :save FILE, :quit (or Ctrl-D).
Programs that read stdin, or use `use io` with --allow, run with stdin from /dev/null.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TENAXO = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tenaxo.py")
DECL_RE = re.compile(r"^\s*(pub\s+)?(pure\s+fn|fn|struct|enum|test\s+fn)\b|^\s*(import|use)\s")
STMT_RE = re.compile(r"^\s*(let|var|if|while|for|match|return)\b|^\s*[A-Za-z_][A-Za-z0-9_]*\s*=[^=]|^\s*print\s*\(")


def depth(text):
    """Open braces/brackets/parens outside strings and comments."""
    d, i, n, s = 0, 0, len(text), False
    while i < n:
        c = text[i]
        if s:
            if c == "\\":
                i += 1
            elif c == '"':
                s = False
        elif c == '"':
            s = True
        elif c == "/" and text[i:i + 2] == "//":
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif c in "{[(":
            d += 1
        elif c in "}])":
            d -= 1
        i += 1
    return d


class Session:
    def __init__(self, tenaxo, allows):
        self.tenaxo, self.allows = tenaxo, allows
        self.decls, self.body, self.history = [], [], []
        self.dir = tempfile.mkdtemp(prefix="tenaxo-repl-")
        self.shown = 0

    def program(self, decls=None, body=None):
        decls = self.decls if decls is None else decls
        body = self.body if body is None else body
        io = any(re.match(r"^\s*use\s+io\b", d) for d in decls)
        sig = "fn main(ctx: Ctx) {" if io else "fn main() {"
        lines = [*decls, "", sig, *("    " + ln for b in body for ln in b.split("\n")), "}", ""]
        return "\n".join(lines)

    def run(self, src):
        path = os.path.join(self.dir, "repl.tnax")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src)
        cmd = [sys.executable, self.tenaxo, "run", "--fast", path]
        for a in self.allows:
            cmd += ["--allow", a]
        with open(os.devnull, "rb") as nul:
            return subprocess.run(cmd, stdin=nul, capture_output=True, timeout=300)

    def feed(self, text):
        """Returns the text to show."""
        if DECL_RE.match(text):
            decls, body, keep = self.decls + [text], self.body, True
        elif STMT_RE.match(text):
            decls, body, keep = self.decls, self.body + [text], True
        else:
            decls, body, keep = self.decls, self.body + [f"print({text.strip()})"], False
        r = self.run(self.program(decls, body))
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
        if r.returncode in (1, 2, 3, 69):       # does not compile (or cannot): drop the input
            return err.replace(os.path.join(self.dir, "repl.tnax"), "<repl>")
        new = out[self.shown:]
        if keep:
            self.history.append((list(self.decls), list(self.body), self.shown))
            self.decls, self.body = decls, body
            self.shown = len(out)
        if r.returncode != 0:
            if keep:            # a statement that fails at runtime is not kept either
                self.decls, self.body, self.shown = self.history.pop()
            return new + err
        return new

    def undo(self):
        if not self.history:
            return "nothing to undo\n"
        self.decls, self.body, self.shown = self.history.pop()
        return ""


def main(argv):
    tenaxo, allows, i = DEFAULT_TENAXO, [], 1
    while i < len(argv):
        if argv[i] == "--tenaxo" and i + 1 < len(argv):
            tenaxo, i = argv[i + 1], i + 2
        elif argv[i] == "--allow" and i + 1 < len(argv):
            allows.append(argv[i + 1])
            i += 2
        elif argv[i] in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print(f"tenaxo-repl: unknown argument {argv[i]!r}", file=sys.stderr)
            return 2
    ses = Session(tenaxo, allows)
    tty = sys.stdin.isatty()
    if tty:
        try:
            import readline  # noqa: F401  (history and line editing when available)
        except ImportError:
            pass
        print("Tenaxo REPL. :help for help, Ctrl-D to quit.")
    buf = []
    while True:
        try:
            line = input(("... " if buf else ">>> ") if tty else "")
        except EOFError:
            break
        except KeyboardInterrupt:
            buf = []
            print()
            continue
        if not buf and line.strip().startswith(":"):
            cmd, _, arg = line.strip().partition(" ")
            if cmd in (":q", ":quit", ":exit"):
                break
            if cmd == ":help":
                print(__doc__)
            elif cmd == ":show":
                print(ses.program())
            elif cmd == ":reset":
                ses = Session(tenaxo, allows)
            elif cmd == ":undo":
                sys.stdout.write(ses.undo())
            elif cmd == ":save" and arg:
                with open(arg, "w", encoding="utf-8") as fh:
                    fh.write(ses.program())
                print(f"saved {arg}")
            else:
                print(f"unknown command {cmd} (:help)")
            continue
        if not buf and not line.strip():
            continue
        buf.append(line)
        text = "\n".join(buf)
        if depth(text) > 0:
            continue
        buf = []
        try:
            sys.stdout.write(ses.feed(text))
        except subprocess.TimeoutExpired:
            print("(timed out after 300 s: input dropped)")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
