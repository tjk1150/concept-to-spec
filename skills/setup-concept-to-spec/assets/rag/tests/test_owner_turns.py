"""ledger.py turns: every owner message of one session, saved or not, with its ledger status. The first interview
writes decisions only when it ends, so the owner's earlier answers are linked afterwards by uuid.

Run: python3 -m unittest discover -s tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ledger  # noqa: E402


def line(kind, uuid, stamp, text):
    content = text if kind == "user" else [{"type": "text", "text": text}]
    return json.dumps({"type": kind, "uuid": uuid, "timestamp": stamp, "message": {"role": kind, "content": content}},
                      ensure_ascii=False)


class OwnerTurns(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp())
        (base / "projects").mkdir()
        (base / "projects" / "s1.jsonl").write_text("\n".join([
            line("user", "u1", "2026-12-02T08:00:00Z", "인터뷰해 줘. 회의록 요약 도구"),
            line("assistant", "a1", "2026-12-02T08:00:05Z", "Q1. 무엇을 해결하나요?"),
            line("user", "u2", "2026-12-02T08:01:00Z", "가로 하자"),
        ]) + "\n", encoding="utf-8")
        for patch in (mock.patch.object(ledger, "PROJECT_DIR", base / "projects"),
                      mock.patch.object(ledger, "LEDGER", base / "ledger.json")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_lists_every_owner_message_oldest_first_with_no_status_yet(self):
        rows = ledger.owner_turns("s1")
        self.assertEqual([(r["uuid"], r["status"]) for r in rows], [("u1", "-"), ("u2", "-")])
        self.assertEqual(rows[1]["text"], "가로 하자")
        self.assertEqual(rows[0]["at"], "2026-12-02 17:00:00")

    def test_shows_the_status_once_a_message_is_marked(self):
        ledger.mark("u2", "linked", ["D-001"], source="interview")
        self.assertEqual([r["status"] for r in ledger.owner_turns("s1")], ["-", "linked D-001"])

    def test_a_saved_message_the_index_left_pending_still_shows_as_unclassified(self):
        ledger.save({"u1": {"status": "pending", "decisions": [], "source": "auto", "at": "2026-12-02 17:00:00",
                            "text": "인터뷰해 줘"}})
        self.assertEqual([r["status"] for r in ledger.owner_turns("s1")], ["-", "-"])

    def test_printed_text_folds_newlines_and_runs_of_spaces(self):
        self.assertEqual(ledger.one_line("README 가 길어.\n\n간결하게   써 줘"), "README 가 길어. 간결하게 써 줘")

    def test_an_unknown_session_has_no_turns(self):
        self.assertEqual(ledger.owner_turns("missing"), [])


if __name__ == "__main__":
    unittest.main()
