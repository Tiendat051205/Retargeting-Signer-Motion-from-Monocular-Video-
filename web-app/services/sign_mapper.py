"""A controlled sign lexicon, not a general sentence translation model.

The interface can later be backed by a validated text-to-gloss model while the
web player continues to consume the same ordered `sequence` of clip names.
"""
import json
from pathlib import Path
from .text_processor import normalize_text, tokenize


class SignMapper:
    def __init__(self, dictionary_path: str | Path):
        data = json.loads(Path(dictionary_path).read_text(encoding='utf-8'))
        if not isinstance(data, list) or not data:
            raise ValueError('The sign dictionary must be a nonempty list.')
        self.signs = []
        self._phrases = {}
        for row in data:
            if not isinstance(row, dict) or any(
                not isinstance(row.get(key), str) or not row[key].strip()
                for key in ('input', 'gloss', 'clip')
            ):
                raise ValueError('Every sign needs input, gloss and clip strings.')
            aliases = row.get('aliases', [])
            if not isinstance(aliases, list) or any(not isinstance(a, str) for a in aliases):
                raise ValueError('aliases must be a list of strings.')
            sign = dict(row)
            sign['input'] = normalize_text(sign['input'])
            self.signs.append(sign)
            for name in [sign['input'], *aliases]:
                tokens = tokenize(normalize_text(name))
                if not tokens or any(t.is_separator for t in tokens):
                    raise ValueError('A dictionary phrase cannot contain delimiters.')
                phrase = tuple(t.value for t in tokens)
                existing = self._phrases.get(phrase)
                if existing is not None and existing['clip'] != sign['clip']:
                    raise ValueError(f'Ambiguous dictionary phrase: {name}')
                self._phrases[phrase] = sign
        self._lengths = sorted({len(p) for p in self._phrases}, reverse=True)

    def translate(self, text: str) -> dict:
        normalized = normalize_text(text)
        tokens = tokenize(normalized)
        sequence, unknown = [], []
        unknown_start = unknown_end = None

        def flush_unknown():
            nonlocal unknown_start, unknown_end
            if unknown_start is not None:
                unknown.append(normalized[unknown_start:unknown_end])
                unknown_start = unknown_end = None

        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token.is_separator:
                flush_unknown()
                index += 1
                continue
            match = None
            for size in self._lengths:
                chunk = tokens[index:index+size]
                if len(chunk) != size:
                    continue
                match = self._phrases.get(tuple(t.value for t in chunk))
                if match is not None:
                    break
            if match is not None:
                flush_unknown()
                sequence.append({
                    'input': match['input'], 'gloss': match['gloss'],
                    'clip': match['clip'], 'review_status': match.get('review_status', 'draft'),
                })
                index += size
            else:
                if unknown_start is None:
                    unknown_start = token.start
                unknown_end = token.end
                index += 1
        flush_unknown()
        playable = bool(sequence) and not unknown
        return {
            'normalized_text': normalized,
            'status': 'ok' if playable else 'unsupported',
            'playable': playable,
            'sequence': sequence,
            'unknown': unknown,
        }
