let p = []; for (let i = 0; i < 2000000; i++) p.push(String(i % 10)); const t = p.join("");
console.log(t.length, t.split("5").length, t.toUpperCase().length, t.split("12").join("x").length);
