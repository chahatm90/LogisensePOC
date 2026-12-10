"""SOP retrieval (the "R" in RAG).

Local phase: simple keyword scoring over the markdown files in backend/sops.
Cloud phase: replace `search_sops` with an Azure AI Search vector query
(text-embedding-3-large); the function signature stays the same.
"""
import re
from dataclasses import dataclass

from .config import settings

STOPWORDS = set("a an and are as at be by for from has have if in into is it of on or than that the then this to was were what when which with within".split())


@dataclass
class SopChunk:
    document: str
    section: str
    text: str


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 1]


def load_chunks() -> list[SopChunk]:
    chunks: list[SopChunk] = []
    for path in sorted(settings.sop_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title_match = re.search(r"^#\s+(.+)$", text, re.M)
        title = title_match.group(1).strip() if title_match else path.stem
        for part in re.split(r"^##\s+", text, flags=re.M)[1:]:
            heading, _, body = part.partition("\n")
            chunks.append(SopChunk(document=title, section=heading.strip(), text=body.strip()))
    return chunks


def search_sops(query: str, top: int = 3) -> list[dict]:
    q = set(_tokens(query))
    scored = []
    for chunk in load_chunks():
        words = _tokens(chunk.section + " " + chunk.text)
        score = sum(1 for w in words if w in q) + 2 * sum(1 for w in _tokens(chunk.section) if w in q)
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {"document": c.document, "section": c.section, "text": c.text, "score": s}
        for s, c in scored[:top]
    ]
