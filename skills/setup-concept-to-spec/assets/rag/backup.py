"""Mirror raw/ to a second place so one lost Desktop folder loses nothing. Copies only; never deletes in either place.

Target: iCloud Drive/<project>-rag-backup when iCloud Drive exists, else ~/Documents/<project>-rag-backup.
A file already in the target with the same hash is skipped. A file in the target with a different hash is a FAIL:
raw files never change, so a difference means one side was damaged, and a person must look.
"""
import hashlib
import shutil
from pathlib import Path

from config import ICLOUD, PROJECT_NAME, RAW


def target():
    return (ICLOUD if ICLOUD.exists() else Path.home() / "Documents") / f"{PROJECT_NAME}-rag-backup"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mirror():
    """Return a one-line result: copied, same, and conflicts."""
    base = target() / "raw"
    copied = same = 0
    conflicts = []
    for source in sorted(p for p in RAW.rglob("*") if p.is_file()):
        copy = base / source.relative_to(RAW)
        if copy.exists():
            if digest(copy) == digest(source):
                same += 1
            else:
                conflicts.append(str(source.relative_to(RAW)))
            continue
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, copy)
        if digest(copy) != digest(source):
            conflicts.append(f"{source.relative_to(RAW)} (copy hash differs)")
        copied += 1
    head = f"backup {base}: copied {copied}, same {same}"
    return head if not conflicts else head + f", FAIL {len(conflicts)}: " + ", ".join(conflicts[:5])
