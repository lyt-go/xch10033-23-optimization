.PHONY: install backend frontend

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm ci

backend:
	cd backend && ./run.sh

frontend:
	cd frontend && npm run dev

verify:
	cd backend && .venv/bin/python scripts/verify_well_continuation.py

verify-http:
	cd backend && .venv/bin/python scripts/verify_well_continuation.py --http http://127.0.0.1:8000
