import logging
from dataclasses import asdict
from time import perf_counter

from ..models import Document
from ..schemas import ChunkSettings
from .document_parser import PARSERS, Page
from .fixed_chunker import FixedChunker
from .semantic_chunker import SemanticChunker
from .sentence_splitter import split_sentences

log = logging.getLogger(__name__)
ACTIVE = {"pending", "extracting", "chunking", "embedding", "indexing"}


class IngestionService:
    def __init__(self, db, directory, embeddings, vectors):
        self.db = db
        self.directory = directory
        self.embeddings = embeddings
        self.vectors = vectors

    def path(self, document):
        return self.directory / (document.id + document.file_type)

    def preview(self, document_id, pages, settings):
        sentences = split_sentences([Page(**page) for page in pages])
        chunker = FixedChunker if settings.strategy == "fixed_size" else SemanticChunker
        return chunker(self.embeddings).split(sentences, settings.options(), document_id).as_dict()

    @staticmethod
    def update(session, document, **values):
        for key, value in values.items():
            setattr(document, key, value)
        session.commit()

    def process(self, document_id):
        started = perf_counter()
        with self.db() as session:
            document = session.get(Document, document_id)
            if document is None or document.status != "pending":
                return
            update = lambda **values: self.update(session, document, **values)
            try:
                update(status="extracting", error=None, chunk_count=0)
                pages = PARSERS[document.file_type](self.path(document))
                ocr_pages = [page.number for page in pages if page.number and not page.text]
                update(status="chunking", pages=[asdict(page) for page in pages],
                       page_count=len(pages) if document.file_type == ".pdf" else None, ocr_pages=ocr_pages)
                if not any(page.text for page in pages):
                    raise ValueError("Document contains no extractable text." + (" OCR may be required." if ocr_pages else ""))
                result = self.preview(document.id, document.pages, ChunkSettings.model_validate(document.chunking))
                chunks = [{**chunk, "document_name": document.filename} for chunk in result["chunks"]]
                update(status="embedding")
                vectors = self.embeddings.batch([chunk["text"] for chunk in chunks])
                update(status="indexing")
                with self.vectors.lock:
                    self.vectors.delete_document(document.id, all_models=True)
                    self.vectors.insert(chunks, vectors)
                    update(status="ready", chunk_count=len(chunks), embedding_model=self.embeddings.name,
                           embedding_dimension=self.embeddings.dimension, duration_ms=(perf_counter()-started)*1000)
            except Exception as error:
                log.exception("ingestion_failed document_id=%s", document_id)
                session.rollback()
                update(status="failed", error=str(error), duration_ms=(perf_counter()-started)*1000)

    def recover(self):
        pending = []
        with self.db() as session:
            for document in session.query(Document).all():
                if document.status in ACTIVE:
                    document.status = "pending"
                    pending.append(document.id)
            session.commit()
        return pending
