# -*- coding: utf-8 -*-
"""Trang đăng nhập dùng chung cho app Streamlit: thẻ trắng giữa nền sáng, logo, tên app,
dòng mô tả, ô mật khẩu, nút xanh đậm, dòng người xây dựng (cùng hình thức app web
"Lập Biên bản Hiện trường").
Người xây dựng: Hoàng Đức Vũ – Phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư.

Dùng:
    import dang_nhap_streamlit as DN
    DN.setup("Tên app tiếng Việt", "📝")            # gọi đầu tiên (set_page_config)
    DN.gate("Tên app tiếng Việt", "Một dòng mô tả", logo="assets/logo.png")
    ... phần còn lại của app (chỉ chạy khi đã đăng nhập) ...

Mật khẩu đọc theo thứ tự: st.secrets["APP_PASSWORD"] → biến môi trường APP_PASSWORD → MAT_KHAU_MAC_DINH.
"""
import base64
import hmac
import os

import streamlit as st

MAT_KHAU_MAC_DINH = "texo2026"
NGUOI_XAY_DUNG = "Người xây dựng: Hoàng Đức Vũ – Phòng Kỹ thuật"
MAU_CHINH = "#0C0150"      # nút, tên app
MAU_NHAN = "#01A0C7"       # viền ô khi chọn

LOGIN_CSS = f"""
<style>
.stApp {{background: linear-gradient(160deg, #fff 0%, #eef1fa 60%, #e1f4fa 100%);}}
.block-container {{padding:9vh 1rem 2rem !important; max-width: 430px !important;}}
header[data-testid="stHeader"] {{background: transparent;}}
[data-testid="InputInstructions"] {{display:none;}}
[data-testid="stForm"] [data-testid="stTextInputRootElement"], [data-testid="stForm"] [data-testid="stTextInputRootElement"] * {{background:#fff !important;}}
[data-testid="stForm"] [data-baseweb="input"] button, [data-testid="stForm"] [data-baseweb="input"] > div {{background:#fff !important;}}
[data-testid="stForm"] {{background:#fff; border:1px solid #dfe2ec !important; border-radius:16px; padding:26px 22px 18px;
  box-shadow:0 10px 30px rgba(12,1,80,.08);}}
.lg-logo {{display:block; height:46px; margin:0 auto 14px;}}
.lg-t {{text-align:center; color:{MAU_CHINH}; font-size:21px; font-weight:700; line-height:1.3; margin:0 0 4px;}}
.lg-s {{text-align:center; color:#6b6f80; font-size:13.5px; margin-bottom:18px;}}
.lg-by {{text-align:center; color:#6b6f80; font-size:12px; margin:6px 0 16px;}}
[data-testid="stForm"] label p {{font-size:13px !important; font-weight:600; color:#6b6f80;}}
[data-testid="stForm"] input {{font-size:16px;}}
[data-testid="stForm"] [data-baseweb="input"], [data-testid="stForm"] [data-baseweb="base-input"], [data-testid="stForm"] input {{border-radius:9px; border-color:#cdd2e0; background:#fff !important;}}
[data-testid="stForm"] [data-baseweb="input"]:focus-within {{border-color:{MAU_NHAN}; box-shadow:0 0 0 3px rgba(1,160,199,.15);}}
[data-testid="stForm"] button[kind="primaryFormSubmit"], [data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"] {{
  background:{MAU_CHINH}; border:0; border-radius:10px; padding:11px 14px; font-weight:700; font-size:15px;}}
[data-testid="stForm"] button[kind="primaryFormSubmit"]:hover, [data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"]:hover {{background:#1a0f75;}}
</style>
"""


def _mat_khau():
    try:
        return st.secrets.get("APP_PASSWORD", None) or os.environ.get("APP_PASSWORD", MAT_KHAU_MAC_DINH)
    except Exception:
        return os.environ.get("APP_PASSWORD", MAT_KHAU_MAC_DINH)


def setup(title, icon="📘"):
    """Gọi đầu tiên. Chưa đăng nhập thì thu gọn thanh bên."""
    st.set_page_config(page_title=title, page_icon=icon, layout="wide",
                       initial_sidebar_state="auto" if st.session_state.get("_ok") else "collapsed")


def gate(title, sub="", logo=None):
    """Hiện trang đăng nhập và dừng app cho tới khi nhập đúng mật khẩu."""
    if st.session_state.get("_ok"):
        return True
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)
    img = ""
    if logo and os.path.exists(logo):
        img = f'<img class="lg-logo" src="data:image/png;base64,{base64.b64encode(open(logo, "rb").read()).decode()}" alt="logo"/>'
    with st.form("login"):
        st.markdown(f'{img}<div class="lg-t">{title}</div><div class="lg-s">{sub}</div>', unsafe_allow_html=True)
        pw = st.text_input("Mật khẩu", type="password", placeholder="Nhập mật khẩu")
        try:
            ok = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
        except TypeError:   # Streamlit cũ chưa có width=
            ok = st.form_submit_button("Đăng nhập", type="primary", use_container_width=True)
        if ok:
            if hmac.compare_digest(pw, _mat_khau()):
                st.session_state["_ok"] = True
                st.rerun()
            else:
                st.error("Mật khẩu chưa đúng.")
        st.markdown(f'<div class="lg-by">{NGUOI_XAY_DUNG}</div>', unsafe_allow_html=True)
    st.stop()
