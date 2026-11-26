import json
import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from ..models import Conversation
from ..repositories import Repository
from ..schemas import ConversationInput, Query
from ..services.ollama_service import OllamaError
from .dependencies import now, runtime

router = APIRouter(tags=["chat"])
log = logging.getLogger(__name__)


def lookup(session, conversation_id):
    row = session.get(Conversation, str(conversation_id))
    if row is None:
        raise HTTPException(404, "Conversation not found.")
    return row


def summarize(row):
    return {"id": row.id, "title": row.title, "created_at": row.created_at}


@router.get("/conversations")
def conversations(app=Depends(runtime)):
    with app.db() as session:
        return [summarize(row) for row in Repository(session).conversations()]


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationInput, app=Depends(runtime)):
    with app.db() as session:
        row = Conversation(id=str(uuid4()), title=body.title, created_at=now())
        session.add(row)
        session.commit()
        return summarize(row)


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: UUID, app=Depends(runtime)):
    with app.db() as session:
        row = lookup(session, conversation_id)
        return {**summarize(row), "messages": row.messages}


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: UUID, app=Depends(runtime)):
    if str(conversation_id) in app.chatting:
        raise HTTPException(409, "This conversation is generating an answer.")
    with app.db() as session:
        session.delete(lookup(session, conversation_id))
        session.commit()


def prepare(query, app):
    with app.vectors.lock, app.db() as session:
        repo = Repository(session)
        options = query.settings or repo.settings()
        messages = lookup(session, query.conversation_id).messages if query.conversation_id else []
        history = [{"role": item["role"], "content": item["content"]} for item in messages]
        selected = {str(item) for item in query.document_ids} if query.document_ids is not None else None
        rows = [row for row in repo.documents() if (selected is None or row.id in selected)
                and row.status == "ready" and (row.embedding_model, row.embedding_dimension) == (
                    app.embeddings.name, app.embeddings.dimension)]
        chunks = None
        if query.rag and query.preview_chunking is not None:
            chunks = [{**chunk, "document_name": row.filename} for row in rows for chunk in
                      app.ingestion.preview(row.id, row.pages, query.preview_chunking)["chunks"]]
        try:
            result = app.rag.prepare(query, options, [row.id for row in rows], history, chunks)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return result, options


def save(query, result, app):
    if not query.conversation_id:
        return
    with app.db() as session:
        row = lookup(session, query.conversation_id)
        if not row.messages and row.title == "New conversation":
            row.title = " ".join(query.question.split())[:75]
        row.messages = [*row.messages, {"role": "user", "content": query.question},
                        {"role": "assistant", "content": result["answer"], "inspection": result}]
        session.commit()


@router.post("/retrieve")
def retrieve(query: Query, app=Depends(runtime)):
    result, _ = prepare(query, app)
    return result


def claim(query, app):
    identifier = str(query.conversation_id) if query.conversation_id else None
    if identifier in app.chatting:
        raise HTTPException(409, "This conversation is already generating an answer.")
    if identifier:
        app.chatting.add(identifier)
    return identifier


@router.post("/chat")
async def chat(query: Query, app=Depends(runtime)):
    identifier = claim(query, app)
    try:
        result, options = await run_in_threadpool(prepare, query, app)
        async for event, data in app.rag.events(result, options):
            if event == "done":
                save(query, data, app)
                return data
    except OllamaError as error:
        raise HTTPException(502, str(error)) from error
    finally:
        app.chatting.discard(identifier)


@router.post("/chat/stream")
async def stream(query: Query, app=Depends(runtime)):
    identifier = claim(query, app)
    try:
        result, options = await run_in_threadpool(prepare, query, app)
    except BaseException:
        app.chatting.discard(identifier)
        raise

    async def events():
        try:
            async for event, data in app.rag.events(result, options):
                if event == "done":
                    save(query, data, app)
                yield f"event: {event}\ndata: {json.dumps(data)}\n\n"
        except Exception as error:
            log.exception("stream_failed")
            yield f"event: error\ndata: {json.dumps({'detail': str(error)})}\n\n"
        finally:
            app.chatting.discard(identifier)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
