import { provideHttpClient } from "@angular/common/http";
import { HttpTestingController, provideHttpClientTesting } from "@angular/common/http/testing";
import { TestBed } from "@angular/core/testing";

import { Note } from "../models/note";
import { NotesService } from "./notes";

describe("NotesService", () => {
  const apiUrl = "http://127.0.0.1:8000/notes";
  let service: NotesService;
  let httpMock: HttpTestingController;

  function createService(initialNotes: Note[] = []): NotesService {
    service = TestBed.inject(NotesService);
    const request = httpMock.expectOne(apiUrl);
    expect(request.request.method).toBe("GET");
    request.flush(initialNotes);
    return service;
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it("loads notes in the constructor", () => {
    const notes = [{ id: 1, text: "First note" }];

    createService(notes);

    expect(service.notes()).toEqual(notes);
    expect(service.loading()).toBe(false);
    expect(service.error()).toBe("");
  });

  it("sets an error when the constructor load fails", () => {
    service = TestBed.inject(NotesService);
    const request = httpMock.expectOne(apiUrl);

    request.flush("failed", { status: 500, statusText: "Server Error" });

    expect(service.notes()).toEqual([]);
    expect(service.loading()).toBe(false);
    expect(service.error()).toBe("Could not load notes");
  });

  it("computes total and filtered notes", () => {
    createService([
      { id: 1, text: "Learn Angular" },
      { id: 2, text: "Read a book" },
    ]);

    expect(service.totalNotes()).toBe(2);
    expect(service.filteredNotes()).toEqual(service.notes());

    service.searchTerm.set("ANGULAR");
    expect(service.filteredNotes()).toEqual([{ id: 1, text: "Learn Angular" }]);

    service.searchTerm.set("missing");
    expect(service.filteredNotes()).toEqual([]);
  });

  it("trims and adds a server-returned note", () => {
    createService([{ id: 1, text: "Existing" }]);

    service.addNote("  new note  ");
    const request = httpMock.expectOne(apiUrl);

    expect(request.request.method).toBe("POST");
    expect(request.request.body).toEqual(expect.objectContaining({ text: "new note" }));

    const serverNote = { id: 42, text: "server note" };
    request.flush(serverNote);

    expect(service.notes()).toEqual([{ id: 1, text: "Existing" }, serverNote]);
  });

  it("does not request an empty note", () => {
    const notes = [{ id: 1, text: "Existing" }];
    createService(notes);

    service.addNote("   ");

    expect(service.notes()).toEqual(notes);
    expect(httpMock.match(() => true)).toHaveLength(0);
  });

  it("deletes a note only after the server responds", () => {
    createService([
      { id: 1, text: "Remove me" },
      { id: 2, text: "Keep me" },
    ]);

    service.deleteNote(1);
    const request = httpMock.expectOne(`${apiUrl}/1`);

    expect(request.request.method).toBe("DELETE");
    expect(service.notes()).toEqual([
      { id: 1, text: "Remove me" },
      { id: 2, text: "Keep me" },
    ]);

    request.flush({});

    expect(service.notes()).toEqual([{ id: 2, text: "Keep me" }]);
  });

  it("starts and cancels editing", () => {
    createService();
    const note = { id: 7, text: "Edit me" };

    service.startEditing(note);
    expect(service.editingNoteId()).toBe(7);
    expect(service.editingText()).toBe("Edit me");

    service.cancelEdit();
    expect(service.editingNoteId()).toBe(null);
    expect(service.editingText()).toBe("");
  });

  it("does not save an edit without an editing note id", () => {
    createService();

    service.saveEdit();

    expect(httpMock.match(() => true)).toHaveLength(0);
  });

  it("saves an edit from the server response and clears edit state", () => {
    createService([{ id: 1, text: "Original" }]);
    service.editingNoteId.set(1);
    service.editingText.set("Updated locally");

    service.saveEdit();
    const request = httpMock.expectOne(`${apiUrl}/1`);

    expect(request.request.method).toBe("PUT");
    expect(request.request.body).toEqual({
      id: 1,
      text: "Updated locally",
    });

    const serverNote = { id: 1, text: "Updated by server" };
    request.flush(serverNote);

    expect(service.notes()).toEqual([serverNote]);
    expect(service.editingNoteId()).toBe(null);
    expect(service.editingText()).toBe("");
  });

  it("saves notes to local storage", () => {
    createService([{ id: 1, text: "Persist me" }]);

    service.saveNotes();

    expect(localStorage.getItem("notes")).toBe(JSON.stringify([{ id: 1, text: "Persist me" }]));
  });

  it("summarizes notes and appends the assistant response", () => {
    createService();

    service.summarizeNotes();
    const request = httpMock.expectOne("http://127.0.0.1:8000/summarize");

    expect(service.aiLoading()).toBe(true);
    expect(service.chatMessages()).toEqual([{ role: "user", content: "Summarize my notes" }]);
    expect(request.request.method).toBe("POST");
    expect(request.request.body).toEqual({});

    request.flush({ result: "Here is the summary" });

    expect(service.chatMessages()).toEqual([
      { role: "user", content: "Summarize my notes" },
      { role: "assistant", content: "Here is the summary" },
    ]);
    expect(service.aiLoading()).toBe(false);
  });

  it("handles a summarize error", () => {
    createService();

    service.summarizeNotes();
    const request = httpMock.expectOne("http://127.0.0.1:8000/summarize");
    request.flush("failed", { status: 500, statusText: "Server Error" });

    expect(service.aiSummary()).toBe("AI request failed");
    expect(service.aiLoading()).toBe(false);
  });

  it("does not ask AI for a blank question", () => {
    createService();
    service.aiQuestion.set("  ");

    service.askAI();

    expect(httpMock.match(() => true)).toHaveLength(0);
    expect(service.chatMessages()).toEqual([]);
    expect(service.aiLoading()).toBe(false);
  });

  it("asks AI and appends the answer", () => {
    createService();
    service.aiQuestion.set("  What should I do?  ");

    service.askAI();
    const request = httpMock.expectOne("http://127.0.0.1:8000/ask-ai");

    expect(service.aiLoading()).toBe(true);
    expect(request.request.method).toBe("POST");
    expect(request.request.body).toEqual({ question: "What should I do?" });
    expect(service.chatMessages()).toEqual([{ role: "user", content: "What should I do?" }]);

    request.flush({ result: "Take a break" });

    expect(service.aiAnswer()).toBe("Take a break");
    expect(service.aiQuestion()).toBe("");
    expect(service.aiLoading()).toBe(false);
    expect(service.chatMessages()).toEqual([
      { role: "user", content: "What should I do?" },
      { role: "assistant", content: "Take a break" },
    ]);
  });

  it("handles an ask AI error", () => {
    createService();
    service.aiQuestion.set("Help me");

    service.askAI();
    const request = httpMock.expectOne("http://127.0.0.1:8000/ask-ai");
    request.flush("failed", { status: 500, statusText: "Server Error" });

    expect(service.aiAnswer()).toBe("AI request failed");
    expect(service.aiLoading()).toBe(false);
  });
});
