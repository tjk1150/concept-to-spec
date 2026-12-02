"""Decide whether a question is about this RAG tool. That is the only thing decided before retrieval.

Whether a product question is a policy question is decided after policy.find, by whether any policy is relevant
enough (pipeline.classify). A keyword gate here would drop every policy question phrased with words it does not
know ("닉네임", "QR", "1년"), so there is none.
"""
import chunk

TOOL_WORDS = ("rag", ".py", "청크", "훅", "색인", "오케스트레이션", "pipeline", "파이프라인", "evalset", "적대적 리뷰")


def route(question):
    """'tool' or 'product'."""
    lowered = question.lower()
    if chunk.topic_of(question) == "rag-meta" or any(word in lowered for word in TOOL_WORDS):
        return "tool"
    if "정책" in question and any(word in question for word in ("답이", "반환", "검색", "찾기", "리뷰")):
        return "tool"  # a question about how this tool answers policy questions
    return "product"
