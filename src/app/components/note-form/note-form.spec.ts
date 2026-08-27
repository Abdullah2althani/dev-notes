import { ComponentFixture, TestBed } from "@angular/core/testing";
import { vi } from "vitest";

import { NotesService } from "../../services/notes";
import { NoteForm } from "./note-form";

describe("NoteForm", () => {
  let component: NoteForm;
  let fixture: ComponentFixture<NoteForm>;
  let notesService: { addNote: ReturnType<typeof vi.fn> };

  beforeEach(async () => {
    notesService = { addNote: vi.fn() };
    await TestBed.configureTestingModule({
      imports: [NoteForm],
      providers: [{ provide: NotesService, useValue: notesService }],
    }).compileComponents();

    fixture = TestBed.createComponent(NoteForm);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it("should create", () => {
    expect(component).toBeTruthy();
  });

  it("delegates the note and clears the input", () => {
    component.note.set("A note to add");

    component.addNote();

    expect(notesService.addNote).toHaveBeenCalledWith("A note to add");
    expect(component.note()).toBe("");
  });

  it("adds a note from the input and button", async () => {
    const input = fixture.nativeElement.querySelector("input") as HTMLInputElement;
    const button = fixture.nativeElement.querySelector("button") as HTMLButtonElement;

    input.value = "Typed note";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await fixture.whenStable();
    button.click();

    expect(notesService.addNote).toHaveBeenCalledWith("Typed note");
    expect(component.note()).toBe("");
  });
});
