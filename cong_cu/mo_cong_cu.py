# -*- coding: utf-8 -*-
"""Mở công cụ trên máy: tìm cổng trống, chạy Streamlit chỉ cho máy này, mở trình duyệt. Đang mở sẵn thì chỉ mở trình duyệt."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEP_CONG = os.path.join(tempfile.gettempdir(), "texo_kiem_tra_bao_cao_tvgs_cong.txt")
CONG = range(8641, 8670)        # dải riêng, tránh 8501 của các app Streamlit khác


def song(cong):
    try:
        mo = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return mo.open(f"http://127.0.0.1:{cong}/_stcore/health", timeout=2).read().strip() == b"ok"
    except OSError:
        return False


def trong(cong):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", cong))
            return True
        except OSError:
            return False


def bao_loi(chu):
    print(chu)
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, chu, "Kiểm tra báo cáo TVGS", 0x10)
    return 1


def main():
    try:
        cu = int(open(TEP_CONG).read())
        if song(cu):
            webbrowser.open(f"http://127.0.0.1:{cu}")
            return 0
    except (OSError, ValueError):
        pass
    cong = next((c for c in CONG if trong(c)), None)
    if cong is None:
        return bao_loi("Không còn cổng trống. Khởi động lại máy rồi mở lại công cụ.")
    print("KIỂM TRA BÁO CÁO TVGS đang chạy.\nGiữ cửa sổ này khi làm việc; đóng cửa sổ là tắt công cụ.\n", flush=True)
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "streamlit", "run", os.path.join(GOC, "app.py"),
                          "--server.address", "127.0.0.1", "--server.port", str(cong), "--server.headless", "true",
                          "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false"],
                         cwd=GOC, env={**os.environ, "TEXO_CHAY_TAI_MAY": "1"})
    for _ in range(180):
        if p.poll() is not None:
            return bao_loi("Công cụ không khởi động được. Chạy lại 1_CAI_DAT.bat, nếu vẫn lỗi thì báo người phụ trách.")
        if song(cong):
            break
        time.sleep(0.5)
    else:
        p.terminate()
        return bao_loi("Công cụ khởi động quá lâu. Đóng cửa sổ này rồi mở lại.")
    with open(TEP_CONG, "w") as f:
        f.write(str(cong))
    dia_chi = f"http://127.0.0.1:{cong}"
    print("Địa chỉ:", dia_chi, flush=True)
    if os.environ.get("TEXO_KHONG_MO_TRINH_DUYET") != "1":
        webbrowser.open(dia_chi)
    try:
        return p.wait()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
