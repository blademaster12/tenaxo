xs = [i * 3 % 1000 for i in range(8000000)]
ys = [x * 2 for x in xs]
zs = [y for y in ys if y % 3 == 0]
print(len(zs), sum(zs))
print(len(sorted(xs)))
