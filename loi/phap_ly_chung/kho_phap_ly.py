# -*- coding: utf-8 -*-
"""KHO PHÁP LÝ DÙNG CHUNG – tình trạng hiệu lực của văn bản, tiêu chuẩn.
Bản chuẩn là một Google Sheet, trang tính đầu tiên; du_lieu/kho_phap_ly.csv là bản lưu kèm để dùng khi không có mạng.
Tệp này đứng độc lập (chỉ dùng thư viện chuẩn): công cụ khác muốn dùng kho thì chép tệp này và bản lưu .csv.
Người xây dựng: Hoàng Đức Vũ – Phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư.

    from core import kho_phap_ly as KHO
    kho = KHO.tai()                       # {"ngay": "24/12/2026", "nguon": "trực tuyến" | "bản lưu", "vb": {...}}
    KHO.tim(kho, "06/2021/NĐ-CP")         # None nếu kho chưa có → đề nghị kiểm tra thêm
"""
import csv
import datetime as dt
import io
import json
import os
import re
import urllib.request

KHO_ID = "1b1t6wjZ9l--Jyg2eEKtnTM-c4wU8be7wHlE3kJeUPH4"
BAN_LUU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "du_lieu", "kho_phap_ly.csv")
COT = ["Ký hiệu", "Tên, nội dung", "Tình trạng", "Ngày hết hiệu lực", "Thay thế, ghi chú", "Nguồn", "Ngày tra", "Mức tra", "Ưu tiên", "Ký hiệu thay thế"]
CON, HET, MOT_PHAN, SAP = "Còn hiệu lực", "Hết hiệu lực", "Hết hiệu lực một phần", "Chưa có hiệu lực"
CHUA_RO, CHO = "Chưa xác định", "Chờ tra"
THIEU = "Đề nghị kiểm tra thêm"
ICON = {CON: "🟢", HET: "🔴", MOT_PHAN: "🟠", SAP: "🟡", CHUA_RO: "⚪", THIEU: "⚪"}


def khoa(ky_hieu):
    """Đưa các cách ghi khác nhau về một khóa: 6/2021/ND-CP = 06/2021/NĐ-CP; TCVN 5574-2018 = TCVN 5574:2018."""
    s = re.sub(r"\s+", "", ky_hieu or "").upper().replace("–", "-").replace("Ð", "Đ")
    s = s.replace("/ND-", "/NĐ-").replace("/QD-", "/QĐ-").replace("BLDTBXH", "BLĐTBXH")
    s = re.sub(r"-((?:19|20)\d{2})(?=/|$)", r":\1", s)
    return re.sub(r"^0+(?=\d)", "", s)


def ngay(s):
    """Đọc ngày ghi kiểu 2026-12-24 hoặc 24/12/2026."""
    s = (s or "").strip()
    for kieu in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s, kieu).date()
        except ValueError:
            pass
    return None


def _doc(chu):
    """Nhận .csv xuất từ kho, hoặc .json do công cụ đọc Google Sheets trả về ({"values": [[…], …]})."""
    vb = {}
    chu = chu.lstrip("\ufeff")
    if chu.lstrip().startswith("{"):
        bang = json.loads(chu)["values"]
        cot, dong = bang[0], [dict(zip(bang[0], d + [""] * (len(bang[0]) - len(d)))) for d in bang[1:]]
    else:
        dong = csv.DictReader(io.StringIO(chu))
        cot = dong.fieldnames or []
    if not set(COT[:3] + COT[6:7]) <= set(cot):
        raise ValueError("Kho pháp lý sai cột")
    for r in dong:
        if (r["Ký hiệu"] or "").strip():
            vb[khoa(r["Ký hiệu"])] = {k: (r.get(k) or "").strip() for k in COT}
    return vb


def thay_the(v):
    """Các số hiệu thay thế trực tiếp ghi ở cột "Ký hiệu thay thế"; kho cũ chưa có cột này thì trả danh sách rỗng."""
    return [x.strip() for x in ((v or {}).get("Ký hiệu thay thế") or "").split(";") if x.strip()]


def _ma_kho():
    return os.environ.get("KHO_PHAP_LY_ID") or KHO_ID


def tai(truc_tuyen=True, luu_lai=False, cho=5):
    """Đọc kho trực tuyến; không được thì dùng bản lưu. luu_lai=True: ghi đè bản lưu trên máy bằng bản mới."""
    with open(BAN_LUU, encoding="utf-8-sig") as f:
        chu = f.read()
    vb, nguon = _doc(chu), "bản lưu kèm công cụ"
    if truc_tuyen and _ma_kho() and not _ma_kho().startswith("__"):
        try:
            with urllib.request.urlopen(f"https://docs.google.com/spreadsheets/d/{_ma_kho()}/export?format=csv", timeout=cho) as r:
                if "text/csv" not in r.headers.get("Content-Type", ""):
                    raise ValueError("Kho chưa mở quyền xem bằng đường liên kết")
                moi = r.read().decode("utf-8")
            vb_moi = _doc(moi)
            if len(vb_moi) < 0.7 * len(vb):         # kho bị xóa nhầm nhiều dòng: không tin, giữ bản lưu
                raise ValueError("Kho trực tuyến thiếu nhiều dòng")
            thieu = set(vb) - set(vb_moi)           # kho không xóa dòng: thiếu là do xóa nhầm, giữ lại dòng cũ và không ghi đè bản lưu
            vb, nguon = {**{k: vb[k] for k in thieu}, **vb_moi}, "kho trực tuyến"
            if luu_lai and moi != chu and not thieu:
                tam = f"{BAN_LUU}.{os.getpid()}.tmp"       # ghi xong mới thay, công cụ khác đang đọc không gặp tệp dở dang
                with open(tam, "w", encoding="utf-8", newline="") as f:
                    f.write(moi)
                os.replace(tam, BAN_LUU)
        except (OSError, ValueError):
            pass
    ds = [d for d in (ngay(v["Ngày tra"]) for v in vb.values()) if d]
    return {"ngay": max(ds).strftime("%d/%m/%Y") if ds else "chưa rõ", "nguon": nguon, "moi": nguon == "kho trực tuyến", "vb": vb,
            "so_co": sum(1 for v in vb.values() if v["Tình trạng"] != CHO)}


def tinh_trang(v, tai_ngay=None):
    """Tình trạng tại một ngày; văn bản đã có ngày hết hiệu lực thì tới ngày đó tự chuyển."""
    if not v or v["Tình trạng"] in ("", CHO):
        return THIEU
    het = ngay(v["Ngày hết hiệu lực"])
    if v["Tình trạng"] == CON and het and het <= (tai_ngay or dt.date.today()):
        return HET
    return v["Tình trạng"] if v["Tình trạng"] in ICON else CHUA_RO


def tim(kho, ky_hieu, loai=""):
    """Tìm theo ký hiệu. Ký hiệu thiếu phần cuối ("Nghị định 06/2021", "QCVN 06:2022") chỉ nhận khi khớp đúng một văn bản."""
    k = khoa(ky_hieu)
    if not k:
        return None
    vb = kho["vb"]
    if k in vb:
        return vb[k]
    if re.fullmatch(r"\d+/\d{4}", k):
        dau = {"Nghị định": "NĐ-", "Thông tư": "TT-", "Quyết định": "QĐ-", "Nghị quyết": "NQ"}.get(loai)
        ung = [v for kk, v in vb.items() if dau and kk.startswith(k + "/" + dau)]
    elif k.startswith("QC"):
        ung = [v for kk, v in vb.items() if kk.split("/")[0] == k.split("/")[0] and ("/" not in k or "/" not in kk)]
    else:
        ung = []
    return ung[0] if len(ung) == 1 else None


def ghep(kho, items):
    """Gắn c['hieu_luc'] và c['kho'] cho từng mục danh mục. Trả danh sách mục kho chưa có."""
    thieu = []
    for c in items:
        v = tim(kho, c["symbol"], c["vtype"]) if c["symbol"] else None
        c["hieu_luc"] = tinh_trang(v)
        c["kho"] = v if c["hieu_luc"] != THIEU else None
        if c["kho"] is None:
            thieu.append(c["display"])
    return thieu


def mo_ta(c):
    """(tình trạng có biểu tượng, thay thế – ghi chú, căn cứ và ngày cập nhật) để đưa vào bảng."""
    v = c.get("kho")
    nhan = f"{ICON[c['hieu_luc']]} {c['hieu_luc']}"
    if not v:
        return nhan, "", "Kho chưa có dữ liệu"
    ghi = v["Thay thế, ghi chú"]
    het = ngay(v["Ngày hết hiệu lực"])
    if het:
        ghi = f"{'Hết hiệu lực từ' if c['hieu_luc'] == HET else 'Sẽ hết hiệu lực từ'} {het:%d/%m/%Y}. {ghi}".strip()
    d = ngay(v["Ngày tra"])
    return nhan, ghi, (f"Dữ liệu cập nhật ngày {d:%d/%m/%Y}" if d else "Theo danh mục Phòng Kỹ thuật") + (f" ({v['Mức tra'].lower()})" if v["Mức tra"] else "")
