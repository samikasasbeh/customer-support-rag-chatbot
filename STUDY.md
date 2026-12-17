# Follow one question through the chatbot

This walkthrough follows the default standard mode. [Compare both modes](#6-compare-the-same-question) after following the first request.

Start with [support_chatbot.py](support_chatbot.py) and keep [test_chatbot.py](test_chatbot.py) open beside it. In VS Code, press **⌘⇧V** to preview this file. You can follow the numbered steps even if your Markdown viewer doesn’t render Mermaid.

## 1. Run the tests first

In **Terminal → New Terminal**, make sure the folder contains `support_chatbot.py`. The commands below use the virtual environment in that folder. For a fresh checkout, follow the [setup instructions](README.md#setup) first.

```sh
.venv/bin/python -m unittest -v
```

Look for the test count and **OK**. A run with zero tests usually means the terminal is in the wrong folder. To focus on one part, run one line at a time.

```sh
.venv/bin/python -m unittest -v test_data
.venv/bin/python -m unittest -v test_chatbot.ExerciseTests
.venv/bin/python -m unittest -v test_chatbot.WorkflowTests
.venv/bin/python -m unittest -v test_chatbot.LocalTests
```

A **FAIL** means a result differed from the expectation. An **ERROR** means an exception interrupted the test. Start at the last line of the first traceback. Save your Python file with **⌘S** before rerunning. Each command launches a new Python process and reads the saved file.

The normal tests use sample HTTP replies in place of paid model calls. The real Python functions still build prompts, send requests through the SDK’s test transport, parse responses, retrieve articles, check citations and print output. These checks cover your code. Only a live run can show how a hosted model responds to your wording.

## 2. Start with the simplest return value

Run this one test and open the method with the same name in `test_chatbot.py`.

```sh
.venv/bin/python -m unittest -v test_chatbot.ExerciseTests.test_get_params_for_task_uses_presets
```

The test calls `get_params_for_task("technical")`. Inside the function, `task` is the string `"technical"`. The dictionary lookup finds that key. The caller receives only its two settings.

| Argument passed in | Dictionary returned |
| --- | --- |
| `"technical"` | `{"temperature": 0.2, "top_p": 0.3}` |
| `"creative"` | `{"temperature": 1.0, "top_p": 0.9}` |
| Any other label | `{"temperature": 0.5, "top_p": 0.5}` |

These presets control how much the answer wording can vary. Lower temperature concentrates probability on the most likely next words. Smaller top-p narrows the set of words the model can sample from. Here the technical setting aims for repeatable instructions, while the creative setting allows more variety.

## 3. Inspect the FAQ without spending anything

When Python imports the main file, it reads [help_center.json](help_center.json) and splits 14 records into 6 FAQ and 8 product articles. `generate_faq_layout(FAQ)` turns the FAQ list into one JSON string stored in `FAQ_LAYOUT`. This runs once when the module loads. It gives the model the written policies to consult.

Paste this whole block into the terminal. It prints the actual prompt and settings, then exits before any API call.

```sh
.venv/bin/python - <<'PY'
from support_chatbot import query_on_faq

question = "How do I download an invoice?"
params = query_on_faq(question, temperature=0.2, max_tokens=60)
print(params["prompt"])
print(params["temperature"], params["max_tokens"])
PY
```

1. In `query_on_faq(query: str, simplified: bool = False, **kwargs)`, Python puts the question in `query` and collects the extra named arguments as `kwargs = {"temperature": 0.2, "max_tokens": 60}`. A call with only the question gives `kwargs = {}`.
2. `format_query(query)` converts the question to one JSON-quoted line. The final prompt contains instructions, the FAQ articles and that line. The words `Task: answer FAQ` are ordinary prompt text chosen for this project.
3. `generate_params_dict(prompt, **kwargs)` unpacks the two settings into named arguments. It fills in defaults and returns a dictionary. In the example above, the last output is `0.2 60`.
4. During a real chat, `answer_query` passes that dictionary back to `main`. Only then does `generate_with_single_input(**params)` send the final prompt. The earlier routing call decided which branch to take.

![Illustrated invoice example](images/download-invoice.svg)

## 4. Trace a product question

Use **How do I export a CSV on the Pro plan?** Read the solid calls and dashed returns from top to bottom. The caller is `main()` for a single question or `compare_query_modes(query)` for a comparison. The latter runs this sequence once with `simplified=False` and once with `simplified=True`.

```mermaid
sequenceDiagram
    participant C as Caller
    participant A as answer_query
    participant R as Router
    participant P as query_on_products
    participant S as Product search
    participant U as Hosted model
    C->>A: query, simplified
    A->>R: query, simplified
    R->>U: 1. Routing prompt
    U-->>R: Product
    R-->>A: Product
    A->>P: query, simplified
    P->>U: 2. Task prompt
    U-->>P: technical
    P->>S: query, simplified
    alt Standard
        S->>U: 3. Metadata prompt
        U-->>S: troubleshooting, pro
        S->>S: Filter and rank
        S-->>P: Pro export guide
    else Simplified
        S->>S: Rank with MiniLM
        S-->>P: Three guides
    end
    P->>P: Format context
    P->>P: Select settings
    P->>P: Build params
    P-->>A: params
    A-->>C: params
    C->>U: generate_with_single_input(**params)
    U-->>C: Answer and sources
```

The router is `check_if_faq_or_product(query, simplified)`. The product branch calls `decide_task_nature(query, simplified)` and passes the original question to `get_relevant_products_from_query(query, simplified=simplified)`. The search limit defaults to three. Both modes ask the model to route the question, classify the task and write the answer. Standard mode adds a fourth request for metadata. In simplified mode the two classification prompts are shorter.

**Standard retrieval.** `generate_metadata_from_query(query)` returns JSON text such as `'{"category":"troubleshooting","plan":"pro"}'`. Python turns it into a dictionary with `json.loads`. Filtering removes the Basic export guide and the onboarding guide about importing CSV files. Articles for all plans remain eligible. The ranker awards two points per matching title word and one per matching body word.

**Simplified retrieval.** The search function calls `semantic_search(query, PRODUCT_ARTICLES, limit=3)` directly. This saves one hosted request. The Pro and Basic guides can both appear in the results. Look at the source IDs in the [benchmark](BENCHMARK.md) to see the tradeoff.

**Final answer.** In both modes, `query_on_products` calls `generate_items_context(results)` for the evidence and `get_params_for_task(task)` for the settings. It calls `generate_params_dict(prompt, **settings)` locally and sends the result back through `answer_query`. The caller runs `generate_with_single_input(**params)` to get the checked answer and source IDs. The terminal prints the matching guide path. The comparison records usage and timing for each mode.

![Illustrated Pro export example](images/pro-csv-export.svg)

### Watch these values in VS Code

1. Select the project's `.venv/bin/python` with **Python: Select Interpreter**. Open `support_chatbot.py` and click the gutter beside `task = decide_task_nature(query, simplified)` to set a breakpoint.
2. With the VS Code Python extension, open **Testing**, configure **unittest**, select the project root and `test*.py`. Debug the test named `test_product_call_order_settings_and_exact_evidence`.
3. Press **F10** to run one line and return to the caller. Inspect `task`, `results`, `context` and `settings` in **Variables**. Press **F11** on a function call to look inside it.

The same test runs from the terminal without the debugger.

```sh
.venv/bin/python -m unittest -v test_chatbot.WorkflowTests.test_product_call_order_settings_and_exact_evidence
```

## 5. Rewrite one function at a time

Keep this working folder as your reference. In a separate practice copy, rewrite one function, save it and run its test before moving on. Read each expected value before reading the implementation.

| Order | Function to rewrite | Test method in `test_chatbot.ExerciseTests` |
| --- | --- | --- |
| 1 | `get_params_for_task(task: str) -> dict` | `test_get_params_for_task_uses_presets` |
| 2 | `query_on_faq(query: str, simplified: bool = False, **kwargs) -> dict` | `test_faq_prompt_carries_the_question_articles_and_overrides` |
| 3 | `check_if_faq_or_product(query: str, simplified: bool = False) -> str or None` | `test_route_returns_the_branch_label` |
| 4 | `decide_task_nature(query: str, simplified: bool = False) -> str` | `test_decide_task_nature_returns_a_label` |
| 5 | `generate_metadata_from_query(query: str) -> str` | `test_metadata_returns_json_text` |

Finish by running the full suite. Then try the [practice questions](PRACTICE.md) and predict which article each one should cite. A valid citation means the article was present in the prompt. Read the article to check that it actually supports the answer.

## 6. Compare the same question

Run `python benchmark.py` from the activated environment. Find the row for `pro-csv-export`. The question is “How do I export a CSV on Pro?”

1. Both versions call `check_if_faq_or_product(query, simplified)`. The benchmark supplies the label `Product`. Live mode asks the hosted model.
2. Both versions call `decide_task_nature(query, simplified)` and use the label to choose settings. The simplified version shortens the classification prompts.
3. In standard mode, `get_relevant_products_from_query` calls `generate_metadata_from_query`. The benchmark supplies category `troubleshooting` and plan `pro`. The filter removes the Basic export guide before word ranking.
4. In simplified mode, the same retrieval function goes straight to `semantic_search(query, PRODUCT_ARTICLES, limit=3)`. MiniLM converts the question and each article into lists of numbers called embeddings. A higher cosine similarity moves the article closer to the front of the results. Both plans can appear here.
5. The selected records go into `generate_items_context(results)`. That function turns them into JSON text. The parent combines it with the original question and the settings. The benchmark counts the final prompt and stops there.
6. In a live run, `generate_with_single_input(**params)` sends that final prompt, checks the cited IDs and returns the answer. Run `python compare.py "How do I export a CSV on Pro?"` with an API key to see the two real answers and their costs if you supply rates.

### Read the trace

Look for `model.metadata` under `retrieve_products` in the standard trace. It represents the hosted call that turns the question into filter values. The simplified trace skips that call. A product question still needs the two classification calls and the final answer call.

Each mode has a distinct trace ID. Each step has a name, a parent and a duration. When a model reports token usage, its step includes input and output counts. The parent measures its children as part of its own elapsed time, so adding every duration would count time twice.

### Try an FAQ

For `query_on_faq("How do I download an invoice?", simplified=True, max_tokens=60)`, the function uses `simplified` locally to choose two records. The only extra model setting in `kwargs` is `max_tokens=60`. Both versions make the same number of hosted calls for an FAQ. The smaller context accounts for most of the token reduction.
