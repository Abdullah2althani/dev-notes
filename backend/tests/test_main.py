import json

from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


def persisted_notes():
    with open(main.NOTES_FILE, "r") as file:
        return json.load(file)


def test_load_notes_returns_parsed_list(tmp_path):
    expected = [{"id": 10, "text": "saved"}]
    with open(main.NOTES_FILE, "w") as file:
        json.dump(expected, file)

    assert main.load_notes() == expected


def test_load_notes_returns_empty_list_for_missing_file():
    assert main.load_notes() == []


def test_load_notes_returns_empty_list_for_invalid_json():
    with open(main.NOTES_FILE, "w") as file:
        file.write("{not valid json")

    assert main.load_notes() == []


def test_save_notes_round_trips_through_load_notes():
    expected = [{"id": 10, "text": "saved"}]

    main.save_notes(expected)

    assert main.load_notes() == expected


def test_get_notes_returns_current_notes():
    response = client.get("/notes")

    assert response.status_code == 200
    assert response.json() == main.notes


def test_create_note_appends_and_persists():
    note = {"id": 3, "text": "created"}

    response = client.post("/notes", json=note)

    assert response.status_code == 200
    assert response.json() == note
    assert main.notes[-1] == note
    assert persisted_notes() == main.notes


def test_create_note_rejects_missing_text():
    response = client.post("/notes", json={"id": 3})

    assert response.status_code == 422


def test_delete_note_removes_matching_note_and_persists():
    response = client.delete("/notes/1")

    assert response.status_code == 200
    assert response.json() == {"message": "Note deleted"}
    assert main.notes == [{"id": 2, "text": "second note"}]
    assert persisted_notes() == main.notes


def test_delete_note_with_unknown_id_leaves_notes_unchanged():
    expected = list(main.notes)

    response = client.delete("/notes/999")

    assert response.status_code == 200
    assert response.json() == {"message": "Note deleted"}
    assert main.notes == expected
    assert persisted_notes() == expected


def test_update_note_replaces_matching_note_and_persists():
    updated = {"id": 1, "text": "updated"}

    response = client.put("/notes/1", json=updated)

    assert response.status_code == 200
    assert response.json() == updated
    assert main.notes == [updated, {"id": 2, "text": "second note"}]
    assert persisted_notes() == main.notes


def test_update_note_with_unknown_id_returns_null():
    response = client.put("/notes/999", json={"id": 999, "text": "unused"})

    # The current function falls through without handling this case.
    assert response.status_code == 200
    assert response.json() is None


def test_summarize_notes_returns_summary_and_sends_expected_payload(monkeypatch):
    calls = []

    class FakeResponse:
        def json(self):
            return {"choices": [{"message": {"content": "SUMMARY"}}]}

    def fake_post(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeResponse()

    monkeypatch.setattr(main.requests, "post", fake_post)

    response = client.post("/summarize")

    assert response.status_code == 200
    assert response.json() == {"result": "SUMMARY"}
    _, request = calls[0]
    assert request["json"]["model"] == "openai/gpt-4o-mini"
    assert request["json"]["messages"][0]["role"] == "user"
    prompt = request["json"]["messages"][0]["content"]
    assert "first note" in prompt
    assert "second note" in prompt


def test_summarize_notes_returns_error_payload_when_choices_are_missing(monkeypatch):
    class FakeResponse:
        def json(self):
            return {"error": "boom"}

    monkeypatch.setattr(main.requests, "post", lambda *args, **kwargs: FakeResponse())

    response = client.post("/summarize")

    assert response.status_code == 200
    assert response.json() == {"error": {"error": "boom"}}


def test_ask_ai_returns_answer_and_includes_notes_and_question(monkeypatch):
    calls = []

    class FakeResponse:
        def json(self):
            return {"choices": [{"message": {"content": "ANSWER"}}]}

    def fake_post(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeResponse()

    monkeypatch.setattr(main.requests, "post", fake_post)

    response = client.post("/ask-ai", json={"question": "What is next?"})

    assert response.status_code == 200
    assert response.json() == {"result": "ANSWER"}
    _, request = calls[0]
    prompt = request["json"]["messages"][0]["content"]
    assert "first note" in prompt
    assert "second note" in prompt
    assert "What is next?" in prompt


def test_ask_ai_rejects_missing_question():
    response = client.post("/ask-ai", json={})

    assert response.status_code == 422


def test_ask_stream_concatenates_valid_chunks_and_stops_at_done(monkeypatch):
    calls = []

    class FakeResponse:
        def iter_lines(self):
            return iter(
                [
                    b'data: {"choices":[{"delta":{"content":"Hello "}}]}',
                    b'data: {"choices":[{"delta":{"content":""}}]}',
                    b'data: {"choices":[{"delta":{"content":"world"}}]}',
                    b"data: not-json",
                    b"event: ignored",
                    b"",
                    b"data: [DONE]",
                    b'data: {"choices":[{"delta":{"content":"after done"}}]}',
                ]
            )

    def fake_post(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeResponse()

    monkeypatch.setattr(main.requests, "post", fake_post)

    response = client.post(
        "/ask-stream",
        json={
            "question": "What is next?",
            "notes": [{"id": 10, "text": "request-only note"}],
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "Hello world"
    _, request = calls[0]
    assert "request-only note" in request["json"]["messages"][0]["content"]
    assert "first note" not in request["json"]["messages"][0]["content"]
