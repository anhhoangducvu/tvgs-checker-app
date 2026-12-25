# -*- coding: utf-8 -*-
"""
ai_reviewer.py — Lớp AI TÙY CHỌN (chạy trên nền kết quả quy tắc).

AI KHÔNG thay thế lớp rule-based: kết quả rule-based được đưa vào prompt làm điểm tựa,
AI đánh giá sâu từng mục dựa trên CHÚ THÍCH KIỂM TRA GỐC (chu_thich_goc) và câu hỏi tư duy
trong bộ tiêu chí TEXO, rồi trả JSON cùng schema để merge ngược vào phiếu đánh giá.
"""
import json

from . import llm
from .analyzer import thong_ke

MAX_CHARS_PER_MUC = 7000   # cắt bớt nội dung từng mục đưa vào prompt
MAX_CHARS_PHU_LUC = 3000
VALID_ST = {'DAT', 'CAN_SUA', 'LOI', 'THIEU'}
VALID_XL = {'ĐẠT', 'ĐẠT CÓ ĐIỀU KIỆN', 'CẦN SỬA', 'KHÔNG ĐẠT'}

NGUYEN_TAC = """NGUYÊN TẮC CHẤM:
- Tiêu đề mục so với nguyên văn Phụ lục IV trước khi đọc nội dung.
- Báo cáo ghi ngày từ 01/7/2026 theo NĐ 207/2026; công trình kéo dài qua mốc này được dẫn song song văn bản cũ và mới, chỉ là lỗi khi thiếu văn bản mới. Báo cáo ghi ngày trước 01/7/2026 theo NĐ 06/2021 không phải lỗi.
- Không bắt buộc báo cáo phải dẫn văn bản pháp lý, tiêu chuẩn. Tình trạng hiệu lực đã được công cụ soát riêng theo kho pháp lý: không tự kết luận văn bản hết hiệu lực, không trừ điểm vì việc này.
- Phó Tổng Giám đốc ký là chấp nhận, không yêu cầu nêu hoặc kèm ủy quyền. Báo cáo chưa ký không phải lỗi.
- Nội dung nằm ở phụ lục được dẫn chiếu là hợp lệ, không đánh trượt mục vì lý do đó.
- Công trình hạ tầng kỹ thuật không bắt buộc số tầng, chiều cao, diện tích sàn, bậc chịu lửa.
- Hoàn thành: mục 4 phải so với KẾ HOẠCH tổ chức thí nghiệm (số, ngày duyệt; theo kế hoạch – đã làm – đạt – không đạt). Mục 5 là kiểm định, quan trắc, thí nghiệm đối chứng, khác thí nghiệm vật liệu thông thường.
- Hoàn thành NĐ 207: mục 10 phải nhận xét từng nội dung PCCC; hạng mục cọc, móng vẫn phải nêu bản vẽ PCCC đã thẩm duyệt chưa, phần đang nghiệm thu có phù hợp không, chưa triển khai hệ thống thì ghi rõ. Không gộp vào mục môi trường.
- Định kỳ NĐ 207: mục 5 phải ĐỐI CHIẾU kết quả thí nghiệm, quan trắc với yêu cầu thiết kế, không chỉ liệt kê.
- Mục vận hành, bảo trì ở báo cáo giai đoạn: quy trình chưa lập xong thì không được xác nhận "phù hợp".
- Mức chấm: LOI = sai mẫu, sai căn cứ, sai số liệu, thiếu nội dung cốt lõi; CAN_SUA = có nội dung nhưng thiếu chi tiết; DAT = chấp nhận được. Năng lực nhà thầu, tiến độ, điều kiện nghiệm thu viết cơ bản thì không đánh nặng, trừ khi sai số liệu.
- Luôn có một nhận xét chung về độ chi tiết so với quy mô công trình."""

SCHEMA = """{
  "danh_gia_muc": [
    {"muc": "Mục 1", "trang_thai": "DAT|CAN_SUA|LOI|THIEU",
     "nhan_xet_ngan": "tối đa 15 từ cho bảng tổng hợp",
     "dat_duoc": ["điểm làm tốt..."],
     "van_de": ["vấn đề cụ thể, dẫn chứng từ nội dung mục..."]}
  ],
  "phat_hien_chinh": [{"muc_do": "LOI|CAN_SUA", "noi_dung": "..."}],
  "kien_nghi": ["yêu cầu chỉnh sửa cụ thể..."],
  "tom_tat": "2-3 câu tóm tắt chất lượng báo cáo",
  "ket_luan": "đoạn kết luận của Phòng Kỹ thuật",
  "xep_loai": "ĐẠT|ĐẠT CÓ ĐIỀU KIỆN|CẦN SỬA|KHÔNG ĐẠT"
}"""


def build_prompt(extracted, criteria, base_review):
    meta = extracted.get('_meta', {})
    rtype = meta.get('loai_bao_cao', 'hoan_thanh')
    decree = meta.get('nghi_dinh', 'nd06')
    default_max = (13 if decree == 'nd207' else 12) if rtype == 'hoan_thanh' else (9 if decree == 'nd207' else 8)
    max_muc = meta.get('so_muc_chuan', default_max)
    nd_text = 'NĐ 207/2026' if decree == 'nd207' else 'NĐ 06/2021'
    loai = (f'BÁO CÁO ĐỊNH KỲ ({max_muc} mục — Phụ lục IVa, {nd_text})' if rtype == 'dinh_ky'
            else f'BÁO CÁO HOÀN THÀNH ({max_muc} mục — Phụ lục IVb, {nd_text})')

    parts = [
        f"NHIỆM VỤ: Đánh giá chất lượng {loai} của đoàn TVGS theo {nd_text} và bộ tiêu chí "
        "nội bộ TEXO. Với TỪNG MỤC: đối chiếu nội dung thực tế với CHÚ THÍCH KIỂM TRA và "
        "CÂU HỎI TƯ DUY; chỉ ra cụ thể cái gì đạt, cái gì thiếu/sai (dẫn chứng ngắn). "
        "Đặc biệt chú ý: mâu thuẫn nội bộ giữa các mục; mục viết nhầm bản chất; nội dung "
        "chung chung không dẫn số văn bản; phạm vi thời gian (định kỳ = trong kỳ); phụ lục "
        "được dẫn chiếu có tồn tại không.",
        "",
        NGUYEN_TAC,
        "",
        f"== KẾT QUẢ QUÉT QUY TẮC (điểm tựa, hãy kiểm chứng lại và bổ sung) ==",
        json.dumps({
            'sections_missing': meta.get('sections_missing', []),
            'phu_luc_found': [a['ten'] for a in meta.get('phu_luc_found', [])],
            'phu_luc_referenced': meta.get('phu_luc_referenced_in_body', []),
            'ngay_bao_cao': meta.get('ngay_bao_cao'),
            'phat_hien_rule': [p.get('noi_dung', '')[:600]
                               for p in base_review.get('phat_hien_chinh', [])],
            'trang_thai_rule': {m['muc']: m['trang_thai']
                                for m in base_review.get('danh_gia_muc', [])},
        }, ensure_ascii=False),
        "",
        "Các phát hiện mức LỖI ở trên đã được giữ sẵn trong phiếu: đừng chép lại vào phat_hien_chinh, chỉ ghi "
        "phát hiện MỚI. Các dòng 'cần xác minh' thì đọc nội dung mục để kết luận.",
        "",
        "== TIÊU CHÍ & NỘI DUNG TỪNG MỤC ==",
    ]
    phu_luc = {a.get('so'): a for a in meta.get('phu_luc_found', []) if a.get('so')}
    da_dua = set()
    for i in range(1, max_muc + 1):
        key = f'muc_{i}'
        sc = criteria.get(key, {})
        text = extracted.get(key, '')
        if len(text) > MAX_CHARS_PER_MUC:
            text = text[:MAX_CHARS_PER_MUC] + '\n...[đã cắt bớt]'
        parts.append(f"--- MỤC {i}: {sc.get('ten', '')} ---")
        if sc.get('tieu_de_chuan'):
            parts.append(f"[TIÊU ĐỀ ĐÚNG THEO MẪU] {sc['tieu_de_chuan']}")
        if sc.get('chu_thich_goc'):
            parts.append(f"[CHÚ THÍCH KIỂM TRA GỐC] {sc['chu_thich_goc']}")
        if sc.get('cau_hoi_tu_duy'):
            parts.append("[CÂU HỎI TƯ DUY] " + " | ".join(sc['cau_hoi_tu_duy']))
        parts.append("[NỘI DUNG TRONG BÁO CÁO]")
        parts.append(text if text.strip() else "(KHÔNG TÌM THẤY MỤC NÀY)")
        for n in meta.get('phu_luc_refs_per_muc', {}).get(key, []):
            a = phu_luc.get(n)
            if a and a['key'] not in da_dua:
                da_dua.add(a['key'])
                nd = extracted.get(a['key'], '')
                parts.append(f"[PHỤ LỤC ĐƯỢC DẪN CHIẾU: {a['ten'][:90]}]")
                parts.append(nd[:MAX_CHARS_PHU_LUC] + ('\n...[đã cắt bớt]' if len(nd) > MAX_CHARS_PHU_LUC else ''))
        parts.append("")

    kl = extracted.get('ket_luan', '')
    if kl:
        parts.append("== PHẦN KẾT LUẬN CỦA BÁO CÁO (để đối chiếu chéo) ==")
        parts.append(kl[:1500])
    parts.append("")
    parts.append("Trả về DUY NHẤT JSON theo schema sau (đủ tất cả các mục 1..%d):" % max_muc)
    parts.append(SCHEMA)
    return "\n".join(parts)


def merge(base_review, ai_data, model_label=''):
    """Merge JSON AI trả về vào phiếu rule-based (giữ metadata file, thống kê tầng 1)."""
    out = json.loads(json.dumps(base_review))  # deep copy
    by_muc = {}
    # lỗi do luật nội dung tìm ra (số liệu, căn cứ, tiêu đề) luôn được giữ trong phiếu
    ten_luat = tuple(f['ten'] + ':' for f in base_review.get('luat_noi_dung', []) if f['muc_do'] == 'LOI') + ('Tiêu đề chưa đúng',)
    loi_luat = {m['muc']: [x for x in m.get('van_de', []) if x.startswith(ten_luat)] for m in base_review.get('danh_gia_muc', [])}
    for m in ai_data.get('danh_gia_muc', []) or []:
        if isinstance(m, dict) and m.get('muc'):
            by_muc[str(m['muc']).strip()] = m
    for m in out.get('danh_gia_muc', []):
        a = by_muc.get(m['muc'])
        if not a:
            continue
        st = str(a.get('trang_thai', '')).strip().upper()
        if st == 'DAT' and m['trang_thai'] in ('LOI', 'THIEU'):
            st = 'CAN_SUA'          # quy tắc đã bắt lỗi hoặc báo thiếu mục thì AI không tự nâng lên ĐẠT
        if st in VALID_ST:
            m['trang_thai'] = st
        if a.get('nhan_xet_ngan'):
            m['nhan_xet_ngan'] = str(a['nhan_xet_ngan'])[:140]
        if isinstance(a.get('dat_duoc'), list):
            m['dat_duoc'] = [str(x) for x in a['dat_duoc'] if x][:8]
        if isinstance(a.get('van_de'), list):
            moi = [str(x) for x in a['van_de'] if x]
            giu = [x for x in m.get('van_de', []) if x in loi_luat.get(m['muc'], [])]
            m['van_de'] = (giu + moi)[:12]

    ph = ai_data.get('phat_hien_chinh')
    if isinstance(ph, list) and ph:
        giu = [p for p in base_review.get('phat_hien_chinh', []) if p.get('muc_do') == 'LOI']
        out['phat_hien_chinh'] = giu + [
            {'muc_do': (p.get('muc_do', 'CAN_SUA') if isinstance(p, dict) else 'CAN_SUA'),
             'noi_dung': (p.get('noi_dung', '') if isinstance(p, dict) else str(p))}
            for p in ph][:12]
    if isinstance(ai_data.get('kien_nghi'), list) and ai_data['kien_nghi']:
        out['kien_nghi'] = [str(x) for x in ai_data['kien_nghi'] if x][:12]
    if ai_data.get('ket_luan'):
        out['ket_luan'] = str(ai_data['ket_luan'])
    xl = str(ai_data.get('xep_loai', '')).strip().upper()
    if base_review['ket_qua_chung']['xep_loai'] == 'KHÔNG ĐẠT':
        xl = 'KHÔNG ĐẠT'            # sai mẫu, thiếu nhiều mục
    elif xl == 'ĐẠT' and any(p.get('muc_do') == 'LOI' for p in base_review.get('phat_hien_chinh', [])):
        xl = 'CẦN SỬA'
    if xl in VALID_XL:
        out['ket_qua_chung']['xep_loai'] = xl
    if ai_data.get('tom_tat'):
        out['ket_qua_chung']['tom_tat'] = (str(ai_data['tom_tat'])
            + f" (Phân tích sâu bằng AI{' — ' + model_label if model_label else ''}, "
              "trên nền kiểm tra quy tắc TEXO.)")
    out['thong_ke'] = thong_ke(out['danh_gia_muc'])
    return out


def ai_review(provider, model, key, base_url, extracted, criteria, base_review):
    """Trả (review_merged | None, error | None, truncated)."""
    prompt = build_prompt(extracted, criteria, base_review)
    res = llm.ask_json(provider, model, key, prompt, base_url)
    if not res.get('ok'):
        return None, res.get('error', 'Lỗi không xác định'), False
    merged = merge(base_review, res['data'], model_label=model)
    return merged, None, bool(res.get('truncated'))
