const xs = []; for (let i = 0; i < 8000000; i++) xs.push(i * 3 % 1000);
const ys = xs.map(x => x * 2); const zs = ys.filter(x => x % 3 === 0);
console.log(zs.length, zs.reduce((a, b) => a + b, 0)); console.log([...xs].sort((a, b) => a - b).length);
