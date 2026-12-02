"""Paths and settings shared by every RAG module. Change a location here, nowhere else."""
import datetime
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"
INDEX = ROOT / "index" / "rag.sqlite"
INDEX_STATE = ROOT / "index" / "index_state.json"
STATE = ROOT / "state"
SETUP_REPORT = STATE / "setup-report.md"  # the setup skill's installer writes it; the next Stop hook tells it once
LOG = ROOT / "hooks.log"
SESSIONS = ROOT / "sessions"  # turns the hooks of other agents keep (capture.py); read like Claude Code transcripts
LEDGER = ROOT / "ledger" / "ledger.json"
SYNONYMS_FILE = ROOT / "synonyms.tsv"
EVALSET_FILE = ROOT / "evalset.tsv"

# The project is the folder that holds rag/. Claude Code names a project's transcript folder after its path with every
# character other than a letter or digit replaced by "-" (/Users/me/my_app -> -Users-me-my-app).
PROJECT = str(ROOT.parent)
PROJECT_NAME = ROOT.parent.name
PROJECT_DIR = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", PROJECT)
POLICY_DIR = Path(PROJECT) / "docs" / "policy"
DECISIONS = Path(PROJECT) / "docs" / "decisions.tsv"

ICLOUD = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
KST = datetime.timezone(datetime.timedelta(hours=9))

# Save point. A session is saved when the visible dialogue added since its last save reaches SAVE_CHARS
# (measured: one compaction window held 78k-176k visible characters, median about 102k; 20k keeps at most about a
# fifth of a window unsaved). SAVE_INTERVAL also saves a quieter session that never reaches SAVE_CHARS.
SAVE_CHARS = 20000
SAVE_INTERVAL = datetime.timedelta(hours=2)


def transcript_dirs(project_dir=PROJECT_DIR):
    """The project's transcript folder, its worktree siblings, and rag/sessions. A session that enters a git worktree
    keeps its id but writes the rest of its transcript to <project folder>--claude-worktrees-<name>. Agents other than
    Claude Code keep their turns in rag/sessions (SESSIONS is read at call time so a test can point it elsewhere)."""
    return [project_dir] + sorted(project_dir.parent.glob(project_dir.name + "--claude-worktrees-*")) + [SESSIONS]


def transcript_path(session_id, project_dir=PROJECT_DIR):
    """The newest existing transcript of a session, or the project folder's path when none exists yet."""
    found = [folder / f"{session_id}.jsonl" for folder in transcript_dirs(project_dir)]
    found = [path for path in found if path.exists()]
    return max(found, key=lambda path: path.stat().st_mtime) if found else project_dir / f"{session_id}.jsonl"


def all_transcripts(project_dir=PROJECT_DIR):
    """One transcript per session across the project folder and its worktree siblings, the newest copy of each."""
    newest = {}
    for folder in transcript_dirs(project_dir):
        for path in folder.glob("*.jsonl"):
            kept = newest.get(path.stem)
            if kept is None or path.stat().st_mtime > kept.stat().st_mtime:
                newest[path.stem] = path
    return [newest[stem] for stem in sorted(newest)]


def project_label(repo=Path(PROJECT)):
    """The project's name from project.config.json at the repo root; the repo folder's name when the file is missing or
    has no usable name. Project values live in that file, never in this code."""
    try:
        name = json.loads((Path(repo) / "project.config.json").read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        name = None
    return name.strip() if isinstance(name, str) and name.strip() else Path(repo).name
