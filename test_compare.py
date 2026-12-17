"""Verify the comparison without downloading weights or contacting a model."""

import json
import unittest
from unittest.mock import patch

import numpy as np

import benchmark
import compare
import semantic_search
import support_chatbot as bot
from test_chatbot import ModelTests, INVOICE_QUESTION, EXPORT_QUESTION
from utils import active_tracer


class ModeTests(ModelTests):
    def setUp(self):
        super().setUp()
        # The ranking algorithm is tested separately. Here we test call boundaries.
        for target in ("semantic_search.load_encoder", "compare.article_vector"):
            replacement = patch(target)
            replacement.start()
            self.addCleanup(replacement.stop)

    def test_simplified_faq_sends_only_matches_and_preserves_settings(self):
        matches = [bot.FAQ[2], bot.FAQ[3]]
        with patch("support_chatbot.semantic_search", return_value=matches) as search:
            params = bot.query_on_faq(INVOICE_QUESTION, simplified=True, max_tokens=67)
        search.assert_called_once_with(INVOICE_QUESTION, bot.FAQ, limit=2)
        self.assertIn(json.dumps(matches), params["prompt"])
        self.assertNotIn("reset-password", params["prompt"])
        self.assertEqual(params["max_tokens"], 67)
        self.assertNotIn("simplified", params)

    def test_simplified_product_skips_filter_call_and_respects_limit(self):
        with patch("support_chatbot.semantic_search", return_value=[]) as search:
            bot.get_relevant_products_from_query(EXPORT_QUESTION, simplified=True, limit=1)
        search.assert_called_once_with(EXPORT_QUESTION, bot.PRODUCT_ARTICLES, limit=1)
        self.assertFalse(self.requests)

    def test_comparison_measures_every_call_and_keeps_traces_separate(self):
        answer = "Choose Bulk CSV. [pro-csv-export]"
        self.replies.extend([
            "Product", "technical", '{"category":"troubleshooting","plan":"pro"}', answer,
            "Product", "technical", answer,
        ])
        self.usage = {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}
        matched = [doc for doc in bot.PRODUCT_ARTICLES if doc["id"] == "pro-csv-export"]
        with patch("support_chatbot.semantic_search", return_value=matched):
            regular, simple = compare.compare_query_modes(EXPORT_QUESTION, rates=(1, 2))
        self.assertEqual([regular["mode"], simple["mode"]], ["standard", "simplified"])
        self.assertEqual([regular["model_calls"], simple["model_calls"]], [4, 3])
        self.assertEqual([regular["total_tokens"], simple["total_tokens"]], [100, 75])
        self.assertAlmostEqual(simple["estimated_usd"], (60 + 2 * 15) / 1_000_000)
        self.assertNotEqual(regular["trace_id"], simple["trace_id"])
        self.assertEqual(simple["sources"], ["pro-csv-export"])
        self.assertIsNone(active_tracer.get())
        steps = {step["name"]: step for step in regular["steps"]}
        self.assertEqual(steps["model.metadata"]["parent"], "retrieve_products")
        self.assertNotIn("model.metadata", {s["name"] for s in simple["steps"]})
        self.assertGreaterEqual(simple["elapsed_ms"], 0)
        prompts = [r["messages"][0]["content"] for r in self.requests]
        for old, new in [(0, 4), (1, 5)]:
            self.assertLess(len(prompts[new]), len(prompts[old]))
            self.assertIn(EXPORT_QUESTION, prompts[new])

    def test_faq_missing_usage_remains_unknown(self):
        self.replies.extend(["FAQ", "See [download-invoice]."] * 2)
        with patch("support_chatbot.semantic_search", return_value=[bot.FAQ[2]]):
            results = compare.compare_query_modes(INVOICE_QUESTION, rates=(1, 2))
        for result in results:
            self.assertEqual(result["model_calls"], 2)
            self.assertIsNone(result["total_tokens"])
            self.assertIsNone(result["estimated_usd"])

    def test_invalid_prices_stop_before_any_requests(self):
        for rates in [(-1, 2), (0, float("nan")), (2,)]:
            with self.assertRaises(ValueError):
                compare.compare_query_modes(INVOICE_QUESTION, rates=rates)
        self.assertFalse(self.requests)

    def test_missing_encoder_stops_before_billing(self):
        with patch("semantic_search.load_encoder", side_effect=OSError("offline")):
            with self.assertRaisesRegex(RuntimeError, "MiniLM"):
                bot.answer_query(EXPORT_QUESTION, simplified=True)
        self.assertFalse(self.requests)

    def test_failed_comparison_resets_trace_context(self):
        self.replies.extend(["Product", "technical", "invalid"])
        with self.assertRaisesRegex(RuntimeError, "invalid JSON"):
            compare.compare_query_modes(EXPORT_QUESTION)
        self.assertIsNone(active_tracer.get())

    def test_replay_measures_mixed_plans_without_hosted_requests(self):
        cases = json.loads((bot.PROJECT_DIR / "evaluation.json").read_text())
        self.assertEqual(len(cases), len(bot.ARTICLES))
        self.assertEqual({c["source"] for c in cases}, {d["id"] for d in bot.ARTICLES})
        case = next(c for c in cases if c["source"] == "pro-csv-export")
        matches = [doc for doc in bot.PRODUCT_ARTICLES if doc["id"].endswith("-csv-export")]
        with patch("support_chatbot.semantic_search", return_value=matches), \
             patch("benchmark.tiktoken.get_encoding") as encoding:
            encoding.return_value.encode_ordinary.side_effect = lambda text: text.split()
            result = benchmark.measure(case, True, encoding.return_value)
        self.assertEqual(result["calls"], 3)
        self.assertTrue(result["hit"])
        self.assertTrue(result["mixed_plan"])
        self.assertFalse(self.requests)


class SemanticRankingTests(unittest.TestCase):
    def test_dot_product_selects_nearest_without_keyword_match(self):
        docs = [{"title": "A", "body": "first"}, {"title": "B", "body": "second"}]
        with patch("semantic_search.embed", return_value=np.array([1.0, 0.0])), \
             patch("semantic_search.article_vector", side_effect=[
                 np.array([0.0, 1.0]), np.array([1.0, 0.0])
             ]):
            self.assertEqual(semantic_search.semantic_search("other", docs, limit=1), [docs[1]])

    def test_degenerate_search_skips_embedding(self):
        with patch("semantic_search.embed") as embed:
            for query, records, limit in [(" ", bot.FAQ, 2), ("test", [], 2), ("test", bot.FAQ, 0)]:
                self.assertEqual(semantic_search.semantic_search(query, records, limit=limit), [])
            embed.assert_not_called()
