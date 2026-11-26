from time import perf_counter


def estimated_tokens(text: str) -> int:
    # Ollama does not expose a tokenizer endpoint. UTF-8 bytes provide a conservative budget.
    return len(text.encode("utf-8"))


class RetrievalService:
    def __init__(self, embeddings, store):
        self.embeddings = embeddings
        self.store = store

    def retrieve(self, question, document_ids, top_k=5, threshold=0.3, budget=4000, preview_chunks=None):
        from .prompt_builder import format_source

        started = perf_counter()
        vector = self.embeddings.embed(question)
        if preview_chunks is None:
            candidates = [(point.payload, point.score) for point in self.store.search(
                vector, document_ids, top_k * 5, threshold
            )]
        else:
            from sklearn.metrics.pairwise import cosine_similarity

            texts = [chunk["text"] for chunk in preview_chunks]
            similarities = cosine_similarity(vector[None, :], self.embeddings.batch(texts))[0] if texts else []
            candidates = [(chunk, float(score)) for chunk, score in zip(preview_chunks, similarities) if score >= threshold]
            candidates.sort(key=lambda item: item[1], reverse=True)
        sources = []
        seen = []
        for chunk, score in candidates:
            words = set(chunk["text"].casefold().split())
            if any(len(words & previous) / max(1, len(words | previous)) >= 0.85 for previous in seen):
                continue
            rank = len(sources)+1
            source = {**chunk, "score": score, "rank": rank, "source_id": f"S{rank}"}
            cost = estimated_tokens(format_source(source)) + 2
            if cost > budget:
                continue
            sources.append(source)
            seen.append(words)
            budget -= cost
            if len(sources) == top_k:
                break
        return {"sources": sources, "embedding_dimension": len(vector), "retrieval_ms": (perf_counter()-started)*1000}
