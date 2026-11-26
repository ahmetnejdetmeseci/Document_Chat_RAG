from time import perf_counter

from .retrieval_service import estimated_tokens


class RagService:
    def __init__(self, retrieval, prompt, ollama):
        self.retrieval = retrieval
        self.prompt = prompt
        self.ollama = ollama

    def prepare(self, request, options, ids, history, preview_chunks=None):
        _, base = self.prompt.build(request.question, [], rag=request.rag)
        budget = options.context_length - options.max_generation_tokens
        # Reserve chat-template overhead and count source records before including them.
        budget -= sum(estimated_tokens(item["content"]) + 24 for item in base) + 64
        if budget < 0:
            raise ValueError("The question exceeds the selected context budget.")
        memory = []
        for end in range(len(history), 1, -2):
            turn = history[end-2:end]
            cost = sum(estimated_tokens(item["content"]) + 24 for item in turn)
            if cost > budget // 2:
                break
            budget -= cost
            memory[0:0] = turn
        result = self.retrieval.retrieve(request.question, ids, options.top_k,
                                         options.min_similarity, budget, preview_chunks) if request.rag else {
            "sources": [], "embedding_dimension": None, "retrieval_ms": 0,
        }
        result["context"], result["prompt"] = self.prompt.build(request.question, result["sources"], memory, request.rag)
        return result

    async def events(self, result, options):
        yield "retrieval", result.copy()
        started = perf_counter()
        parts = []
        async for token in self.ollama.stream(result["prompt"], options):
            parts.append(token)
            yield "token", {"text": token}
        answer, citations = self.prompt.validate("".join(parts), result["sources"])
        yield "done", {**result, "answer": answer, "citations": citations,
                       "generation_ms": (perf_counter()-started)*1000}
