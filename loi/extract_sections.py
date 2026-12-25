#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_sections.py v2.1 — Trích xuất các mục từ báo cáo TVGS (.docx / .pdf / .md / .txt)

Mới ở v2.1:
- Lưu thêm "_tables": lưới bảng ĐẦY ĐỦ (giữ ô trống, mở rộng gridSpan) để luật nội dung
  (content_rules.py) so đúng cột: cộng lũy kế, ngày tháng, nhãn tiến độ, kiểm định thiết bị...
- Nhận file .md/.txt (bản Word chuyển sang text/markdown): tự bỏ MỤC LỤC, đánh lại số La Mã
  cho tiêu đề cấp 1 bị mất đánh số tự động, bù ô thiếu trong bảng, rồi chuyển sang .docx bằng pandoc.

Cải tiến so với v1:
- Tự nhận diện LOẠI báo cáo: định kỳ (8 mục, PL IVa) hay hoàn thành (12 mục, PL IVb)
- Đọc đánh số TỰ ĐỘNG của Word (numbering.xml): số thường (1,2,3), số La Mã (I,II,III),
  chữ cái (a,b,c) — kể cả khi số không nằm trong text
- Bỏ qua trang bìa / trang lót, tách riêng vào key "trang_bia"
- Đọc nội dung TRONG BẢNG (text trong bảng được gắn vào mục chứa nó, đếm số bảng/mục)
- Tách phần PHỤ LỤC riêng (không bỏ qua), phát hiện dẫn chiếu phụ lục trong thân
- Phát hiện khối chữ ký (Giám sát trưởng / Người đại diện pháp luật)

Usage:
    python extract_sections.py <file.docx> [--type dinh_ky|hoan_thanh] [--output-json] [--output-file out.json]

Với PDF: cần pdftotext (poppler), hoặc dùng skill congcu-pdf-sang-word để convert trước.
"""

import sys, os, re, json, argparse, zipfile, subprocess
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


# ------------------------------------------------- v2.1: đầu vào .md / .txt ---

RE_MD_TOC_HEAD = re.compile(r'^\W*m[ụu]c\s*l[ụu]c\W*$', re.IGNORECASE)
RE_MD_TOC_LINE = re.compile(r'^.{3,}?[\s\t.]+\d{1,3}\s*$')
RE_MD_HEAD_NUM = re.compile(r'^(?:[IVXLC]+|\d{1,2}|[A-Z])[\.\)]\s')


def _pad_pipe_tables(lines):
    out, block = [], []

    def flush():
        if not block:
            return
        rows = [[c for c in b.strip().strip('|').split('|')] for b in block]
        n = max(len(r) for r in rows)
        for r in rows:
            is_sep = all(re.fullmatch(r'\s*:?-{3,}:?\s*', c) for c in r if c.strip()) and any(c.strip() for c in r)
            r += [(' --- ' if is_sep else ' ')] * (n - len(r))
            out.append('|' + '|'.join(r) + '|')
        block.clear()

    for ln in lines:
        if ln.lstrip().startswith('|'):
            block.append(ln)
        else:
            flush(); out.append(ln)
    flush()
    return out


def text_to_docx(path):
    """Chuyển báo cáo dạng .md/.txt (Word đã xuất ra text) sang .docx để trích xuất như bình thường."""
    import tempfile, shutil
    if not shutil.which('pandoc'):
        raise RuntimeError('Cần pandoc để đọc file .md/.txt — cài pandoc hoặc gửi bản .docx gốc.')
    t = open(path, encoding='utf-8', errors='replace').read().replace('****', '')
    lines = t.split('\n')
    # 1) bỏ MỤC LỤC (dòng tiêu đề "Mục lục" + các dòng kết thúc bằng số trang)
    for i, ln in enumerate(lines):
        if RE_MD_TOC_HEAD.match(ln.strip().replace('*', '')):
            j = i + 1
            while j < len(lines) and (not lines[j].strip() or RE_MD_TOC_LINE.match(lines[j].strip())):
                j += 1
            lines = lines[:i] + lines[j:]
            break
    # 2) tiêu đề cấp 1 ("# ...") mất đánh số tự động → đánh lại I, II, III...
    heads = [i for i, ln in enumerate(lines) if ln.startswith('# ')]
    if heads and not any(RE_MD_HEAD_NUM.match(lines[i][2:].strip()) for i in heads):
        for k, i in enumerate(heads, 1):
            lines[i] = '# ' + int_to_roman(k) + '. ' + lines[i][2:].strip()
    # 3) bù ô thiếu cho bảng (tiêu đề gộp ô làm lệch số cột)
    lines = _pad_pipe_tables(lines)
    tmpdir = tempfile.mkdtemp(prefix='tvgs_md_')
    md = os.path.join(tmpdir, 'in.md'); out = os.path.join(tmpdir, 'in.docx')
    open(md, 'w', encoding='utf-8').write('\n'.join(lines))
    subprocess.run(['pandoc', md, '-f', 'markdown', '-t', 'docx', '-o', out], check=True)
    return out


# ---------------------------------------------------------------- numbering ---

def int_to_roman(n):
    vals = [(1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),
            (50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')]
    out = ''
    for v, s in vals:
        while n >= v:
            out += s; n -= v
    return out

def roman_to_int(s):
    vals = {'I':1,'V':5,'X':10,'L':50,'C':100,'D':500,'M':1000}
    s = s.upper(); total = 0; prev = 0
    for ch in reversed(s):
        v = vals.get(ch, 0)
        if v < prev: total -= v
        else: total += v; prev = v
    return total

def fmt_num(fmt, n):
    if fmt == 'decimal': return str(n)
    if fmt == 'upperRoman': return int_to_roman(n)
    if fmt == 'lowerRoman': return int_to_roman(n).lower()
    if fmt == 'upperLetter': return chr(ord('A') + (n-1) % 26)
    if fmt == 'lowerLetter': return chr(ord('a') + (n-1) % 26)
    if fmt in ('bullet', 'none'): return ''
    return str(n)


class Numbering:
    """Resolve Word automatic numbering (numId/ilvl -> rendered label like 'I.' or '2.1.')."""

    def __init__(self, zf):
        self.num2abs = {}; self.levels = {}; self.overrides = {}
        self.counters = {}
        if 'word/numbering.xml' not in zf.namelist():
            return
        root = ET.fromstring(zf.read('word/numbering.xml'))
        for an in root.findall(W+'abstractNum'):
            aid = an.get(W+'abstractNumId'); lvls = {}
            for lvl in an.findall(W+'lvl'):
                il = int(lvl.get(W+'ilvl'))
                g = lambda tag, d=None: (lvl.find(W+tag).get(W+'val')
                                          if lvl.find(W+tag) is not None else d)
                lvls[il] = {'fmt': g('numFmt','decimal'), 'text': g('lvlText','%1.'),
                            'start': int(g('start','1') or 1)}
            self.levels[aid] = lvls
        for num in root.findall(W+'num'):
            nid = num.get(W+'numId')
            a = num.find(W+'abstractNumId')
            self.num2abs[nid] = a.get(W+'val') if a is not None else None
            for ov in num.findall(W+'lvlOverride'):
                il = int(ov.get(W+'ilvl'))
                so = ov.find(W+'startOverride')
                if so is not None:
                    self.overrides[(nid, il)] = int(so.get(W+'val'))

    def label(self, num_id, ilvl):
        aid = self.num2abs.get(num_id)
        if aid is None or aid not in self.levels:
            return ''
        lvls = self.levels[aid]
        if ilvl not in lvls:
            return ''
        if lvls[ilvl]['fmt'] in ('bullet', 'none'):
            return lvls[ilvl]['text'].strip() if lvls[ilvl]['fmt'] == 'bullet' else ''
        key = aid  # share counters across numIds pointing to same abstract
        cnt = self.counters.setdefault(key, {})
        start = self.overrides.get((num_id, ilvl), lvls[ilvl]['start'])
        cnt[ilvl] = cnt.get(ilvl, start - 1) + 1
        for deeper in list(cnt):
            if deeper > ilvl:
                del cnt[deeper]
        text = lvls[ilvl]['text']
        for m in range(1, 9):
            if f'%{m}' in text:
                lvl_i = m - 1
                v = cnt.get(lvl_i, self.overrides.get((num_id, lvl_i),
                            lvls.get(lvl_i, {}).get('start', 1)))
                text = text.replace(f'%{m}', fmt_num(lvls.get(lvl_i, {}).get('fmt','decimal'), v))
        return text


def style_numbering_map(zf):
    """Map style id -> (numId, ilvl) for styles that carry numbering."""
    out = {}
    if 'word/styles.xml' not in zf.namelist():
        return out
    root = ET.fromstring(zf.read('word/styles.xml'))
    for st in root.findall(W+'style'):
        sid = st.get(W+'styleId')
        ppr = st.find(W+'pPr')
        if ppr is None: continue
        npr = ppr.find(W+'numPr')
        if npr is None: continue
        nid = npr.find(W+'numId'); il = npr.find(W+'ilvl')
        if nid is not None:
            out[sid] = (nid.get(W+'val'), int(il.get(W+'val')) if il is not None else 0)
    return out


# ---------------------------------------------------------------- docx walk ---

def para_text(p):
    return ''.join(t.text or '' for t in p.iter(W+'t')).strip()

def walk_docx(path):
    """Yield items in document order:
       {'kind':'p','text':rendered,'raw':text,'label':label,'ilvl':int|None,'caps':bool}
       {'kind':'table','rows':n,'cols':n,'text':flattened}"""
    zf = zipfile.ZipFile(path)
    numbering = Numbering(zf)
    style_num = style_numbering_map(zf)
    root = ET.fromstring(zf.read('word/document.xml'))
    body = root.find(W+'body')
    items = []
    for child in list(body):
        if child.tag == W+'p':
            text = para_text(child)
            label = ''; ilvl = None
            ppr = child.find(W+'pPr')
            num_id = None
            if ppr is not None:
                npr = ppr.find(W+'numPr')
                if npr is not None:
                    nid = npr.find(W+'numId'); il = npr.find(W+'ilvl')
                    if nid is not None:
                        num_id = nid.get(W+'val')
                        ilvl = int(il.get(W+'val')) if il is not None else 0
                if num_id is None:
                    ps = ppr.find(W+'pStyle')
                    if ps is not None and ps.get(W+'val') in style_num:
                        num_id, ilvl = style_num[ps.get(W+'val')]
            if num_id is not None and text:
                label = numbering.label(num_id, ilvl)
            if not text:
                continue
            rendered = (label + ' ' + text).strip() if label else text
            letters = [c for c in text if c.isalpha()]
            caps = bool(letters) and sum(1 for c in letters if c.isupper()) / len(letters) > 0.85
            items.append({'kind': 'p', 'text': rendered, 'raw': text,
                          'label': label, 'ilvl': ilvl, 'caps': caps})
        elif child.tag == W+'tbl':
            rows = child.findall(W+'tr')
            lines = []
            grid = []   # v2.1: lưới đầy đủ, GIỮ ô trống + mở rộng gridSpan → so cột chính xác
            for tr in rows:
                cells = []
                grow = []
                for tc in tr.findall(W+'tc'):
                    ct = ' '.join(para_text(p) for p in tc.findall(W+'p') if para_text(p))
                    cells.append(ct)
                    span = 1
                    tcpr = tc.find(W+'tcPr')
                    if tcpr is not None:
                        gs = tcpr.find(W+'gridSpan')
                        if gs is not None:
                            try: span = int(gs.get(W+'val'))
                            except (TypeError, ValueError): span = 1
                    grow.append(ct)
                    grow.extend([''] * (span - 1))
                grid.append(grow)
                dedup = []
                for c in cells:
                    if not dedup or c != dedup[-1]:
                        dedup.append(c)
                line = ' | '.join(c for c in dedup if c)
                if line:
                    lines.append(line)
            ncols = len(rows[0].findall(W+'tc')) if rows else 0
            items.append({'kind': 'table', 'rows': len(rows), 'cols': ncols,
                          'text': '\n'.join(lines), 'grid': grid})
    return items


def _pdf_text_pdftotext(path):
    """Đọc PDF bằng poppler (pdftotext -layout) — tốt nhất nếu có cài."""
    r = subprocess.run(['pdftotext', '-layout', path, '-'],
                       capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode('utf-8', 'ignore')[:200] or 'pdftotext failed')
    return r.stdout.decode('utf-8', 'ignore')


def _pdf_text_pypdf(path):
    """Fallback thuần Python (pypdf) — chạy được mọi nơi, không cần poppler."""
    import logging
    logging.getLogger('pypdf').setLevel(logging.ERROR)  # ém warning PDF không chuẩn
    try:
        from pypdf import PdfReader
    except ImportError:
        from PyPDF2 import PdfReader  # tên gói cũ
    reader = PdfReader(path)
    return '\n'.join((page.extract_text() or '') for page in reader.pages)


def walk_pdf(path):
    """Đọc PDF: thử pdftotext (poppler) trước, không có thì tự chuyển sang pypdf."""
    txt, errs = None, []
    for fn in (_pdf_text_pdftotext, _pdf_text_pypdf):
        try:
            txt = fn(path)
            if txt and txt.strip():
                break
            errs.append(f'{fn.__name__}: không trích xuất được text')
            txt = None
        except Exception as e:
            errs.append(f'{fn.__name__}: {str(e)[:120]}')
    if txt is None:
        raise RuntimeError(
            'Không đọc được PDF (' + ' | '.join(errs) + '). '
            'PDF dạng scan/ảnh: chạy scripts/ocr_scan.py <file.pdf> để có bản .md, soát lại với ảnh rồi chạy lại. '
            'Nếu chạy trên máy cá nhân: pip install pypdf.')
    items = []
    for line in txt.split('\n'):
        t = ' '.join(line.split())
        if not t: continue
        letters = [c for c in t if c.isalpha()]
        caps = bool(letters) and sum(1 for c in letters if c.isupper()) / len(letters) > 0.85
        items.append({'kind': 'p', 'text': t, 'raw': t, 'label': '', 'ilvl': None, 'caps': caps})
    return items


# ------------------------------------------------------------ heading logic ---

# =====================================================================
# Từ khóa nhận diện tiêu đề mục — THEO LOẠI BÁO CÁO và NGHỊ ĐỊNH.
# Hỗ trợ CẢ HAI nghị định (chọn theo ngày ghi trên báo cáo; NĐ 207 hiệu lực 01/7/2026):
#   - NĐ 06/2021: định kỳ 8 mục (IVa), hoàn thành 12 mục (IVb)
#   - NĐ 207/2026: định kỳ 9 mục (IVa), hoàn thành 13 mục (IVb)
# =====================================================================

# --- HOÀN THÀNH — NĐ 06/2021 (12 mục) ---
KW_HOAN_THANH_06 = {
    1:  [r'quy mô(,| và| công trình| thông tin|.{0,15}công năng)', r'quy mô công trình'],
    2:  [r'năng lực.{0,40}nhà thầu', r'^nhà thầu thi công xây dựng\s*:?$', r'sự phù hợp về năng lực'],
    3:  [r'khối lượng.{0,30}tiến độ', r'tình hình thi công', r'khối lượng, tiến độ'],
    4:  [r'thí nghiệm.{0,40}(kiểm tra )?vật liệu', r'vật liệu.{0,30}thiết bị lắp đặt', r'công tác thí nghiệm'],
    5:  [r'kiểm định.{0,30}quan trắc', r'quan trắc.{0,40}(thí nghiệm )?đối chứng', r'kiểm định, quan trắc'],
    6:  [r'nghiệm thu công việc', r'tổ chức nghiệm thu'],
    7:  [r'thay đổi thiết kế', r'sửa đổi thiết kế', r'thiết kế điều chỉnh'],
    8:  [r'tồn tại.{0,25}khiếm khuyết', r'khiếm khuyết về chất lượng', r'tồn tại khiếm khuyết'],
    9:  [r'hồ sơ quản lý chất lượng', r'hồ sơ QLCL'],
    10: [r'tuân thủ.{0,40}pháp luật', r'môi trường.{0,30}(PCCC|phòng cháy)', r'pháp luật về môi trường'],
    11: [r'quy trình vận hành', r'vận hành.{0,25}bảo trì'],
    12: [r'điều kiện nghiệm thu (hoàn thành|.{0,30}(giai đoạn|gói thầu|hạng mục|công trình))',
         r'đánh giá về các điều kiện nghiệm thu'],
}

# --- HOÀN THÀNH — NĐ 207/2026 (13 mục): chèn mục 10 PCCC, tách môi trường ---
KW_HOAN_THANH_207 = {
    1:  KW_HOAN_THANH_06[1],
    2:  KW_HOAN_THANH_06[2],
    3:  KW_HOAN_THANH_06[3],
    4:  KW_HOAN_THANH_06[4],
    5:  KW_HOAN_THANH_06[5],
    6:  KW_HOAN_THANH_06[6],
    7:  KW_HOAN_THANH_06[7],
    8:  KW_HOAN_THANH_06[8],
    9:  KW_HOAN_THANH_06[9],
    10: [r'(phòng cháy|PCCC).{0,50}(thẩm định|phê duyệt|thẩm duyệt)',
         r'thi công.{0,40}thiết kế.{0,25}(về )?(phòng cháy|PCCC)',
         r'thiết kế.{0,20}(về )?(phòng cháy|PCCC).{0,20}(được )?(thẩm định|phê duyệt|thẩm duyệt)',
         r'(công tác )?phòng cháy.{0,15}(và )?chữa cháy'],
    11: [r'(bảo vệ )?môi trường', r'pháp luật.{0,20}môi trường'],
    12: [r'quy trình vận hành', r'vận hành.{0,25}bảo trì'],
    13: [r'điều kiện nghiệm thu (hoàn thành|.{0,30}(giai đoạn|gói thầu|hạng mục|công trình))',
         r'đánh giá về các điều kiện nghiệm thu'],
}

# --- ĐỊNH KỲ — NĐ 06/2021 (8 mục) ---
KW_DINH_KY_06 = {
    1: [r'(sự )?phù hợp về quy mô.{0,15}công năng', r'quy mô.{0,15}công năng'],
    2: [r'năng lực.{0,40}nhà thầu', r'sự phù hợp về năng lực'],
    3: [r'khối lượng.{0,30}tiến độ', r'tình hình thi công'],
    4: [r'(thống kê.{0,40})?thí nghiệm', r'kiểm tra vật liệu'],
    5: [r'(thống kê.{0,40})?nghiệm thu', r'nghiệm thu trong kỳ', r'nghiệm thu giai đoạn'],
    6: [r'thay đổi thiết kế'],
    7: [r'tồn tại.{0,25}khiếm khuyết', r'khiếm khuyết về chất lượng'],
    8: [r'đề xuất.{0,15}kiến nghị', r'kiến nghị'],
}

# --- ĐỊNH KỲ — NĐ 207/2026 (9 mục): chèn mục 5 'đối chiếu KQ thí nghiệm với thiết kế' ---
KW_DINH_KY_207 = {
    1: KW_DINH_KY_06[1],
    2: KW_DINH_KY_06[2],
    3: KW_DINH_KY_06[3],
    4: [r'(thống kê.{0,40})?(công tác )?thí nghiệm.{0,40}(được thực hiện|trong kỳ|kiểm soát)',
        r'kiểm soát chất lượng.{0,20}thí nghiệm', r'(thống kê.{0,30})?thí nghiệm', r'kiểm tra vật liệu'],
    5: [r'(sự )?phù hợp.{0,60}(kết quả thí nghiệm|quan trắc|kiểm định).{0,60}(so với|yêu cầu).{0,15}thiết kế',
        r'(kết quả thí nghiệm|quan trắc|kiểm định).{0,60}so với.{0,15}(yêu cầu )?thiết kế',
        r'so với yêu cầu thiết kế'],
    6: [r'(thống kê.{0,40})?nghiệm thu', r'nghiệm thu trong kỳ', r'nghiệm thu giai đoạn'],
    7: [r'thay đổi thiết kế'],
    8: [r'tồn tại.{0,25}khiếm khuyết', r'khiếm khuyết về chất lượng'],
    9: [r'đề xuất.{0,15}kiến nghị', r'kiến nghị'],
}

# alias để giữ tương thích phần nhận diện loại báo cáo (dùng bản NĐ06 làm cơ sở)
KW_HOAN_THANH = KW_HOAN_THANH_06
KW_DINH_KY = KW_DINH_KY_06

# thứ tự ưu tiên khi khớp từ khóa (mục đặc thù trước, mục chung chung sau) — theo (loại, nghị định)
KW_PRIORITY = {
    ('hoan_thanh', 'nd06'):  [12, 11, 10, 9, 5, 7, 8, 4, 6, 2, 3, 1],
    ('hoan_thanh', 'nd207'): [13, 12, 11, 10, 9, 5, 8, 7, 6, 4, 2, 3, 1],
    ('dinh_ky', 'nd06'):     [8, 6, 7, 5, 4, 2, 3, 1],
    ('dinh_ky', 'nd207'):    [9, 7, 8, 6, 5, 4, 2, 3, 1],
    # alias chỉ-theo-loại (mặc định NĐ06) cho phần nhận diện loại báo cáo
    'hoan_thanh': [12, 11, 10, 9, 5, 7, 8, 4, 6, 2, 3, 1],
    'dinh_ky':    [8, 6, 7, 5, 4, 2, 3, 1],
}

# tra cứu (bản đồ từ khóa, ưu tiên, số mục chuẩn) theo loại + nghị định
def kw_for(report_type, decree):
    decree = decree if decree in ('nd06', 'nd207') else 'nd06'
    if report_type == 'hoan_thanh':
        kw = KW_HOAN_THANH_207 if decree == 'nd207' else KW_HOAN_THANH_06
        max_muc = 13 if decree == 'nd207' else 12
    else:
        kw = KW_DINH_KY_207 if decree == 'nd207' else KW_DINH_KY_06
        max_muc = 9 if decree == 'nd207' else 8
    return kw, KW_PRIORITY[(report_type, decree)], max_muc

RE_CAN_CU  = re.compile(r'^(các\s+)?căn cứ', re.IGNORECASE)
RE_KET_LUAN = re.compile(r'^kết luận', re.IGNORECASE)
RE_PHU_LUC = re.compile(r'^phụ\s*lục\s*([IVX0-9]+)?', re.IGNORECASE)
RE_HINH_ANH = re.compile(r'(một số )?hình ảnh', re.IGNORECASE)
RE_NUM_HEAD = re.compile(r'^\s*(\d{1,2})\s*[\.\):/](?!\d)\s*')   # bắt cả dạng "4/ ..."
RE_ROMAN_HEAD = re.compile(r'^\s*([IVX]{1,4})\s*[\.\):/]\s+')
RE_MUC_HEAD = re.compile(r'^\s*Mục\s+(\d{1,2})\b', re.IGNORECASE)
RE_TOC_LINE = re.compile(r'\.{5,}\s*\d*\s*$|(?:[.\u2026\u00b7\u2027\u2219]\s*){4,}')   # dòng MỤC LỤC: dấu chấm ASCII '..... 12' HOẶC ellipsis '…………' (U+2026)


def heading_ordinal(item):
    """Trả về số thứ tự mục nếu paragraph trông như tiêu đề mục cấp 1, else None.

    LƯU Ý ĐỘ DÀI: RE_MUC_HEAD/RE_NUM_HEAD/RE_ROMAN_HEAD chỉ khớp SỐ Ở ĐẦU DÒNG (anchor ^),
    nên độ dài phần còn lại của đoạn văn KHÔNG ảnh hưởng tới độ chính xác của việc khớp số —
    không được dùng độ dài để loại các tiêu đề này. Nhiều báo cáo chép nguyên văn mô tả mục
    dài từ Phụ lục IV (điển hình mục 10 PCCC của NĐ207, liệt kê đủ 6 đầu mục ngay trong câu
    tiêu đề, >400 ký tự) — nếu giới hạn độ dài ở đây, các tiêu đề kiểu này sẽ bị bỏ sót và toàn
    bộ nội dung mục bị nuốt vào mục trước đó (đã xảy ra thực tế, ghi nhận 10/8/2026).
    An toàn trước khả năng khớp nhầm số thứ tự trong câu văn dài đã được đảm bảo ở tầng gọi
    (parse(): chỉ chấp nhận khi ordn == last_muc + 1, hoặc khớp từ khóa mục).
    Độ dài chỉ còn ý nghĩa lọc nhiễu cho heuristic YẾU hơn — tiêu đề IN HOA không đánh số
    (xem is_heading_candidate)."""
    t = item['text']
    if RE_TOC_LINE.search(t):
        return None
    if item['label'] and item.get('ilvl') == 0:
        lm = re.match(r'^([IVX]{1,4})[\.\)]?$', item['label'].strip())
        if lm:
            return roman_to_int(lm.group(1))
        dm = re.match(r'^(\d{1,2})[\.\)]?$', item['label'].strip())
        if dm:
            return int(dm.group(1))
    m = RE_MUC_HEAD.match(t) or RE_NUM_HEAD.match(t)
    if m:
        return int(m.group(1))
    m = RE_ROMAN_HEAD.match(t)
    if m:
        return roman_to_int(m.group(1))
    return None


def ordinal_format(item):
    """('roman'|'decimal', n) nếu paragraph có số thứ tự cấp 1, else (None, None)."""
    if item['label'] and item.get('ilvl') == 0:
        lab = item['label'].strip()
        m = re.match(r'^([IVX]{1,4})[\.\)]?$', lab)
        if m: return 'roman', roman_to_int(m.group(1))
        m = re.match(r'^(\d{1,2})[\.\)]?$', lab)
        if m: return 'decimal', int(m.group(1))
    t = item['text']
    m = RE_ROMAN_HEAD.match(t)
    if m: return 'roman', roman_to_int(m.group(1))
    m = RE_MUC_HEAD.match(t) or RE_NUM_HEAD.match(t)
    if m: return 'decimal', int(m.group(1))
    return None, None


def strip_leading_number(t):
    t = RE_MUC_HEAD.sub('', t)
    t = RE_NUM_HEAD.sub('', t)
    t = RE_ROMAN_HEAD.sub('', t)
    return t.strip()


def match_keywords(text, kw_map, priority):
    body = strip_leading_number(text)
    for muc in priority:
        for p in kw_map.get(muc, []):
            if re.search(p, body, re.IGNORECASE):
                return muc
    return None


def is_heading_candidate(item):
    t = item['text']
    if item['kind'] != 'p' or not t:
        return False
    if RE_TOC_LINE.search(t):   # dòng mục lục không phải tiêu đề thật
        return False
    # Tiêu đề có SỐ THỨ TỰ ở đầu (numPr hoặc số gõ tay "10.") — tin cậy dù văn bản dài
    # (xem giải thích độ dài trong heading_ordinal).
    if heading_ordinal(item) is not None:
        return True
    # Heuristic YẾU hơn (không đánh số, chỉ dựa vào chữ IN HOA) — vẫn cần giới hạn độ dài
    # để tránh nhận nhầm cả đoạn văn IN HOA dài thành tiêu đề.
    if item['caps'] and len(t) < 150:
        return True
    return False


# ------------------------------------------------------------ type detection ---

def detect_type(items, forced=None):
    signals = []
    if forced:
        return forced, 99, [f'--type {forced} (do người dùng chỉ định)']
    full = '\n'.join(it['text'] for it in items)
    head = '\n'.join(it['text'] for it in items[:80])
    score = {'dinh_ky': 0, 'hoan_thanh': 0}
    if re.search(r'BÁO CÁO ĐỊNH KỲ', head, re.IGNORECASE):
        score['dinh_ky'] += 10; signals.append("Tiêu đề chứa 'BÁO CÁO ĐỊNH KỲ'")
    if re.search(r'BÁO CÁO HOÀN THÀNH|HOÀN THÀNH CÔNG TÁC.{0,20}GIÁM SÁT', head, re.IGNORECASE):
        score['hoan_thanh'] += 10; signals.append("Tiêu đề chứa 'BÁO CÁO HOÀN THÀNH'")
    n_ky = len(re.findall(r'trong kỳ báo cáo|kỳ báo cáo này', full, re.IGNORECASE))
    if n_ky >= 3:
        score['dinh_ky'] += 2; signals.append(f"'trong kỳ báo cáo' xuất hiện {n_ky} lần")
    if re.search(r'từ ngày.{0,40}đến (hết )?ngày', head, re.IGNORECASE):
        score['dinh_ky'] += 1; signals.append("Mở đầu có 'từ ngày... đến ngày...' (kỳ báo cáo)")
    for it in items:
        if is_heading_candidate(it):
            if match_keywords(it['text'], KW_HOAN_THANH, KW_PRIORITY['hoan_thanh']) in (9, 10, 11, 12):
                score['hoan_thanh'] += 2
            if re.search(r'đề xuất.{0,15}kiến nghị', it['text'], re.IGNORECASE):
                score['dinh_ky'] += 1
    if re.search(r'điều kiện nghiệm thu (hoàn thành|.{0,30}(giai đoạn|gói thầu|hạng mục))|đủ điều kiện nghiệm thu', full, re.IGNORECASE):
        score['hoan_thanh'] += 2; signals.append("Có nội dung 'điều kiện nghiệm thu hoàn thành' (mục 12 IVb)")
    if score['hoan_thanh'] == score['dinh_ky']:
        return 'unknown', 0, signals
    typ = 'hoan_thanh' if score['hoan_thanh'] > score['dinh_ky'] else 'dinh_ky'
    return typ, abs(score['hoan_thanh'] - score['dinh_ky']), signals


def _max_consecutive_ordinal(items):
    """Số thứ tự mục CAO NHẤT mà báo cáo đánh số LIÊN TỤC từ 1 (1,2,3,...,n) ở thân bài — tín hiệu
    cấu trúc không phụ thuộc từ khóa/nghị định. Bỏ qua tiêu đề đánh số LỆCH thứ tự mong đợi (nhiều
    khả năng là số liệt kê trong nội dung, không phải tiêu đề mục), nên an toàn trước khớp nhầm.
    VD: hoàn thành mà đánh số liên tục tới 13 → CHỈ có thể là NĐ207 (NĐ06 hoàn thành chỉ có 12 mục)."""
    last = 0
    for it in items:
        if not is_heading_candidate(it):
            continue
        o = heading_ordinal(it)
        if o == last + 1:
            last = o
    return last


def detect_decree(items, report_type, forced=None):
    """Nhận diện NGHỊ ĐỊNH áp dụng: 'nd06' (06/2021) hay 'nd207' (207/2026) — TỰ NHẬN DIỆN theo
    CẤU TRÚC báo cáo (đa số báo cáo KHÔNG nêu căn cứ nghị định), kèm trích dẫn nếu có.

    Dấu hiệu:
      - Đánh số mục LIÊN TỤC vượt quá số mục chuẩn của NĐ06 (12 mục hoàn thành / 8 mục định kỳ)
        — BẰNG CHỨNG CẤU TRÚC gần như chắc chắn là NĐ207, vì NĐ06 không có mục số đó. Tín hiệu
        này ĐÁNG TIN CẬY HƠN trích dẫn văn bản, vì nhiều đơn vị lập báo cáo theo mẫu mới nhưng lại
        COPY nguyên phần "căn cứ pháp lý" cũ (vẫn dẫn NĐ 06/2021) — ghi nhận 10/8/2026.
      - Trích dẫn '207/2026' / '06/2021' (nếu có) — mạnh, nhưng có thể lỗi thời (xem trên).
      - Định kỳ: có mục 'đánh giá phù hợp thí nghiệm SO VỚI THIẾT KẾ' (mục 5 mới) => NĐ207;
        vị trí mục 'nghiệm thu': số 6 => NĐ207 (đã dịch), số 5 => NĐ06.
      - Hoàn thành: mục PCCC RIÊNG theo thiết kế thẩm duyệt => NĐ207; mục GỘP 'môi trường + PCCC' => NĐ06.
    Không có dấu hiệu => mặc định NĐ06. Người dùng luôn có thể ép bằng --nghidinh / dropdown."""
    if forced in ('nd06', 'nd207'):
        return forced, 99, [f'--nghidinh {forced} (do người dùng chỉ định)']
    full = '\n'.join(it['text'] for it in items)
    signals = []
    score = {'nd06': 0, 'nd207': 0}

    # 1) Đánh số mục LIÊN TỤC — tín hiệu cấu trúc CỨNG, ưu tiên cao nhất (xem docstring).
    # NGƯỠNG max_ord06 + 2 (chứ không phải +1): rất nhiều báo cáo (cả NĐ06 lẫn NĐ207) đánh số
    # LUÔN CẢ mục 'Kết luận và kiến nghị' cuối cùng nối tiếp — vậy NĐ06 (12/8 mục) + kết luận số
    # riêng có thể chạm tới 13/9 dù vẫn là NĐ06 thật. CHỈ khi chạm tới max_ord06+2 (14/10) trở lên
    # mới chắc chắn KHÔNG THỂ giải thích bằng NĐ06 + 1 mục kết luận, mới coi là bằng chứng NĐ207.
    max_ord06 = 12 if report_type == 'hoan_thanh' else 8
    max_seq = _max_consecutive_ordinal(items)
    if max_seq >= max_ord06 + 2:
        score['nd207'] += 10
        signals.append(f"Thân bài đánh số mục LIÊN TỤC tới {max_seq} — vượt quá cả "
                        f"{max_ord06} mục của NĐ06 ({'hoàn thành' if report_type == 'hoan_thanh' else 'định kỳ'}) "
                        "CỘNG THÊM 1 mục kết luận/kiến nghị, chỉ có thể là NĐ207 (bất kể phần căn cứ "
                        "pháp lý dẫn nghị định nào)")

    # 2) Trích dẫn số nghị định (nếu có)
    if re.search(r'207\s*/\s*2026', full):
        score['nd207'] += 8; signals.append("Trích dẫn 'Nghị định 207/2026'")
    if re.search(r'\b0?6\s*/\s*2021', full):
        score['nd06'] += 6; signals.append("Trích dẫn 'Nghị định 06/2021'")

    # 3) Dấu hiệu CẤU TRÚC khác (thân báo cáo)
    headings = [it for it in items if is_heading_candidate(it)]
    if report_type == 'dinh_ky':
        for it in headings:
            b2 = strip_leading_number(it['text'])
            if re.search(r'(kết quả thí nghiệm|quan trắc|kiểm định).{0,80}(so với|yêu cầu).{0,15}thiết kế'
                         r'|so với yêu cầu thiết kế', b2, re.IGNORECASE):
                score['nd207'] += 3
                signals.append("Có mục 'đánh giá thí nghiệm/quan trắc SO VỚI THIẾT KẾ' (mục 5 mới của NĐ207)")
                break
        for it in headings:
            o = heading_ordinal(it); b2 = strip_leading_number(it['text'])
            if o in (5, 6) and re.search(r'nghiệm thu', b2, re.IGNORECASE) \
                    and not re.search(r'điều kiện|hoàn thành', b2, re.IGNORECASE):
                if o == 6:
                    score['nd207'] += 2; signals.append("Mục 'nghiệm thu' đánh số 6 (NĐ207 — đã dịch do chèn mục 5)")
                else:
                    score['nd06'] += 2; signals.append("Mục 'nghiệm thu' đánh số 5 (đặc trưng NĐ06)")
                break
    else:  # hoan_thanh
        for it in headings:
            b2 = strip_leading_number(it['text'])
            if (re.search(r'(phòng cháy|PCCC)', b2, re.IGNORECASE) and
                    re.search(r'thẩm định|phê duyệt|thẩm duyệt', b2, re.IGNORECASE) and
                    not re.search(r'môi trường', b2, re.IGNORECASE)):
                score['nd207'] += 3
                signals.append("Có mục RIÊNG về PCCC theo thiết kế thẩm duyệt (đặc trưng NĐ207)")
                break
        for it in headings:
            b2 = strip_leading_number(it['text'])
            if re.search(r'môi trường', b2, re.IGNORECASE) and re.search(r'phòng cháy|PCCC', b2, re.IGNORECASE):
                score['nd06'] += 3
                signals.append("Có mục GỘP 'môi trường + PCCC' (đặc trưng NĐ06)")
                break

    if score['nd207'] == 0 and score['nd06'] == 0:
        return 'nd06', 0, signals + [
            "Không thấy dấu hiệu rõ — MẶC ĐỊNH NĐ 06/2021. Ép 'NĐ 207/2026' nếu báo cáo lập theo mẫu mới."]
    if score['nd207'] > score['nd06']:
        return 'nd207', score['nd207'] - score['nd06'], signals
    if score['nd06'] > score['nd207']:
        return 'nd06', score['nd06'] - score['nd207'], signals
    return 'nd06', 0, signals + ["Ngang điểm — mặc định NĐ 06/2021, kiểm tra lại thủ công."]


def report_date(items, override=None):
    """Ngày ghi trên báo cáo → date|None. Thứ tự: tham số ép; 'đến ngày dd/mm/yyyy' (định kỳ);
    dòng '<địa danh>, ngày .. tháng .. năm ..' ở đầu văn bản. KHÔNG lấy ngày hợp đồng/quyết định."""
    import datetime as _dt
    def mk(d, m, y):
        try:
            return _dt.date(int(y), int(m), int(d))
        except ValueError:
            return None
    if override:
        m = re.match(r'\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*$', override)
        d = mk(*m.groups()) if m else None
        if d is None:
            raise SystemExit('--ngay-bao-cao phải có dạng dd/mm/yyyy')
        return d
    head = '\n'.join(it['text'] for it in items[:60])
    m = re.search(r'từ ngày\s*\d{1,2}/\d{1,2}/\d{4}.{0,15}?đến ngày\s*(\d{1,2})/(\d{1,2})/(\d{4})', head, re.I)
    if m:
        return mk(*m.groups())
    m = re.search(r'(?<!đồng)(?:^|\s)[A-ZĐÀ-Ỹ][^\n,.;:]{1,25},\s*ngày\s*(\d{1,2})\.?\s*tháng\s*(\d{1,2})\.?\s*năm\s*(\d{4})', head)
    return mk(*m.groups()) if m else None


def old_template_check(sections_missing, body_headings, report_type, decree):
    """Báo cáo thuộc NĐ 207/2026 nhưng lập theo BỐ CỤC NĐ 06/2021? → câu kết luận | None.
    Dấu hiệu: thiếu đúng mục MỚI của NĐ 207 và các mục sau nó đều lệch -1."""
    if decree != 'nd207':
        return None
    new, total, old = (10, 13, 12) if report_type == 'hoan_thanh' else (5, 9, 8)
    if f'muc_{new}' not in sections_missing:
        return None
    after = [h['ordinal'] - h['kw_muc'] for h in body_headings
             if h.get('ordinal') is not None and h.get('kw_muc') and h['kw_muc'] > new]
    if len(after) < 2 or any(x != -1 for x in after):
        return None
    ten = ('thi công theo thiết kế PCCC được thẩm định, phê duyệt' if new == 10
           else 'đánh giá kết quả thí nghiệm, quan trắc so với yêu cầu thiết kế')
    return (f'SAI MẪU: báo cáo thuộc NĐ 207/2026 nhưng dùng bố cục {old} mục của NĐ 06/2021 — thiếu mục {new} '
            f'({ten}), các mục sau bị lệch số. Phải lập lại theo đủ {total} mục.')


def assess_template(body_headings, report_type, max_muc):
    """Kiểm tra báo cáo có ĐÚNG MẪU / ĐÚNG TRÌNH TỰ Phụ lục IV không.
    body_headings: [{ordinal, kw_muc, text}] — các tiêu đề CÓ ĐÁNH SỐ ở thân.
    Trả (issues[list], severity: 'nghiem_trong'|'nhe'|None).

    Phân biệt mức độ nghiêm trọng của mục 'lạ' (kw=None, không khớp mẫu chuẩn):
      - Nếu mục lạ nằm SAU khi đã đánh đủ max_muc (o > max_muc, vd mục 14 'Đề xuất, kiến nghị'
        thêm SAU mục 13 cuối cùng của mẫu) → chỉ là PHẦN THÊM cuối báo cáo, khá phổ biến và
        không làm sai lệch nội dung 13/12 mục chuẩn → mức NHẸ (nhắc, không đánh trượt).
      - Nếu mục lạ CHEN GIỮA (o <= max_muc, làm gián đoạn trình tự mục chuẩn) hoặc có mục bị
        ĐÁNH SỐ SAI VỊ TRÍ (misnum) → dấu hiệu TRỘN MẪU/sai trình tự thật sự → mức NGHIÊM TRỌNG."""
    issues = []
    extra_mid = 0    # tiêu đề lạ CHEN GIỮA trình tự mục chuẩn (nghiêm trọng)
    extra_after = 0  # tiêu đề lạ THÊM SAU khi đã đủ mục chuẩn (nhẹ, vd 'Đề xuất, kiến nghị')
    misnum_offsets = []   # (kw, o) — nội dung khớp 1 mục chuẩn nhưng đánh SỐ khác vị trí chuẩn
    over = 0
    for h in body_headings:
        o = h.get('ordinal'); kw = h.get('kw_muc'); txt = (h.get('text') or '').strip()
        if o is None:
            continue
        phuluc_like = bool(re.search(r'phụ\s*lục|hình\s*ảnh', txt, re.IGNORECASE))
        if kw is None:
            if not phuluc_like:
                if o > max_muc:
                    extra_after += 1
                    issues.append(f'Mục đánh số {o} ("{txt}") KHÔNG thuộc mẫu Phụ lục IV — có vẻ là '
                                   'phần thêm SAU khi đã đủ mục chuẩn (vd đề xuất/kiến nghị bổ sung), '
                                   'không bắt buộc nhưng nên tách rõ, không đánh số nối tiếp mục chuẩn.')
                else:
                    extra_mid += 1
                    issues.append(f'Mục đánh số {o} ("{txt}") KHÔNG thuộc mẫu Phụ lục IV — mục CHÈN THÊM / không đúng trình tự.')
        else:
            if o != kw:
                misnum_offsets.append(o - kw)
                issues.append(f'Nội dung tương ứng Mục {kw} của mẫu nhưng bị ĐÁNH SỐ {o} — lệch số / sai trình tự mục.')
            if o > max_muc:
                over += 1
    if over:
        issues.append(f'Có mục đánh số vượt quá {max_muc} mục của mẫu chuẩn — thừa mục / không đúng mẫu.')

    # LỆCH SỐ ĐỀU (constant offset): nếu MỌI mục lệch số đều lệch CÙNG một khoảng cố định (vd tất cả
    # +1) — đây là dấu hiệu tác giả đánh số một mục KHÔNG THUỘC mẫu (thường gặp nhất: đánh số luôn cả
    # phần 'Căn cứ' bằng số La Mã I. ở đầu) VÀO CHUNG dãy số với các mục chuẩn, khiến cả dãy bị dịch
    # đều một khoảng — nội dung và TRÌNH TỰ các mục vẫn ĐÚNG, chỉ lệch số hiển thị. Khác hẳn trường hợp
    # lệch số KHÔNG ĐỀU (mỗi mục lệch khác nhau) — đó mới là dấu hiệu THẬT của trộn mẫu/đảo trình tự.
    misnum = len(misnum_offsets)
    misnum_severe = misnum >= 1 and len(set(misnum_offsets)) > 1
    if misnum >= 1 and not misnum_severe:
        issues.append(f'Toàn bộ {misnum} mục lệch số nói trên lệch ĐỀU cùng {misnum_offsets[0]:+d} — '
                       'nhiều khả năng do đánh số một mục ngoài mẫu (vd "Căn cứ") chung dãy số La Mã/'
                       'Ả Rập với các mục chuẩn, làm dịch đều cả dãy; NỘI DUNG và TRÌNH TỰ các mục vẫn '
                       'đúng. Chỉ là lỗi hình thức đánh số, không phải trộn mẫu — nên sửa lại cách đánh '
                       'số cho khớp mẫu nhưng không cần đánh trượt báo cáo.')
    if extra_mid >= 1 or misnum_severe:
        severity = 'nghiem_trong'
    elif extra_after >= 1:
        severity = 'nhe'
    else:
        severity = None
    return issues, severity


# ------------------------------------------------------------ main parsing ---

def find_body_start(items):
    """Trang bìa/lót: mọi thứ trước khối tiêu đề chính thức (BÁO CÁO... ngay trước 'Kính gửi')."""
    kg = None
    for i, it in enumerate(items):
        if it['kind'] == 'p' and re.match(r'^Kính gửi', it['raw'], re.IGNORECASE):
            kg = i; break
    if kg is None:
        return 0
    start = kg
    for j in range(kg - 1, max(-1, kg - 12), -1):
        it = items[j]
        if it['kind'] == 'p' and ('BÁO CÁO' in it['raw'].upper() or 'CỘNG HÒA' in it['raw'].upper()):
            start = j
        elif it['kind'] == 'table' and 'CỘNG HÒA' in it['text'].upper():
            start = j  # bảng letterhead quốc hiệu
    return start


def parse(items, report_type, decree='nd06'):
    kw_map, priority, max_muc = kw_for(report_type, decree)

    body_start = find_body_start(items)
    sections = {'trang_bia': [], 'mo_dau': []}
    tables_count = {}
    appendices = []      # [{ten, key}]
    body_headings = []   # tiêu đề CÓ đánh số ở thân (kiểm tra đúng mẫu/trình tự)
    current = 'mo_dau'
    in_appendix = False
    last_muc = 0
    fmt_seen = set()     # định dạng số của các tiêu đề mục đã khớp ('roman'/'decimal')
    has_gst_sign = False
    has_daidien_sign = False

    tables_struct = []   # v2.1: [{'section': key, 'rows': [[cell,...],...]}] cho luật nội dung
    for idx, it in enumerate(items):
        if it['kind'] == 'table' and idx >= body_start and it.get('grid'):
            tables_struct.append({'section': None, 'rows': it['grid'], '_idx': idx})
        txt_for_sign = it['text']
        if re.search(r'GIÁM SÁT TRƯỞNG|TVGS TRƯỞNG|T\.?GIÁM SÁT', txt_for_sign, re.IGNORECASE):
            has_gst_sign = True
        if re.search(r'ĐẠI DIỆN|TỔNG GIÁM ĐỐC|GIÁM ĐỐC', txt_for_sign) and 'NHÀ THẦU' not in txt_for_sign.upper():
            has_daidien_sign = True

        if idx < body_start:
            sections['trang_bia'].append(it['text'] if it['kind'] == 'p'
                                          else '[BẢNG] ' + it['text'].replace('\n', ' / '))
            continue

        if it['kind'] == 'table':
            # Phát hiện tiêu đề phụ lục nằm trong bảng (vd "PHỤ LỤC I | NĂNG LỰC...")
            first_line = it['text'].split('\n')[0].strip() if it['text'] else ''
            if (it['rows'] <= 2 and
                    re.match(r'^phụ\s*lục\s*([IVX]+|\d{1,2})\b', first_line, re.IGNORECASE)):
                in_appendix = True
                key = f'phu_luc_{len(appendices) + 1}'
                appendices.append({'ten': first_line, 'key': key})
                current = key
                sections.setdefault(current, []).append(it['text'])
                tables_count[current] = tables_count.get(current, 0) + 1
                if tables_struct and tables_struct[-1]['_idx'] == idx:
                    tables_struct[-1]['section'] = current
                continue
            sections.setdefault(current, []).append(f"[BẢNG {it['rows']}x{it['cols']}]\n{it['text']}")
            tables_count[current] = tables_count.get(current, 0) + 1
            if tables_struct and tables_struct[-1]['_idx'] == idx:
                tables_struct[-1]['section'] = current
            continue

        t = it['text']

        # --- TIÊU ĐỀ MỤC CHÍNH? (ưu tiên; CÓ THỂ KHÔI PHỤC nếu đang lỡ vào chế độ phụ lục) ---
        is_head = is_heading_candidate(it)
        stripped = strip_leading_number(t) if is_head else t
        muc_here = None
        if is_head and not RE_CAN_CU.match(stripped) and not RE_KET_LUAN.match(stripped):
            ofmt, ordn = ordinal_format(it)
            m_kw = match_keywords(t, kw_map, priority)
            if fmt_seen and ofmt and ofmt not in fmt_seen:
                # kiểu đánh số khác với tiêu đề cấp 1 đã xác lập → là TIÊU ĐỀ CON, không đổi mục
                muc_here = None
            elif m_kw is not None and (not in_appendix or m_kw > last_muc):
                # khi ĐANG ở phụ lục: chỉ thoát ra nếu đây là mục chính TIẾP THEO (số lớn hơn mục gần nhất)
                muc_here = m_kw
            elif ordn is not None and 1 <= ordn <= max_muc and ordn == last_muc + 1:
                muc_here = ordn
            if muc_here is not None and ofmt:
                fmt_seen.add(ofmt)
            # Ghi nhận TIÊU ĐỀ CÓ ĐÁNH SỐ ở thân (phục vụ kiểm tra ĐÚNG MẪU / ĐÚNG TRÌNH TỰ).
            # CHỈ ghi nhận 2 trường hợp:
            #  (a) tiêu đề THỰC SỰ được công nhận là một mục (muc_here có giá trị) — dùng muc_here
            #      (kết quả đã giải quyết, từ khớp từ khóa HOẶC suy theo trình tự số liên tục) thay
            #      vì m_kw thô, vì nhiều báo cáo diễn đạt tiêu đề mục khác chút so với từ khóa mẫu
            #      (m_kw=None) nhưng VẪN được parse() chấp nhận đúng vị trí qua trình tự liên tục.
            #  (b) tiêu đề NỐI TIẾP ngay sau mục cuối cùng nhưng VƯỢT max_muc — phần thêm cuối báo
            #      cáo (vd 'Đề xuất, kiến nghị' đánh số 14 sau khi đã đủ 13 mục NĐ207, hoặc 'Kết
            #      luận và kiến nghị' đánh số La Mã XIII sau 12 mục NĐ06) — vẫn ghi nhận (kw_muc=None)
            #      để assess_template nêu thành lưu ý NHẸ, không phải mục CHÈN GIỮA.
            # Các tiêu đề đánh số RỜI RẠC không nối tiếp trình tự (vd danh sách liệt kê lại 1,2,3...
            # bên trong nội dung một mục) bị loại — chúng không phải tiêu đề mục thật.
            is_trailing_extra = (muc_here is None and ordn is not None
                                  and ordn == last_muc + 1 and ordn > max_muc)
            if ordn is not None and not in_appendix and not RE_PHU_LUC.match(stripped) \
                    and (muc_here is not None or is_trailing_extra):
                body_headings.append({'ordinal': ordn, 'kw_muc': muc_here, 'text': stripped[:70]})

        if muc_here is not None:
            # Gặp tiêu đề mục chính tiếp theo => nếu đang ở phụ lục thì THOÁT RA. Lý do: nhiều báo cáo
            # chèn 'Phụ lục I.1: bảng năng lực...' GIỮA thân (minh họa cho mục 2), không phải hết báo cáo.
            in_appendix = False
            current = f'muc_{muc_here}'
            last_muc = max(last_muc, muc_here)
            sections.setdefault(current, []).append(t)
            continue

        # --- phụ lục / hình ảnh (chỉ khi KHÔNG phải tiêu đề mục chính) ---
        if it['kind'] == 'p' and len(t) < 150 and (RE_PHU_LUC.match(t.strip()) or
                (RE_HINH_ANH.search(t) and it['caps'])):
            in_appendix = True
            key = f'phu_luc_{len(appendices) + 1}'
            appendices.append({'ten': t.strip(), 'key': key})
            current = key
            sections.setdefault(current, []).append(t)
            continue

        # --- căn cứ / kết luận ---
        if not in_appendix and is_head:
            if RE_CAN_CU.match(stripped):
                current = 'can_cu'
                sections.setdefault(current, []).append(t)
                continue
            if RE_KET_LUAN.match(stripped):
                # với báo cáo định kỳ, "Kết luận" thực chất là mục cuối (đề xuất/kiến nghị)
                current = f'muc_{max_muc}' if (report_type == 'dinh_ky') else 'ket_luan'
                sections.setdefault(current, []).append(t)
                last_muc = max_muc if report_type == 'dinh_ky' else last_muc
                continue

        sections.setdefault(current, []).append(t)

    out = {}
    for k, lines in sections.items():
        text = '\n'.join(lines).strip()
        if text:
            out[k] = text

    out['_tables'] = [{'section': t['section'], 'rows': t['rows']}
                      for t in tables_struct if t['section']]

    expected = [f'muc_{i}' for i in range(1, max_muc + 1)]
    found = [k for k in expected if k in out]
    missing = [k for k in expected if k not in out]

    body_text = '\n'.join(out.get(k, '') for k in ['mo_dau', 'can_cu'] + expected + ['ket_luan'])
    refs = sorted(set(m.group(0).strip() for m in
                      re.finditer(r'[Pp]hụ lục\s+(?:[IVX]+|\d{1,2})\b(?!\s*(?:của\s+)?(?:Nghị định|NĐ|Thông tư|TT))', body_text)))

    # --- đánh SỐ cho từng phụ lục (từ tiêu đề; nếu tiêu đề bị cắt dòng thì nội suy theo thứ tự) ---
    def _ref_num(s):
        s = s.strip().upper()
        return int(s) if s.isdigit() else roman_to_int(s)

    prev_so = 0
    for a in appendices:
        m = re.search(r'PHỤ\s*LỤC\s*[:\.]?\s*([IVX]+\b|\d{1,2})', a['ten'].upper())
        if m is None:  # tiêu đề không có số (vd 'MỘT SỐ HÌNH ẢNH...') → thử tìm trong nội dung đầu
            m = re.search(r'PHỤ\s*LỤC\s*[:\.]?\s*([IVX]+\b|\d{1,2})', out.get(a['key'], '')[:120].upper())
        a['so'] = _ref_num(m.group(1)) if m else prev_so + 1
        prev_so = a['so']

    # --- mục nào dẫn chiếu phụ lục nào ("Xem phụ lục III" → muc_4: [3]) ---
    refs_per_muc = {}
    for k in ['mo_dau', 'can_cu'] + expected + ['ket_luan']:
        txt = out.get(k, '')
        nums = sorted(set(_ref_num(m.group(1)) for m in
                          re.finditer(r'[Pp]hụ\s*lục\s*[:\s]?\s*([IVX]+\b|\d{1,2}\b)(?!\s*(?:của\s+)?(?:Nghị định|NĐ|Thông tư|TT))', txt)))
        if nums:
            refs_per_muc[k] = nums

    template_issues, template_severity = assess_template(body_headings, report_type, max_muc)
    _old = old_template_check(missing, body_headings, report_type, decree)
    if _old:
        template_issues = [_old] + [x for x in template_issues if 'lệch ĐỀU' not in x]
        template_severity = 'nghiem_trong'

    meta = {
        'sections_found': found,
        'sections_missing': missing,
        'so_muc_chuan': max_muc,
        'body_headings': body_headings,
        'template_issues': template_issues,
        'template_severity': template_severity,
        'tables_per_section': tables_count,
        'trang_bia_detected': bool(out.get('trang_bia')),
        'phu_luc_found': appendices,
        'phu_luc_referenced_in_body': refs,
        'phu_luc_refs_per_muc': refs_per_muc,
        'chu_ky': {'giam_sat_truong': has_gst_sign, 'dai_dien_phap_luat': has_daidien_sign},
    }
    return out, meta


def trich_xuat(path, loai=None, nghidinh=None, ngay_bao_cao=None, ten_file=None):
    """Đọc file báo cáo → dict trích xuất (dùng chung cho dòng lệnh và app). ngay_bao_cao: 'dd/mm/yyyy'."""
    low = path.lower()
    if low.endswith('.pdf'):
        items = walk_pdf(path)
    elif low.endswith(('.md', '.markdown', '.txt')):
        items = walk_docx(text_to_docx(path))
    else:
        items = walk_docx(path)
    rtype, conf, signals = detect_type(items, loai)
    if rtype == 'unknown':
        rtype = 'hoan_thanh'
        signals.append('KHÔNG chắc chắn loại báo cáo — mặc định hoan_thanh, hãy kiểm tra lại hoặc dùng --type')

    decree, dconf, dsignals = detect_decree(items, rtype, nghidinh)
    # Mốc pháp lý: NĐ 207/2026 hiệu lực 01/7/2026 → chọn mẫu theo NGÀY GHI TRÊN BÁO CÁO
    rdate = report_date(items, ngay_bao_cao)
    if rdate and not nghidinh:
        by_date = 'nd207' if (rdate.year, rdate.month) >= (2026, 7) else 'nd06'
        if by_date == 'nd207' and decree != 'nd207':
            dsignals.append(f"Báo cáo ghi ngày {rdate:%d/%m/%Y} (từ 01/7/2026) → phải theo NĐ 207/2026, "
                            "dù cấu trúc/căn cứ giống NĐ 06/2021")
            decree, dconf = 'nd207', 10
        elif by_date == 'nd06' and decree == 'nd207':
            dsignals.append(f"LƯU Ý: báo cáo ghi ngày {rdate:%d/%m/%Y} (trước 01/7/2026) nhưng có dấu hiệu mẫu "
                            "NĐ 207/2026 — kiểm tra lại ngày")
    sections, meta = parse(items, rtype, decree)
    output = {
        '_meta': {
            'source_file': ten_file or os.path.basename(path),
            'loai_bao_cao': rtype,
            'nghi_dinh': decree,
            'do_tin_cay': conf,
            'do_tin_cay_nghi_dinh': dconf,
            'dau_hieu_nhan_dien': signals,
            'dau_hieu_nghi_dinh': dsignals,
            'ngay_bao_cao': rdate.isoformat() if rdate else None,
            **meta,
        },
        **sections,
    }
    return output


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--type', choices=['dinh_ky', 'hoan_thanh'], help='Ép loại báo cáo')
    ap.add_argument('--nghidinh', choices=['nd06', 'nd207'],
                    help='Ép nghị định: nd06 (06/2021) hoặc nd207 (207/2026)')
    ap.add_argument('--ngay-bao-cao', help='Ngày ghi trên báo cáo dd/mm/yyyy (dùng khi ngày viết tay/scan không đọc được)')
    ap.add_argument('--output-json', action='store_true')
    ap.add_argument('--output-file')
    args = ap.parse_args()

    if not os.path.exists(args.path):
        print(json.dumps({'error': f'File not found: {args.path}'})); sys.exit(1)

    output = trich_xuat(args.path, args.type, args.nghidinh, args.ngay_bao_cao)
    sections = output
    decree, rtype = output['_meta']['nghi_dinh'], output['_meta']['loai_bao_cao']
    conf, dconf = output['_meta']['do_tin_cay'], output['_meta']['do_tin_cay_nghi_dinh']
    js = json.dumps(output, ensure_ascii=False, indent=2)
    if args.output_file:
        with open(args.output_file, 'w', encoding='utf-8') as f:
            f.write(js)
        print(f'Saved to {args.output_file}')
    if args.output_json:
        print(js)
    if not args.output_json and not args.output_file or args.output_file:
        m = output['_meta']
        nd_label = 'NĐ 207/2026' if decree == 'nd207' else 'NĐ 06/2021'
        so_muc = m['so_muc_chuan']
        print(f"File: {m['source_file']}")
        print(f"Loại báo cáo: {'ĐỊNH KỲ' if rtype=='dinh_ky' else 'HOÀN THÀNH'} — {nd_label} "
              f"({so_muc} mục, PL IV{'a' if rtype=='dinh_ky' else 'b'}) "
              f"[tin cậy loại: {conf}, tin cậy nghị định: {dconf}]")
        for s in m['dau_hieu_nhan_dien']: print(f'  • {s}')
        print(f"Nghị định áp dụng: {nd_label}")
        for s in m['dau_hieu_nghi_dinh']: print(f'  • {s}')
        print(f"Trang bìa/lót: {'CÓ — đã tách riêng' if m['trang_bia_detected'] else 'không phát hiện'}")
        print(f"Mục tìm thấy: {len(m['sections_found'])}/{m['so_muc_chuan']}")
        if m['sections_missing']: print(f"  THIẾU: {', '.join(m['sections_missing'])}")
        for k in ['trang_bia','mo_dau','can_cu'] + [f'muc_{i}' for i in range(1, m['so_muc_chuan']+1)] + ['ket_luan']:
            if k in sections:
                ntb = m['tables_per_section'].get(k, 0)
                preview = sections[k][:75].replace('\n', ' ')
                print(f"  {k}: {len(sections[k])} ký tự, {ntb} bảng — {preview}...")
        print(f"Phụ lục trong file: {len(m['phu_luc_found'])}")
        for a in m['phu_luc_found']: print(f"  • {a['ten'][:80]} ({a['key']})")
        if m['phu_luc_referenced_in_body']:
            print(f"Phụ lục được dẫn chiếu trong thân: {', '.join(m['phu_luc_referenced_in_body'])}")
        ck = m['chu_ky']
        print(f"Chữ ký: GST={'CÓ' if ck['giam_sat_truong'] else 'THIẾU'}, Đại diện PL={'CÓ' if ck['dai_dien_phap_luat'] else 'THIẾU/không cần (định kỳ)'}")


if __name__ == '__main__':
    main()
