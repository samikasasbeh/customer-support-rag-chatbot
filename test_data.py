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

    def test_each_article_has_a_matching_picture_and_practice_question(self):
        from xml.etree import ElementTree

        folder = DATA_PATH.parent / "images"
        catalog = (DATA_PATH.parent / "PRACTICE.md").read_text(encoding="utf-8")
        self.assertEqual({p.stem for p in folder.glob("*.svg")}, {a["id"] for a in self.articles})
        for article in self.articles:
            with self.subTest(article=article["id"]):
                name = article["id"] + ".svg"
                root = ElementTree.parse(folder / name).getroot()
                self.assertEqual(root.findtext("{*}title"), article["title"])
                self.assertEqual(root.findtext("{*}desc"), article["body"])
                self.assertIn(f"(images/{name})", catalog)

    def test_faq_and_product_sets_cover_the_data_without_overlap(self):
        from support_chatbot import FAQ, PRODUCT_ARTICLES, FAQ_LAYOUT

        faq_ids = {row["id"] for row in FAQ}
        product_ids = {row["id"] for row in PRODUCT_ARTICLES}
        self.assertFalse(faq_ids & product_ids)
        self.assertEqual(faq_ids | product_ids, {row["id"] for row in self.articles})
        self.assertEqual(json.loads(FAQ_LAYOUT), FAQ)
        self.assertTrue(all(row["category"] in {"account", "billing"} for row in FAQ))
        self.assertTrue(all(row["category"] in {"onboarding", "troubleshooting"} for row in PRODUCT_ARTICLES))
