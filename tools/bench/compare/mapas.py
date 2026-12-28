m = {}
for i in range(1500000):
    m[i * 7 % 1000003] = i
s = 0
for i in range(1500000):
    v = m.get(i)
    s += v if v is not None else 1
print(len(m), s)
