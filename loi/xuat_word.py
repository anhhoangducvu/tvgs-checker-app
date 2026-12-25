# -*- coding: utf-8 -*-
"""Lưu file Word sạch: mở ra không hỏi "update the fields", không báo thiếu bộ soát chính tả.
Người xây dựng: Hoàng Đức Vũ – Trưởng phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư.

    from xuat_word import luu_word
    luu_word(doc, "bao_cao.docx")                 # thay cho doc.save(...); nhận cả BytesIO
    luu_word(doc, "de_cuong.docx", muc_luc=ds)    # ds = [(tiêu đề, run ghi số trang), ...]

Nguyên nhân gốc:
- Cờ w:updateFields (và w:dirty) làm Word hỏi cập nhật trường mỗi lần mở → không dùng; số trang mục lục tính sẵn khi xuất.
- Khuôn mặc định của python-docx khai báo tiếng Anh, Nhật (ja-JP), Ả Rập (ar-SA) → đổi hết về tiếng Việt, tắt soát chính tả.
"""
import os, re, shutil, subprocess, sys, tempfile
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

NGON_NGU = "vi-VN"
_SAU_LANG = [qn("w:" + x) for x in ("eastAsianLayout", "specVanish", "oMath")]
_SAU_NOPROOF = [qn("w:" + x) for x in (
    "snapToGrid", "vanish", "webHidden", "color", "spacing", "w", "kern", "position", "sz", "szCs", "highlight", "u",
    "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")]


def _dat(rpr, ten, sau):
    """Lấy hoặc chèn phần tử con đúng thứ tự lược đồ Word."""
    e = rpr.find(qn("w:" + ten))
    if e is None:
        e = OxmlElement("w:" + ten)
        moc = next((c for c in rpr if c.tag in sau), None)
        rpr.append(e) if moc is None else moc.addprevious(e)
    return e


def lam_sach(doc):
    """Bỏ cờ cập nhật trường, đưa mọi khai báo ngôn ngữ về tiếng Việt, tắt soát chính tả cho cả tài liệu."""
    st = doc.settings.element
    for e in st.findall(qn("w:updateFields")):
        st.remove(e)
    for e in st.findall(qn("w:themeFontLang")):
        for k in list(e.attrib):
            del e.attrib[k]
        e.set(qn("w:val"), NGON_NGU)
    goc = doc.styles.element
    dd = goc.find(qn("w:docDefaults"))
    if dd is None:
        dd = OxmlElement("w:docDefaults"); goc.insert(0, dd)
    mac = dd.find(qn("w:rPrDefault"))
    if mac is None:
        mac = OxmlElement("w:rPrDefault"); dd.insert(0, mac)
    rpr = mac.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr"); mac.append(rpr)
    _dat(rpr, "noProof", _SAU_NOPROOF)
    _dat(rpr, "lang", _SAU_LANG)
    for part in doc.part.package.iter_parts():
        el = getattr(part, "element", None)
        if el is None:
            if str(part.partname) == "/word/stylesWithEffects.xml":   # bản sao kiểu chữ cho Word 2010
                part._blob = re.sub(rb"<w:lang [^>]*/>", b'<w:lang w:val="vi-VN" w:eastAsia="vi-VN" w:bidi="vi-VN"/>', part.blob)
            continue
        for e in el.iter(qn("w:lang")):
            for k in ("val", "eastAsia", "bidi"):
                e.set(qn("w:" + k), NGON_NGU)
        for e in el.iter(qn("w:fldChar"), qn("w:fldSimple")):
            e.attrib.pop(qn("w:dirty"), None)
    return doc


def _soffice():
    for x in ("soffice", "libreoffice"):
        if shutil.which(x):
            return shutil.which(x)
    for goc in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        p = os.path.join(goc or "", "LibreOffice", "program", "soffice.exe")
        if goc and os.path.exists(p):
            return p


def _gon(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _trang_libreoffice(path, tieu_de):
    """Số trang từng tiêu đề, đọc từ dấu trang của bản PDF. Không đủ thì trả None."""
    so = _soffice()
    if not so:
        return None
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    with tempfile.TemporaryDirectory() as tam:
        subprocess.run([so, "-env:UserInstallation=file:///" + os.path.join(tam, "lo").replace("\\", "/").lstrip("/"),
                        "--headless", "--convert-to", "pdf", "--outdir", tam, path],
                       check=True, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(os.path.join(tam, os.path.splitext(os.path.basename(path))[0] + ".pdf"), "rb") as fh:
            r = PdfReader(fh)
            dau = []

            def di(ds):
                for x in ds:
                    di(x) if isinstance(x, list) else dau.append((_gon(x.title), r.get_destination_page_number(x) + 1))
            di(r.outline)
    kq, i = [], 0
    for t in tieu_de:
        while i < len(dau) and dau[i][0] != _gon(t):
            i += 1
        if i == len(dau):
            return None
        kq.append(dau[i][1]); i += 1
    return kq


def _muc_luc_word(path):
    """Máy Windows có Word: nhờ Word tính mục lục trên bản tạm, xong mới thay file."""
    if sys.platform != "win32" or not shutil.which("powershell"):
        return False
    with tempfile.TemporaryDirectory() as tam:
        f = os.path.join(tam, "ml.docx"); shutil.copy(path, f)
        lenh = ("$ErrorActionPreference='Stop';$w=New-Object -ComObject Word.Application;"
                "try{$w.Visible=$false;$w.DisplayAlerts=0;$d=$w.Documents.Open($env:FILE_ML);"
                "foreach($t in $d.TablesOfContents){$t.Update()};$d.Save();$d.Close()}finally{$w.Quit()}")
        subprocess.run(["powershell", "-NoProfile", "-Command", lenh], check=True, timeout=180,
                       env=dict(os.environ, FILE_ML=f), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        shutil.copy(f, path)
    return True


def luu_word(doc, dich, muc_luc=None):
    """Lưu file sạch. Trả True nếu mục lục đã có số trang (hoặc tài liệu không có mục lục)."""
    lam_sach(doc)
    if not muc_luc:
        doc.save(dich)
        return True
    with tempfile.TemporaryDirectory() as tam:
        f = os.path.join(tam, "tai_lieu.docx")
        for _, r in muc_luc:
            r.text = "000"                          # giữ chỗ để số trang không làm đổi dòng
        doc.save(f)
        so = None
        try:
            so = _trang_libreoffice(f, [t for t, _ in muc_luc])
        except Exception:
            pass
        for k, (_, r) in enumerate(muc_luc):
            r.text = str(so[k]) if so else ""
        doc.save(f)
        xong = bool(so)
        if not so:
            try:
                xong = _muc_luc_word(f)
            except Exception:
                xong = False
        with open(f, "rb") as fh:
            data = fh.read()
    if hasattr(dich, "write"):
        dich.write(data)
    else:
        with open(dich, "wb") as fh:
            fh.write(data)
    if not xong:
        print("Mục lục chưa có số trang (máy không có LibreOffice/Word): trong Word bấm vào mục lục, nhấn F9.", file=sys.stderr)
    return xong
