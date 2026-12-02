#!/usr/bin/env python3
"""Measure how well the prompt pipeline finds the right policy. Cases live in evalset.tsv.

kind hit      an expected ID is among the five attached (no expected IDs: no policy may be attached)
kind all      every expected ID is attached (two-topic questions)
kind unknown  the named ID is reported missing and nothing else is attached
set holdout   questions written after the synonyms were set; read their score as the honest one

Usage: python3 evalset.py [--sweep]
"""
import sys

import pipeline
import policy
from config import EVALSET_FILE


def cases():
    for line in EVALSET_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            kind, group, route, expected, question = line.split("\t")
            yield kind, group, route, {x for x in expected.split(",") if x}, question


def measure():
    score = {}
    misses = []
    for kind, group, route, expected, question in cases():
        got_route, rows = pipeline.classify(question)
        found = [row[1] for row in rows or []]
        if kind == "hit" and expected:
            ok, top = bool(expected & set(found)), bool(found and found[0] in expected)
        elif kind == "hit":
            ok = top = not found and got_route == route
        elif kind == "all":
            ok = top = expected <= set(found)
        else:
            ok = top = policy.unknown_ids(question) == sorted(expected) and not found
        hits, tops, total = score.get(group, (0, 0, 0))
        score[group] = (hits + ok, tops + top, total + 1)
        if not ok or got_route != route:
            misses.append(f"[{group}] route {got_route}/{route} expected {sorted(expected)} got {found}: {question}")
    return score, misses


def report():
    score, misses = measure()
    print(f"MIN_COVERAGE {policy.MIN_COVERAGE}: " + ", ".join(
        f"{group} pass {hits}/{total} top1 {tops}/{total}" for group, (hits, tops, total) in sorted(score.items()))
        + f", fails {len(misses)}")
    return misses


if __name__ == "__main__":
    if "--sweep" in sys.argv:
        for value in (0.4, 0.5, 0.6):
            policy.MIN_COVERAGE = value
            report()
    else:
        print("\n".join(report()))
