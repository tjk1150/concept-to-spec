"""Checks: quick (every prompt: sizes and counts) and full (every hash, every render)."""
import json
import re
import sqlite3

from config import INDEX, INDEX_STATE, RAW
from index import unique_turns
from render import sha256


def nothing_saved(saves):
    """No save and no index: the project has not saved a conversation yet, so there is nothing to disagree."""
    return not saves and not INDEX.exists()


def quick_verify_problems():
    """Cheap check for every prompt: manifests present, file sizes unchanged, index matches the saves. Returns problems."""
    problems = []
    saves = [p for p in RAW.glob("*") if p.is_dir() and p.name.isdigit()]
    if nothing_saved(saves):
        return problems
    if not saves:
        problems.append("no raw/<N> saves")
    for save_dir in saves:
        manifest_path = save_dir / "manifest.json"
        if not manifest_path.exists():
            problems.append(f"raw/{save_dir.name}: manifest.json missing")
            continue
        for relative, meta in json.loads(manifest_path.read_text(encoding="utf-8"))["files"].items():
            path = save_dir / relative
            if not path.exists() or path.stat().st_size != meta["bytes"]:
                problems.append(f"raw/{save_dir.name}/{relative}: missing or size changed")
    if not INDEX.exists() or not INDEX_STATE.exists():
        problems.append("index/rag.sqlite or index/index_state.json missing")
    else:
        state = json.loads(INDEX_STATE.read_text(encoding="utf-8"))
        indexed = sqlite3.connect(INDEX).execute("select count(*) from turns").fetchone()[0]
        if not (indexed == state["turns_indexed"] == unique_turns()):
            problems.append(f"index {indexed}, index_state {state['turns_indexed']}, saves {unique_turns()} turns disagree")
        on_disk = sorted(int(p.name) for p in saves)
        if [entry["save"] for entry in state["saves"]] != on_disk:
            problems.append(f"index_state lists saves {[e['save'] for e in state['saves']]}, raw/ has {on_disk}")
    return problems


def quick_verify():
    problems = quick_verify_problems()
    for problem in problems:
        print(f"FAIL {problem}")
    print("ok" if not problems else f"failed: {len(problems)} problem(s)")
    return not problems


TURN_HEAD = re.compile(r"^<!-- uuid: ", re.M)


def check_save(save_dir):
    """Problems with one save: every listed file present and unchanged, and its conversation holds manifest['turns']."""
    manifest_path = save_dir / "manifest.json"
    if not manifest_path.exists():
        return [f"raw/{save_dir.name}: manifest.json missing"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems = []
    for relative, meta in manifest["files"].items():
        path = save_dir / relative
        if not path.exists():
            problems.append(f"raw/{save_dir.name}/{relative}: missing")
        elif sha256(path) != meta["sha256"]:
            problems.append(f"raw/{save_dir.name}/{relative}: changed since save")
    turns = sum(len(TURN_HEAD.findall(md.read_text(encoding="utf-8"))) for md in (save_dir / "conversation").glob("*.md"))
    if turns != manifest["turns"]:
        problems.append(f"raw/{save_dir.name}: conversation holds {turns} turns, manifest says {manifest['turns']}")
    return problems


def verify():
    problems = []
    saves = sorted((p for p in RAW.glob("*") if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name))
    if nothing_saved(saves):
        print("ok (nothing saved yet)")
        return True
    if not saves:
        problems.append("no raw/<N> saves")
    for save_dir in saves:
        problems += check_save(save_dir)
    if not INDEX.exists():
        problems.append("index/rag.sqlite missing")
    else:
        indexed = sqlite3.connect(INDEX).execute("select count(*) from turns").fetchone()[0]
        if indexed != unique_turns():
            problems.append(f"index has {indexed} turns, saves have {unique_turns()} distinct turns")
    for problem in problems:
        print(f"FAIL {problem}")
    print("ok" if not problems else f"failed: {len(problems)} problem(s)")
    return not problems


if __name__ == "__main__":
    import sys
    sys.exit(0 if verify() else 1)
