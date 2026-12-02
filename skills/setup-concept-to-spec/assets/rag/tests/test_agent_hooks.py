"""Hooks of agents other than Claude Code (Codex CLI, Gemini CLI, Cursor).

Those agents keep their session logs in formats of their own, so the hooks write what they are given (the owner's
prompt, the agent's reply) to rag/sessions/<session>.jsonl, one line per turn, in the shape the transcript reader
already reads. Saving, the index and the ledger then work as they do for Claude Code.

Run: python3 -m unittest discover -s tests
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import capture  # noqa: E402
import config  # noqa: E402
import hooks  # noqa: E402
import pipeline  # noqa: E402
import store  # noqa: E402
from config import PROJECT  # noqa: E402
from render import turns_of  # noqa: E402

PROMPT = "회원 가입은 이메일로만 받자"
REPLY = "D-001 로 적었습니다"


def codex(event, **fields):
    return {"session_id": "codex-1", "cwd": PROJECT, "hook_event_name": event, "turn_id": "t1", "model": "m",
            "permission_mode": "default", "transcript_path": None, **fields}


def gemini(event, **fields):
    return {"session_id": "gemini-1", "cwd": PROJECT, "hook_event_name": event, "transcript_path": "/x.json",
            "timestamp": "2026-12-02T05:00:00Z", **fields}


def cursor(event, **fields):
    return {"conversation_id": "cursor-1", "generation_id": "g1", "hook_event_name": event,
            "workspace_roots": [PROJECT], **fields}


class AgentHooks(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.sessions, self.report = base / "sessions", base / "setup-report.md"
        self.due, self.started, self.questions = [], [], []
        self.saved = (capture.SESSIONS, config.SESSIONS, hooks.SETUP_REPORT, hooks.save_if_due, hooks.start_save,
                      pipeline.run_prompt, hooks.log)
        capture.SESSIONS = config.SESSIONS = self.sessions
        hooks.log = lambda message: None
        hooks.SETUP_REPORT = self.report
        hooks.save_if_due = self.due.append
        hooks.start_save = lambda session_id, force: self.started.append((session_id, force))
        pipeline.run_prompt = lambda question, **kwargs: (self.questions.append(question), ("context", ["route"]))[1]

    def tearDown(self):
        (capture.SESSIONS, config.SESSIONS, hooks.SETUP_REPORT, hooks.save_if_due, hooks.start_save,
         pipeline.run_prompt, hooks.log) = self.saved

    def call(self, action, agent, event):
        out = io.StringIO()
        with redirect_stdout(out):
            hooks.run(action, agent, event)
        text = out.getvalue().strip()
        return json.loads(text) if text else None

    def turns(self, session_id):
        path = self.sessions / f"{session_id}.jsonl"
        return [(speaker, text) for _, _, speaker, text in turns_of(path)] if path.exists() else []

    def test_codex_keeps_the_prompt_and_the_reply_and_gets_the_context(self):
        reply = self.call("prompt", "codex", codex("UserPromptSubmit", prompt=PROMPT))
        self.assertEqual(reply, {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                        "additionalContext": "[rag pipeline: route]\ncontext\n\n"
                                                        + hooks.ledger_note("codex-1")}})
        self.assertIsNone(self.call("stop", "codex", codex("Stop", last_assistant_message=REPLY,
                                                            stop_hook_active=False)))
        self.assertEqual(self.turns("codex-1"), [("소유자", PROMPT), ("Claude", REPLY)])
        self.assertEqual(self.due, ["codex-1"])

    def test_gemini_keeps_the_prompt_and_the_reply_and_gets_the_context(self):
        reply = self.call("prompt", "gemini", gemini("BeforeAgent", prompt=PROMPT))
        self.assertEqual(reply["hookSpecificOutput"]["hookEventName"], "BeforeAgent")
        self.assertIn("context", reply["hookSpecificOutput"]["additionalContext"])
        self.call("stop", "gemini", gemini("AfterAgent", prompt=PROMPT, prompt_response=REPLY, stop_hook_active=False))
        self.assertEqual(self.turns("gemini-1"), [("소유자", PROMPT), ("Claude", REPLY)])
        self.assertEqual(self.due, ["gemini-1"])

    def test_cursor_keeps_the_prompt_and_the_reply_but_cannot_take_context(self):
        self.assertEqual(self.call("prompt", "cursor", cursor("beforeSubmitPrompt", prompt=PROMPT)), {"continue": True})
        self.assertEqual(self.questions, [])
        self.call("reply", "cursor", cursor("afterAgentResponse", text=REPLY))
        self.assertIsNone(self.call("stop", "cursor", cursor("stop", status="completed", loop_count=0)))
        self.assertEqual(self.turns("cursor-1"), [("소유자", PROMPT), ("Claude", REPLY)])
        self.assertEqual(self.due, ["cursor-1"])

    def test_the_setup_report_is_told_once_in_each_agents_own_words(self):
        cases = {"codex": (codex("Stop", last_assistant_message=REPLY, stop_hook_active=False), "decision"),
                 "gemini": (gemini("AfterAgent", prompt_response=REPLY, stop_hook_active=False), "decision"),
                 "cursor": (cursor("stop", status="completed", loop_count=0), "followup_message")}
        for agent, (event, key) in cases.items():
            self.report.write_text("설치 설명", encoding="utf-8")
            reply = self.call("stop", agent, event)
            expected = {"decision": "block", "reason": "설치 설명"} if key == "decision" else {key: "설치 설명"}
            self.assertEqual(reply, expected, agent)
            self.assertFalse(self.report.exists(), agent)
            self.assertIsNone(self.call("stop", agent, event), agent)

    def test_the_setup_report_is_still_told_when_keeping_or_saving_fails(self):
        def broken(*args, **kwargs):
            raise OSError("disk full")
        saved = (hooks.save_if_due, capture.record)
        hooks.save_if_due = capture.record = broken
        try:
            self.report.write_text("설치 설명", encoding="utf-8")
            reply = self.call("stop", "codex", codex("Stop", last_assistant_message=REPLY, stop_hook_active=False))
        finally:
            hooks.save_if_due, capture.record = saved
        self.assertEqual(reply, {"decision": "block", "reason": "설치 설명"})

    def test_the_setup_report_coming_back_as_a_prompt_is_not_the_owner(self):
        # An agent may hand the continuation reason back through its prompt hook.
        report = "<setup-report>\nconcept-to-spec 설치 작업이 방금 끝났다.\n</setup-report>"
        self.assertIsNone(self.call("prompt", "codex", codex("UserPromptSubmit", prompt=report)))
        self.assertEqual(self.questions, [])
        self.assertEqual(self.turns("codex-1"), [("시스템", report)])

    def test_session_end_saves_what_is_left(self):
        self.call("end", "codex", codex("SessionEnd", reason="other"))
        self.call("end", "gemini", gemini("SessionEnd", reason="exit"))
        self.call("end", "cursor", cursor("sessionEnd"))
        self.assertEqual(self.started, [("codex-1", True), ("gemini-1", True), ("cursor-1", True)])

    def test_a_message_from_another_session_gets_no_context_and_is_kept_as_system(self):
        message = '<cross-session-message from="local_1">소유자 답: (A)</cross-session-message>'
        self.assertIsNone(self.call("prompt", "codex", codex("UserPromptSubmit", prompt=message)))
        self.assertEqual(self.questions, [])
        self.assertEqual(self.turns("codex-1"), [("시스템", message)])

    def test_claude_code_writes_nothing_here_because_it_keeps_its_own_transcript(self):
        self.call("prompt", "claude", {"session_id": "claude-1", "cwd": PROJECT, "prompt": PROMPT})
        self.assertFalse(self.sessions.exists())

    def test_sessions_outside_the_project_are_left_alone(self):
        self.call("prompt", "codex", {**codex("UserPromptSubmit", prompt=PROMPT), "cwd": "/tmp"})
        self.call("prompt", "cursor", {**cursor("beforeSubmitPrompt", prompt=PROMPT), "workspace_roots": ["/tmp"]})
        self.assertFalse(self.sessions.exists())
        self.assertEqual(self.questions, [])

    def test_a_session_id_that_is_not_a_plain_name_is_not_used_as_a_file_name(self):
        self.call("prompt", "codex", {**codex("UserPromptSubmit", prompt=PROMPT), "session_id": "../../escape"})
        self.assertFalse(self.sessions.exists())
        self.assertFalse((self.sessions.parent.parent / "escape.jsonl").exists())


class KeptTurnsAreSaved(unittest.TestCase):
    """A session kept under rag/sessions is found and saved like a Claude Code transcript."""

    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.saved = (capture.SESSIONS, config.SESSIONS, store.PROJECT_DIR, store.RAW, store.STATE,
                      store.index.build_index)
        capture.SESSIONS = config.SESSIONS = base / "sessions"
        store.PROJECT_DIR, store.RAW, store.STATE = base / "claude-projects", base / "raw", base / "state"
        store.index.build_index = lambda: None

    def tearDown(self):
        (capture.SESSIONS, config.SESSIONS, store.PROJECT_DIR, store.RAW, store.STATE,
         store.index.build_index) = self.saved

    def test_kept_turns_are_due_saved_and_found_again(self):
        capture.record("codex-1", "owner", PROMPT, "codex")
        capture.record("codex-1", "agent", REPLY, "codex")
        self.assertEqual(config.transcript_path("codex-1", store.PROJECT_DIR), config.SESSIONS / "codex-1.jsonl")
        self.assertEqual(config.all_transcripts(store.PROJECT_DIR), [config.SESSIONS / "codex-1.jsonl"])
        self.assertTrue(store.due("codex-1")[0])
        number = store.save("codex-1")
        text = next((store.RAW / str(number) / "conversation").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn(PROMPT, text)
        self.assertIn(REPLY, text)
        self.assertEqual(store.due("codex-1"), (False, "nothing new"))


if __name__ == "__main__":
    unittest.main()
