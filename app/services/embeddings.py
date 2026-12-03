"""Text embedders.

- FastEmbedder: local ONNX model (BAAI/bge-small-en-v1.5 by default). Real semantic embeddings, no API cost.
- HashEmbedder: offline fallback using signed feature hashing over skill-normalised words, word bigrams
  and character n-grams. Needs no downloads; weaker on synonyms the taxonomy doesn't know.

Both return L2-normalised float32 vectors, so cosine similarity is a dot product.
"""
import logging
import re
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np

from app.config import get_settings
from app.services.taxonomy import normalize_text_for_embedding

log = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> np.ndarray: ...


def _l2_normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (m / norms).astype(np.float32)


class HashEmbedder:
    _TOKEN = re.compile(r"[a-z0-9+#./]+")
    _STOP = frozenset(
        "a an the and or of to in on for with at by from as is are was were be been this that it its "
        "we you our your will can have has had i my me us they their them who what which".split()
    )

    def __init__(self, dim: int = 1024):
        self.dim = dim
        self.name = f"hash-{dim}"

    def _features(self, text: str) -> dict[str, float]:
        tokens = [t.strip("./") for t in self._TOKEN.findall(normalize_text_for_embedding(text))]
        tokens = [t for t in tokens if t and t not in self._STOP]
        feats: dict[str, float] = {}
        for tok in tokens:
            feats["w:" + tok] = feats.get("w:" + tok, 0.0) + 1.0
            if len(tok) > 4:  # character n-grams give some robustness to morphology/typos
                padded = f"<{tok}>"
                for i in range(len(padded) - 3):
                    g = "c:" + padded[i:i + 4]
                    feats[g] = feats.get(g, 0.0) + 0.25
        for a, b in zip(tokens, tokens[1:]):
            key = f"b:{a}_{b}"
            feats[key] = feats.get(key, 0.0) + 0.5
        return feats

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for feat, weight in self._features(text).items():
                h = zlib.crc32(feat.encode())
                sign = 1.0 if (h >> 31) & 1 else -1.0
                out[row, h % self.dim] += sign * (1.0 + np.log(weight)) if weight >= 1 else sign * weight
        return _l2_normalize(out)


class FastEmbedder:
    def __init__(self, model_name: str, cache_dir: str, local_files_only: bool):
        from fastembed import TextEmbedding

        kwargs = {"local_files_only": True} if local_files_only else {}
        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir, **kwargs)
        self.name = f"fastembed:{model_name}"
        self.dim = int(self.embed(["probe"]).shape[1])

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, getattr(self, "dim", 384)), dtype=np.float32)
        vectors = np.array(list(self._model.embed(texts, batch_size=32)), dtype=np.float32)
        return _l2_normalize(vectors)


@lru_cache
def get_embedder() -> Embedder:
    settings = get_settings()
    provider = settings.embedding_provider
    if provider == "hash":
        return HashEmbedder()
    if provider == "fastembed":
        return FastEmbedder(settings.embedding_model, settings.model_cache_dir, local_files_only=False)
    # auto: use fastembed only if the model is already on disk (no slow download attempts at startup,
    # and no empty cache folder created when it isn't)
    cache = Path(settings.model_cache_dir)
    if not cache.is_dir() or not any(cache.iterdir()):
        log.info("No local embedding model in %s; using offline HashEmbedder.", cache)
        return HashEmbedder()
    try:
        return FastEmbedder(settings.embedding_model, settings.model_cache_dir, local_files_only=True)
    except Exception as exc:  # noqa: BLE001 - any load failure means "fall back"
        log.warning(
            "fastembed model %s not available locally (%s). Using offline HashEmbedder. "
            "Set EMBEDDING_PROVIDER=fastembed to download it.",
            settings.embedding_model, type(exc).__name__,
        )
        return HashEmbedder()
