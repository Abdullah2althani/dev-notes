# dev-notes/backend

Quick notes for running the FastAPI backend.

## Prerequisites
- Python 3.8+
- pip

## Setup
```bash
python -m venv .venv
source .venv/bin/activate    # macOS / Linux
pip install -r requirements.txt
cp .env.example .env         # then fill in the values
```

## Configuration
All settings come from `.env` (see `.env.example`):

- `OPENROUTER_API_KEY` — required by `/summarize`, `/ask-ai`, `/ask-stream`.
- `API_TOKEN` — required shared secret; every request must send
  `Authorization: Bearer <API_TOKEN>`. Without it the API returns 503.
- `ALLOWED_ORIGINS` — comma separated CORS origins (default `http://localhost:4200`).
- `ENABLE_DOCS` — set to `1` to expose `/docs`, `/redoc`, `/openapi.json`.
- `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW` — per-IP limit on the AI endpoints.

The Angular app reads the token from `localStorage`, so in the browser console run:
```js
localStorage.setItem("devnotes_api_token", "<API_TOKEN>");
```

## Run (development)
From this folder (`dev-notes/backend`) run:
```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

What the command means:
- `uvicorn` — ASGI server that runs the FastAPI app.
- `main:app` — import `app` from `main.py`.
- `--reload` — auto-restart on code changes (development only).
- `--host 127.0.0.1` — bind to localhost.
- `--port 8000` — listen on port 8000.

## Endpoints
All endpoints require the bearer token.

- GET  /notes         — list notes
- POST /notes         — create note (`{"text": "..."}`, id assigned by the server)
- DELETE /notes/{id}  — delete note by id
- PUT /notes/{id}     — update note by id (`{"text": "..."}`)
- POST /summarize     — AI summary of all notes
- POST /ask-ai        — AI answer for `{"question": "..."}`
- POST /ask-stream    — streamed AI answer for `{"question": "...", "notes": [...]}`

## Quick test
```bash
curl -H "Authorization: Bearer $API_TOKEN" http://127.0.0.1:8000/notes
```

## References
- FastAPI docs: https://fastapi.tiangolo.com/
- Uvicorn