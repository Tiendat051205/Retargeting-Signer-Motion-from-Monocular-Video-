# Text → Gloss NLP pipeline

Project này là bước NLP đứng trước `Gloss → Pose → Avatar`. Nó hiện làm được:

```text
Đoạn văn → tách câu → chuẩn hóa → tokenize tiếng Việt → POS tagging → JSON
```

Nó **chưa tự dịch sang ngôn ngữ ký hiệu**. `gloss_planner.py` là điểm sẽ thêm
semantic frame và luật/mô hình `Text → Gloss` sau khi có dữ liệu VSL đã thẩm định.

## Cấu trúc

```text
text-to-gloss-nlp/
├── services/
│   ├── normalization.py      Chuẩn hóa Unicode, khoảng trắng, chữ thường
│   ├── sentence_splitter.py  Đoạn văn → danh sách câu
│   ├── vietnamese_nlp.py     Underthesea tokenizer + POS tagger
│   ├── analyzer.py           Ghép các bước thành JSON
│   ├── gloss_planner.py      Chỗ mở rộng semantic frame/gloss
│   └── cli.py                Chạy từ Terminal
├── tools/
│   └── crawl_vimeo.py        Lấy URL Vimeo từ trang danh sách/trang từ và tải bằng yt-dlp
├── docs/
│   └── text-to-gloss-nlp-flow.drawio  Sơ đồ khối editable trên diagrams.net
├── data/pos_labels.md        Ý nghĩa các nhãn POS
└── tests/test_pipeline.py    Kiểm tra pipeline
```

Mở [sơ đồ khối](docs/text-to-gloss-nlp-flow.drawio) bằng diagrams.net / draw.io
để xem và chỉnh sửa. File có hai tab: pipeline NLP và luồng video → Blender 3D.

## Chạy

```bash
cd "/Users/macbookair/Documents/ChatGPT/Đồ án/text-to-gloss-nlp"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m services.cli "Ngày mai tôi đến trường. Tôi dùng điện thoại ở Hà Nội."
```

## Crawl video Vimeo từ từ điển ký hiệu

`tools/crawl_vimeo.py` tự đọc các trang phân trang của một trang danh sách, theo
các liên kết `/tu-ngu/`, rồi lấy URL Vimeo từ iframe của từng trang từ. Không
cần mở Inspect thủ công. Nếu đưa vào một URL chi tiết `/tu-ngu/...`, công cụ chỉ
quét video trên trang đó.

Chỉ quét và lưu danh sách URL:

```bash
python tools/crawl_vimeo.py \
  "https://tudienngonngukyhieu.com/ngon-ngu-ky-hieu-theo-tu" \
  --output-dir downloads/tu-vung
```

Quét rồi tải toàn bộ video tìm thấy bằng `yt-dlp`:

```bash
python -m pip install yt-dlp
python tools/crawl_vimeo.py \
  "https://tudienngonngukyhieu.com/ngon-ngu-ky-hieu-theo-tu" \
  --output-dir downloads/tu-vung \
  --download
```

### Truyền video thẳng lên Google Drive

`yt-dlp` lấy URL các luồng hình/tiếng, `ffmpeg` ghép chúng ra stdout, rồi
`rclone rcat` truyền kết quả lên Drive. Video hoàn chỉnh không được lưu thành
tệp trên ổ cứng máy. Cần cài `ffmpeg` và `rclone`; chạy `rclone config` để tạo
remote Google Drive tên `gdrive`, bằng tài khoản có quyền ghi vào thư mục đích.
Folder ID chính là đoạn cuối của link Drive.

```bash
brew install ffmpeg rclone
rclone config
```

```bash
python tools/crawl_vimeo.py \
  "https://tudienngonngukyhieu.com/ngon-ngu-ky-hieu-theo-tu" \
  --output-dir downloads/tu-vung \
  --rclone-remote gdrive \
  --drive-folder-id 1JswocF-BLiVTyd41ojjkLTbtwjbQWZ1Z
```

Nếu đã có `vimeo_urls.txt`, dùng lại danh sách đó để bỏ qua bước crawl:

```bash
python tools/crawl_vimeo.py \
  "https://tudienngonngukyhieu.com/ngon-ngu-ky-hieu-theo-tu" \
  --output-dir downloads/tu-vung \
  --reuse-url-file downloads/tu-vung/vimeo_urls.txt \
  --rclone-remote gdrive \
  --drive-folder-id 1JswocF-BLiVTyd41ojjkLTbtwjbQWZ1Z
```

Các ID có trong `drive_uploaded.txt` sẽ được bỏ qua; video chưa tải lên thành
công sẽ được thử lại.

Ở chế độ này, URL Vimeo và danh sách ID đã tải lên vẫn được lưu trong
`--output-dir`; nội dung video được truyền qua máy bằng pipe và tải lên Drive,
không được lưu thành video local. Nếu đường truyền gián đoạn, `rclone rcat`
không thể khởi động lại luồng đã mất; chạy lại công cụ để thử lại video lỗi.

Với một từ riêng lẻ, ví dụ `bảng`, truyền URL chi tiết:

```bash
python tools/crawl_vimeo.py \
  "https://tudienngonngukyhieu.com/tu-ngu/bang-58" \
  --output-dir downloads/bang
```

Các URL được ghi vào `vimeo_urls.txt`. Khi dùng `--download`, video tải xuống và
lịch sử tải nằm trong thư mục `--output-dir`. Có thể đặt thư mục này bên trong
thư mục Google Drive đang đồng bộ trên máy để Drive tự tải video lên.

Ví dụ token nội bộ:

```text
ngày_mai, điện_thoại, hà_nội
```

Dấu `_` giữ từ ghép thành một đơn vị để sau này tra `DIEN_THOAI`, `NGAY_MAI`.
Không thay `_` bằng khoảng trắng như project QA tham khảo, vì điều đó sẽ làm mất
ranh giới từ ghép quan trọng cho bước Text → Gloss.

## Kiểm tra

```bash
python -m unittest discover -s tests -v
```
