"""Tokenizer và POS tagger tiếng Việt dựa trên Underthesea.

Token nội bộ dùng dấu gạch dưới: `điện_thoại`, `ngày_mai`. Nhờ đó một từ ghép
không bị tách thành nhiều mục khi tra từ điển Gloss.
"""
from underthesea import pos_tag, word_tokenize

from .normalization import normalize_text


def tokenize(text: str) -> list[str]:
    normalized = normalize_text(text)
    if not normalized:
        return []
    return word_tokenize(normalized, format="text").split()


def tokenize_and_tag_pos(text: str) -> list[dict[str, str | int]]:
    """Trả token đã phân đoạn kèm nhãn POS.

    Underthesea biểu diễn từ ghép trong POS bằng khoảng trắng, còn tokenizer
    `format='text'` dùng dấu `_`; chuyển hai kết quả về cùng dạng `_`.
    """
    normalized = normalize_text(text)
    if not normalized:
        return []

    tagged = pos_tag(normalized)
    return [
        {
            "index": index,
            "token": word.replace(" ", "_"),
            "display": word,
            "pos": tag,
        }
        for index, (word, tag) in enumerate(tagged)
    ]
