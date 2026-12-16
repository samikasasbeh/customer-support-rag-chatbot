# Customer Support RAG Chatbot

A Python mini-project that uses retrieval-augmented generation (RAG) to answer questions about a fictional SaaS help center. Account and billing questions use the FAQ. Product support questions retrieve articles about onboarding and troubleshooting. The chatbot sends the question and relevant article text to a hosted language model and shows the cited source.

## Start here

Try one of the [sample questions](PRACTICE.md) to see how the chatbot uses its 14 fictional help articles. The [implementation walkthrough](STUDY.md) traces a question from routing to retrieval and the final reply.

![Example help-center picture guide](images/pro-csv-export.svg)

Start at `main()` in [support_chatbot.py](support_chatbot.py) to follow how a question becomes a reply.

| File | Purpose |
| --- | --- |
| [support_chatbot.py](support_chatbot.py) | Question routing, article retrieval, prompt assembly, and the terminal entry point |
| [utils.py](utils.py) | `generate_params_dict`, `format_query`, article ranking, and the real model call |
| [help_center.json](help_center.json) | Sample help-center articles with a category and optional plan |
| [test_chatbot.py](test_chatbot.py) | Checks for individual functions and the end-to-end workflow |

## Run the unit tests

With the project environment installed, open the project folder in VS Code and select **Terminal → New Terminal**.

```sh
.venv/bin/python -m unittest -v
```

Expect 32 tests and **OK**. The suite supplies test HTTP responses and needs no API key. It checks data, pictures, request bodies, filters, ranking, citations, error handling and terminal output.

## Run it

From the project folder, use Python 3.10 or later and install the OpenAI SDK.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'openai>=2,<3'
```

For OpenAI, set `OPENAI_API_KEY` in your VS Code terminal. On macOS with zsh, the following command prompts for the key without displaying what you type.

```sh
read -rs "OPENAI_API_KEY?OpenAI API key: "
export OPENAI_API_KEY
.venv/bin/python support_chatbot.py "How do I download an invoice?"
```

By default, OpenAI uses `gpt-5.4-mini`. To use Together AI, set `TOGETHER_API_KEY` instead and run the same Python command. That selects `Qwen/Qwen3.5-9B` by default. If both keys are present, OpenAI is selected. Use `OPENAI_MODEL` or `TOGETHER_MODEL` to choose another compatible model on that provider. [OpenAI setup](https://developers.openai.com/api/docs/quickstart) · [Together AI compatibility](https://docs.together.ai/docs/inference/openai-compatibility)

After setting a key, you can optionally run two live integration checks. These use billable model calls, normally two for the FAQ and four for the product question. The normal unit test command excludes them.

```sh
.venv/bin/python -m unittest -v live_checks
```

When the answer cites a valid source, the terminal shows the source ID and a local picture path. Open that path in VS Code to view the steps. The model receives text only. Retrieval uses keyword overlap and metadata filters. It can miss synonyms. A citation check verifies that an ID was included in the prompt, so review the underlying article for factual accuracy.

## Function workflow

`main()` passes the customer’s question to `answer_query(query)`. That function runs the router and waits for its label. It sends the original question to the selected branch and gets back a dictionary of generation arguments. Then `main()` calls `generate_with_single_input(**params)` and displays the returned message.

```mermaid
flowchart TD
    M["main()"]
    A["answer_query(query)"]
    R["check_if_faq_or_product(query)"]
    F["query_on_faq(query, **kwargs)"]
    P["query_on_products(query)"]
    G["generate_with_single_input(**params)"]
    M -->|Question| A
    A -->|Question| R
    R -.->|FAQ, Product, or None| A
    A -->|Original question if FAQ| F
    A -->|Original question if Product| P
    F -.->|FAQ prompt and settings| A
    P -.->|Product prompt and settings| A
    A -.->|Parameters for the final model call| M
    M -->|Unpack the parameters| G
    G -.->|Message with answer and source ID| M
```

| Step | Function | What it returns |
| --- | --- | --- |
| 1. Route the request | `check_if_faq_or_product(query)` | `"FAQ"`, `"Product"`, or `None` |
| 2. Prepare the FAQ answer | `query_on_faq(query, **kwargs)` | A dictionary containing the FAQ prompt and any optional settings |
| 3. Determine task nature | `decide_task_nature(query)` | `"technical"` for lookups or how-to questions, or `"creative"` for drafting |
| 4. Select generation settings | `get_params_for_task(task)` | A dictionary with `temperature` and `top_p` |
| 5. Generate metadata | `generate_metadata_from_query(query)` | JSON text such as `{"category": "troubleshooting", "plan": "pro"}` |

At setup, `generate_faq_layout(FAQ)` formats the account and billing articles for the FAQ prompt. The normal FAQ call passes only the query, so `kwargs` is empty. The FAQ unit test passes `temperature=0.2` and `max_tokens=60` to check that optional settings reach the dictionary.

On the product path, `query_on_products` classifies the request as technical or creative. The retrieval function parses the query metadata, filters articles by category and plan, and ranks the matches. The product prompt includes those articles and uses the generation settings for the task. An unrelated question takes the fallback path.

In `utils.py`, `get_model_client()` initializes the SDK client on the first request. `generate_params_dict()` prepares the arguments and `generate_with_single_input()` calls `client.chat.completions.create(...)`. The helper sends the `max_tokens` value as `max_completion_tokens` on OpenAI or `max_tokens` on Together AI. [OpenAI parameter reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) · [Together AI parameter reference](https://docs.together.ai/reference/chat-completions)
