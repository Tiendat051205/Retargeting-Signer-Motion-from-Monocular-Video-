# Ký hiệu — ứng dụng học code Text → Gloss → Animation

Ứng dụng Flask + Three.js chạy tại máy, dùng 5 Action từ mô hình Blender đã tạo:
`SIGN_CAI_BAT`, `SIGN_DIEN_THOAI`, `SIGN_AO`, `SIGN_DUNG`, `SIGN_CON_BO`.

## Chạy ứng dụng

Trong thư mục dự án:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Mở **http://127.0.0.1:5055**. Nếu môi trường Python hiện tại đã có Flask, có thể
chạy trực tiếp `python3 app.py`. Đổi cổng bằng `python3 app.py --port 5056`.
Nhấn Ctrl+C trong Terminal để dừng máy chủ.

Ứng dụng không cần npm hoặc Blender để chạy. Các module Three.js được lưu tại
`public/static/vendor/three/`, có phiên bản và checksum tại `VERSION.json`, kèm giấy
phép MIT. Sau khi cài Flask, trang không cần gọi CDN hay dịch vụ bên ngoài.

## Cách dùng

1. Đợi trạng thái **Avatar đã sẵn sàng**.
2. Nhập `điện thoại` hoặc danh sách `cái bát, điện thoại, áo`.
3. Nhấn **Chuyển thành ký hiệu**, hoặc Ctrl/Cmd+Enter.
4. Có thể chọn nhanh từng từ, hoặc **Thử lần lượt cả 5**.
5. Dùng **Tạm dừng / Tiếp tục**, **Dừng**, hoặc chọn tốc độ 0.5×–1.5×.
6. Kéo trên avatar để đổi góc nhìn, cuộn để thu phóng; nút Chính diện đặt lại góc.

Ảnh giao diện thực tế: `docs/app-preview.png`.

Khi nhập nội dung mới, chuỗi trước được hủy. Nội dung chưa hỗ trợ được báo rõ
và không phát như một bản dịch đầy đủ. Ví dụ `cái bát màu đỏ` sẽ báo thiếu dữ
liệu cho `màu đỏ`. Ứng dụng không tự gán ký hiệu cho từ lạ hoặc xóa dấu tiếng Việt.

## Cấu trúc và trách nhiệm

```text
app.py                      Khởi tạo Flask, trang chủ và API
services/text_processor.py  Chuẩn hóa Unicode NFC, chữ thường, khoảng trắng; tách token
services/sign_mapper.py     Tra cụm dài nhất trong danh mục; lập sequence và unknown
data/signs.json             Nguồn ánh xạ tiếng Việt → gloss → tên clip
templates/index.html       Giao diện và cấu hình URL/import map do Flask truyền vào
public/static/js/main.js    Form, gọi API, thông báo, chuỗi ký hiệu, luồng xử lý
public/static/js/avatar.js  GLTFLoader, cảnh, camera, ánh sáng, render loop, OrbitControls
public/static/js/player.js  Hàng đợi, LoopOnce, finished event, tạm dừng, dừng, tốc độ
public/static/models/*.glb  Mesh + bộ xương + 5 clip chứa dữ liệu pose/keyframe
public/static/vendor/three/ Thư viện Three.js 0.187.0 và các module phụ thuộc
tests/                      Kiểm tra dịch/tra cứu, hợp đồng GLB và bộ phát
```

Ví dụ luồng thật:

```text
Ô nhập “Điện thoại”
→ main.js gửi POST /api/translate
→ text_processor.py chuẩn hóa thành “điện thoại”
→ sign_mapper.py tìm DIEN_THOAI / SIGN_DIEN_THOAI
→ main.js nhận sequence
→ player.js chọn clip SIGN_DIEN_THOAI trong gltf.animations
→ AnimationMixer cập nhật các xương theo keyframe
→ avatar.js vẽ nhân vật ở mỗi khung hình
```

Gloss chỉ định danh ký hiệu. Pose/chuyển động nằm trong GLB; backend không tính
lại từng góc xoay và không cần đọc tệp Blender ở mỗi yêu cầu.

## API

- `GET /api/health`: kiểm tra máy chủ.
- `GET /api/signs`: danh mục 5 ký hiệu và nguồn mẫu.
- `POST /api/translate`: nhận JSON có trường `text` (tối đa 500 ký tự).

```json
{"text":"cái bát, điện thoại"}
```

Kết quả thành công:

```json
{
  "normalized_text":"cái bát, điện thoại",
  "status":"ok",
  "playable":true,
  "sequence":[
    {"input":"cái bát","gloss":"CAI_BAT","clip":"SIGN_CAI_BAT","review_status":"draft"},
    {"input":"điện thoại","gloss":"DIEN_THOAI","clip":"SIGN_DIEN_THOAI","review_status":"draft"}
  ],
  "unknown":[]
}
```

Mã 400: dữ liệu đầu vào không hợp lệ; 422: có nội dung chưa hỗ trợ hoặc không
có ký hiệu nào; 413: request vượt giới hạn kích thước. Kết quả 422 có thể chứa
các mục đã nhận diện để xem xét, nhưng `playable=false`; frontend không phát.

## Kiểm tra

```bash
python3 -m unittest discover -s tests -v
node --test tests/player.test.js
```

Node chỉ cần cho kiểm tra JavaScript. Bộ kiểm tra dùng AnimationMixer thật để
kiểm tra thứ tự, lặp lại cùng một clip, tạm dừng, tốc độ và hủy hàng đợi.

## Trích xuất chuyển động từ video (YOLO + MediaPipe)

Công cụ nghiên cứu chạy riêng trên máy, không được gọi bởi website Flask/Vercel.
YOLO chọn người và crop frame; MediaPipe lấy landmark khuôn mặt, cơ thể và hai bàn tay.

Tạo môi trường riêng hoặc dùng môi trường Python của bạn, rồi cài thư viện:

```bash
python3 -m venv .venv-video
source .venv-video/bin/activate
python -m pip install -r requirements-video.txt
```

Chạy từ thư mục `text-to-sign/`:

```bash
python tools/extract_landmarks.py /duong/dan/video.mp4
```

Lần chạy đầu, YOLO tự tải trọng số `yolo26n.pt`; script tải các model task Face,
Pose và Hand của MediaPipe vào `~/.cache/text-to-sign/mediapipe/`. Kết quả mặc định
nằm trong `runs/landmarks/<tên-video>/`: `crops/` chứa từng frame đã crop và
`landmarks.json` chứa landmark theo frame, gồm mesh mặt (478 điểm), các nhóm
điểm lông mày, mắt/mống mắt, mũi, má, miệng, hàm, điểm blendshape biểu cảm và ma
trận tư thế đầu khi mặt được phát hiện. Có thể chỉ xử lý 100 frame đầu để
thử nhanh:

```bash
python tools/extract_landmarks.py /duong/dan/video.mp4 --max-frames 100
```

Script giữ người có diện tích lớn nhất ở frame đầu rồi dùng ID theo dõi YOLO
cho các frame sau. Crop được nới 25% quanh bounding box để giảm khả năng cắt
mất bàn tay; nếu video có nhiều người, hãy kiểm tra ảnh trong `crops/` và điều
chỉnh `--margin`. `x`, `y` là tọa độ chuẩn hóa trong crop; `original_x`,
`original_y` quy đổi về frame video gốc. Đây là landmark hình học, chưa nhận
diện từ/câu thủ ngữ và chưa tự tạo animation Blender.

## Deploy lên Vercel

Dự án đã đặt CSS, JavaScript, Three.js và mô hình GLB trong `public/static/`.
Flask vẫn dùng cùng đường dẫn `/static/...` khi chạy local, còn Vercel sẽ phục
vụ các tệp đó qua CDN. Biến toàn cục `app` trong `app.py` là điểm vào cho Vercel.

Từ chính thư mục `text-to-sign/`, chạy:

```bash
npm install -g vercel
vercel login
vercel
```

Ở lần đầu, chọn thư mục mã là `./` và tạo project mới. Sau khi xem bản preview,
đưa lên địa chỉ chính thức bằng:

```bash
vercel --prod
```

Không deploy thư mục `avatar-ky-hieu/`: Blender chỉ cần khi chỉnh hoặc xuất lại
Action. Website chỉ cần tệp `public/static/models/SignAvatar_5Signs.glb` đã có
trong thư mục này.

## Bổ sung ký hiệu

1. Tạo và kiểm chứng Action mới trên cùng rig trong Blender.
2. Xuất GLB có các clip cũ và clip mới, thay tệp trong `public/static/models/`.
3. Thêm một bản ghi vào `data/signs.json`: `input`, `gloss`, `clip`; có thể thêm
   `aliases` với các cách gọi đã được kiểm chứng.
4. Khởi động lại Flask và tải lại trang. Frontend kiểm tra danh mục khớp tên clip.

Phần tra cứu hiện dùng quy tắc cho từ/cụm từ được hỗ trợ. Đây chưa phải mô hình
dịch câu tiếng Việt sang ngữ pháp ngôn ngữ ký hiệu. Sau này có thể thay phần
`SignMapper.translate()` bằng bộ dịch đã được kiểm chứng, giữ hợp đồng `sequence`.

Các tư thế 3D là bản thử nghiệm dựa trên hình minh họa của Thông tư
17/2020/TT-BGDĐT, chưa được người dùng ngôn ngữ ký hiệu kiểm chứng. Nguồn mẫu
từng mục nằm trong `data/signs.json`. Blender và mã dựng Action nằm trong thư
mục `avatar-ky-hieu/actions-5-tu` của workspace ban đầu.
