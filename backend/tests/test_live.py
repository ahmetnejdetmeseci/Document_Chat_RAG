"""Opt-in smoke test against native Ollama, real Sentence Transformers, and a Qdrant server."""

import os
import time
from pathlib import Path
from uuid import uuid4

import pytest

pytestmark = pytest.mark.skipif(os.getenv("DOCUCHAT_LIVE_TEST") != "1", reason="Local models and Qdrant required")


def test_live_full_rag_pipeline(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import Config
    from app.main import create_app

    config = Config(data_dir=tmp_path, qdrant_collection=f"docuchat_test_{uuid4().hex}")
    app = create_app(config)
    with TestClient(app, base_url="http://localhost") as client:
        try:
            assert client.get("/api/health").json()["ollama"]["model_ready"]
            sample = Path(__file__).resolve().parents[2] / "examples" / "aldermere_university.pdf"
            response = client.post("/api/documents/upload", files={"files": (sample.name, sample.read_bytes())})
            identifier = response.json()[0]["id"]
            deadline = time.monotonic() + 120
            while True:
                document = client.get(f"/api/documents/{identifier}").json()
                if document["status"] in {"ready", "failed"} or time.monotonic() >= deadline:
                    break
                time.sleep(0.25)
            assert document["status"] == "ready", document
            assert client.get(f"/api/documents/{identifier}/chunks").json()
            question = {"question": "How long can undergraduates borrow library books?", "document_ids": [identifier]}
            response = client.post("/api/chat", json=question)
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["embedding_dimension"] == 384
            assert "21" in result["answer"] or "twenty-one" in result["answer"].lower()
            assert result["citations"] and result["context"] in result["prompt"][-1]["content"]
        finally:
            vectors = app.state.runtime.vectors
            vectors.client.delete_collection(vectors.collection)
