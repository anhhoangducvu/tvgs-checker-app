# -*- coding: utf-8 -*-
"""Cài thư viện còn thiếu vào Python dùng chung của máy. Đủ rồi thì không cài gì thêm, không đụng thư viện của công cụ khác."""
import base64
import os
import subprocess
import sys

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def kiem_tra(im_lang=False):
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(GOC, "cong_cu", "kiem_tra.py")], cwd=GOC, capture_output=im_lang)
    return r.returncode == 0


def loi_tat():
    q = lambda s: "'" + s.replace("'", "''") + "'"
    lenh = ("$w=New-Object -ComObject WScript.Shell;"
            "$l=$w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Kiểm tra báo cáo TVGS.lnk'));"
            f"$l.TargetPath={q(os.path.join(GOC, '2_MO_CONG_CU.bat'))};$l.WorkingDirectory={q(GOC)};"
            f"$l.IconLocation={q(os.path.join(GOC, 'assets', 'bieu_tuong.ico'))};$l.WindowStyle=7;$l.Save()")
    r = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", base64.b64encode(lenh.encode("utf-16-le")).decode()])
    print("Đã tạo biểu tượng." if r.returncode == 0 else "Không tạo được biểu tượng, vẫn mở bình thường bằng 2_MO_CONG_CU.bat.")


def main():
    print(f"Python {sys.version.split()[0]}: {sys.executable}", flush=True)
    if kiem_tra(im_lang=True):
        print("Máy đã có đủ thư viện, không cần cài thêm.")
    else:
        print("Đang cài thư viện còn thiếu, chờ vài phút...", flush=True)
        r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
                            "--progress-bar", "off", "-r", os.path.join(GOC, "requirements.txt")], cwd=GOC)
        if r.returncode:
            print("\nKhông cài được thư viện. Kiểm tra mạng rồi chạy lại tệp này.")
            return 1
    if not kiem_tra():
        return 1
    if os.name == "nt" and input("\nTạo biểu tượng mở nhanh trên màn hình chính? (C = có, Enter = không): ").strip().lower() in ("c", "co", "có"):
        loi_tat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
