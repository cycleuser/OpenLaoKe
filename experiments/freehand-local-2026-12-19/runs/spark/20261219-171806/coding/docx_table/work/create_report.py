from docx import Document

doc = Document()
doc.add_heading('Q3 Report', level=1)
table = doc.add_table(rows=2, cols=2)
table.style = 'Table Grid'
table.rows[0].cells[0].text = 'Region'
table.rows[0].cells[1].text = 'Revenue'
table.rows[1].cells[0].text = 'APAC'
table.rows[1].cells[1].text = '42'
doc.save('report.docx')
print('saved')
