import { Injectable, computed, inject, signal } from "@angular/core";
import { HttpClient, HttpErrorResponse } from "@angular/common/http";
import { Note } from "../models/note";
import { ChatMessage } from "../models/chat-message";

@Injectable({
  providedIn: "root",
})
export class NotesService {
  // Constructor
  constructor() {
    this.loadNotes();
  }

  // HTTP client
  http = inject(HttpClient);

  // Backend API URL
  apiUrl = "http://127.0.0.1:8000/notes";

  // Main notes state
  notes = signal<Note[]>([]);

  // Loading state
  loading = signal(false);

  // Error state
  error = signal("");

  // AI summary state
  aiSummary = signal("");

  // AI question state
  aiQuestion = signal("");

  // AI answer state
  aiAnswer = signal("");

  // AI loading state
  aiLoading = signal(false);

  // Chat messages state
  chatMessages = signal<ChatMessage[]>([]);

  // Edit state
  editingNoteId = signal<number | null>(null);

  // Search state
  searchTerm = signal("");

  // Edit text state
  editingText = signal("");

  // Total notes count
  totalNotes = computed(() => this.notes().length);

  // Filtered notes
  filteredNotes = computed(() => {
    const term = this.searchTerm().toLowerCase();

    return this.notes().filter((note) => note.text.toLowerCase().includes(term));
  });

  // // CREATE local
  // addNote(text: string) {
  //   const trimmed = text.trim();

  //   if (!trimmed) return;

  //   const newNote: Note = {
  //     id: Date.now(),
  //     text: trimmed,
  //   };

  //   // Add the new note to the state
  //   this.notes.update((notes) => [...notes, newNote]);

  //   this.saveNotes();
  // }

  // ADD NOTE
  addNote(text: string) {
    const trimmed = text.trim();

    if (!trimmed) return;

    const newNote: Note = {
      id: Date.now(),
      text: trimmed,
    };

    this.error.set("");

    // Create the note on the server
    this.http.post<Note>(this.apiUrl, newNote).subscribe({
      next: (createdNote) => {
        this.notes.update((notes) => [...notes, createdNote]);
      },

      error: (httpError: HttpErrorResponse) => {
        this.reportError("Could not save the note", httpError);
      },
    });
  }

  // // DELETE local
  // deleteNote(id: number) {
  //   this.notes.update((notes) => notes.filter((note) => note.id !== id));

  //   this.saveNotes();
  // }

  // DELETE
  deleteNote(id: number) {
    this.error.set("");

    // Delete the note on the server
    this.http.delete(`${this.apiUrl}/${id}`).subscribe({
      next: () => {
        this.notes.update((notes) => notes.filter((note) => note.id !== id));
      },

      error: (httpError: HttpErrorResponse) => {
        this.reportError("Could not delete the note", httpError);
      },
    });
  }

  // START EDITING
  startEditing(note: Note) {
    this.editingNoteId.set(note.id);

    this.editingText.set(note.text);
  }

  // // UPDATE local
  // saveEdit() {
  //   const id = this.editingNoteId();

  //   if (id === null) return;

  //   this.notes.update((notes) =>
  //     notes.map((note) =>
  //       note.id === id
  //         ? {
  //             ...note,
  //             text: this.editingText(),
  //           }
  //         : note,
  //     ),
  //   );

  //   // Clear edit states
  //   this.editingNoteId.set(null);

  //   // Clear editing text
  //   this.editingText.set("");

  //   this.saveNotes();
  // }

  saveEdit() {
    const id = this.editingNoteId();

    if (id === null) return;

    const updatedNote: Note = {
      id,
      text: this.editingText(),
    };

    this.error.set("");

    // Update the note on the server
    this.http.put<Note>(`${this.apiUrl}/${id}`, updatedNote).subscribe({
      next: (savedNote) => {
        this.notes.update((notes) => notes.map((note) => (note.id === id ? savedNote : note)));

        this.editingNoteId.set(null);

        this.editingText.set("");
      },

      error: (httpError: HttpErrorResponse) => {
        // Stay in edit mode so the unsaved text is not lost.
        this.reportError("Could not save your changes", httpError);
      },
    });
  }

  // CANCEL EDIT
  cancelEdit() {
    this.editingNoteId.set(null);

    this.editingText.set("");
  }

  // SAVE TO LOCAL STORAGE
  saveNotes() {
    localStorage.setItem("notes", JSON.stringify(this.notes()));
  }

  // // LOAD FROM LOCAL STORAGE
  // loadNotes() {
  //   const stored = localStorage.getItem("notes");

  //   // Check if there are any stored notes
  //   if (!stored) return;

  //   // Parse and set the notes
  //   this.notes.set(JSON.parse(stored));
  // }

  // LOAD NOTES FROM FASTAPI
  // loadNotes() {
  //   this.http.get<Note[]>(this.apiUrl).subscribe((notes) => {
  //     this.notes.set(notes);
  //   });
  // }

  // LOAD NOTES WITH LOADING AND ERROR HANDLING
  loadNotes() {
    this.loading.set(true);

    this.error.set("");

    this.http.get<Note[]>(this.apiUrl).subscribe({
      next: (notes) => {
        this.notes.set(notes);

        this.loading.set(false);
      },

      error: (httpError: HttpErrorResponse) => {
        this.reportError("Could not load notes", httpError);

        this.loading.set(false);
      },
    });
  }

  // AI SUMMARY NOTES
  summarizeNotes() {
    this.aiLoading.set(true);

    this.aiSummary.set("");
    this.chatMessages.update((messages) => [
      ...messages,

      {
        role: "user",
        content: "Summarize my notes",
      },
    ]);

    this.http
      .post<{
        result: string;
      }>("http://127.0.0.1:8000/summarize", {})
      .subscribe({
        next: (response) => {
          this.chatMessages.update((messages) => [
            ...messages,

            {
              role: "assistant",
              content: response.result,
            },
          ]);
          this.aiLoading.set(false);
        },

        error: (httpError: HttpErrorResponse) => {
          this.reportAiError("Could not summarize your notes", httpError);
        },
      });
  }

  // Ask AI
  askAI() {
    const question = this.aiQuestion().trim();

    if (!question) return;

    this.aiLoading.set(true);

    this.aiAnswer.set("");

    this.chatMessages.update((messages) => [
      ...messages,

      {
        role: "user",
        content: question,
      },
    ]);

    this.http
      .post<{
        result: string;
      }>("http://127.0.0.1:8000/ask-ai", {
        question,
      })
      .subscribe({
        next: (response) => {
          this.aiAnswer.set(response.result);

          this.aiQuestion.set("");

          this.chatMessages.update((messages) => [
            ...messages,

            {
              role: "assistant",
              content: response.result,
            },
          ]);
          this.aiLoading.set(false);
        },

        error: (httpError: HttpErrorResponse) => {
          this.reportAiError("Could not answer your question", httpError);
        },
      });
  }

  // Build a message that keeps the reason the request failed
  private describeError(fallback: string, httpError: HttpErrorResponse) {
    const detail = httpError.error?.detail;

    if (typeof detail === "string" && detail) {
      return `${fallback}: ${detail}`;
    }

    if (httpError.status === 0) {
      return `${fallback}: the backend is unreachable`;
    }

    return `${fallback} (status ${httpError.status})`;
  }

  private reportError(fallback: string, httpError: HttpErrorResponse) {
    console.error(fallback, httpError);

    this.error.set(this.describeError(fallback, httpError));
  }

  private reportAiError(fallback: string, httpError: HttpErrorResponse) {
    const message = this.describeError(fallback, httpError);

    console.error(fallback, httpError);

    this.aiSummary.set("");

    this.aiAnswer.set(message);

    this.chatMessages.update((messages) => [
      ...messages,

      {
        role: "assistant",
        content: message,
      },
    ]);

    this.aiLoading.set(false);
  }
}
