# Hướng dẫn luồng Video → Landmark → Avatar 3D

README này hướng dẫn chạy luồng video-to-avatar. Thư mục `web-app/` và `nlp/` cũng có trong gói, nhưng chúng là các nhánh riêng và chưa nối thành một hệ thống dịch văn bản sang ký hiệu hoàn chỉnh.

## 1. Tải và cài Blender trên Windows, macOS hoặc Linux

1. Mở [trang tải Blender chính thức](https://www.blender.org/download/).
2. Chọn đúng hệ điều hành của máy: **Windows**, **macOS** hoặc **Linux**. Nếu chưa biết máy đang dùng hệ điều hành nào, xem phần About/Thông tin hệ thống của máy trước khi tải.
3. Cài theo gói tải về:
   - **Windows:** tải bộ cài `.msi`/`.exe`, mở bộ cài và làm theo hướng dẫn.
   - **macOS:** tải file `.dmg`, mở file rồi kéo Blender vào thư mục **Applications**.
   - **Linux:** tải gói phù hợp, giải nén; chạy Blender từ thư mục vừa giải nén hoặc cài qua trình quản lý gói của bản Linux đang dùng.
4. Mở Blender một lần sau khi cài. Dự án này được tạo và kiểm `tra với Blender 5.1.0; nên dùng Blender 5.x để chạy script và file `.blend` đi kèm.
5. Kiểm tra Blender trong Terminal (macOS/Linux) hoặc PowerShell (Windows):

```bash
blender --version
```

Nếu báo không tìm thấy `blender`, chạy bằng đường dẫn tới chương trình đã cài:

- **Windows PowerShell:**
  ```powershell
  & "C:\Program Files\Blender Foundation\Blender 5.x\blender.exe" --version
  ```
- **macOS:**
  ```bash
  "/Applications/Blender.app/Contents/MacOS/Blender" --version
  ```
- **Linux:** từ thư mục Blender đã giải nén, chạy `./blender --version`; hoặc dùng đường dẫn đầy đủ tới file `blender`.

Trong các lệnh Blender ở các bước sau, nếu máy không nhận lệnh `blender`, thay phần `blender` bằng đường dẫn đầy đủ tới chương trình tương ứng trên máy.

## 2. Mở gói code

Mở thư mục `video-to-avatar-demo` trong Visual Studio Code. Các đường dẫn lệnh bên dưới tính từ thư mục gốc này. Có thể mở Terminal tích hợp bằng **Terminal → New Terminal**.

## 3. Cài thư viện để trích xuất landmark

Trích landmark chạy bằng Python; Blender không thay thế bước này. Tạo môi trường Python riêng và cài thư viện:

```bash
python3 -m venv .venv-video
source .venv-video/bin/activate
python -m pip install -r requirements-video.txt
```

## 4. Trích landmark từ video người thật

Video demo nằm tại `videos/demo_signer_2s_4s.mp4`. Chạy YOLO để crop người, rồi MediaPipe để lấy pose, bàn tay và khuôn mặt:

```bash
python code/extract_landmarks.py \
  videos/demo_signer_2s_4s.mp4 \
  --output data/landmarks/demo_2s_4s
```

Lần chạy đầu, code có thể tải trọng số YOLO và các model MediaPipe Tasks vào cache máy. Sau khi chạy xong, kiểm tra:

```text
data/landmarks/demo_2s_4s/landmarks.json
data/landmarks/demo_2s_4s/crops/
```

JSON chứa dữ liệu từng frame; `crops/` chứa ảnh người đã cắt. Lệnh trên ghi lại kết quả landmark demo đang được đóng gói trong thư mục đó.

## 5. Map landmark lên avatar Blender

Chạy Blender ở chế độ nền, nạp avatar nguồn rồi chạy script retarget:

```bash
blender --background models/SignAvatar.blend \
  --python code/retarget_657423070.py
```

Nếu lệnh `blender` chưa có trong PATH trên macOS, thay `blender` bằng đường dẫn đầy đủ, ví dụ:

```bash
"/Applications/Blender.app/Contents/MacOS/Blender" \
  --background models/SignAvatar.blend \
  --python code/retarget_657423070.py
```

Script đọc `data/landmarks/demo_2s_4s/landmarks.json`, ánh xạ tay, ngón, đầu và tín hiệu mặt lên rig, rồi ghi kết quả:

```text
models/SignAvatar_657423070_2s_4s.blend
models/retarget_657423070_status.json
```

## 6. Mở và xem kết quả

1. Trong Blender, chọn **File → Open**.
2. Mở `models/SignAvatar_657423070_2s_4s.blend`.
3. Đưa Timeline về frame 1 rồi nhấn **Space** để phát animation.

Clip demo có 60 frame ở 30 FPS. Trong dữ liệu landmark đi kèm, pose và face có ở 60/60 frame; ít nhất một bàn tay được phát hiện ở 51/60 frame. Vì vậy có thể thấy đoạn tay bị thiếu hoặc chuyển động chưa khớp hoàn toàn, nhất là lúc tay chạm mặt. Đây là kết quả thử nghiệm retarget, chưa xác nhận độ đúng ngôn ngữ ký hiệu.

## Tệp chính

- `code/create_avatar.py`: tạo avatar và rig bằng Blender Python.
- `code/extract_landmarks.py`: crop người bằng YOLO và trích landmark bằng MediaPipe.
- `code/retarget_657423070.py`: ánh xạ landmark lên rig và ghi keyframe.
- `models/SignAvatar.blend`: avatar nguồn.
- `models/SignAvatar_657423070_2s_4s.blend`: avatar đã được map chuyển động.
- `videos/demo_signer_2s_4s.mp4`: video người thật dùng trong demo.
