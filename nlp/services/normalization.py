"""Chuẩn hóa văn bản trước khi phân tích tiếng Việt."""
import re
import unicodedata


def normalize_text(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("text phải là chuỗi.")
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", text).strip().casefold()
