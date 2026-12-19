from docx import Document
from docx.shared import Pt, Inches

doc = Document()

# Add level-1 heading "Q3 Report"
doc.add_heading('Q3 Report', level=1)

# Create a 2x2 table (2 rows x 2 columns)
table = doc.add_table(rows=2, cols=2)
table.alignment = 'center'

# Header row
headers = ['Region', 'Revenue']
for col_idx, header in enumerate(headers):
    cell = table.cell(0, col_idx)
    cell.text = header

# Data row (row 1)
data_row = [['APAC', '42']]
for col_idx, value in enumerate(data_row):
    table.cell(1, col_idx).text = value

# Apply basic formatting: bold header
from docx.oxml.ns import qn
for cell in table.rows[0].cells:
    for paragraph in cell.paragraphs:
        run = paragraph.runs[0] if paragraph.runs else None
        if run:
            run.bold = True

# Save the file
doc.save('report.docx')
print('report.docx created successfully')
