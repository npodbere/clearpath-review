"""Text cleanup for matching, with a map back to the original characters.

Rules match against a normalized copy (straight quotes, plain spaces and dashes, no invisible
characters), but highlights must land on the characters the person actually wrote. So every
normalized character remembers its index in the original.
"""

from dataclasses import dataclass

# Invisible characters that can hide a phrase from a naive check ("guaran​teed").
INVISIBLE = {
    "­",  # soft hyphen
    "​",  # zero-width space
    "‌",  # zero-width non-joiner
    "‍",  # zero-width joiner
    "⁠",  # word joiner
    "﻿",  # zero-width no-break space / BOM
}
REPLACEMENTS = {
    "‘": "'", "’": "'", "‚": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    "％": "%", "＄": "$",
}


@dataclass(frozen=True)
class Normalized:
    text: str
    # positions[i] is the index in the original copy of normalized character i.
    positions: tuple[int, ...]

    def original_span(self, start: int, end: int) -> tuple[int, int]:
        """The original [start, end) for normalized [start, end). Invisible characters inside the
        span are included (they're part of what was written); trailing ones are not."""
        return self.positions[start], self.positions[end - 1] + 1


def normalize(copy: str) -> Normalized:
    chars: list[str] = []
    positions: list[int] = []
    for i, ch in enumerate(copy):
        if ch in INVISIBLE:
            continue
        ch = REPLACEMENTS.get(ch, ch)
        if ch.isspace():
            # Runs of whitespace become one character: a newline if the run had one (it ends a
            # sentence), otherwise a space.
            ws = "\n" if ch in "\n\r  " else " "
            if chars and chars[-1] in " \n":
                if ws == "\n":
                    chars[-1] = "\n"
                continue
            ch = ws
        chars.append(ch)
        positions.append(i)
    return Normalized("".join(chars), tuple(positions))
