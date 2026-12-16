"""Run the Module 4 customer support chatbot from a terminal."""

import argparse
import json
from pathlib import Path

from utils import NO_ANSWER, format_query, generate_params_dict, generate_with_single_input, rank_articles


# 1–2. Setup and load the help center.
ARTICLES = json.loads(Path(__file__).with_name("help_center.json").read_text(encoding="utf-8"))
FAQ = [article for article in ARTICLES if article["category"] in {"account", "billing"}]
PRODUCT_ARTICLES = [article for article in ARTICLES if article["category"] in {"onboarding", "troubleshooting"}]


# 3.1 Exercise 1. Route the question.
def check_if_faq_or_product(query: str) -> str | None:
    prompt = (
        "Task: route\n"
        "Return FAQ for account or billing questions, Product for onboarding or how-to questions, "
        "and Other for unrelated questions.\n"
        "Where can I download an invoice? -> FAQ\n"
        "How do I export a report? -> Product\n"
        f"{format_query(query)}"
    )
    params = generate_params_dict(prompt, temperature=0.4)
    label = generate_with_single_input(**params)["content"].strip()
    return label if label in ("FAQ", "Product") else None


def generate_faq_layout(faq_records: list[dict]) -> str:
    """Turn the stored FAQ records into text for the answer prompt."""
    return json.dumps(faq_records, ensure_ascii=False)


FAQ_LAYOUT = generate_faq_layout(FAQ)


# 3.2 Exercise 2. Prepare the FAQ answer request.
def query_on_faq(query: str, **kwargs) -> dict:
    prompt = (
        "Task: answer FAQ\n"
        "Answer using the supplied FAQ articles. Say when the answer is missing.\n"
        f"Context JSON: {FAQ_LAYOUT}\n"
        f"{format_query(query)}"
    )
    return generate_params_dict(prompt, **kwargs)


# 3.3 Exercise 3. Classify the product support task.
def decide_task_nature(query: str) -> str:
    prompt = (
        "Task: nature\n"
        "Return technical for a product lookup or how-to question. "
        "Return creative for drafting or brainstorming.\n"
        "Show me how to export a CSV. -> technical\n"
        "Draft an invitation for my teammate. -> creative\n"
        f"{format_query(query)}"
    )
    params = generate_params_dict(prompt, temperature=0, max_tokens=1)
    return generate_with_single_input(**params)["content"].strip().lower()


# 3.4 Exercise 4. Return the lab's settings for the task label.
def get_params_for_task(task: str) -> dict:
    settings = {
        "technical": {"temperature": 0.2, "top_p": 0.3},
        "creative": {"temperature": 1.0, "top_p": 0.9},
    }
    return settings.get(task, {"temperature": 0.5, "top_p": 0.5})


# 4.1 Exercise 5. Generate metadata for retrieval.
def generate_metadata_from_query(query: str) -> str:
    prompt = (
        "Task: metadata\n"
        "Return a JSON object with category and plan. "
        "Categories are account, billing, onboarding, and troubleshooting. "
        "Plans are basic and pro. Use null for any unspecified field.\n"
        f"{format_query(query)}"
    )
    params = generate_params_dict(prompt, temperature=0)
    return generate_with_single_input(**params)["content"]


def get_relevant_products_from_query(query: str, *, limit: int = 3) -> list[dict]:
    metadata = json.loads(generate_metadata_from_query(query))
    category, plan = metadata["category"], metadata["plan"]
    candidates = [
        article
        for article in PRODUCT_ARTICLES
        if (category is None or article["category"] == category)
        and (plan is None or article["plan"] in (None, plan))
    ]
    return rank_articles(query, candidates)[:limit]


def generate_items_context(results: list[dict]) -> str:
    return json.dumps(results, ensure_ascii=False)


def query_on_products(query: str) -> dict:
    task = decide_task_nature(query)
    results = get_relevant_products_from_query(query)
    context = generate_items_context(results)
    settings = get_params_for_task(task)
    prompt = (
        "Task: answer products\n"
        "Answer using the retrieved product help articles. Say when the answer is missing.\n"
        f"Context JSON: {context}\n"
        f"{format_query(query)}"
    )
    return generate_params_dict(prompt, **settings)


# 5. Bring the two branches together.
def answer_query(query: str) -> dict:
    """Run the selected branch and return arguments for the separate answer call."""
    label = check_if_faq_or_product(query)
    if label == "FAQ":
        return query_on_faq(query)
    if label == "Product":
        return query_on_products(query)
    return generate_params_dict(f"Task: answer other\n{NO_ANSWER}\n{format_query(query)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the customer support chatbot a question.")
    parser.add_argument("question", help="A help-center question in quotes")
    args = parser.parse_args()
    params = answer_query(args.question)
    response = generate_with_single_input(**params)
    print(response["content"])
    if response["source_ids"]:
        print(f"Source: {response['source_ids'][0]}")


if __name__ == "__main__":
    main()
