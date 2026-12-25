# -*- coding: utf-8 -*-
"""Giao diện theo nhận diện các app Phòng Kỹ thuật TEXO: nền sáng, thẻ trắng, tím than, xanh cyan.
Trang đăng nhập dùng chung nằm ở core/dang_nhap.py (dùng chung cho mọi app)."""
import base64
import html
import os

import streamlit as st

from . import dang_nhap as DN
from .phien_ban import MO_TA, TEN

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, "assets", "logo_texo.png")
ICON = os.path.join(ROOT, "assets", "bieu_tuong.png")

CSS = """
<style>
:root {--tim:#0C0150; --xanh:#01A0C7; --muc:#2b2b33; --mo:#5d6172; --vien:#dfe2ec; --nen:#f4f6fb;}
.stApp {background:var(--nen);}
[data-testid="stExpander"] details {background:#fff;}
header[data-testid="stHeader"] {background:transparent;}
.block-container {padding:3.4rem 1.6rem 3rem !important; max-width:1240px;}
section[data-testid="stSidebar"] {background:#fff; border-right:1px solid var(--vien);}

/* Đầu trang */
.dau {display:flex; align-items:center; gap:16px; background:#fff; border:1px solid var(--vien);
  border-bottom:3px solid var(--xanh); border-radius:12px 12px 0 0; padding:14px 18px; margin-bottom:4px;}
.dau img {height:40px; width:auto; flex:none;}
.dau .c {flex:1; min-width:0;}
.dau .t1 {font-size:1.4rem; font-weight:700; color:var(--tim); line-height:1.25;}
.dau .t2 {font-size:.9rem; color:var(--mo);}
.nhan {display:inline-block; padding:4px 12px; border-radius:999px; font-size:.82rem; font-weight:600; white-space:nowrap;}

/* Thẻ nội dung: mọi st.container(border=True) */
[class*="st-key-the_"] {background:#fff; border:1px solid var(--vien) !important; border-radius:12px !important; padding:16px 18px !important;}
.muc {display:flex; align-items:center; gap:10px; font-weight:700; color:var(--tim); font-size:1.02rem; margin:0 0 6px;}
.muc .so {display:inline-flex; width:26px; height:23px; align-items:center; justify-content:center; background:var(--tim);
  color:#fff; font-size:.8rem; transform:skewX(-12deg); border-radius:3px; flex:none;}
.muc .so span {transform:skewX(12deg);}

/* Nút */
.stButton button, .stDownloadButton button, .stLinkButton a {border-radius:10px; font-weight:600;}
button[kind="primary"] {background:var(--tim); border-color:var(--tim);}
button[kind="primary"]:hover {background:#1a0f75; border-color:#1a0f75;}
button[kind="primary"]:disabled {background:#e3e5ef; border-color:#e3e5ef; color:#6b6f80;}

/* Ô tải hồ sơ: thay chữ tiếng Anh mặc định */
[data-testid="stFileUploaderDropzone"] {background:#f7fbfd; border:1.5px dashed #8fcfe1; border-radius:12px;}
[data-testid="stFileUploaderDropzoneInstructions"] * {display:none;}
[data-testid="stFileUploaderDropzone"]:has([data-testid="stFileUploaderDropzoneInstructions"]) button {font-size:0 !important;}
[data-testid="stFileUploaderDropzone"]:has([data-testid="stFileUploaderDropzoneInstructions"]) button * {display:none !important;}
[data-testid="stFileUploaderDropzone"]:has([data-testid="stFileUploaderDropzoneInstructions"]) button::after {content:"Chọn tệp"; font-size:.95rem; font-weight:600; color:var(--tim);}
[data-testid="stFileUploaderDropzoneInstructions"]::after {content:"Kéo thả báo cáo vào đây. Nhận Word (.docx, nên dùng) hoặc PDF có lớp chữ, tối đa 300 MB."; color:var(--mo); font-size:.92rem;}
[data-testid="InputInstructions"] {display:none;}

/* Ô số liệu */
.o-so {display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin:2px 0 6px;}
.o-so .o {border:1px solid var(--vien); border-top:4px solid var(--tim); background:#fff; padding:10px 12px; border-radius:10px;}
.o-so .v {font-size:1.8rem; font-weight:700; line-height:1.2; color:var(--tim);}
.o-so .l {font-weight:600; color:var(--muc); font-size:.92rem;} .o-so .s {font-size:.8rem; color:var(--mo);}
.o-so .xanh {border-top-color:var(--xanh);} .o-so .cam {border-top-color:#C45911;} .o-so .cam .v {color:#C45911;}
.o-so .do {border-top-color:#C00000;} .o-so .do .v {color:#C00000;}
.o-so .la {border-top-color:#2E7D32;} .o-so .la .v {color:#2E7D32;}
.bang {max-height:520px; overflow:auto; border:1px solid var(--vien); border-radius:10px;}
.bang table {width:100%; min-width:640px; border-collapse:collapse; margin:0; font-size:.9rem;}
.bang th {position:sticky; top:0; background:#eef1f8; color:var(--tim); text-align:left; padding:8px 10px; border:0;}
.bang td {padding:7px 10px; border:0; border-top:1px solid var(--vien); vertical-align:top; color:var(--muc);}
.ket-luan {padding:10px 14px; border-radius:10px; margin:6px 0 10px; color:var(--muc);}
[data-baseweb="tab-list"] button p {font-weight:600;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color:var(--mo) !important; opacity:1 !important;}
.chan {color:var(--mo); font-size:.8rem; line-height:1.5;}
@media (max-width:760px) {
  .block-container {padding:3.2rem .8rem 2rem !important;}
  .dau {flex-wrap:wrap; padding:12px;} .dau img {height:30px;} .dau .t1 {font-size:1.12rem;} .dau .c {flex:1 1 60%;}
  .o-so {grid-template-columns:repeat(2,1fr);}
}
</style>
"""
MAU = {"do": ("#C00000", "#FDE4E1"), "cam": ("#8a3d0a", "#FFF1DE"), "la": ("#1f5a24", "#E4F3E6"), "xanh": ("#00566c", "#E1F4FA"), "xam": ("#3B4656", "#ECEFF4")}


def _cau_hinh():
    """Áp màu và giới hạn tệp ngay trong app: tệp ẩn .streamlit/config.toml hay bị sót khi đẩy lên GitHub."""
    try:
        from streamlit import config
        for k, v in {"theme.base": "light", "theme.primaryColor": "#0C0150", "theme.backgroundColor": "#ffffff",
                     "theme.secondaryBackgroundColor": "#eef1f8", "theme.textColor": "#2b2b33",
                     "server.maxUploadSize": 300, "client.toolbarMode": "minimal"}.items():
            if config.get_option(k) != v:
                config.set_option(k, v)
    except Exception:  # noqa: BLE001 – Streamlit đổi cách cấu hình thì chỉ mất màu, app vẫn chạy
        pass


def mo_app():
    """Gọi đầu tiên: cấu hình trang, trang đăng nhập, rồi mới nạp kiểu dáng của app."""
    from PIL import Image
    _cau_hinh()
    DN.setup(TEN, Image.open(ICON))
    DN.gate(TEN, MO_TA, logo=LOGO)
    st.markdown(CSS, unsafe_allow_html=True)


def rong(ham, *a, **k):
    """Nút, bảng rộng hết khung – chạy được cả Streamlit cũ lẫn mới."""
    try:
        return ham(*a, width="stretch", **k)
    except TypeError:
        return ham(*a, use_container_width=True, **k)


def nhan(chu, mau="xam"):
    fg, bg = MAU[mau]
    return f'<span class="nhan" style="color:{fg}; background:{bg}">{html.escape(chu)}</span>'


def dau_trang(che_do_html):
    with open(LOGO, "rb") as f:
        anh = base64.b64encode(f.read()).decode()
    st.markdown(f'<div class="dau"><img src="data:image/png;base64,{anh}" alt="TEXO"/><div class="c"><div class="t1">{TEN}</div>'
                f'<div class="t2">{MO_TA}</div></div>{che_do_html}</div>', unsafe_allow_html=True)


def the(khoa):
    return st.container(border=True, key="the_" + khoa)


def muc(so, chu):
    st.markdown(f'<div class="muc"><span class="so"><span>{so}</span></span>{html.escape(chu)}</div>', unsafe_allow_html=True)


def o_so_lieu(ds):
    """ds: [(giá trị, tên, chú thích, lớp màu)]"""
    st.markdown('<div class="o-so">' + "".join(
        f'<div class="o {m}"><div class="v">{v}</div><div class="l">{l}</div><div class="s">{s}</div></div>' for v, l, s, m in ds)
        + "</div>", unsafe_allow_html=True)


def bang(cot, hang):
    """Bảng chữ dài: tự xuống dòng, không cắt chữ. cot: [(tên, độ rộng %)]"""
    st.markdown('<div class="bang"><table><tr>' + "".join(f'<th style="width:{r}%">{html.escape(c)}</th>' for c, r in cot) + "</tr>"
                + "".join("<tr>" + "".join(f"<td>{html.escape(str(o))}</td>" for o in h) + "</tr>" for h in hang) + "</table></div>", unsafe_allow_html=True)


def ket_luan(chu_html, mau):
    fg, bg = MAU[mau]
    st.markdown(f'<div class="ket-luan" style="background:{bg}">{chu_html}</div>', unsafe_allow_html=True)


def nut_dang_xuat():
    if rong(st.button, "Đăng xuất"):
        st.session_state.clear()
        st.rerun()
