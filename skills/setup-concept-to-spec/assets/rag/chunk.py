"""Turn the indexed conversation turns into search chunks.

A chunk is one exchange: an owner message (or question-card answer) plus the Claude replies that follow it, up to
the next owner message. An answer only makes sense next to the question it answers ("가로 하자"), so they stay together.
Long exchanges are cut into windows of CHUNK_CHARS with CHUNK_OVERLAP characters shared between neighbours, and every
window repeats the start of the owner message so it still says what was asked.
System notices and compaction summaries are left out: they are not things anyone said.
"""
import re

CHUNK_CHARS = 1500
CHUNK_OVERLAP = 200
QUESTION_PREFIX = 200
from constants import OWNER_SPEAKERS, SKIPPED_SPEAKERS  # noqa: F401
# Talk about this RAG tool itself. Policy questions should not be answered from it.
META_WORDS = ("rag.py", "hooks.py", "ask.py", "chunk.py", "search.py", "index_state", "색인", "훅", "청크", "rag")
META_MIN_HITS = 3


def topic_of(text):
    lowered = text.lower()
    return "rag-meta" if sum(lowered.count(word) for word in META_WORDS) >= META_MIN_HITS else "product"


def exchanges(turns, skip=()):
    """turns: rows (id, save, day, time, speaker, uuid, body) in time order. Yields lists of turns, one per exchange.

    skip: owner-turn uuids the ledger marked not-a-decision. Their exchanges stay in raw/ and the turns table but
    are left out of the search layers (chunks, summaries), so questions read only talk that decided something.
    """
    def kept(group):
        owners = [t[5] for t in group if t[4] in OWNER_SPEAKERS]
        return not owners or not all(uuid in skip for uuid in owners)  # one unmarked owner message keeps it

    current = []
    for turn in turns:
        speaker = turn[4]
        if speaker in SKIPPED_SPEAKERS:
            continue
        if speaker in OWNER_SPEAKERS and current and current[-1][4] not in OWNER_SPEAKERS:
            if kept(current):
                yield current
            current = []
        current.append(turn)
    if current and kept(current):
        yield current


def windows(text):
    if len(text) <= CHUNK_CHARS:
        return [text]
    step = CHUNK_CHARS - CHUNK_OVERLAP
    return [text[start:start + CHUNK_CHARS] for start in range(0, len(text) - CHUNK_OVERLAP, step)]


def build_chunks(turns, skip=()):
    """Yield dicts: save, day, time, uuids (all turns in the exchange), part, parts, topic, text."""
    for group in exchanges(turns, skip):
        first = group[0]
        question = next((t[6] for t in group if t[4] in OWNER_SPEAKERS), "")
        body = "\n\n".join(f"[{t[4]} {t[2]} {t[3]}]\n{t[6]}" for t in group)
        topic = topic_of(body)
        pieces = windows(body)
        for part, piece in enumerate(pieces, start=1):
            prefix = ""
            if part > 1 and question:
                prefix = "[질문] " + re.sub(r"\s+", " ", question)[:QUESTION_PREFIX] + "\n...\n"
            yield {
                "save": first[1],
                "day": first[2],
                "time": first[3],
                "uuids": ",".join(t[5] for t in group),
                "part": part,
                "parts": len(pieces),
                "topic": topic,
                "text": prefix + piece,
            }
