"""Chạy nhanh pipeline NLP trên Terminal."""
import argparse
import json
from pathlib import Path

from .analyzer import analyze_paragraph


def main() -> None:
    parser = argparse.ArgumentParser(description="Paragraph -> Vietnamese tokens + POS JSON")
    parser.add_argument("text", nargs="?", help="Đoạn văn cần phân tích")
    parser.add_argument("--file", type=Path, help="Đọc đoạn văn UTF-8 từ file")
    args = parser.parse_args()

    if bool(args.text) == bool(args.file):
        parser.error("Cung cấp đúng một trong hai: text hoặc --file.")

    text = args.file.read_text(encoding="utf-8") if args.file else args.text
    print(json.dumps(analyze_paragraph(text), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
