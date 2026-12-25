#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Soát văn bản pháp lý, tiêu chuẩn mà báo cáo TVGS có dẫn, theo kho pháp lý dùng chung, xét tại NGÀY BÁO CÁO.
Người xây dựng: Hoàng Đức Vũ – Phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư.

    python scripts/soat_phap_ly.py extracted.json [--kho kho.json] [--json]

Chỉ là góp ý: báo cáo không bắt buộc phải dẫn văn bản; có dẫn thì xem còn đúng không. Không trừ điểm, không đổi xếp loại.
Lỗi căn cứ cốt lõi của mẫu báo cáo (NĐ 06, 175, 15, Luật 50) do luật R10 trong content_rules.py xử lý.
phap_ly_chung/ là bản chép nguyên văn từ bộ đề cương; sửa thì sửa ở gốc rồi chép sang.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phap_ly_chung import doi_chieu_kho as DC       # noqa: E402
from phap_ly_chung import kho_phap_ly as KHO        # noqa: E402

XEM, THEM, DUNG = "Nên xem lại", "Kho chưa có", "Dùng được"
R10 = {KHO.khoa(x) for x in ("06/2021/NĐ-CP", "175/2024/NĐ-CP", "15/2021/NĐ-CP", "50/2014/QH13")}
_TEN_MUC = {"mo_dau": "Mở đầu", "trang_bia": "Trang bìa", "can_cu": "Căn cứ", "ket_luan": "Kết luận"}
_NOI_BO = re.compile(r"/QĐ-(?!TTG|B[A-ZĐ]{2,}|UBND)")          # quyết định của dự án, công ty: không phải văn bản pháp quy


def _ten_muc(k):
    return _TEN_MUC.get(k) or (f"Mục {k[4:]}" if k.startswith("muc_") else "Phụ lục")


def _bat_dau(kho, v):
    """Ngày bắt đầu áp dụng: ghi chú trong kho; văn bản pháp luật không ghi thì lấy ngày hết hiệu lực của bản mà nó thay thế."""
    d = DC._tim_ngay(r"^(?:Hiệu lực|Áp dụng)(?: từ)?", v["Thay thế, ghi chú"])
    if d or not DC._loai(v["Ký hiệu"]):
        return d
    kh = KHO.khoa(v["Ký hiệu"])
    return min((d for d in (KHO.ngay(x["Ngày hết hiệu lực"]) for x in kho["vb"].values()
                            if kh in map(KHO.khoa, KHO.thay_the(x))) if d), default=None)


def _ban_khac_nam(kho, ky):
    """Bản khác năm của cùng tiêu chuẩn có trong kho: TCVN 5574:2012 → [TCVN 5574:2018]."""
    goc = lambda s: KHO.khoa(s).split(":")[0]
    return sorted(x["Ký hiệu"] for x in kho["vb"].values() if ":" in ky and ":" in x["Ký hiệu"] and goc(x["Ký hiệu"]) == goc(ky)
                  and KHO.khoa(x["Ký hiệu"]) != KHO.khoa(ky))


def soat(extracted, kho=None):
    """→ {"ds": [{ky_hieu, ten, o_dau, so_lan, nhom, y_kien, cap_nhat, r10}], "ngay_bao_cao", "kho": dòng mô tả kho, "ngay_kho"}"""
    kho = kho or DC.lay_kho()
    nb = extracted.get("_meta", {}).get("ngay_bao_cao")
    lap = dt.date.fromisoformat(nb) if nb else None
    phan = [(k, v) for k, v in extracted.items() if not k.startswith("_") and isinstance(v, str)]
    dong, noi = {}, {}
    for k, chu in phan:
        for _, _, ky, v in DC.tim_so_hieu(kho, chu):
            kh = KHO.khoa(ky)
            dong.setdefault(kh, v)
            if _ten_muc(k) not in noi.setdefault(kh, []):
                noi[kh].append(_ten_muc(k))
    co, xet, ds = set(dong), lap or dt.date.today(), []
    for r in DC.ra_soat("\n".join(v for _, v in phan), lap)["ds"]:
        kh = KHO.khoa(r["ky_hieu"])
        v = dong.get(kh)
        if v is None and _NOI_BO.search(kh):
            continue
        y, nhom = r["y_kien"], DUNG
        if r["tinh_trang"] in (KHO.THIEU, KHO.CHUA_RO):
            khac = _ban_khac_nam(kho, r["ky_hieu"])
            nhom, y = THEM, (f"Kho có {', '.join(khac)}, xem báo cáo ghi đúng năm hay dùng bản cũ" if khac
                             else "Kho chưa có hoặc chưa rõ, đề nghị kiểm tra thêm khi cần")
        elif r["muc_do"] in (DC.CAO, DC.VUA):
            moi = [x for x in DC.ban_thay(kho, v, xet) if KHO.khoa(x) in co]
            if r["tinh_trang"] == KHO.HET and moi:
                y = f"Văn bản cũ, dẫn cùng văn bản mới {', '.join(moi)}: chấp nhận với công trình kéo dài"
            else:
                nhom = XEM
                if r["tinh_trang"] == KHO.HET:
                    y = y.rstrip(".") + (". Thiết kế, chỉ dẫn kỹ thuật chỉ định bản cũ thì giữ nguyên" if not DC._loai(r["ky_hieu"])
                                         else ". Nên bổ sung văn bản mới")
        else:
            tu = _bat_dau(kho, v) if v else None
            if lap and tu and tu > lap:
                nhom, y = XEM, f"Chưa có hiệu lực tại ngày báo cáo (áp dụng từ {tu:%d/%m/%Y}); xem lại căn cứ hoặc ngày ghi trên báo cáo"
        ds.append(dict(ky_hieu=r["ky_hieu"], ten=DC.goi_ten(r), o_dau=", ".join(noi.get(kh, [])), so_lan=r["so_lan"], nhom=nhom,
                       y_kien=(y or "Còn hiệu lực").rstrip(".") + ".", cap_nhat=r["cap_nhat"], r10=kh in R10))
    ds.sort(key=lambda r: (XEM, THEM, DUNG).index(r["nhom"]))
    return {"ds": ds, "ngay_bao_cao": f"{lap:%d/%m/%Y}" if lap else "", "kho": DC.dong_kho(kho), "ngay_kho": kho["ngay"]}


def bang_phieu(kq, toi_da=15):
    """Bảng góp ý cho phiếu Word (khóa bang_bo_sung); None khi không có gì cần xem lại. Mục đã nêu ở R10 thì không lặp."""
    ds = [r for r in kq["ds"] if r["nhom"] == XEM and not r["r10"]]
    if not ds:
        return None
    dan = (f"Góp ý tham khảo, không ảnh hưởng kết quả đánh giá. Xét tại ngày báo cáo {kq['ngay_bao_cao']}, " if kq["ngay_bao_cao"]
           else "Góp ý tham khảo, không ảnh hưởng kết quả đánh giá. Chưa rõ ngày báo cáo nên xét tại hôm nay, ")
    dan += f"theo dữ liệu pháp lý cập nhật ngày {kq['ngay_kho']}."
    if len(ds) > toi_da:
        dan += f" Bảng nêu {toi_da} trên {len(ds)} văn bản."
    return {"tieu_de": "Văn bản, tiêu chuẩn nên xem lại", "dan": dan, "cot": ["Văn bản, tiêu chuẩn", "Ở đâu", "Góp ý"],
            "rong": [5.2, 2.6, 8.2], "hang": [[r["ten"], r["o_dau"], r["y_kien"]] for r in ds[:toi_da]]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("extracted")
    ap.add_argument("--kho", help="kho đã tải (.csv, hoặc .json đọc từ Google Sheets); bỏ trống thì đọc trực tuyến, không được thì dùng bản lưu")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.kho:
        DC.dat_kho(os.path.abspath(a.kho))
    with open(a.extracted, encoding="utf-8") as f:
        kq = soat(json.load(f))
    if a.json:
        print(json.dumps({**kq, "bang_bo_sung": bang_phieu(kq)}, ensure_ascii=False, indent=2))
        return
    print(f"SOÁT VĂN BẢN PHÁP LÝ (góp ý, không trừ điểm) – ngày báo cáo: {kq['ngay_bao_cao'] or 'chưa rõ, xét tại hôm nay'}\nKho: {kq['kho']}")
    if not kq["ds"]:
        print("Báo cáo không dẫn số hiệu văn bản nào. Không bắt buộc.")
    for r in kq["ds"]:
        print(f"  [{r['nhom']}] {r['ten']} ({r['o_dau']}): {r['y_kien']}" + (" Đã nêu ở luật R10." if r["r10"] and r["nhom"] == XEM else ""))


if __name__ == "__main__":
    main()
