#!/usr/bin/env python3
"""Hooks for the project RAG. Runs only for sessions whose folder is inside this project (config.PROJECT).

  python3 hooks.py stop [agent]    turn end (Stop, AfterAgent, stop): keep the reply (agents.RECORDING), hand the agent
                                   the setup report once right after setup, and save to a new raw/<N> when store.due
                                   (20k unsaved characters, or 2 hours with anything new).
  python3 hooks.py prompt [agent]  prompt submitted (UserPromptSubmit, BeforeAgent, beforeSubmitPrompt): keep the prompt
                                   (agents.RECORDING) and attach the prompt pipeline.py builds for this question.
  python3 hooks.py reply [agent]   Cursor's afterAgentResponse: keep the reply.
  python3 hooks.py end [agent]     session end: save whatever is left, whatever its size.
agent is claude (the default), codex, gemini or cursor; agents.py holds each one's event and reply format.
All saving goes through pipeline.py save (save, backup, ledger).
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import agents  # noqa: E402
import capture  # noqa: E402
from config import LOG, PROJECT, SETUP_REPORT, STATE  # noqa: E402


def log(message):
    with open(LOG, "a", encoding="utf-8") as handle:
        handle.write(message + "\n")


def start_save(session_id, force):
    command = [sys.executable, str(ROOT / "pipeline.py"), "save", session_id] + (["--force"] if force else [])
    subprocess.Popen(command, stdout=open(LOG, "a"), stderr=subprocess.STDOUT, start_new_session=True)


def start_sweep():
    """Start sweep.py in the background, at most once per sweep.SWEEP_EVERY (quiet sessions get saved too)."""
    import datetime
    import sweep
    if sweep.due(datetime.datetime.now(datetime.timezone.utc)):
        sweep.STATE.mkdir(exist_ok=True)
        sweep.STAMP.touch()
        subprocess.Popen([sys.executable, str(ROOT / "sweep.py")], stdout=open(LOG, "a"), stderr=subprocess.STDOUT,
                         start_new_session=True)
        log("sweep started")


def ledger_note(session_id):
    """Owner messages still unclassified, and the one-line way to record this message's decision now."""
    import ledger
    waiting = ledger.pending()
    lines = ["## 결정 장부",
             "첫 인터뷰 중(docs/intent 에 의도 문서가 아직 없음)이면 결정, 정책, 장부는 인터뷰 끝에 한꺼번에 적는다"
             "(interview 스킬 8단계). 그 밖에는 이 소유자 말에서 제품 규칙이 정해지면 결정 행과 정책을 쓰고 같은 턴에 "
             "장부에 적는다: "
             f"python3 rag/ledger.py mark-last {session_id} linked D-NNN --source interview "
             "(인터뷰가 아닌 개발 대화면 --source dev, 결정이 아니면 not-a-decision)."]
    if waiting:
        lines.append(f"분류를 기다리는 소유자 말 {len(waiting)}개(오래된 순, 원본은 pipeline.py deep <uuid>):")
        lines += [f"- {e.get('at')} `{u}` {e.get('text', '')[:60]!r}" for u, e in waiting[:5]]
    return "\n".join(lines)


def on_end(event, agent=agents.CLAUDE):
    session_id = agents.session_id(agent, event)
    if session_id:
        start_save(session_id, force=True)
        log(f"session end save started for {session_id}")


def setup_report_reply(agent=agents.CLAUDE):
    """The turn-end reply that keeps the agent going to tell the owner what setup installed, or None. The report is
    removed before it is handed over, so it is told once and the continued turn's own Stop does not loop. SETUP_REPORT
    is read at call time so a test can point it at a temp file and leave a real waiting report alone."""
    try:
        text = SETUP_REPORT.read_text(encoding="utf-8")
        SETUP_REPORT.unlink()
    except FileNotFoundError:
        return None
    return agents.keep_going(agent, text)


def save_if_due(session_id):
    """Start the sweep, and a save of this session when store.due: SAVE_CHARS unsaved characters, or SAVE_INTERVAL with
    anything new."""
    import store
    try:
        start_sweep()
    except Exception as error:  # the sweep is extra; this session's own save must still run
        log(f"sweep start error: {error!r}")
    is_due, reason = store.due(session_id)
    if not is_due:
        return
    STATE.mkdir(exist_ok=True)
    lock = STATE / f"{session_id}.saving"
    stamp = str(store.last_save_time(session_id))
    if lock.exists() and lock.read_text() == stamp:
        return  # a save after that last save already started
    lock.write_text(stamp)
    start_save(session_id, force=False)
    log(f"save started for {session_id}: {reason}")


def on_reply(event, agent=agents.CLAUDE):
    """Keep the agent's finished reply (agents that keep their turns here only)."""
    if agent in agents.RECORDING:
        capture.record(agents.session_id(agent, event), capture.AGENT, agents.reply_text(agent, event), agent)


def on_stop(event, agent=agents.CLAUDE):
    """Keep the reply, tell the setup report if one is waiting, and save when due. The report file is gone once read,
    so a failure to keep or save is logged here and never stops the report from being handed over."""
    try:
        on_reply(event, agent)
    except Exception as error:
        log(f"stop {agent} keep error: {error!r}")
    reply = setup_report_reply(agent)
    session_id = agents.session_id(agent, event)
    if session_id:
        try:
            save_if_due(session_id)
        except Exception as error:
            log(f"stop {agent} save error: {error!r}")
    return reply


def on_prompt(event, agent=agents.CLAUDE):
    """Keep the prompt (agents.RECORDING) and attach the policy-expert prompt from ask.py: verified RAG turns (newest
    first), matching policies, answer rules. Cursor can take no context, so it is only told to go on."""
    prompt = (event.get("prompt") or "").strip()
    session_id = agents.session_id(agent, event)
    if agent in agents.RECORDING:
        capture.record(session_id, capture.OWNER, prompt, agent)
    from constants import SYSTEM_PREFIXES
    if agent == agents.CURSOR or not prompt or prompt.startswith(SYSTEM_PREFIXES):
        # a subagent report, another session's message or an app event is not a question
        return agents.prompt_reply(agent, None)
    import pipeline
    text, trace = pipeline.run_prompt(prompt, session_id=session_id)
    context = "[rag pipeline: " + " -> ".join(trace) + "]\n" + text
    if session_id:
        context += "\n\n" + ledger_note(session_id)
    return agents.prompt_reply(agent, context)


HANDLERS = {"stop": on_stop, "prompt": on_prompt, "reply": on_reply, "end": on_end}


def in_project(cwd):
    """True when cwd is the project folder or inside it. Compares path parts, so a sibling folder whose name only
    starts with the project's path (…/my-project-x) is outside. Both sides are resolved: PROJECT comes from a resolved
    path, so a cwd reached through a link (/var -> /private/var on macOS) must be resolved too."""
    if not cwd:
        return False
    folder, project = Path(cwd).resolve(), Path(PROJECT)
    return folder == project or project in folder.parents


def run(action, agent, event):
    """Answer one hook event: print the reply the agent reads, if any. A hook must never block the conversation, so an
    error is logged and the agent is told nothing (Cursor's prompt hook is still told to go on)."""
    reply = None
    try:
        if agent in agents.AGENTS and any(in_project(folder) for folder in agents.folders(agent, event)):
            reply = HANDLERS[action](event, agent)
    except Exception as error:
        log(f"{action} {agent} error: {error!r}")
    if reply is None and action == "prompt" and agent == agents.CURSOR:
        reply = agents.prompt_reply(agent, None)
    if reply is not None:
        print(json.dumps(reply, ensure_ascii=False), flush=True)


def main():
    event = json.load(sys.stdin)
    run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else agents.CLAUDE, event)


if __name__ == "__main__":
    main()
