import csv
from openpyxl import Workbook

rows = []
with open('receipts.csv', 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        rows.append((row['category'], float(row['amount'])))

wb = Workbook()
ws = wb.active
ws.title = 'Budget'

# Column 1: category, Column 2: total amount
ws.append(['类别', '合计金额'])
for category, amount in rows:
    ws.append([category, amount])

# Last row: 总计 and total
total_amount = sum(a for _, a in rows)
ws.append(['总计', total_amount])

wb.save('budget.xlsx')
print('saved')
print('total:', total_amount)
