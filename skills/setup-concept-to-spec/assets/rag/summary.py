"""Per-exchange summaries: the first thing a question reads. The originals stay untouched in raw/<N>.

One summary line per exchange (owner message + Claude replies):
  time, the owner's words (QUESTION_CHARS), the start of Claude's last reply (ANSWER_CHARS), decision IDs, and the
  owner turn uuid, which `pipeline.py deep <uuid>` turns back into the original chunks.
The summary is extractive: it copies sentences, so it cannot invent anything. Each raw/<N>/summary.md covers the
exchanges whose first turn belongs to that save. It is derived data: it is not in the manifest and can be rebuilt.
"""
import re

import chunk
import indexdb
import search
from config import RAW
from constants import DECISION_ID

QUESTION_CHARS = 200
ANSWER_CHARS = 300
LIMIT = 8
MIN_COVERAGE = 0.4
SENTENCE_END = re.compile(r"(?<=[.다요])\s+")
RECORDED = ("적었", "정했", "확정", "바꿨", "기록")


def answer_of(replies):
    """Sentences that record a decision come first (they say what was decided), then the start of the last reply."""
    sentences = [s for reply in replies for s in SENTENCE_END.split(re.sub(r"\s+", " ", reply[6])) if s]
    decisive = [s for s in sentences if DECISION_ID.search(s) and any(word in s for word in RECORDED)]
    text = " ".join(dict.fromkeys(decisive))
    if len(text) < ANSWER_CHARS:
        text = (text + " / " if text else "") + re.sub(r"\s+", " ", replies[-1][6])
    return flat(text, ANSWER_CHARS)


def flat(text, size):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= size else text[:size] + "…"


def build(turns, skip=()):
    """turns: rows (id, save, day, time, speaker, uuid, body) in time order. Yields one dict per exchange."""
    for group in chunk.exchanges(turns, skip):
        owner = [t for t in group if t[4] in chunk.OWNER_SPEAKERS]
        replies = [t for t in group if t[4] == "Claude"]
        if not owner:
            continue
        decisions = sorted(set(DECISION_ID.findall(" ".join(t[6] for t in replies))))
        yield {
            "save": owner[0][1], "day": owner[0][2], "time": owner[0][3], "uuid": owner[0][5],
            "question": flat(" / ".join(t[6] for t in owner), QUESTION_CHARS),
            "answer": answer_of(replies) if replies else "(답 없음)",
            "decisions": ",".join(decisions),
            "topic": chunk.topic_of(" ".join(t[6] for t in group)),
        }


def index(db, turns, skip=()):
    db.execute("create table summaries(id integer primary key, save integer, day text, time text, uuid text,"
               " question text, answer text, decisions text, topic text)")
    db.execute("create virtual table summary_search using fts5(tokens, content='')")
    for item in build(turns, skip):
        cursor = db.execute(
            "insert into summaries(save, day, time, uuid, question, answer, decisions, topic) values(?,?,?,?,?,?,?,?)",
            (item["save"], item["day"], item["time"], item["uuid"], item["question"], item["answer"], item["decisions"],
             item["topic"]))
        db.execute("insert into summary_search(rowid, tokens) values(?, ?)",
                   (cursor.lastrowid, search.bigrams(item["question"] + " " + item["answer"] + " " + item["decisions"])))


def line(row):
    save, day, time, uuid, question, answer, decisions = row[:7]
    tail = f" [{decisions}]" if decisions else ""
    return f"- {day} {time} raw/{save} `{uuid}`{tail}\n  소유자: {question}\n  Claude: {answer}"


def write(index_path, number):
    """Write raw/<number>/summary.md from the index. Returns the number of exchanges."""
    db = indexdb.connect(index_path)
    rows = db.execute("select save, day, time, uuid, question, answer, decisions from summaries where save = ?"
                      " order by day, time", (number,)).fetchall()
    db.close()
    (RAW / str(number) / "summary.md").write_text(
        f"# raw/{number} 대화 요약 (발췌식, 원본은 conversation/ 과 session/)\n\n"
        "원본이 필요하면: python3 rag/pipeline.py deep <uuid>\n\n" + "\n".join(line(r) for r in rows) + "\n",
        encoding="utf-8")
    return len(rows)


def find(index_path, query, about_tool, limit=LIMIT):
    """Relevant summaries, newest first."""
    wanted = search.groups(query)
    if not wanted:
        return []
    db = indexdb.connect(index_path)
    rows = db.execute(
        "select s.save, s.day, s.time, s.uuid, s.question, s.answer, s.decisions, s.topic from summary_search "
        "join summaries s on s.id = summary_search.rowid where summary_search match ? order by bm25(summary_search) limit 80",
        (search.match_query(wanted),)).fetchall()
    db.close()
    kept = [r for r in rows if (r[7] == "rag-meta") == about_tool
            and search.group_coverage(wanted, r[4] + " " + r[5] + " " + r[6]) >= MIN_COVERAGE]
    kept.sort(key=lambda r: (r[1], r[2]), reverse=True)
    return kept[:limit]


def show(rows):
    if not rows:
        return "관련 대화 요약을 찾지 못했다."
    return "\n".join(line(r) for r in rows) + (
        "\n\n(요약은 발췌다. 결정이나 숫자를 쓰기 전에 원본을 확인한다: python3 rag/pipeline.py deep <uuid> \"질문\")")
