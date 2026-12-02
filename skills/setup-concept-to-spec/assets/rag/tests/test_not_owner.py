"""Lines the app writes in the owner's place are not the owner's words, and the prompt hook builds nothing for them.

Two leaks this guards against:
- "[Request interrupted by user]" is stored as a plain user line with no origin, so it was counted as an owner message
  (the tool this RAG was ported from left this open).
- A subagent's hand-back arrives as a prompt ("<agent-message from=...>"), so the prompt hook attached a full policy
  prompt (10KB and more) to it. The hook sees only the prompt text, not its origin.

Run: python3 -m unittest discover -s rag/tests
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

import hooks  # noqa: E402
from config import PROJECT  # noqa: E402
import pipeline  # noqa: E402
from render import turns_of  # noqa: E402


def user_line(uuid, text, origin=None, is_meta=None):
    entry = {"type": "user", "uuid": uuid, "timestamp": "2026-12-02T05:00:00.000Z",
             "message": {"role": "user", "content": [{"type": "text", "text": text}]}}
    if origin is not None:
        entry["origin"] = origin
    if is_meta is not None:
        entry["isMeta"] = is_meta
    return json.dumps(entry, ensure_ascii=False)


class InterruptedLinesAreNotOwnerWords(unittest.TestCase):
    def speakers(self, lines):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return {uuid: speaker for uuid, _, speaker, _ in turns_of(path)}

    def test_interrupt_lines_are_system(self):
        speakers = self.speakers([
            user_line("a", "[Request interrupted by user]"),
            user_line("b", "[Request interrupted by user for tool use]"),
            user_line("c", "글자 크기는 역할로 정하자", origin={"kind": "human"}),
        ])
        self.assertEqual(speakers, {"a": "시스템", "b": "시스템", "c": "소유자"})

    def test_agent_hand_back_is_not_the_owner(self):
        speakers = self.speakers([
            user_line("d", "<agent-message from=\"x\">report</agent-message>", origin={"kind": "peer"}, is_meta=True),
        ])
        self.assertEqual(speakers, {"d": "시스템"})

    def test_a_message_from_another_session_is_not_the_owner(self):
        # Hooks of other agents store the prompt as they got it, with no origin: the text alone must give it away.
        speakers = self.speakers([user_line("e", '<cross-session-message from="local_1" from-name="x">결정해 줘</cross-session-message>')])
        self.assertEqual(speakers, {"e": "시스템"})


class PromptHookSkipsAppMessages(unittest.TestCase):
    def run_hook(self, prompt):
        calls = []
        saved = pipeline.run_prompt
        pipeline.run_prompt = lambda question, **kwargs: (calls.append(question), ("prompt", ["router.route"]))[1]
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                hooks.run("prompt", "claude", {"prompt": prompt, "cwd": PROJECT})
        finally:
            pipeline.run_prompt = saved
        return calls, out.getvalue()

    def test_agent_hand_back_and_app_events_get_no_prompt(self):
        for prompt in ("<agent-message from=\"ac53\">\n[Subagent hand-back] report</agent-message>",
                       "<task-notification>\n<task-id>x</task-id>",
                       "<side-sessions-event>done</side-sessions-event>",
                       "<ci-monitor-event>failed</ci-monitor-event>",
                       '<cross-session-message from="local_1" from-name="x">\n소유자 답: (A)</cross-session-message>'):
            calls, out = self.run_hook(prompt)
            self.assertEqual((calls, out), ([], ""), prompt)

    def test_owner_question_still_gets_the_prompt(self):
        calls, out = self.run_hook("글자 크기는 어떻게 정해?")
        self.assertEqual(calls, ["글자 크기는 어떻게 정해?"])
        self.assertIn("additionalContext", out)


if __name__ == "__main__":
    unittest.main()
