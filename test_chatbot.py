import json
import unittest

from support_chatbot import (
    answer_query,
    check_if_faq_or_product,
    decide_task_nature,
    generate_metadata_from_query,
    get_params_for_task,
    get_relevant_products_from_query,
    query_on_faq,
)
from utils import NO_ANSWER, generate_with_single_input


INVOICE_QUESTION = "How do I download an invoice?"
EXPORT_QUESTION = "How do I export a CSV on the Pro plan?"
UNRELATED_QUESTION = "What is the capital of Italy?"


class ExerciseTests(unittest.TestCase):
    def test_route_returns_the_branch_label(self):
        self.assertEqual(check_if_faq_or_product(INVOICE_QUESTION), "FAQ")
        self.assertEqual(check_if_faq_or_product(EXPORT_QUESTION), "Product")
        self.assertIsNone(check_if_faq_or_product(UNRELATED_QUESTION))

    def test_faq_prompt_carries_the_question_articles_and_overrides(self):
        params = query_on_faq(INVOICE_QUESTION, temperature=0.2, max_tokens=60)
        self.assertIn(INVOICE_QUESTION, params["prompt"])
        self.assertIn("Download PDF.", params["prompt"])
        self.assertEqual(params["temperature"], 0.2)
        self.assertEqual(params["max_tokens"], 60)

    def test_decide_task_nature_returns_a_label(self):
        self.assertEqual(decide_task_nature(EXPORT_QUESTION), "technical")
        self.assertEqual(decide_task_nature("Draft an invitation for my teammate."), "creative")

    def test_get_params_for_task_uses_the_lab_presets(self):
        self.assertEqual(get_params_for_task("technical"), {"temperature": 0.2, "top_p": 0.3})
        self.assertEqual(get_params_for_task("creative"), {"temperature": 1.0, "top_p": 0.9})
        self.assertEqual(get_params_for_task("unknown"), {"temperature": 0.5, "top_p": 0.5})

    def test_metadata_returns_json_text(self):
        self.assertEqual(
            json.loads(generate_metadata_from_query(EXPORT_QUESTION)),
            {"category": "troubleshooting", "plan": "pro"},
        )
        self.assertEqual(
            json.loads(generate_metadata_from_query(UNRELATED_QUESTION)),
            {"category": None, "plan": None},
        )


class WorkflowTests(unittest.TestCase):
    def test_retrieval_filters_the_plan(self):
        results = get_relevant_products_from_query(EXPORT_QUESTION)
        self.assertEqual([article["id"] for article in results], ["pro-csv-export"])

    def test_faq_and_product_answers_use_their_articles(self):
        cases = (
            (INVOICE_QUESTION, "Download PDF", "download-invoice"),
            (EXPORT_QUESTION, "Bulk CSV", "pro-csv-export"),
        )
        for question, answer_text, source_id in cases:
            with self.subTest(question=question):
                params = answer_query(question)
                response = generate_with_single_input(**params)
                self.assertIn(answer_text, response["content"])
                self.assertEqual(response["source_ids"], [source_id])

    def test_unrelated_or_blank_questions_use_the_fallback(self):
        for question in (UNRELATED_QUESTION, "   "):
            with self.subTest(question=question):
                response = generate_with_single_input(**answer_query(question))
                self.assertEqual(response["content"], NO_ANSWER)
                self.assertEqual(response["source_ids"], [])
