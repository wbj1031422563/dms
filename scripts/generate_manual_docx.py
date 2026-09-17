# -*- coding: utf-8 -*-
'''生成 智能门户操作手册 docx，含封面 + Word 自动目录 + 公文格式'''

import os, re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
from lxml import etree

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs')
SRC = os.path.join(OUTPUT_DIR, '智能门户操作手册.md')

FONT_TITLE = '方正小标宋简体'
FONT_BODY  = '仿宋'
FONT_HEAD  = '黑体'
FONT_SUB   = '楷体'

SZ0 = Pt(22)   # 二号
SZ1 = Pt(18)   # 小二号 章标题
SZ2 = Pt(16)   # 三号 节标题
SZ3 = Pt(14)   # 四号 正文
SZ4 = Pt(12)   # 小四号 表格

# ─── helpers ───────────────────────────────────────────────

def _run(p, text, font, size, bold=False, color=None, align=None):
    if align: p.alignment = align
    run = p.add_run(text)
    run.font.size = size
    run.font.name = font
    run.bold = bold
    run._element.rPr.rFonts.set(qn('w:eastAsia'), font)
    if color: run.font.color.rgb = color
    return run


def _set_heading_style(doc, p, level):
    '''给段落设置 Word 内置标题样式, 供 TOC 自动识别'''
    style_name = f'Heading {level}'
    try:
        p.style = doc.styles[style_name]
    except KeyError:
        pass


def _add_title_page(doc):
    '''封面'''
    for _ in range(6):
        doc.add_paragraph()
    p = doc.add_paragraph()
    _run(p, '智能门户', FONT_TITLE, Pt(36), align=WD_ALIGN_PARAGRAPH.CENTER)
    p = doc.add_paragraph()
    _run(p, '操作手册', FONT_TITLE, Pt(36), align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    p = doc.add_paragraph()
    _run(p, 'V1.0', FONT_BODY, SZ2, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    p = doc.add_paragraph()
    _run(p, '收获机械研究院', FONT_BODY, SZ2, align=WD_ALIGN_PARAGRAPH.CENTER)
    p = doc.add_paragraph()
    _run(p, '2026年7月', FONT_BODY, SZ2, align=WD_ALIGN_PARAGRAPH.CENTER)
    # 分节符（新页），便于封面/目录/正文分别设置页码
    _add_section_break(doc)
    # 目录页页脚设为罗马数字
    # （简化为仅分页，页码在 Word 中手动设置）


def _add_section_break(doc):
    '''插入分节符（下一页）'''
    new_section = doc.add_section()
    # Copy page dimensions from previous section
    last = doc.sections[-2]
    new_section.top_margin = last.top_margin
    new_section.bottom_margin = last.bottom_margin
    new_section.left_margin = last.left_margin
    new_section.right_margin = last.right_margin


def _add_toc(doc):
    '''插入 Word TOC 域，打开文档后右键 → 更新域 即可生成页码'''
    # 标题 "目  录"
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run(p, '目  录', FONT_TITLE, SZ0)
    p.paragraph_format.space_after = Pt(12)

    # 提示文字
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run(p, '（打开文档后，右键点击下方目录区域 → 更新域 → 更新整个目录）',
         FONT_BODY, Pt(10.5), color=RGBColor(0x99, 0x99, 0x99))
    p.paragraph_format.space_after = Pt(6)

    # ── TOC 域 ──
    para = doc.add_paragraph()
    run = para.add_run()
    fld_char_begin = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    run._r.append(fld_char_begin)

    run2 = para.add_run()
    instr = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText>')
    run2._r.append(instr)

    run3 = para.add_run()
    fld_char_sep = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    run3._r.append(fld_char_sep)

    # 占位提示
    run4 = para.add_run('（右键点击此处 → 更新域 → 更新整个目录）')
    run4.font.size = Pt(10.5)
    run4.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

    run5 = para.add_run()
    fld_char_end = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    run5._r.append(fld_char_end)

    _add_section_break(doc)


def _h1(doc, text):
    '''一级标题(章): 黑体 小二(18pt) + Heading 1 样式'''
    p = doc.add_paragraph()
    _set_heading_style(doc, p, 1)
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(8)
    _run(p, text, FONT_HEAD, SZ1, bold=True)
    return p


def _h2(doc, text):
    '''二级标题(节): 黑体 三号(16pt) + Heading 2 样式'''
    p = doc.add_paragraph()
    _set_heading_style(doc, p, 2)
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    _run(p, text, FONT_HEAD, SZ2, bold=True)
    return p


def _h3(doc, text):
    '''三级标题: 楷体 三号(16pt) + Heading 3 样式'''
    p = doc.add_paragraph()
    _set_heading_style(doc, p, 3)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    _run(p, text, FONT_SUB, SZ2)
    return p


def _list_item(doc, text, level=1):
    '''列表项，支持 **bold**'''
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(1)
    indent_val = level * SZ3 * 2
    p.paragraph_format.left_indent = indent_val
    clean, spans = _parse_bold_inline(text)
    if not spans:
        _run(p, clean, FONT_BODY, SZ3)
    else:
        cursor = 0
        for s, e in spans:
            if cursor < s:
                _run(p, clean[cursor:s], FONT_BODY, SZ3)
            _run(p, clean[s:e], FONT_BODY, SZ3, bold=True)
            cursor = e
        if cursor < len(clean):
            _run(p, clean[cursor:], FONT_BODY, SZ3)


def _table(doc, headers, rows):
    '''表格: 仿宋 小四(12pt)'''
    t = doc.add_table(rows=1+len(rows), cols=len(headers), style='Table Grid')
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        p = t.rows[0].cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, h, FONT_HEAD, SZ4, bold=True)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            p = t.rows[ri+1].cells[ci].paragraphs[0]
            _run(p, val, FONT_BODY, SZ4)
    doc.add_paragraph()


def _parse_bold_inline(text):
    '''解析 **text** 标记，返回 (plain, [(start, end), ...])'''
    pattern = re.compile(r'\*\*(.+?)\*\*')
    spans = []
    clean = ''
    pos = 0
    for m in pattern.finditer(text):
        clean += text[pos:m.start()]
        spans.append((len(clean), len(clean) + len(m.group(1))))
        clean += m.group(1)
        pos = m.end()
    clean += text[pos:]
    return clean, spans


def _add_rich_body(doc, text, indent=True):
    '''正文，支持 **bold** 内联'''
    clean, spans = _parse_bold_inline(text)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    if indent: p.paragraph_format.first_line_indent = SZ3 * 2
    if not spans:
        _run(p, clean, FONT_BODY, SZ3)
        return p
    cursor = 0
    for s, e in spans:
        if cursor < s:
            _run(p, clean[cursor:s], FONT_BODY, SZ3)
        _run(p, clean[s:e], FONT_BODY, SZ3, bold=True)
        cursor = e
    if cursor < len(clean):
        _run(p, clean[cursor:], FONT_BODY, SZ3)
    return p


def _margins(doc):
    for s in doc.sections:
        s.top_margin = Cm(2.54)
        s.bottom_margin = Cm(2.54)
        s.left_margin = Cm(3.18)
        s.right_margin = Cm(3.18)


def _cn_num(n):
    MAP = ['', '一','二','三','四','五','六','七','八','九','十',
           '十一','十二','十三','十四','十五','十六','十七','十八','十九','二十']
    return MAP[n] if n < len(MAP) else str(n)


# ─── main builder ──────────────────────────────────────────

def build_docx(output_path):
    doc = Document()
    _margins(doc)

    # ── 封面 ──
    _add_title_page(doc)

    # ── 目录页 ──
    _add_toc(doc)

    # ── 正文 ──
    with open(SRC, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    chapter_num = 0
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()

        # Skip metadata / TOC markdown lines
        if line.startswith('- [') or line.startswith('## 目录'):
            i += 1; continue
        if line.startswith('**版本') or line.startswith('**编制'):
            i += 1; continue
        if line.startswith('---'):
            i += 1; continue

        # ## → 章标题
        if line.startswith('## '):
            chapter_num += 1
            title = line[3:].strip()
            title = re.sub(r'^[一二三四五六七八九十]+、', '', title)
            full = f'{_cn_num(chapter_num)}、{title}'
            _h1(doc, full)
            i += 1; continue

        # ### → 节标题
        if line.startswith('### '):
            raw = line[4:].strip()
            m = re.match(r'[\d.]+ (.+)', raw)
            label = m.group(1) if m else raw
            if re.match(r'[（(][一二三四五六七八九十\d]+[）)]', label):
                _h3(doc, label)
            else:
                _h2(doc, label)
            i += 1; continue

        # 表格
        if line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                row = [c.strip() for c in lines[i].strip().split('|')[1:-1]]
                rows.append(row)
                i += 1
            if len(rows) >= 2 and all(set(c) <= {'-', ':', ' '} for c in rows[1]):
                rows = [rows[0]] + rows[2:]
            if len(rows) >= 2:
                _table(doc, rows[0], rows[1:])
            elif rows:
                _table(doc, rows[0], [])
            continue

        # 有序列表
        if re.match(r'^\d+\.\s', line):
            text = re.sub(r'^\d+\.\s+', '', line)
            _list_item(doc, text)
            i += 1; continue

        # 无序列表
        if line.startswith('- ') or line.startswith('* '):
            text = line[2:].strip()
            _list_item(doc, text)
            i += 1; continue

        # 引用
        if line.startswith('> '):
            text = line[2:].strip()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1)
            _run(p, text, FONT_SUB, SZ3)
            i += 1; continue

        # 代码块
        if line.startswith('```'):
            i += 1
            while i < len(lines) and not lines[i].strip().startswith('```'):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(1)
                p.paragraph_format.space_after = Pt(2)
                _run(p, lines[i].rstrip(), FONT_BODY, Pt(11), color=RGBColor(0x33,0x33,0x33))
                i += 1
            i += 1; continue

        # Q&A 标题行
        if line.startswith('### Q') or line.startswith('**Q'):
            text = line.lstrip('#').strip()
            _add_rich_body(doc, text, indent=False)
            i += 1; continue

        # 空行
        if not line:
            i += 1; continue

        # 普通正文
        _add_rich_body(doc, line)
        i += 1

    doc.save(output_path)
    print(f'OK: {output_path} ({chapter_num} 章)')


if __name__ == '__main__':
    path = os.path.join(OUTPUT_DIR, '智能门户操作手册.docx')
    build_docx(path)
    print('完成:', path)
    print()
    print('提示：打开文档后，右键点击目录区域 → 更新域 → 更新整个目录，即可自动生成页码。')
