// Run a program built with `tenaxo.py build x.tnax --wasm` under Node's WASI:
//   node tools/run-wasm.mjs x.wasm [--allow CAP]... [-- ARGS...]
// Same flags as the native binary. Each `--allow read:DIR` / `write:DIR` becomes a WASI preopen (the program can only reach
// files inside it; the WASI machine enforces it) and is passed to the program as /tenaxo-read or /tenaxo-write.
// stdin, stdout and stderr are the process's own. A WebAssembly trap (for example a stack overflow, which hits the
// start of memory because the stack comes first) exits with code 70, like a Tenaxo runtime error.
import { readFile } from 'node:fs/promises';
import { WASI } from 'node:wasi';
import process from 'node:process';

const file = process.argv[2];
if (!file) {
  process.stderr.write('usage: node run-wasm.mjs program.wasm [--allow CAP]... [-- ARGS...]\n');
  process.exit(2);
}
const rest = process.argv.slice(3);
const args = [file];
const preopens = {};
let progArgs = false;
for (let i = 0; i < rest.length; i++) {
  let a = rest[i];
  if (progArgs || a === '--') { progArgs = true; args.push(a); continue; }
  let v = null;
  if (a === '--allow' && i + 1 < rest.length) { v = rest[++i]; }
  else if (a.startsWith('--allow=')) { v = a.slice(8); }
  if (v !== null && /^(read|write):./.test(v)) {
    const kind = v.startsWith('read:') ? 'read' : 'write';
    const guest = `/tenaxo-${kind}`;
    preopens[guest] = v.slice(kind.length + 1);
    args.push('--allow', `${kind}:${guest}`);
  } else if (v !== null) {
    args.push('--allow', v);
  } else {
    args.push(a);
  }
}
const wasi = new WASI({ version: 'preview1', args, env: {}, preopens, returnOnExit: true });
const mod = await WebAssembly.compile(await readFile(file));
const inst = await WebAssembly.instantiate(mod, wasi.getImportObject());
let code;
try {
  code = wasi.start(inst);
} catch (e) {
  process.stderr.write(`tenaxo: error: la máquina WebAssembly se detuvo (${e.message})\n`);
  process.exit(70);
}
process.exitCode = code;
