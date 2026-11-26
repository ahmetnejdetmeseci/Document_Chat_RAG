from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ..models import Document
from ..repositories import Repository
from ..schemas import ChunkSettings
from ..services.document_parser import PARSERS
from ..services.ingestion_service import ACTIVE
from .dependencies import now, runtime

router = APIRouter(prefix="/documents", tags=["documents"])


def lookup(session, document_id):
    document = session.get(Document, str(document_id))
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


def public(document, app):
    result = document.public()
    if document.status == "ready" and (document.embedding_model, document.embedding_dimension) != (
        app.embeddings.name, app.embeddings.dimension
    ):
        return {**result, "status": "reindex_required", "chunk_count": 0}
    return result


@router.get("")
def documents(app=Depends(runtime)):
    with app.db() as session:
        return [public(row, app) for row in Repository(session).documents()]


async def store_upload(upload, app):
    name = Path((upload.filename or "").replace("\\", "/")).name
    suffix = Path(name).suffix.lower()
    if suffix not in PARSERS:
        await upload.close()
        return {"filename": name, "error": "Supported types are PDF, DOCX, TXT, and Markdown."}
    identifier = str(uuid4())
    path = app.ingestion.directory / (identifier + suffix)
    digest = sha256()
    size = 0
    accepted = False
    try:
        with path.open("xb") as destination:
            first = True
            while block := await upload.read(1024 * 1024):
                size += len(block)
                if size > app.config.max_upload_mb * 1024 * 1024:
                    raise ValueError("File exceeds the configured upload limit.")
                if first and ((suffix == ".pdf" and b"%PDF-" not in block[:1024]) or (
                    suffix == ".docx" and not block.startswith(b"PK\x03\x04")
                )):
                    raise ValueError("The file signature does not match its extension.")
                first = False
                digest.update(block)
                destination.write(block)
        if not size:
            raise ValueError("File is empty.")
        with app.db() as session:
            row = Document(id=identifier, filename=name, file_type=suffix, size=size, uploaded_at=now(),
                           file_hash=digest.hexdigest(), chunking=Repository(session).settings().chunking.model_dump())
            session.add(row)
            session.commit()
            accepted = True
        app.enqueue(identifier)
        return row.public()
    except IntegrityError:
        return {"filename": name, "error": "This file has already been uploaded."}
    except ValueError as error:
        return {"filename": name, "error": str(error)}
    finally:
        if not accepted:
            path.unlink(missing_ok=True)
        await upload.close()


@router.post("/upload", status_code=202)
async def upload_documents(files: list[UploadFile], app=Depends(runtime)):
    if len(files) > 30:
        raise HTTPException(400, "Upload at most 30 files per request.")
    return [await store_upload(upload, app) for upload in files]


@router.get("/{document_id}")
def get_document(document_id: UUID, app=Depends(runtime)):
    with app.db() as session:
        document = lookup(session, document_id)
        return {**public(document, app), "pages": document.pages}


@router.get("/{document_id}/chunks")
def chunks(document_id: UUID, app=Depends(runtime)):
    with app.vectors.lock, app.db() as session:
        document = lookup(session, document_id)
        return app.vectors.chunks(document.id) if public(document, app)["status"] == "ready" else []


@router.post("/{document_id}/preview")
def preview(document_id: UUID, options: ChunkSettings, app=Depends(runtime)):
    with app.db() as session:
        document = lookup(session, document_id)
        return app.ingestion.preview(document.id, document.pages, options)


@router.post("/{document_id}/reindex", status_code=202)
async def reindex(document_id: UUID, options: ChunkSettings | None = None, app=Depends(runtime)):
    with app.db() as session:
        document = lookup(session, document_id)
        if document.status in ACTIVE or document.status == "deleting":
            raise HTTPException(409, "This document has a pending operation.")
        document.chunking = (options or Repository(session).settings().chunking).model_dump()
        document.status = "pending"
        document.error = None
        session.commit()
    app.enqueue(str(document_id))
    return document.public()


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: UUID, app=Depends(runtime)):
    identifier = str(document_id)
    if identifier in app.deleting:
        raise HTTPException(409, "Deletion is in progress.")
    with app.db() as session:
        document = lookup(session, document_id)
        if document.status in ACTIVE:
            raise HTTPException(409, "Wait for processing to finish before deleting.")
        document.status = "deleting"
        session.commit()
        path = app.ingestion.path(document)
    app.deleting.add(identifier)
    def remove():
        with app.vectors.lock:
            app.vectors.delete_document(identifier, all_models=True)
            path.unlink(missing_ok=True)
            with app.db() as session:
                session.delete(lookup(session, document_id))
                session.commit()

    try:
        await run_in_threadpool(remove)
    except Exception as error:
        with app.db() as session:
            document = session.get(Document, identifier)
            if document is not None:
                document.error = f"Deletion failed and can be retried: {error}"
                session.commit()
        raise
    finally:
        app.deleting.discard(identifier)
