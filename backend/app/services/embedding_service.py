import logging
from threading import RLock
from time import perf_counter

import numpy as np

log = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self, name: str, device: str = "auto"):
        import torch
        from sentence_transformers import SentenceTransformer

        self.name = name
        self.lock = RLock()
        self.device = device if device != "auto" else (
            "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        )
        try:
            self.model = SentenceTransformer(name, device=self.device, trust_remote_code=False)
        except (RuntimeError, NotImplementedError):
            if self.device == "cpu":
                raise
            log.exception("Accelerator initialization failed, retrying on CPU")
            self.device = "cpu"
            self.model = SentenceTransformer(name, device="cpu", trust_remote_code=False)
        self.dimension = int(self.model.get_sentence_embedding_dimension())
        self.tokenizer = self.model.tokenizer
        self.token_limit = self.model.max_seq_length - self.tokenizer.num_special_tokens_to_add(pair=False)

    def count(self, text: str) -> int:
        return len(self.tokenizer.encode(text, add_special_tokens=False, truncation=False, verbose=False))

    def split(self, text: str, limit: int) -> list[str]:
        if self.count(text) <= limit:
            return [text]
        # Slice the original string at tokenizer offsets to retain punctuation and spelling.
        offsets = self.tokenizer(
            text, add_special_tokens=False, truncation=False, verbose=False, return_offsets_mapping=True
        )["offset_mapping"]
        pieces = []
        start = 0
        for index in range(limit, len(offsets), limit):
            end = offsets[index][0]
            if end > start:
                pieces.append(text[start:end].strip())
                start = end
        pieces.append(text[start:].strip())
        # A cut within a word can change its tokenization. Fall back to a
        # character cut if several tokens map to the same source offset.
        if len(pieces) == 1:
            middle = len(text) // 2
            if not middle:
                raise ValueError("A single character exceeds the embedding token budget.")
            pieces = [text[:middle].strip(), text[middle:].strip()]
        return [part for piece in pieces if piece for part in self.split(piece, limit)]

    def batch(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        if any(self.count(text) > self.token_limit for text in texts):
            raise ValueError(f"Embedding input exceeds {self.token_limit} tokens.")
        started = perf_counter()
        with self.lock:
            try:
                vectors = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
            except (RuntimeError, NotImplementedError):
                if self.device == "cpu":
                    raise
                log.exception("Embedding accelerator failed, switching to CPU")
                self.model.to("cpu")
                self.device = "cpu"
                vectors = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        vectors = np.asarray(vectors, dtype=np.float32)
        if vectors.shape != (len(texts), self.dimension) or not np.isfinite(vectors).all():
            raise ValueError("Embedding model returned invalid vectors.")
        log.info("embedding_batch count=%d device=%s duration_ms=%.2f", len(texts), self.device, (perf_counter()-started)*1000)
        return vectors

    def embed(self, text: str) -> np.ndarray:
        pieces = self.split(text, self.token_limit)
        vector = self.batch(pieces).mean(axis=0)
        return vector / max(float(np.linalg.norm(vector)), 1e-12)
