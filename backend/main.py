import json
import logging
import os
import secrets
import time
from collections import defaultdict, deque
from itertools import count
from pathlib import Path
from typing import Annotated

import requests
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

load_dotenv()

logger = logging.getLogger("dev-notes")

# Docs and the OpenAPI schema are opt-in so they are not exposed by default.
DOCS_ENABLED = os.getenv("ENABLE_DOCS", "").lower() in ("1", "true", "yes")

app = FastAPI(
    docs_url="/docs" if DOCS_ENABLED else None,
    redoc_url="/redoc" if DOCS_ENABLED else None,
    openapi_url="/openapi.json" if DOCS_ENABLED else None,
)

# Allowed browser origins, comma separated.
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:4200").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_TIMEOUT = 60

# Shared secret required on every request. Without it the API (and the
# OpenRouter credits behind it) is open to anyone who can reach the port.
API_TOKEN = os.getenv("API_TOKEN")

MAX_NOTES = 500
MAX_NOTE_LENGTH = 5_000
MAX_QUESTION_LENGTH = 2_000

# Requests allowed per client IP within RATE_LIMIT_WINDOW on the AI endpoints.
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "20"))
RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", "60"))

NOTES_FILE = Path(__file__).with_name("notes.json")

bearer_scheme = HTTPBearer(auto_error=False)


def require_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> None:
    if not API_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API_TOKEN is not configured on the server",
        )

    if credentials is None or not secrets.compare_digest(credentials.credentials, API_TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


_request_times: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    times = _request_times[client]

    while times and now - times[0] > RATE_LIMIT_WINDOW:
        times.popleft()

    if len(times) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
        )

    times.append(now)


def load_notes() -> list[dict]:
    try:
        with NOTES_FILE.open("r") as file:
            return json.load(file)
    except (OSError, ValueError):
        logger.warning("Could not read %s, starting with no notes", NOTES_FILE.name)
        return []


def save_notes(notes_data: list[dict]) -> None:
    temp_file = NOTES_FILE.with_suffix(".json.tmp")

    with temp_file.open("w") as file:
        json.dump(notes_data, file, indent=2)

    temp_file.replace(NOTES_FILE)


notes = load_notes()

_id_counter = count(max((note["id"] for note in notes), default=0) + 1)


class NoteInput(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_NOTE_LENGTH)


class Note(NoteInput):
    id: int


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


class StreamRequest(QuestionRequest):
    notes: list[Note] = Field(default_factory=list, max_length=MAX_NOTES)


def openrouter_headers() -> dict[str, str]:
    if not OPENROUTER_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI features are not configured",
        )

    return {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }


def complete(prompt: str, model: str) -> str:
    try:
        response = requests.post(
            OPENROUTER_URL,
            headers=openrouter_headers(),
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=OPENROUTER_TIMEOUT,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as error:
        logger.error("OpenRouter request failed: %s", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI provider request failed",
        ) from error

    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        logger.error("Unexpected OpenRouter response shape (status %s)", response.status_code)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI provider returned an unexpected response",
        ) from error


@app.get("/notes", dependencies=[Depends(require_auth)])
def get_notes() -> list[dict]:
    return notes


@app.post("/notes", dependencies=[Depends(require_auth)])
def create_note(note: NoteInput) -> Note:
    if len(notes) >= MAX_NOTES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Note limit reached",
        )

    # The id is assigned server side so a client cannot overwrite another note.
    created = Note(id=next(_id_counter), text=note.text)

    notes.append(created.model_dump())

    save_notes(notes)

    return created


@app.delete("/notes/{note_id}", dependencies=[Depends(require_auth)])
def delete_note(note_id: int) -> dict[str, str]:
    global notes

    remaining = [note for note in notes if note["id"] != note_id]

    if len(remaining) == len(notes):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    notes = remaining

    save_notes(notes)

    return {"message": "Note deleted"}


@app.put("/notes/{note_id}", dependencies=[Depends(require_auth)])
def update_note(note_id: int, updated_note: NoteInput) -> Note:
    for index, note in enumerate(notes):
        if note["id"] == note_id:
            saved = Note(id=note_id, text=updated_note.text)

            notes[index] = saved.model_dump()

            save_notes(notes)

            return saved

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")


@app.post("/summarize", dependencies=[Depends(require_auth), Depends(rate_limit)])
def summarize_notes() -> dict[str, str]:
    notes_text = "\n".join(note["text"] for note in notes)

    prompt = f"""
    Summarize these notes:

    {notes_text}

    Give:
    - short summary
    - key ideas
    - action items
    """

    return {"result": complete(prompt, "openai/gpt-4o-mini")}


@app.post("/ask-ai", dependencies=[Depends(require_auth), Depends(rate_limit)])
def ask_ai(request: QuestionRequest) -> dict[str, str]:
    notes_text = "\n".join(note["text"] for note in notes)

    prompt = f"""
    Here are the user's notes:

    {notes_text}

    User question:
    {request.question}
    """

    return {"result": complete(prompt, "openai/gpt-4o-mini")}


@app.post("/ask-stream", dependencies=[Depends(require_auth), Depends(rate_limit)])
async def ask_stream(request: StreamRequest) -> StreamingResponse:
    notes_text = "\n".join(note.text for note in request.notes)

    prompt = f"""
    Here are the user's notes:

    {notes_text}

    User question:
    {request.question}
    """

    headers = openrouter_headers()

    def generate():
        try:
            response = requests.post(
                OPENROUTER_URL,
                headers=headers,
                json={
                    "model": "deepseek/deepseek-chat-v3-0324:free",
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": True,
                },
                stream=True,
                timeout=OPENROUTER_TIMEOUT,
            )
        except requests.RequestException as error:
            logger.error("OpenRouter stream failed: %s", type(error).__name__)
            return

        with response:
            for line in response.iter_lines():
                if not line:
                    continue

                decoded = line.decode("utf-8", errors="replace")

                if not decoded.startswith("data: "):
                    continue

                chunk = decoded[len("data: ") :]

                if chunk == "[DONE]":
                    break

                try:
                    json_data = json.loads(chunk)
                    content = json_data["choices"][0]["delta"].get("content", "")
                except (ValueError, KeyError, IndexError, TypeError):
                    continue

                if content:
                    yield content

    return StreamingResponse(generate(), media_type="text/plain")
