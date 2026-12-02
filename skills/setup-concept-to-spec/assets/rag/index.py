"""The search index: turns from every raw/<N>/conversation, chunks, summaries, and index_state.json."""
import datetime
import json
import re
import sqlite3

import chunk
import indexdb
import ledger
import search
from config import INDEX, INDEX_STATE, KST, RAW
from constants import TURNS_TABLE


def manifests():
    import store
    return store.manifests()


def build_index():
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    if INDEX.exists():
        INDEX.unlink()
    db = sqlite3.connect(INDEX)
    db.execute(TURNS_TABLE)
    pattern = re.compile(r"^## (\d\d:\d\d:\d\d) (.+)\n<!-- uuid: (\S+) \| ts: \S+ -->\n\n", re.M)
    seen = set()
    for save_dir in sorted((p for p in RAW.glob("*") if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name)):
        for md in sorted((save_dir / "conversation").glob("*.md")):
            text = md.read_text(encoding="utf-8")
            heads = list(pattern.finditer(text))
            for i, head in enumerate(heads):
                if head.group(3) in seen:
                    continue  # later saves repeat earlier turns; index each turn once
                seen.add(head.group(3))
                body = text[head.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip()
                db.execute(
                    "insert into turns(save, day, time, speaker, uuid, body) values(?,?,?,?,?,?)",
                    (int(save_dir.name), md.stem, head.group(1), head.group(2), head.group(3), body),
                )
    turns = db.execute("select id, save, day, time, speaker, uuid, body from turns order by day, time, id").fetchall()
    skip = ledger.not_decisions()
    indexdb.fill(db, turns, skip)
    db.commit()
    write_index_state(db)
    db.close()


def write_index_state(db):
    """Record what the index holds, so every prompt can check it cheaply against raw/ before trusting a search."""
    saves, sessions = [], {}
    for save_dir, manifest in manifests():
        end = manifest.get("line_end", manifest["transcript_lines"])
        saves.append({
            "save": int(save_dir.name),
            "session_id": manifest["session_id"],
            "saved_at": manifest["saved_at"],
            "line_start": manifest.get("line_start", 0),
            "line_end": end,
            "turns": manifest["turns"],
            "files": len(manifest["files"]),
        })
        sessions[manifest["session_id"]] = max(sessions.get(manifest["session_id"], 0), end)
    latest = db.execute("select day, time, speaker, uuid from turns order by day desc, time desc limit 1").fetchone()
    state = {
        "built_at": datetime.datetime.now(KST).isoformat(),
        "turns_indexed": db.execute("select count(*) from turns").fetchone()[0],
        "chunks_indexed": db.execute("select count(*) from chunks").fetchone()[0],
        "chunk_rules": {"chars": chunk.CHUNK_CHARS, "overlap": chunk.CHUNK_OVERLAP,
                        "min_coverage": search.MIN_COVERAGE},
        "latest_turn": dict(zip(("day", "time", "speaker", "uuid"), latest)) if latest else None,
        "sessions_last_line": sessions,
        "saves": saves,
    }
    INDEX_STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def unique_turns():
    uuids = set()
    for md in RAW.glob("*/conversation/*.md"):
        uuids.update(re.findall(r"^<!-- uuid: (\S+) \|", md.read_text(encoding="utf-8"), re.M))
    return len(uuids)
