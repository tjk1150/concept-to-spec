"""Find the policy entries in docs/policy that a question is about.

- A named ID (any case: PLAY-05, play-05) is put first. A named ID that does not exist is reported by unknown_ids,
  and its letters are not used to find look-alikes.
- A question joining two topics ("A 랑 B 둘 다") is split, and each topic gets its own share of the result.
- An entry is kept when it covers at least MIN_COVERAGE of the topic's words (synonyms count, see search.SYNONYMS).
  A word in the entry title counts TITLE_WEIGHT times.
- A retired entry (상태: 폐기) is never returned.
"""
import re

import search
from config import POLICY_DIR
from constants import POLICY_ID as ID_PATTERN

LIMIT = 5
MIN_COVERAGE = 0.5
TITLE_WEIGHT = 5
ENTRY_CHARS = 1800
SPLIT_PATTERN = re.compile(r"\s*(?:이랑|랑|하고|그리고|및|,|/)\s+|\s+(?:둘 다|모두)\b")


def entries():
    """Yield (id, file name, status, text) for every policy entry."""
    for path in sorted(POLICY_DIR.glob("*.md")):
        if path.name == "README.md":
            continue
        for block in re.split(r"^### ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            status = re.search(r"^- 상태: (.+)$", block, re.M)
            yield block.split(" ", 1)[0], path.name, status.group(1) if status else "", "### " + block.strip()


def named_ids(question):
    return [f"{letters.upper()}-{number}" for letters, number in ID_PATTERN.findall(question)]


def unknown_ids(question):
    known = {entry[0] for entry in entries()}
    return [pid for pid in named_ids(question) if pid not in known]


def topics(question):
    """The question without policy IDs, split into topics."""
    text = ID_PATTERN.sub(" ", question)
    parts = [part.strip() for part in SPLIT_PATTERN.split(text) if part and len(search.stems(part)) > 0]
    return parts or [text]


def score_topic(topic, live):
    wanted = search.groups(topic)
    rows = []
    for policy_id, name, status, text in live:
        covered = search.group_coverage(wanted, text)
        if covered < MIN_COVERAGE:
            continue
        heading = text.split("\n", 1)[0]
        in_title = search.group_coverage(wanted, heading)
        if len(wanted) == 1 and in_title == 0:
            continue  # one word found only in a long body is too weak ("진행" in "압축을 진행해서")
        rows.append((covered + TITLE_WEIGHT * in_title, policy_id, name, status, text))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def find(question):
    """Return rows (score, id, file, status, text), best first."""
    live = [entry for entry in entries() if not entry[2].startswith("폐기")]
    named = named_ids(question)
    result = [(100.0,) + entry for entry in live if entry[0] in named]
    if named and not result:
        return []  # only unknown IDs were named: say so, do not guess
    ranked = [score_topic(topic, live) for topic in topics(question)]
    seen = {row[1] for row in result}
    depth = 0
    while len(result) < LIMIT and any(depth < len(rows) for rows in ranked):
        for rows in ranked:  # take turns so every topic is represented
            if depth < len(rows) and rows[depth][1] not in seen and len(result) < LIMIT:
                result.append(rows[depth])
                seen.add(rows[depth][1])
        depth += 1
    return result


def show(rows, question=""):
    lines = [f"정책 번호 {pid} 는 없다. 비슷한 번호를 대신 쓰지 않는다." for pid in unknown_ids(question)]
    if not rows:
        lines.append("관련 정책을 찾지 못했다.")
    lines += [f"[{pid} · {status} · docs/policy/{name}]\n{text[:ENTRY_CHARS]}" for _, pid, name, status, text in rows]
    return "\n".join(lines)
