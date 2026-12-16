import json
from pathlib import Path
import unittest


DATA_PATH = Path(__file__).with_name("help_center.json")


class HelpCenterDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.articles = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    def test_article_ids_are_unique(self):
        self.assertTrue(self.articles)
        ids = [article["id"] for article in self.articles]
        self.assertTrue(all(isinstance(value, str) and value for value in ids))
        self.assertEqual(len(ids), len(set(ids)))

    def test_article_metadata_matches_the_documented_fields(self):
        for article in self.articles:
            with self.subTest(article=article["id"]):
                self.assertEqual(set(article), {"id", "title", "body", "category", "plan"})
                for field in ("title", "body"):
                    self.assertIsInstance(article[field], str)
                    self.assertTrue(article[field].strip())
                self.assertIn(article["category"], {"account", "billing", "onboarding", "troubleshooting"})
                self.assertIn(article["plan"], {None, "basic", "pro"})
