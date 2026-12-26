"""Điểm mở rộng tiếp theo: POS/token -> semantic frame -> gloss plan.

Chưa tự dịch sang ngôn ngữ ký hiệu. Nhãn POS chỉ là bằng chứng đầu vào; phần
chọn gloss và thứ tự phải dùng luật đã được người dùng VSL thẩm định hoặc mô
hình được huấn luyện trên dữ liệu Việt–VSL song song.
"""


def build_gloss_draft(sentence_analysis: dict) -> dict:
    return {
        "sentence_index": sentence_analysis["sentence_index"],
        "status": "needs_semantic_rules",
        "tokens": sentence_analysis["tokens"],
        "gloss_plan": [],
    }
