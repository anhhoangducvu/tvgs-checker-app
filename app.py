# -*- coding: utf-8 -*-
"""Kiểm tra báo cáo tư vấn giám sát (Phụ lục IV NĐ 06/2021 và NĐ 207/2026).
Người xây dựng: Hoàng Đức Vũ – Phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư.

Lớp quy tắc luôn chạy tại máy, miễn phí. AI là tùy chọn, người dùng tự nhập khóa.
Trích xuất, luật nội dung, tiêu chí và phiếu Word nằm ở loi/ và criteria/, chép nguyên từ bộ quy tắc gốc.
"""
import hashlib
import io
import json
import os
import re
import shutil
import tempfile

import streamlit as st

from core import ai_reviewer, analyzer, llm, phien_ban, ui
from core.loi_chung import BO_LUAT, check_criteria, content_rules, extract_sections, generate_review_docx, soat_phap_ly
from core.render_html import build_html

GOC = os.path.dirname(os.path.abspath(__file__))
TIEU_CHI = os.path.join(GOC, "criteria")
TEP_KHOA = os.path.join(GOC, ".api_keys.json")
TRUONG_PHONG_TEN = "Hoàng Đức Vũ"
KHONG_AI = "(Không dùng AI)"
TAI_MAY = os.environ.get("TEXO_CHAY_TAI_MAY") == "1"      # máy chủ dùng chung thì không lưu khóa: người khác sẽ thấy
CRIT_MAP = {
    ("dinh_ky", "nd06"): "dinh_ky_8muc.json",
    ("dinh_ky", "nd207"): "dinh_ky_9muc.json",
    ("hoan_thanh", "nd06"): "hoan_thanh_12muc.json",
    ("hoan_thanh", "nd207"): "hoan_thanh_13muc.json",
}
TT = {"DAT": "Đạt", "CAN_SUA": "Cần sửa", "LOI": "Lỗi", "THIEU": "Thiếu mục"}
XL_MAU = {"ĐẠT": "la", "ĐẠT CÓ ĐIỀU KIỆN": "xanh", "CẦN SỬA": "cam", "KHÔNG ĐẠT": "do"}

ui.mo_app()


# ---------------------------------------------------------------- tiện ích ---
def doc_json(duong_dan):
    try:
        with open(duong_dan, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def ghi_khoa(d):
    with open(TEP_KHOA, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


@st.cache_data(show_spinner=False, max_entries=4)
def trich(noi_dung, ten, loai, nghi_dinh, ngay):
    tam = tempfile.mkdtemp(prefix="tvgs_")
    try:
        f = os.path.join(tam, "bao_cao" + os.path.splitext(ten)[1].lower())
        with open(f, "wb") as fh:
            fh.write(noi_dung)
        return extract_sections.trich_xuat(f, loai, nghi_dinh, ngay, ten)
    finally:
        shutil.rmtree(tam, ignore_errors=True)


@st.cache_data(show_spinner=False)
def tep_lech():
    return phien_ban.tep_lech()


def ds_du_an():
    kq = {}
    for t in sorted(os.listdir(TIEU_CHI)):
        if t.startswith("tvgs_") and t != "tvgs_chung.json":
            d = doc_json(os.path.join(TIEU_CHI, t))
            kq[d.get("_meta", {}).get("name", t).replace("Tiêu chí dự án: ", "")] = t
    return kq


# ---------------------------------------------------------------- thanh bên ---
with st.sidebar:
    st.markdown("### Trợ lý AI (tùy chọn)")
    ncc = st.selectbox("Nhà cung cấp", [KHONG_AI] + list(llm.PROVIDERS),
                       format_func=lambda k: llm.PROVIDERS[k]["label"] if k in llm.PROVIDERS else k)
    use_ai, model, base_url, khoa = ncc != KHONG_AI, None, None, None
    if not use_ai:
        st.caption("Đang chạy bằng bộ quy tắc TEXO: miễn phí, báo cáo không gửi ra ngoài.")
    else:
        da_luu = doc_json(TEP_KHOA) if TAI_MAY else {}
        cu = da_luu.get(ncc, {})
        khoa = st.text_input("Khóa API", value=cu.get("api_key", ""), type="password", key=f"khoa_{ncc}")
        if llm.PROVIDERS[ncc]["needs_base_url"]:
            base_url = st.text_input("Base URL", value=cu.get("base_url", ""), placeholder="https://openrouter.ai/api/v1")
        if ui.rong(st.button, "Lấy danh sách mô hình", disabled=not khoa):
            with st.spinner("Đang lấy danh sách…"):
                ok, kq = llm.list_models(ncc, khoa, base_url)
            if ok:
                st.session_state[f"models_{ncc}"] = kq
            else:
                st.error(kq)
        if st.session_state.get(f"models_{ncc}"):
            model = st.selectbox("Mô hình", st.session_state[f"models_{ncc}"])
            if ui.rong(st.button, "Kiểm tra kết nối"):
                with st.spinner("Đang gọi thử…"):
                    ok, tin = llm.test_connection(ncc, model, khoa, base_url)
                (st.success if ok else st.error)(("Kết nối được: " if ok else "") + tin)
        st.caption(llm.PROVIDERS[ncc]["note"])
        luu = TAI_MAY and st.checkbox("Lưu khóa trên máy này", value=ncc in da_luu)
        moi = {"api_key": khoa or "", "base_url": base_url or ""}
        if luu and khoa and cu != moi:
            ghi_khoa({**da_luu, ncc: moi})
        elif not luu and ncc in da_luu:
            ghi_khoa({k: v for k, v in da_luu.items() if k != ncc})
        st.caption("Bật AI thì **toàn văn báo cáo** được gửi tới nhà cung cấp đã chọn; báo cáo mật thì không dùng AI. "
                   "Chỉ lưu khóa trên máy cá nhân; lộ khóa do cách dùng thuộc trách nhiệm người dùng.")
    ai_ready = bool(use_ai and khoa and model and (base_url or not llm.PROVIDERS[ncc]["needs_base_url"]))
    if use_ai and not ai_ready:
        st.info("Nhập khóa, lấy danh sách rồi chọn mô hình để bật AI.")

    st.divider()
    lech = tep_lech()
    st.markdown(ui.nhan(f"Bộ quy tắc v{phien_ban.PHIEN_BAN}" + (" – nguyên bản" if not lech else " – có tệp bị sửa"),
                        "cam" if lech else "la"), unsafe_allow_html=True)
    if lech:
        st.caption("Khác bản gốc: " + ", ".join(lech[:5]))
    st.markdown("**Dữ liệu pháp lý dùng chung**")
    st.caption(soat_phap_ly.DC.dong_kho())
    ui.nut_dang_xuat()
    st.markdown(f'<div class="chan">Cập nhật {phien_ban.NGAY}<br>Người xây dựng: {phien_ban.NGUOI_XAY_DUNG}<br>'
                'Kiểm tra văn bản pháp luật mới nhất bằng Công cụ Rà soát căn cứ pháp lý.</div>', unsafe_allow_html=True)

ui.dau_trang(ui.nhan("Quy tắc + AI", "la") if ai_ready else
             ui.nhan("AI chưa đủ cấu hình", "cam") if use_ai else ui.nhan("Chế độ quy tắc", "xanh"))

# --------------------------------------------------------------- 1. chọn tệp ---
with ui.the("tai"):
    ui.muc(1, "Chọn báo cáo cần kiểm tra")
    duoi = ["docx", "pdf"] + (["md", "txt"] if shutil.which("pandoc") else [])
    up = st.file_uploader("Báo cáo TVGS", type=duoi, label_visibility="collapsed")
    c1, c2, c3 = st.columns([1.35, 1.6, 1])
    loai_chon = c1.radio("Loại báo cáo", ["Tự nhận diện", "Hoàn thành", "Định kỳ"], horizontal=True)
    nd_chon = c2.radio("Nghị định", ["Theo ngày báo cáo", "NĐ 207/2026", "NĐ 06/2021"], horizontal=True,
                       help="Báo cáo ghi ngày từ 01/7/2026 theo NĐ 207/2026, trước ngày đó theo NĐ 06/2021.")
    ngay = c3.date_input("Ngày ghi trên báo cáo", value=None, format="DD/MM/YYYY",
                         help="Để trống thì công cụ tự đọc. Nhập khi ngày viết tay hoặc đọc sai.")
    with st.expander("Tùy chọn bộ luật"):
        t1, t2, t3 = st.columns(3)
        bo = t1.selectbox("Bộ luật nội dung", list(BO_LUAT), help="Chọn bản cũ khi luật mới chưa phù hợp với dự án.")
        tat = t2.multiselect("Tắt riêng từng luật", list(content_rules.RULE_NAMES), placeholder="Không tắt",
                             format_func=lambda k: f"{k} – {content_rules.RULE_NAMES[k]}")
        du_an_rieng = ds_du_an()
        da_chon = t3.selectbox("Tiêu chí riêng của dự án", ["(Không)"] + list(du_an_rieng),
                               help="Chỉ áp dụng cho báo cáo hoàn thành 12 mục (NĐ 06/2021).")
if not up:
    st.info("Chọn báo cáo ở trên, công cụ chấm ngay bằng bộ quy tắc. AI (nếu bật) chạy sau, trên nền kết quả này.")
    st.stop()

# ------------------------------------------------- trích xuất và chấm bằng quy tắc ---
noi_dung = up.getvalue()
loai = {"Hoàn thành": "hoan_thanh", "Định kỳ": "dinh_ky"}.get(loai_chon)
nd = {"NĐ 207/2026": "nd207", "NĐ 06/2021": "nd06"}.get(nd_chon)
try:
    with st.spinner("Đang đọc báo cáo…"):
        extracted = trich(noi_dung, up.name, loai, nd, ngay.strftime("%d/%m/%Y") if ngay else None)
except Exception as loi:  # noqa: BLE001
    if "scan" in str(loi).lower():
        st.error("Tệp PDF này là bản scan, không có lớp chữ. Hãy xin đơn vị lập báo cáo gửi bản Word.")
    else:
        st.error(f"Không đọc được tệp: {loi}")
    st.stop()

meta = extracted["_meta"]
rtype, decree, so_muc = meta["loai_bao_cao"], meta["nghi_dinh"], meta["so_muc_chuan"]
criteria = doc_json(os.path.join(TIEU_CHI, CRIT_MAP[(rtype, decree)]))
if da_chon != "(Không)":
    if (rtype, decree) == ("hoan_thanh", "nd06"):
        criteria = check_criteria.merge_criteria(criteria, doc_json(os.path.join(TIEU_CHI, du_an_rieng[da_chon])))
    else:
        st.warning("Tiêu chí riêng của dự án viết theo mẫu 12 mục NĐ 06/2021 nên không áp dụng cho báo cáo này.")
if not criteria:
    st.error("Thiếu tệp tiêu chí trong thư mục criteria. Dựng lại bộ công cụ rồi mở lại.")
    st.stop()

tat_luat = BO_LUAT[bo] | set(tat)
base_review = analyzer.analyze(extracted, criteria, nguoi_danh_gia_ten="", truong_phong_ten=TRUONG_PHONG_TEN, tat_luat=tat_luat)
base_review.update({k: v for k, v in analyzer.guess_project_info(extracted).items() if v})

# ------------------------------------------- văn bản pháp lý có dẫn (góp ý, không tính vào xếp loại) ---
phap_ly = soat_phap_ly.soat(extracted)
bang_pl = soat_phap_ly.bang_phieu(phap_ly)
if bang_pl:
    base_review["bang_bo_sung"].append(bang_pl)

# ---------------------------------------------------------------- lớp AI ---
dau_vet = hashlib.md5(noi_dung + repr((up.name, rtype, decree, str(ngay), sorted(tat_luat), da_chon)).encode()).hexdigest()[:10]
if st.session_state.get("ai_sig") != dau_vet:
    st.session_state.pop("ai_review", None)
    st.session_state["ai_sig"] = dau_vet
if ai_ready:
    if ui.rong(st.button, "Phân tích sâu bằng AI", type="primary"):
        with st.spinner("AI đang đọc từng mục (20–90 giây)…"):
            kq, loi, cut = ai_reviewer.ai_review(ncc, model, khoa, base_url, extracted, criteria, base_review)
        if loi:
            st.error(f"Gọi AI không thành công: {loi} Vẫn dùng kết quả quy tắc.")
        else:
            st.session_state["ai_review"] = kq
            st.session_state["ai_lan"] = st.session_state.get("ai_lan", 0) + 1
            if cut:
                st.warning("Phản hồi AI có thể bị cắt cụt. Nếu thiếu mục, chọn mô hình mạnh hơn.")
ai_result = st.session_state.get("ai_review") if ai_ready else None
review = json.loads(json.dumps(ai_result or base_review))
K = f"{dau_vet}_{'ai%d' % st.session_state.get('ai_lan', 0) if ai_result else 'qt'}"   # khóa ô nhập theo tệp, tránh giữ chữ của báo cáo trước

# --------------------------------------------------------------- 2. kết quả ---
xl = review["ket_qua_chung"]["xep_loai"]
luat = base_review["luat_noi_dung"]
n_loi, n_thieu = sum(f["muc_do"] == "LOI" for f in luat), len(meta["sections_missing"])
with ui.the("ket_qua"):
    ui.muc(2, "Kết quả kiểm tra")
    ngay_bc = meta.get("ngay_bao_cao")
    ngay_chu = "/".join(reversed(ngay_bc.split("-"))) if ngay_bc else None
    ui.o_so_lieu([
        ("Định kỳ" if rtype == "dinh_ky" else "Hoàn thành", "Loại báo cáo", f"mẫu {so_muc} mục", ""),
        ("207/2026" if decree == "nd207" else "06/2021", "Nghị định",
         f"báo cáo ghi ngày {ngay_chu}" if ngay_chu else "chưa đọc được ngày", "xanh" if ngay_chu else "cam"),
        (f"{len(meta['sections_found'])}/{so_muc}", "Mục tìm thấy", f"thiếu {n_thieu} mục" if n_thieu else "đủ mục", "cam" if n_thieu else "la"),
        (n_loi, "Lỗi luật nội dung", f"{len(luat) - n_loi} cảnh báo cần xác minh", "do" if n_loi else "la")])
    ui.ket_luan(f"Xếp loại sơ bộ ({'quy tắc + AI' if ai_result else 'quy tắc'}): <b>{xl}</b>", XL_MAU.get(xl, "xam"))
    if not ngay_bc:
        st.warning("Không đọc được ngày ghi trên báo cáo (viết tay, để trống hoặc cách ghi lạ). "
                   "Nhập ngày ở bước 1 để chọn đúng nghị định và chạy đúng các luật về ngày.")
    for t in (meta.get("template_issues") or [])[:3]:
        (st.error if meta.get("template_severity") == "nghiem_trong" else st.warning)(t)
    n_xem = sum(r["nhom"] == soat_phap_ly.XEM for r in phap_ly["ds"])
    tab_l, tab_v, tab_p, tab_t = st.tabs([f"Luật nội dung ({len(luat)})", f"Văn bản pháp lý ({n_xem} cần xem)" if n_xem else "Văn bản pháp lý",
                                          "Xem phiếu đánh giá", "Chi tiết trích xuất"])
    with tab_v:
        if not phap_ly["ds"]:
            st.info("Báo cáo không dẫn số hiệu văn bản, tiêu chuẩn nào. Không bắt buộc.")
        else:
            dau = {soat_phap_ly.XEM: "🟠 ", soat_phap_ly.THEM: "⚪ "}
            ui.bang([("Kết quả", 15), ("Văn bản, tiêu chuẩn", 30), ("Ở đâu", 11), ("Góp ý", 44)],
                    [(dau.get(r["nhom"], "🟢 ") + r["nhom"], r["ten"], r["o_dau"],
                      r["y_kien"] + (" Đã nêu ở luật R10." if r["r10"] and r["nhom"] == soat_phap_ly.XEM else "")) for r in phap_ly["ds"]])
        st.caption((f"Xét tại ngày báo cáo {phap_ly['ngay_bao_cao']}" if phap_ly["ngay_bao_cao"] else "Chưa rõ ngày báo cáo nên xét tại hôm nay")
                   + f", theo dữ liệu cập nhật ngày {phap_ly['ngay_kho']}. Chỉ là góp ý, không trừ điểm; văn bản cần xem được đưa vào một bảng riêng trong phiếu.")
    with tab_l:
        if not luat:
            st.success("Không phát hiện lỗi số liệu, căn cứ, tiêu đề theo các luật đang bật.")
        for f in luat:
            noi = f" (mục {f['muc'][4:]})" if (f.get("muc") or "").startswith("muc_") else ""
            with st.expander(f"{'🔴' if f['muc_do'] == 'LOI' else '🟠'} {f['id']} – {f['ten']}{noi}: {f['noi_dung']}", expanded=False):
                for v in f["vi_du"][:50]:
                    st.text("– " + v)
                if not f["vi_du"]:
                    st.caption("Không có ví dụ kèm theo.")
        st.caption("🔴 lỗi, 🟠 cảnh báo cần người kiểm tra xác minh trước khi đưa vào phiếu.")
    with tab_t:
        st.write("**Dấu hiệu nhận diện:**")
        for s in meta["dau_hieu_nhan_dien"] + meta["dau_hieu_nghi_dinh"]:
            st.text("– " + s)
        st.write("**Phụ lục trong tệp:** " + (", ".join(a["ten"] for a in meta["phu_luc_found"]) or "không có"))
        st.write("**Phụ lục được dẫn chiếu:** " + (", ".join(meta["phu_luc_referenced_in_body"]) or "không có"))
        for m in ["trang_bia", "mo_dau", "can_cu"] + [f"muc_{i}" for i in range(1, so_muc + 1)] + ["ket_luan"]:
            if m in extracted:
                with st.expander(f"{content_rules.sec_name(m)}: {len(extracted[m])} ký tự, {meta['tables_per_section'].get(m, 0)} bảng"):
                    st.text(extracted[m][:4000])

# ------------------------------------------------------- 3. hiệu chỉnh, tải phiếu ---
with ui.the("phieu"):
    ui.muc(3, "Hiệu chỉnh và tải phiếu đánh giá")
    a, b = st.columns(2)
    for cot, khoa_o, nhan_o in ((a, "du_an", "Dự án, công trình"), (b, "hang_muc_giai_doan", "Hạng mục, giai đoạn"),
                                (a, "chu_dau_tu", "Chủ đầu tư"), (b, "don_vi_lap", "Đơn vị lập báo cáo"),
                                (a, "so_phieu", "Số phiếu đánh giá"), (b, "nguoi_danh_gia_ten", "Người đánh giá")):
        review[khoa_o] = cot.text_input(nhan_o, review.get(khoa_o, ""), key=f"{khoa_o}_{K}")
    if rtype == "dinh_ky":
        review["ky_bao_cao"] = st.text_input("Kỳ báo cáo", review.get("ky_bao_cao", ""), key=f"ky_{K}")
    ds_xl = list(XL_MAU)
    review["ket_qua_chung"]["xep_loai"] = st.selectbox("Xếp loại", ds_xl, index=ds_xl.index(xl) if xl in ds_xl else 2, key=f"xl_{K}")
    with st.expander("Sửa trạng thái, nhận xét từng mục"):
        for i, m in enumerate(review["danh_gia_muc"]):
            x, y, z = st.columns([1.4, 1, 3])
            x.markdown(f"**{m['muc']}** – {m['ten'][:45]}")
            m["trang_thai"] = y.selectbox("Trạng thái", list(TT), index=list(TT).index(m["trang_thai"]), format_func=TT.get,
                                          key=f"st{i}_{K}", label_visibility="collapsed")
            m["nhan_xet_ngan"] = z.text_input("Nhận xét", m["nhan_xet_ngan"], key=f"nx{i}_{K}", label_visibility="collapsed")
    review["thong_ke"] = analyzer.thong_ke(review["danh_gia_muc"])
    review["ket_qua_chung"]["tom_tat"] = st.text_area("Tóm tắt kết quả", review["ket_qua_chung"]["tom_tat"], height=100, key=f"tt_{K}")
    kien_nghi = st.text_area("Kiến nghị (mỗi dòng một ý)", "\n".join(review.get("kien_nghi", [])), height=150, key=f"kn_{K}")
    review["kien_nghi"] = [d.strip() for d in kien_nghi.split("\n") if d.strip()]
    review["ket_luan"] = st.text_area("Kết luận", review["ket_luan"], height=110, key=f"kl_{K}")

    html_str = build_html(review)
    ten = f"Đánh giá báo cáo TVGS {'định kỳ' if rtype == 'dinh_ky' else 'hoàn thành'} - {(review['du_an'] or os.path.splitext(up.name)[0])[:60]}"
    if review["hang_muc_giai_doan"]:
        ten += " - " + review["hang_muc_giai_doan"][:40]
    ten = " ".join(re.sub(r'[\\/:*?"<>|\r\n]+', "-", ten).split()).rstrip(". ") + (" (AI)" if ai_result else "")
    word = io.BytesIO()
    generate_review_docx.generate(review, word)
    d1, d2 = st.columns(2)
    ui.rong(d1.download_button, "Tải phiếu Word", word.getvalue(), file_name=ten + ".docx", type="primary",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    ui.rong(d2.download_button, "Tải bản HTML", html_str.encode("utf-8"), file_name=ten + ".html", mime="text/html")
    st.caption("Phiếu hỗ trợ đánh giá; người kiểm tra đọc lại báo cáo và chịu trách nhiệm ý kiến cuối cùng.")

with tab_p:
    if hasattr(st, "iframe"):       # Streamlit mới; bản cũ dùng components
        st.iframe(html_str, height=1100)
    else:
        st.components.v1.html(html_str, height=1100, scrolling=True)
