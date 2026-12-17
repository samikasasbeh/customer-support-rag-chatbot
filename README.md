# Customer Support RAG Chatbot

A Python chatbot that answers account, billing and product questions from 14 fictional help articles. Each answer includes a source ID and a link to an illustrated guide. The same question can run through two retrieval strategies.

**Can a support team send less text to a model and still retrieve the right policy?** I tested that question by shortening two classification prompts, retrieving fewer FAQ articles and removing one hosted model call from product search.

[Benchmark results](BENCHMARK.md) · [Workflow diagram](docs/workflow.svg) · [Code walkthrough](STUDY.md) · [Example questions and guides](PRACTICE.md)

## What changed

| Step | Standard (default) | Simplified |
| --- | --- | --- |
| Route the question | Instructions and examples | Short label definitions |
| Answer an FAQ | Send all six FAQ articles | Send the two closest matches |
| Classify a product request | Examples for technical and creative tasks | Short definitions |
| Find product articles | Ask the model for category and plan, filter locally, then rank by matching words | Rank all product articles by similarity using local MiniLM embeddings |
| Hosted requests | 2 for FAQ, 4 for product | 2 for FAQ, 3 for product |

## Results on 14 questions

| Measure | Standard | Simplified |
| --- | ---: | ---: |
| Prompt text tokens | 5,900 | 3,932 |
| Planned hosted requests | 44 | 36 |
| Expected article in the prompt | 14/14 | 14/14 |
| Plan-specific questions with another plan also in context | 0/3 | 2/3 |

**The simplified path used 33.4% fewer prompt tokens.** The largest reduction came from the FAQ branch. The [reproducible benchmark](BENCHMARK.md) holds routing decisions fixed and runs the actual retrieval and prompt-building code. It measures text sent as input. Live bills, generated answers and response times require separate measurements.

For example, when asked how to export a CSV on Pro, both modes retrieved [the Pro guide](images/pro-csv-export.svg). Simplified search also returned instructions for Basic. I kept standard mode as the default because its plan filter can prevent conflicting instructions from reaching the model.

## Workflow

The blue arrows show each function call. The green arrows show what returns to the caller. The final model call happens after `answer_query` returns the prompt and settings.

![Function calls and return values in the FAQ, product and fallback branches](docs/workflow.svg)

## Setup

Use Python 3.10 or later. Run the scripts from the checkout so they can read the JSON articles and local images. These commands work in a macOS or Linux terminal.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
```

The 42 tests use an HTTP test transport and fixed vectors where appropriate. They require no API key or model downloads. To test real local semantic retrieval without spending API credits, run the benchmark.

```sh
python benchmark.py
```

The first benchmark downloads the [MiniLM encoder](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and the [tiktoken](https://github.com/openai/tiktoken) encoding. Later runs reuse cached files. The [14 labeled cases](evaluation.json) are separate from the [help articles](help_center.json).

## Ask a question

Set `OPENAI_API_KEY` or `TOGETHER_API_KEY` in your terminal. Each live command can incur provider charges. On macOS with zsh, the first two lines below prompt for an OpenAI key without echoing it.

```sh
read -rs "OPENAI_API_KEY?OpenAI API key: "
export OPENAI_API_KEY
python support_chatbot.py "How do I download an invoice?"
python support_chatbot.py --simplified "How do I export a CSV on Pro?"
```

OpenAI takes precedence if both keys are present. The configured defaults are `gpt-5.4-mini` for OpenAI and `Qwen/Qwen3.5-9B` for Together. Use `OPENAI_MODEL` or `TOGETHER_MODEL` to select a compatible model. The optional command `python -m unittest -v live_checks` runs two paid integration checks.

## Compare live runs

```sh
python compare.py "How do I export a CSV on Pro?"
```

This runs the question twice, standard first. A product question normally makes seven hosted requests in total. The JSON output includes both answers, cited sources, elapsed milliseconds, model call counts and each request’s OpenTelemetry trace. Each step names its parent and lists its duration. Model steps also show the provider’s input and output token counts when available.

- The timer excludes one-time model loading and article indexing. Nested step durations overlap. Use `elapsed_ms` for the whole request.
- To estimate cost, append `--rates INPUT OUTPUT` with your provider’s prices in USD per million tokens. Missing rates or usage produce `null`. The estimate assumes flat prices and excludes discounts.
- Run multiple trials before drawing conclusions about latency. The two live calls can route differently. Use [the controlled benchmark](BENCHMARK.md) to isolate prompt and retrieval changes.

## Read the code

| File | Purpose |
| --- | --- |
| [support_chatbot.py](support_chatbot.py) | Entry point, routing, retrieval, generation settings and prompt construction |
| [utils.py](utils.py) | Hosted model client, keyword ranking, citation checks and per-call token usage |
| [semantic_search.py](semantic_search.py) | Local embeddings and cosine similarity |
| [benchmark.py](benchmark.py) | Repeatable comparison using fixed labels |
| [compare.py](compare.py) | Live comparisons and in-memory traces |
| [test_compare.py](test_compare.py) | Checks prompt size, branching, trace structure, token accounting and failure handling |

A cited ID must occur in the supplied context. That check alone cannot establish that the answer is correct. Semantic search also returns the nearest articles when none are a good match. Review the cited text and test unsupported questions before using this approach with real customers.

For a separate demonstration of trace inspection and failure diagnosis in Phoenix, see [Tracing a RAG Pipeline](https://github.com/samikasasbeh/rag-pipeline-tracing).
