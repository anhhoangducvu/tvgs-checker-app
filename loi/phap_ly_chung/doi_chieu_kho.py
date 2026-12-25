# -*- coding: utf-8 -*-
"""ĐỐI CHIẾU ĐỀ CƯƠNG VỚI KHO PHÁP LÝ DÙNG CHUNG – dùng cho app Tạo, app Kiểm tra và hai skill.
Người xây dựng: Hoàng Đức Vũ – Trưởng phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư.

Tình trạng hiệu lực chỉ lấy từ kho (kho_phap_ly.py). phap_ly.json chỉ để chọn căn cứ nào đưa vào đề cương;
so_hieu_luc.json chỉ ghi văn bản nào đang dùng ở hạng mục nào. Khác nhau thì theo kho.

App Tạo:      with ghi_nhan() as kq: <xuất đề cương>;  tom_tat(kq)     → đã đổi gì, giữ nguyên gì (chỉ báo trên màn hình)
App Kiểm tra: ra_soat(văn bản, ngày lập)                              → tình trạng từng văn bản tại ngày lập; không sửa hồ sơ
"""
import contextlib
import datetime as dt
import json
import os
import re
import threading
import time

from docx.oxml.ns import qn

from . import kho_phap_ly as KHO

GIU = 300                       # giữ kho tối đa 5 phút
_KHOA, _BO_NHO, _GIU_NGUYEN, _LUONG = threading.Lock(), {}, {}, threading.local()
_D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


# =====================================================================  ĐỌC KHO
def lay_kho():
    """Kho mới nhất, giữ lại không quá 5 phút. Mất mạng thì dùng bản lưu (kho["moi"] là False)."""
    with _KHOA:
        if not _BO_NHO or time.time() - _BO_NHO["luc"] > GIU:
            _BO_NHO.update(kho=KHO.tai(luu_lai=True), luc=time.time())
        return _BO_NHO["kho"]


def dat_kho(tep):
    """Dùng tệp kho đã tải về (.csv, hoặc .json đọc từ Google Sheets) thay cho kho trực tuyến."""
    KHO.BAN_LUU = tep
    with _KHOA:
        _BO_NHO.update(kho=dict(KHO.tai(truc_tuyen=False), moi=True), luc=float("inf"))       # tệp do người chạy lệnh vừa tải về


def dong_kho(kho=None):
    kho = kho or lay_kho()
    return f"{kho['so_co']} văn bản, tiêu chuẩn. Cập nhật ngày {kho['ngay']}." + ("" if kho["moi"] else " Chưa kết nối được mạng, đang dùng dữ liệu đã lưu.")


# =====================================================================  NHẬN SỐ HIỆU
_BO = r"(?:BXD|BCT|BL[ĐD]TBXH|BYT|BTNMT|BNNPTNT|BKHCN|BCA|BGTVT|BTTTT)"
_LOAI = r"(?:TCVN|TCXDVN|TCXD|QCXDVN|QCVN|(?:\d{2}\s?)?TCN|TCCS)"
_TC = rf"(?<![\w/]){_LOAI}\s*[-–]?\s*(?:ISO\s*|IEC\s*)?\d+(?:[-–.]\d+)*\s*[:/–-]\s*(?:19|20)\d{{2}}(?!\d)(?:\s*[/-]\s*{_BO}(?!\w))?"
_TC2 = rf"(?<![\w/]){_LOAI}\s*\d{{2,5}}\s*[:-]\s*\d{{2}}(?![\d:.\-–])"                     # ghi năm hai chữ số: TCVN 5308-91
_VB = r"(?<![\d/.])\d{1,4}\s*/\s*(?:19|20)\d{2}\s*/\s*(?:QH\d{1,2}|(?:N[ĐÐD]\s*-\s*)?CP|(?:TTLT|TT|Q[ĐÐD]|NQ)\s*[-/]\s*[A-ZĐÐ][A-ZĐÐa-z]*(?:-[A-ZĐÐ][A-ZĐÐa-z]*)*)(?!\w)"
_NGAN = r"(?<!\w)(?:Nghị định|Thông tư|Quyết định|NĐ|TT)\s+(?:số\s+)?\d{1,4}/(?:19|20)\d{2}(?![\d/])"
_KHONG_NAM = r"(?<![\d/.])\d{1,5}/(?:Q[ĐD]|VBHN)-[A-ZĐ]{2,}(?!\w)"
SO_HIEU = re.compile("|".join(f"(?P<{k}>{v})" for k, v in (("tc", _TC), ("tc2", _TC2), ("vb", _VB), ("ngan", _NGAN), ("kn", _KHONG_NAM))))
VIET_TAT = {"NĐ": "Nghị định", "TT": "Thông tư", "QĐ": "Quyết định"}
# Câu dẫn tới điều, mục, bảng cụ thể: bản mới có thể đánh số khác nên không tự đổi
DAN_MUC = re.compile(r"(?<!\w)(?:(?:điều|khoản|điểm|mục|bảng|phụ lục|chương|hình|công thức)\s+(?:số\s+)?(?:\d|[ivxlc]+(?!\w)|[a-zđ](?!\w))|mẫu\s+số\s|phụ lục\s+(?:kèm|ban hành))", re.I)


def _chuan(nhom, t):
    """(ký hiệu để tra, loại văn bản) từ cách ghi trong đề cương."""
    t = re.sub(r"\s+", " ", t.replace("–", "-").replace("Ð", "Đ")).strip()
    if nhom in ("tc", "tc2"):
        t = re.sub(r"\s*([:/-])\s*", r"\1", t)
        t = re.sub(r"^(\d{2}) (?=TCN)", r"\1", t)
        t = re.sub(r"^(\d*[A-Z]+)-?\s*", r"\1 ", t, count=1)
        if nhom == "tc2":
            nam = int(t[-2:])
            if 26 < nam < 54:
                return "", ""
            return t[:-3] + f":{1900 + nam if nam > 50 else 2000 + nam}", ""
        t = re.sub(r"[:/-]((?:19|20)\d{2})(?=[/-]|$)", r":\1", t, count=1) if not re.search(r":(?:19|20)\d{2}", t) else t
        t = re.sub(r"(:\d{4})-", r"\1/", t)
        return (t if t.startswith("QC") else t.split("/")[0]), ""
    if nhom == "ngan":
        loai, so = re.match(r"(\D+?)\s+(?:số\s+)?(\d.*)", t).groups()
        return so, VIET_TAT.get(loai, loai)
    t = re.sub(r"\s*([/-])\s*", r"\1", t)
    t = re.sub(r"/((?:19|20)\d{2})/CP$", r"/\1/NĐ-CP", t)
    return re.sub(r"/(TTLT|TT)/", r"/\1-", t), ""


def tim_so_hieu(kho, chu):
    """[(đầu, cuối, ký hiệu, dòng trong kho hoặc None)] theo thứ tự xuất hiện."""
    out = []
    for m in SO_HIEU.finditer(chu):
        ky, loai = _chuan(m.lastgroup, m.group())
        v = KHO.tim(kho, ky, loai) if ky else None
        if not ky or (v is None and m.lastgroup in ("tc2", "kn")):       # số phần, số quyết định riêng của dự án
            continue
        a = m.start()
        if m.lastgroup == "ngan":
            a += re.match(r"\D+", m.group()).end()
            ky = f"{loai} {ky}"
        out.append((a, m.end(), v["Ký hiệu"] if v else ky, v))
    return out


# =====================================================================  TÌNH TRẠNG TẠI MỘT NGÀY
def _tim_ngay(mau, chu):
    m = re.search(mau + r"\s*(\d{1,2}/\d{1,2}/\d{4})", chu or "", re.I)
    return KHO.ngay(m.group(1)) if m else None


def ngay_het(kho, v):
    """Ngày văn bản hết hiệu lực (ngày bản thay thế có hiệu lực). None: kho chưa ghi rõ."""
    ghi = v["Thay thế, ghi chú"]
    d = KHO.ngay(v["Ngày hết hiệu lực"]) or _tim_ngay(r"\(hiệu lực(?: từ)?", ghi) or _tim_ngay(r"hủy bỏ theo Quyết định \S+ ngày", ghi)
    if d:
        return d
    ds = [KHO.tim(kho, x) for x in KHO.thay_the(v)]
    ds = [_tim_ngay(r"^(?:Hiệu lực|Áp dụng)(?: từ)?", x["Thay thế, ghi chú"]) for x in ds if x]
    return max(ds) if ds and all(ds) else None


def _nam_thay(v):
    """Năm ban hành sớm nhất của các bản thay thế; 0 khi không rõ."""
    return min([int(m) for m in re.findall(r"(?<=[:/])((?:19|20)\d{2})", ", ".join(KHO.thay_the(v)))] or [0])


def tinh_trang(kho, v, tai):
    """Tình trạng tại ngày `tai`, xét cả ngày hết hiệu lực, ngày bắt đầu áp dụng ghi trong kho."""
    t = KHO.tinh_trang(v, tai)
    if t == KHO.HET:
        d, nam = ngay_het(kho, v), _nam_thay(v)
        return KHO.CON if (d > tai if d else nam and tai.year < nam) else t      # kho chưa ghi ngày: trước năm ban hành bản thay thế thì chắc chắn còn dùng
    if t == KHO.SAP:
        d = _tim_ngay(r"^(?:Hiệu lực|Áp dụng)(?: từ)?", v["Thay thế, ghi chú"])
        return KHO.CON if d and d <= tai else t
    return t


def ban_thay(kho, v, tai):
    """Số hiệu thay thế tại ngày `tai`, dò tiếp khi bản thay thế cũng đã hết hiệu lực. Rỗng: không rõ; từ hai trở lên: đã tách."""
    qua = {KHO.khoa(v["Ký hiệu"])}
    while True:
        ds = KHO.thay_the(v)
        if len(ds) != 1:
            return ds
        if KHO.khoa(ds[0]) in qua:
            return []
        qua.add(KHO.khoa(ds[0]))
        v = KHO.tim(kho, ds[0])
        if v is None or tinh_trang(kho, v, tai) != KHO.HET:
            return ds


# =====================================================================  APP TẠO: ĐỔI SỐ HIỆU
@contextlib.contextmanager
def ghi_nhan():
    """Gom việc đã đổi, đã giữ nguyên trong lúc xuất; mỗi người dùng chạy một luồng riêng nên không lẫn nhau."""
    cu = getattr(_LUONG, "kq", None)
    _LUONG.kq = kq = []
    try:
        yield kq
    finally:
        _LUONG.kq = cu


def _ghi(cu, moi, ly_do=""):
    kq = getattr(_LUONG, "kq", None)
    if kq is not None and (cu, moi, ly_do) not in kq:
        kq.append((cu, moi, ly_do))


def tom_tat(kq):
    """(các dòng đã đổi, các dòng giữ nguyên cần người soạn xem) – chỉ hiện trên màn hình, không in vào đề cương."""
    doi, giu = {}, {}
    for cu, moi, ly_do in kq:
        if moi:
            doi[cu] = moi
        else:
            giu.setdefault(cu, []).append(ly_do)
    return [f"{a} → {b}" for a, b in doi.items()], [f"{a}: {'; '.join(ds)}." for a, ds in giu.items()]


def _danh_muc_goc():
    with open(os.path.join(_D, "phap_ly.json"), encoding="utf-8") as f:
        return json.load(f)


def _giu_nguyen():
    """Văn bản không tự đổi vì câu viện dẫn trong thư viện không đúng nội dung văn bản: {khóa: lý do}."""
    if not _GIU_NGUYEN:
        _GIU_NGUYEN.update({"": ""}, **{KHO.khoa(x["ky_hieu"]): x["ly_do"] for x in _danh_muc_goc().get("khong_tu_doi", [])})
    return _GIU_NGUYEN


def _loai(ky):
    for p, ten in ((r"/QH\d", "Luật"), (r"/NĐ-CP$", "Nghị định"), (r"/TTLT-", "Thông tư liên tịch"), (r"/TT-", "Thông tư"), (r"/QĐ-", "Quyết định"), (r"/NQ", "Nghị quyết")):
        if re.search(p, ky):
            return ten
    return ""


def ten_ngay(kho, ky):
    """(tên, ngày ban hành) của văn bản: lấy ở danh mục phap_ly.json, không có thì lấy ở kho; không có dữ liệu trả chuỗi rỗng."""
    for x in _danh_muc_goc()["hien_hanh"]:
        if KHO.khoa(ky) in KHO.khoa(x["ky_hieu"]):
            ten = re.sub(r"\s+số\s+\d.*$", "", x["ky_hieu"]) if x["ky_hieu"].startswith("Luật") else x["noi_dung"]
            return ten, x.get("ngay", "")
    v = KHO.tim(kho, ky)
    if not v:
        return "", ""
    d = None
    for chu in (v["Tên, nội dung"], v["Thay thế, ghi chú"]):
        d = d or _tim_ngay(r"(?:thông qua|ban hành)(?: ngày)?", chu)
    ten = re.sub(r"\s*\([^)]*\d{4}\)", "", v["Tên, nội dung"].split(";")[0]).strip()
    if re.search(r"\b(kho|nguồn|chưa rõ|cần|nghi|tra)\b", ten, re.I):         # ghi chú lọt vào cột tên: không dùng
        ten = ""
    return ten, f"{d.day:02d}/{d.month:0{2 if d.month < 3 else 1}d}/{d.year}" if d else ""


def _cau(chu, a, b):
    """Câu chứa đoạn [a, b)."""
    dau = max([m.end() for m in re.finditer(r"(?<=[.!?])\s+(?=[A-ZĐÀ-Ỹ])|\n", chu[:a])] or [0])
    m = re.search(r"[.!?]\s+(?=[A-ZĐÀ-Ỹ])|\n", chu[b:])
    return chu[dau:b + m.start() if m else len(chu)]


_NHAC_CU = re.compile(r"(?:thay thế|thay cho|bãi bỏ|hủy bỏ|sửa đổi|bổ sung)(?:\s+(?:cho|bởi|một số điều của|của))*\s+(?:(?:Luật|Nghị định|Thông tư|Quyết định|NĐ|TT|QĐ)\s+(?:số\s+)?)?$", re.I)
_NGAY_SAU = re.compile(r"\s*,?\s*(?:ban hành\s+)?(ngày\s+\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4}|ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4})", re.I)


def _thay(kho, chu, a, b, ky_cu, moi):
    """(đầu, cuối, chữ thay) hoặc lý do phải giữ nguyên. Chỉ động tới loại, tên, số hiệu, ngày của văn bản."""
    loai_cu, loai_moi = _loai(ky_cu), _loai(moi)
    co = [k for _, _, k, _ in tim_so_hieu(kho, chu)]
    if KHO.khoa(moi) in map(KHO.khoa, co):                                   # bản mới đã có trong đoạn
        for m in re.finditer(r"[^;,]+", chu):
            if m.start() <= a and b <= m.end() and re.fullmatch(r"[\s.]*", chu[m.start():a] + chu[b:m.end()]):
                x, y = (m.start() - 1, m.end()) if m.start() else (0, min(m.end() + 1, len(chu)))
                duoi = "." if chu[a:y].rstrip().endswith(".") else ""
                return x, y, duoi                      # danh sách ký hiệu: bỏ mục trùng
        return "bản thay thế đã nêu trong cùng câu, cần xóa văn bản cũ"
    if _NHAC_CU.search(chu[:a]):
        return "câu nói về quan hệ thay thế, sửa đổi giữa các văn bản"
    ten, ngay = ten_ngay(kho, moi)
    x, thay = a, moi
    if loai_moi:
        truoc = chu[:a]
        if loai_moi == loai_cu == "Luật":
            if re.search(r"Luật\s+(?:[^\d;:()\"“”.]{0,120}?\s)?(?:số\s+)?$", truoc):      # lấy chữ "Luật" gần số hiệu nhất, trừ "Luật sửa đổi … của Luật …"
                k = truoc.rfind("Luật")
                sd = re.search(r"Luật sửa đổi[^\d;:()]{0,60}của\s*$", truoc[:k])
                k = sd.start() if sd else k
                co_ten = re.sub(r"\s*số\s*$", "", truoc[k + 4:].strip()).strip() not in ("", "số")
                x = k
                thay = (ten if co_ten and ten.startswith("Luật") else "Luật") + " số " + moi
                if co_ten and not ten.startswith("Luật"):
                    return "chưa có tên văn bản mới trong kho"
        else:
            m = re.search(r"(Luật|Nghị định|Thông tư liên tịch|Thông tư|Quyết định|NĐ|TTLT|TT|QĐ)(\s+(?:số\s+)?)$", truoc, re.I)
            if m and loai_cu != loai_moi:
                if re.match(r"[^.;]{0,40}\bcủa (?:Chính phủ|Thủ tướng|Bộ|Quốc hội|liên)", chu[b:]):
                    return f"bản thay thế là {loai_moi.lower()}, phải viết lại câu"
                g = m.group(1)
                nhan = (loai_moi if g[0].isupper() else loai_moi[0].lower() + loai_moi[1:])
                x, thay = m.start(), nhan + (m.group(2) if "số" in m.group(2) or len(g) < 4 else " số ") + moi
            elif not m and loai_cu == "Luật" and "Luật" in truoc[-80:]:
                return f"bản thay thế là {loai_moi.lower()}, phải viết lại câu"
        n = _NGAY_SAU.match(chu, b)
        if n:
            if ngay and "tháng" in n.group(1):         # giữ kiểu ghi ngày của câu
                ngay = "{} tháng {} năm {}".format(*ngay.split("/"))
            b, thay = n.end(), thay + (f" ngày {ngay}" if ngay else "")
    return x, b, thay


def _tim_viec(kho, chu, tai, sau=""):
    """Lần lượt từng chỗ cần đổi trong một đoạn: (đầu, cuối, chữ thay). Chỗ phải giữ nguyên thì ghi lý do."""
    qua = 0
    while True:
        for a, b, ky, v in tim_so_hieu(kho, chu):
            if a < qua or v is None or tinh_trang(kho, v, tai) != KHO.HET:
                continue
            moi, ly_do = ban_thay(kho, v, tai), ""
            if KHO.khoa(ky) in _giu_nguyen():
                ly_do = _giu_nguyen()[KHO.khoa(ky)]
            elif not moi:
                ly_do = "đã hết hiệu lực, chưa rõ bản thay thế"
            elif len(moi) > 1:
                ly_do = "đã tách thành " + ", ".join(moi) + ", cần chọn đúng văn bản"
            elif DAN_MUC.search(_cau(chu, a, b)) or DAN_MUC.match(sau.strip()):
                ly_do = f"đã thay bằng {moi[0]}, nhưng câu có dẫn điều, mục, bảng nên phải đối chiếu bản mới"
            else:
                m = KHO.tim(kho, moi[0])
                r = _thay(kho, chu, a, b, ky, moi[0]) if not m or tinh_trang(kho, m, tai) != KHO.MOT_PHAN else "bản này cũng đã hết hiệu lực một phần"
                if isinstance(r, str):
                    ly_do = f"đã thay bằng {moi[0]}, {r}"
                else:
                    _ghi(ky, moi[0])
                    yield r
                    chu, qua = chu[:r[0]] + r[2] + chu[r[1]:], r[0] + len(r[2])
                    break
            _ghi(ky, None, ly_do)
            qua = b
        else:
            return


def doi_chuoi(chu, tai=None, sau=""):
    """Đổi số hiệu trong một chuỗi."""
    tai = tai or dt.date.today()
    if SO_HIEU.search(chu):
        for a, b, moi in _tim_viec(lay_kho(), chu, tai, sau):
            chu = chu[:a] + moi + chu[b:]
    return chu


def danh_muc(ds, tai=None):
    """Danh mục căn cứ (mục của phap_ly.json): đổi ký hiệu, tên, ngày sang văn bản thay thế; bỏ mục trùng."""
    kho, tai, ra = lay_kho(), tai or dt.date.today(), []
    co = {KHO.khoa(k) for x in ds for _, _, k, _ in tim_so_hieu(kho, x["ky_hieu"])}
    for x in ds:
        th = tim_so_hieu(kho, x["ky_hieu"])
        v = th[0][3] if len(th) == 1 else None
        if v and tinh_trang(kho, v, tai) == KHO.HET:
            moi, cu = ban_thay(kho, v, tai), v["Ký hiệu"]
            if len(moi) == 1 and KHO.khoa(cu) not in _giu_nguyen():
                moi = moi[0]
                _ghi(cu, moi)
                if KHO.khoa(moi) in co:                # văn bản mới đã có trong danh mục
                    continue
                co.add(KHO.khoa(moi))
                (ten, ngay), loai = ten_ngay(kho, moi), _loai(moi)
                nd = re.split(r";\s*(?:hiệu lực|dùng kèm)", x["noi_dung"])[0]
                x = dict(x, ngay=ngay, noi_dung=nd if loai == "Luật" or not ten else ten,
                         ky_hieu=f"{ten if loai == 'Luật' and ten.startswith('Luật') else loai} số {moi}" if loai else moi)
        ra.append(x)
    return ra


def _chu_trong_doan(p):
    """Các ô chữ thuộc chính đoạn p (không lấy chữ của đoạn nằm trong khung vẽ)."""
    W = qn("w:p")
    out = []
    for t in p.iter(qn("w:t")):
        e = t.getparent()
        while e is not None and e.tag != W:
            e = e.getparent()
        if e is p:
            out.append(t)
    return out


def doi_tai_lieu(doc, tai=None):
    """Đổi số hiệu trong toàn bộ thân tài liệu Word, giữ nguyên định dạng. Gọi trước khi lập mục lục."""
    kho, tai = lay_kho(), tai or dt.date.today()
    for p in list(doc.element.body.iter(qn("w:p"))):
        ts = _chu_trong_doan(p)
        chu = "".join(t.text or "" for t in ts)
        if len(chu) < 6 or not SO_HIEU.search(chu):
            continue
        ke = p.getnext()
        sau = "".join(t.text or "" for t in ke.iter(qn("w:t"))) if ke is not None and ke.tag == qn("w:p") else ""
        for a, b, moi in _tim_viec(kho, chu, tai, re.sub(r"^[-+]\s*", "", sau)):
            vt, xong = 0, False
            for t in ts:
                s = t.text or ""
                x, y = max(a - vt, 0), min(b - vt, len(s))
                if x < y or (not xong and 0 <= a - vt < len(s)):
                    t.text = s[:x] + ("" if xong else moi) + s[y:]
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    xong = True
                vt += len(s)


# =====================================================================  APP KIỂM TRA: CHỈ BÁO
CAO, VUA, TIN, DAT = "high", "mid", "info", "ok"


def ra_soat(chu, lap=None, chi_nam=False, hom_nay=None):
    """Tình trạng mọi văn bản viện dẫn, xét tại ngày lập. lap=None: coi như lập hôm nay. chi_nam: bìa chỉ ghi năm.
    Trả {"ds": [dict(ky_hieu, ten, so_lan, tinh_trang, thay_the, y_kien, cap_nhat, muc_do)], "ngay": ngày cập nhật kho, "moi": đọc trực tuyến hay không}."""
    kho, nay = lay_kho(), hom_nay or dt.date.today()
    dem, dong = {}, {}
    for _, _, ky, v in tim_so_hieu(kho, chu):
        k = KHO.khoa(ky)
        dem[k] = dem.get(k, 0) + 1
        dong.setdefault(k, (ky, v))
    xet, ds = lap or nay, []
    for k, (ky, v) in dong.items():
        t, tn = tinh_trang(kho, v, xet), tinh_trang(kho, v, max(xet, nay))
        ghep = lambda ds: ", ".join(f"{_loai(x)} {x}".strip() for x in ds)
        thay = ghep(ban_thay(kho, v, xet)) if v else ""
        cuoi = ghep(ban_thay(kho, v, max(xet, nay))) if v else ""
        if t == KHO.CON:
            thay = cuoi
        elif thay != cuoi:
            thay += f" (nay là {cuoi})"
        d = KHO.ngay(v["Ngày tra"]) if v else None
        r = dict(ky_hieu=ky, ten=re.sub(r"\s*\([^)]*\d{4}\)", "", v["Tên, nội dung"]) if v else "", so_lan=dem[k], tinh_trang=tn, thay_the=thay, y_kien="", muc_do=DAT,
                 cap_nhat=f"{d:%d/%m/%Y}" if d and tn != KHO.THIEU else "")
        het = ngay_het(kho, v) if v and (thay or tn == KHO.HET or KHO.ngay(v["Ngày hết hiệu lực"])) else None
        tu = f" từ {het:%d/%m/%Y}" if het else ""
        bang = f"Thay bằng {thay}" if thay else "Kho chưa ghi văn bản thay thế, đề nghị kiểm tra thêm"
        if tn == KHO.HET:
            if chi_nam and lap and het and het.year == lap.year:
                r.update(muc_do=VUA, y_kien=f"Hết hiệu lực{tu}. {bang}. Bìa chỉ ghi năm {lap.year}, cần xem tháng lập")
            elif t == KHO.CON:
                r.update(muc_do=TIN, y_kien=f"Đúng tại thời điểm lập. Nay đã hết hiệu lực{tu}" + (f", thay bằng {thay}" if thay else ""))
            elif not het and lap and lap.year == _nam_thay(v):
                r.update(muc_do=VUA, y_kien=f"Hết hiệu lực. {bang}. Kho chưa ghi ngày hết hiệu lực, cần đối chiếu với tháng lập")
            else:
                r.update(muc_do=CAO, y_kien=f"Hết hiệu lực{tu}. {bang}")
            if r["muc_do"] != TIN and KHO.khoa(ky) in _giu_nguyen():
                r["y_kien"] += f". Đề cương mẫu cũ hay dẫn nhầm: {_giu_nguyen()[KHO.khoa(ky)]}"
        elif tn == KHO.CON:
            if het and het > max(xet, nay):
                r.update(muc_do=TIN, y_kien=f"Sẽ hết hiệu lực{tu}" + (f", thay bằng {thay}" if thay else ""))
        elif tn == KHO.THIEU:
            r.update(muc_do=TIN, y_kien="Kho chưa có dữ liệu, đề nghị kiểm tra thêm")
        elif tn == KHO.MOT_PHAN:
            tu = _tim_ngay(r"một phần từ", v["Thay thế, ghi chú"])
            cu = lap and tu and lap < tu
            r.update(muc_do=TIN if cu else VUA, y_kien=("Đúng tại thời điểm lập. " if cu else "Hết hiệu lực một phần, xem nội dung viện dẫn còn áp dụng không. ") + v["Thay thế, ghi chú"].rstrip("."))
        else:                                          # chưa có hiệu lực, chưa xác định
            r.update(muc_do=TIN, y_kien=". ".join(x for x in (v["Thay thế, ghi chú"].rstrip("."), "Đề nghị kiểm tra thêm") if x))
        ds.append(r)
    thu = {CAO: 0, VUA: 1, TIN: 2, DAT: 3}
    ds.sort(key=lambda r: (thu[r["muc_do"]], r["tinh_trang"] == KHO.THIEU))
    return {"ds": ds, "ngay": kho["ngay"], "moi": kho["moi"]}


def goi_ten(r):
    """Tên đầy đủ để ghi vào phiếu: "Nghị định 46/2015/NĐ-CP (…)"."""
    loai = _loai(r["ky_hieu"])
    ten = r["ten"].split(";")[0].strip()
    dau = r["ky_hieu"] if not loai or r["ky_hieu"].startswith(loai) else f"{loai} {r['ky_hieu']}"
    return f"{ten} {r['ky_hieu']}" if loai == "Luật" and ten.startswith("Luật") else dau + (f" ({ten})" if ten else "")
