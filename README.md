# Kiểm tra báo cáo tư vấn giám sát

Công cụ của Phòng Kỹ thuật, Công ty CP TEXO Tư vấn và Đầu tư. Người xây dựng: Hoàng Đức Vũ.

Chấm báo cáo TVGS theo Phụ lục IV: định kỳ 8 mục, hoàn thành 12 mục (NĐ 06/2021, báo cáo ghi ngày trước 01/7/2026); định kỳ 9 mục, hoàn thành 13 mục (NĐ 207/2026, từ 01/7/2026).

## Dùng trên máy Windows

1. Lần đầu: bấm đúp `1_CAI_DAT.bat`. Thư viện cài vào Python dùng chung của máy, đủ rồi thì không cài thêm.
2. Mỗi lần dùng: bấm đúp `2_MO_CONG_CU.bat`. Đóng cửa sổ đen là tắt công cụ.
3. Mật khẩu mặc định: `texo2026`.

Chọn báo cáo Word (hoặc PDF có lớp chữ) → xem lỗi → hiệu chỉnh → tải phiếu Word. Ngày trên báo cáo viết tay thì nhập ở bước 1.

## Hai lớp kiểm tra

| | Quy tắc (luôn chạy) | AI (tùy chọn) |
|---|---|---|
| Nội dung | Từ khóa, bảng, đúng mẫu, 15 luật nội dung R1–R15, mâu thuẫn giữa các mục | Đọc sâu từng mục trên nền kết quả quy tắc; không xóa được lỗi do luật nội dung tìm ra |
| Dữ liệu | Không gửi ra ngoài | Toàn văn báo cáo gửi tới nhà cung cấp đã chọn |
| Cần có | Không | Khóa API của người dùng |

Báo cáo có dẫn văn bản pháp lý, tiêu chuẩn thì công cụ đối chiếu với kho pháp lý dùng chung, xét tại ngày báo cáo, và góp ý ở thẻ *Văn bản pháp lý*. Không bắt buộc phải dẫn, không trừ điểm. Kho tự cập nhật mỗi khi mở công cụ; mất mạng thì dùng dữ liệu đã lưu.

Luật mới gây nhiễu: mở *Tùy chọn bộ luật* để tắt từng luật hoặc quay về bộ luật 2.2, 2.1, 2.0.

## Đưa lên Streamlit Community Cloud

Đẩy thư mục lên kho GitHub riêng tư, chọn tệp chạy `app.py`, đặt `APP_PASSWORD = "..."` trong Settings → Secrets. Không đẩy `.api_keys.json`. Mỗi lần cập nhật phải đẩy lại toàn bộ thư mục.

## Thư mục

- `loi/`, `criteria/`: bộ quy tắc và tiêu chí, chép nguyên từ bản gốc. Không sửa tại đây; sửa ở bản gốc rồi dựng lại.
- `core/`: giao diện, đăng nhập, ghép kết quả, AI. `cong_cu/`: cài đặt, mở nhanh, tự kiểm tra.
- `DONG_BO.json`: phiên bản và mã kiểm tra từng tệp. Thanh bên báo "nguyên bản" khi mọi tệp khớp.
- `_TAI_LIEU_CU/`: tệp của các bản trước.

Kiểm tra văn bản pháp luật mới nhất bằng Công cụ Rà soát căn cứ pháp lý.
