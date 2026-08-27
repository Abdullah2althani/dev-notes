import json
import logging
import os
import tempfile
from typing import Any, Dict, List

import requests

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from fastapi.responses import StreamingResponse

# // Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

# Initialize FastAPI
app = FastAPI()

# Allow Angular frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Notes file
NOTES_FILE = "notes.json"

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

OPENROUTER_TIMEOUT_SECONDS = 60


def load_notes():

    try:

        with open(NOTES_FILE, "r") as file:
            loaded = json.load(file)

    except FileNotFoundError:

        logger.info(
            "Notes file %s not found, starting with an empty list",
            NOTES_FILE,
        )

        return []

    except (OSError, json.JSONDecodeError) as exc:

        # Returning an empty list here would make the next write
        # overwrite the unreadable file and lose every note.
        raise RuntimeError(
            f"Could not read notes from {NOTES_FILE}: {exc}"
        ) from exc

    if not isinstance(loaded, list):

        raise RuntimeError(
            f"{NOTES_FILE} must contain a JSON list, got "
            f"{type(loaded).__name__}"
        )

    return loaded


def save_notes(notes_data):

    directory = os.path.dirname(os.path.abspath(NOTES_FILE))

    temp_path = None

    try:

        # Write to a temporary file first so a failed write cannot
        # leave notes.json truncated or half-written.
        with tempfile.NamedTemporaryFile(
            "w",
            dir=directory,
            delete=False,
        ) as temp_file:

            temp_path = temp_file.name

            json.dump(notes_data, temp_file, indent=2)

            temp_file.flush()

            os.fsync(temp_file.fileno())

        os.replace(temp_path, NOTES_FILE)

    except OSError as exc:

        logger.exception("Failed to persist notes to %s", NOTES_FILE)

        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)

        raise HTTPException(
            status_code=500,
            detail="Could not save notes to disk",
        ) from exc


notes = load_notes()


# Note schema
class Note(BaseModel):
    id: int
    text: str


# GET all notes
@app.get("/notes")
def get_notes():
    return notes


# CREATE note
@app.post("/notes")
def create_note(note: Note):

    if any(existing["id"] == note.id for existing in notes):

        raise HTTPException(
            status_code=409,
            detail=f"Note {note.id} already exists",
        )

    notes.append(note.dict())

    try:

        save_notes(notes)

    except HTTPException:

        # Keep memory and disk in sync when the write fails.
        notes.pop()

        raise

    return note


# DELETE note
@app.delete("/notes/{note_id}")
def delete_note(note_id: int):

    global notes

    remaining = [
        note for note in notes
        if note["id"] != note_id
    ]

    if len(remaining) == len(notes):

        raise HTTPException(
            status_code=404,
            detail=f"Note {note_id} not found",
        )

    previous = notes

    notes = remaining

    try:

        save_notes(notes)

    except HTTPException:

        notes = previous

        raise

    return {
        "message": "Note deleted"
    }


# UPDATE note
@app.put("/notes/{note_id}")
def update_note(note_id: int, updated_note: Note):

    if updated_note.id != note_id:

        raise HTTPException(
            status_code=400,
            detail="Note id in the body must match the id in the URL",
        )

    for index, note in enumerate(notes):

        if note["id"] == note_id:

            previous = note

            notes[index] = updated_note.dict()

            try:

                save_notes(notes)

            except HTTPException:

                notes[index] = previous

                raise

            return updated_note

    raise HTTPException(
        status_code=404,
        detail=f"Note {note_id} not found",
    )


def openrouter_headers():

    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:

        logger.error("OPENROUTER_API_KEY is not configured")

        raise HTTPException(
            status_code=503,
            detail="AI features are unavailable: OPENROUTER_API_KEY is not set",
        )

    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def request_openrouter(model, prompt, stream=False):
    """POST a single-message completion to OpenRouter.

    Raises HTTPException(502) for any upstream failure so callers never
    have to guess whether the response is usable.
    """

    try:

        response = requests.post(
            OPENROUTER_URL,
            headers=openrouter_headers(),
            json={
                "model": model,

                "messages": [
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],

                "stream": stream,
            },
            timeout=OPENROUTER_TIMEOUT_SECONDS,
            stream=stream,
        )

        response.raise_for_status()

    except requests.HTTPError as exc:

        logger.error(
            "OpenRouter returned %s: %s",
            exc.response.status_code,
            exc.response.text[:500],
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "AI provider returned an error "
                f"(status {exc.response.status_code})"
            ),
        ) from exc

    except requests.RequestException as exc:

        logger.exception("Could not reach OpenRouter")

        raise HTTPException(
            status_code=502,
            detail="Could not reach the AI provider",
        ) from exc

    return response


def completion_content(response):
    """Extract the assistant message from an OpenRouter response."""

    try:

        data = response.json()

    except ValueError as exc:

        logger.error(
            "OpenRouter returned a non-JSON body: %s",
            response.text[:500],
        )

        raise HTTPException(
            status_code=502,
            detail="AI provider returned an invalid response",
        ) from exc

    try:

        return data["choices"][0]["message"]["content"]

    except (KeyError, IndexError, TypeError) as exc:

        logger.error("Unexpected OpenRouter payload: %s", data)

        raise HTTPException(
            status_code=502,
            detail="AI provider returned an unexpected response",
        ) from exc


def notes_as_text(notes_data):

    return "\n".join([
        str(note.get("text", "")) for note in notes_data
        if isinstance(note, dict)
    ])


#  Summarize notes
@app.post("/summarize")
def summarize_notes():

    prompt = f"""
    Summarize these notes:

    {notes_as_text(notes)}

    Give:
    - short summary
    - key ideas
    - action items
    """

    response = request_openrouter("openai/gpt-4o-mini", prompt)

    return {
        "result": completion_content(response)
    }


class QuestionRequest(BaseModel):
    question: str


# Ask AI
@app.post("/ask-ai")
def ask_ai(request: QuestionRequest):

    prompt = f"""
    Here are the user's notes:

    {notes_as_text(notes)}

    User question:
    {request.question}
    """

    response = request_openrouter("openai/gpt-4o-mini", prompt)

    return {
        "result": completion_content(response)
    }


class StreamRequest(BaseModel):
    question: str = ""
    notes: List[Dict[str, Any]] = []


# Ask AI Stream
@app.post("/ask-stream")
async def ask_stream(request: StreamRequest):

    notes_text = notes_as_text(request.notes)

    prompt = f"""
    Here are the user's notes:

    {notes_text}

    User question:
    {request.question}
    """

    # Fail before the response starts streaming so the client gets a
    # real status code instead of an empty 200 body.
    response = request_openrouter(
        "deepseek/deepseek-chat-v3-0324:free",
        prompt,
        stream=True,
    )

    def generate():

        try:

            for line in response.iter_lines():

                if not line:
                    continue

                decoded = line.decode("utf-8", errors="replace")

                if not decoded.startswith("data: "):
                    continue

                chunk = decoded[len("data: "):]

                if chunk == "[DONE]":
                    break

                try:

                    json_data = json.loads(chunk)

                    content = (
                        json_data["choices"][0]["delta"]
                        .get("content", "")
                    )

                except (
                    json.JSONDecodeError,
                    KeyError,
                    IndexError,
                    TypeError,
                ):

                    # Keep-alives and comment frames are expected; log
                    # them so unexpected shapes are still visible.
                    logger.debug(
                        "Skipping unparsable stream chunk: %s",
                        chunk[:200],
                    )

                    continue

                if content:
                    yield content

        except requests.RequestException:

            logger.exception("OpenRouter stream failed mid-response")

            yield "\n[stream interrupted: could not reach the AI provider]"

        finally:

            response.close()

    return StreamingResponse(
        generate(),
        media_type="text/plain",
    )
