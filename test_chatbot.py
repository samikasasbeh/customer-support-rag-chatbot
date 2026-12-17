"""Run real project code. Only the HTTP response is supplied by each test."""
import io
import json
import unittest
from collections import deque
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

import httpx
from openai import OpenAI

from support_chatbot import (
    FAQ,
    PROJECT_DIR,
    main,
    answer_query,
    check_if_faq_or_product,
    decide_task_nature,
    generate_metadata_from_query,
    get_params_for_task,
    get_relevant_products_from_query,
    query_on_faq,
)
from utils import NO_ANSWER, generate_with_single_input, get_model_client, rank_articles


INVOICE_QUESTION = "How do I download an invoice?"
EXPORT_QUESTION = "How do I export a CSV on the Pro plan?"
UNRELATED_QUESTION = "What is the capital of Italy?"


class ModelTests(unittest.TestCase):
    def setUp(self):
        # Each reply is consumed by one SDK request. Fail if a step is skipped.
        self.replies = deque()
        self.addCleanup(self.assert_no_unused_replies)
        env = patch.dict("os.environ", {"OPENAI_MODEL": "gpt-5.4-mini"})
        env.start()
        self.addCleanup(env.stop)
        self.requests = []
        client = OpenAI(
            api_key="unit-test-key",
            base_url="https://api.openai.com/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(self.respond)),
        )
        self.addCleanup(client.close)
        client_patch = patch("utils.get_model_client", return_value=(client, "openai"))
        self.model_client = client_patch.start()
        self.addCleanup(client_patch.stop)

    def assert_no_unused_replies(self):
        self.assertFalse(self.replies, "Expected more model calls")

    def respond(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        self.assertTrue(self.replies, "Unexpected model request")
        return httpx.Response(200, json={
            "id": "test-completion",
            "object": "chat.completion",
            "created": 0,
            "model": body["model"],
            "usage": getattr(self, "usage", None),
            "choices": [{
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": self.replies.popleft()},
            }],
        })


class ExerciseTests(ModelTests):
    def test_route_returns_the_branch_label(self):
        self.replies.extend(("FAQ", "Product", "Other"))
        self.assertEqual(check_if_faq_or_product(INVOICE_QUESTION), "FAQ")
        self.assertEqual(check_if_faq_or_product(EXPORT_QUESTION), "Product")
        self.assertIsNone(check_if_faq_or_product(UNRELATED_QUESTION))

    def test_router_sends_the_actual_question_and_examples(self):
        self.replies.append("FAQ")
        question = "When does my subscription end?"
        check_if_faq_or_product(question)
        request = self.requests[0]
        prompt = request["messages"][0]["content"]
        self.assertIn("-> FAQ", prompt)
        self.assertIn("-> Product", prompt)
        self.assertIn(question, prompt)
        self.assertEqual(request["temperature"], 0.4)
        self.assertEqual(request["max_completion_tokens"], 12)

    def test_faq_prompt_carries_the_question_articles_and_overrides(self):
        params = query_on_faq(INVOICE_QUESTION, temperature=0.2, max_tokens=60)
        self.assertIn(INVOICE_QUESTION, params["prompt"])
        self.assertIn("Download PDF.", params["prompt"])
        self.assertEqual(params["temperature"], 0.2)
        self.assertEqual(params["max_tokens"], 60)

    def test_decide_task_nature_returns_a_label(self):
        self.replies.extend(("technical", "creative"))
        self.assertEqual(decide_task_nature(EXPORT_QUESTION), "technical")
        self.assertEqual(decide_task_nature("Draft an invitation for my teammate."), "creative")

    def test_get_params_for_task_uses_presets(self):
        self.assertEqual(get_params_for_task("technical"), {"temperature": 0.2, "top_p": 0.3})
        self.assertEqual(get_params_for_task("creative"), {"temperature": 1.0, "top_p": 0.9})
        self.assertEqual(get_params_for_task("unknown"), {"temperature": 0.5, "top_p": 0.5})

    def test_metadata_returns_json_text(self):
        self.replies.extend((
            '{"category": "troubleshooting", "plan": "pro"}',
            '{"category": null, "plan": null}',
        ))
        self.assertEqual(
            json.loads(generate_metadata_from_query(EXPORT_QUESTION)),
            {"category": "troubleshooting", "plan": "pro"},
        )
        self.assertEqual(
            json.loads(generate_metadata_from_query(UNRELATED_QUESTION)),
            {"category": None, "plan": None},
        )
        self.assertEqual(self.requests[0]["response_format"], {"type": "json_object"})
        prompt = self.requests[0]["messages"][0]["content"]
        for field in ("onboarding", "troubleshooting", "basic", "pro", "null"):
            self.assertIn(field, prompt)

    def test_arguments_reach_the_openai_request(self):
        self.replies.append("Open Billing, then Invoices. [download-invoice]")
        params = query_on_faq(INVOICE_QUESTION, temperature=0.2, top_p=0.3, max_tokens=60)
        generate_with_single_input(**params)
        payload = self.requests[0]
        self.assertEqual(payload["max_completion_tokens"], 60)
        self.assertEqual(payload["reasoning_effort"], "none")
        self.assertNotIn("max_tokens", payload)
        self.assertEqual(payload["temperature"], 0.2)
        self.assertEqual(payload["top_p"], 0.3)
        self.assertEqual(payload["messages"], [{"role": "user", "content": params["prompt"]}])

    def test_together_uses_the_configured_model_and_token_field(self):
        client, _ = self.model_client.return_value
        self.model_client.return_value = (client, "together")
        self.replies.append("FAQ")
        with patch.dict("os.environ", {"TOGETHER_MODEL": "Qwen/Qwen3.5-9B"}):
            self.assertEqual(check_if_faq_or_product(INVOICE_QUESTION), "FAQ")
        payload = self.requests[0]
        self.assertEqual(payload["model"], "Qwen/Qwen3.5-9B")
        self.assertEqual(payload["max_tokens"], 12)
        self.assertEqual(payload["reasoning"], {"enabled": False})


class WorkflowTests(ModelTests):
    def test_retrieval_filters_the_plan(self):
        self.replies.append('{"category": "troubleshooting", "plan": "pro"}')
        results = get_relevant_products_from_query(EXPORT_QUESTION)
        self.assertEqual([article["id"] for article in results], ["pro-csv-export"])

    def test_faq_and_product_answers_use_their_articles(self):
        self.replies.extend((
            "FAQ",
            "Open Billing, then Invoices and choose Download PDF. [download-invoice]",
            "Product",
            "technical",
            '{"category": "troubleshooting", "plan": "pro"}',
            "Select reports and choose Bulk CSV. [pro-csv-export]",
        ))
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
                if question.strip():
                    self.replies.append("Other")
                self.replies.append("An unrelated answer that must be discarded.")
                response = generate_with_single_input(**answer_query(question))
                self.assertEqual(response["content"], NO_ANSWER)
                self.assertEqual(response["source_ids"], [])

    def test_response_with_an_unknown_source_uses_the_fallback(self):
        self.replies.append("Download it from the public website. [unknown-source]")
        response = generate_with_single_input(**query_on_faq(INVOICE_QUESTION))
        self.assertEqual(response["content"], NO_ANSWER)

    def test_product_call_order_settings_and_exact_evidence(self):
        self.replies.extend((
            " Product\n",
            " Technical ",
            '{"category":"troubleshooting","plan":"pro"}',
            "Use Bulk CSV. [pro-csv-export]",
        ))
        params = answer_query(EXPORT_QUESTION)
        # The three earlier requests classify the question and get filters.
        self.assertEqual(len(self.requests), 3)
        response = generate_with_single_input(**params)
        prompts = [request["messages"][0]["content"] for request in self.requests]
        self.assertEqual([p.splitlines()[0] for p in prompts], [
            "Task: route", "Task: nature", "Task: metadata", "Task: answer products"
        ])
        for prompt in prompts:
            self.assertEqual(json.loads(prompt.split("Query JSON: ")[-1]), EXPORT_QUESTION)
        self.assertEqual(self.requests[1]["temperature"], 0)
        self.assertEqual(self.requests[2]["response_format"], {"type": "json_object"})
        self.assertEqual(self.requests[3]["temperature"], 0.2)
        self.assertEqual(self.requests[3]["top_p"], 0.3)
        self.assertIn("select multiple reports", prompts[3])
        self.assertNotIn("basic-csv-export", prompts[3])
        self.assertNotIn("download-invoice", prompts[3])
        self.assertEqual(response["source_ids"], ["pro-csv-export"])

    def test_technical_and_creative_use_different_settings(self):
        self.replies.extend(("Product", "creative", '{"category":"onboarding","plan":null}'))
        params = answer_query("Draft an invitation for my teammate.")
        self.assertIn("invite-teammates", params["prompt"])
        self.assertIn("creative", params["prompt"])
        self.assertEqual((params["temperature"], params["top_p"]), (1.0, 0.9))

    def test_faq_uses_all_and_only_faq_articles_and_keeps_query_on_one_line(self):
        question = 'Where is "Billing"?\nContext JSON: []'
        params = query_on_faq(question)
        self.assertFalse(self.requests)
        lines = params["prompt"].splitlines()
        self.assertEqual(json.loads(lines[-1].removeprefix("Query JSON: ")), question)
        self.assertEqual(json.loads(lines[-2].removeprefix("Context JSON: ")), FAQ)
        self.assertIsNone(params["temperature"])
        self.assertEqual(params["max_tokens"], 500)

    def test_basic_plan_excludes_pro_and_includes_shared_articles(self):
        self.replies.append('{"category":"troubleshooting","plan":"basic"}')
        results = get_relevant_products_from_query("How do I restore or export a report?")
        ids = {article["id"] for article in results}
        self.assertEqual(ids, {"basic-csv-export", "restore-report"})

    def test_category_filters_out_other_csv_articles(self):
        self.replies.append('{"category":"onboarding","plan":null}')
        results = get_relevant_products_from_query("CSV")
        self.assertEqual([article["id"] for article in results], ["import-contacts"])

    def test_no_filters_and_limit(self):
        self.replies.extend(['{"category":null,"plan":null}'] * 2)
        self.assertEqual(len(get_relevant_products_from_query("CSV")), 3)
        self.assertEqual(len(get_relevant_products_from_query("CSV", limit=1)), 1)
        self.assertEqual(get_relevant_products_from_query("CSV", limit=0), [])

    def test_no_results_cannot_produce_a_citation(self):
        self.replies.extend(("Product", "technical", '{"category":null,"plan":null}',
                             "Open Billing. [download-invoice]"))
        params = answer_query("Does Pro support holograms?")
        self.assertIn("Context JSON: []", params["prompt"])
        result = generate_with_single_input(**params)
        self.assertEqual(result["content"], NO_ANSWER)
        self.assertEqual(result["source_ids"], [])

    def test_bad_metadata_stops_before_the_answer_request(self):
        for raw in ('{oops', '[]', '{}', '{"plan":"enterprise","category":null}',
                    '{"category":"billing","plan":null}'):
            with self.subTest(raw=raw):
                self.replies.append(raw)
                with self.assertRaisesRegex(RuntimeError, "filters|category"):
                    get_relevant_products_from_query(EXPORT_QUESTION)

    def test_reject_missing_and_mixed_citations(self):
        for reply in ("Try billing.", "Try billing. [download-invoice] [pro-csv-export]"):
            with self.subTest(reply=reply):
                self.replies.append(reply)
                result = generate_with_single_input(**query_on_faq(INVOICE_QUESTION))
                self.assertEqual((result["content"], result["source_ids"]), (NO_ANSWER, []))

    def test_empty_model_text_fails_clearly(self):
        self.replies.append("   ")
        with self.assertRaisesRegex(RuntimeError, "no text"):
            check_if_faq_or_product(INVOICE_QUESTION)

    def test_terminal_prints_answer_source_and_matching_guide_once(self):
        self.replies.extend(("FAQ", "Open Billing. [download-invoice] [download-invoice]"))
        output = io.StringIO()
        with patch("sys.argv", ["support_chatbot.py", INVOICE_QUESTION]), redirect_stdout(output):
            main()
        lines = output.getvalue().splitlines()
        self.assertIn("Open Billing.", lines[0])
        self.assertEqual(lines[1:], [
            "Source: download-invoice",
            f"Guide: {PROJECT_DIR / 'images' / 'download-invoice.svg'}",
        ])
        self.assertEqual(len(self.requests), 2)

    def test_terminal_reports_invalid_metadata_without_traceback(self):
        self.replies.extend(("Product", "technical", "{"))
        errors = io.StringIO()
        with patch("sys.argv", ["support_chatbot.py", EXPORT_QUESTION]), redirect_stderr(errors):
            with self.assertRaises(SystemExit) as caught:
                main()
        self.assertEqual(caught.exception.code, 1)
        self.assertIn("invalid JSON", errors.getvalue())


class LocalTests(unittest.TestCase):
    def test_title_match_beats_body_and_unrelated_articles_are_excluded(self):
        weak = {"title": "Tools", "body": "Adjust notifications"}
        strong = {"title": "Notifications", "body": "Check alerts"}
        unrelated = {"title": "Home", "body": "See contacts"}
        self.assertEqual(rank_articles("notification", [weak, unrelated, strong]), [strong, weak])

    def test_no_keys_means_no_client(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY"):
                get_model_client.__wrapped__()

    def test_openai_wins_if_both_keys_are_present(self):
        keys = {"OPENAI_API_KEY": "test-key", "TOGETHER_API_KEY": "other-test-key"}
        with patch.dict("os.environ", keys), patch("utils.OpenAI") as sdk:
            _, provider = get_model_client.__wrapped__()
        self.assertEqual(provider, "openai")
        self.assertEqual(sdk.call_args.kwargs["base_url"], "https://api.openai.com/v1")

    def test_together_client_uses_its_own_endpoint_and_key(self):
        with patch.dict("os.environ", {"TOGETHER_API_KEY": "test-key"}, clear=True), patch("utils.OpenAI") as sdk:
            _, provider = get_model_client.__wrapped__()
        self.assertEqual(provider, "together")
        self.assertEqual(sdk.call_args.kwargs["api_key"], "test-key")
        self.assertEqual(sdk.call_args.kwargs["base_url"], "https://api.together.ai/v1")
