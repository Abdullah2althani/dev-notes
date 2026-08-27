"""Prompt templates shared by the AI endpoints."""

from openrouter import notes_to_text


def summary_prompt(notes_data):
    return f"""
    Summarize these notes:

    {notes_to_text(notes_data)}

    Give:
    - short summary
    - key ideas
    - action items
    """


def question_prompt(notes_data, question):
    return f"""
    Here are the user's notes:

    {notes_to_text(notes_data)}

    User question:
    {question}
    """
