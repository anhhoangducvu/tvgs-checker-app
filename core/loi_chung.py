# -*- coding: utf-8 -*-
"""Cầu nối tới thư mục loi/: bản chép nguyên văn bộ quy tắc gốc. Muốn sửa luật thì sửa ở gốc rồi dựng lại, không sửa trong loi/."""
import os
import sys

_LOI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "loi")
if _LOI not in sys.path:
    sys.path.insert(0, _LOI)

import check_criteria          # noqa: E402,F401
import content_rules           # noqa: E402,F401
import extract_sections        # noqa: E402,F401
import generate_review_docx    # noqa: E402,F401
import soat_phap_ly            # noqa: E402,F401

BO_LUAT = {
    "Đầy đủ (R1–R15)": set(),
    "Bản 2.2 (R1–R14)": set(content_rules.RULES_23),
    "Bản 2.1 (R1–R8)": set(content_rules.RULES_22) | set(content_rules.RULES_23),
    "Bản 2.0 (không luật nội dung)": set(content_rules.RULE_NAMES),
}
