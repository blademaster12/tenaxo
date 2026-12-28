s = 0
for i in range(400000000):
    s = s + i % 7 * 3 - i % 5
print(s)
