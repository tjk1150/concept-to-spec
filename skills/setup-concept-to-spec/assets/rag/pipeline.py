#!/usr/bin/env python3
"""Orchestrator for the project RAG. One criterion decides the work, and only the modules that work needs are loaded.

Prompt flow (a question comes in):
  1. verify.quick_verify the stored originals must match the index before anything is read from them
  2. router.route         the one criterion: tool, policy, or conversation
  3. policy.find          only on the policy route
  4. summary.find         per-exchange summaries, newest first; RAG-tool talk only on the tool route
  5. ask.assemble         the policy-expert prompt from the sections above
  Deeper (only when the summary is not enough): pipeline.py deep <uuid> ["질문"] prints that exchange's original chunks.

Save flow (Stop hook when store.due: 20k unsaved characters, or 2 hours with anything new; SessionEnd always):
  1. store.save           new transcript lines to a new raw/<N>, byte for byte, then the index is rebuilt
  1b. summary.write       raw/<N>/summary.md
  2. backup.mirror        raw/ copied to a second place and hashes compared
  3. ledger.refresh       owner turns linked to decisions

Every step is a row in a table. A module is imported the first time a step needs it, and the trace says which ran.

Usage:
  python3 pipeline.py prompt "질문" [--before "YYYY-MM-DD HH:MM:SS"] [--trace]
  python3 pipeline.py save <session_id> [--force]
  python3 pipeline.py deep <uuid> ["질문"]
"""
import argparse
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from config import INDEX  # noqa: E402
_loaded = {}


def load(name):
    if name not in _loaded:
        _loaded[name] = importlib.import_module(name)
    return _loaded[name]


def step(trace, name, function, *args, **kwargs):
    trace.append(f"{name}.{function}")
    return getattr(load(name), function)(*args, **kwargs)


def classify(question, trace=None):
    """(route, policies). tool questions get no policies; others are policy questions when a policy is relevant."""
    trace = [] if trace is None else trace
    if step(trace, "router", "route", question) == "tool":
        return "tool", None
    policies = step(trace, "policy", "find", question)
    unknown = load("policy").unknown_ids(question)
    return ("policy" if policies or unknown else "conversation"), policies


def run_prompt(question, before=None, session_id=None):
    """Return (prompt text, trace). session_id adds that session's conversation not saved yet (read only)."""
    trace = []
    problems = step(trace, "verify", "quick_verify_problems")
    route, policies = classify(question, trace)
    fresh = step(trace, "live", "find", session_id, question) if session_id and route != "tool" else []
    conflicts = step(trace, "conflict", "check", policies, step(trace, "live", "summaries", session_id)
                     if session_id else ()) if policies else []
    summaries = []
    if not problems:
        summaries = step(trace, "summary", "find", INDEX, question, route == "tool")
    sections = {
        "route": route,
        "problems": problems,
        "policies": load("policy").show(policies, question) if route == "policy" else None,
        "conversation": load("summary").show(summaries),
        "fresh": load("live").show(fresh) if fresh else "",
        "conflicts": "\n".join(conflicts),
    }
    return step(trace, "ask", "assemble", question, sections), trace


def run_save(session_id, force=False):
    """save -> summary -> backup -> ledger. force (SessionEnd) skips the interval but never saves an empty slice."""
    trace = []
    if not force:
        is_due, reason = load("store").due(session_id)
        if not is_due:
            return [f"skip: {reason}"]
        trace.append(f"due: {reason}")
    number = step(trace, "store", "save", session_id)
    if number is None:
        return trace + ["  -> nothing new"]
    trace.append(f"  -> raw/{number}")
    trace.append(f"  -> {step(trace, 'summary', 'write', INDEX, number)} exchange summaries")
    trace.append(f"  -> {step(trace, 'backup', 'mirror')}")
    trace.append(f"  -> {step(trace, 'ledger', 'refresh')}")
    return trace


def deep(uuid, question=""):
    return load("search").deep(INDEX, uuid, question)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    prompt = sub.add_parser("prompt")
    prompt.add_argument("question")
    prompt.add_argument("--before")
    prompt.add_argument("--trace", action="store_true")
    prompt.add_argument("--session")
    save = sub.add_parser("save")
    save.add_argument("session_id")
    save.add_argument("--force", action="store_true")
    deeper = sub.add_parser("deep")
    deeper.add_argument("uuid")
    deeper.add_argument("question", nargs="?", default="")
    args = parser.parse_args()
    if args.command == "prompt":
        text, trace = run_prompt(args.question, args.before, args.session)
        print(text)
        if args.trace:
            print("\n[trace] " + " -> ".join(trace))
    elif args.command == "deep":
        print(deep(args.uuid, args.question))
    else:
        print("\n".join(run_save(args.session_id, args.force)))


if __name__ == "__main__":
    main()
