from dataclasses import asdict, dataclass
from uuid import uuid4

import numpy as np

from .sentence_splitter import Sentence


@dataclass(frozen=True)
class ChunkOptions:
    strategy: str = "semantic"
    breakpoint: str = "fixed"
    similarity_threshold: float = 0.5
    distance_percentile: float = 90
    sentence_buffer: int = 1
    min_tokens: int = 50
    max_tokens: int = 200
    overlap: int = 0


@dataclass
class ChunkPreview:
    sentences: list[Sentence]
    similarities: list[float]
    threshold: float | None
    semantic_boundaries: list[int]
    chunks: list[dict]

    def as_dict(self):
        return asdict(self)


def adjacent_cosines(vectors: np.ndarray) -> list[float]:
    norms = np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    normalized = vectors / norms
    return np.clip(np.sum(normalized[:-1] * normalized[1:], axis=1), -1, 1).tolist()


class SemanticChunker:
    def __init__(self, embeddings):
        self.embeddings = embeddings

    def split(self, sentences: list[Sentence], options: ChunkOptions, document_id: str = "") -> ChunkPreview:
        maximum = min(options.max_tokens, self.embeddings.token_limit)
        minimum = min(options.min_tokens, maximum)
        units = [
            Sentence(part, sentence.page)
            for sentence in sentences
            for part in self.embeddings.split(sentence.text, maximum)
        ]
        if any(self.embeddings.count(unit.text) > maximum for unit in units):
            raise ValueError("The tokenizer could not split a sentence within the chunk token budget.")
        similarities = []
        threshold = None
        if units and options.strategy == "semantic":
            # Average normalized vectors for oversized windows rather than dropping their tails.
            windows = [
                " ".join(unit.text for unit in units[max(0, i-options.sentence_buffer):i+options.sentence_buffer+1])
                for i in range(len(units))
            ]
            pieces = [self.embeddings.split(window, self.embeddings.token_limit) for window in windows]
            vectors = self.embeddings.batch([piece for window in pieces for piece in window])
            cursor = 0
            means = []
            for window in pieces:
                means.append(vectors[cursor:cursor+len(window)].mean(axis=0))
                cursor += len(window)
            similarities = adjacent_cosines(np.array(means))
            threshold = options.similarity_threshold
            if similarities and options.breakpoint == "percentile":
                threshold = float(1 - np.percentile(1 - np.array(similarities), options.distance_percentile))
        boundaries = [i+1 for i, score in enumerate(similarities) if threshold is not None and score < threshold - 1e-7]

        def join(start, end):
            return " ".join(unit.text for unit in units[start:end])

        spans = []
        start = 0
        pending = False
        boundary_set = set(boundaries)
        for index in range(1, len(units)):
            pending = pending or index in boundary_set
            current_size = self.embeddings.count(join(start, index))
            if self.embeddings.count(join(start, index+1)) > maximum or (pending and current_size >= minimum):
                spans.append((start, index))
                start = index
                pending = False
        if units:
            spans.append((start, len(units)))
        if len(spans) >= 2:
            previous, tail = spans[-2:]
            if self.embeddings.count(join(*tail)) < minimum:
                if self.embeddings.count(join(previous[0], tail[1])) <= maximum:
                    spans[-2:] = [(previous[0], tail[1])]
                else:
                    for cut in range(tail[0]-1, previous[0], -1):
                        sizes = (self.embeddings.count(join(previous[0], cut)), self.embeddings.count(join(cut, tail[1])))
                        if all(minimum <= size <= maximum for size in sizes):
                            spans[-2:] = [(previous[0], cut), (cut, tail[1])]
                            break
        chunks = []
        for i, (start, end) in enumerate(spans):
            original_start = start
            while i and start > spans[i-1][0] and options.overlap:
                if self.embeddings.count(join(start-1, original_start)) > options.overlap or self.embeddings.count(join(start-1, end)) > maximum:
                    break
                start -= 1
            text = join(start, end)
            score = similarities[original_start-1] if similarities and original_start else None
            chunks.append(dict(
                id=str(uuid4()), document_id=document_id, index=i, text=text,
                start_page=units[start].page, end_page=units[end-1].page,
                token_count=self.embeddings.count(text), sentence_count=end-start,
                start_sentence=start, end_sentence=end-1, boundary_similarity=score,
                boundary_distance=1-score if score is not None else None,
                embedding_model=self.embeddings.name,
            ))
        return ChunkPreview(units, similarities, threshold, boundaries, chunks)
