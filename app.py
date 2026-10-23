# -*- coding: utf-8 -*-
"""
tvgs-checker-app — Kiểm tra báo cáo TVGS (Phụ lục IV) trên web.
Phòng Kỹ thuật — Công ty Cổ phần TEXO Tư vấn và Đầu tư.

Hỗ trợ CẢ HAI nghị định (dùng song song trong giai đoạn chuyển tiếp):
  - NĐ 06/2021: định kỳ 8 mục (IVa) / hoàn thành 12 mục (IVb)
  - NĐ 207/2026 (hiệu lực 01/7/2026): định kỳ 9 mục / hoàn thành 13 mục

HYBRID: lớp quy tắc (rule-based) luôn chạy, miễn phí, cục bộ.
AI là LỰA CHỌN bổ sung — người dùng tự nhập API key (Claude/Gemini/OpenAI/tương thích).

Chạy local:  streamlit run app.py
Deploy:      Streamlit Community Cloud (xem README.md)
"""

import os
import json
import tempfile
import datetime

import streamlit as st

from core import extract_sections as ex
from core import analyzer
from core import llm
from core import ai_reviewer
from core.generate_review_docx import generate as gen_docx
from core.render_html import build_html
from core import ui

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CRIT_DIR = os.path.join(APP_DIR, 'criteria')

# Tên cố định (đặt làm hằng số — không cần UI): người đánh giá để TRỐNG khi chưa rõ
TRUONG_PHONG_TEN = 'Hoàng Đức Vũ'
NGUOI_DANH_GIA_TEN = ''

# Chọn bộ tiêu chí theo (loại báo cáo, nghị định)
CRIT_MAP = {
    ('dinh_ky', 'nd06'): 'dinh_ky_8muc.json',
    ('dinh_ky', 'nd207'): 'dinh_ky_9muc.json',
    ('hoan_thanh', 'nd06'): 'hoan_thanh_12muc.json',
    ('hoan_thanh', 'nd207'): 'hoan_thanh_13muc.json',
}

# ---------------- LƯU / XÓA API KEY TẠI MÁY (tùy chọn) ----------------
KEYS_FILE = os.path.join(APP_DIR, '.api_keys.json')


def load_saved_keys():
    try:
        with open(KEYS_FILE, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_key(provider, api_key, base_url):
    d = load_saved_keys()
    d[provider] = {'api_key': api_key or '', 'base_url': base_url or ''}
    with open(KEYS_FILE, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def delete_key(provider):
    d = load_saved_keys()
    d.pop(provider, None)
    with open(KEYS_FILE, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


APP_VERSION = '2.1'
TITLE = 'Kiểm tra báo cáo Tư vấn giám sát'
ui.setup('TEXO · ' + TITLE, '📋')
ui.gate('Kiểm tra báo cáo TVGS')

# ---------------- SIDEBAR: CHẾ ĐỘ AI + BẢO MẬT + HƯỚNG DẪN ----------------
with st.sidebar:
    st.markdown('### 🤖 Trợ lý AI (tùy chọn)')
    prov_keys = list(llm.PROVIDERS.keys())
    pv = st.selectbox('Nhà cung cấp', ['(Không dùng AI)'] + prov_keys,
                      format_func=lambda k: llm.PROVIDERS[k]['label'] if k in llm.PROVIDERS else k)
    use_ai = pv != '(Không dùng AI)'
    provider = model = base_url = api_key = None
    ai_ready = False
    if not use_ai:
        st.caption('Đang chạy bằng bộ quy tắc TEXO – miễn phí, dữ liệu không rời máy.')
    else:
        provider = pv
        saved = load_saved_keys()
        sk = saved.get(provider, {})
        api_key = st.text_input('API key', value=sk.get('api_key', ''), type='password')
        if llm.PROVIDERS[provider]['needs_base_url']:
            base_url = st.text_input('Base URL', value=sk.get('base_url', ''),
                                     placeholder='https://openrouter.ai/api/v1')
        mkey = f'models_{provider}'
        if st.button('Lấy danh sách model', disabled=not api_key):
            with st.spinner('Đang lấy danh sách model…'):
                ok, res = llm.list_models(provider, api_key, base_url)
            if ok:
                st.session_state[mkey] = res
            else:
                st.error(res)
        models = st.session_state.get(mkey, [])
        if models:
            model = st.selectbox('Model', models)
            if st.button('Kiểm tra kết nối'):
                with st.spinner('Đang gọi thử…'):
                    ok, msg = llm.test_connection(provider, model, api_key, base_url)
                (st.success if ok else st.error)(('Kết nối được: ' if ok else '') + msg)
        st.caption(llm.PROVIDERS[provider]['note'])

        luu = st.checkbox('Lưu key trên máy này', value=provider in saved)
        if luu and api_key:
            if sk.get('api_key') != api_key or sk.get('base_url', '') != (base_url or ''):
                save_key(provider, api_key, base_url)
        elif not luu and provider in saved:
            delete_key(provider)
        st.caption('⚠️ Bật AI thì **toàn văn báo cáo** được gửi tới nhà cung cấp đã chọn – báo cáo mật dùng '
                   'chế độ không AI. Chỉ lưu key trên máy cá nhân, không lưu trên Streamlit Cloud; lộ key do '
                   'cách dùng thuộc trách nhiệm người dùng.')
        ai_ready = bool(api_key and model and
                        (base_url or not llm.PROVIDERS[provider]['needs_base_url']))
        if not ai_ready:
            st.info('Nhập key và chọn model để bật AI.')

        with st.expander('📖 Lấy API key ở đâu, lỗi thường gặp'):
            st.markdown(
                '- Claude: console.anthropic.com → API keys\n'
                '- Gemini: aistudio.google.com → Get API key (có bậc miễn phí)\n'
                '- OpenAI: platform.openai.com → API keys\n'
                '- OpenRouter: openrouter.ai → Keys (loại "Tương thích OpenAI", '
                'Base URL `https://openrouter.ai/api/v1`)\n\n'
                '**Lỗi thường gặp:** `401/403` key sai hoặc quên Base URL; `404` model đã bị gỡ → '
                'lấy lại danh sách model; `429` hết hạn mức → đổi model nhẹ hơn hoặc chờ; '
                'kết quả AI bị cụt → chọn model mạnh hơn.')

    st.divider()
    if ai_ready:
        ui.badge(f'AI sẵn sàng – {model}', 'green')
    elif use_ai:
        ui.badge('Chưa đủ cấu hình AI → chạy bằng quy tắc', 'orange')
    else:
        ui.badge('Chế độ quy tắc (không AI)', 'grey')
    st.caption('')
    ui.logout_button()
    st.caption('⚖️ Rà soát văn bản pháp luật, tiêu chuẩn viện dẫn bằng TEXO Legal Reviewer trước khi trình ký.')
    st.caption(f'Kiểm tra báo cáo TVGS v{APP_VERSION} · Xây dựng: Hoàng Đức Vũ')

# ---------------- HEADER ----------------
ui.header(TITLE, 'Phòng Kỹ thuật · Phụ lục IV – NĐ 06/2021 (định kỳ 8 / hoàn thành 12 mục) và '
                 'NĐ 207/2026 (định kỳ 9 / hoàn thành 13 mục)')

with st.expander('📘 Hướng dẫn sử dụng'):
    st.markdown(
        '1. Chọn **loại báo cáo** và **nghị định** (để *Tự nhận diện* nếu không chắc).\n'
        '2. **Tải báo cáo TVGS** (.docx khuyến nghị, hoặc .pdf có lớp chữ) – app chấm ngay bằng bộ quy tắc.\n'
        '3. **(Tuỳ chọn) Trợ lý AI** ở thanh bên: chọn nhà cung cấp → dán key → *Lấy danh sách model* → '
        '*Kiểm tra kết nối*, rồi bấm **Phân tích sâu bằng AI**.\n'
        '4. Hiệu chỉnh thông tin, xếp loại, nhận xét từng mục → **tải phiếu đánh giá** Word hoặc HTML.\n\n'
        'Phiếu chỉ hỗ trợ đánh giá – người kiểm tra đọc lại báo cáo và chịu trách nhiệm ý kiến cuối cùng.')

st.markdown('##### 📥 Tải báo cáo cần kiểm tra')
cs1, cs2 = st.columns(2)
type_choice = cs1.radio('Loại báo cáo', ['Tự nhận diện', 'HOÀN THÀNH', 'ĐỊNH KỲ'],
                        horizontal=True)
nd_choice = cs2.radio('Nghị định áp dụng',
                      ['Tự nhận diện', 'NĐ 207/2026 (mới)', 'NĐ 06/2021 (cũ)'],
                      horizontal=True,
                      help='Cả 2 mẫu được dùng song song trong giai đoạn chuyển tiếp. '
                           'Để "Tự nhận diện" nếu không chắc.')
up = st.file_uploader('Chọn hoặc kéo thả báo cáo TVGS (.docx – khuyến nghị, hoặc .pdf)',
                      type=['docx', 'pdf'])
if not up:
    st.info('Tải file báo cáo ở trên để bắt đầu kiểm tra.')
    st.stop()

# ---------------- TRÍCH XUẤT + QUY TẮC (luôn chạy) ----------------
suffix = '.pdf' if up.name.lower().endswith('.pdf') else '.docx'
with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tf:
    tf.write(up.getvalue())
    tmp_path = tf.name

try:
    items = ex.walk_pdf(tmp_path) if suffix == '.pdf' else ex.walk_docx(tmp_path)
except Exception as err:
    st.error(f'Không đọc được file: {err}')
    st.stop()

forced = ('hoan_thanh' if 'HOÀN THÀNH' in type_choice
          else 'dinh_ky' if 'ĐỊNH KỲ' in type_choice else None)
forced_decree = ('nd207' if '207' in nd_choice
                 else 'nd06' if '06/2021' in nd_choice else None)

rtype, conf, signals = ex.detect_type(items, forced)
if rtype == 'unknown':
    rtype = 'hoan_thanh'
    signals.append('Không chắc chắn — mặc định HOÀN THÀNH, chọn thủ công nếu sai.')

decree, dconf, dsignals = ex.detect_decree(items, rtype, forced_decree)

sections, meta = ex.parse(items, rtype, decree)
extracted = {'_meta': {'source_file': up.name, 'loai_bao_cao': rtype, 'nghi_dinh': decree,
                       'do_tin_cay': conf, 'do_tin_cay_nghi_dinh': dconf,
                       'dau_hieu_nhan_dien': signals, 'dau_hieu_nghi_dinh': dsignals, **meta},
             **sections}
crit_file = CRIT_MAP[(rtype, decree)]
with open(os.path.join(CRIT_DIR, crit_file), encoding='utf-8') as f:
    criteria = json.load(f)

base_review = analyzer.analyze(extracted, criteria,
                               nguoi_danh_gia_ten=NGUOI_DANH_GIA_TEN,
                               truong_phong_ten=TRUONG_PHONG_TEN)
base_review.update({k: v for k, v in analyzer.guess_project_info(extracted).items() if v})

# ---------------- LỚP AI (tùy chọn) ----------------
file_sig = f'{up.name}_{up.size}_{rtype}_{decree}'
if st.session_state.get('ai_sig') != file_sig:
    st.session_state.pop('ai_review', None)   # file mới -> bỏ kết quả AI cũ
    st.session_state['ai_sig'] = file_sig

if use_ai and ai_ready:
    cA, cB = st.columns([1.2, 3])
    if cA.button('🧠 Phân tích sâu bằng AI', type='primary', use_container_width=True):
        with st.spinner('AI đang đọc và đánh giá từng mục (20–90 giây)...'):
            merged, err, truncated = ai_reviewer.ai_review(
                provider, model, api_key, base_url, extracted, criteria, base_review)
        if err:
            st.error(f'Gọi AI thất bại: {err} — app tiếp tục dùng kết quả quy tắc.')
        else:
            st.session_state['ai_review'] = merged
            if truncated:
                st.warning('Phản hồi AI có thể bị cắt cụt (đã tự vá JSON) — '
                           'nếu thiếu mục, thử model mạnh hơn.')
    if st.session_state.get('ai_review') is not None:
        cB.success('Đang hiển thị kết quả **AI + quy tắc**. '
                   'Bấm lại nút để phân tích lại nếu cần.')

ai_result = st.session_state.get('ai_review')
using_ai_result = use_ai and ai_ready and ai_result is not None
review = json.loads(json.dumps(ai_result if using_ai_result else base_review))
mode_tag = 'ai' if using_ai_result else 'rule'

# ---------------- THÔNG TIN NHẬN DIỆN ----------------
nd_label = 'NĐ 207/2026' if decree == 'nd207' else 'NĐ 06/2021'
so_muc = meta['so_muc_chuan']
loai_label = ('ĐỊNH KỲ' if rtype == 'dinh_ky' else 'HOÀN THÀNH') + f' ({so_muc} mục)'
n_found, n_std = len(meta['sections_found']), meta['so_muc_chuan']
n_miss = len(meta['sections_missing'])
xl = review['ket_qua_chung']['xep_loai']
XL_COLOR = {'ĐẠT': 'green', 'ĐẠT CÓ ĐIỀU KIỆN': 'blue', 'CẦN SỬA': 'orange', 'KHÔNG ĐẠT': 'red'}
k = st.columns(4)
ui.kpi(k[0], 'Định kỳ' if rtype == 'dinh_ky' else 'Hoàn thành', 'Loại báo cáo', f'{so_muc} mục · tin cậy {conf}')
ui.kpi(k[1], nd_label.replace('NĐ ', 'NĐ\u00a0'), 'Nghị định', f'tin cậy {dconf}')
ui.kpi(k[2], f'{n_found}/{n_std}', 'Mục tìm thấy', f'thiếu {n_miss} mục' if n_miss else 'đủ mục',
       'orange' if n_miss else 'green')
ui.kpi(k[3], xl, 'Xếp loại sơ bộ', 'AI + quy tắc' if using_ai_result else 'quy tắc', XL_COLOR.get(xl, 'blue'))
with st.expander('Dấu hiệu nhận diện loại báo cáo & nghị định'):
    st.markdown('**Loại báo cáo:**')
    for s in signals:
        st.write('•', s)
    st.markdown('**Nghị định:**')
    for s in dsignals:
        st.write('•', s)
    if forced_decree:
        st.caption('⚠️ Bạn đang ÉP nghị định thủ công — bỏ ép (chọn "Tự nhận diện") nếu muốn app tự đoán.')

# ---------------- HIỆU CHỈNH TRƯỚC KHI XUẤT ----------------
st.markdown('##### ✏️ Hiệu chỉnh trước khi xuất phiếu')
cc1, cc2 = st.columns(2)
review['du_an'] = cc1.text_input('Dự án / Công trình', review.get('du_an', ''),
                                 key=f'da_{mode_tag}')
review['hang_muc_giai_doan'] = cc2.text_input('Hạng mục / Giai đoạn',
                                              review.get('hang_muc_giai_doan', ''),
                                              key=f'hm_{mode_tag}')
review['chu_dau_tu'] = cc1.text_input('Chủ đầu tư', review.get('chu_dau_tu', ''),
                                      key=f'cdt_{mode_tag}')
review['don_vi_lap'] = cc2.text_input('Đơn vị lập báo cáo', review.get('don_vi_lap', ''),
                                      key=f'dvl_{mode_tag}')
review['so_phieu'] = cc1.text_input('Số phiếu đánh giá', review.get('so_phieu', ''),
                                    key=f'sp_{mode_tag}')
if rtype == 'dinh_ky':
    review['ky_bao_cao'] = cc2.text_input('Kỳ báo cáo', review.get('ky_bao_cao', ''),
                                          key=f'ky_{mode_tag}')

xl_opts = ['ĐẠT', 'ĐẠT CÓ ĐIỀU KIỆN', 'CẦN SỬA', 'KHÔNG ĐẠT']
xl_now = review['ket_qua_chung']['xep_loai']
review['ket_qua_chung']['xep_loai'] = st.selectbox(
    'Xếp loại', xl_opts, index=xl_opts.index(xl_now) if xl_now in xl_opts else 2,
    key=f'xl_{mode_tag}')
review['ket_qua_chung']['tom_tat'] = st.text_area(
    'Tóm tắt kết quả', review['ket_qua_chung']['tom_tat'], height=100, key=f'tt_{mode_tag}')
review['ket_luan'] = st.text_area('Kết luận', review['ket_luan'], height=120,
                                  key=f'kl_{mode_tag}')

with st.expander('Sửa trạng thái / nhận xét từng mục', expanded=False):
    st_opts = ['DAT', 'CAN_SUA', 'LOI', 'THIEU']
    for i, m in enumerate(review['danh_gia_muc']):
        a, b, c = st.columns([1.2, 1, 3])
        a.markdown(f"**{m['muc']}** — {m['ten'][:45]}")
        m['trang_thai'] = b.selectbox('Trạng thái', st_opts,
                                      index=st_opts.index(m['trang_thai'])
                                      if m['trang_thai'] in st_opts else 1,
                                      key=f'st{i}_{mode_tag}', label_visibility='collapsed')
        m['nhan_xet_ngan'] = c.text_input('Nhận xét', m['nhan_xet_ngan'],
                                          key=f'nx{i}_{mode_tag}',
                                          label_visibility='collapsed')

# ---------------- KẾT QUẢ ----------------
html_str = build_html(review)
tab1, tab2, tab3 = st.tabs(['📄 Phiếu đánh giá (HTML)', '🔬 Chi tiết trích xuất', '🧾 JSON'])
with tab1:
    st.components.v1.html(html_str, height=1400, scrolling=True)
with tab2:
    st.write('**Phụ lục trong file:**',
             ', '.join(a['ten'] for a in meta['phu_luc_found']) or 'không có')
    st.write('**Phụ lục được dẫn chiếu trong thân:**',
             ', '.join(meta['phu_luc_referenced_in_body']) or 'không có')
    ck = meta['chu_ky']
    st.write(f"**Chữ ký:** Giám sát trưởng: {'✅' if ck['giam_sat_truong'] else '❌'} · "
             f"Đại diện pháp luật: {'✅' if ck['dai_dien_phap_luat'] else '❌'}")
    for k in ['trang_bia', 'mo_dau', 'can_cu'] + \
             [f"muc_{i}" for i in range(1, meta['so_muc_chuan'] + 1)] + ['ket_luan']:
        if k in sections:
            with st.expander(f"{k} — {len(sections[k])} ký tự, "
                             f"{meta['tables_per_section'].get(k, 0)} bảng"):
                st.text(sections[k][:4000])
with tab3:
    st.json(review)

# ---------------- TẢI VỀ ----------------
st.markdown('##### 📥 Tải phiếu đánh giá')
base = (f"Danh gia bao cao TVGS {'dinh ky' if rtype == 'dinh_ky' else 'hoan thanh'} - "
        f"{(review.get('du_an') or up.name.rsplit('.', 1)[0])[:60]}").strip()
if using_ai_result:
    base += ' (AI)'
d1, d2 = st.columns(2)
with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as tf:
    out_docx = tf.name
gen_docx(review, out_docx)
with open(out_docx, 'rb') as f:
    d1.download_button('📥 Tải phiếu đánh giá (.docx)', f.read(),
                       file_name=base + '.docx',
                       mime='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                       type='primary')
d2.download_button('📥 Tải phiếu đánh giá (.html)', html_str.encode('utf-8'),
                   file_name=base + '.html', mime='text/html')
