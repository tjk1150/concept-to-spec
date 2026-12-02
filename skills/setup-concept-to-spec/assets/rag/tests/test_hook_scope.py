"""The hooks run only for sessions opened in this project or a folder inside it, never in a sibling folder whose name
merely starts with the project's path.

Run: python3 -m unittest discover -s rag/tests
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import hooks  # noqa: E402
from config import PROJECT  # noqa: E402


class HookScopeTest(unittest.TestCase):
    def test_project_folder_and_subfolders_are_in(self):
        self.assertTrue(hooks.in_project(PROJECT))
        self.assertTrue(hooks.in_project(PROJECT + "/"))
        self.assertTrue(hooks.in_project(PROJECT + "/rag"))
        self.assertTrue(hooks.in_project(PROJECT + "/docs/policy"))

    def test_sibling_folder_with_the_same_prefix_is_out(self):
        self.assertFalse(hooks.in_project(PROJECT + "-x"))
        self.assertFalse(hooks.in_project(PROJECT + "2/docs"))

    def test_other_and_missing_paths_are_out(self):
        self.assertFalse(hooks.in_project("/tmp"))
        self.assertFalse(hooks.in_project(str(Path(PROJECT).parent)))
        self.assertFalse(hooks.in_project(""))
        self.assertFalse(hooks.in_project(None))

    def test_a_link_to_the_project_folder_is_in(self):
        # macOS keeps temp folders under /var, a link to /private/var; a project opened through any link is still in.
        link = Path(tempfile.mkdtemp()) / "linked-project"
        link.symlink_to(PROJECT, target_is_directory=True)
        self.assertTrue(hooks.in_project(str(link)))
        self.assertTrue(hooks.in_project(str(link / "docs")))


if __name__ == "__main__":
    unittest.main()
