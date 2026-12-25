#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
content_rules.py v2.2 — LUẬT NỘI DUNG cho Tầng 1 (rule-based, KHÔNG dùng AI)

Mục đích: giảm "PASS giả" của Tầng 1 — các mục có đủ từ khóa nhưng nội dung sai/mâu thuẫn.
Đọc lưới bảng đầy đủ `_tables` do extract_sections.py v2.1 sinh ra.

  R1  Cộng lũy kế: "Kỳ trước + Kỳ này = Lũy kế" (bảng vật tư, tiến độ); cảnh báo % > 100
  R2  Ngày bất thường: năm không đủ 4 chữ số, năm ngoài khoảng dự án, ngày thực tế sau
      ngày kết thúc kỳ, kế hoạch – thực tế lệch > 240 ngày (nghi nhầm năm)
  R3  Nhãn đánh giá tiến độ trái với ngày/%: "HT chậm" nhưng xong trước hạn, "Đảm bảo" nhưng
      xong sau hạn, ghi hoàn thành khi < 100%, quá hạn mà để trống đánh giá
  R4  Bảng ATLĐ chấm "Đạt" toàn bộ trong khi báo cáo có biên bản vi phạm/mất an toàn
  R5  Mục thí nghiệm phải có bảng KẾT QUẢ thí nghiệm (số mẫu, đạt/không đạt) — bảng vật tư
      nhập về không được tính
  R6  Loại phụ lục dẫn chiếu không khớp mục (vd phụ lục "văn bản phát hành" không thay được
      danh mục tồn tại) → không gộp vào mục khi chấm
  R7  Kiểm định thiết bị: để trống số/ngày/hạn kiểm định; hạn đã hết hoặc hết trong 30 ngày
  R8  Mục ngoài mẫu ("Nội dung khác"), bảng chỉ có dòng mẫu, dòng trống trong bảng
  R9  Báo cáo HOÀN THÀNH phải do CÔNG TY gửi Chủ đầu tư, không phải "Đoàn TVGS báo cáo"
  R10 Trích dẫn pháp lý sai/hết hiệu lực (Phụ lục VIa/VIb gắn NĐ 207/2026, NĐ 15/2021, NĐ 175/2024...)
  R11 Gói thầu có ở mục năng lực nhưng không có ở mục khối lượng – tiến độ (và ngược lại)
  R12 Danh mục thay đổi thiết kế: ngày duyệt sau ngày báo cáo; không có cột người ký/phê duyệt
  R13 Đánh giá hình thức: công năng chỉ có ở tiêu đề; quy trình vận hành "phù hợp biện pháp thi công";
      thí nghiệm không dẫn số/ngày duyệt kế hoạch
  R14 Cột "khối lượng theo hợp đồng" chỉ ghi %, không có khối lượng
  R15 Tiêu đề mục thiếu chữ, bị cắt cụt so với Phụ lục IVb NĐ 207/2026 (báo cáo hoàn thành)

Mỗi phát hiện: {id, ten, muc, muc_do: LOI|CANH_BAO, noi_dung, vi_du: [...]}
Có thể tắt từng luật: run(..., disabled={'R3','R8'})
"""

import re
import datetime as dt

VERSION = '2.3.0'
RULES_22 = {'R9', 'R10', 'R11', 'R12', 'R13', 'R14'}   # luật thêm ở v2.2; --engine 2.1 bỏ các luật này
RULES_23 = {'R15'}   # luật thêm ở v2.3; --engine 2.2 và 2.1 bỏ luật này

RULE_NAMES = {
    'R1': 'Cộng lũy kế',
    'R2': 'Ngày tháng bất thường',
    'R3': 'Nhãn đánh giá tiến độ',
    'R4': 'ATLĐ "Đạt" mâu thuẫn biên bản vi phạm',
    'R5': 'Bảng kết quả thí nghiệm',
    'R6': 'Loại phụ lục dẫn chiếu',
    'R7': 'Kiểm định thiết bị',
    'R8': 'Mục ngoài mẫu / bảng mẫu / dòng trống',
    'R9': 'Chủ thể báo cáo hoàn thành',
    'R10': 'Trích dẫn pháp lý',
    'R11': 'Gói thầu không khớp giữa các mục',
    'R12': 'Danh mục thay đổi thiết kế',
    'R13': 'Đánh giá hình thức',
    'R14': 'Khối lượng chỉ ghi %',
    'R15': 'Tiêu đề mục so với mẫu',
}

MAX_VD = 8   # số ví dụ tối đa in ra cho mỗi phát hiện


# ------------------------------------------------------------------ tiện ích ---

def low(s):
    return (s or '').lower().replace('luỹ', 'lũy')


def parse_num(s):
    """Số kiểu Việt Nam: '1.500' = 1500; '5.998,91' = 5998.91; '2956,5' = 2956.5; '70%' = 70."""
    if s is None:
        return None
    s = str(s).strip().replace('%', '').replace(' ', '').replace(' ', '')
    if not s or s in ('-', '—', '–'):
        return None
    if not re.fullmatch(r'-?[\d.,]+', s):
        return None
    if '.' in s and ',' in s:
        s = s.replace('.', '').replace(',', '.')
    elif ',' in s:
        s = s.replace(',', '.') if s.count(',') == 1 else s.replace(',', '')
    elif '.' in s:
        if re.fullmatch(r'-?\d{1,3}(\.\d{3})+', s):
            s = s.replace('.', '')
    try:
        return float(s)
    except ValueError:
        return None


RE_DATE = re.compile(r'(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{2,4})(?!\d)')
RE_MONTH = re.compile(r'^\s*(\d{1,2})\s*/\s*(\d{4})\s*$')


def parse_date(s):
    """→ {'d': date|None, 'prec': 'day'|'month', 'year': int, 'bad_year': bool, 'raw': s} hoặc None"""
    if not s:
        return None
    m = RE_DATE.search(s)
    if m:
        d, mo, y = m.group(1), m.group(2), m.group(3)
        bad = len(y) != 4
        yi = int(y)
        try:
            val = dt.date(yi, int(mo), int(d)) if not bad else None
        except ValueError:
            val = None; bad = True
        return {'d': val, 'prec': 'day', 'year': yi, 'bad_year': bad, 'raw': s.strip()}
    m = RE_MONTH.match(s)
    if m:
        yi = int(m.group(2))
        try:
            val = dt.date(yi, int(m.group(1)), 1)
        except ValueError:
            val = None
        return {'d': val, 'prec': 'month', 'year': yi, 'bad_year': False, 'raw': s.strip()}
    return None


def report_period(ex):
    nb = ex.get('_meta', {}).get('ngay_bao_cao')
    if nb:
        a, _ = _report_period_text(ex)
        return a, dt.date.fromisoformat(nb)
    return _report_period_text(ex)


def _report_period_text(ex):
    txt = ' '.join([ex.get('mo_dau', ''), ex.get('trang_bia', ''), ex.get('can_cu', '')])
    m = re.search(r'từ ngày\s*(\d{1,2}/\d{1,2}/\d{4}).{0,15}?đến ngày\s*(\d{1,2}/\d{1,2}/\d{4})', txt, re.I)
    if m:
        a, b = parse_date(m.group(1)), parse_date(m.group(2))
        if a and b and a['d'] and b['d']:
            return a['d'], b['d']
    m = re.search(r'ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})', txt, re.I)
    if m:
        try:
            end = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            return None, end
        except ValueError:
            pass
    return None, None


def fmt(d):
    return d.strftime('%d/%m/%Y') if d else '?'


def section_name(criteria, key):
    return (criteria.get(key, {}) or {}).get('ten', '') if key else ''


def find_muc(criteria, pattern):
    for k in sorted([k for k in criteria if k.startswith('muc_')], key=lambda x: int(x[4:])):
        if re.search(pattern, criteria[k].get('ten', ''), re.I):
            return k
    return None


def is_roman(s):
    return bool(re.fullmatch(r'[IVXLC]+(\.\d+)?', (s or '').strip()))


# --------------------------------------------------------- phân tích bảng ---

def header_info(rows):
    """Tìm các cột đặc trưng trong 3 dòng đầu."""
    info = {'prev': None, 'cur': None, 'tot': None, 'plan': None, 'act': None, 'eval': None,
            'hdr_end': 0, 'pct': False}
    for ri, r in enumerate(rows[:3]):
        cells = [low(c) for c in r]
        hit = False
        for ci, c in enumerate(cells):
            if not c:
                continue
            if 'kỳ trước' in c and info['prev'] is None:
                info['prev'] = ci; hit = True
            elif 'lũy kế' in c and ('kỳ này' in c or 'hoàn thành' in c) and info['tot'] is None:
                info['tot'] = ci; hit = True
            elif 'kỳ này' in c and 'lũy kế' not in c and info['cur'] is None:
                info['cur'] = ci; hit = True
            elif c.strip() in ('kế hoạch', 'bắt đầu') and info['plan'] is None:
                info['plan'] = ci; hit = True
            elif c.strip() in ('thực tế', 'kết thúc') and info['act'] is None:
                info['act'] = ci; hit = True
            elif 'đánh giá' in c and info['eval'] is None:
                info['eval'] = ci; hit = True
            if '%' in c:
                info['pct'] = True
        if hit:
            info['hdr_end'] = ri + 1
    # cột "Đánh giá" nằm SAU cột Thực tế (bù lệch khi tiêu đề gộp ô)
    if info['act'] is not None:
        if info['eval'] is None or info['eval'] <= info['act']:
            ncol = max(len(r) for r in rows)
            info['eval'] = info['act'] + 1 if info['act'] + 1 < ncol else None
    return info


def cell(r, i):
    return r[i].replace('*', '').strip() if i is not None and i < len(r) and r[i] else ''


def sec_name(sec):
    if not sec:
        return '?'
    return {'mo_dau': 'Mở đầu', 'trang_bia': 'Trang bìa', 'can_cu': 'Căn cứ', 'ket_luan': 'Kết luận'}.get(
        sec, sec.replace('muc_', 'Mục ').replace('phu_luc_', 'Phụ lục '))


def vn(x):
    """Định dạng số kiểu Việt Nam: 11480 → '11.480'; 2956.5 → '2.956,5'."""
    s_ = f'{x:,.2f}'.rstrip('0').rstrip('.')
    return s_.replace(',', '§').replace('.', ',').replace('§', '.')


def row_labels(rows, start):
    """Sinh nhãn vị trí cho từng dòng: 'Nhóm › Hạng mục › Dòng'."""
    block = group = item = ''
    out = []
    for r in rows[start:]:
        c0, c1 = cell(r, 0), cell(r, 1)
        others = [c for c in r[2:] if c and c.replace('*', '').strip()]
        if re.fullmatch(r'[IVXLC]+', c0) and (not block or re.search(r'block|tòa|toà|cc\s?\d|công ty|nhà thầu', c1, re.I)):
            block = re.sub(r'\s*\(.*?\)', '', c1 or c0); group = item = ''   # Block / nhóm lớn
        elif re.fullmatch(r'[IVXLC]+', c0):                    # số La Mã lặp lại bên trong Block → nhóm con
            group = c1 or c0; item = ''
        elif re.fullmatch(r'[IVX]+\.\d+|[a-z](\.\d+)?', c0):     # nhóm con
            group = c1 or c0; item = ''
        elif re.fullmatch(r'\d+(\.\d+)?', c0) and not others:
            item = c1
        elif re.fullmatch(r'\d+(\.\d+)?', c0):
            item = ''
        parts = [p for p in (block, group, item, c1 or c0) if p]
        dedup = []
        for p in parts:
            if not dedup or dedup[-1] != p:
                dedup.append(p)
        out.append(' › '.join(dedup)[:140])
    return out


def loc(t, criteria, label):
    return f"[{sec_name(t['section'])}] {label}"


# ------------------------------------------------------------------- luật ---

def r1_r2_r3(ex, criteria, k_start, k_end):
    f1, f1pct, f2, f3 = [], [], [], []
    for t in ex.get('_tables', []):
        rows = t['rows']
        if len(rows) < 2:
            continue
        h = header_info(rows)
        labels = row_labels(rows, h['hdr_end'])
        for off, r in enumerate(rows[h['hdr_end']:]):
            lb = loc(t, criteria, labels[off])
            # R1 — cộng lũy kế
            tot = cur = prev = None
            if h['tot'] is not None and (h['prev'] is not None or h['cur'] is not None):
                prev, cur, tot = parse_num(cell(r, h['prev'])), parse_num(cell(r, h['cur'])), parse_num(cell(r, h['tot']))
                pct_tbl = h['pct'] or h['plan'] is not None
                over = None
                if pct_tbl:
                    for v, nm in ((prev, 'kỳ trước'), (cur, 'kỳ này'), (tot, 'lũy kế')):
                        if v is not None and v > 100:
                            over = f"{lb}: {nm} = {v:g}% (> 100%)"
                            break
                if over:
                    f1pct.append(over)
                elif tot is not None and (prev is not None or cur is not None):
                    exp = (prev or 0) + (cur or 0)
                    if abs(tot - exp) > max(1.0, 0.002 * abs(tot)):
                        f1.append(f"{lb}: kỳ trước {cell(r, h['prev']) or '0'} + kỳ này {cell(r, h['cur']) or '0'} "
                                  f"= {vn(exp)} ≠ lũy kế ghi {cell(r, h['tot'])}")
            # R2/R3 — ngày tháng & nhãn đánh giá
            if h['plan'] is None or h['act'] is None:
                continue
            pd_, ad_ = parse_date(cell(r, h['plan'])), parse_date(cell(r, h['act']))
            n_f2 = len(f2)
            for dd, nm in ((pd_, 'kế hoạch'), (ad_, 'thực tế')):
                if not dd:
                    continue
                if dd['bad_year']:
                    f2.append(f"{lb}: ngày {nm} '{dd['raw']}' sai định dạng năm")
                elif k_end and not (k_end.year - 3 <= dd['year'] <= k_end.year + 2):
                    f2.append(f"{lb}: ngày {nm} '{dd['raw']}' có năm bất thường")
            if ad_ and ad_['d'] and ad_['prec'] == 'day' and k_end and ad_['d'] > k_end:
                f2.append(f"{lb}: ngày thực tế {fmt(ad_['d'])} SAU ngày kết thúc kỳ báo cáo {fmt(k_end)}")
            day_ok = bool(pd_ and ad_ and pd_['d'] and ad_['d'] and pd_['prec'] == ad_['prec'] == 'day')
            if day_ok and abs((ad_['d'] - pd_['d']).days) > 240:
                f2.append(f"{lb}: kế hoạch {fmt(pd_['d'])} – thực tế {fmt(ad_['d'])} lệch "
                          f"{abs((ad_['d'] - pd_['d']).days)} ngày (nghi nhầm năm)")
            if len(f2) > n_f2:
                day_ok = False          # ngày đã sai → không so nhãn theo ngày (tránh báo trùng)
            lab = low(cell(r, h['eval']))
            lk = parse_num(cell(r, h['tot'])) if h['tot'] is not None else None
            if lab:
                is_ht = bool(re.search(r'\bht\b|hoàn thành', lab))
                if 'đảm bảo' in lab and day_ok and ad_['d'] > pd_['d']:
                    f3.append(f"{lb}: ghi 'Đảm bảo' nhưng thực tế {fmt(ad_['d'])} sau kế hoạch {fmt(pd_['d'])}")
                elif is_ht and lk is not None and lk < 100:
                    f3.append(f"{lb}: ghi '{cell(r, h['eval'])}' nhưng lũy kế mới {lk:g}%")
                elif is_ht and 'chậm' in lab and day_ok and ad_['d'] <= pd_['d']:
                    f3.append(f"{lb}: ghi 'HT chậm' nhưng xong {fmt(ad_['d'])} — đúng/trước kế hoạch {fmt(pd_['d'])}")
                elif not is_ht and 'chậm' in lab and lk is not None and lk >= 100 and ad_:
                    f3.append(f"{lb}: đã đạt 100% (thực tế {ad_['raw']}) nhưng vẫn ghi '{cell(r, h['eval'])}'")
            else:
                if (pd_ and pd_['d'] and pd_['prec'] == 'day' and k_end and pd_['d'] < k_end
                        and (lk is None or lk < 100) and not ad_):
                    f3.append(f"{lb}: quá hạn kế hoạch {fmt(pd_['d'])}, lũy kế "
                              f"{('%g%%' % lk) if lk is not None else 'trống'} nhưng KHÔNG có đánh giá")
    out = []
    if f1:
        out.append({'id': 'R1', 'muc': None, 'muc_do': 'LOI',
                    'noi_dung': f'{len(f1)} dòng cộng lũy kế sai (Kỳ trước + Kỳ này ≠ Lũy kế)', 'vi_du': f1})
    if f1pct:
        out.append({'id': 'R1', 'muc': None, 'muc_do': 'LOI',
                    'noi_dung': f'{len(f1pct)} dòng tiến độ có giá trị vượt 100%', 'vi_du': f1pct})
    if f2:
        out.append({'id': 'R2', 'muc': None, 'muc_do': 'LOI',
                    'noi_dung': f'{len(f2)} ngày tháng bất thường trong bảng tiến độ', 'vi_du': f2})
    if f3:
        out.append({'id': 'R3', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': f'{len(f3)} dòng có nhãn đánh giá tiến độ không khớp ngày / % thực hiện',
                    'vi_du': f3})
    return out


OK_VALUES = re.compile(r'^(đạt|tốt|đảm bảo|ok|phù hợp|có)$', re.I)
RE_VIOL = re.compile(
    r'mất an toàn|không an toàn|mất vệ sinh|vi phạm[^\n|]{0,40}(an toàn|atlđ|bhlđ|bảo hộ|vệ sinh)'
    r'|tai nạn lao động\s+(xảy ra|làm)|không (bố trí|có) sàn thao tác|không (đeo|trang bị)[^\n|]{0,25}(dây|mũ|bảo hộ)',
    re.I)


def r4_atld(ex, criteria):
    atld_muc = find_muc(criteria, r'ATLĐ|an toàn') or 'muc_3'
    kn_muc = find_muc(criteria, r'^Đề xuất|kiến nghị')
    all_ok_tables = 0
    for t in ex.get('_tables', []):
        if t['section'] != atld_muc:
            continue
        rows = t['rows']
        txt = low(' '.join(' '.join(r) for r in rows[:3]))
        if 'đánh giá' not in txt:
            continue
        body = ' '.join(' '.join(r) for r in rows).lower()
        if 'an toàn' not in body:
            continue
        evals = []
        for r in rows[1:]:
            vals = [c.strip() for c in r[2:] if c and c.strip()]
            if vals:
                evals.append(vals[0])
        if len(evals) >= 5 and all(OK_VALUES.match(v) for v in evals):
            all_ok_tables += 1
    if not all_ok_tables:
        return []
    viol = []
    for k, v in ex.items():
        if k.startswith('_') or k in ('trang_bia', kn_muc) or not isinstance(v, str):
            continue
        for line in v.split('\n'):
            if RE_VIOL.search(line):
                nm = sec_name(k)
                viol.append(f"[{nm}] {line.strip()[:120]}")
    if not viol:
        return []
    return [{'id': 'R4', 'muc': atld_muc, 'muc_do': 'LOI',
             'noi_dung': f'{all_ok_tables} bảng ATLĐ chấm "Đạt" toàn bộ, nhưng báo cáo có {len(viol)} '
                         f'dòng ghi nhận vi phạm / mất an toàn — đang chấm HỒ SƠ kế hoạch, không phải THỰC HIỆN',
             'vi_du': viol}]


RE_TN_RESULT = re.compile(r'không đạt|số (tổ )?mẫu|số lần|số lượng mẫu|kết quả thí nghiệm|r\s?28|r\s?7\b|cường độ|'
                          r'^đạt$|chỉ tiêu', re.I)


def apx_map(ex):
    return {a.get('so'): a for a in ex.get('_meta', {}).get('phu_luc_found', []) if a.get('so')}


def r5_thi_nghiem(ex, criteria):
    tn = find_muc(criteria, r'^Thống kê thí nghiệm|^Thí nghiệm')
    if not tn or tn not in ex:
        return []
    keys = {tn}
    am = apx_map(ex)
    for n in ex.get('_meta', {}).get('phu_luc_refs_per_muc', {}).get(tn, []):
        if n in am:
            keys.add(am[n]['key'])
    tbls = [t for t in ex.get('_tables', []) if t['section'] in keys]
    for t in tbls:
        hdr = [c for r in t['rows'][:3] for c in r if c]
        if any(RE_TN_RESULT.search(c.strip()) for c in hdr):
            return []
    vat_tu = sum(1 for t in tbls if re.search(r'nhà cung cấp|vật tư|vật liệu',
                                              low(' '.join(' '.join(r) for r in t['rows'][:2]))))
    nd = (f'{section_name(criteria, tn)}: có {len(tbls)} bảng'
          + (f' (trong đó {vat_tu} bảng thống kê vật tư nhập về)' if vat_tu else '')
          + ' nhưng KHÔNG có bảng KẾT QUẢ thí nghiệm (loại TN, số mẫu, đạt/không đạt) cho từng nhà thầu')
    if not tbls:
        nd = f'{section_name(criteria, tn)}: không có bảng nào — thiếu bảng thống kê thí nghiệm'
    return [{'id': 'R5', 'muc': tn, 'muc_do': 'LOI', 'noi_dung': nd, 'vi_du': []}]


TOPIC_OK = [
    (r'^Tồn tại', r'tồn tại|khiếm khuyết|ncr|không phù hợp|sự cố|defect|lỗi'),
    (r'^Thống kê thí nghiệm|^Thí nghiệm', r'thí nghiệm|vật liệu|vật tư|mẫu|kiểm tra'),
    (r'^Năng lực', r'năng lực|nhân sự|máy|thiết bị|chỉ huy'),
    (r'nghiệm thu', r'nghiệm thu'),
    (r'thay đổi thiết kế', r'thiết kế'),
]


def r6_phu_luc(ex, criteria):
    """→ (findings, exclude: {muc: set(phu_luc_key)})"""
    am = apx_map(ex)
    refs = ex.get('_meta', {}).get('phu_luc_refs_per_muc', {})
    out, exclude = [], {}
    for pat, ok in TOPIC_OK:
        muc = find_muc(criteria, pat)
        if not muc:
            continue
        for n in refs.get(muc, []):
            a = am.get(n)
            if not a:
                continue
            if not re.search(ok, a['ten'], re.I):
                exclude.setdefault(muc, set()).add(a['key'])
                out.append({'id': 'R6', 'muc': muc, 'muc_do': 'CANH_BAO',
                            'noi_dung': f"Mục dẫn chiếu '{a['ten'][:70]}' — nội dung phụ lục KHÔNG phải "
                                        f"'{section_name(criteria, muc)[:40]}' → không gộp vào mục khi chấm; "
                                        f"kiểm tra lại vị trí dẫn chiếu", 'vi_du': []})
    return out, exclude


def r7_kiem_dinh(ex, criteria, k_end):
    missing, het, sap = [], [], []
    for t in ex.get('_tables', []):
        rows = t['rows']
        hdr = [[low(c).strip() for c in r] for r in rows[:3]]
        if not any('kiểm định' in c or 'đăng kiểm' in c for r in hdr for c in r):
            continue
        col = {}
        for r in hdr:
            for i, c in enumerate(r):
                if c == 'số' and 'so' not in col: col['so'] = i
                if c == 'ngày' and 'ngay' not in col: col['ngay'] = i
                if c == 'hạn' and 'han' not in col: col['han'] = i
        if 'han' not in col:
            continue
        hdr_end = max(i for i, r in enumerate(hdr) if any(c in ('số', 'ngày', 'hạn') for c in r)) + 1
        labels = row_labels(rows, hdr_end)
        for off, r in enumerate(rows[hdr_end:]):
            name, qty = cell(r, 1), parse_num(cell(r, 2))
            if not name or not qty or is_roman(cell(r, 0)):
                continue
            lb = loc(t, criteria, labels[off])
            vals = [cell(r, col.get(k)) for k in ('so', 'ngay', 'han')]
            if not any(vals):
                missing.append(lb)
                continue
            hd = parse_date(vals[2])
            if hd and hd['d'] and k_end:
                if hd['d'] < k_end:
                    het.append(f"{lb}: hết hạn kiểm định {fmt(hd['d'])} (trước ngày kết thúc kỳ {fmt(k_end)})")
                elif hd['d'] <= k_end + dt.timedelta(days=30):
                    sap.append(f"{lb}: hết hạn kiểm định {fmt(hd['d'])} — trong vòng 30 ngày sau kỳ báo cáo")
    out = []
    if het:
        out.append({'id': 'R7', 'muc': None, 'muc_do': 'LOI',
                    'noi_dung': f'{len(het)} thiết bị đã hết hạn kiểm định', 'vi_du': het})
    if sap:
        out.append({'id': 'R7', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': f'{len(sap)} thiết bị sắp hết hạn kiểm định — cần cảnh báo nhà thầu', 'vi_du': sap})
    if missing:
        out.append({'id': 'R7', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': f'{len(missing)} thiết bị để TRỐNG số / ngày / hạn kiểm định', 'vi_du': missing})
    return out


RE_MUC_LA = re.compile(r'^(?:[IVX]+|\d{1,2})\s*[\.\)]\s*((?:CÁC\s+)?NỘI DUNG KHÁC|VẤN ĐỀ KHÁC|MỤC KHÁC)', re.I)
RE_PLACEHOLDER = re.compile(r'^(tđ phê duyệt|x{2,}|\.{3,}|…+|dd/mm/yyyy|\[.*\])$', re.I)


def r8_mau(ex, criteria):
    out = []
    la = []
    for k, v in ex.items():
        if k.startswith('_') or not isinstance(v, str):
            continue
        for line in v.split('\n'):
            if RE_MUC_LA.match(line.strip()):
                la.append(line.strip()[:80])
    if la:
        out.append({'id': 'R8', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': 'Có mục ngoài mẫu Phụ lục IV — đưa vào phụ lục/dẫn chiếu, không đánh số chung dãy mục',
                    'vi_du': la})
    mau, trong = [], []
    for t in ex.get('_tables', []):
        rows = t['rows']
        data = [r for r in rows if re.fullmatch(r'\d{1,3}', cell(r, 0))]
        if not data:
            continue
        texts = {cell(r, 1) for r in data}
        numeric = any(parse_num(c) is not None for r in data for c in r[2:] if c and c.strip())
        ph = sum(1 for r in data for c in r[2:] if c and RE_PLACEHOLDER.match(c.strip()))
        if (len(data) >= 2 and len(texts) == 1 and not numeric) or ph >= 2:
            nm = sec_name(t['section'])
            mau.append(f"[{nm}] bảng {len(data)} dòng cùng nội dung '{list(texts)[0][:60]}' — chưa điền số liệu")
        for r in data:
            if not any(c and c.strip() for c in r[1:]):
                nm = sec_name(t['section'])
                trong.append(f"[{nm}] dòng STT {cell(r, 0)} để trống")
    if mau:
        out.append({'id': 'R8', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': f'{len(mau)} bảng chỉ có dòng mẫu, chưa có nội dung thực', 'vi_du': mau})
    if trong:
        out.append({'id': 'R8', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': f'{len(trong)} dòng trống trong bảng (xóa hoặc điền)', 'vi_du': trong})
    return out


# ------------------------------------------------------------- luật v2.2 ---

def _body(ex, key):
    """Nội dung mục, BỎ dòng tiêu đề (giữ phần chữ sau dấu ':' nếu viết liền tiêu đề)."""
    t = ex.get(key, '') or ''
    first, _, rest = t.partition('\n')
    tail = first.split(':', 1)[1] if ':' in first else ''
    return (tail + '\n' + rest).strip()


def _all_text(ex):
    return '\n'.join(v for k, v in ex.items() if not k.startswith('_') and isinstance(v, str))


def r9_chu_the(ex, criteria):
    if ex.get('_meta', {}).get('loai_bao_cao') != 'hoan_thanh':
        return []
    txt = ' '.join((ex.get('mo_dau', '') + ' ' + ex.get('can_cu', '')).split())
    m = re.search(r'Đoàn\s+(?:Tư vấn giám sát|TVGS)[^.;:]{0,60}?(?:xin\s+)?(?:kính\s+)?báo cáo', txt, re.I)
    if not m:
        return []
    return [{'id': 'R9', 'muc': 'mo_dau', 'muc_do': 'LOI',
             'noi_dung': 'Báo cáo hoàn thành (PL IVb) phải do CÔNG TY gửi Chủ đầu tư, Giám sát trưởng và người đại diện '
                         'theo pháp luật ký, đóng dấu; lời dẫn đang ghi Đoàn TVGS báo cáo', 'vi_du': [m.group(0)[:120]]}]


def r10_phap_ly(ex, criteria):
    meta = ex.get('_meta', {})
    txt = ' '.join(_all_text(ex).split())
    loi, cb = [], []
    def ctx(m):
        return txt[max(0, m.start() - 30):m.end() + 30]
    for m in re.finditer(r'Phụ lục\s*VI\s*[ab]\b.{0,40}?207\s*/\s*2026', txt, re.I):
        loi.append('NĐ 207/2026 không có Phụ lục VIa/VIb; danh mục hồ sơ hoàn thành là Phụ lục VII: “' + ctx(m) + '”')
    for m in re.finditer(r'\b15\s*/\s*2021\s*/\s*NĐ', txt):
        loi.append('NĐ 15/2021 đã hết hiệu lực: “' + ctx(m) + '”')
    if meta.get('nghi_dinh') == 'nd207':
        for m in re.finditer(r'an toàn.{0,60}?Điều\s*17\b.{0,25}?207\s*/\s*2026', txt, re.I):
            cb.append('Điều 17 NĐ 207/2026 là trách nhiệm của người lao động, không phải quản lý an toàn của nhà thầu: “'
                      + ctx(m)[-110:] + '”')
        # Công trình kéo dài qua mốc 01/7/2026 được dẫn song song văn bản cũ và mới.
        # Chỉ là lỗi khi dẫn văn bản cũ mà KHÔNG có văn bản mới tương ứng.
        for cu, moi, ten_cu, ten_moi in (
                (r'\b0?6\s*/\s*2021\s*/\s*NĐ', r'\b207\s*/\s*2026\b', 'NĐ 06/2021', 'NĐ 207/2026'),
                (r'\b175\s*/\s*2024\s*/\s*NĐ', r'\b(?:212|217)\s*/\s*2026\b', 'NĐ 175/2024', 'NĐ 212/2026 (năng lực), NĐ 217/2026 (quản lý hoạt động xây dựng)'),
                (r'\b50\s*/\s*2014\s*/\s*QH', r'\b135\s*/\s*2025\b', 'Luật Xây dựng 50/2014', 'Luật Xây dựng 135/2025/QH15')):
            m = re.search(cu, txt)
            if m and not re.search(moi, txt):
                loi.append(f'Có dẫn {ten_cu} nhưng thiếu văn bản mới {ten_moi}: “{ctx(m)}”')
    out = []
    if loi:
        out.append({'id': 'R10', 'muc': None, 'muc_do': 'LOI', 'noi_dung': f'{len(loi)} trích dẫn pháp lý sai hoặc thiếu văn bản mới', 'vi_du': loi})
    if cb:
        out.append({'id': 'R10', 'muc': None, 'muc_do': 'CANH_BAO',
                    'noi_dung': f'{len(cb)} trích dẫn pháp lý cần kiểm tra lại', 'vi_du': cb})
    return out


def _strip_accents(s):
    import unicodedata
    s = unicodedata.normalize('NFD', s.lower().replace('đ', 'd'))
    return re.sub(r'[^a-z0-9 ]+', ' ', ''.join(c for c in s if unicodedata.category(c) != 'Mn'))


def _goi_thau(text):
    """Tên các gói thầu trong mục: 'Gói thầu ...: <tên>' (viết hoa, có dấu ':'), kể cả khi bị dồn dòng."""
    return [' '.join(m.group(1).split()) for m in
            re.finditer(r'Gói\s*th\w{1,2}[^:;\n]{0,12}[:;]\s*([^\n]{5,60})', text)]


def r11_goi_thau(ex, criteria):
    import difflib
    a = find_muc(criteria, r'^Năng lực'); b = find_muc(criteria, r'^Khối lượng')
    if not a or not b:
        return []
    A, B = _goi_thau(ex.get(a, '')), _goi_thau(ex.get(b, ''))
    if len(A) < 2 or len(B) < 2:
        return []
    def miss(X, Y):
        ny = [' '.join(_strip_accents(y).split()) for y in Y]
        r = []
        for x in X:
            nx = ' '.join(_strip_accents(x).split())
            def tl(y):                                 # so phần đầu chung (tên gói có thể bị ngắt dòng khác nhau)
                L = min(45, max(15, min(len(nx), len(y))))
                return difflib.SequenceMatcher(None, nx[:L], y[:L], autojunk=False).ratio()
            if max(tl(y) for y in ny) < 0.75:
                r.append(x)
        return r
    out = []
    for X, Y, ten in ((A, B, 'mục năng lực nhưng thiếu ở mục khối lượng – tiến độ'),
                      (B, A, 'mục khối lượng – tiến độ nhưng thiếu ở mục năng lực')):
        ms = miss(X, Y)
        if ms:
            out.append({'id': 'R11', 'muc': b if X is A else a, 'muc_do': 'CANH_BAO',
                        'noi_dung': f'{len(ms)}/{len(X)} gói thầu có ở {ten}', 'vi_du': ms})
    return out


def r12_thay_doi_tk(ex, criteria, k_end):
    muc = find_muc(criteria, r'thay đổi thiết kế')
    out, sau, thieu = [], [], False
    for t in ex.get('_tables', []):
        rows = t['rows']
        if len(rows) < 2:
            continue
        hdr = [low(c) for c in rows[0]]
        col = next((i for i, c in enumerate(hdr) if re.search(r'ngày.{0,12}(duyệt|chấp thuận|ký)', c)), None)
        body = low(' '.join(' '.join(r) for r in rows))
        if col is None or not (t['section'] == muc or re.search(r'thiết kế|rfi|thay đổi', body)):
            continue
        if not any(re.search(r'(người|đơn vị|cơ quan|ai).{0,12}(ký|duyệt)|^(phê duyệt|chủ đầu tư|cđt)|số (phiếu|văn bản)', c)
                   for i, c in enumerate(hdr) if i != col):
            thieu = True
        for r in rows[1:]:
            d = parse_date(cell(r, col))
            if d and d['d'] and k_end and d['d'] > k_end:
                sau.append(f"{cell(r, 1)[:80]}: ngày duyệt {fmt(d['d'])} sau ngày báo cáo {fmt(k_end)}")
    if sau:
        out.append({'id': 'R12', 'muc': muc, 'muc_do': 'LOI',
                    'noi_dung': f'{len(sau)} thay đổi thiết kế có ngày duyệt SAU ngày báo cáo — nghi sai năm, '
                                'đối chiếu lại TẤT CẢ các dòng với phiếu gốc', 'vi_du': sau})
    if thieu:
        out.append({'id': 'R12', 'muc': muc, 'muc_do': 'CANH_BAO',
                    'noi_dung': 'Danh mục thay đổi thiết kế không thể hiện số phiếu, ai ký và ai phê duyệt', 'vi_du': []})
    return out


def r13_hinh_thuc(ex, criteria):
    out = []
    hoan_thanh = ex.get('_meta', {}).get('loai_bao_cao') == 'hoan_thanh'
    if hoan_thanh and ex.get('muc_1') and not re.search(
            r'công năng|mục đích sử dụng|chức năng (?:chính|sử dụng)', re.sub(r'chức năng đô thị', '', _body(ex, 'muc_1')), re.I):
        out.append({'id': 'R13', 'muc': 'muc_1', 'muc_do': 'LOI',
                    'noi_dung': 'Công năng chỉ có ở tiêu đề, nội dung không mô tả công năng công trình', 'vi_du': []})
    vh = find_muc(criteria, r'quy trình vận hành')
    if vh:
        m = re.search(r'[^\n]{0,60}biện pháp thi công[^\n]{0,40}', _body(ex, vh), re.I)
        if m:
            out.append({'id': 'R13', 'muc': vh, 'muc_do': 'LOI',
                        'noi_dung': 'Đánh giá quy trình vận hành, bảo trì theo BIỆN PHÁP THI CÔNG là sai căn cứ; '
                                    'phải nêu quy trình đã lập chưa, ai lập, TVGS đã xem chưa', 'vi_du': [m.group(0).strip()]})
    tn = find_muc(criteria, r'^Thống kê thí nghiệm|^Thí nghiệm')
    if tn and ex.get(tn):
        b = ' '.join(_body(ex, tn).split())
        ms = list(re.finditer(r'k[ếễ]\s*ho?ạch[^.;]{0,25}thí nghiệm', b, re.I))
        if not ms:
            nd = 'Không nhắc đến kế hoạch tổ chức thí nghiệm — chưa so sánh thực hiện với kế hoạch'
        elif not any(re.search(r'\bsố\s*[:.]?\s*\d|\d{1,2}/\d{1,2}/\d{4}|ngày\s*\d', b[m.start():m.end() + 160]) for m in ms):
            nd = 'Có nhắc kế hoạch thí nghiệm nhưng không dẫn số, ngày văn bản duyệt; kiểm tra có so sánh với kế hoạch không'
        else:
            nd = None
        if nd:
            out.append({'id': 'R13', 'muc': tn, 'muc_do': 'CANH_BAO', 'noi_dung': nd, 'vi_du': []})
    return out


def r14_kl_phan_tram(ex, criteria):
    vd = []
    for t in ex.get('_tables', []):
        rows = t['rows']
        hdr = [low(c) for c in rows[0]] if rows else []
        col = next((i for i, c in enumerate(hdr) if re.search(r'(kl|khối lượng).{0,15}(theo )?hợp đồng', c) and '%' not in c), None)
        if col is None:
            continue
        vals = [cell(r, col) for r in rows[1:] if cell(r, col)]
        if vals and all(re.fullmatch(r'[\d.,]+\s*%', v) for v in vals):
            vd.append(f"[{sec_name(t['section'])}] {cell(rows[1], 1)[:80]}: khối lượng theo hợp đồng ghi “{vals[0]}”")
    if not vd:
        return []
    return [{'id': 'R14', 'muc': find_muc(criteria, r'^Khối lượng'), 'muc_do': 'CANH_BAO',
             'noi_dung': f'{len(vd)} bảng chỉ ghi % ở cột khối lượng theo hợp đồng — phải có khối lượng và đơn vị', 'vi_du': vd}]


def r15_tieu_de(ex, criteria):
    """So tiêu đề từng mục với 'tieu_de_chuan' + 'cum_bat_buoc_tieu_de' trong file tiêu chí (chỉ mẫu có khai báo)."""
    def norm(s):
        s = re.sub(r'\s+', ' ', _strip_accents(s).lower())
        return re.sub(r'\s*([,;:.])\s*', r'\1 ', s)
    nang, nhe = [], []
    for key, sec in criteria.items():
        cum = sec.get('cum_bat_buoc_tieu_de') if isinstance(sec, dict) else None
        if not cum:
            continue
        dong = (ex.get(key, '') or '').strip().split('\n')[0]
        if not dong:
            continue
        thieu = [c for c in cum if norm(c).strip() not in norm(dong)]
        if thieu:
            so = key.split('_')[1]
            (nang if so in ('7', '8', '10') else nhe).append(f'Mục {so} thiếu: ' + '; '.join(f'“{c}”' for c in thieu))
    ocr = str(ex.get('_meta', {}).get('source_file', '')).lower().endswith(('.md', '.txt', '.pdf'))
    vd = nang + nhe
    if not vd:
        return []
    return [{'id': 'R15', 'muc': None, 'muc_do': 'LOI' if nang and not ocr else 'CANH_BAO',
             'noi_dung': f'{len(vd)} tiêu đề mục chưa đúng nguyên văn Phụ lục IVb NĐ 207/2026', 'vi_du': vd}]


# -------------------------------------------------------------------- chạy ---

def run(ex, criteria, disabled=None):
    """→ (findings, exclude_appendix_map, info)"""
    disabled = {d.strip().upper() for d in (disabled or []) if d.strip()}
    k_start, k_end = report_period(ex)
    findings, exclude = [], {}
    if not ex.get('_tables'):
        info = {'ky_tu': fmt(k_start), 'ky_den': fmt(k_end),
                'ghi_chu': 'File trích xuất không có _tables (chạy lại extract_sections.py v2.1) — chỉ chạy được R4/R6/R8 một phần'}
    else:
        info = {'ky_tu': fmt(k_start), 'ky_den': fmt(k_end)}
    if ex.get('_tables'):
        findings += r1_r2_r3(ex, criteria, k_start, k_end)
        findings += r4_atld(ex, criteria)
        findings += r5_thi_nghiem(ex, criteria)
        findings += r7_kiem_dinh(ex, criteria, k_end)
    f6, exclude = r6_phu_luc(ex, criteria)
    findings += f6
    findings += r8_mau(ex, criteria)
    findings += r9_chu_the(ex, criteria)
    findings += r10_phap_ly(ex, criteria)
    findings += r11_goi_thau(ex, criteria)
    findings += r12_thay_doi_tk(ex, criteria, k_end)
    findings += r13_hinh_thuc(ex, criteria)
    findings += r14_kl_phan_tram(ex, criteria)
    findings += r15_tieu_de(ex, criteria)
    findings = [f for f in findings if f['id'] not in disabled]
    if 'R6' in disabled:
        exclude = {}
    for f in findings:
        f['ten'] = RULE_NAMES[f['id']]
    findings.sort(key=lambda f: (0 if f['muc_do'] == 'LOI' else 1, int(f['id'][1:])))
    return findings, exclude, info
