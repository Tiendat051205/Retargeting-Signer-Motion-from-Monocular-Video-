# Hướng dẫn đọc mã nguồn dự án Text → Gloss → Avatar 3D

Tài liệu mô tả mã nguồn đang có trong workspace, ngày 03/11/2026.
Thư mục ứng dụng là `text-to-sign`; phần tạo tài nguyên Blender nằm ở thư mục
`../avatar-ky-hieu`, cùng cấp với ứng dụng.

## 1. Dự án hiện thực hiện những gì?

Ứng dụng nhận một từ/cụm từ hoặc danh sách các mục đã hỗ trợ, tra danh mục
ký hiệu và phát các chuyển động tương ứng trên nhân vật 3D.

Danh sách hiện tại:

- `cái bát` → gloss `CAI_BAT` → clip `SIGN_CAI_BAT`.
- `điện thoại` → gloss `DIEN_THOAI` → clip `SIGN_DIEN_THOAI`.
- `áo` → gloss `AO` → clip `SIGN_AO`.
- `đứng` → gloss `DUNG` → clip `SIGN_DUNG`.
- `con bò` → gloss `CON_BO` → clip `SIGN_CON_BO`.

Phần chuyển văn bản hiện dùng quy tắc tra cứu. Chưa có mô hình AI dịch câu,
phân tích đầy đủ ngữ nghĩa hoặc sắp xếp câu theo ngữ pháp ngôn ngữ ký hiệu.
Các tư thế 3D là bản dựng thử cần được người dùng ngôn ngữ ký hiệu kiểm chứng.

### Hai phần của dự án

```text
Đồ án/
├── text-to-sign/        # Ứng dụng chạy với Flask và trình duyệt
└── avatar-ky-hieu/      # Tạo hình người, bộ xương, Action và xuất GLB
```

- **Lúc biên soạn:** Python trong Blender tạo mô hình và các chuyển động.
- **Lúc dùng ứng dụng:** Flask tra từ; Three.js tải GLB và phát các clip đã có.

## 2. Cấu trúc thư mục ứng dụng

Các đường dẫn từ mục này đến hết mục 5 được tính từ `text-to-sign/`.

```text
text-to-sign/
├── app.py
├── requirements.txt
├── package.json
├── .gitignore
├── README.md
├── instruction.md
├── data/
│   └── signs.json
├── services/
│   ├── __init__.py
│   ├── text_processor.py
│   └── sign_mapper.py
├── templates/
│   └── index.html
├── public/
│   └── static/
│       ├── favicon.svg
│       ├── css/
│       │   └── style.css
│       ├── js/
│       │   ├── main.js
│       │   ├── avatar.js
│       │   └── player.js
│       ├── models/
│       │   └── SignAvatar_5Signs.glb
│       └── vendor/
│           └── three/
│           ├── LICENSE
│           ├── VERSION.json
│           ├── package.json
│           ├── build/
│           │   ├── three.core.js
│           │   └── three.module.js
│           └── examples/jsm/
│               ├── controls/OrbitControls.js
│               ├── loaders/GLTFLoader.js
│               └── utils/
│                   ├── BufferGeometryUtils.js
│                   └── SkeletonUtils.js
├── tests/
│   ├── test_app.py
│   └── player.test.js
└── docs/
    ├── VERIFICATION.md
    └── app-preview.png
```

Các thư mục như `__pycache__/`, `.venv/` và `.pytest_cache/` là dữ liệu môi
trường hoặc dữ liệu sinh khi chạy, nên được bỏ qua trong cây mã nguồn trên.

## 3. Backend: từng file làm gì?

### `app.py` — điểm khởi động ứng dụng Flask

- `create_app(config=None)` tạo ứng dụng và nạp danh mục qua `SignMapper`.
- `app = create_app()` xuất ứng dụng Flask để Vercel nhận diện và phục vụ request.
- Lưu mapper tại `app.extensions['sign_mapper']` để dùng trong các route.
- Render trang chủ, truyền URL API, URL mô hình và import map cho JavaScript.
- Kiểm tra request, loại dữ liệu, độ dài đầu vào và trả JSON.
- Khi chạy trực tiếp, đọc `--port`, mặc định dùng `127.0.0.1:5055`.

Các route:

- `GET /`: render `templates/index.html`.
- `GET /api/health`: trả trạng thái máy chủ và số mục trong danh mục.
- `GET /api/signs`: trả danh sách ký hiệu và trường `count`.
- `POST /api/translate`: nhận `text`, trả kế hoạch phát hoặc thông báo chưa hỗ trợ.

Giới hạn được đặt trong code: tối đa 500 ký tự đầu vào và request tối đa
16.384 byte. Các mã HTTP đáng chú ý:

- `200`: đã tìm được chuỗi ký hiệu có thể phát.
- `400`: JSON/trường `text` không hợp lệ, chuỗi trống hoặc vượt giới hạn ký tự.
- `422`: có nội dung chưa hỗ trợ hoặc không tìm được ký hiệu để phát.
- `413`: request vượt giới hạn kích thước.

### `services/__init__.py` — khai báo package

Đánh dấu `services` là package Python. File này chỉ có mô tả ngắn, không chứa
thuật toán xử lý.

### `services/text_processor.py` — chuẩn hóa và tách token

- `normalize_text(text)`: chuẩn hóa Unicode NFC, dùng `casefold()` để thống nhất
  chữ hoa/thường và gộp khoảng trắng. Dấu tiếng Việt được giữ nguyên.
- `tokenize(text)`: tách từ và dấu câu, đồng thời giữ vị trí đầu/cuối token.
- `Token`: chứa `value`, `start`, `end`; `is_separator` nhận diện dấu phân cách.
- `MAX_TEXT_LENGTH`: giới hạn 500 ký tự.
- `SEPARATORS`: các dấu `, ; . ! ? :` được chấp nhận làm phân cách.

Ví dụ: `  ĐIỆN   THOẠI  ` được chuẩn hóa thành `điện thoại`. Sau đó các token
`điện`, `thoại` được đưa cho mapper để tìm cụm hoàn chỉnh.

### `services/sign_mapper.py` — tra văn bản sang gloss và clip

Class chính là `SignMapper`.

`__init__()`:

1. Đọc `data/signs.json` một lần khi khởi tạo.
2. Kiểm tra các trường bắt buộc `input`, `gloss`, `clip`.
3. Tạo bảng tra theo chuỗi token; hỗ trợ trường `aliases` nếu có khai báo.
4. Sắp các độ dài cụm theo thứ tự giảm dần để ưu tiên cụm dài nhất.

`translate(text)`:

1. Chuẩn hóa và tách token.
2. Duyệt từ trái sang phải, thử các cụm dài trước.
3. Thêm mục đã tìm thấy vào `sequence`, giữ nguyên thứ tự và mục lặp lại.
4. Gom phần không có trong danh mục vào `unknown`.
5. Chỉ đặt `playable=true` khi có ít nhất một ký hiệu và `unknown` rỗng.

Mapper không nối một cụm qua dấu phân cách. Ví dụ `điện, thoại` không được
coi là cụm `điện thoại`. Các alias chỉ hoạt động khi được thêm vào danh mục;
không có dịch vụ tìm từ đồng nghĩa tự động trong phiên bản này.

### `data/signs.json` — dữ liệu nối văn bản với chuyển động

Mỗi bản ghi có:

- `input`: từ/cụm từ tiếng Việt dùng để tra cứu.
- `gloss`: nhãn quy ước của ký hiệu, ví dụ `CAI_BAT`.
- `clip`: tên clip phải khớp chính xác với animation trong GLB.
- `frame_start`, `frame_end`, `fps`, `hold_frames`: thông tin thời gian khi dựng.
- `review_status`: trạng thái kiểm chứng; các mục hiện tại là `draft`.
- `reference_url`: nguồn hình/mô tả đã dùng để dựng tư thế.
- `aliases`: trường tùy chọn để khai báo thêm cách gọi đã được kiểm chứng.

Gloss là nhãn định danh; các góc xoay và keyframe không nằm trong JSON này.
Trong luồng chạy hiện tại, bộ phát lấy thời lượng từ clip trong GLB, không
dùng các trường `frame_*` để tự dựng lại pose.

### `requirements.txt`, `package.json` và `.gitignore`

- `requirements.txt`: khai báo phụ thuộc Python `Flask==3.1.2`.
- `package.json`: đặt JavaScript ở chế độ ES module và khai báo lệnh kiểm tra
  `node --test tests/player.test.js`. Node dùng cho kiểm tra, không phải máy chủ
  của ứng dụng; không cần `npm install` để chạy trang hiện tại.
- `.gitignore`: bỏ qua môi trường ảo, cache Python, cache kiểm tra và `.DS_Store`.

## 4. Frontend: từng file làm gì?

### `templates/index.html` — bố cục trang

Chứa ô nhập văn bản, nút chuyển, vùng chọn nhanh, danh sách ký hiệu, vùng
avatar, nút phát/dừng, tốc độ và phần minh họa luồng xử lý.

Flask truyền vào hai cấu hình:

- `app-config`: URL danh mục, API chuyển đổi và mô hình GLB.
- `importmap`: ánh xạ `three` và `three/addons/` sang thư viện lưu trong `public/static/vendor/`.

Trang nạp `public/static/js/main.js` bằng `type="module"`.

### `public/static/js/main.js` — nối giao diện với backend và bộ phát

Đây là điểm bắt đầu của JavaScript trên trang.

- `initialize()`: tải song song danh mục và avatar; kiểm tra tất cả tên `clip`
  trong danh mục có tồn tại trong mô hình; tạo `SignPlayer` và bật các nút.
- `buildLibrary()`: tạo nút chọn nhanh từ dữ liệu API.
- Sự kiện submit: gửi `POST /api/translate`, nhận kết quả và gọi
  `player.playSequence(result.sequence)` khi kết quả có thể phát.
- `showError()`: hiển thị thông báo lỗi.
- `renderSequence()`: hiển thị danh sách ký hiệu theo thứ tự.
- `displayPipeline()`: hiển thị văn bản, gloss và tên clip để theo dõi luồng.
- `updatePlayerState()`: cập nhật từ đang phát, nút điều khiển và mục đang chọn.
- `updateProgress()` / `formatTime()`: cập nhật thanh tiến độ và thời gian.
- `invalidateInput()`: hủy request và chuỗi trước khi nội dung đầu vào thay đổi.

`AbortController` hủy request cũ; `requestVersion` bỏ qua phản hồi đến muộn.
Nội dung phản hồi được hiển thị bằng `textContent`. Nếu API trả
`playable=false`, frontend hiển thị phần thiếu và không phát chuỗi một phần.

### `public/static/js/avatar.js` — tạo cảnh và hiển thị mô hình

Hàm chính là `createAvatar(container, modelUrl, onProgress)`.

- Tạo `Scene`, camera phối cảnh, đèn và `WebGLRenderer`.
- Dùng `GLTFLoader` đọc mô hình và danh sách animation.
- Dùng `OrbitControls` cho thao tác xoay/thu phóng; `ResizeObserver` cập nhật
  kích thước vùng hiển thị.
- Tạo `AnimationMixer` để cập nhật chuyển động trên nhân vật.
- Trong vòng lặp `requestAnimationFrame`, cập nhật mixer, controls và render.
- `setView()` đặt góc nhìn chính diện hoặc nghiêng.
- `dispose()` dừng vòng lặp và giải phóng tài nguyên đồ họa.

Đối tượng trả về gồm `mixer`, `clips`, callback `onFrame` và các hàm điều khiển
góc nhìn/dọn tài nguyên. File này tải nhân vật đã có trong GLB, không tạo lại
hình người từ các khối hình học khi mở trang.

### `public/static/js/player.js` — điều khiển chuỗi chuyển động

Class chính là `SignPlayer`, độc lập với DOM và backend.

- `constructor()`: tạo bảng tra clip theo tên, đăng ký sự kiện `finished`, đưa
  avatar về tư thế nghỉ ở đầu một clip.
- `playSequence(sequence)`: kiểm tra clip tồn tại, thay hàng đợi cũ và bắt đầu phát.
- `_playCurrent()`: phát clip hiện tại bằng `LoopOnce`; giữ khung hình cuối.
- `_onFinished`: chuyển sang clip tiếp theo hoặc kết thúc chuỗi.
- `pause()` / `resume()`: tạm dừng/tiếp tục qua `mixer.timeScale`.
- `stop()`: xóa hàng đợi, trở về trạng thái nghỉ.
- `setSpeed()`: đổi tốc độ; UI cung cấp 0.5×–1.5×, class chấp nhận 0.25–2.
- `getProgress()`: tính tiến độ từ thời lượng clip và vị trí phát hiện tại.
- `_emit()`: gửi trạng thái cho `main.js` cập nhật giao diện.
- `dispose()`: gỡ listener và dừng animation.

Các trạng thái là `idle`, `playing`, `paused`, `finished`. Việc chuyển clip
dựa trên sự kiện kết thúc của mixer, không dùng bộ hẹn giờ cố định.

### Các file giao diện và tài nguyên

- `public/static/css/style.css`: màu sắc, bố cục, kiểu chữ, trạng thái nút và các
  breakpoint hiển thị theo kích thước màn hình.
- `public/static/favicon.svg`: biểu tượng tab trình duyệt.
- `public/static/models/SignAvatar_5Signs.glb`: nhân vật, mesh, bộ xương, skin weights
  và 5 clip. Đây là nơi lưu dữ liệu chuyển động thực tế của ứng dụng.

### `public/static/vendor/three/` — thư viện bên thứ ba

Thư viện được lưu tại máy để trang không phụ thuộc CDN lúc chạy.

- `build/three.core.js`: các lớp dữ liệu và chức năng lõi của Three.js.
- `build/three.module.js`: module dựng hình WebGL và các export Three.js mà ứng dụng dùng.
- `examples/jsm/loaders/GLTFLoader.js`: đọc glTF/GLB.
- `examples/jsm/controls/OrbitControls.js`: điều khiển camera bằng chuột/cảm ứng.
- `examples/jsm/utils/BufferGeometryUtils.js`: tiện ích hình học được loader sử dụng.
- `examples/jsm/utils/SkeletonUtils.js`: tiện ích nhân bản/xử lý bộ xương được loader sử dụng.
- `VERSION.json`: phiên bản 0.187.0, nguồn npm, checksum và danh sách file đã lấy.
- `package.json`: metadata của gói Three.js, khác với `package.json` ở gốc dự án.
- `LICENSE`: giấy phép MIT của thư viện.

Các thay đổi chức năng ứng dụng nên thực hiện trong `public/static/js/`; thư mục vendor
được giữ theo phiên bản thư viện để thuận tiện cập nhật và đối chiếu.

## 5. File kiểm tra và tài liệu

- `tests/test_app.py`: 11 bài kiểm tra backend, gồm 5 từ đã hỗ trợ, Unicode,
  thứ tự/lặp lại, phần chưa biết, dấu câu, ưu tiên cụm dài, dữ liệu không hợp lệ,
  giới hạn đầu vào, route và tên clip giữa GLB với danh mục.
- `tests/player.test.js`: 6 bài kiểm tra bộ phát bằng `AnimationMixer` thật:
  thứ tự, tạm dừng/tốc độ, thay hàng đợi, dừng, lặp cùng clip và clip không tồn tại.
- `docs/VERIFICATION.md`: kết quả kiểm tra tự động và kiểm tra trình duyệt đã ghi nhận.
- `docs/app-preview.png`: ảnh giao diện thực tế khi avatar thực hiện ký hiệu.
- `README.md`: hướng dẫn chạy nhanh, API, cấu trúc và cách bổ sung ký hiệu.
- `instruction.md`: tài liệu đang đọc, giải thích chi tiết nhiệm vụ từng file.

## 6. Phần tạo mô hình và chuyển động bằng Blender

Các đường dẫn ở mục này tính từ thư mục `../avatar-ky-hieu/`.

```text
avatar-ky-hieu/
├── create_avatar.py
├── verify_avatar.py
├── SignAvatar.blend
├── SignAvatar.glb
├── rig_manifest.json
├── verification.json
├── README.md
├── preview.png
├── hand_open.png
├── hand_flex.png
├── blender-open.png
├── Untitled-backup-before-avatar-20261102.blend
├── avatar-5-actions.zip
└── actions-5-tu/
    ├── create_five_actions.py
    ├── verify_five_actions.py
    ├── render_motion_preview.py
    ├── assemble_preview.py
    ├── SignAvatar_5Signs.blend
    ├── SignAvatar_5Signs.glb
    ├── signs.json
    ├── pose_checks.json
    ├── verification_5signs.json
    ├── README.md
    ├── source/
    │   └── SignAvatar.blend
    ├── cai_bat.png
    ├── dien_thoai.png
    ├── ao.png
    ├── dung.png
    ├── con_bo.png
    ├── overview_5_actions.jpg
    ├── preview_5_actions.gif
    ├── preview_5_actions.mp4
    ├── motion-frames/       # Các ảnh frame render trung gian
    └── preview-frames/      # Các frame đã có nhãn để ghép bản xem trước
```

Các file `.blend1` nếu xuất hiện là bản sao lưu lần lưu trước của Blender;
chúng không được ứng dụng web tải.

### `create_avatar.py` — tạo hình người từ code

Script dùng `bpy` và `mathutils`, chạy trong Python tích hợp của Blender.

- `material()`: tạo vật liệu da, áo, quần, tóc và các bộ phận khác.
- `add_bone()`: khai báo tên, đầu/cuối và quan hệ cha–con của xương.
- Khối tạo armature: dựng rig từ các khai báo xương.
- `ellipsoid()`: tạo khối hình cầu kéo giãn để dựng các bộ phận.
- `capsule()`: tạo mesh thuôn giữa hai điểm cho tay, chân, các đốt ngón.
- `line()`: tạo các chi tiết dạng đường như miệng và lông mày.
- `finish()`: gán vật liệu, tạo vertex group và trọng số gắn mesh với xương.
- Khối ghép mesh và Armature modifier: nối hình học với bộ xương.
- Khối animation kiểm tra: tạo Action `RIG_TEST_FingerFlex_NOT_SIGN_LANGUAGE`.
- Khối cuối: bố trí camera/đèn, lưu Blender, xuất GLB, render ảnh và ghi manifest.

Đầu ra chính là mô hình gốc có 58 xương, trong đó 30 xương ngón tay. GLB có
57 khớp skin vì xương `root` không biến dạng mesh. Action kiểm tra co/duỗi
ngón tay của bản gốc không đại diện cho một ký hiệu đã được xác nhận.

### `verify_avatar.py` và các file của mô hình gốc

- `verify_avatar.py`: chạy với `SignAvatar.blend` đã được mở/nạp; kiểm tra số
  xương, trọng số mesh, chuyển động ngón và nhập lại GLB; ghi `verification.json`.
- `SignAvatar.blend`: dự án gốc để xem/chỉnh hình học, rig, vật liệu và animation kiểm tra.
- `SignAvatar.glb`: bản xuất của mô hình gốc; ứng dụng 5 từ dùng GLB ở `actions-5-tu`.
- `rig_manifest.json`: tên xương, đầu/cuối xương, quan hệ cha–con, đơn vị và giới hạn rig.
- `verification.json`: kết quả kiểm tra kỹ thuật của mô hình gốc.
- `preview.png`: ảnh toàn thân; `hand_open.png`, `hand_flex.png`: ảnh kiểm tra bàn tay.
- `blender-open.png`: ảnh chụp cửa sổ Blender của mô hình gốc.
- `Untitled-backup-before-avatar-20261102.blend`: bản lưu cảnh trước khi mở avatar.
- `README.md`: hướng dẫn mô hình gốc, tên xương và cách điều khiển.
- `avatar-5-actions.zip`: bản đóng gói 5 Action và các tài nguyên liên quan.

### `actions-5-tu/create_five_actions.py` — dựng 5 Action

Script mở `../SignAvatar.blend`; nếu tệp đó không tồn tại thì dùng
`source/SignAvatar.blend`. Bản `source/` giúp gói Action có thể dùng độc lập
sau khi giải nén. Trong workspace hiện tại, tệp ở thư mục cha được ưu tiên.

Các hàm chính:

- `reset_pose()`: đưa các phép biến đổi xương về trạng thái ban đầu.
- `basis()` / `hand_orientation()`: tính hướng bàn tay từ hướng ngón và hướng lòng bàn tay.
- `set_bone_matrix()`: áp vị trí/hướng lên xương trong hệ tọa độ rig.
- `direction_rotation()`: dựng hướng xương theo trục khớp để ổn định chuyển tiếp.
- `arm()`: giải bài toán IK hai đoạn tay bằng code từ vị trí cổ tay và điểm định
  hướng khuỷu (`pole`); kết quả được ghi lại thành chuyển động FK/keyframe.
- `finger()`: tính góc gập và xòe ngón.
- `hand_shape()`: các cấu hình tay `cup`, `y`, `pinch`, `flat`, `v`, `dd` và tư thế nghỉ.
- `tip()`: đọc tọa độ đầu ngón.
- `pinch_thumb_to_index()`: chỉnh ngón cái gần đầu ngón trỏ cho tư thế giữ áo.
- `snapshot()`: lưu trạng thái góc xoay các xương.
- `target_pose(code)`: vị trí cổ tay, hướng bàn tay, hình ngón và hướng khuỷu của mỗi ký hiệu.

Vòng lặp tạo Action nội suy tư thế nghỉ/đích, tính đường đưa tay và ghi keyframe
quaternion cho từng frame. Mỗi Action có frame 1–72, tốc độ 24 fps, khoảng 3 giây:
frame 1–20 đưa tay lên, 20–44 giữ, 44–64 trở về, 64–72 nghỉ.

Script lưu `.blend`, xuất `.glb`, tạo `signs.json`, ảnh tư thế và `pose_checks.json`.
Tùy chọn `--preview-motion` còn render các frame xem trước.

Với các tham số vị trí trong script, X/Y/Z là tọa độ theo rig. Rig gốc dùng
mét, Z hướng lên và nhân vật nhìn về -Y. Một bộ như `(-0.23, -0.31, 1.23)` là
điểm đích cổ tay; tham số hướng lòng bàn tay `(0, 0, 1)` là hướng lên, không phải
một vị trí mới. Chỉnh các giá trị này trong `target_pose()` để thay tư thế đích.

### Các file còn lại trong `actions-5-tu/`

- `verify_five_actions.py`: mở bản 5 Action, kiểm tra tên, số frame, tư thế giữ,
  trở về nghỉ, giới hạn bước xoay, hướng lòng bàn tay và nhập lại GLB; ghi báo cáo.
- `verification_5signs.json`: kết quả các kiểm tra đó, gồm thông tin hash tệp nguồn.
- `pose_checks.json`: tọa độ cổ tay và một số đầu ngón tại frame giữ 32.
- `SignAvatar_5Signs.blend`: dự án Blender có 5 Action để chỉnh tiếp.
- `SignAvatar_5Signs.glb`: bản xuất nhân vật và 5 clip dùng cho ứng dụng.
- `signs.json`: danh mục sinh từ script dựng Action; là nguồn để đồng bộ sang web.
- `render_motion_preview.py`: mở bản 5 Action, render các frame trung gian bằng Workbench.
- `assemble_preview.py`: dùng Pillow ghép frame có nhãn, GIF và ảnh tổng quan.
  Script này dùng đường dẫn font Arial trên macOS.
- `motion-frames/`: frame trung gian từ Blender; `preview-frames/`: frame đã có nhãn.
- Các ảnh `cai_bat.png`, `dien_thoai.png`, `ao.png`, `dung.png`, `con_bo.png`:
  render từng tư thế giữ; `overview_5_actions.jpg`: ảnh tổng quan.
- `preview_5_actions.gif`: xem lần lượt các chuyển động; `preview_5_actions.mp4`:
  bản video đã ghép từ frame bằng FFmpeg, không phải đầu ra trực tiếp của `assemble_preview.py`.
- `README.md`: cách chọn Action và phát trong Blender, nguồn mẫu và giới hạn bản dựng.

Các script dựng/render ghi đầu ra vào thư mục chứa script và có thể ghi đè bản
đã dựng trước đó. Khi chỉnh thủ công `.blend`, lưu bản cần giữ trước khi chạy lại.

## 7. Luồng hoạt động từ đầu đến cuối

### Khi mở trang

```text
Trình duyệt → GET / → app.py → templates/index.html
    → main.js tải /api/signs và gọi createAvatar()
    → avatar.js tải /static/models/SignAvatar_5Signs.glb
    → kiểm tra danh mục khớp các tên clip trong GLB
    → tạo SignPlayer → bật các nút tương tác
```

### Khi nhập “điện thoại” rồi nhấn chuyển

```text
templates/index.html       Nhận nội dung từ ô nhập
public/static/js/main.js   Gửi POST /api/translate
app.py                    Kiểm tra request và gọi mapper.translate()
services/text_processor.py Chuẩn hóa, tách token
services/sign_mapper.py    Tra “điện thoại” trong data/signs.json
app.py                    Trả sequence: DIEN_THOAI / SIGN_DIEN_THOAI
public/static/js/main.js   Cập nhật giao diện, gọi player.playSequence()
public/static/js/player.js Chọn clip SIGN_DIEN_THOAI
AnimationMixer            Cập nhật xương theo keyframe có trong GLB
public/static/js/avatar.js Render nhân vật theo từng khung hình
```

Nếu nhập `cái bát màu đỏ`, mapper có thể nhận diện `cái bát` nhưng đưa `màu đỏ`
vào `unknown`. API trả 422 và `playable=false`. Giao diện cho xem phần đã tra
được trong luồng xử lý, nhưng không phát như thể đã dịch đầy đủ đầu vào.

## 8. Cách các thư mục nối với nhau

```text
avatar-ky-hieu/create_avatar.py
    → avatar-ky-hieu/SignAvatar.blend
    → avatar-ky-hieu/actions-5-tu/create_five_actions.py
        → SignAvatar_5Signs.glb
        → signs.json

Hai đầu ra được sao chép sang:
    text-to-sign/public/static/models/SignAvatar_5Signs.glb
    text-to-sign/data/signs.json
```

Hai cặp file này hiện là **bản sao độc lập**, không phải liên kết hay đồng bộ tự
động. Sửa `avatar-ky-hieu/actions-5-tu/signs.json` chưa làm danh mục web thay đổi.
Sửa `.blend` cũng chưa làm GLB mà trang đang tải thay đổi.

Sau khi xuất bản dựng mới, từ thư mục `text-to-sign/` có thể đồng bộ bằng:

```bash
cp ../avatar-ky-hieu/actions-5-tu/SignAvatar_5Signs.glb public/static/models/SignAvatar_5Signs.glb
cp ../avatar-ky-hieu/actions-5-tu/signs.json data/signs.json
```

Các lệnh trên thay bản tài nguyên trong ứng dụng. Sau đó khởi động lại Flask
để nạp danh mục mới và tải lại trang để nạp JavaScript/GLB mới.
Các gói ZIP đã tạo cũng là bản đóng gói tại một thời điểm, không tự thay đổi
khi bạn sửa mã nguồn hoặc thêm tài liệu.

## 9. Muốn sửa chức năng nào thì mở file nào?

- Thay chữ, thêm nút hoặc thay bố cục HTML: `templates/index.html`.
- Thay màu, kích thước, bố cục trên màn hình nhỏ: `public/static/css/style.css`.
- Thay xử lý form, gọi API, thông báo, phần hiển thị gloss: `public/static/js/main.js`.
- Thay cách chuẩn hóa/tách văn bản: `services/text_processor.py`.
- Thay cách tìm ký hiệu, xử lý cụm nhiều từ hoặc phần chưa biết: `services/sign_mapper.py`.
- Thêm từ/cách gọi trong danh mục: `data/signs.json`, với clip thực sự có trong GLB.
- Thay API, giới hạn request hoặc cổng chạy: `app.py`.
- Thay camera, ánh sáng, góc nhìn hoặc cách nạp GLB: `public/static/js/avatar.js`.
- Thay thứ tự phát, tốc độ, tạm dừng hoặc cách chuyển clip: `public/static/js/player.js`.
- Thay hình dáng nhân vật/bộ xương: `../avatar-ky-hieu/create_avatar.py` hoặc sửa Blender.
- Thay vị trí tay, hình ngón hoặc thời gian một ký hiệu: `../avatar-ky-hieu/actions-5-tu/create_five_actions.py`
  hoặc chỉnh Action trong Blender rồi xuất lại GLB.

Đổi một chuỗi tên trong JSON không tự tạo ra chuyển động mới. Khi thêm ký hiệu,
cần có Action/clip tương ứng, bản ghi ánh xạ và bộ tài nguyên đã được đồng bộ.

## 10. Chạy ứng dụng và kiểm tra

Từ thư mục `text-to-sign/`, nếu Python hiện tại đã có Flask:

```bash
python3 app.py
```

Mở `http://127.0.0.1:5055`. Có thể đổi cổng bằng `python3 app.py --port 5056`.
Nhấn Ctrl+C trong Terminal để dừng máy chủ.

Nếu cần môi trường riêng:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Kiểm tra ứng dụng:

```bash
python3 -m unittest discover -s tests -v
node --test tests/player.test.js
```

Phần web cần Python có Flask và trình duyệt hỗ trợ WebGL. Node dùng cho bài
kiểm tra JavaScript. Các script dùng `bpy` chạy bằng Blender; `assemble_preview.py`
dùng Python có Pillow. Blender không cần chạy khi người dùng nhập từ trên trang.

## 11. Thứ tự đọc code để hiểu dự án

1. `data/signs.json`: xem dữ liệu nối đầu vào với gloss và clip.
2. `services/text_processor.py`: xem đầu vào được chuẩn hóa như thế nào.
3. `services/sign_mapper.py`: theo dõi cách lập chuỗi ký hiệu và phát hiện phần thiếu.
4. `app.py`: xem cách các hàm đó trở thành API cho trình duyệt.
5. `templates/index.html` và `public/static/js/main.js`: theo dõi thao tác nhập/gửi/nhận.
6. `public/static/js/avatar.js` và `public/static/js/player.js`: xem tải mô hình và phát clip.
7. `../avatar-ky-hieu/create_avatar.py`: xem cách hình người và bộ xương được tạo.
8. `../avatar-ky-hieu/actions-5-tu/create_five_actions.py`: xem pose được tính và lưu thành Action.
