"""How each coding agent's hooks talk: where the event keeps the session id, the project folder and the reply, and
how a hook adds context or keeps the agent going. hooks.py asks this module and holds no agent's format itself.

Sources (checked 2026-12):
  Codex CLI    https://developers.openai.com/codex/hooks (UserPromptSubmit, Stop, SessionEnd; same JSON as Claude Code)
  Gemini CLI   github.com/google-gemini/gemini-cli docs/hooks/reference.md (BeforeAgent, AfterAgent, SessionEnd)
  Cursor       cursor.com/docs/hooks (beforeSubmitPrompt, afterAgentResponse, stop, sessionEnd). beforeSubmitPrompt
               can only allow or block, so Cursor gets no RAG context per question.
"""
CLAUDE, CODEX, GEMINI, CURSOR = "claude", "codex", "gemini", "cursor"
AGENTS = (CLAUDE, CODEX, GEMINI, CURSOR)
# Agents whose own session logs this RAG does not read: their hooks keep the turns in rag/sessions (capture.py).
RECORDING = (CODEX, GEMINI, CURSOR)
# The hook event name an agent expects back with added context. Cursor has none.
CONTEXT_EVENT = {CLAUDE: "UserPromptSubmit", CODEX: "UserPromptSubmit", GEMINI: "BeforeAgent"}
# The field that holds the agent's finished reply, in the Stop, AfterAgent or afterAgentResponse event.
REPLY_FIELD = {CODEX: "last_assistant_message", GEMINI: "prompt_response", CURSOR: "text"}


def session_id(agent, event):
    return event.get("conversation_id" if agent == CURSOR else "session_id")


def folders(agent, event):
    """Folders the session works in. Cursor sends its workspace roots; the others send the session's cwd."""
    if agent == CURSOR:
        roots = event.get("workspace_roots")
        return [root for root in roots if isinstance(root, str)] if isinstance(roots, list) else []
    return [event.get("cwd")]


def reply_text(agent, event):
    text = event.get(REPLY_FIELD.get(agent, ""))
    return text if isinstance(text, str) else ""


def prompt_reply(agent, context):
    """What the prompt hook prints. Cursor must be told to go on; it cannot take context."""
    if agent == CURSOR:
        return {"continue": True}
    if context is None:
        return None
    return {"hookSpecificOutput": {"hookEventName": CONTEXT_EVENT[agent], "additionalContext": context}}


def keep_going(agent, text):
    """The turn-end reply that keeps the agent working on `text` (used once, for the setup report)."""
    if agent == CURSOR:
        return {"followup_message": text}
    return {"decision": "block", "reason": text}
