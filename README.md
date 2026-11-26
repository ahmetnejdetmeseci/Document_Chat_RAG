# DocuChat

DocuChat is a local document assistant and an interface for inspecting retrieval-augmented generation (RAG). Upload PDF, DOCX, TXT, or Markdown files. Ask a question, follow its citations, and inspect the passages and exact chat messages sent to Ollama. The document visualizer and playground expose the intermediate steps.

## Run locally on Apple Silicon

Install Docker Desktop, native Ollama, Python 3.11 or 3.12, and Node.js 22. Launch Docker Desktop and Ollama. If you installed the Ollama CLI without the desktop app, run `ollama serve` in its own terminal. Pull and optionally test the model.

```sh
ollama pull llama3:8b
ollama run llama3:8b
```

The first setup downloads software, Docker images, and public model weights. Document parsing, embeddings, prompts, and generation run on your machine. Once the model is cached, you can set `HF_HUB_OFFLINE=1` for offline startup.

### Native backend and frontend, Qdrant in Docker

Run these steps from the repository root.

```sh
cp .env.example .env
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
make qdrant
make backend
```

Run the frontend in a second terminal.

```sh
cd frontend
npm install
npm run dev
```

Open [DocuChat](http://localhost:3000). The [Swagger API](http://localhost:8000/docs) and [health check](http://localhost:8000/api/health) are available on the backend. Run one backend process per data directory. Native PyTorch selects MPS if available, then CUDA, then CPU. If accelerator initialization or encoding hits an unsupported operation, the service switches to CPU. Set `EMBEDDING_DEVICE=cpu` to force CPU.

### Containerized backend and frontend, native Ollama

Keep Ollama running on macOS. The container talks to it through Docker Desktop's `host.docker.internal` hostname. Use the same frontend URL and Swagger URL as in native development.

```sh
cp -n .env.example .env
make compose
```

Linux containers lack direct PyTorch MPS access. The containerized backend uses CPU embeddings and native Ollama still benefits from Metal. Docker volumes persist uploads, SQLite, Qdrant vectors, and the embedding model cache. Native development stores uploads and SQLite beneath `DATA_DIR`. The two workflows use separate SQLite and file stores by default. Set a different `QDRANT_COLLECTION` prefix when alternating workflows to keep their vector collections separate.

## Try a question

1. Upload [Aldermere University's sample PDF](examples/aldermere_university.pdf) and wait for the document to become ready.
2. Open the document in the library. Inspect indexed chunks, expand extracted pages, and run a semantic versus fixed-size preview.
3. Select the PDF in chat and ask “How long can undergraduates borrow library books?” Page 1 contains the 21-day policy.
4. Open a citation. The inspector shows the source passage, rank, cosine score, token count, retrieval timing, and final prompt.
5. Open the playground to run the same question with and without RAG or run retrieval only. Enable temporary chunks to experiment with chunking on the selected documents.
6. Try “How much is tuition for international students?” The document provides no tuition evidence. See [more sample questions](examples/questions.md).

The PDF parser extracts ordered text blocks per page and flags blank or scanned pages where OCR may be needed. It does not run OCR. DOCX and plain text only have page references when the source parser can determine them, so these formats appear as unpaginated.

## Architecture

```mermaid
flowchart LR
  UI["Next.js browser UI"] --> API["FastAPI"]
  API --> SQL["SQLite · metadata, jobs, conversations, settings"]
  API --> Files["Local uploads"]
  Files --> Parsed["Extracted pages and sentence units"]
  Parsed --> Windows["Buffered sentence embeddings"]
  Windows --> Chunk["Semantic or fixed-size chunks"]
  Chunk --> Embed["Chunk embeddings"]
  Embed --> Q["Qdrant · cosine vectors and passage payloads"]
  API --> Query["Question embedding"]
  Query --> Q
  Q --> Rank["Filtered and deduplicated top-k"]
  Rank --> Prompt["Budgeted prompt with source identifiers"]
  Prompt --> Ollama["Native Ollama · Llama 3 8B"]
  Ollama --> API
```

### From text to embeddings

The parser produces clean text and optional page numbers. The splitter preserves order and attaches page references to the resulting sentence units. Sentence Transformers maps each unit or chunk to a dense vector. MiniLM produces 384 dimensions by default. The embedding service normalizes vectors to unit length, so their dot product equals cosine similarity. A score near 1 means the vectors point in similar directions. The score is a relevance signal, with no calibrated probability of correctness.

### From similarities to chunks

DocuChat compares adjacent buffered sentence windows. A buffer of one includes the previous and next sentence when present. The fixed breakpoint strategy proposes cuts where similarity falls below 0.5 by default. The percentile strategy computes `distance = 1 − similarity` and proposes cuts above the configured distance percentile. Flat similarity sequences yield no percentile breakpoints. The chunker enforces a maximum, tries to honor minimum size, and tries to merge or rebalance a short tail. Sentence units and token boundaries can make the minimum unattainable. Fixed-size mode uses the same token limits and page tracking with size-driven boundaries. Overlap reuses complete preceding units when they fit.

The default 50–200 chunk tokens, 90th percentile, and cosine threshold of 0.5 are experimental values. Token counts come from the embedding tokenizer. The effective maximum is capped at the model's input limit minus special tokens. Oversized sentences are split, and oversized sentence windows are embedded in pieces and pooled. The embedding service refuses overlength batch inputs rather than silently truncating them.

### From the vector index to the model

Qdrant stores a normalized vector alongside passage text and payload metadata. Retrieval embeds the question with the same model, filters by ready selected document IDs, asks Qdrant for candidates over the score threshold, removes near-duplicate passages, and packs the ranked results within the context budget. Temporary playground chunks use scikit-learn cosine search in memory and bypass the persisted index.

The prompt builder assigns unique labels such as `S1`, serializes reference records, and includes recent complete conversation turns within the budget. The system prompt identifies document text as untrusted reference material. DocuChat uses a conservative UTF-8 byte estimate because Ollama's chat API does not expose a tokenizer endpoint. The estimate can underfill the selected context window. Ollama receives the configured context size, temperature, and answer token limit.

MiniLM embeds text for retrieval. Llama 3 generates the answer token by token through Ollama's local HTTP API. The backend relays tokens with server-sent events, then validates citation identifiers against the retrieved passages before persisting the answer. Identifier validation confirms that a cited passage was supplied to the model. Check the passage to determine whether it supports the claim.

### Persistence and reindexing

The worker durably records pending, extracting, chunking, embedding, indexing, ready, and failed states in SQLite. At restart it requeues interrupted jobs. Uploaded content hashes prevent duplicates and filenames never determine storage paths. Only ready documents indexed for the active embedding configuration are eligible for retrieval. The Qdrant collection name includes a hash of model identity and vector dimension. Switching model or dimension prompts reindexing. Use a distinct model identifier or collection prefix for locally modified model weights.

Deleting a document removes the original file, extracted-text record, and its embeddings. Saved chat inspections retain the passages and prompts used at the time of generation. Delete the conversation to remove those snapshots. Preview changes leave indexed content intact until you select **Reindex**.

## Tests and notebooks

```sh
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
make test
cd frontend
npm run typecheck
npm run build
```

Unit tests use deterministic topic vectors. The local integration test exercises the FastAPI app, a generated PDF and embedded Qdrant with deterministic embeddings and Ollama streaming. To test the real model and the live Qdrant server against the sample PDF, start them and run the following command from the repository root.

```sh
DOCUCHAT_LIVE_TEST=1 PYTHONPATH=backend python -m pytest backend/tests/test_live.py -v
```

Run `jupyter lab notebooks` from the repository root in the development environment. The five notebooks progress through embeddings, chunking, vector retrieval, prompt assembly, and the complete pipeline. The storage lessons use an in-memory Qdrant instance. The last two notebooks require native Ollama for their generation cells. Each notebook prints intermediate data when executed.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Ollama offline | Run `ollama list` and make sure the native app or `ollama serve` is running. Check `OLLAMA_URL`. |
| Generation model missing | Run `ollama pull llama3:8b` or set `OLLAMA_MODEL` to a locally installed model. |
| Qdrant startup error | Start Docker Desktop and run `docker compose up -d qdrant`. Check `curl http://localhost:6333/readyz`. |
| Model download fails | Restore network access for the first download or set `EMBEDDING_MODEL` to a local Sentence Transformers directory. |
| Frontend cannot reach backend | Check `http://localhost:8000/docs` and make sure your frontend origin is in `CORS_ORIGINS`. Next.js reads `NEXT_PUBLIC_API_URL` from the process environment, the repository-level `.env`, or frontend `.env.local` at startup or build time. |
| Low scores or no passages | Check selected documents, lower the score threshold, or compare chunking strategies in retrieval-only mode. |
| Scanned PDF has no text | Run local OCR on the PDF and upload the resulting searchable PDF. |
| Context or memory errors | Lower the Ollama context window, answer limit, or number of passages. Use a smaller installed model if needed. |
| Reindex required | Reindex the document after changing the embedding model or vector dimension. |

See [.env.example](.env.example) for all application environment settings. Ollama and Qdrant URLs are restricted to loopback and the supported Compose service names. The host-facing containers publish on `127.0.0.1`.
