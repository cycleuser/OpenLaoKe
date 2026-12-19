import json
import csv

with open('orders.json') as f:
    data = json.load(f)

rows = [(r['region'], r['amount']) for r in data['orders']]

regions = {}
for region, amount in rows:
    regions[region] = regions.get(region, 0) + amount

total = {k: v for k, v in regions.items()}

sorted_regions = sorted(total.items(), key=lambda x: x[1], reverse=True)

with open('summary.csv', 'w', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['region', 'total'])
    for region, t in sorted_regions:
        writer.writerow([region, f"{t:.2f}"])

print(open('summary.csv').read())
