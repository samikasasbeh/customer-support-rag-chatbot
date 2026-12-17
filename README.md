# Customer Support RAG Chatbot

A Python chatbot that answers account, billing and product questions from 14 fictional help articles. For a cited answer, the terminal shows the source ID and the path to its illustrated guide. The same question can run through two retrieval strategies.

**Can a support team send less text to a model and still retrieve the right policy?** I tested that question by shortening two classification prompts, retrieving fewer FAQ articles and removing one hosted model call from product search.

[Function workflow](#function-workflow) · [Detailed workflow](#workflow) · [Benchmark results](BENCHMARK.md) · [Code walkthrough](STUDY.md) · [Example questions and guides](PRACTICE.md)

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

## Function workflow

[The chatbot](support_chatbot.py) runs one mode with `main()`. [The comparison](compare.py) runs both modes with `compare_query_modes(query)`. Both use the same two calls. The flag `simplified` is `False` for standard retrieval and `True` for semantic search.

```python
params = answer_query(query, simplified=simplified)
reply = generate_with_single_input(**params)
```

**Solid arrows are calls. Dashed arrows carry results back to the caller.** Follow the numbers for one request. At step 3, only the branch selected by the router runs.

```mermaid
flowchart TD
    M["main() or<br/>compare_query_modes(query)"]
    A["answer_query<br/>(query, simplified)"]
    R["check_if_faq_or_product<br/>(query, simplified)"]
    F["query_on_faq<br/>(query, simplified, **kwargs)"]
    P["query_on_products<br/>(query, simplified)"]
    G["generate_with_single_input<br/>(**params)"]
    M -->|"1. Query + mode"| A
    A -->|"2. Route"| R
    R -.->|"label"| A
    A -->|"3. FAQ"| F
    F -.->|"params"| A
    A -->|"3. Product"| P
    P -.->|"params"| A
    A -.->|"4. params"| M
    M --->|"5. Send"| G
    G -..->|"6. Reply"| M
```

For example, the router returns `"Product"` to `answer_query`. That function passes the **original question** to `query_on_products`. The branch returns a dictionary to `answer_query`, which hands it back to the caller. The caller unpacks it with `**params` to make the final model request. If the router returns `None`, `answer_query` builds fallback parameters directly. Blank questions skip the router and take the same fallback path.

### What each function returns

| Function call | Value returned to its caller |
| --- | --- |
| `check_if_faq_or_product(query, simplified)` | `"FAQ"`, `"Product"` or `None` goes back to `answer_query`. |
| `generate_faq_layout(faq_records)` | A JSON string containing the supplied articles. Standard mode prepares all six once at startup. Simplified mode formats the two closest matches per question. |
| `query_on_faq(query, simplified, **kwargs)` | A dictionary containing the FAQ prompt and model settings. Extra options such as `max_tokens=60` go into `kwargs`. |
| `decide_task_nature(query, simplified)` | A task label such as `"technical"` or `"creative"` goes back to `query_on_products`. |
| `generate_metadata_from_query(query)` | Standard product search receives JSON text such as `{"category": "troubleshooting", "plan": "pro"}`. Simplified search skips this call. |
| `semantic_search(query, articles, limit=...)` | A ranked list of local MiniLM matches. Simplified mode requests two FAQ records or three product records. |
| `get_relevant_products_from_query(query, simplified=simplified, limit=3)` | Up to three product records go back to `query_on_products`. |
| `generate_items_context(results)` | The retrieved records as JSON text for the product prompt. |
| `get_params_for_task(task)` | A dictionary with `temperature` and `top_p`. |
| `query_on_products(query, simplified)` | A dictionary combining the product prompt, retrieved evidence and generation settings. |
| `answer_query(query, simplified)` | The selected branch’s request dictionary, or a fallback request when there is no route. |
| `generate_with_single_input(**params)` | A response dictionary with `role`, `content` and `source_ids`. The fallback has an empty source list. |
| `compare_query_modes(query, rates=None)` | Two result dictionaries in a list, standard first. Each includes the answer, citations, model calls, token usage, elapsed time and trace steps. |

In [utils.py](utils.py), `generate_params_dict(prompt, **settings)` packages the arguments locally. `generate_with_single_input(**params)` gets the cached client from `get_model_client()` and calls `client.chat.completions.create(...)`. The router and classifiers use that same helper for their own model requests.

[Follow a Pro export question through both modes](STUDY.md#4-trace-a-product-question) · [See the detailed workflow](#workflow)

## Workflow

The [full-size diagram](docs/workflow.svg) shows how the standard and simplified paths differ inside each branch. The blue arrows show each function call. The green arrows show what returns to the caller. The final model call happens after `answer_query` returns the prompt and settings.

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
