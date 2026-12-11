"""Word 报告排版工具：在老师模板上原位替换内容。

只使用 python-docx 的公开 API，配合少量 XML 操作完成"在指定段落前插入正文/图片/表格"。
"""

from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_FONT_CN = "宋体"
BODY_FONT_EN = "Times New Roman"
CODE_FONT = "Consolas"


def set_run_font(run, size=12, bold=False, cn=BODY_FONT_CN, en=BODY_FONT_EN, color=None):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = en
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), en)
    rfonts.set(qn("w:hAnsi"), en)
    rfonts.set(qn("w:eastAsia"), cn)
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def delete_paragraph(paragraph):
    element = paragraph._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)


def delete_between(document, start_paragraph, end_paragraph):
    """删除 start 与 end 之间的所有段落（不含两端）。"""
    body = document.element.body
    started = False
    removed = 0
    for child in list(body):
        if child is start_paragraph._p:
            started = True
            continue
        if child is end_paragraph._p:
            break
        if started and child.tag == qn("w:p"):
            body.remove(child)
            removed += 1
    return removed


def find_paragraph(document, text, startswith=True):
    """按文本查找段落，找不到返回 None。"""
    for paragraph in document.paragraphs:
        content = paragraph.text.strip()
        if startswith and content.startswith(text):
            return paragraph
        if not startswith and content == text:
            return paragraph
    return None


def replace_paragraph_text(paragraph, text, size=None, bold=None, cn=BODY_FONT_CN):
    """把段落内容替换成一段文字，保留第一段的位置与对齐方式。"""
    for run in list(paragraph.runs):
        run._element.getparent().remove(run._element)
    run = paragraph.add_run(text)
    set_run_font(run, size=size or 12, bold=bool(bold), cn=cn)
    return paragraph


def insert_paragraph(anchor, document, text="", size=12, bold=False, indent=True,
                     align=None, spacing=1.5, space_before=0, space_after=0,
                     cn=BODY_FONT_CN, en=BODY_FONT_EN, color=None):
    """在 anchor 段落之前插入一个新段落，返回新段落。"""
    paragraph = document.add_paragraph()
    anchor._p.addprevious(paragraph._p)
    paragraph.style = document.styles["Body Text"] if "Body Text" in [s.name for s in document.styles] else paragraph.style
    paragraph.paragraph_format.line_spacing = spacing
    paragraph.paragraph_format.space_before = Pt(space_before)
    paragraph.paragraph_format.space_after = Pt(space_after)
    if indent:
        paragraph.paragraph_format.first_line_indent = Pt(size * 2)
    else:
        paragraph.paragraph_format.first_line_indent = Pt(0)
    if align == "center":
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "left":
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    elif align == "right":
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if text:
        run = paragraph.add_run(text)
        set_run_font(run, size=size, bold=bold, cn=cn, en=en, color=color)
    return paragraph


def insert_body(anchor, document, text, **kwargs):
    return insert_paragraph(anchor, document, text, size=12, indent=True, **kwargs)


def insert_heading(anchor, document, text, level=2):
    """二/三级标题：不加首行缩进，加粗，段前距。"""
    size = 12 if level >= 2 else 13
    paragraph = insert_paragraph(
        anchor,
        document,
        text,
        size=size,
        bold=True,
        indent=False,
        spacing=1.5,
        space_before=6,
        space_after=3,
    )
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.keep_together = True
    return paragraph


def insert_caption(anchor, document, text, size=10.5):
    paragraph = insert_paragraph(
        anchor, document, text, size=size, indent=False, align="center", spacing=1.0,
        space_before=3, space_after=6,
    )
    paragraph.paragraph_format.keep_together = True
    return paragraph


def insert_code_block(anchor, document, code, size=7.5):
    """插入等宽字体的代码块，保留换行与缩进，行距紧凑。"""
    paragraph = document.add_paragraph()
    anchor._p.addprevious(paragraph._p)
    paragraph.paragraph_format.line_spacing = 1.0
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.left_indent = Cm(0.5)
    paragraph.paragraph_format.first_line_indent = Pt(0)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lines = code.rstrip("\n").split("\n")
    previous = None
    for index, line in enumerate(lines):
        if index > 0:
            previous.add_break()
        previous = paragraph.add_run(line)
        set_run_font(previous, size=size, cn="宋体", en="Courier New")
    return paragraph


def insert_picture(anchor, document, path, width_cm=15.0, caption=None):
    """插入图片（居中），可选图题。返回图片所在段落。"""
    paragraph = document.add_paragraph()
    anchor._p.addprevious(paragraph._p)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Pt(0)
    paragraph.paragraph_format.keep_together = True
    paragraph.paragraph_format.keep_with_next = bool(caption)
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    if caption:
        insert_caption(anchor, document, caption)
    return paragraph


def insert_table(anchor, document, headers, rows, caption=None, widths_cm=None,
                 font_size=9, header_font_size=None, align_center=True):
    """在 anchor 前插入表格；返回表格对象。"""
    if caption:
        caption_paragraph = insert_caption(anchor, document, caption)
        caption_paragraph.paragraph_format.keep_with_next = True
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False if widths_cm else True

    header_row = table.rows[0]
    tr_pr = header_row._tr.get_or_add_trPr()
    tr_pr.append(tr_pr.makeelement(qn("w:tblHeader"), {}))
    header_cells = header_row.cells
    for index, text in enumerate(headers):
        cell = header_cells[index]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.first_line_indent = Pt(0)
        run = paragraph.add_run(str(text))
        set_run_font(run, size=header_font_size or font_size, bold=True)

    for row in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cell = cells[index]
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.first_line_indent = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0
            if align_center:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(str(value))
            set_run_font(run, size=font_size)

    if widths_cm:
        for row in table.rows:
            for index, width in enumerate(widths_cm):
                if index < len(row.cells):
                    row.cells[index].width = Cm(width)

    # 禁止表格行跨页拆开
    for row in table.rows:
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = tr_pr.makeelement(qn("w:cantSplit"), {})
        tr_pr.append(cant_split)

    anchor._p.addprevious(table._tbl)
    # 表格后补一个空段落，避免两张表粘在一起
    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(0)
    spacer.paragraph_format.line_spacing = 1.0
    anchor._p.addprevious(spacer._p)
    return table


def insert_page_break(anchor, document):
    from docx.enum.text import WD_BREAK

    paragraph = document.add_paragraph()
    anchor._p.addprevious(paragraph._p)
    run = paragraph.add_run()
    run.add_break(WD_BREAK.PAGE)


def paragraph_has_drawing(paragraph):
    return bool(paragraph._p.findall(".//" + qn("w:drawing")))
