import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from support_chatbot import (
    NO_ANSWER,
    answer_question,
    build_prompt,
    extract_metadata,
    retrieve_articles,
)


DATA_PATH = Path(__file__).with_name("help_center.json")
INVOICE_QUESTION = "How do I download an invoice?"
EXPORT_QUESTION = "How do I export a CSV on the Pro plan?"
UNRELATED_QUESTION = "What is the capital of Italy?"


class MetadataTests(unittest.TestCase):
    def test_question_identifies_category_and_explicit_plan(self):
        cases = {
            INVOICE_QUESTION: {"category": "billing", "plan": None},
            EXPORT_QUESTION: {"category": "troubleshooting", "plan": "pro"},
            "How do I invite a teammate?": {"category": "onboarding", "plan": None},
            "I forgot my password.": {"category": "account", "plan": None},
            UNRELATED_QUESTION: {"category": None, "plan": None},
        }
        for question, metadata in cases.items():
            with self.subTest(question=question):
                self.assertEqual(extract_metadata(question), metadata)


class HelpCenterTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.articles = json.loads(DATA_PATH.read_text(encoding="utf-8"))


class RetrievalTests(HelpCenterTestCase):
    def test_invoice_article_is_ranked_first(self):
        results = retrieve_articles(
            INVOICE_QUESTION, {"category": "billing", "plan": None}, self.articles, limit=1
        )
        self.assertEqual([article["id"] for article in results], ["download-invoice"])

    def test_pro_export_excludes_basic_export(self):
        results = retrieve_articles(
            EXPORT_QUESTION, {"category": "troubleshooting", "plan": "pro"}, self.articles
        )
        self.assertEqual([article["id"] for article in results], ["pro-csv-export"])

    def test_irrelevant_question_returns_no_articles(self):
        results = retrieve_articles(
            UNRELATED_QUESTION, {"category": None, "plan": None}, self.articles
        )
        self.assertEqual(results, [])


class PromptTests(HelpCenterTestCase):
    def test_prompt_contains_question_and_supplied_article(self):
        article = next(article for article in self.articles if article["id"] == "download-invoice")
        prompt = build_prompt(INVOICE_QUESTION, [article])
        for expected_text in (INVOICE_QUESTION, article["id"], article["title"], article["body"]):
            with self.subTest(text=expected_text):
                self.assertIn(expected_text, prompt)


class AnswerTests(HelpCenterTestCase):
    def test_answer_uses_the_generator_and_reports_sources(self):
        invoice = next(article for article in self.articles if article["id"] == "download-invoice")
        expected_answer = "Go to Settings, Billing, then Invoices to download the PDF."
        generate = Mock(return_value=expected_answer)

        reply = answer_question(INVOICE_QUESTION, [invoice], generate)

        self.assertEqual(reply, {"answer": expected_answer, "source_ids": ["download-invoice"]})
        generate.assert_called_once()
        self.assertIn(INVOICE_QUESTION, generate.call_args.args[0])
        self.assertIn(invoice["body"], generate.call_args.args[0])

    def test_unrelated_or_blank_questions_skip_generation(self):
        for question in (UNRELATED_QUESTION, "   "):
            with self.subTest(question=question):
                generate = Mock()
                reply = answer_question(question, self.articles, generate)
                self.assertEqual(reply, {"answer": NO_ANSWER, "source_ids": []})
                generate.assert_not_called()
