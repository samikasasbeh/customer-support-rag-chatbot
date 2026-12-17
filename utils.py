"""Prompt helpers, article ranking, and the real model call."""

import json
import os
import re
from contextlib import nullcontext
from contextvars import ContextVar
from functools import cache

from openai import OpenAI


# compare.py installs a tracer for one comparison. Regular chat needs no collector.
active_tracer = ContextVar("active_tracer", default=None)


def trace_step(name: str):
    """Time one operation when tracing is enabled. Otherwise do nothing."""
    tracer = active_tracer.get()
    return tracer.start_as_current_span(name) if tracer else nullcontext()


NO_ANSWER = "I couldn't find that in the help center."

IGNORE_WORDS = {
    "a", "an", "and", "can", "do", "for", "how", "i", "in", "is", "it",
    "basic", "pro", "plan", "please", "me", "show", "from", "as",
    "my", "of", "on", "or", "the", "to", "what", "where", "with", "you", "your",
}


def format_query(query: str) -> str:
    """Keep the original question separate from the prompt instructions."""
    return f"Query JSON: {json.dumps(query, ensure_ascii=False)}"


def generate_params_dict(
    prompt: str,
    temperature: float | None = None,
    role: str = "user",
    top_p: float | None = None,
    max_tokens: int = 500,
    model: str | None = None,
    response_format: dict | None = None,
) -> dict:
    """Package one request. The caller passes the returned dict as **params."""
    # This step prepares the model arguments. The API call happens below.
    return {
        "prompt": prompt,
        "temperature": temperature,
        "role": role,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "model": model,
        "response_format": response_format,
    }


def _terms(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", text.casefold()))
    return {word.removesuffix("s") if len(word) > 4 else word for word in words - IGNORE_WORDS}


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


@cache
def get_model_client() -> tuple[OpenAI, str]:
    """Create the SDK client on the first request and reuse it afterward."""
    if os.getenv("OPENAI_API_KEY"):
        return OpenAI(base_url="https://api.openai.com/v1", timeout=30.0), "openai"
    if key := os.getenv("TOGETHER_API_KEY"):
        # Together hosts the Qwen model and accepts the OpenAI client.
        return OpenAI(api_key=key, base_url="https://api.together.ai/v1", timeout=30.0), "together"
    raise RuntimeError("Set OPENAI_API_KEY or TOGETHER_API_KEY in this terminal before running the chatbot.")


def generate_with_single_input(
    prompt: str,
    temperature: float | None = None,
    role: str = "user",
    top_p: float | None = None,
    max_tokens: int = 500,
    model: str | None = None,
    response_format: dict | None = None,
) -> dict:
    """Send one prompt to a hosted model and return its reply."""
    client, provider = get_model_client()
    options = {
        key: value
        for key, value in (("temperature", temperature), ("top_p", top_p), ("response_format", response_format))
        if value is not None
    }
    if provider == "together":
        model = model or os.getenv("TOGETHER_MODEL") or "Qwen/Qwen3.5-9B"
        options["max_tokens"] = max_tokens
        if model == "Qwen/Qwen3.5-9B":
            options["extra_body"] = {"reasoning": {"enabled": False}}
    else:
        model = model or os.getenv("OPENAI_MODEL") or "gpt-5.4-mini"
        # Map the max_tokens argument to OpenAI's current API field.
        options["max_completion_tokens"] = max_tokens
        if model.startswith("gpt-5.4"):
            options["reasoning_effort"] = "none"

    # The first line is our fixed task name. Customer text stays out of these spans.
    step = prompt.partition("\n")[0].removeprefix("Task: ")
    if step not in {"route", "nature", "metadata", "answer FAQ", "answer products", "answer other"}:
        step = "request"
    with trace_step("model." + step.replace(" ", "_")) as span:
        completion = client.chat.completions.create(
            model=model,
            messages=[{"role": role, "content": prompt}],
            **options,
        )
        if span is not None:
            span.set_attribute("model", model)
            # Missing usage stays unknown. Never report a missing value as zero.
            usage = completion.usage
            if usage is not None:
                if usage.prompt_tokens is not None:
                    span.set_attribute("input_tokens", usage.prompt_tokens)
                if usage.completion_tokens is not None:
                    span.set_attribute("output_tokens", usage.completion_tokens)
    message = completion.choices[0].message
    content = (message.content or "").strip()
    if not content:
        raise RuntimeError("The model returned no text. Check the model and output token limit.")

    # Only report article IDs that were actually included in the answer prompt.
    source_ids = []
    prefix = "Context JSON: "
    context = next((line[len(prefix):] for line in prompt.split("\n") if line.startswith(prefix)), None)
    if context is not None:
        allowed_ids = {article["id"] for article in json.loads(context)}
        cited_ids = re.findall(r"\[([a-z0-9-]+)\]", content)
        # Reject the entire reply if even one citation is outside this prompt.
        if cited_ids and all(source in allowed_ids for source in cited_ids):
            source_ids = list(dict.fromkeys(cited_ids))
        else:
            content = NO_ANSWER
    elif prompt.startswith("Task: answer other\n"):
        # An unrelated request has no evidence, so only the fallback is allowed.
        content = NO_ANSWER
    return {"role": message.role, "content": content, "source_ids": source_ids}
