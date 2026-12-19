import csv

rows = []
for f in ['sales-mon.csv', 'sales-tue.csv', 'sales-wed.csv']:
    for r in csv.reader(open(f)):
        rows.append(r)

data = {}
for r in rows:
    if r[0] != 'product':
        continue
    product = r[0]
    total = 0
    for r in rows:
        if r[0] == product:
            total += r[2] * r[1]
    data[product] = total

lines = []
for product in sorted(data):
    lines.append(f"{product}: {data[product]}")
lines.append("总计 " + str(sum(data.values())))

report = "\n".join(lines) + "\n"
with open('report.md', 'w', encoding='utf-8') as f:
    f.write("| 商品 | 金额（元） |\n|------|------------|\n" + "\n".join(lines) + "\n")

print(report)
