"""Run a hosted customer support chatbot with two retrieval strategies."""

# These three imports are part of Python's standard library.
import argparse
import json
from pathlib import Path

from openai import OpenAIError

from semantic_search import ensure_encoder, semantic_search

# Python loads these helpers from utils.py in this same folder.
from utils import (
    NO_ANSWER,
    format_query,
    generate_params_dict,
    generate_with_single_input,
    rank_articles,
    trace_step,
)


# Load the help center.
# Resolve the data path from this file so it also works outside the project folder.
PROJECT_DIR = Path(__file__).resolve().parent
ARTICLES = json.loads((PROJECT_DIR / "help_center.json").read_text(encoding="utf-8"))
FAQ = [article for article in ARTICLES if article["category"] in {"account", "billing"}]
PRODUCT_ARTICLES = [
    article for article in ARTICLES if article["category"] in {"onboarding", "troubleshooting"}
]

# The model sees only the valid filter values from the product part of the catalog.
CATEGORIES = sorted({article["category"] for article in PRODUCT_ARTICLES})
PLANS = sorted({article["plan"] for article in PRODUCT_ARTICLES if article["plan"]})


# Route the question.
def check_if_faq_or_product(query: str, simplified: bool = False) -> str | None:
    """Give answer_query a branch label. An unrecognized label becomes None."""
    prompt = (
        "Task: route\n"
        "Return exactly one label: FAQ for account or billing questions, Product for onboarding "
        "or troubleshooting, including drafting a teammate invitation. Use Other for unrelated questions.\n"
        "Password, account email, sign-out, payment and subscription questions are FAQ.\n"
        "Where can I download an invoice? -> FAQ\n"
        "How do I export a report? -> Product\n"
        f"{format_query(query)}"
    )
    if simplified:
        prompt = (
            "Task: route\n"
            "One label. FAQ = account/billing. Product = setup, support or invites. "
            "Other = unrelated.\n"
            f"{format_query(query)}"
        )
    # First build the arguments, then unpack them into the hosted model call.
    params = generate_params_dict(prompt, temperature=0.4, max_tokens=12)
    label = generate_with_single_input(**params)["content"].strip().casefold()
    return {"faq": "FAQ", "product": "Product"}.get(label)


def generate_faq_layout(faq_records: list[dict]) -> str:
    """Turn the stored FAQ records into text for the answer prompt."""
    return json.dumps(faq_records, ensure_ascii=False)


# Prepare this once when the file loads. The FAQ branch reuses the same text.
FAQ_LAYOUT = generate_faq_layout(FAQ)


# Prepare the FAQ answer request.
def query_on_faq(query: str, simplified: bool = False, **kwargs) -> dict:
    """Combine the question, stored FAQ text and optional settings for the final call."""
    # simplified controls retrieval. Only options such as temperature enter kwargs.
    layout = FAQ_LAYOUT
    if simplified:
        with trace_step("retrieve_faq"):
            matches = semantic_search(query, FAQ, limit=2)
        layout = generate_faq_layout(matches)
    prompt = (
        "Task: answer FAQ\n"
        "Use only the supplied FAQ articles as evidence. Cite the chosen article by placing "
        f"its exact ID in square brackets. If no article answers the question, reply: {NO_ANSWER}\n"
        f"Context JSON: {layout}\n"
        f"{format_query(query)}"
    )
    return generate_params_dict(prompt, **kwargs)


# Classify the product support task.
def decide_task_nature(query: str, simplified: bool = False) -> str:
    """Classify a product question so the caller can pick generation settings."""
    prompt = (
        "Task: nature\n"
        "Return exactly one label. Return technical for a product lookup or how-to question. "
        "Return creative for drafting or brainstorming.\n"
        "Show me how to export a CSV. -> technical\n"
        "Draft an invitation for my teammate. -> creative\n"
        f"{format_query(query)}"
    )
    if simplified:
        prompt = (
            "Task: nature\n"
            "One label. creative = drafting or ideas. technical = lookups or how-to.\n"
            f"{format_query(query)}"
        )
    # Allow a few tokens for the short label and any surrounding whitespace.
    params = generate_params_dict(prompt, temperature=0, max_tokens=12)
    return generate_with_single_input(**params)["content"].strip().lower()


# Return generation settings for the task label.
def get_params_for_task(task: str) -> dict:
    """Look up one pair of settings locally. This function makes no model call."""
    # Technical instructions use less variation. Drafting allows more variation.
    # .get() returns the matching inner dictionary or the default for an unknown label.
    settings = {
        "technical": {"temperature": 0.2, "top_p": 0.3},
        "creative": {"temperature": 1.0, "top_p": 0.9},
    }
    return settings.get(task, {"temperature": 0.5, "top_p": 0.5})


# Generate metadata for retrieval.
def generate_metadata_from_query(query: str) -> str:
    """Ask the model for filters and return its JSON text to the retrieval function."""
    prompt = (
        "Task: metadata\n"
        "Return a JSON object with category and plan. "
        f"Allowed categories: {CATEGORIES}. Allowed plans: {PLANS}. "
        "Invitations, imports, workspace creation and calendar setup are onboarding. "
        "Report exports, recovery and missing alerts are troubleshooting. "
        "Use null for an unclear category or a plan the customer did not name.\n"
        f"{format_query(query)}"
    )
    params = generate_params_dict(
        prompt, temperature=0, max_tokens=100, response_format={"type": "json_object"}
    )
    return generate_with_single_input(**params)["content"]


def get_relevant_products_from_query(
    query: str, *, simplified: bool = False, limit: int = 3
) -> list[dict]:
    """Choose local semantic retrieval or a hosted filter followed by word ranking."""
    if limit <= 0:
        return []
    if simplified:
        # No model-generated category or plan. Search across all product articles.
        return semantic_search(query, PRODUCT_ARTICLES, limit=limit)
    raw = generate_metadata_from_query(query)
    try:
        metadata = json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError("The model returned invalid JSON for the article filters.") from error
    if not isinstance(metadata, dict) or not {"category", "plan"} <= metadata.keys():
        raise RuntimeError("The article filters need both category and plan.")
    category, plan = metadata["category"], metadata["plan"]
    if (category is not None and category not in CATEGORIES) or (plan is not None and plan not in PLANS):
        raise RuntimeError("The model returned an unknown category or plan.")

    # A null filter means no restriction. An article with plan=None applies to all plans.
    candidates = [
        article
        for article in PRODUCT_ARTICLES
        if (category is None or article["category"] == category)
        and (plan is None or article["plan"] in (None, plan))
    ]
    return rank_articles(query, candidates)[:limit]


def generate_items_context(results: list[dict]) -> str:
    """Serialize only the retrieved articles for the final product prompt."""
    return json.dumps(results, ensure_ascii=False)


def query_on_products(query: str, simplified: bool = False) -> dict:
    """Prepare an answer request and return it to answer_query."""
    # Each call returns here. The label controls style, the articles supply facts.
    task = decide_task_nature(query, simplified)
    with trace_step("retrieve_products"):
        results = get_relevant_products_from_query(query, simplified=simplified)
    context = generate_items_context(results)
    settings = get_params_for_task(task)
    # A semantic match can include both Basic and Pro. Keep this instruction explicit.
    plan_rule = "Only use articles for the requested plan or all plans. " if simplified else ""
    prompt = (
        "Task: answer products\n"
        f"The task is {task if task in ('technical', 'creative') else 'general'}. "
        "For creative requests, draft the requested message using the article facts. "
        f"{plan_rule}Use only the retrieved product help articles as evidence. Cite the chosen article "
        f"by placing its exact ID in square brackets. If none answers the question, reply: {NO_ANSWER}\n"
        f"Context JSON: {context}\n"
        f"{format_query(query)}"
    )
    return generate_params_dict(prompt, **settings)


# Bring the two branches together.
def answer_query(query: str, simplified: bool = False) -> dict:
    """Run the selected branch and return arguments for the separate answer call."""
    if simplified and query.strip():
        ensure_encoder()
    # The router returns here. Pass the original question to the selected function.
    label = check_if_faq_or_product(query, simplified) if query.strip() else None
    if label == "FAQ":
        with trace_step("faq"):
            return query_on_faq(query, simplified)
    if label == "Product":
        with trace_step("product"):
            return query_on_products(query, simplified)
    return generate_params_dict(
        f"Task: answer other\nReply with this exact sentence: {NO_ANSWER}\n{format_query(query)}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the customer support chatbot a question.")
    parser.add_argument("question", help="A help-center question in quotes")
    parser.add_argument(
        "--simplified", action="store_true", help="Use short prompts and local semantic retrieval"
    )
    args = parser.parse_args()
    try:
        # answer_query chooses the branch and returns the prompt and settings.
        params = answer_query(args.question, simplified=args.simplified)
        # The final answer call goes to the hosted model through utils.py.
        response = generate_with_single_input(**params)
    except (OpenAIError, RuntimeError) as error:
        parser.exit(1, f"Chatbot error: {error}\n")
    print(response["content"])
    # Match each verified source to its local picture. No images go to the API.
    for source_id in response["source_ids"]:
        print(f"Source: {source_id}")
        print(f"Guide: {PROJECT_DIR / 'images' / (source_id + '.svg')}")


if __name__ == "__main__":
    main()
