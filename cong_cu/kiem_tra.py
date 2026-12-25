# -*- coding: utf-8 -*-
"""Tự lập một báo cáo mẫu có lỗi biết trước, chấm và xuất phiếu, để chắc công cụ chạy đúng trên máy này."""
import io
import os
import sys

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, GOC)

try:
    import json
    import tempfile
    import streamlit
    if tuple(int(x) for x in streamlit.__version__.split(".")[:2]) < (1, 40):
        raise RuntimeError(f"Streamlit {streamlit.__version__} quá cũ, cần từ 1.40")
    from docx import Document
    from core import analyzer, phien_ban
    from core.loi_chung import extract_sections, generate_review_docx, soat_phap_ly

    with open(os.path.join(GOC, "criteria", "hoan_thanh_13muc.json"), encoding="utf-8") as f:
        tc = json.load(f)
    d = Document()
    for s in ("Hà Nội, ngày 15 tháng 8 năm 2026", "BÁO CÁO HOÀN THÀNH CÔNG TÁC GIÁM SÁT THI CÔNG XÂY DỰNG",
              "Căn cứ Nghị định số 207/2026/NĐ-CP;", "Căn cứ Nghị định số 175/2024/NĐ-CP;",
              "Đoàn Tư vấn giám sát xin kính báo cáo như sau:"):
        d.add_paragraph(s)
    la_ma = "I II III IV V VI VII VIII IX X XI XII XIII".split()
    for i, so in enumerate(la_ma, 1):
        td = tc[f"muc_{i}"]["tieu_de_chuan"]
        d.add_paragraph(f"{so}. " + (td.split(", bao gồm")[0] if i == 10 else td))
        d.add_paragraph("Nội dung thực hiện phù hợp hồ sơ thiết kế được duyệt.")
    with tempfile.TemporaryDirectory() as tam:
        p = os.path.join(tam, "mau.docx")
        d.save(p)
        ex = extract_sections.trich_xuat(p)
    m = ex["_meta"]
    r = analyzer.analyze(ex, tc)
    co = {f["id"] for f in r["luat_noi_dung"]}
    if (m["loai_bao_cao"], m["nghi_dinh"], len(m["sections_found"])) != ("hoan_thanh", "nd207", 13) or not {"R9", "R10", "R15"} <= co:
        raise RuntimeError(f"kết quả chấm báo cáo mẫu không đúng: {m['loai_bao_cao']}, {m['nghi_dinh']}, {sorted(co)}")
    pl = {x["ky_hieu"]: x["nhom"] for x in soat_phap_ly.soat(ex)["ds"]}
    if pl.get("207/2026/NĐ-CP") != soat_phap_ly.DUNG or pl.get("175/2024/NĐ-CP") != soat_phap_ly.XEM:
        raise RuntimeError(f"kết quả soát văn bản pháp lý không đúng: {pl}")
    b = io.BytesIO()
    generate_review_docx.generate(r, b)
    lech = phien_ban.tep_lech()
    print(f"Chạy tốt: chấm báo cáo mẫu đúng, xuất được phiếu Word. Kho pháp lý: {soat_phap_ly.DC.dong_kho()} Bộ quy tắc v{phien_ban.PHIEN_BAN}"
          + (", nguyên bản." if not lech else f", có {len(lech)} tệp khác bản gốc: " + ", ".join(lech)))
except Exception as e:  # noqa
    print(f"Chưa chạy được: {type(e).__name__}: {e}")
    sys.exit(1)
