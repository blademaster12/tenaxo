#!/usr/bin/env python3
# Test for the Tenaxo LSP server. Run from /root/kilo-work/v04:
#   python3 tools/lsp/test_lsp.py

import json
import os
import subprocess
import sys
import time
from unittest.mock import patch

from tenaxo_lsp import format_text

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tenaxo_lsp.py")

_id = 0


def fail(msg: str):
    print(f"FAIL: {msg}")
    sys.exit(1)


def uri(rel: str) -> str:
    return "file://" + os.path.join(ROOT, rel)


def read_message(stream) -> dict:
    # Read headers
    headers = {}
    while True:
        line = stream.readline()
        if not line:
            fail("server closed while reading headers")
        line = line.decode("ascii", "replace").strip()
        if not line:
            if headers:
                break
            continue
        if not line:
            continue
        k, _, v = line.partition(":")
        headers[k.strip().lower()] = v.strip()
    length = int(headers["content-length"])
    body = stream.read(length)
    return json.loads(body.decode("utf-8"))


def send(proc, method: str, params=None, id=None):
    global _id
    if id is None:
        _id += 1
        id = _id
    msg = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        msg["params"] = params
    payload = json.dumps(msg).encode("utf-8")
    proc.stdin.write(
        f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii") + payload
    )
    proc.stdin.flush()
    return id


def notify(proc, method: str, params=None):
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    payload = json.dumps(msg).encode("utf-8")
    proc.stdin.write(
        f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii") + payload
    )
    proc.stdin.flush()


def wait_response(proc, id, timeout=30) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        msg = read_message(proc.stdout)
        if msg.get("id") == id:
            return msg
    fail(f"timeout waiting for response to id {id}")


def wait_diagnostics(proc, uri, timeout=30) -> list:
    deadline = time.time() + timeout
    while time.time() < deadline:
        msg = read_message(proc.stdout)
        if (
            msg.get("method") == "textDocument/publishDiagnostics"
            and msg.get("params", {}).get("uri") == uri
        ):
            return msg["params"]["diagnostics"]
    fail(f"timeout waiting for diagnostics of {uri}")


def check_edit(edits, end, expected_text):
    expected = [{"range": {"start": {"line": 0, "character": 0}, "end": end},
                 "newText": expected_text}]
    if edits != expected:
        fail(f"unexpected formatting edit: {edits!r}, expected {expected!r}")


def check_format_range_edges():
    # Mock only the formatter response to exercise EOF independently of syntax.
    cases = [
        ("", 0, 0),
        ("a\r", 1, 0),
        ("a\r\nb\rc\n😀", 3, 2),
        ("a\r\n", 1, 0),
        ("a\u2028b\u2029😀", 0, 6),  # Unicode separators aren't LSP line endings.
        ("é😀", 0, 3),
    ]
    with patch("tenaxo_lsp.run_compiler", return_value=subprocess.CompletedProcess(
            [], 0, stdout="formatted\n", stderr="")):
        for source, line, character in cases:
            check_edit(format_text(source), {"line": line, "character": character}, "formatted\n")
    with patch("tenaxo_lsp.run_compiler", return_value=subprocess.CompletedProcess(
            [], 1, stdout="", stderr="format error")):
        if format_text("invalid") != []:
            fail("failed formatter should return no edits")


def main() -> int:
    check_format_range_edges()
    env = dict(os.environ)
    env.pop("TENAXO", None)  # exercise the default compiler path
    proc = subprocess.Popen(
        [sys.executable, SERVER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=ROOT,
        env=env,
    )
    try:
        # initialize
        msg = send(proc, "initialize", {"rootUri": uri("")})
        resp = wait_response(proc, msg)
        caps = resp.get("result", {}).get("capabilities", {})
        assert caps.get("documentFormattingProvider"), "formatting capability missing"
        assert caps.get("documentSymbolProvider"), "symbol capability missing"
        notify(proc, "initialized", {})

        # didOpen hola.tnax -> no diagnostics
        u = uri("ejemplos/hola.tnax")
        with open(os.path.join(ROOT, "ejemplos/hola.tnax"), encoding="utf-8") as fh:
            text = fh.read()
        notify(
            proc,
            "textDocument/didOpen",
            {"textDocument": {"uri": u, "languageId": "tenaxo", "version": 1, "text": text}},
        )
        diags = wait_diagnostics(proc, u)
        if diags:
            fail(f"expected no diagnostics for hola.tnax, got {diags}")

        # didOpen K013_main_pure.tnax -> one diagnostic K013 at line 0
        u2 = uri("tests/errores/K013_main_pure.tnax")
        with open(
            os.path.join(ROOT, "tests/errores/K013_main_pure.tnax"), encoding="utf-8"
        ) as fh:
            text2 = fh.read()
        notify(
            proc,
            "textDocument/didOpen",
            {"textDocument": {"uri": u2, "languageId": "tenaxo", "version": 1, "text": text2}},
        )
        diags = wait_diagnostics(proc, u2)
        if len(diags) != 1 or str(diags[0].get("code")) != "K013":
            fail(f"expected one K013 diagnostic, got {diags}")
        if diags[0]["range"]["start"]["line"] != 0:
            fail(f"expected line 0, got {diags[0]['range']['start']}")

        # documentSymbol hola.tnax -> at least a 'main' symbol
        msg = send(
            proc, "textDocument/documentSymbol", {"textDocument": {"uri": u}}
        )
        resp = wait_response(proc, msg)
        symbols = resp.get("result") or []
        if not any(s.get("name") == "main" for s in symbols):
            fail(f"expected a 'main' symbol, got {symbols}")

        # formatting pruebas.tnax -> text equal to the original file
        uf = uri("ejemplos/pruebas.tnax")
        with open(os.path.join(ROOT, "ejemplos/pruebas.tnax"), encoding="utf-8") as fh:
            fmt_text = fh.read()
        notify(
            proc,
            "textDocument/didOpen",
            {"textDocument": {"uri": uf, "languageId": "tenaxo", "version": 1, "text": fmt_text}},
        )
        wait_diagnostics(proc, uf)  # consume diagnostics notification
        msg = send(proc, "textDocument/formatting", {"textDocument": {"uri": uf}})
        resp = wait_response(proc, msg)
        check_edit(resp.get("result"), {"line": fmt_text.count("\n"), "character": 0}, fmt_text)

        # Format unsaved buffers, rather than the on-disk version of hola.tnax.
        # The existing formatted example has three lines, ending in a newline.
        without_newline = text.rstrip("\n")
        emoji_comment = without_newline + "  // 😀"
        cases = [
            (without_newline, 2, 1, text),
            (text, 3, 0, text),
            (text.replace("\n", "\r\n"), 3, 0, text),
            (emoji_comment, 2, 8, emoji_comment + "\n"),
        ]
        for version, (source, line, character, expected_text) in enumerate(cases, 2):
            notify(proc, "textDocument/didChange", {
                "textDocument": {"uri": u, "version": version},
                "contentChanges": [{"text": source}],
            })
            msg = send(proc, "textDocument/formatting", {"textDocument": {"uri": u}})
            resp = wait_response(proc, msg)
            check_edit(resp.get("result"), {"line": line, "character": character}, expected_text)

        # unknown method -> -32601
        msg = send(proc, "invented/nonexistentMethod")
        resp = wait_response(proc, msg)
        if resp.get("error", {}).get("code") != -32601:
            fail(f"expected -32601, got {resp}")

        # shutdown / exit -> clean exit code 0
        msg = send(proc, "shutdown")
        wait_response(proc, msg)
        notify(proc, "exit")
        code = proc.wait(timeout=10)
        if code != 0:
            fail(f"expected exit code 0, got {code}")

        print("LSP OK")
        return 0
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.stderr.close()
        proc.stdin.close()
        if proc.poll() is None:
            proc.wait(timeout=5)


if __name__ == "__main__":
    sys.exit(main())
