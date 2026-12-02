"""Tests for the ledger's source mark and the policy-writing view (D-276): the planning content, read in one place.

Run: python3 -m unittest discover -s tests
"""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ledger  # noqa: E402

POLICY = """# MAKE

### MAKE-01 제목
- 상태: 확정 · 개정 1
- 근거: D-010
"""
README = "# 정책\n\n## 정책 밖 결정\n\n| 결정 | 사는 곳 |\n| --- | --- |\n| D-020 | 작업 방식 |\n"
TURNS = [
    ("2026-11-27", "10:00:01", "Claude", "c0", "Q3. 마스터 코드로 몇 명이 들어오나요? 가: 수백 명, 나: 한 반"),
    ("2026-11-27", "10:00:02", "소유자", "p1", "가로 하자"),
    ("2026-11-27", "10:00:03", "Claude", "c1", "D-010 으로 적었습니다"),
    ("2026-11-27", "10:00:04", "소유자", "w1", "feature 브랜치에서 작업하자"),
    ("2026-11-27", "10:00:05", "Claude", "c2", "D-020 으로 적었습니다"),
    ("2026-11-27", "10:00:06", "소유자", "n1", "한글로 설명해"),
    ("2026-11-27", "10:00:07", "Claude", "c3", "| 가 | 문서에 한 벌 |\n| 나 | 그룹마다 |\nD-030 으로 적겠습니다"),
    ("2026-11-27", "10:00:08", "소유자", "o1", "가로 하자"),
    ("2026-11-27", "10:00:09", "Claude", "c4", "D-031 로 적었습니다"),
]


class PolicyView(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp())
        (base / "policy").mkdir()
        (base / "policy" / "make.md").write_text(POLICY, encoding="utf-8")
        (base / "policy" / "README.md").write_text(README, encoding="utf-8")
        db = sqlite3.connect(base / "rag.sqlite")
        db.execute("create table turns(id integer primary key, save integer, day text, time text, speaker text, uuid text, body text)")
        db.executemany("insert into turns(save, day, time, speaker, uuid, body) values(1,?,?,?,?,?)", TURNS)
        db.commit()
        self.saved = (ledger.INDEX, ledger.LEDGER, ledger.POLICY_DIR)
        ledger.INDEX, ledger.LEDGER, ledger.POLICY_DIR = base / "rag.sqlite", base / "ledger.json", base / "policy"
        ledger.refresh()
        ledger.mark("n1", "not-a-decision")

    def tearDown(self):
        ledger.INDEX, ledger.LEDGER, ledger.POLICY_DIR = self.saved

    def test_the_view_holds_product_rules_with_the_question_they_answer_and_their_policy(self):
        rows = ledger.policy_view()
        self.assertEqual([r["uuid"] for r in rows], ["p1"])
        self.assertIn("마스터 코드로 몇 명", rows[0]["question"])
        self.assertEqual((rows[0]["decisions"], rows[0]["policies"]), (["D-010"], ["MAKE-01"]))

    def test_a_source_mark_is_kept_and_filters_the_view(self):
        ledger.mark("p1", "linked", ["D-010"], source="interview")
        self.assertEqual(ledger.load()["p1"]["origin"], "interview")
        self.assertEqual([r["uuid"] for r in ledger.policy_view(origin="interview")], ["p1"])
        self.assertEqual(ledger.policy_view(origin="dev"), [])

    def test_backfill_infers_the_origin_from_the_question_and_keeps_hand_origins(self):
        ledger.mark("w1", "linked", ["D-020"], source="dev")
        counts = ledger.backfill_origin()
        data = ledger.load()
        self.assertEqual((data["p1"]["origin"], data["p1"].get("origin_inferred")), ("interview", True))
        self.assertEqual((data["w1"]["origin"], data["w1"].get("origin_inferred")), ("dev", None))
        self.assertEqual(data["o1"]["origin"], "interview")
        self.assertEqual(counts, {"interview": 2, "dev": 0})

    def test_a_refresh_keeps_the_inferred_origin_of_auto_rows(self):
        ledger.backfill_origin()
        ledger.refresh()
        data = ledger.load()
        self.assertEqual((data["p1"]["origin"], data["p1"].get("origin_inferred")), ("interview", True))
        self.assertEqual(ledger.backfill_origin(), {"interview": 0, "dev": 0})

    def test_the_interview_pattern_reads_common_question_shapes_and_skips_progress_reports(self):
        from constants import INTERVIEW_QUESTION
        for asked in ("이대로 맞으면 '예'라고 해 주세요.", "- 가. 상한을 둡니다\n- 나. 두지 않습니다", "v2 그대로 둘까요?",
                      "**Q-03**: 몇 명이 들어오나요?", "어느 쪽으로 정할까요?"):
            self.assertTrue(INTERVIEW_QUESTION.search(asked), asked)
        from constants import OPTION_ANSWER
        for answer in ("가로 하자", "나 + W-3 으로", "예 맞아.", "응"):
            self.assertTrue(OPTION_ANSWER.match(answer), answer)
        self.assertFalse(OPTION_ANSWER.match("예전에는 달랐어"))
        for told in ("질문 3 을 반영했습니다. D-151 로 적었습니다.", "제 추천(추천)대로 적었습니다."):
            self.assertFalse(INTERVIEW_QUESTION.search(told), told)

    def test_mark_refuses_a_bad_status_or_decision_id(self):
        with self.assertRaises(ValueError):
            ledger.mark("p1", "decided")
        with self.assertRaises(ValueError):
            ledger.mark("p1", "linked", ["D-1"])


if __name__ == "__main__":
    unittest.main()
