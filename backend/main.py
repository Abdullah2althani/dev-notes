import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from fastapi.responses import StreamingResponse

from openrouter import complete_text, stream_text
from prompts import question_prompt, summary_prompt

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

def load_notes():

    try:

        with open(NOTES_FILE, "r") as file:
            return json.load(file)

    except:
        return []


def save_notes(notes_data):

    with open(NOTES_FILE, "w") as file:
        json.dump(notes_data, file, indent=2)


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

    notes.append(note.dict())

    save_notes(notes)

    return note


# DELETE note
@app.delete("/notes/{note_id}")
def delete_note(note_id: int):

    global notes

    notes = [
        note for note in notes
        if note["id"] != note_id
    ]

    save_notes(notes)

    return {
        "message": "Note deleted"
    }

# UPDATE note
@app.put("/notes/{note_id}")
def update_note(note_id: int, updated_note: Note):

    for index, note in enumerate(notes):

        if note["id"] == note_id:

            notes[index] = updated_note.dict()

            save_notes(notes)

            return updated_note

#  Summarize notes
@app.post("/summarize")
def summarize_notes():

    return complete_text(summary_prompt(notes))

class QuestionRequest(BaseModel):
    question: str


# Ask AI
@app.post("/ask-ai")
def ask_ai(request: QuestionRequest):

    return complete_text(question_prompt(notes, request.question))


# Ask AI Stream
@app.post("/ask-stream")
async def ask_stream(data: dict):

    question = data.get("question", "")

    notes_data = data.get("notes", [])

    return StreamingResponse(
        stream_text(question_prompt(notes_data, question)),
        media_type="text/plain"
    )
