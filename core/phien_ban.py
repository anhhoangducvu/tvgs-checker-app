# -*- coding: utf-8 -*-
"""Tên công cụ và phiên bản bộ quy tắc. Số phiên bản đọc từ DONG_BO.json do bộ dựng ghi, không sửa tay."""
import hashlib
import json
import os

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEN = "Kiểm tra báo cáo tư vấn giám sát"
MO_TA = "Phụ lục IV – NĐ 207/2026 và NĐ 06/2021"
NGUOI_XAY_DUNG = "Hoàng Đức Vũ – Phòng Kỹ thuật"

try:
    with open(os.path.join(GOC, "DONG_BO.json"), encoding="utf-8") as _f:
        DONG_BO = json.load(_f)
except (OSError, ValueError):
    DONG_BO = {}
PHIEN_BAN = DONG_BO.get("phien_ban", "?")
NGAY = DONG_BO.get("ngay", "?")


def bam(duong_dan):
    """Mã băm nội dung, bỏ qua khác biệt xuống dòng Windows/Linux của tệp chữ."""
    with open(duong_dan, "rb") as f:
        b = f.read()
    if not duong_dan.lower().endswith((".png", ".ico")):
        b = b.replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()


def tep_lech():
    """Các tệp thiếu hoặc đã bị sửa so với lúc dựng. Rỗng là khớp hoàn toàn.
    Bỏ qua tệp ẩn (.gitignore, .streamlit/...): kéo thả lên GitHub hay bị sót, và không thuộc bộ quy tắc."""
    if not DONG_BO.get("tep"):
        return ["DONG_BO.json"]
    return [t for t, h in DONG_BO["tep"].items()
            if not t.startswith(".") and (not os.path.isfile(os.path.join(GOC, t)) or bam(os.path.join(GOC, t)) != h)]
