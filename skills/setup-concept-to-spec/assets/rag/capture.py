"""Keep the turns of agents whose session logs this RAG does not read (agents.RECORDING).

Their hooks hand over the owner's prompt and the agent's reply. Each is appended to rag/sessions/<session>.jsonl as one
line in the shape render.turns_of reads, so saving, the index and the ledger treat the file like a Claude Code
transcript. Text the app wrote in the owner's place is kept too; the reader calls it 시스템 by its opening text.
"""
import datetime
import json
import re
import uuid

from config import SESSIONS

OWNER, AGENT = "owner", "agent"
# A session id becomes a file name: letters, digits, dot, dash and underscore only, so it cannot leave rag/sessions.
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def record(session_id, who, text, agent):
    """Append one turn. Returns the file written, or None when there is nothing to keep or the id is unsafe."""
    if not isinstance(text, str) or not text.strip() or not isinstance(session_id, str) or not SAFE_ID.match(session_id):
        return None
    content = text if who == OWNER else [{"type": "text", "text": text}]
    line = {"type": "user" if who == OWNER else "assistant", "uuid": str(uuid.uuid4()),
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
            "agent": agent, "message": {"content": content}}
    SESSIONS.mkdir(parents=True, exist_ok=True)
    path = SESSIONS / f"{session_id}.jsonl"
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return path
