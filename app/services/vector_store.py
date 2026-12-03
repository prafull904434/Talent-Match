"""Hybrid retrieval: dense vectors (cosine) + BM25 keywords, fused into one score.

Chunks and embeddings live in the main database (table `chunks`). An in-memory index per owner type
(candidate / job / company) is rebuilt lazily when chunks change. This handles tens of thousands of
chunks comfortably; beyond that, move the vectors to pgvector/Qdrant behind the same `search` API.
"""
import re
import threading
from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Chunk
from app.services.chunker import chunk_text
from app.services.embeddings import get_embedder
from app.services.taxonomy import normalize_text_for_embedding

DENSE_WEIGHT = 0.65
KEYWORD_WEIGHT = 0.35
_TOKEN = re.compile(r"[a-z0-9+#]+(?:\.[a-z0-9]+)?")


def _tokenize(text: str) -> list[str]:
    return _TOKEN.findall(normalize_text_for_embedding(text))


@dataclass
class ChunkHit:
    chunk_id: int
    owner_id: int
    section: str
    text: str
    score: float
    dense: float
    keyword: float


@dataclass
class OwnerHit:
    owner_id: int
    score: float
    chunks: list[ChunkHit] = field(default_factory=list)


@dataclass
class _Index:
    signature: tuple
    chunk_ids: np.ndarray
    owner_ids: np.ndarray
    sections: list[str]
    texts: list[str]
    matrix: np.ndarray
    bm25: BM25Okapi | None


_indexes: dict[str, _Index] = {}
_lock = threading.Lock()


def index_document(db: Session, owner_type: str, owner_id: int, text: str,
                   extra_chunks: list[tuple[str, str]] | None = None) -> int:
    """(Re)index one document: replace its chunks and embeddings. Returns the number of chunks."""
    db.execute(delete(Chunk).where(Chunk.owner_type == owner_type, Chunk.owner_id == owner_id))
    pieces = chunk_text(text) + (extra_chunks or [])
    pieces = [(s, t) for s, t in pieces if t.strip()]
    if pieces:
        embedder = get_embedder()
        vectors = embedder.embed([t for _, t in pieces])
        db.add_all(
            Chunk(owner_type=owner_type, owner_id=owner_id, section=s, text=t,
                  embedding=v.tobytes(), embed_model=embedder.name)
            for (s, t), v in zip(pieces, vectors)
        )
    db.commit()
    return len(pieces)


def delete_document(db: Session, owner_type: str, owner_id: int) -> None:
    db.execute(delete(Chunk).where(Chunk.owner_type == owner_type, Chunk.owner_id == owner_id))
    db.commit()


def _signature(db: Session, owner_type: str) -> tuple:
    count, max_id = db.execute(
        select(func.count(Chunk.id), func.max(Chunk.id)).where(Chunk.owner_type == owner_type)
    ).one()
    return (count, max_id, get_embedder().name)


def _build_index(db: Session, owner_type: str, signature: tuple) -> _Index:
    embedder = get_embedder()
    rows = db.execute(select(Chunk).where(Chunk.owner_type == owner_type).order_by(Chunk.id)).scalars().all()

    stale = [c for c in rows if c.embed_model != embedder.name or c.embedding is None]
    if stale:  # embedder changed (e.g. hash -> fastembed): re-embed transparently
        vectors = embedder.embed([c.text for c in stale])
        for c, v in zip(stale, vectors):
            c.embedding, c.embed_model = v.tobytes(), embedder.name
        db.commit()

    matrix = (np.vstack([np.frombuffer(c.embedding, dtype=np.float32) for c in rows])
              if rows else np.zeros((0, embedder.dim), dtype=np.float32))
    tokenized = [_tokenize(c.text) for c in rows]
    return _Index(
        signature=signature,
        chunk_ids=np.array([c.id for c in rows], dtype=np.int64),
        owner_ids=np.array([c.owner_id for c in rows], dtype=np.int64),
        sections=[c.section for c in rows],
        texts=[c.text for c in rows],
        matrix=matrix,
        bm25=BM25Okapi(tokenized) if rows and any(tokenized) else None,
    )


def _get_index(db: Session, owner_type: str) -> _Index:
    sig = _signature(db, owner_type)
    with _lock:
        idx = _indexes.get(owner_type)
        if idx is None or idx.signature != sig:
            idx = _build_index(db, owner_type, sig)
            _indexes[owner_type] = idx
        return idx


def search_chunks(db: Session, owner_type: str, query: str, top_n: int = 20,
                  owner_ids: set[int] | None = None) -> list[ChunkHit]:
    idx = _get_index(db, owner_type)
    if len(idx.chunk_ids) == 0 or not query.strip():
        return []

    q = get_embedder().embed([query])[0]
    dense = np.clip(idx.matrix @ q, 0.0, 1.0)

    keyword = np.zeros(len(idx.chunk_ids), dtype=np.float32)
    if idx.bm25 is not None:
        raw = np.asarray(idx.bm25.get_scores(_tokenize(query)), dtype=np.float32)
        raw = np.clip(raw, 0.0, None)
        if raw.max() > 0:
            keyword = raw / raw.max()

    fused = DENSE_WEIGHT * dense + KEYWORD_WEIGHT * keyword
    mask = np.ones(len(fused), dtype=bool)
    if owner_ids is not None:
        mask = np.isin(idx.owner_ids, np.fromiter(owner_ids, dtype=np.int64, count=len(owner_ids)))
    candidates = np.where(mask)[0]
    if candidates.size == 0:
        return []
    order = candidates[np.argsort(-fused[candidates])][:top_n]
    return [
        ChunkHit(int(idx.chunk_ids[i]), int(idx.owner_ids[i]), idx.sections[i], idx.texts[i],
                 float(fused[i]), float(dense[i]), float(keyword[i]))
        for i in order
    ]


def search_owners(db: Session, owner_type: str, query: str, top_n: int = 50,
                  owner_ids: set[int] | None = None, chunks_per_owner: int = 3) -> list[OwnerHit]:
    """Rank whole documents (e.g. candidates) by their best-matching chunks."""
    hits = search_chunks(db, owner_type, query, top_n=max(top_n * 6, 60), owner_ids=owner_ids)
    grouped: dict[int, list[ChunkHit]] = {}
    for h in hits:
        lst = grouped.setdefault(h.owner_id, [])
        if len(lst) < chunks_per_owner:
            lst.append(h)
    weights = [1.0, 0.5, 0.25]
    owners = []
    for owner_id, chs in grouped.items():
        score = sum(w * c.score for w, c in zip(weights, chs)) / sum(weights[: len(chs)])
        # blend top chunk and average so one lucky chunk doesn't dominate
        owners.append(OwnerHit(owner_id, 0.6 * chs[0].score + 0.4 * score, chs))
    owners.sort(key=lambda o: -o.score)
    return owners[:top_n]
