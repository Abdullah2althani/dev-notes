import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

_import_directory = tempfile.mkdtemp(prefix="dev-notes-test-import-")
_original_directory = os.getcwd()
os.chdir(_import_directory)
try:
    import main
finally:
    os.chdir(_original_directory)


@pytest.fixture(autouse=True)
def isolate_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "NOTES_FILE", str(tmp_path / "notes.json"))
    monkeypatch.setattr(
        main,
        "notes",
        [
            {"id": 1, "text": "first note"},
            {"id": 2, "text": "second note"},
        ],
    )


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("requests.post must be mocked in AI endpoint tests")

    monkeypatch.setattr(main.requests, "post", fail_if_called)
