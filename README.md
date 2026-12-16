# Customer Support RAG Chatbot

A Python implementation of the Module 4 workflow for a fictional SaaS help center. Account and billing questions use the FAQ. Product support questions retrieve articles about onboarding and troubleshooting. An offline simulator reads the supplied context and returns the relevant article text and its source ID.

## Start here

**Open [support_chatbot.py](support_chatbot.py) in VS Code.** It is the main file. The functions follow the order and names in the Module 4 lab. Scroll to `main()` at the bottom to see how a question becomes a reply.

| File | Purpose |
| --- | --- |
| [support_chatbot.py](support_chatbot.py) | Routing, the five lab exercises, retrieval, and the terminal entry point |
| [utils.py](utils.py) | `generate_params_dict`, `format_query`, article ranking, and the local simulator |
| [help_center.json](help_center.json) | Sample help-center articles with a category and optional plan |
| [test_chatbot.py](test_chatbot.py) | Checks for each exercise and the end-to-end workflow |

## Run it

From the project folder, use Python 3.10 or later.

```sh
python3 support_chatbot.py "How do I download an invoice?"
python3 support_chatbot.py "How do I export a CSV on the Pro plan?"
python3 -m unittest -v
```

The invoice question prints the billing instructions and `Source: download-invoice`. The Pro question prints the bulk CSV steps and `Source: pro-csv-export`. The simulator runs locally with the Python standard library.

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

| Lab exercise | Function | What it returns |
| --- | --- | --- |
| 1. Route the request | `check_if_faq_or_product(query)` | `"FAQ"`, `"Product"`, or `None` |
| 2. Prepare the FAQ answer | `query_on_faq(query, **kwargs)` | A dictionary containing the FAQ prompt and any optional settings |
| 3. Determine task nature | `decide_task_nature(query)` | `"technical"` for lookups or how-to questions, or `"creative"` for drafting |
| 4. Select generation settings | `get_params_for_task(task)` | A dictionary with `temperature` and `top_p` |
| 5. Generate metadata | `generate_metadata_from_query(query)` | JSON text such as `{"category": "troubleshooting", "plan": "pro"}` |

At setup, `generate_faq_layout(FAQ)` formats the stored account and billing articles as text for Exercise 2. The normal FAQ call passes only the query, so `kwargs` is empty. The Exercise 2 test also passes `temperature=0.2` and `max_tokens=60` to verify those settings reach the dictionary.

On the product path, `query_on_products` calls Exercise 3 for the task label. It calls `get_relevant_products_from_query`, which uses Exercise 5, parses the metadata, and ranks articles after filtering by category and plan. Then it adds the article text to the prompt and uses the settings from Exercise 4. An unrelated question takes the fallback path.

The offline simulator returns a matching article passage. The sampling settings are carried through the workflow for practice with the lab’s model-call interface.

## Module 4 reference workflow

This image shows the original clothing-store lab. The help-center implementation above uses the same routing and return flow with a different dataset.

![Module 4 chatbot workflow with function parameters and return values](module-4-chatbot-workflow-parameters.png)
