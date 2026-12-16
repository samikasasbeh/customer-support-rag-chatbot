"""Prompt helpers and a local simulator for the Module 4 workflow."""

import json
import re


NO_ANSWER = "I couldn't find that in the help center."

IGNORE_WORDS = {
    "a", "an", "and", "can", "do", "for", "how", "i", "in", "is", "it",
    "my", "of", "on", "or", "the", "to", "what", "where", "with", "you", "your",
}
CATEGORY_TERMS = {
    "billing": {"bill", "billing", "card", "invoice", "payment"},
    "account": {"account", "login", "password", "profile", "sign"},
    "onboarding": {"invite", "invitation", "member", "onboarding", "teammate"},
    "troubleshooting": {"csv", "export", "report"},
}


def format_query(query: str) -> str:
    """Put the original question on a line the simulator can read."""
    return f"Query JSON: {json.dumps(query, ensure_ascii=False)}"


def generate_params_dict(
    prompt: str,
    temperature: float | None = None,
    role: str = "user",
    top_p: float | None = None,
    max_tokens: int = 500,
    model: str = "local-simulator",
) -> dict:
    return {
        "prompt": prompt,
        "temperature": temperature,
        "role": role,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "model": model,
    }


def _terms(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", text.casefold()))
    return {word.removesuffix("s") if len(word) > 4 else word for word in words - IGNORE_WORDS}


def _metadata(query: str) -> dict:
    terms = _terms(query)
    category = next((name for name, signals in CATEGORY_TERMS.items() if terms & signals), None)
    plan = next((name for name in ("basic", "pro") if name in terms), None)
    return {"category": category, "plan": plan}


def rank_articles(query: str, articles: list[dict]) -> list[dict]:
    """Rank articles by word overlap, prioritizing matches in the title."""
    query_terms = _terms(query)
    matches = []
    for article in articles:
        title_score = len(query_terms & _terms(article["title"]))
        body_score = len(query_terms & _terms(article["body"]))
        score = 2 * title_score + body_score
        if score:
            matches.append((score, article))
    matches.sort(key=lambda match: match[0], reverse=True)
    return [article for _, article in matches]


def _read_prompt_line(prompt: str, prefix: str):
    line = next((line for line in prompt.split("\n") if line.startswith(prefix)), None)
    if line is None:
        raise ValueError(f"Missing prompt line {prefix!r}")
    return json.loads(line[len(prefix):])


def generate_with_single_input(prompt: str, **_settings) -> dict:
    """Simulate the lab's inference calls without an API key."""
    task = prompt.partition("\n")[0]
    query = _read_prompt_line(prompt, "Query JSON: ")
    source_ids = []
    if task == "Task: route":
        category = _metadata(query)["category"]
        if category in {"account", "billing"}:
            content = "FAQ"
        elif category in {"onboarding", "troubleshooting"}:
            content = "Product"
        else:
            content = "Other"
    elif task == "Task: nature":
        content = "creative" if _terms(query) & {"brainstorm", "draft", "suggest", "write"} else "technical"
    elif task == "Task: metadata":
        content = json.dumps(_metadata(query))
    elif task in {"Task: answer FAQ", "Task: answer products"}:
        articles = _read_prompt_line(prompt, "Context JSON: ")
        matches = rank_articles(query, articles)
        if matches:
            content = matches[0]["body"]
            source_ids = [matches[0]["id"]]
        else:
            content = NO_ANSWER
    elif task == "Task: answer other":
        content = NO_ANSWER
    else:
        raise ValueError(f"Unknown simulator task {task!r}")
    return {"role": "assistant", "content": content, "source_ids": source_ids}
