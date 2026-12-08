"""Word-window chunking with overlap."""
from __future__ import annotations


def chunk_text(text: str, size_words: int = 120, overlap_words: int = 30) -> list[str]:
    if size_words <= 0 or not 0 <= overlap_words < size_words:
        raise ValueError("require size_words > 0 and 0 <= overlap_words < size_words")
    words = text.split()
    if not words:
        return []
    step = size_words - overlap_words
    chunks: list[str] = []
    for start in range(0, len(words), step):
        window = words[start : start + size_words]
        chunks.append(" ".join(window))
        if start + size_words >= len(words):
            break
    return chunks
