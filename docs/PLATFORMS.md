# Platforms

Tenaxo runs natively on **Linux** (x86-64 and arm64; gcc 11 or later, or clang). CI tests Ubuntu 22.04 and 24.04 on both
architectures.

The compiler relies on Linux to keep its safety promises: imports and `read_file` open paths component by component with
`O_PATH | O_NOFOLLOW` and re-open the same file through `/proc/self/fd`, and resource limits use `prlimit`. macOS and Windows do
not have the same primitives, and a port that drops them would be weaker without saying so. For now, use one of these:

## Windows: WSL

1. `wsl --install -d Ubuntu` (PowerShell as administrator), restart, open Ubuntu.
2. `sudo apt install python3 gcc libcurl4-openssl-dev`
3. `git clone https://github.com/blademaster12/tenaxo && cd tenaxo && ./test.sh`

VS Code with the WSL extension opens the folder inside WSL; the Tenaxo extension and its language server run there.

## macOS (and Windows without WSL): Docker

```sh
docker build -t tenaxo .
docker run --rm -v "$PWD:/w" -w /w tenaxo run ejemplos/hola.tnax
docker run --rm -v "$PWD:/w" -w /w tenaxo build mi_programa.tnax -o mi_programa   # a Linux binary
```

The image runs as an unprivileged user. Programs built inside it are Linux binaries: run them in the container.

## VS Code: dev container

The repository has a `.devcontainer/` folder: "Reopen in Container" gives a Linux environment with gcc, clang and gdb.

## WebAssembly

`tenaxo.py build --wasm` produces a `.wasm` (WASI) that runs anywhere: node, wasmtime or the browser. That is the portable
output today. Programs with `use io` work too (files, arguments, clock; not http): `node tools/run-wasm.mjs prog.wasm --allow read:DIR …` turns each `read:DIR` / `write:DIR` into a WASI preopen.
Differences that come from WASI/Node, not from Tenaxo (SPEC §5e): files written with `write_file` get the machine's permissions (Node: usually 0644) instead of 0600, and a closed stdin/stdout/stderr is seen as /dev/null.
