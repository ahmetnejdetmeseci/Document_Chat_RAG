from dataclasses import replace

from .semantic_chunker import SemanticChunker


class FixedChunker(SemanticChunker):
    def split(self, sentences, options, document_id=""):
        return super().split(sentences, replace(options, strategy="fixed_size"), document_id)
