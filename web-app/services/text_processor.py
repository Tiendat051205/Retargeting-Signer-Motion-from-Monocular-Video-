"""Preserve Vietnamese spelling and phrase boundaries during lookup."""
from dataclasses import dataclass
import re
import unicodedata

MAX_TEXT_LENGTH = 500
SEPARATORS = frozenset(',;.!?:')
TOKEN_PATTERN = re.compile(r'\w+|[^\w\s]', re.UNICODE)


@dataclass(frozen=True)
class Token:
    value: str
    start: int
    end: int

    @property
    def is_separator(self) -> bool:
        return self.value in SEPARATORS


def normalize_text(text: str) -> str:
    """NFC makes precomposed and decomposed Vietnamese input equivalent."""
    return ' '.join(unicodedata.normalize('NFC', text).casefold().split())


def tokenize(text: str) -> list[Token]:
    return [Token(m.group(), m.start(), m.end()) for m in TOKEN_PATTERN.finditer(text)]
