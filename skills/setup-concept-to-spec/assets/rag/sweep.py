"""Save quiet sessions that no hook of their own will save.

A session is saved by its own Stop hook (SAVE_CHARS or SAVE_INTERVAL) and SessionEnd hook. A session that stops
taking turns, or was forked and left before the hooks existed, never fires them again, so its last talk would stay
unsaved. Any session's Stop hook starts this sweep (at most once per SWEEP_EVERY); it saves every session of this
project that has unsaved talk and has been quiet for SAVE_INTERVAL.

  python3 sweep.py          run the sweep now
"""
import datetime
import os

from config import PROJECT_DIR, SAVE_INTERVAL, STATE, all_transcripts

SWEEP_EVERY = datetime.timedelta(hours=1)
STAMP = STATE / "sweep.stamp"


def should_save(modified, new_chars, now):
    """Save when the transcript holds talk the index does not have and has not changed for SAVE_INTERVAL."""
    return new_chars > 0 and now - modified >= SAVE_INTERVAL


def new_chars(path, known):
    """Visible characters of turns whose uuid the index does not have (a fork shares its start with its parent)."""
    from render import turns_of
    return sum(len(text) for uuid, _, _, text in turns_of(path) if uuid not in known)


def due(now):
    """True when the last sweep started SWEEP_EVERY ago or never."""
    if not STAMP.exists():
        return True
    last = datetime.datetime.fromtimestamp(STAMP.stat().st_mtime, tz=datetime.timezone.utc)
    return now - last >= SWEEP_EVERY


def run():
    import indexdb
    import pipeline
    from config import INDEX
    known = {uuid for (uuid,) in indexdb.connect(INDEX).execute("select uuid from turns")}
    now = datetime.datetime.now(datetime.timezone.utc)
    STATE.mkdir(exist_ok=True)
    STAMP.touch()
    results = []
    for path in all_transcripts(PROJECT_DIR):
        modified = datetime.datetime.fromtimestamp(path.stat().st_mtime, tz=datetime.timezone.utc)
        if now - modified < SAVE_INTERVAL:
            continue  # active: its own hooks decide (and reading it costs time)
        if should_save(modified, new_chars(path, known), now):
            results.append(f"{path.stem[:8]}: " + " | ".join(pipeline.run_save(path.stem, force=True)))
    return results


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print("\n".join(run()) or "sweep: nothing to save")
