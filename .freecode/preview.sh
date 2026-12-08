cd backend && SECRET_KEY=preview-only-key-secret DATABASE_URL="sqlite:///./preview.db" STORAGE_DIR=./storage .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
