"""Check that every save still matches the live transcript it came from.

For every session: each save's source_sha256 == the sha256 of its line range in the live transcript (saves keep
the hash, not the transcript). It also reports lines written after the last save (not yet saved).
"""
import hashlib

import store
from config import PROJECT_DIR, transcript_path


def check():
    """For every session: each save's source_sha256 equals the sha256 of the same line range of the live transcript."""
    by_session = {}
    for save_dir, manifest in store.manifests():
        by_session.setdefault(manifest["session_id"], []).append(manifest)
    report, ok = [], True
    for session_id, saves in by_session.items():
        source = transcript_path(session_id, PROJECT_DIR)
        if not source.exists():
            report.append(f"{session_id[:8]}: saves {[m['save'] for m in saves]}, live transcript gone (cannot compare)")
            continue
        live = source.read_bytes().splitlines(keepends=True)
        differs = [m["save"] for m in saves
                   if hashlib.sha256(b"".join(live[m["line_start"]:m["line_end"]])).hexdigest() != m["source_sha256"]]
        saved_lines = max(m["line_end"] for m in saves)
        ok &= not differs
        report.append(f"{session_id[:8]}: saves {[m['save'] for m in saves]}, saved {saved_lines} lines "
                      f"{'== live' if not differs else f'DIFFERS from live in saves {differs}'}, "
                      f"unsaved {len(live) - saved_lines} lines")
    return ok, report


if __name__ == "__main__":
    ok, lines = check()
    print("\n".join(lines))
    print("ok" if ok else "FAIL")
