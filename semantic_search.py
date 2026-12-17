"""Local sentence embeddings for the simplified retrieval path."""

from functools import cache, lru_cache

# Pin the weights and tokenizer together so results are reproducible.
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


@cache
def load_encoder():
    """Load the tokenizer and ONNX model once. The first run downloads both."""
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    tokenizer = Tokenizer.from_file(hf_hub_download(MODEL, "tokenizer.json", revision=REVISION))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.no_padding()
    model = ort.InferenceSession(
        hf_hub_download(MODEL, "onnx/model.onnx", revision=REVISION),
        providers=["CPUExecutionProvider"],
    )
    return tokenizer, model


def ensure_encoder():
    """Fail before any paid routing request if semantic search cannot start."""
    try:
        load_encoder()
    except Exception as error:
        raise RuntimeError(
            "Cannot load MiniLM. Install requirements.txt and allow the initial "
            "Hugging Face download, or run the standard chatbot without --simplified."
        ) from error


def embed(text: str):
    """Average the unpadded word-piece vectors and scale the result to unit length."""
    import numpy as np

    tokenizer, model = load_encoder()
    tokens = tokenizer.encode(text)
    inputs = {
        "input_ids": np.array([tokens.ids], dtype=np.int64),
        "attention_mask": np.array([tokens.attention_mask], dtype=np.int64),
        "token_type_ids": np.array([tokens.type_ids], dtype=np.int64),
    }
    hidden = model.run(["last_hidden_state"], inputs)[0]
    vector = hidden[0].mean(axis=0)
    return vector / max(np.linalg.norm(vector), 1e-12)


# Reuse article vectors between questions. Never cache a customer's query here.
article_vector = lru_cache(maxsize=256)(embed)


def semantic_search(query: str, articles: list[dict], *, limit: int) -> list[dict]:
    """Compare the query with each article, returning up to limit closest records."""
    if not query.strip() or limit <= 0 or not articles:
        return []
    question = embed(query)

    def similarity(article):
        text = f"{article['title']}\n{article['body']}"
        # The dot product of two unit vectors is their cosine similarity.
        return float(question @ article_vector(text))

    return sorted(articles, key=similarity, reverse=True)[:limit]
