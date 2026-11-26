import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from fastapi.responses import JSONResponse

from .api import chat, documents
from .config import Config
from .db import open_database
from .repositories import Repository
from .schemas import Settings
from .services.embedding_service import EmbeddingService
from .services.ingestion_service import IngestionService
from .services.ollama_service import OllamaError, OllamaService
from .services.prompt_builder import PromptBuilder
from .services.rag_service import RagService
from .services.retrieval_service import RetrievalService
from .services.vector_store import VectorStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger(__name__)


@dataclass
class Runtime:
    config: Config
    db: object
    embeddings: object
    vectors: VectorStore
    ingestion: IngestionService
    rag: RagService
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    chatting: set = field(default_factory=set)
    deleting: set = field(default_factory=set)

    def enqueue(self, document_id):
        self.queue.put_nowait(document_id)

    async def process_jobs(self):
        while True:
            identifier = await self.queue.get()
            try:
                await asyncio.to_thread(self.ingestion.process, identifier)
            except Exception:
                log.exception("job_failed document_id=%s", identifier)
            finally:
                self.queue.task_done()


def create_app(config=None, *, embedding_factory=EmbeddingService, vector_client=None, ollama=None):
    config = config or Config()

    @asynccontextmanager
    async def lifespan(app):
        directory = config.data_dir.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        files = directory / "uploads"
        files.mkdir(exist_ok=True)
        db = open_database(directory / "docuchat.sqlite3")
        embeddings = await asyncio.to_thread(embedding_factory, config.embedding_model, config.embedding_device)
        vectors = VectorStore(config.qdrant_url, config.qdrant_collection, embeddings, vector_client)
        for attempt in range(10):
            try:
                await asyncio.to_thread(vectors.initialize)
                break
            except Exception:
                if attempt == 9:
                    raise
                await asyncio.sleep(2)
        inference = ollama or OllamaService(config.ollama_url, config.ollama_model, config.ollama_timeout)
        ingestion = IngestionService(db, files, embeddings, vectors)
        rag = RagService(RetrievalService(embeddings, vectors), PromptBuilder(), inference)
        runtime = app.state.runtime = Runtime(config, db, embeddings, vectors, ingestion, rag)
        for identifier in ingestion.recover():
            runtime.enqueue(identifier)
        worker = asyncio.create_task(runtime.process_jobs())
        try:
            yield
        finally:
            await runtime.queue.join()
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
            vectors.client.close()
            db.kw["bind"].dispose()

    app = FastAPI(title="DocuChat", version="0.1.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins, allow_methods=["*"],
                       allow_headers=["Content-Type"])
    @app.middleware("http")
    async def validate_browser_origin(request: Request, call_next):
        origin = request.headers.get("Origin")
        if origin and request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            same_origin = str(request.base_url).rstrip("/")
            if origin != same_origin and origin not in config.cors_origins:
                return JSONResponse({"detail": "Browser origin is not allowed."}, status_code=403)
        return await call_next(request)

    async def vector_error(request: Request, error: Exception):
        log.error("qdrant_error path=%s error=%s", request.url.path, error)
        return JSONResponse({"detail": "The local Qdrant operation failed. Check Qdrant and try again."}, status_code=503)

    app.add_exception_handler(ResponseHandlingException, vector_error)
    app.add_exception_handler(UnexpectedResponse, vector_error)
    app.include_router(documents.router, prefix="/api")
    app.include_router(chat.router, prefix="/api")

    @app.get("/api/health")
    async def health():
        runtime = app.state.runtime
        try:
            models = await runtime.rag.ollama.models()
            inference = {"connected": True, "model_ready": config.ollama_model in models}
        except OllamaError as error:
            inference = {"connected": False, "model_ready": False, "detail": str(error)}
        return {"ollama": inference, "device": runtime.embeddings.device,
                "embedding_model": runtime.embeddings.name, "qdrant": await asyncio.to_thread(runtime.vectors.stats)}

    @app.get("/api/models")
    async def models():
        runtime = app.state.runtime
        try:
            installed = await runtime.rag.ollama.models()
        except OllamaError as error:
            raise HTTPException(502, str(error)) from error
        return {"installed": installed, "generation_model": config.ollama_model,
                "embedding_model": runtime.embeddings.name, "embedding_dimension": runtime.embeddings.dimension}

    @app.get("/api/settings")
    def settings():
        with app.state.runtime.db() as session:
            return Repository(session).settings()

    @app.put("/api/settings")
    async def save_settings(value: Settings):
        with app.state.runtime.db() as session:
            Repository(session).save_settings(value)
        return value

    return app


app = create_app()
