"""Optional paid integration checks. Run explicitly with python -m unittest -v live_checks."""
import unittest

from support_chatbot import answer_query
from utils import generate_with_single_input


class HostedModelTests(unittest.TestCase):
    def test_invoice_answer(self):
        params = answer_query("Where can I get a PDF of my invoice?")
        self.assertIn("Task: answer FAQ", params["prompt"])
        reply = generate_with_single_input(**params)
        self.assertIn("download-invoice", reply["source_ids"])
        self.assertIn("billing", reply["content"].casefold())

    def test_pro_export_answer(self):
        params = answer_query("How do I export multiple reports as CSV on the Pro plan?")
        self.assertIn("Task: answer products", params["prompt"])
        self.assertIn("pro-csv-export", params["prompt"])
        self.assertNotIn("basic-csv-export", params["prompt"])
        self.assertEqual(params["temperature"], 0.2)
        reply = generate_with_single_input(**params)
        self.assertIn("pro-csv-export", reply["source_ids"])
        self.assertIn("bulk", reply["content"].casefold())
