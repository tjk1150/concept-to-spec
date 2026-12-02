"""Tests for transcripts of sessions that moved into a git worktree.

A session that enters a worktree (EnterWorktree) keeps its id but writes its transcript to a sibling folder named after
the worktree path (<project folder>--claude-worktrees-<name>). Every lookup must find it there too, or the session's
talk after the move is never saved and the ledger cannot read its last owner message.

Run: python3 -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import ledger  # noqa: E402
import store  # noqa: E402

LINE = {"type": "user", "uuid": "u1", "timestamp": "2026-11-30T07:00:00Z", "message": {"content": "선으로 이어 줘"}}


class WorktreeTranscripts(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.project = base / "-Users-me-my-app"
        self.worktree = base / "-Users-me-my-app--claude-worktrees-feature"
        self.other = base / "-Users-me-my-app-other"  # another project whose name only starts the same way
        for folder in (self.project, self.worktree, self.other):
            folder.mkdir()
        self.text = json.dumps(LINE, ensure_ascii=False) + "\n"
        self.saved = (store.PROJECT_DIR, store.RAW, store.STATE)
        store.PROJECT_DIR, store.RAW, store.STATE = self.project, base / "raw", base / "state"

    def tearDown(self):
        store.PROJECT_DIR, store.RAW, store.STATE = self.saved

    def write(self, folder, session, age=0):
        path = folder / f"{session}.jsonl"
        path.write_text(self.text, encoding="utf-8")
        stamp = time.time() - age
        os.utime(path, (stamp, stamp))
        return path

    def test_a_session_that_moved_into_a_worktree_is_found_there(self):
        moved = self.write(self.worktree, "s1")
        self.assertEqual(config.transcript_path("s1", self.project), moved)

    def test_the_newest_copy_wins_when_both_folders_hold_the_session(self):
        self.write(self.project, "s1", age=3600)
        newer = self.write(self.worktree, "s1")
        self.assertEqual(config.transcript_path("s1", self.project), newer)

    def test_a_missing_session_points_at_the_project_folder(self):
        self.assertEqual(config.transcript_path("gone", self.project), self.project / "gone.jsonl")

    def test_every_transcript_is_listed_once_and_other_projects_stay_out(self):
        self.write(self.project, "s1", age=3600)
        self.write(self.worktree, "s1")
        self.write(self.worktree, "s2")
        self.write(self.other, "s3")
        listed = config.all_transcripts(self.project)
        self.assertEqual(sorted(path.stem for path in listed), ["s1", "s2"])
        self.assertEqual(next(path for path in listed if path.stem == "s1").parent, self.worktree)

    def test_a_session_in_a_worktree_is_due_for_its_first_save(self):
        self.write(self.worktree, "s1")
        self.assertEqual(store.due("s1"), (True, "never saved"))

    def test_the_ledger_marks_the_last_owner_message_of_a_worktree_session(self):
        self.write(self.worktree, "s1")
        saved = ledger.PROJECT_DIR
        ledger.PROJECT_DIR = self.project
        try:
            self.assertEqual(ledger.session_transcript("s1"), self.worktree / "s1.jsonl")
            self.assertEqual(ledger.last_owner_uuid(ledger.session_transcript("s1")), "u1")
        finally:
            ledger.PROJECT_DIR = saved


if __name__ == "__main__":
    unittest.main()
