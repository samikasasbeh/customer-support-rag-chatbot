"""Function contracts for a small help-center chatbot."""

from typing import Callable, TypedDict


NO_ANSWER = "I couldn't find that in the help center."


class Article(TypedDict):
    id: str
    title: str
    body: str
    category: str
    plan: str | None


class QueryMetadata(TypedDict):
    category: str | None
    plan: str | None


class Reply(TypedDict):
    answer: str
    source_ids: list[str]


def extract_metadata(question: str) -> QueryMetadata:
    """Return the category and plan mentioned or implied by the question."""
    raise NotImplementedError("Implement extract_metadata in support_chatbot.py.")


def retrieve_articles(
    question: str,
    metadata: QueryMetadata,
    articles: list[Article],
    *,
    limit: int = 3,
) -> list[Article]:
    """Filter and rank relevant help-center articles."""
    raise NotImplementedError("Implement retrieve_articles in support_chatbot.py.")


def build_prompt(question: str, articles: list[Article]) -> str:
    """Put the question and retrieved articles into an answer prompt."""
    raise NotImplementedError("Implement build_prompt in support_chatbot.py.")


def answer_question(
    question: str,
    articles: list[Article],
    generate: Callable[[str], str],
) -> Reply:
    """Retrieve context, call the generator, and return the answer and source IDs."""
    raise NotImplementedError("Implement answer_question in support_chatbot.py.")
