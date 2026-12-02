"""Conversation written after the session's last save: read only, never stored. Lets a question see what was just
decided before the next 2-hour save. The live transcript is read; raw/ and the index are not touched.
"""
from pathlib import Path

import store
from config import PROJECT_DIR, STATE, transcript_path
from render import kst, turns_of
import search
import summary

ROOT = Path(__file__).resolve().parent


def pending_rows(session_id):
    """Turns after the last save as index-shaped rows (id, save, day, time, speaker, uuid, body)."""
    source = transcript_path(session_id, PROJECT_DIR)
    if not source.exists():
        return []
    with open(source, "rb") as handle:
        lines = handle.readlines()
    start = store.last_saved_line(session_id)
    if start >= len(lines):
        return []
    tmp = STATE / f"{session_id}.live.jsonl"
    tmp.parent.mkdir(exist_ok=True)
    tmp.write_bytes(b"".join(lines[start:]))
    try:
        rows = []
        for number, (uuid, stamp, speaker, text) in enumerate(turns_of(tmp)):
            when = kst(stamp)
            rows.append((number, 0, when.strftime("%Y-%m-%d"), when.strftime("%H:%M:%S"), speaker, uuid, text))
        return rows
    finally:
        tmp.unlink(missing_ok=True)


def summaries(session_id):
    """(day, time, uuid, question, answer, decisions) for exchanges after the last save."""
    return [(s["day"], s["time"], s["uuid"], s["question"], s["answer"], s["decisions"])
            for s in summary.build(pending_rows(session_id))]


def find(session_id, question, limit=3):
    wanted = search.groups(question)
    if not session_id or not wanted:
        return []
    rows = [r for r in summaries(session_id)
            if search.group_coverage(wanted, r[3] + " " + r[4] + " " + r[5]) >= summary.MIN_COVERAGE]
    return sorted(rows, key=lambda r: (r[0], r[1]), reverse=True)[:limit]


def show(rows):
    return "\n".join(f"- {day} {time} 저장 전 `{uuid}`{f' [{dec}]' if dec else ''}\n  소유자: {q}\n  Claude: {a}"
                     for day, time, uuid, q, a, dec in rows)
