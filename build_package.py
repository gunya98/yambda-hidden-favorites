from pathlib import Path
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

root = Path(__file__).parent
document = Document()
section = document.sections[0]
section.page_width = Inches(8.5)
section.page_height = Inches(11)
section.top_margin = section.bottom_margin = Inches(0.7)
section.left_margin = section.right_margin = Inches(0.75)
for name in ['Normal', 'Title', 'Heading 1', 'Heading 2']:
    style = document.styles[name]
    style.font.name = 'Arial'
    style.font.color.rgb = RGBColor(0, 0, 0)
document.styles['Normal'].font.size = Pt(10)
document.styles['Normal'].paragraph_format.space_after = Pt(6)
document.styles['Normal'].paragraph_format.line_spacing = 1.08
document.styles['Title'].font.size = Pt(25)
document.styles['Heading 1'].font.size = Pt(16)
for style in document.styles:
    for border in list(style.element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
document.add_paragraph('Рабочее ТЗ команды Скрытые любимчики', 'Title')
document.add_paragraph('Дататон Yambda   •   1 декабря 2026 года')
lines = (root / 'work_package.txt').read_text().splitlines()
index = 0
in_prompt = False
while index < len(lines):
    line = lines[index]
    if line.startswith('```'):
        in_prompt = not in_prompt
        index += 1
        continue
    if line.startswith('# '):
        paragraph = document.add_paragraph(line[2:], 'Heading 1')
        if line.startswith(('# 13 ', '# 14 ', '# 15 ')):
            paragraph.paragraph_format.page_break_before = True
    elif line.startswith('|'):
        rows = []
        while index < len(lines) and lines[index].startswith('|'):
            cells = [cell.strip() for cell in lines[index].strip('|').split('|')]
            if not all(set(cell) <= set('-: ') for cell in cells):
                rows.append(cells)
            index += 1
        table = document.add_table(rows=0, cols=len(rows[0]))
        table.style = 'Table Grid'
        for row_number, values in enumerate(rows):
            cells = table.add_row().cells
            no_split = OxmlElement('w:cantSplit')
            table.rows[-1]._tr.get_or_add_trPr().append(no_split)
            for cell, value in zip(cells, values):
                cell.text = value
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.space_after = Pt(5)
                    paragraph.paragraph_format.space_before = Pt(4)
                    for run in paragraph.runs:
                        run.font.size = Pt(9)
                        run.bold = row_number == 0
                if row_number == 0:
                    shade = OxmlElement('w:shd')
                    shade.set(qn('w:fill'), 'E8EEF4')
                    cell._tc.get_or_add_tcPr().append(shade)
            if row_number == 0:
                repeat = OxmlElement('w:tblHeader')
                table.rows[-1]._tr.get_or_add_trPr().append(repeat)
        document.add_paragraph()
        continue
    elif line.strip():
        line = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'\1: \2', line)
        paragraph = document.add_paragraph()
        chunks = line.split('**')
        for chunk_number, chunk in enumerate(chunks):
            run = paragraph.add_run(chunk)
            run.bold = chunk_number % 2 == 1
        if in_prompt:
            paragraph.paragraph_format.space_after = Pt(8)
    index += 1
footer = section.footer.paragraphs[0]
footer.alignment = 2
field = OxmlElement('w:fldSimple')
field.set(qn('w:instr'), 'PAGE')
footer._p.append(field)
document.save(root / 'Скрытые любимчики — рабочее ТЗ.docx')
for number in range(1, 4):
    marker = f'# {12 + number} '
    start = next(position for position, line in enumerate(lines) if line.startswith(marker))
    content = '\n'.join(lines[start:]).split('```text', 1)[1].split('```', 1)[0].strip()
    (root / f'Промпт участника {number}.txt').write_text(content)
