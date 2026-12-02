"""The one way to open the search index.

The index file appears with the first save. Before that, readers get an empty in-memory index with the same tables, so
"nothing saved yet" reads as no rows instead of an error, and reading never creates files. Saves on disk with no index
is a broken store, so readers stop and name the rebuild instead of returning nothing.
"""
import sqlite3
from pathlib import Path

from constants import TURNS_TABLE


def fill(db, turns, skip=()):
    """Create the turns-derived tables (chunks, summaries and their search tables) from turns rows."""
    import search  # imported here: search and summary import this module
    import summary
    search.index_chunks(db, turns, skip)
    summary.index(db, turns, skip)


def has_saves(index_path):
    """True when raw/ next to the index folder (config: ROOT/index/rag.sqlite and ROOT/raw) holds a numbered save."""
    raw = Path(index_path).parent.parent / "raw"
    return raw.is_dir() and any(p.is_dir() and p.name.isdigit() for p in raw.iterdir())


def connect(path):
    """The index at path, or an empty one when nothing has been saved yet."""
    if Path(path).exists():
        return sqlite3.connect(path)
    if has_saves(path):
        raise FileNotFoundError(f"{path} is missing while raw/ has saves; rebuild it: "
                                "cd rag && python3 -c 'import index; index.build_index()'")
    db = sqlite3.connect(":memory:")
    db.execute(TURNS_TABLE)
    fill(db, [])
    return db
