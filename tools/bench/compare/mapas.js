const m = new Map(); for (let i = 0; i < 1500000; i++) m.set(i * 7 % 1000003, i);
let s = 0; for (let i = 0; i < 1500000; i++) { const v = m.get(i); s += v !== undefined ? v : 1; }
console.log(m.size, s);
