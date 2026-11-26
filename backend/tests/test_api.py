import time

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.config import Config
from app.main import create_app

from conftest import FakeEmbeddings


class FakeOllama:
    async def models(self):
        return ["llama3:8b"]

    async def stream(self, prompt, options):
        assert "Document context" in prompt[-1]["content"]
        yield "The library opens at 9 [S1]. "
        yield "[S7]"


def wait_for(client, document, expected):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/api/documents/{document}").json()
        if response["status"] == expected:
            return response
        time.sleep(0.02)
    raise AssertionError(response)


def upload(client, name, data):
    response = client.post("/api/documents/upload", files={"files": (name, data)})
    assert response.status_code == 202
    return response.json()[0]


@pytest.mark.parametrize("file_type", ["txt", "pdf"])
def test_upload_retrieval_stream_and_delete(tmp_path, file_type):
    app = create_app(Config(data_dir=tmp_path), embedding_factory=FakeEmbeddings,
                     vector_client=QdrantClient(":memory:"), ollama=FakeOllama())
    if file_type == "pdf":
        pymupdf = pytest.importorskip("pymupdf")
        with pymupdf.open() as sample:
            sample.new_page().insert_text((72, 90), "The library opens at 9.")
            sample.new_page()
            sample.new_page().insert_text((72, 90), "Library cards require an ID.")
            payload = sample.tobytes()
    else:
        payload = b"The library opens at 9. Library cards require an ID."
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/health").json()["ollama"]["model_ready"]
        assert client.get("/docs").status_code == 200
        first = upload(client, f"../../facts.{file_type}", payload)
        second = upload(client, "other.txt", b"Library books can be borrowed for three weeks.")
        assert "already" in upload(client, f"duplicate.{file_type}", payload)["error"]
        assert "signature" in upload(client, "forged.pdf", b"plain text")["error"]
        assert wait_for(client, first["id"], "ready")["ocr_pages"] == ([2] if file_type == "pdf" else [])
        wait_for(client, second["id"], "ready")
        assert first["filename"] == f"facts.{file_type}"
        chunks_url = f"/api/documents/{first['id']}/chunks"
        before = client.get(chunks_url).json()
        assert (before[0]["start_page"], before[0]["end_page"]) == ((1, 3) if file_type == "pdf" else (None, None))
        preview = client.post(f"/api/documents/{first['id']}/preview", json={"max_tokens": 9, "min_tokens": 2})
        assert preview.status_code == 200 and len(preview.json()["chunks"]) >= 2
        assert client.get(chunks_url).json() == before
        settings = client.get("/api/settings").json()
        query = {"question": "When does the library open?", "document_ids": [first["id"]],
                 "settings": {**settings, "top_k": 1}}
        result = client.post("/api/retrieve", json=query).json()
        assert len(result["sources"]) == 1 and result["embedding_dimension"] == 3
        assert result["sources"][0]["document_id"] == first["id"]
        assert client.post("/api/retrieve", json={**query, "document_ids": []}).json()["sources"] == []
        row = client.post("/api/conversations", json={}).json()
        response = client.post("/api/chat/stream", json={**query, "conversation_id": row["id"]})
        assert response.status_code == 200 and "event: done" in response.text
        saved = client.get(f"/api/conversations/{row['id']}").json()["messages"][-1]
        assert "[S1]" in saved["content"] and "[S7]" not in saved["content"]
        assert saved["inspection"]["prompt"] == result["prompt"]
        assert client.delete(f"/api/conversations/{row['id']}").status_code == 204
        assert client.delete(f"/api/documents/{first['id']}").status_code == 204
        assert not (tmp_path / "uploads" / f"{first['id']}.{file_type}").exists()
        assert client.post("/api/retrieve", json=query).json()["sources"] == []
        assert client.get("/api/health").json()["qdrant"]["points"] == 1
        bad = upload(client, "whitespace.txt", b"   ")
        assert "no extractable text" in wait_for(client, bad["id"], "failed")["error"]


def test_origin_settings_and_interrupted_job(tmp_path):
    from app.db import open_database
    from app.models import Document

    config = Config(data_dir=tmp_path)
    session_factory = open_database(tmp_path / "docuchat.sqlite3")
    identifier = "c281218b-b8b9-4daf-a8b9-f9956a939a04"
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads" / f"{identifier}.txt").write_text("Robot competition details.")
    with session_factory.begin() as session:
        session.add(Document(id=identifier, filename="robot.txt", file_type=".txt", size=26,
                             uploaded_at="2026-01-01", file_hash="test-recovery", status="indexing", chunking={}))
    session_factory.kw["bind"].dispose()
    app = create_app(config, embedding_factory=FakeEmbeddings, vector_client=QdrantClient(":memory:"), ollama=FakeOllama())
    with TestClient(app, base_url="http://localhost") as client:
        wait_for(client, identifier, "ready")
        assert client.post("/api/conversations", headers={"Origin": "https://untrusted.example"}, json={}).status_code == 403
        settings = client.get("/api/settings").json()
        assert client.put("/api/settings", json={**settings, "top_k": 2}).status_code == 200
        assert client.get("/api/settings").json()["top_k"] == 2
        assert client.put("/api/settings", json={**settings, "top_k": 0}).status_code == 422
        assert client.post(f"/api/documents/{identifier}/reindex",
                           json={"strategy": "fixed_size", "min_tokens": 1, "max_tokens": 4}).status_code == 202
        ready = wait_for(client, identifier, "ready")
        assert ready["chunking"]["strategy"] == "fixed_size"
        assert client.get("/api/health").json()["qdrant"]["points"] == ready["chunk_count"]
