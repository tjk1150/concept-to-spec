"""Patterns and names shared by several modules."""
import re

DECISION_ID = re.compile(r"\bD-\d{3}\b")
POLICY_ID = re.compile(r"\b([A-Za-z]+)-(\d{2})\b")
OWNER_SPEAKERS = ("소유자", "소유자(질문 카드 답)")
SKIPPED_SPEAKERS = ("시스템", "압축 요약")
# A decision about how the knowledge base itself is kept (counting rules, check scripts), not a product rule.
TOOL_DECISION = re.compile(r"tools/|\.mjs|\.py\b|check\.mjs|정책 근거에는|바뀐 기록에만")
# Text the app writes in a user line or a prompt in the owner's place, and the setup report an agent may hand back as
# its next prompt after the turn-end hook kept it going. The transcript reader calls such lines 시스템 and the
# prompt hook builds no prompt for them (the hook sees only the text, not the line's origin).
SYSTEM_PREFIXES = ("<task-notification", "<system-reminder", "<command-", "<local-command",
                   "Another Claude session sent a message", "<agent-message", "<cross-session-message",
                   "<side-sessions-event", "<setup-report",
                   "<ci-monitor-event", "[Request interrupted by user")

# A Claude message that asks the owner to choose (an interview question). An owner answer right after one is a decision
# made in an interview; any other linked owner turn was decided in development talk. Used only to backfill rows
# that have no origin yet, and such rows carry "origin_inferred".
INTERVIEW_QUESTION = re.compile(r"\[질문 카드\]|(?<![A-Za-z])\**Q-?\d+\**[.:]|제안 \d+/\d+|(?:까요|나요|세요|가요)\?|해 주세요\.?\s*$|(?<![가-힣])[가나다]: |(?:^|\n)\s*-?\s*[가나다]\. |안: |\| [가나다] \|")
# An owner turn that picks one of the offered options ("가로 하자", "나 + W-3 으로") or confirms ("예", "응 맞아") answers an
# interview question.
OPTION_ANSWER = re.compile(r"^\s*(?:[가나다](?:로|안|\s*\+|$)|(?:예|네|응|맞아)(?![가-힣]))")


# The turns table of the search index; index.py builds it and indexdb.py creates it empty before the first save.
TURNS_TABLE = ("create table turns(id integer primary key, save integer, day text, time text, speaker text, uuid text,"
               " body text)")
