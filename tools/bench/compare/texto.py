t = "".join(str(i % 10) for i in range(2000000))
print(len(t), len(t.split("5")), len(t.upper()), len(t.replace("12", "x")))
