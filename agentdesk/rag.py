"""Policy retrieval (heading terms are weighted 3x): BM25 implemented in pure stdlib, with citations.

Policy markdown files are split into heading-level chunks. Retrieval returns
ranked chunks so the agent can ground every policy claim in a cited source
instead of inventing rules.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .models import Citation

_TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "the", "a", "an", "is", "are", "to", "of", "for", "my", "i", "me",
    "can", "do", "does", "what", "how", "please", "and", "or", "in", "on",
}


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


@dataclass
class Chunk:
    source: str
    heading: str
    text: str
    tokens: list[str]


class PolicyIndex:
    """BM25 index over policy document chunks."""

    def __init__(self, policy_dir: Path):
        self.chunks: list[Chunk] = []
        for path in sorted(Path(policy_dir).glob("*.md")):
            self.chunks.extend(self._chunk_file(path))
        self._df: Counter[str] = Counter()
        for chunk in self.chunks:
            self._df.update(set(chunk.tokens))
        self._avg_len = (
            sum(len(c.tokens) for c in self.chunks) / len(self.chunks)
            if self.chunks else 1.0
        )

    @staticmethod
    def _chunk_file(path: Path) -> list[Chunk]:
        chunks, heading, lines = [], path.stem, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                if lines:
                    text = " ".join(lines).strip()
                    if text:
                        chunks.append(Chunk(path.name, heading, text, tokenize(heading) * 3 + tokenize(text)))
                heading, lines = line[3:].strip(), []
            elif line.startswith("# "):
                continue
            elif line.strip():
                lines.append(line.strip())
        if lines:
            text = " ".join(lines).strip()
            if text:
                chunks.append(Chunk(path.name, heading, text, tokenize(heading) * 3 + tokenize(text)))
        return chunks

    def search(self, query: str, top_k: int = 3) -> list[Citation]:
        q_tokens = tokenize(query)
        if not q_tokens or not self.chunks:
            return []
        n = len(self.chunks)
        scored: list[tuple[float, Chunk]] = []
        for chunk in self.chunks:
            tf = Counter(chunk.tokens)
            score = 0.0
            for term in q_tokens:
                if term not in tf:
                    continue
                idf = math.log(1 + (n - self._df[term] + 0.5) / (self._df[term] + 0.5))
                denom = tf[term] + 1.5 * (0.25 + 0.75 * len(chunk.tokens) / self._avg_len)
                score += idf * (tf[term] * 2.5) / denom
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda s: s[0], reverse=True)
        return [
            Citation(source=c.source, heading=c.heading, snippet=c.text, score=round(s, 4))
            for s, c in scored[:top_k]
        ]
