let s = 0n; let t = 0;
for (let i = 0; i < 400000000; i++) { t = t + (i % 7) * 3 - (i % 5); }
console.log(t);
