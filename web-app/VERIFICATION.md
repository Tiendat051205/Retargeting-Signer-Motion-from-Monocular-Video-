# Kết quả kiểm tra — 03/11/2026

- Python: `python3 -m unittest discover -s tests -v` — 11 kiểm tra đạt.
- JavaScript: `node --test tests/player.test.js` — 6 kiểm tra đạt, dùng Three.js thật.
- Kiểm tra cú pháp `main.js`, `avatar.js` bằng `node --check` — đạt.
- Trình duyệt: tải mô hình GLB và danh mục từ hoàn toàn từ máy chủ Flask cục bộ.
- Chọn “cái bát”: hiển thị gloss `CAI_BAT`, clip `SIGN_CAI_BAT`, phát và tạm dừng được.
- “Thử lần lượt cả 5”: kết thúc ở mục 05/05 “con bò”, tiến độ 100%.
- “cái bát màu đỏ”: trả thông báo thiếu dữ liệu `màu đỏ`, không phát chuỗi một phần.
- Chọn “con bò”: hai tay chuyển động; tạm dừng và tiếp tục phát được.
- Tốc độ 0.5× và 1.5× được chọn qua giao diện.
- Không ghi nhận lỗi console trong tab kiểm tra cuối.

Ảnh bằng chứng: `app-preview.png`. Việc kiểm tra này xác nhận chức năng phần
mềm, không thay thế việc người dùng ngôn ngữ ký hiệu đánh giá các tư thế 3D.
