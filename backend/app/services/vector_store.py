from hashlib import sha256
from threading import RLock

from qdrant_client import QdrantClient, models


class VectorStore:
    def __init__(self, url, prefix, embedding, client=None):
        self.client = client if client is not None else QdrantClient(url=url, timeout=10, trust_env=False)
        self.lock = RLock()
        self.prefix = prefix
        signature = sha256(f"{embedding.name}:{embedding.dimension}".encode()).hexdigest()[:20]
        self.collection = f"{prefix}_{signature}"
        self.dimension = embedding.dimension

    def initialize(self):
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(self.collection, vectors_config=models.VectorParams(
                size=self.dimension, distance=models.Distance.COSINE
            ))
        config = self.client.get_collection(self.collection).config.params.vectors
        if config.size != self.dimension or config.distance != models.Distance.COSINE:
            raise ValueError("Incompatible Qdrant collection configuration.")

    @staticmethod
    def filter(document_ids):
        return models.Filter(must=[models.FieldCondition(
            key="document_id", match=models.MatchAny(any=document_ids)
        )])

    def insert(self, chunks, vectors):
        if vectors.shape != (len(chunks), self.dimension):
            raise ValueError("Qdrant insertion requires one vector of the configured dimension per chunk.")
        for start in range(0, len(chunks), 128):
            pairs = zip(chunks[start:start+128], vectors[start:start+128], strict=True)
            self.client.upsert(self.collection, wait=True, points=[
                models.PointStruct(id=chunk["id"], vector=vector.tolist(), payload=chunk)
                for chunk, vector in pairs
            ])

    def search(self, vector, document_ids, limit, threshold):
        if not document_ids:
            return []
        return self.client.query_points(
            self.collection, query=vector.tolist(), query_filter=self.filter(document_ids),
            limit=limit, score_threshold=threshold, with_payload=True,
        ).points

    def chunks(self, document_id):
        chunks = []
        offset = None
        while True:
            points, offset = self.client.scroll(self.collection, scroll_filter=self.filter([document_id]),
                                                limit=128, offset=offset, with_payload=True)
            chunks.extend(point.payload for point in points)
            if offset is None:
                return sorted(chunks, key=lambda chunk: chunk["index"])

    def delete_chunk(self, chunk_id):
        self.client.delete(self.collection, models.PointIdsList(points=[chunk_id]), wait=True)

    def delete_document(self, document_id, all_models=False):
        names = [self.collection]
        if all_models:
            names = [item.name for item in self.client.get_collections().collections
                     if item.name.startswith(self.prefix + "_")]
        for name in names:
            self.client.delete(name, models.FilterSelector(filter=self.filter([document_id])), wait=True)

    def stats(self):
        return {"collection": self.collection, "dimension": self.dimension,
                "points": self.client.count(self.collection, exact=True).count}
