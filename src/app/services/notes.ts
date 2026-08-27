import { Injectable, computed, inject, signal } from "@angular/core";
import { HttpClient } from "@angular/common/http";
import { Note } from "../models/note";
import { ChatMessage } from "../models/chat-message";
import { apiUrl } from "../core/api";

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
  apiUrl = apiUrl("notes");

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

    // Create the note on the server
    this.http.post<Note>(this.apiUrl, newNote).subscribe((createdNote) => {
      this.notes.update((notes) => [...notes, createdNote]);
    });
  }

  // // DELETE local
  // deleteNote(id: number) {
  //   this.notes.update((notes) => notes.filter((note) => note.id !== id));

  //   this.saveNotes();
  // }

  // DELETE
  deleteNote(id: number) {
    // Delete the note on the server
    this.http.delete(`${this.apiUrl}/${id}`).subscribe(() => {
      this.notes.update((notes) => notes.filter((note) => note.id !== id));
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

    // Update the note on the server
    this.http.put<Note>(`${this.apiUrl}/${id}`, updatedNote).subscribe((savedNote) => {
      this.notes.update((notes) => notes.map((note) => (note.id === id ? savedNote : note)));

      this.cancelEdit();
    });
  }

  // CANCEL EDIT
  cancelEdit() {
    this.editingNoteId.set(null);

    this.editingText.set("");
  }

  // Append a message to the chat transcript
  private addChatMessage(role: ChatMessage["role"], content: string) {
    this.chatMessages.update((messages) => [...messages, { role, content }]);
  }

  // Post the user message to an AI endpoint and add the reply to the transcript
  private askAssistant(
    path: string,
    body: unknown,
    userMessage: string,
    onError: (message: string) => void,
    onResult?: (result: string) => void,
  ) {
    this.aiLoading.set(true);

    this.addChatMessage("user", userMessage);

    this.http.post<{ result: string }>(apiUrl(path), body).subscribe({
      next: (response) => {
        onResult?.(response.result);

        this.addChatMessage("assistant", response.result);

        this.aiLoading.set(false);
      },

      error: () => {
        onError("AI request failed");

        this.aiLoading.set(false);
      },
    });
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

      error: () => {
        this.error.set("Could not load notes");

        this.loading.set(false);
      },
    });
  }

  // AI SUMMARY NOTES
  summarizeNotes() {
    this.aiSummary.set("");

    this.askAssistant("summarize", {}, "Summarize my notes", (message) =>
      this.aiSummary.set(message),
    );
  }

  // Ask AI
  askAI() {
    const question = this.aiQuestion().trim();

    if (!question) return;

    this.aiAnswer.set("");

    this.askAssistant(
      "ask-ai",
      { question },
      question,
      (message) => this.aiAnswer.set(message),
      (result) => {
        this.aiAnswer.set(result);

        this.aiQuestion.set("");
      },
    );
  }
}
