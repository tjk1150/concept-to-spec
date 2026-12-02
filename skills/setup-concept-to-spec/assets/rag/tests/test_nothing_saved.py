"""Before the first save there is no index file. Every reader treats that as "nothing saved yet": empty results, no
error, and no files created by reading.

Run: python3 -m unittest discover -s tests
"""
import datetime
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import ledger  # noqa: E402
import search  # noqa: E402
import summary  # noqa: E402
import sweep  # noqa: E402
import verify  # noqa: E402


class NothingSavedYet(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.index = self.base / "index" / "rag.sqlite"
        patches = [
            mock.patch.object(ledger, "INDEX", self.index),
            mock.patch.object(ledger, "LEDGER", self.base / "ledger" / "ledger.json"),
            mock.patch.object(ledger, "POLICY_DIR", self.base / "policy"),
            mock.patch.object(config, "INDEX", self.index),
            mock.patch.object(verify, "INDEX", self.index),
            mock.patch.object(verify, "INDEX_STATE", self.base / "index" / "index_state.json"),
            mock.patch.object(verify, "RAW", self.base / "raw"),
            mock.patch.object(sweep, "STATE", self.base / "state"),
            mock.patch.object(sweep, "STAMP", self.base / "state" / "sweep.stamp"),
            mock.patch.object(sweep, "PROJECT_DIR", self.base / "transcripts"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_policy_writing_view_is_empty(self):
        self.assertEqual(ledger.policy_view("interview"), [])
        self.assertEqual(ledger.policy_view(), [])

    def test_refresh_and_backfill_find_no_owner_turns(self):
        self.assertIn("0 owner turns", ledger.refresh())
        self.assertEqual(ledger.backfill_origin(), {"interview": 0, "dev": 0})

    def test_search_summaries_and_deep_find_nothing(self):
        self.assertEqual(search.find(self.index, "정책 문서 검토", 5), [])
        self.assertEqual(summary.find(self.index, "정책 문서 검토", False), [])
        self.assertEqual(search.deep(self.index, "some-uuid"), "no turn holds some-uuid")

    def test_verify_has_nothing_to_compare(self):
        self.assertEqual(verify.quick_verify_problems(), [])
        self.assertTrue(verify.verify())

    def test_the_sweep_runs_with_no_transcripts(self):
        self.assertEqual(sweep.run(), [])

    def test_reading_creates_no_index(self):
        ledger.policy_view()
        search.deep(self.index, "some-uuid")
        self.assertFalse(self.index.parent.exists())


class SavesWithoutAnIndexAreAnError(unittest.TestCase):
    """Saves on disk with no index is a broken store, not an empty one: readers say so instead of returning nothing."""

    def test_a_reader_names_the_missing_index_and_the_rebuild(self):
        base = Path(tempfile.mkdtemp())
        (base / "raw" / "1").mkdir(parents=True)
        with mock.patch.object(ledger, "INDEX", base / "index" / "rag.sqlite"):
            with self.assertRaisesRegex(FileNotFoundError, "raw/ has saves.*build_index"):
                ledger.policy_view()


class AnIndexWithoutSavesIsStillAProblem(unittest.TestCase):
    """Only "no saves and no index" means nothing saved yet. An index left without its saves still fails the check."""

    def test_verify_reports_an_index_with_no_saves(self):
        base = Path(tempfile.mkdtemp())
        (base / "index").mkdir()
        (base / "index" / "rag.sqlite").write_bytes(b"")
        with mock.patch.object(verify, "RAW", base / "raw"), mock.patch.object(verify, "INDEX", base / "index" / "rag.sqlite"), \
                mock.patch.object(verify, "INDEX_STATE", base / "index" / "index_state.json"):
            self.assertIn("no raw/<N> saves", verify.quick_verify_problems())


if __name__ == "__main__":
    unittest.main()
