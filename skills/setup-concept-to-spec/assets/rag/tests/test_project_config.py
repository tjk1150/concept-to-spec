"""The RAG carries no project's name in its code: the policy-expert prompt takes the name from project.config.json at the
repo root, and falls back to the repo folder's name when the file is missing or unusable.

Run: python3 -m unittest discover -s rag/tests
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ask  # noqa: E402
import config  # noqa: E402


class ProjectLabel(unittest.TestCase):
    def label_for(self, text):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder) / "my-project"
            repo.mkdir()
            if text is not None:
                (repo / "project.config.json").write_text(text, encoding="utf-8")
            return config.project_label(repo)

    def test_reads_the_name_from_the_config(self):
        self.assertEqual(self.label_for('{"name": "결제 서비스", "findingPrefixes": ["PG"]}'), "결제 서비스")

    def test_falls_back_to_the_folder_name(self):
        for text in (None, "{not json", '{"findingPrefixes": []}', '{"name": "  "}'):
            self.assertEqual(self.label_for(text), "my-project", text)


class ExpertPrompt(unittest.TestCase):
    def test_names_the_given_project_and_not_this_repos(self):
        rules = ask.expert_rules("결제 서비스")
        self.assertIn("너는 결제 서비스 정책 전문가다.", rules)
        own = config.project_label()  # the repo this boilerplate sits in must not leak into the shared wording
        if own != "결제 서비스":
            self.assertNotIn(own, rules)


if __name__ == "__main__":
    unittest.main()
