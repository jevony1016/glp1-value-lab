"""Offline Markdown -> self-contained HTML and genuine OOXML DOCX, no dependencies."""
from __future__ import annotations
import argparse
import html
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import xml.etree.ElementTree as ET

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
XML = 'http://www.w3.org/XML/1998/namespace'
ET.register_namespace('w', W)


def w(tag, attrs=None, text=None):
    e = ET.Element('{' + W + '}' + tag, {'{' + W + '}' + k: str(v) for k, v in (attrs or {}).items()})
    if text is not None:
        e.text = str(text)
    return e


def inline_plain(text):
    text = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'\1（\2）', text)
    return re.sub(r'(\*\*|`)', '', text)


def blocks(md):
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith('```'):
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith('```'):
                code.append(lines[i]); i += 1
            yield ('code', '\n'.join(code)); i += 1
            continue
        if s.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                row = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?', c) for c in row):
                    rows.append(row)
                i += 1
            yield ('table', rows)
            continue
        m = re.match(r'^(#{1,4})\s+(.+)', s)
        if m:
            yield ('heading' + str(len(m[1])), m[2])
        elif s.startswith('- '):
            yield ('list', s[2:])
        else:
            yield ('paragraph', s)
        i += 1


def inline_html(s):
    t = html.escape(s)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
    def link(m):
        return '<a href="' + m[2] + '" target="_blank" rel="noopener noreferrer">' + m[1] + '</a>'
    return re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', link, t)


CSS = '''
:root{--ink:#24364b;--muted:#596b7c;--blue:#4472c4;--navy:#44546a;--wash:#edf2fa;--surface:#f4f6f8;--white:#fff}
*{box-sizing:border-box}html,body{max-width:100%;overflow-x:clip}body{margin:0;color:var(--ink);background:var(--surface);font:17px/1.9 "Times New Roman","SimSun","宋体",serif}
main{max-width:1120px;margin:28px auto 70px;padding:40px 54px;background:white;border-radius:12px;box-shadow:0 8px 40px #24364b08}
header{background:var(--navy);color:white;padding:32px 36px;border-radius:10px;margin-bottom:24px}
h1,h2,h3,h4,nav,button,.meta{font-family:"Times New Roman","Microsoft YaHei","PingFang SC",sans-serif}h1{font-size:32px;line-height:1.45;margin:14px 0;color:inherit;font-weight:700}
h2{font-size:24px;line-height:1.5;margin:36px 0 16px;color:#314e76}h3{font-size:19px;margin:24px 0 12px;color:var(--ink)}h4{font-size:17px}
p{margin:12px 0;text-align:justify;text-indent:2em;overflow-wrap:anywhere}.intro,.meta{text-indent:0}.meta{color:var(--muted);font-size:13px}.tag{display:inline-block;padding:4px 12px;background:#ffffff18;color:#fff;border-radius:5px}
nav{background:var(--wash);padding:16px 20px;border-radius:8px;display:flex;flex-wrap:wrap;gap:8px 20px;font-size:14px}a{color:#315da6;text-underline-offset:3px}nav a{text-decoration:none}
.tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:20px;font-size:13px}button{border:0;background:var(--blue);padding:10px 15px;border-radius:6px;color:white;cursor:pointer}button:focus-visible,a:focus-visible{outline:3px solid #5b9bd5;outline-offset:3px}
.table-wrap{overflow-x:auto;max-width:100%;min-width:0;margin:18px 0}table{width:100%;border-collapse:separate;border-spacing:0 4px;font-size:14px;line-height:1.7}th{background:var(--navy);color:white;padding:12px;text-align:left;font-weight:600}td{padding:11px;background:#f6f8fb;vertical-align:top;overflow-wrap:anywhere}tbody tr:nth-child(even) td{background:var(--wash)}
li{margin:9px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f4f8;padding:16px;border-radius:8px;font-size:13px}code{font:13px/1.6 Consolas,monospace}footer{margin-top:28px;font-size:12px;color:var(--muted)}
@media(max-width:700px){main{margin:10px;padding:22px 18px;border-radius:8px}header{padding:24px 18px}h1{font-size:25px}h2{font-size:21px}nav{gap:6px 14px}.table-wrap table{min-width:650px}}
@media print{@page{size:A4;margin:25.4mm}body{background:white;font-size:12pt;line-height:20pt}main{margin:0;padding:0;max-width:none;box-shadow:none}header{padding:18pt;background:#44546a;color:#fff;border-radius:6pt}h1{font-size:20pt}h2{font-size:16pt;break-after:avoid}h3{font-size:14pt;break-after:avoid}.tools,nav{display:none}table{font-size:10.5pt;line-height:15pt}.table-wrap{overflow:visible}.table-wrap table{min-width:0;table-layout:fixed}td,th{padding:6pt}tr{break-inside:avoid}p{orphans:2;widows:2}.meta{font-size:9pt}header,td,th{-webkit-print-color-adjust:exact;print-color-adjust:exact}a{color:inherit;text-decoration:none}}
'''


def export_html(md, path, title=None):
    content, navigation, current, heading_count = [], [], False, 0
    for typ, value in blocks(md):
        if typ == 'heading1' and not current:
            title = title or inline_plain(value)
            content.append('<header><span class="tag">GLP-1 VALUE LAB · RESEARCH & VALUATION</span><h1>' + inline_html(value) + '</h1></header>')
            current = True
        elif typ.startswith('heading'):
            level = int(typ[-1]); heading_count += 1; anchor = 'section-' + str(heading_count)
            content.append(f'<h{level} id="{anchor}">' + inline_html(value) + f'</h{level}>')
            if level == 2:
                navigation.append((anchor, value))
        elif typ == 'paragraph':
            content.append('<p>' + inline_html(value) + '</p>')
        elif typ == 'list':
            content.append('<ul><li>' + inline_html(value) + '</li></ul>')
        elif typ == 'code':
            content.append('<pre><code>' + html.escape(value) + '</code></pre>')
        elif typ == 'table':
            rows = []
            for i, row in enumerate(value):
                tag = 'th' if i == 0 else 'td'
                rows.append('<tr>' + ''.join('<' + tag + '>' + inline_html(c) + '</' + tag + '>' for c in row) + '</tr>')
            content.append('<div class="table-wrap"><table><thead>' + rows[0] + '</thead><tbody>' + ''.join(rows[1:]) + '</tbody></table></div>')
    nav = '<nav aria-label="报告目录">' + ''.join('<a href="#' + a + '">' + html.escape(v) + '</a>' for a, v in navigation) + '</nav>'
    if content and content[0].startswith('<header>'):
        content.insert(1, nav)
    script = '<script>document.getElementById("print").onclick=()=>window.print();</script>'
    text = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + html.escape(title or 'GLP-1 研究报告') + '</title><style>' + CSS + '</style></head><body><main><div class="tools"><button id="print">打印 / 保存 PDF</button><span class="meta">研究报告 · 可打印</span></div>' + ''.join(content) + '<footer>GLP-1 Value Lab · 来源、估值范围与参数说明见报告附录。</footer></main>' + script + '</body></html>'
    Path(path).write_text(text, encoding='utf-8')


def paragraph(text, style='Normal', indent=True):
    p = w('p'); pp = w('pPr'); pp.append(w('pStyle', {'val': style})); p.append(pp)
    if not indent:
        pp.append(w('ind', {'firstLine': 0, 'firstLineChars': 0}))
    if style in ('TableText','TableHeader'):
        pp.append(w('jc', {'val': 'left'}))
    if style == 'Title':
        pp.append(w('shd',{'val':'clear','fill':'EDF2FA'}))
    r = w('r'); t = w('t', text=inline_plain(text)); t.set('{' + XML + '}space', 'preserve')
    r.append(t); p.append(r)
    return p


def table(rows):
    count = max(len(row) for row in rows)
    table = w('tbl'); prop = w('tblPr'); prop.append(w('tblW', {'w': 9026, 'type': 'dxa'}))
    prop.append(w('tblLayout', {'type': 'fixed'}))
    borders = w('tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        borders.append(w(side, {'val': 'nil'}))
    prop.append(borders); margin = w('tblCellMar')
    for side in ('top', 'left', 'bottom', 'right'):
        margin.append(w(side, {'w': 95, 'type': 'dxa'}))
    prop.append(margin); table.append(prop)
    grid = w('tblGrid')
    for _ in range(count): grid.append(w('gridCol', {'w': 9026 // count}))
    table.append(grid)
    for i, row in enumerate(rows):
        tr = w('tr'); tp = w('trPr'); tp.append(w('cantSplit'))
        if i == 0: tp.append(w('tblHeader'))
        tr.append(tp)
        for cell in row + [''] * (count - len(row)):
            tc = w('tc'); cp = w('tcPr'); cp.append(w('tcW', {'w': 9026 // count, 'type': 'dxa'}))
            cp.append(w('shd', {'val': 'clear', 'fill': '44546A' if i == 0 else ('EDF2FA' if i % 2 == 0 else 'F6F8FB')}))
            tc.append(cp); tc.append(paragraph(cell, 'TableHeader' if i == 0 else 'TableText', False)); tr.append(tc)
        table.append(tr)
    return table


def styles_xml():
    styles = w('styles')
    defaults = w('docDefaults'); rdef = w('rPrDefault'); rp = w('rPr')
    rp.append(w('rFonts', {'ascii': 'Times New Roman', 'hAnsi': 'Times New Roman', 'eastAsia': '宋体', 'cs': 'Times New Roman'}))
    rp.append(w('sz', {'val': 24})); rp.append(w('lang', {'val': 'en-US', 'eastAsia': 'zh-CN'})); rdef.append(rp); defaults.append(rdef)
    pd = w('pPrDefault'); pp = w('pPr'); pp.append(w('spacing', {'before': 0, 'after': 0, 'line': 400, 'lineRule': 'exact'})); pd.append(pp); defaults.append(pd); styles.append(defaults)
    specs = [('Normal', 24, False, '宋体', 0, 0), ('Title', 40, True, '黑体', 0, 240),
             ('Heading1', 32, True, '黑体', 260, 140), ('Heading2', 28, True, '黑体', 200, 100),
             ('Heading3', 24, True, '黑体', 160, 80), ('TableText', 21, False, '宋体', 0, 0),
             ('TableHeader', 21, True, '黑体', 0, 0), ('Code', 19, False, '宋体', 60, 60),
             ('Caption', 21, False, '宋体', 120, 120), ('Footer', 18, False, '宋体', 0, 0)]
    for name, size, bold, font, before, after in specs:
        st = w('style', {'type': 'paragraph', 'styleId': name})
        st.append(w('name', {'val': name}));
        if name != 'Normal': st.append(w('basedOn', {'val': 'Normal'}))
        pp = w('pPr'); pp.append(w('spacing', {'before': before, 'after': after, 'line': 400 if name == 'Normal' else max(300, size * 12), 'lineRule': 'exact'}))
        if name == 'Normal':
            pp.append(w('ind', {'firstLineChars': 200})); pp.append(w('jc', {'val': 'both'}))
        if name == 'Title': pp.append(w('jc', {'val': 'center'}))
        if name.startswith('Heading'):
            pp.append(w('keepNext')); pp.append(w('keepLines')); pp.append(w('outlineLvl', {'val': int(name[-1])-1}))
        if name in ('Caption', 'Footer'): pp.append(w('jc', {'val': 'center'}))
        pp.append(w('widowControl')); st.append(pp)
        rp = w('rPr'); rp.append(w('rFonts', {'ascii': 'Times New Roman', 'hAnsi': 'Times New Roman', 'eastAsia': font, 'cs': 'Times New Roman'}))
        rp.append(w('sz', {'val': size})); rp.append(w('color', {'val': 'FFFFFF' if name=='TableHeader' else '314E76' if name.startswith('Heading') else '24364B'}))
        if bold: rp.append(w('b'))
        st.append(rp); styles.append(st)
    return ET.tostring(styles, encoding='utf-8', xml_declaration=True)


def export_docx(md, path, title=None):
    document = w('document'); body = w('body'); document.append(body)
    first, n, current_heading = True, 0, '内容对照'
    for typ, value in blocks(md):
        if typ.startswith('heading'):
            heading_text = title if first and title else value
            lv = int(typ[-1]); style = 'Title' if first and lv == 1 else 'Heading' + str(min(lv - 1 if lv > 1 else 1, 3))
            current_heading = re.sub(r'^\d+(?:\.\d+)*[.、]?\s*', '', heading_text)
            body.append(paragraph(heading_text, style, False)); first = False
        elif typ == 'table':
            n += 1; body.append(paragraph('表 ' + str(n) + '　' + current_heading, 'Caption', False)); body.append(table(value))
        elif typ == 'list': body.append(paragraph('• ' + value, indent=False))
        elif typ == 'code':
            for line in value.splitlines(): body.append(paragraph(line, 'Code', False))
        else: body.append(paragraph(value))
    sect = w('sectPr'); sect.append(w('footerReference', {'type': 'default', 'id': 'rIdFooter'}))
    # r:id belongs to officeDocument relationships, not the WordprocessingML namespace.
    footer_ref = sect[0]; footer_ref.attrib.pop('{' + W + '}id')
    footer_ref.set('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id', 'rIdFooter')
    sect.append(w('pgSz', {'w': 11906, 'h': 16838})); sect.append(w('pgMar', {'top': 1440, 'right': 1440, 'bottom': 1440, 'left': 1440, 'header': 720, 'footer': 720, 'gutter': 0}))
    body.append(sect)
    footer = w('ftr'); fp = paragraph('GLP-1 Value Lab　·　', 'Footer', False)
    field = w('fldSimple', {'instr': 'PAGE'}); rr = w('r'); rr.append(w('t', text='1')); field.append(rr); fp.append(field); footer.append(fp)
    contenttypes = '''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/><Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/></Types>'''
    package_rels = '''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'''
    docrels = '''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rIdFooter" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/><Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/></Relationships>'''
    settings = w('settings'); settings.append(w('updateFields', {'val': 'true'}))
    with ZipFile(path, 'w', ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', contenttypes); z.writestr('_rels/.rels', package_rels)
        z.writestr('word/document.xml', ET.tostring(document, encoding='utf-8', xml_declaration=True))
        z.writestr('word/styles.xml', styles_xml()); z.writestr('word/_rels/document.xml.rels', docrels)
        z.writestr('word/footer1.xml', ET.tostring(footer, encoding='utf-8', xml_declaration=True))
        z.writestr('word/settings.xml', ET.tostring(settings, encoding='utf-8', xml_declaration=True))


def export_both(md, out, stem='report'):
    p = Path(out); p.mkdir(parents=True, exist_ok=True)
    for extension in ('html', 'docx'):
        if (p / (stem + '.' + extension)).exists():
            raise FileExistsError('不覆盖已存在报告，请选新输出目录')
    export_html(md, p / (stem + '.html')); export_docx(md, p / (stem + '.docx'))
    return [p / (stem + '.html'), p / (stem + '.docx')]


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--markdown', required=True); a.add_argument('--out', required=True); a.add_argument('--stem', default='report')
    args = a.parse_args(); paths = export_both(Path(args.markdown).read_text(encoding='utf-8'), args.out, args.stem)
    print('\n'.join(str(p) for p in paths))
