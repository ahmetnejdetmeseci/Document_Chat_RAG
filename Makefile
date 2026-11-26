.PHONY: qdrant backend frontend test compose
qdrant:
	docker compose up -d qdrant
backend:
	PYTHONPATH=backend python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
frontend:
	cd frontend && npm run dev
test:
	PYTHONPATH=backend python -m pytest backend/tests
compose:
	docker compose --profile app up --build
