"""Tests for slim saves (D-275): a save keeps the visible conversation and the hash of the source lines, not the
transcript itself, its tool output or its side files.

Run: python3 -m unittest discover -s tests
"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import completeness  # noqa: E402
import index  # noqa: E402
import store  # noqa: E402
import verify  # noqa: E402

SESSION = "s1"
LINES = [
    {"type": "user", "uuid": "u1", "timestamp": "2026-11-27T01:00:00Z", "message": {"content": "마스터 코드는 7일 뒤 만료"}},
    {"type": "assistant", "uuid": "a1", "timestamp": "2026-11-27T01:00:01Z",
     "message": {"content": [{"type": "text", "text": "D-300 으로 적었습니다"},
                             {"type": "tool_use", "name": "Write", "input": {"content": "x" * 5000}}]}},
    {"type": "user", "uuid": "t1", "timestamp": "2026-11-27T01:00:02Z",
     "message": {"content": [{"type": "tool_result", "content": "y" * 5000}]}},
]


QUEUED = [
    {"type": "attachment", "uuid": "q1", "timestamp": "2026-11-27T01:00:03Z",
     "attachment": {"type": "queued_command", "prompt": "이것도 해야해", "origin": {"kind": "human"}}},
    {"type": "attachment", "uuid": "q2", "timestamp": "2026-11-27T01:00:04Z",
     "attachment": {"type": "queued_command", "prompt": "<agent-message>보고</agent-message>", "isMeta": True,
                    "origin": {"kind": "peer", "from": "agent"}}},
]


class SlimSave(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.project, self.raw, self.state = base / "project", base / "raw", base / "state"
        self.project.mkdir()
        (self.project / SESSION / "subagents").mkdir(parents=True)
        (self.project / SESSION / "subagents" / "agent.jsonl").write_text("z" * 5000)
        self.text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in LINES)
        (self.project / f"{SESSION}.jsonl").write_text(self.text, encoding="utf-8")
        self.saved = (store.PROJECT_DIR, store.RAW, store.STATE, store.index.build_index, verify.RAW,
                      completeness.PROJECT_DIR, index.RAW)
        store.PROJECT_DIR, store.RAW, store.STATE = self.project, self.raw, self.state
        verify.RAW, completeness.PROJECT_DIR, index.RAW = self.raw, self.project, self.raw
        store.index.build_index = lambda: None

    def tearDown(self):
        (store.PROJECT_DIR, store.RAW, store.STATE, store.index.build_index, verify.RAW,
         completeness.PROJECT_DIR, index.RAW) = self.saved

    def test_a_save_keeps_the_conversation_and_drops_transcript_tool_output_and_side_files(self):
        number = store.save(SESSION)
        save_dir = self.raw / str(number)
        kept = sorted(str(p.relative_to(save_dir)) for p in save_dir.rglob("*") if p.is_file())
        self.assertEqual(kept, ["conversation/2026-11-27.md", "manifest.json"])
        text = (save_dir / "conversation" / "2026-11-27.md").read_text(encoding="utf-8")
        self.assertIn("마스터 코드는 7일 뒤 만료", text)
        self.assertNotIn("x" * 100, text)

    def test_the_manifest_holds_the_hash_of_the_source_lines(self):
        manifest = json.loads((self.raw / str(store.save(SESSION)) / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source_sha256"], hashlib.sha256(self.text.encode()).hexdigest())
        self.assertEqual((manifest["line_start"], manifest["line_end"], manifest["turns"]), (0, 3, 2))

    def test_verify_passes_then_catches_an_edited_conversation(self):
        save_dir = self.raw / str(store.save(SESSION))
        self.assertEqual(verify.check_save(save_dir), [])
        md = save_dir / "conversation" / "2026-11-27.md"
        md.write_text(md.read_text(encoding="utf-8").replace("7일", "30일"), encoding="utf-8")
        self.assertTrue(verify.check_save(save_dir))

    def test_a_half_written_last_line_waits_for_the_next_save(self):
        path = self.project / f"{SESSION}.jsonl"
        path.write_text(self.text + '{"type":"user","uuid":"d","timesta', encoding="utf-8")
        self.assertEqual(store.unsaved_chars(SESSION)[1], 3)
        number = store.save(SESSION)
        manifest = json.loads((self.raw / str(number) / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["line_end"], 3)
        self.assertEqual(verify.check_save(self.raw / str(number)), [])
        self.assertEqual(sorted(p.name for p in self.raw.iterdir()), [str(number)])

    def test_a_message_sent_while_claude_works_is_saved_as_an_owner_turn(self):
        path = self.project / f"{SESSION}.jsonl"
        path.write_text(self.text + "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in QUEUED), encoding="utf-8")
        text = (self.raw / str(store.save(SESSION)) / "conversation" / "2026-11-27.md").read_text(encoding="utf-8")
        self.assertIn("소유자\n<!-- uuid: q1", text)
        self.assertIn("이것도 해야해", text)
        self.assertNotIn("보고</agent-message>", text)

    def test_rerender_refreshes_an_old_save_only_when_the_source_still_matches(self):
        number = store.save(SESSION)
        save_dir = self.raw / str(number)
        md = save_dir / "conversation" / "2026-11-27.md"
        md.write_text(md.read_text(encoding="utf-8").replace("마스터 코드는 7일 뒤 만료", ""), encoding="utf-8")
        self.assertEqual(store.rerender_all(), {"rerendered": [number], "skipped": []})
        self.assertIn("마스터 코드는 7일 뒤 만료", md.read_text(encoding="utf-8"))
        self.assertEqual(verify.check_save(save_dir), [])
        (self.project / f"{SESSION}.jsonl").write_text(self.text.replace("7일", "30일"), encoding="utf-8")
        self.assertEqual(store.rerender_all(), {"rerendered": [], "skipped": [number]})

    def test_an_owner_message_after_a_fork_notice_is_still_an_owner_turn(self):
        forked = {"type": "user", "uuid": "f1", "timestamp": "2026-11-27T01:00:05Z", "origin": {"kind": "human"},
                  "message": {"content": [{"type": "text", "text": "<system-reminder>You forked this session</system-reminder>"},
                                          {"type": "text", "text": "M3가 어떤 과정인지 알려줘"}]}}
        path = self.project / f"{SESSION}.jsonl"
        path.write_text(self.text + json.dumps(forked, ensure_ascii=False) + "\n", encoding="utf-8")
        text = (self.raw / str(store.save(SESSION)) / "conversation" / "2026-11-27.md").read_text(encoding="utf-8")
        self.assertIn("소유자\n<!-- uuid: f1", text)
        self.assertIn("M3가 어떤 과정인지 알려줘", text)
        self.assertNotIn("You forked this session", text.split("uuid: f1")[1])

    def test_completeness_matches_the_live_transcript_by_hash(self):
        store.save(SESSION)
        ok, _ = completeness.check()
        self.assertTrue(ok)
        (self.project / f"{SESSION}.jsonl").write_text(self.text.replace("7일", "30일"), encoding="utf-8")
        ok, report = completeness.check()
        self.assertFalse(ok, report)


if __name__ == "__main__":
    unittest.main()
