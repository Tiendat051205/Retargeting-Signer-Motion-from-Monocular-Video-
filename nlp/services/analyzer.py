"""Kết nối tách câu, tokenizer và POS thành JSON có thể dùng cho bước Gloss."""
from .normalization import normalize_text
from .sentence_splitter import split_sentences
from .vietnamese_nlp import tokenize_and_tag_pos


def sentence_type(sentence: str) -> str:
    stripped = sentence.rstrip()
    if stripped.endswith("?"):
        return "question"
    if stripped.endswith("!"):
        return "exclamation"
    return "statement"


def analyze_sentence(sentence: str, index: int) -> dict:
    return {
        "sentence_index": index,
        "source": sentence,
        "normalized": normalize_text(sentence),
        "sentence_type": sentence_type(sentence),
        "tokens": tokenize_and_tag_pos(sentence),
    }


def analyze_paragraph(paragraph: str) -> dict:
    sentences = split_sentences(paragraph)
    return {
        "source": paragraph,
        "sentences": [analyze_sentence(sentence, index) for index, sentence in enumerate(sentences)],
    }
