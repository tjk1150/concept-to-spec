"""Chunk index and relevance-first, newest-first search.

Order of work for one query:
  1. full-text match on 2-character tokens picks up to RELEVANT_POOL candidate chunks (bm25),
  2. a chunk stays only if it holds at least MIN_COVERAGE of the query's content tokens (relevance threshold),
  3. talk about the RAG tool itself is dropped unless the query is about the tool,
  4. survivors are shown newest first; --before steps back to earlier conversation.
"""
import re

import chunk
import indexdb
from config import SYNONYMS_FILE

RELEVANT_POOL = 80
MIN_COVERAGE = 0.4
# Common question words that say nothing about the topic.
STOPWORDS = {
    "어떻게", "어떤", "무엇", "뭐야", "뭐", "왜", "해줘", "알려줘", "있어", "있나", "인가", "건가", "거야", "하면", "되나", "돼",
    "지금", "그럼", "그리고", "근데", "이거", "그거", "저거", "정도", "하는", "하자", "같아", "맞아", "부분", "내용", "확인",
    # requests about the work itself ("진행해줘", "고쳐줘"): they name no product topic
    "진행", "정리", "고쳐", "시작", "계속", "다시", "전부", "순서대로", "좋아", "커밋", "알려", "필요한", "같이", "todo",
}
REQUEST_ENDINGS = r"(해줘|해 줘|해봐|하자|해|줘|시켜)$"


def bigrams(text):
    """Space-separated tokens: every word plus its 2-character pieces, so 2-character Korean words are searchable."""
    tokens = []
    for word in re.findall(r"[\w\-]+", text.lower()):
        tokens.append(word)
        if len(word) > 2:
            tokens.extend(word[i:i + 2] for i in range(len(word) - 1))
    return " ".join(tokens)


# Words the owner uses for the same thing the policies call differently. Each key also matches its values.
def load_synonyms():
    """{word: (same-meaning words)} from synonyms.tsv."""
    table = {}
    if SYNONYMS_FILE.exists():
        for line in SYNONYMS_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                word, _, values = line.partition("\t")
                table[word.strip()] = tuple(v.strip() for v in values.split(",") if v.strip())
    return table


SYNONYMS = load_synonyms()
ENDINGS = r"(은|는|이|가|을|를|에|의|로|으로|과|와|도|만|에서|부터|까지|이랑|랑|하고|면|으면|해|돼|야|지|요|나|냐|니)$"


def stems(query):
    """Meaningful word stems of a query: particles and endings cut, stopwords and 1-character words dropped."""
    out = []
    for word in re.findall(r"[\w\-]+", query.lower()):
        word = re.sub(REQUEST_ENDINGS, "", word) if len(word) > 2 else word
        stem = re.sub(ENDINGS, "", word) if len(word) > 2 else word
        if len(stem) < 2 or stem in STOPWORDS:
            continue
        out.append(stem)
    return out


def groups(query):
    """One group per stem: the stem and its synonyms. A group is covered when any variant is in the text."""
    result = []
    for stem in stems(query):
        variants = {stem}
        for key, values in SYNONYMS.items():
            if key in stem:
                variants.update(values)
        result.append(variants)
    return result


def group_coverage(query_groups, text):
    """Mean over groups of the best variant's share of 2-character tokens present in the text."""
    if not query_groups:
        return 0.0
    present = set(bigrams(text).split())
    total = 0.0
    for variants in query_groups:
        best = 0.0
        for variant in variants:
            tokens = set(bigrams(variant).split())
            best = max(best, len(tokens & present) / len(tokens))
        total += best
    return total / len(query_groups)


def match_query(query_groups):
    """FTS5 OR-query over every variant's tokens."""
    tokens = {token for variants in query_groups for variant in variants for token in bigrams(variant).split()}
    return " OR ".join(f'"{token}"' for token in sorted(tokens))


def content_tokens(query):
    """Distinct tokens of the meaningful words in a query (stopwords and 1-character words dropped)."""
    tokens = set()
    for word in re.findall(r"[\w\-]+", query.lower()):
        stem = re.sub(r"(은|는|이|가|을|를|에|의|로|으로|과|와|도|만|에서|부터|까지)$", "", word)
        if len(stem) < 2 or stem in STOPWORDS:
            continue
        tokens.update(bigrams(stem).split())
    return tokens


def coverage(query_tokens, text):
    if not query_tokens:
        return 0.0
    present = set(bigrams(text).split())
    return len(query_tokens & present) / len(query_tokens)


def index_chunks(db, turns, skip=()):
    """turns: rows (id, save, day, time, speaker, uuid, body). Fills tables chunks and chunk_search."""
    db.execute("create table chunks(id integer primary key, save integer, day text, time text, uuids text,"
               " part integer, parts integer, topic text, body text)")
    db.execute("create virtual table chunk_search using fts5(tokens, content='')")
    count = 0
    for item in chunk.build_chunks(turns, skip):
        cursor = db.execute(
            "insert into chunks(save, day, time, uuids, part, parts, topic, body) values(?,?,?,?,?,?,?,?)",
            (item["save"], item["day"], item["time"], item["uuids"], item["part"], item["parts"], item["topic"], item["text"]),
        )
        db.execute("insert into chunk_search(rowid, tokens) values(?, ?)", (cursor.lastrowid, bigrams(item["text"])))
        count += 1
    return count


def find(index_path, query, limit, before=None, about_tool=None):
    """Return rows (save, day, time, uuids, part, parts, topic, body, coverage), relevant ones newest first.

    about_tool: True keeps talk about the RAG tool, False drops it, None decides from the query.
    """
    wanted = content_tokens(query)
    if not wanted:
        return []
    db = indexdb.connect(index_path)
    rows = db.execute(
        "select c.save, c.day, c.time, c.uuids, c.part, c.parts, c.topic, c.body from chunk_search "
        "join chunks c on c.id = chunk_search.rowid where chunk_search match ? order by bm25(chunk_search) limit ?",
        (" OR ".join(f'"{token}"' for token in wanted), RELEVANT_POOL),
    ).fetchall()
    db.close()
    if about_tool is None:
        about_tool = chunk.topic_of(query) == "rag-meta" or any(word in query.lower() for word in ("rag", "청크", "훅", "색인"))
    kept = []
    for row in rows:
        if before and f"{row[1]} {row[2]}" >= before:
            continue
        if row[6] == "rag-meta" and not about_tool:
            continue
        score = coverage(wanted, row[7])
        if score >= MIN_COVERAGE:
            kept.append(row + (score,))
    kept.sort(key=lambda row: (row[1], row[2], -row[4]), reverse=True)
    return kept[:limit]


def show(rows, query, rag_path):
    lines = []
    for save, day, time, uuids, part, parts, topic, body, score in rows:
        piece = f" {part}/{parts}" if parts > 1 else ""
        snippet = re.sub(r"\s+", " ", body)[:500]
        lines.append(f"[raw/{save} {day} {time}{piece} 관련도 {score:.2f} uuid {uuids.split(',')[0]}]\n  {snippet}\n")
    if rows:
        oldest = f"{rows[-1][1]} {rows[-1][2]}"
        lines.append(f"(관련도 {MIN_COVERAGE} 이상, 최신순. 더 이전 대화: python3 {rag_path} search \"{query[:40]}\" --before \"{oldest}\")")
    return "\n".join(lines)


def deep(index_path, uuid, question=""):
    """The original chunks of the exchange that holds uuid. With a question, only the parts that match it."""
    db = indexdb.connect(index_path)
    rows = db.execute("select save, day, time, part, parts, body from chunks where ',' || uuids || ',' like ?"
                      " order by part", (f"%,{uuid},%",)).fetchall()
    db.close()
    if question and len(rows) > 1:
        wanted = groups(question)
        matched = [r for r in rows if group_coverage(wanted, r[5]) >= MIN_COVERAGE]
        rows = matched or rows
    if rows:
        return "\n\n".join(f"[raw/{r[0]} {r[1]} {r[2]} {r[3]}/{r[4]}]\n{r[5]}" for r in rows)
    return exchange_of(index_path, uuid) or f"no turn holds {uuid}"


def exchange_of(index_path, uuid):
    """The exchange around uuid read from the turns table. Exchanges marked not-a-decision have no chunks, but their
    conversation stays in the turns table and raw/, so deep can still open it."""
    db = indexdb.connect(index_path)
    turns = db.execute("select id, save, day, time, speaker, uuid, body from turns order by day, time, id").fetchall()
    db.close()
    for group in chunk.exchanges(turns):
        if any(t[5] == uuid for t in group):
            return "\n\n".join(f"[raw/{t[1]} {t[2]} {t[3]} {t[4]}]\n{t[6]}" for t in group)
    return ""
