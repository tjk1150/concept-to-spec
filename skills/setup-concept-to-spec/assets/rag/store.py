"""Saves: the visible conversation of new transcript lines into the next raw/<N>, with a manifest of hashes."""
import datetime
import hashlib
import json
import shutil
import sys

import index
from config import KST, PROJECT_DIR, RAW, SAVE_CHARS, SAVE_INTERVAL, STATE, transcript_path
from render import render, sha256, turns_of


def save_dirs():
    return sorted((p for p in RAW.glob("*") if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name))


def next_save_number():
    numbers = [int(p.name) for p in RAW.glob("*") if p.is_dir() and p.name.isdigit()]
    return max(numbers, default=0) + 1


def manifests():
    for save_dir in sorted((p for p in RAW.glob("*") if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name)):
        path = save_dir / "manifest.json"
        if path.exists():
            yield save_dir, json.loads(path.read_text(encoding="utf-8"))


def complete_lines(lines):
    """Lines Claude Code has finished writing: a last line without its newline is still being written."""
    return lines[:-1] if lines and not lines[-1].endswith(b"\n" if isinstance(lines[-1], bytes) else "\n") else lines


def last_saved_line(session_id):
    """Line count of the session transcript already saved (saves before line ranges counted the whole file)."""
    end = 0
    for _, manifest in manifests():
        if manifest["session_id"] == session_id:
            end = max(end, manifest.get("line_end", manifest["transcript_lines"]))
    return end


def unsaved_chars(session_id):
    """(visible characters added since the last save, current line count) for a live transcript."""
    source = transcript_path(session_id, PROJECT_DIR)
    with open(source, encoding="utf-8") as handle:
        lines = complete_lines(handle.readlines())
    start = last_saved_line(session_id)
    if start >= len(lines):
        return 0, len(lines)
    tmp = STATE / f"{session_id}.pending.jsonl"
    tmp.parent.mkdir(exist_ok=True)
    tmp.write_text("".join(lines[start:]), encoding="utf-8")
    try:
        chars = sum(len(text) for _, _, _, text in turns_of(tmp))
    finally:
        tmp.unlink(missing_ok=True)
    return chars, len(lines)


def save(session_id):
    """Save the turns added since the last save as the visible conversation.

    The transcript slice is read, rendered to raw/<N>/conversation/<day>.md (owner words, Claude text, question
    cards, notices) and dropped. Tool calls, tool output, code and side files (subagents, tool-results) are not kept.
    The manifest keeps the line range and the sha256 of the source slice, so the save can still be checked against
    the live transcript while it exists, and the sha256 of every file kept.
    """
    source_jsonl = transcript_path(session_id, PROJECT_DIR)
    if not source_jsonl.exists():
        sys.exit(f"no transcript at {source_jsonl}")
    with open(source_jsonl, "rb") as handle:
        raw_lines = complete_lines(handle.readlines())
    start, end = last_saved_line(session_id), len(raw_lines)
    if start >= end:
        print(f"nothing new for {session_id}")
        return
    number = next_save_number()
    slice_bytes = b"".join(raw_lines[start:end])
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"{session_id}.slice.jsonl"
    build = STATE / f"{session_id}.save"  # built here, moved to raw/<N> only when complete
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir()
    tmp.write_bytes(slice_bytes)
    try:
        turn_count = render(build, tmp)
    finally:
        tmp.unlink(missing_ok=True)
    files = {}
    for kept in sorted(p for p in build.rglob("*") if p.is_file()):
        digest = sha256(kept)
        files[str(kept.relative_to(build))] = {"sha256": digest, "source_sha256": digest, "bytes": kept.stat().st_size}
    manifest = {
        "save": number,
        "session_id": session_id,
        "saved_at": datetime.datetime.now(KST).isoformat(),
        "line_start": start,
        "line_end": end,
        "transcript_lines": end - start,
        "source_sha256": hashlib.sha256(slice_bytes).hexdigest(),
        "source_bytes": len(slice_bytes),
        "turns": turn_count,
        "files": files,
    }
    (build / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    RAW.mkdir(parents=True, exist_ok=True)
    build.rename(RAW / str(number))
    index.build_index()
    print(f"saved raw/{number}: lines {start}-{end}, {len(files)} files, {turn_count} turns")
    return number


def rerender_all():
    """Render every save again from its live transcript slice, when the slice still hashes to source_sha256.

    Used when the reader learns to see more of a transcript (queued owner messages). A save whose slice no longer
    matches, or whose transcript is gone, is left as it was and reported as skipped."""
    done, skipped = [], []
    for save_dir in save_dirs():
        manifest_path = save_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source_jsonl = transcript_path(manifest['session_id'], PROJECT_DIR)
        if not source_jsonl.exists():
            skipped.append(manifest["save"])
            continue
        with open(source_jsonl, "rb") as handle:
            lines = handle.readlines()
        slice_bytes = b"".join(lines[manifest["line_start"]:manifest["line_end"]])
        if hashlib.sha256(slice_bytes).hexdigest() != manifest["source_sha256"]:
            skipped.append(manifest["save"])
            continue
        STATE.mkdir(parents=True, exist_ok=True)
        tmp, build = STATE / f"rerender-{manifest['save']}.jsonl", STATE / f"rerender-{manifest['save']}"
        shutil.rmtree(build, ignore_errors=True)
        tmp.write_bytes(slice_bytes)
        try:
            turn_count = render(build, tmp)
        finally:
            tmp.unlink(missing_ok=True)
        files = {}
        for kept in sorted(p for p in build.rglob("*") if p.is_file()):
            digest = sha256(kept)
            files[str(kept.relative_to(build))] = {"sha256": digest, "source_sha256": digest, "bytes": kept.stat().st_size}
        shutil.rmtree(save_dir / "conversation", ignore_errors=True)
        (build / "conversation").rename(save_dir / "conversation")
        shutil.rmtree(build, ignore_errors=True)
        manifest_path.write_text(json.dumps({**manifest, "turns": turn_count, "files": files}, ensure_ascii=False, indent=2), encoding="utf-8")
        done.append(manifest["save"])
    index.build_index()
    return {"rerendered": done, "skipped": skipped}


def last_save_time(session_id):
    times = [m["saved_at"] for _, m in manifests() if m["session_id"] == session_id]
    return datetime.datetime.fromisoformat(max(times)) if times else None


def due(session_id):
    """(due, reason). Due when SAVE_CHARS visible characters piled up since the last save, or SAVE_INTERVAL passed
    with anything new (or the session was never saved)."""
    if not transcript_path(session_id, PROJECT_DIR).exists():
        return False, "no transcript"
    chars, lines = unsaved_chars(session_id)
    if chars == 0:
        return False, "nothing new"
    if chars >= SAVE_CHARS:
        return True, f"{chars} >= {SAVE_CHARS} characters"
    last = last_save_time(session_id)
    if last is None:
        return True, "never saved"
    waited = datetime.datetime.now(last.tzinfo) - last
    if waited >= SAVE_INTERVAL:
        return True, f"{chars} characters and {waited} since last save"
    return False, f"{chars} < {SAVE_CHARS} characters, {waited} since last save"
