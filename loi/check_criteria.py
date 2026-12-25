#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_criteria.py v2.2 — Kiểm tra Tầng 1 (rule-based) báo cáo TVGS

Mới ở v2.1 (engine 2.1, mặc định):
- Thêm 8 LUẬT NỘI DUNG (scripts/content_rules.py): cộng lũy kế, ngày bất thường, nhãn tiến độ,
  ATLĐ "Đạt" mâu thuẫn biên bản, bảng kết quả thí nghiệm, loại phụ lục, kiểm định thiết bị,
  mục ngoài mẫu/bảng mẫu → giảm "PASS giả".
- Không gộp phụ lục SAI LOẠI vào mục (vd phụ lục "văn bản phát hành" vào mục tồn tại).
- --engine 2.0  : chạy đúng logic cũ v2.0 (quay lại khi luật mới chưa phù hợp)
- --tat-luat R3,R8 : tắt từng luật nội dung
- --json        : xuất JSON (cho app/Streamlit)

Cải tiến so với v1:
- Tự chọn bộ tiêu chí theo loại báo cáo trong extracted JSON:
  dinh_ky (8 mục) -> dinh_ky_8muc.json | hoan_thanh (12 mục) -> hoan_thanh_12muc.json
- Kiểm tra PHỤ LỤC: phụ lục bắt buộc, dẫn chiếu phụ lục trong thân vs phụ lục thực có
- Kiểm tra CHỮ KÝ (GST; báo cáo hoàn thành cần thêm người đại diện pháp luật + đóng dấu)
- Dùng số bảng thực tế trong mỗi mục (đếm từ docx) thay vì chỉ regex
- Cảnh báo nếu loại báo cáo và bộ tiêu chí không khớp

Usage:
    python check_criteria.py <extracted.json> [--criteria <file.json>] [--project <tvgs_xxx.json>] [--json]
"""

import sys, os, json, re, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def int_to_roman(n):
    vals = [(10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]
    out = ''
    while n > 0:
        for v, c in vals:
            if n >= v:
                out += c; n -= v; break
    return out


def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def merge_criteria(chung, project=None):
    merged = json.loads(json.dumps(chung))
    if not project:
        return merged
    for key in project:
        if not key.startswith('muc_'):
            continue
        proj = project[key]
        merged.setdefault(key, {})
        if 'bo_sung' in proj:
            for field in ['tu_khoa_bat_buoc', 'cau_hoi_tu_duy', 'loi_thuong_gap', 'bang_bieu_bat_buoc']:
                if proj['bo_sung'].get(field):
                    merged[key].setdefault(field, []).extend(proj['bo_sung'][field])
        if 'ghi_de' in proj:
            for field in proj['ghi_de']:
                merged[key][field] = proj['ghi_de'][field]
    return merged


def check_patterns(text, entries, kind):
    results = []
    for e in entries:
        pattern = e['pattern'] if isinstance(e, dict) else e
        desc = e.get('mo_ta', e.get('ten', pattern)) if isinstance(e, dict) else pattern
        try:
            found = bool(re.search(pattern, text, re.IGNORECASE))
        except re.error:
            found = pattern.lower() in text.lower()
        results.append({'type': kind, 'description': desc,
                        'status': 'PASS' if found else 'MISSING'})
    return results


def check_leftover_notes(extracted, criteria, section_keys):
    out = []
    cfg = criteria.get('pattern_ghi_chu_chua_xoa', {})
    for pat in cfg.get('patterns', []):
        try:
            rx = re.compile(pat['pattern'], re.IGNORECASE)
        except re.error:
            continue
        for sec in section_keys:
            for i, line in enumerate(extracted.get(sec, '').split('\n')):
                ls = line.strip()
                if ls and len(ls) < 150 and rx.search(ls):
                    out.append({'section': sec, 'description': pat.get('mo_ta', pat['pattern']),
                                'line': ls[:100], 'status': 'WARNING'})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('extracted_json')
    ap.add_argument('--criteria', help='File tiêu chí (mặc định: tự chọn theo loại báo cáo)')
    ap.add_argument('--project', help='File tiêu chí riêng của dự án (bo_sung/ghi_de)')
    ap.add_argument('--json', action='store_true', help='Xuất JSON (tầng 1 + luật nội dung)')
    ap.add_argument('--engine', choices=['2.0', '2.1', '2.2', '2.3'], default='2.3',
                    help='2.3 (mặc định) = 15 luật nội dung; 2.2 = 14 luật R1–R14; 2.1 = 8 luật R1–R8; 2.0 = logic cũ, không luật nội dung')
    ap.add_argument('--tat-luat', default='', help='Tắt luật nội dung, vd: R3,R8')
    args = ap.parse_args()

    extracted = load_json(args.extracted_json)
    meta = extracted.get('_meta', {})
    rtype = meta.get('loai_bao_cao', 'hoan_thanh')
    decree = meta.get('nghi_dinh', 'nd06')

    # --- chọn bộ tiêu chí theo (loại báo cáo + nghị định) ---
    crit_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'criteria')
    if args.criteria:
        crit_path = args.criteria
    else:
        fname = {
            ('dinh_ky', 'nd06'): 'dinh_ky_8muc.json',
            ('dinh_ky', 'nd207'): 'dinh_ky_9muc.json',
            ('hoan_thanh', 'nd06'): 'hoan_thanh_12muc.json',
            ('hoan_thanh', 'nd207'): 'hoan_thanh_13muc.json',
        }.get((rtype, decree), 'hoan_thanh_12muc.json')
        crit_path = os.path.join(crit_dir, fname)
    chung = load_json(crit_path)
    project = load_json(args.project) if args.project else None
    criteria = merge_criteria(chung, project)

    crit_type = chung.get('_meta', {}).get('loai_bao_cao')
    max_muc = chung.get('_meta', {}).get('so_muc', 12)
    lines = []
    lines.append('=' * 56)
    lines.append(f'KẾT QUẢ KIỂM TRA TẦNG 1 — RULE-BASED (engine v{args.engine})')
    lines.append('=' * 56)
    nd_label = 'NĐ 207/2026' if decree == 'nd207' else 'NĐ 06/2021'
    lines.append(f"File: {meta.get('source_file', '?')}")
    lines.append(f"Loại báo cáo: {'ĐỊNH KỲ' if rtype == 'dinh_ky' else 'HOÀN THÀNH'} — {nd_label} "
                 f"({max_muc} mục, PL IV{'a' if rtype == 'dinh_ky' else 'b'})")
    lines.append(f"Bộ tiêu chí: {os.path.basename(crit_path)}" + (f" + {os.path.basename(args.project)}" if args.project else ''))
    if crit_type and crit_type != rtype:
        lines.append(f"⚠️ CẢNH BÁO: bộ tiêu chí dành cho '{crit_type}' nhưng báo cáo là '{rtype}'!")
    lines.append('')

    # --- thiếu mục ---
    missing = meta.get('sections_missing', [])
    if missing:
        ten_map = {f"muc_{s['id']}": s['ten'] for s in criteria.get('cau_truc_muc', {}).get('sections', [])}
        lines.append(f"⚠️ THIẾU {len(missing)} MỤC so với mẫu Phụ lục IV{'a' if rtype=='dinh_ky' else 'b'}:")
        for mkey in missing:
            lines.append(f"   ✗ {mkey}: {ten_map.get(mkey, '')}")
        lines.append('')

    # --- ĐÚNG MẪU / ĐÚNG TRÌNH TỰ (trộn mẫu NĐ06+NĐ207, chèn mục lạ, lệch số mục) ---
    tpl = meta.get('template_issues', []) or []
    if tpl:
        sev = meta.get('template_severity')
        lines.append('⚠️ ĐÚNG MẪU / TRÌNH TỰ' +
                     (' — SAI MẪU NGHIÊM TRỌNG (cân nhắc KHÔNG ĐẠT):' if sev == 'nghiem_trong' else ':'))
        for t in tpl[:8]:
            lines.append('   • ' + t)
        lines.append('')

    # --- v2.1: luật nội dung ---
    findings, exclude, rinfo = [], {}, {}
    if args.engine != '2.0':
        import content_rules
        off = args.tat_luat.split(',') + (sorted(content_rules.RULES_22) if args.engine == '2.1' else []) \
            + (sorted(content_rules.RULES_23) if args.engine in ('2.1', '2.2') else [])
        findings, exclude, rinfo = content_rules.run(extracted, criteria, off)
    by_muc = {}
    for f in findings:
        if f.get('muc'):
            by_muc.setdefault(f['muc'], []).append(f)

    total_pass = total_miss = 0
    section_keys = ['mo_dau'] + [f'muc_{i}' for i in range(1, max_muc + 1)]
    tbl_counts = meta.get('tables_per_section', {})
    # "CÁCH 2": mục dẫn chiếu "Xem phụ lục X" — hợp lệ, gộp nội dung phụ lục vào mục khi kiểm tra
    apx_by_so = {}
    for a in meta.get('phu_luc_found', []):
        if a.get('so') and a['so'] not in apx_by_so:
            apx_by_so[a['so']] = a['key']
    refs_per_muc = meta.get('phu_luc_refs_per_muc', {})

    for sec in section_keys:
        sc = criteria.get(sec, {})
        if not sc:
            continue
        text = extracted.get(sec, '')
        if sec == 'mo_dau':
            text = (text + '\n' + extracted.get('can_cu', '') + '\n' + extracted.get('trang_bia', '')).strip()
        name = sc.get('ten', sc.get('description', sec))
        refs = refs_per_muc.get(sec, [])
        resolved = [n for n in refs if n in apx_by_so and apx_by_so[n] not in exclude.get(sec, set())]
        unresolved = [n for n in refs if n not in apx_by_so]
        n_tbl = tbl_counts.get(sec, 0)
        for n in resolved:
            text += '\n' + extracted.get(apx_by_so[n], '')
            n_tbl += tbl_counts.get(apx_by_so[n], 0)
        checks = []
        if resolved:
            checks.append({'type': 'note', 'status': 'PASS',
                'description': 'Trình bày theo cách dẫn chiếu (cách 2): chi tiết tại Phụ lục '
                               + ', '.join(int_to_roman(n) for n in resolved)
                               + ' — đã gộp nội dung phụ lục khi kiểm tra'})
        for n in unresolved:
            checks.append({'type': 'note', 'status': 'MISSING',
                'description': f'Dẫn chiếu Phụ lục {int_to_roman(n)} nhưng KHÔNG có trong file — phải đính kèm hoặc bỏ dẫn chiếu'})
        checks += check_patterns(text, sc.get('tu_khoa_bat_buoc', []), 'keyword')
        tables_req = sc.get('bang_bieu_bat_buoc', [])
        tbl_checks = check_patterns(text, tables_req, 'table')
        # nếu mục có bảng thật nhưng regex không khớp tên cột -> hạ thành WARNING thay vì MISSING
        for c in tbl_checks:
            if c['status'] == 'MISSING' and n_tbl > 0:
                c['status'] = 'WARNING'
                c['description'] += f' (mục có {n_tbl} bảng nhưng không khớp mẫu cột — cần xem Tầng 2)'
        checks += tbl_checks
        for f in by_muc.get(sec, []):
            checks.append({'type': 'rule', 'status': 'MISSING' if f['muc_do'] == 'LOI' else 'WARNING',
                           'description': f"{f['id']} ({f['ten']}): {f['noi_dung']}"})

        if not text.strip():
            lines.append(f"--- {sec.upper()} — {name} ---")
            lines.append('  ✗ KHÔNG TÌM THẤY NỘI DUNG MỤC NÀY')
            total_miss += len(checks) if checks else 1
            lines.append('')
            continue

        lines.append(f"--- {sec.upper()} — {name} (có {n_tbl} bảng) ---")
        if '_canh_bao' in sc:
            lines.append(f"  ⚠️ {sc['_canh_bao']}")
        p = 0
        for c in checks:
            icon = {'PASS': '✓', 'MISSING': '✗', 'WARNING': '!'}[c['status']]
            lines.append(f"  [{icon}] {c['description']}")
            if c['status'] == 'PASS':
                p += 1; total_pass += 1
            elif c['status'] == 'MISSING':
                total_miss += 1
        if checks:
            lines.append(f"  >> {p}/{len(checks)} PASS")
        lines.append('')

    # --- phụ lục ---
    lines.append('--- PHỤ LỤC ---')
    apx = meta.get('phu_luc_found', [])
    refs = meta.get('phu_luc_referenced_in_body', [])
    lines.append(f"  Phụ lục trong file: {len(apx)}" + (f" — {', '.join(a['ten'][:50] for a in apx)}" if apx else ''))
    if refs:
        lines.append(f"  Dẫn chiếu trong thân: {', '.join(refs)}")
        apx_text = ' '.join(a['ten'].upper() for a in apx)
        for r in refs:
            num = r.split()[-1].upper()
            if not apx and num:
                lines.append(f"  [!] Thân báo cáo dẫn chiếu '{r}' nhưng KHÔNG thấy phụ lục nào trong file — kiểm tra phụ lục có được đính kèm file khác không")
            elif num and not re.search(r'PHỤ\s*LỤC\s*' + re.escape(num) + r'\b', apx_text):
                lines.append(f"  [!] Dẫn chiếu '{r}' nhưng không thấy tiêu đề phụ lục tương ứng")
    for pl in criteria.get('phu_luc', {}).get('phu_luc_bat_buoc', []):
        lines.append(f"  • Cần có: {pl['ten']} — {pl['noi_dung'][:70]}")
    lines.append('')

    # --- chữ ký (CHỈ THÔNG TIN — báo cáo được rà soát TRƯỚC KHI GST ký nên thường chưa có chữ ký) ---
    ck = meta.get('chu_ky', {})
    lines.append('--- CHỮ KÝ (thông tin, KHÔNG tính là lỗi) ---')
    lines.append("  Giám sát trưởng: " + ('đã thấy trong text' if ck.get('giam_sat_truong')
                 else 'chưa thấy trong text (bình thường — ký sau khi rà soát, hoặc ký bằng ảnh)'))
    if rtype == 'hoan_thanh':
        lines.append("  Người đại diện pháp luật: " + ('đã thấy trong text' if ck.get('dai_dien_phap_luat')
                     else 'chưa thấy trong text (ký + đóng dấu khi phát hành)'))
    lines.append('')

    # --- ghi chú nội bộ còn sót ---
    warns = check_leftover_notes(extracted, criteria, section_keys)
    if warns:
        lines.append('--- GHI CHÚ NỘI BỘ NGHI CÒN SÓT ---')
        for w in warns[:15]:
            lines.append(f"  [!] {w['section']}: \"{w['line']}\" ({w['description']})")
        lines.append('')

    # --- v2.1: chi tiết luật nội dung ---
    n_loi = sum(1 for f in findings if f['muc_do'] == 'LOI')
    n_cb = len(findings) - n_loi
    if args.engine != '2.0':
        lines.append(f"--- LUẬT NỘI DUNG v{args.engine} (kỳ báo cáo: {rinfo.get('ky_tu')} → {rinfo.get('ky_den')}) ---")
        if rinfo.get('ghi_chu'):
            lines.append('  [!] ' + rinfo['ghi_chu'])
        if not findings:
            lines.append('  ✓ Không phát hiện lỗi số liệu / mâu thuẫn theo các luật nội dung')
        for f in findings:
            icon = '✗ LỖI' if f['muc_do'] == 'LOI' else '! CẢNH BÁO'
            where = f" [{f['muc'].replace('muc_', 'Mục ')}]" if f.get('muc') else ''
            lines.append(f"  [{icon}] {f['id']} {f['ten']}{where}: {f['noi_dung']}")
            for v in f['vi_du'][:8]:
                lines.append(f"       - {v}")
            if len(f['vi_du']) > 8:
                lines.append(f"       … và {len(f['vi_du']) - 8} dòng khác (xem --json)")
        lines.append('')

    # --- tổng kết ---
    lines.append('=' * 56)
    lines.append(f"TỔNG KẾT: {total_pass} PASS / {total_miss} MISSING / {len(warns)} cảnh báo ghi chú / thiếu {len(missing)} mục")
    if args.engine != '2.0':
        lines.append(f"LUẬT NỘI DUNG: {n_loi} LỖI / {n_cb} CẢNH BÁO")
    if meta.get('template_severity') == 'nghiem_trong' and args.engine in ('2.2', '2.3'):
        lines.append('=> KHÔNG ĐẠT — sai mẫu Phụ lục IV, phải lập lại đúng mẫu. Chạy Tầng 2 (AI) để đánh giá nội dung.')
    elif n_loi:
        lines.append('=> CẦN SỬA NHIỀU — có lỗi số liệu / mâu thuẫn nội dung. Chạy Tầng 2 (AI) để đánh giá đầy đủ.')
    elif missing or total_miss > 5:
        lines.append('=> CẦN SỬA NHIỀU. Chạy Tầng 2 (AI semantic) để phân tích chi tiết từng mục.')
    elif total_miss > 0:
        lines.append('=> CẦN SỬA NHẸ. Khuyến nghị chạy Tầng 2 cho các mục bị MISSING.')
    else:
        lines.append('=> ĐẠT Tầng 1. Khuyến nghị chạy Tầng 2 (câu hỏi tư duy) để kiểm tra chiều sâu nội dung.')

    if args.json:
        print(json.dumps({'engine': args.engine, 'tang1_text': '\n'.join(lines),
                          'tong': {'pass': total_pass, 'missing': total_miss, 'muc_thieu': missing,
                                   'luat_loi': n_loi, 'luat_canh_bao': n_cb},
                          'luat_noi_dung': findings, 'ky_bao_cao': rinfo},
                         ensure_ascii=False, indent=2))
    else:
        print('\n'.join(lines))


if __name__ == '__main__':
    main()
