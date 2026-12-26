"""Tách đoạn văn thành các câu cho bản prototype.

Không thay thế bộ tách câu chuyên sâu; giữ dấu kết thúc để nhận diện kiểu câu.
"""
import re


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?…])\s+")


def split_sentences(paragraph: str) -> list[str]:
    paragraph = paragraph.strip()
    if not paragraph:
        return []
    return [part.strip() for part in _SENTENCE_BOUNDARY.split(paragraph) if part.strip()]
