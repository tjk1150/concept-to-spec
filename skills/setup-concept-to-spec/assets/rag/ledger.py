"""Ledger: which owner messages became decisions. Kept in ledger/ledger.json, outside raw/ (raw is never touched).

Each owner turn (by uuid) gets one status:
  linked          decision IDs found in the Claude replies of the same exchange (auto) or set by hand
  not-a-decision  set by hand ("결정 아님"); the search layers leave that exchange out (index.build_index)
  pending         nothing found yet: someone must still read it and classify it
Hand-set rows ("source": "hand") are never overwritten by refresh, including rows for turns not saved yet, so a
decision can be marked in the same turn it is made (`mark-last`).

  python3 ledger.py                                   refresh from the index and print counts
  python3 ledger.py mark <uuid> linked D-NNN [...]    or: mark <uuid> not-a-decision
  python3 ledger.py mark-last <session-id> linked D-NNN [...]   the latest owner message of a live session
  python3 ledger.py pending                           unclassified owner messages, oldest first
  python3 ledger.py turns <session-id>                every owner message of one session, saved or not, with its
                                                      status: how the end of a first interview links earlier answers
  python3 ledger.py backfill-origin                   give linked rows with no origin an inferred one (interview or dev)
  python3 ledger.py view [--origin interview|dev]     the policy-writing view: product rules with the question they
                                                      answer, their decisions and policies
mark and mark-last take --source interview|dev (where the decision was made) and --reviewed (a second look confirmed
a not-a-decision mark that reads like a decision).
"""
import json
import re

import indexdb
from config import INDEX, LEDGER, POLICY_DIR, PROJECT_DIR, transcript_path
from constants import DECISION_ID, INTERVIEW_QUESTION, OPTION_ANSWER, OWNER_SPEAKERS

STATUSES = ("linked", "not-a-decision")
ORIGINS = ("interview", "dev")
QUESTION_CHARS = 600


def load():
    return json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}


def save(data):
    LEDGER.parent.mkdir(exist_ok=True)
    LEDGER.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


INFERRED = ("origin", "origin_inferred")


def carried(previous, entry):
    """A rebuilt auto row keeps the origin backfill_origin inferred for it while it stays linked."""
    if entry["status"] != "linked" or not previous.get("origin_inferred"):
        return entry
    return {**entry, **{key: previous[key] for key in INFERRED}}


def merge(old, auto):
    """auto rows (built from the index) under hand rows: a hand row wins and survives even when not indexed yet."""
    merged = {uuid: old[uuid] if old.get(uuid, {}).get("source") == "hand" else carried(old.get(uuid, {}), entry)
              for uuid, entry in auto.items()}
    merged.update({uuid: entry for uuid, entry in old.items() if entry.get("source") == "hand" and uuid not in merged})
    return merged


def link_rows(rows):
    """rows (day, time, speaker, uuid, body) in time order -> auto ledger rows.

    An owner turn is linked only to decision IDs that first appear in the Claude replies of its own exchange: a
    decision recorded there gets a new number. A reply that merely mentions an older decision leaves the turn
    pending, so a person reads it; otherwise a missed decision would hide behind an old number.
    """
    new, owner, seen = {}, None, set()
    for day, time, speaker, uuid, body in rows:
        ids = set(DECISION_ID.findall(body))
        if speaker in OWNER_SPEAKERS:
            owner = uuid
            new[uuid] = {"at": f"{day} {time}", "status": "pending", "decisions": [], "source": "auto", "text": body[:120]}
        elif owner and speaker == "Claude":
            found = sorted(set(new[owner]["decisions"]) | (ids - seen))
            new[owner] = {**new[owner], "decisions": found, "status": "linked" if found else "pending"}
        seen |= ids
    return new


def auto_rows():
    return link_rows(indexdb.connect(INDEX).execute(
        "select day, time, speaker, uuid, body from turns order by day, time, id").fetchall())


def counts(data):
    result = {}
    for entry in data.values():
        result[entry["status"]] = result.get(entry["status"], 0) + 1
    return f"ledger: {len(data)} owner turns, " + ", ".join(f"{k} {v}" for k, v in sorted(result.items()))


def refresh():
    """Rebuild auto rows from the index; keep hand rows. Return a one-line count."""
    data = merge(load(), auto_rows())
    save(data)
    return counts(data)


def not_decisions():
    """Owner-turn uuids marked not-a-decision: the search layers skip their exchanges."""
    return {uuid for uuid, entry in load().items() if entry.get("status") == "not-a-decision"}


def pending(data=None):
    """(uuid, entry) for owner turns nobody has classified yet, oldest first."""
    data = load() if data is None else data
    return sorted(((u, e) for u, e in data.items() if e.get("status") == "pending"), key=lambda item: item[1].get("at", ""))


def session_transcript(session_id):
    """The newest transcript of a session, worktree copies included."""
    return transcript_path(session_id, PROJECT_DIR)


def last_owner_uuid(jsonl_path):
    """uuid of the latest owner message in a transcript (tool results and system notices are not owner messages)."""
    from render import turns_of
    last = None
    for uuid, _, speaker, _ in turns_of(jsonl_path):
        if speaker in OWNER_SPEAKERS:
            last = uuid
    return last


def owner_turns(session_id):
    """Owner messages of one session, oldest first, each with its ledger status. "-" means not classified yet: no row,
    or the pending row the index adds once the message is saved."""
    from render import kst, turns_of
    path = session_transcript(session_id)
    if not path.exists():
        return []
    data = load()
    rows = []
    for uuid, stamp, speaker, text in turns_of(path):
        if speaker not in OWNER_SPEAKERS:
            continue
        entry = data.get(uuid, {})
        classified = entry.get("status") in STATUSES
        status = " ".join([entry["status"], *entry.get("decisions", [])]) if classified else "-"
        rows.append({"at": kst(stamp).strftime("%Y-%m-%d %H:%M:%S"), "uuid": uuid, "status": status, "text": text})
    return rows


def mark(uuid, status, decisions=(), source=None, reviewed=False):
    """Hand-set one row: status 'linked' with decision IDs, or 'not-a-decision'. source: where it was decided."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if any(not re.fullmatch(r"D-\d{3}", d) for d in decisions) or (status == "linked") != bool(decisions):
        raise ValueError("linked needs decision ids like D-123; not-a-decision takes none")
    if source and source not in ORIGINS:
        raise ValueError(f"source must be one of {ORIGINS}")
    data = load()
    entry = {**data.get(uuid, {}), "status": status, "decisions": list(decisions), "source": "hand"}
    if source:
        entry["origin"] = source
    if reviewed:
        entry["reviewed"] = True
    data[uuid] = entry
    save(data)


def backfill_origin():
    """Give linked rows with no origin one, from the Claude message right before the owner turn: an interview question
    makes it "interview", anything else "dev". Rows that already have an origin keep it. Returns new counts per origin."""
    data, question, counts = load(), "", {"interview": 0, "dev": 0}
    rows = indexdb.connect(INDEX).execute("select speaker, uuid, body from turns order by day, time, id").fetchall()
    for speaker, uuid, body in rows:
        if speaker == "Claude":
            question = body
            continue
        entry = data.get(uuid)
        if speaker not in OWNER_SPEAKERS or not entry or entry.get("status") != "linked" or entry.get("origin"):
            continue
        asked = INTERVIEW_QUESTION.search(question[-QUESTION_CHARS:]) or OPTION_ANSWER.match(body)
        origin = "interview" if asked else "dev"
        data[uuid] = {**entry, "origin": origin, "origin_inferred": True}
        counts[origin] += 1
    save(data)
    return counts


def decision_places():
    """({decision id: [policy ids citing it]}, {decision ids in the exclusion table}) from the policy documents."""
    cited, excluded = {}, set()
    for path in sorted(POLICY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if path.name == "README.md":
            excluded |= set(re.findall(r"^\| (D-\d{3}) \|", text, re.M))
            continue
        for block in re.split(r"^### ", text, flags=re.M)[1:]:
            grounds = re.search(r"^- 근거: (.*)$", block, re.M)
            for decision in DECISION_ID.findall(grounds.group(1) if grounds else ""):
                cited.setdefault(decision, []).append(block.split(" ", 1)[0])
    return cited, excluded


def policy_view(origin=None):
    """Owner messages that decided a product rule, oldest first: the words, the question they answer, decisions, policies."""
    data, (cited, _) = load(), decision_places()
    rows = indexdb.connect(INDEX).execute("select day, time, speaker, uuid, body from turns order by day, time, id").fetchall()
    view, question = [], ""
    for day, time, speaker, uuid, body in rows:
        if speaker == "Claude":
            question = body
            continue
        entry = data.get(uuid, {})
        if speaker not in OWNER_SPEAKERS or entry.get("status") != "linked" or (origin and entry.get("origin") != origin):
            continue
        product = [d for d in entry.get("decisions", []) if d in cited]
        if product:
            policies = sorted({p for d in product for p in cited[d]})
            view.append({"uuid": uuid, "at": f"{day} {time}", "origin": entry.get("origin", ""), "owner": body,
                         "question": question[-QUESTION_CHARS:], "decisions": product, "policies": policies})
    return view


def one_line(text):
    """Text with every run of whitespace, newlines included, folded into one space."""
    return re.sub(r"\s+", " ", text)


def option(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    if len(argv) > 3 and argv[1] in ("mark", "mark-last"):
        path = session_transcript(argv[2])
        if argv[1] == "mark-last" and not path.exists():
            raise SystemExit(f"no session transcript {path}")
        uuid = argv[2] if argv[1] == "mark" else last_owner_uuid(path)
        if not uuid:
            raise SystemExit(f"no owner message in session {argv[2]}")
        source = option(argv, "--source")
        ids = [a for a in argv[4:] if DECISION_ID.fullmatch(a) or a.startswith("D-")]
        try:
            mark(uuid, argv[3], ids, source=source, reviewed="--reviewed" in argv)
        except ValueError as error:
            raise SystemExit(str(error))
        import index
        index.build_index()  # a not-a-decision mark leaves the search layers at once
        print(f"marked {uuid} {argv[3]} {' '.join(ids)}{f' ({source})' if source else ''}".rstrip())
    elif len(argv) > 1 and argv[1] == "view":
        for row in policy_view(option(argv, "--origin")):
            print(f"## {row['at']} `{row['uuid']}` {row['origin']} {', '.join(row['decisions'])} -> {', '.join(row['policies'])}")
            print(f"질문: {one_line(row['question'])[-300:]}")
            print(f"소유자: {row['owner']}\n")
        return
    elif len(argv) > 1 and argv[1] == "backfill-origin":
        print(backfill_origin())
        return
    elif len(argv) > 2 and argv[1] == "turns":
        for row in owner_turns(argv[2]):
            print(f"{row['at']} {row['uuid']} [{row['status']}] {one_line(row['text'])[:70]!r}")
        return
    elif len(argv) > 1 and argv[1] == "pending":
        for uuid, entry in pending():
            print(f"{entry.get('at')} {uuid} {entry.get('text', '')[:70]!r}")
        return
    print(refresh())


if __name__ == "__main__":
    import sys
    main(sys.argv)
