"""Every tracked file is public and the installer copies much of it into other people's projects. Text about the
author's own projects, sessions, or authorship history must not be in it.

Run from the repo root: python3 -m unittest discover -s tests
"""
import hashlib
import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve().relative_to(REPO).as_posix()
# What leaked once: a past project's name, its product words and decision numbers in test examples, a session id
# cited as evidence, and authorship history.
# The past project's names are kept as SHA-256 hashes so that this file does not publish them. A word in the text is
# compared by hashing each stretch of letters of the same length (lower-cased Latin letters, or Hangul syllables).
PRIVATE_NAME_HASHES = {
    "883cc53ae079c55f3fa73690ffc0943cc862dae49f63ccb1f63061da2a2d63da",
    "78bde47d35dbc876f2fbd9bf2c377eb3fdbe4f83dc70fae87d8d3813aede644c",
}
PRIVATE_NAME_LENGTHS = (3, 5)
LETTER_RUNS = re.compile(r"[a-z]+|[가-힣]+")
PRIVATE_PATTERNS = {
    "a past project's product words": re.compile(r"교사|학생|미션|게임"),
    "a past project's decision number": re.compile(r"D-5\d\d"),
    "a session id cited as evidence": re.compile(r"세션 `[0-9a-f]{8}`"),
    "authorship history": re.compile(r"작성자|소유자의 이전 프로젝트"),
}


def tracked_text_files():
    names = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    for name in names:
        if name == THIS_FILE:
            continue
        try:
            yield name, (REPO / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue


def private_names(text, hashes=PRIVATE_NAME_HASHES, lengths=PRIVATE_NAME_LENGTHS):
    """Line number and text of every stretch of letters whose hash is a past project's name."""
    lower = text.lower()
    for run in LETTER_RUNS.finditer(lower):
        word = run.group(0)
        for size in lengths:
            for start in range(len(word) - size + 1):
                piece = word[start:start + size]
                if hashlib.sha256(piece.encode("utf-8")).hexdigest() in hashes:
                    yield lower.count("\n", 0, run.start() + start) + 1, piece


class PublicText(unittest.TestCase):
    def test_no_past_project_name_in_tracked_files(self):
        found = [f"{name}:{line} a past project's name"
                 for name, text in tracked_text_files()
                 for line, _ in private_names(text)]
        self.assertEqual(found, [], "\n".join(found))

    def test_name_check_catches_a_hashed_name(self):
        hashes = {hashlib.sha256("zorbo".encode()).hexdigest(), hashlib.sha256("가나다".encode()).hexdigest()}
        text = "first line\nmade in Zorbo-v3\n이것은가나다에서"
        self.assertEqual([line for line, _ in private_names(text, hashes, (3, 5))], [2, 3])

    def test_no_private_history_in_tracked_files(self):
        found = [f"{name}:{text.count(chr(10), 0, match.start()) + 1} {label}: {match.group(0)!r}"
                 for name, text in tracked_text_files()
                 for label, pattern in PRIVATE_PATTERNS.items()
                 for match in pattern.finditer(text)]
        self.assertEqual(found, [], "\n".join(found))


if __name__ == "__main__":
    unittest.main()
