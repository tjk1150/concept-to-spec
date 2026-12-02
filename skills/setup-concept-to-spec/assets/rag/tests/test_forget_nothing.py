"""Tests for the 'forget nothing' rules: what the search layers drop, what the ledger keeps, what gets saved.

Run: python3 -m unittest discover -s rag/tests
"""
import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import chunk  # noqa: E402
import ledger  # noqa: E402
import summary  # noqa: E402
import sweep  # noqa: E402


def row(n, speaker, uuid, body):
    return (n, 1, "2026-11-27", f"10:00:{n:02d}", speaker, uuid, body)


TURNS = [
    row(1, "소유자", "own-1", "Q3 은 마스터 코드로 수백 명이 들어오게 하자"),
    row(2, "Claude", "cl-1", "D-061 로 적었습니다"),
    row(3, "소유자", "own-2", "진행해"),
    row(4, "Claude", "cl-2", "진행합니다"),
]


class SearchLayersDropNotADecision(unittest.TestCase):
    def test_chunks_skip_an_exchange_marked_not_a_decision(self):
        kept = [c["uuids"] for c in chunk.build_chunks(TURNS, skip={"own-2"})]
        self.assertEqual(kept, ["own-1,cl-1"])

    def test_summaries_skip_the_same_exchange(self):
        kept = [s["uuid"] for s in summary.build(TURNS, skip={"own-2"})]
        self.assertEqual(kept, ["own-1"])

    def test_a_decision_sent_right_after_a_skipped_message_stays_searchable(self):
        turns = [row(1, "소유자", "a", "잠깐 이건 아니고"), row(2, "소유자", "b", "마스터 코드는 7일 뒤 만료"),
                 row(3, "Claude", "c", "D-300 으로 적었습니다")]
        self.assertEqual([c["uuids"] for c in chunk.build_chunks(turns, skip={"a"})], ["a,b,c"])

    def test_nothing_is_skipped_without_a_mark(self):
        self.assertEqual(len(list(chunk.build_chunks(TURNS))), 2)


class DeepStillOpensSkippedTalk(unittest.TestCase):
    def test_deep_reads_an_exchange_left_out_of_the_search_layers(self):
        import sqlite3
        import search
        path = Path(tempfile.mkdtemp()) / "rag.sqlite"
        db = sqlite3.connect(path)
        db.execute("create table turns(id integer primary key, save integer, day text, time text, speaker text, uuid text, body text)")
        db.executemany("insert into turns(save, day, time, speaker, uuid, body) values(?,?,?,?,?,?)", [t[1:] for t in TURNS])
        search.index_chunks(db, [row for row in db.execute("select id, save, day, time, speaker, uuid, body from turns")], skip={"own-2"})
        db.commit()
        text = search.deep(path, "own-2")
        self.assertIn("진행해", text)
        self.assertIn("진행합니다", text)
        self.assertNotIn("마스터 코드", text)


class LedgerKeepsWhatWasMarkedEarly(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.saved = ledger.LEDGER
        ledger.LEDGER = self.dir / "ledger.json"

    def tearDown(self):
        ledger.LEDGER = self.saved

    def test_a_hand_mark_for_a_turn_not_indexed_yet_survives_merge(self):
        ledger.mark("unsaved-owner-turn", "linked", ["D-274"])
        merged = ledger.merge(ledger.load(), {"own-1": {"status": "pending", "decisions": [], "source": "auto"}})
        self.assertEqual(merged["unsaved-owner-turn"]["decisions"], ["D-274"])
        self.assertIn("own-1", merged)

    def test_pending_lists_only_unclassified_turns_oldest_first(self):
        data = {"b": {"at": "2026-11-27 10:02", "status": "pending", "text": "둘"},
                "a": {"at": "2026-11-27 10:01", "status": "pending", "text": "하나"},
                "c": {"at": "2026-11-27 10:03", "status": "not-a-decision", "text": "셋"}}
        self.assertEqual([uuid for uuid, _ in ledger.pending(data)], ["a", "b"])


class AutoLinkCountsOnlyNewDecisions(unittest.TestCase):
    ROWS = [
        ("2026-11-27", "10:00:01", "소유자", "q1", "Q3 은 수백 명이 들어오게 하자"),
        ("2026-11-27", "10:00:02", "Claude", "c1", "D-061 로 적었습니다"),
        ("2026-11-27", "10:00:03", "소유자", "q2", "M4 는 뭔데"),
        ("2026-11-27", "10:00:04", "Claude", "c2", "D-061 을 따르는 단계입니다"),
    ]

    def test_an_exchange_that_records_a_new_decision_is_linked(self):
        self.assertEqual(ledger.link_rows(self.ROWS)["q1"]["decisions"], ["D-061"])

    def test_an_exchange_that_only_mentions_an_old_decision_stays_pending(self):
        self.assertEqual(ledger.link_rows(self.ROWS)["q2"]["status"], "pending")


class StopHookSavesEvenWhenSweepFails(unittest.TestCase):
    def test_own_save_check_runs_after_a_sweep_error(self):
        import hooks
        import store
        calls = []
        saved = (hooks.start_sweep, store.due, hooks.LOG, hooks.SETUP_REPORT)
        hooks.start_sweep = lambda: (_ for _ in ()).throw(OSError("no state dir"))
        store.due = lambda session_id: (calls.append(session_id), (False, "not due"))[1]
        with tempfile.TemporaryDirectory() as folder:
            hooks.LOG = Path(folder) / "hooks.log"  # keep the made-up error out of the real rag/hooks.log
            hooks.SETUP_REPORT = Path(folder) / "setup-report.md"  # leave a real waiting setup report alone
            try:
                hooks.on_stop({"session_id": "abc"})
            finally:
                hooks.start_sweep, store.due, hooks.LOG, hooks.SETUP_REPORT = saved
        self.assertEqual(calls, ["abc"])


class LastOwnerTurn(unittest.TestCase):
    def test_finds_the_latest_owner_message_and_skips_tool_results(self):
        lines = [
            {"type": "user", "uuid": "u1", "timestamp": "2026-11-27T01:00:00Z", "message": {"content": "첫 질문"}},
            {"type": "assistant", "uuid": "a1", "timestamp": "2026-11-27T01:00:01Z",
             "message": {"content": [{"type": "text", "text": "답"}]}},
            {"type": "user", "uuid": "u2", "timestamp": "2026-11-27T01:00:02Z", "message": {"content": "그렇게 고치자"}},
            {"type": "user", "uuid": "t1", "timestamp": "2026-11-27T01:00:03Z",
             "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
        ]
        path = Path(tempfile.mkdtemp()) / "s.jsonl"
        path.write_text("\n".join(json.dumps(line, ensure_ascii=False) for line in lines) + "\n", encoding="utf-8")
        self.assertEqual(ledger.last_owner_uuid(path), "u2")


class SweepSavesQuietSessions(unittest.TestCase):
    NOW = datetime.datetime(2026, 11, 27, 12, 0, tzinfo=datetime.timezone.utc)

    def decide(self, idle_hours, unsaved_chars):
        modified = self.NOW - datetime.timedelta(hours=idle_hours)
        return sweep.should_save(modified, unsaved_chars, self.NOW)

    def test_a_quiet_session_with_unsaved_talk_is_saved(self):
        self.assertTrue(self.decide(idle_hours=3, unsaved_chars=500))

    def test_a_session_quiet_for_a_day_is_saved(self):
        self.assertTrue(self.decide(idle_hours=30, unsaved_chars=500))

    def test_an_active_session_is_left_to_its_own_hooks(self):
        self.assertFalse(self.decide(idle_hours=0.2, unsaved_chars=500))

    def test_nothing_unsaved_means_nothing_to_do(self):
        self.assertFalse(self.decide(idle_hours=30, unsaved_chars=0))


if __name__ == "__main__":
    unittest.main()
