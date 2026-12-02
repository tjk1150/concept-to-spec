"""Mark attached policies that may be out of date. It only marks candidates; the answer must check the originals.

Two signals per policy entry:
  superseded  a decision in its 근거 line was replaced by a later row in docs/decisions.tsv (supersedes column)
  newer       a decision recorded after the entry's last revision date names the policy ID or one of its 근거 decisions
              (docs/decisions.tsv, plus decisions recorded in conversation not saved yet)
A mere mention in conversation is not a signal: policy work cites decisions all the time.
A newer decision already written into any policy entry (근거 or 바뀐 기록) was absorbed, so it is not a signal either.
A decision about keeping the knowledge base (constants.TOOL_DECISION) is not a product rule and is skipped.
"""
import csv
import re

from config import DECISIONS
from constants import DECISION_ID, TOOL_DECISION
REVISION_DATE = re.compile(r"개정 \d+ \((\d{4}-\d{2}-\d{2})")


def decision_rows():
    with open(DECISIONS, encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def replaced_by():
    """{old decision id: [(new id, status), ...]} from the supersedes column."""
    result = {}
    with open(DECISIONS, encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            for old in DECISION_ID.findall(row.get("supersedes") or ""):
                result.setdefault(old, []).append((row["id"], row["status"]))
    return result


def basis(text):
    line = re.search(r"^- 근거: (.+)$", text, re.M)
    return DECISION_ID.findall(line.group(1)) if line else []


def check(rows, extra_summaries=()):
    """rows: policy.find rows. extra_summaries: (day, time, uuid, question, answer, decisions) not saved yet.
    Returns lines, one per signal."""
    if not rows:
        return []
    replaced = replaced_by()
    import policy
    absorbed = {d for entry in policy.entries() for d in DECISION_ID.findall(entry[3])}
    decisions = [row for row in decision_rows()
                 if row["id"] not in absorbed and not TOOL_DECISION.search(row["decision"])]
    lines = []
    for _, policy_id, _, _, text in rows:
        ids = basis(text)
        for old in ids:
            for new, status in replaced.get(old, []):
                lines.append(f"{policy_id}: 근거 {old} 를 {new}({status})가 대체했다.")
        dates = REVISION_DATE.findall(text)
        if not dates:
            continue
        since = max(dates)
        names = [policy_id] + ids
        for row in decisions:
            if row["date"] > since and row["id"] not in ids and any(
                    re.search(rf"\b{re.escape(name)}\b", row["decision"] + " " + row["why"]) for name in names):
                lines.append(f"{policy_id}: 마지막 개정({since}) 뒤 {row['id']}({row['status']}, {row['date']})가 "
                             f"이 정책이나 근거를 다룬다.")
        for day, time, uuid, question, answer, recorded in extra_summaries:
            if recorded and any(name in question + " " + answer for name in names):
                lines.append(f"{policy_id}: 저장 전 대화 {day} {time} 에서 이 정책이나 근거를 다룬 결정이 있다 (`{uuid}`).")
    return lines
