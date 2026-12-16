# Customer Support Chatbot

A Python practice project for Module 4 of a retrieval-augmented generation course. The chatbot is designed to answer questions about a fictional SaaS product using its help center. The sample articles cover account access, billing, onboarding, and troubleshooting.

This repository is a starter. The help-center data and test suite are ready. The four functions in `support_chatbot.py` are the exercises.

## Module 4 reference workflow

This diagram traces the original clothing-store lab, including its function parameters, return values, and FAQ and product paths. The help-center adaptation follows below.

![Module 4 chatbot workflow with function parameters and return values](module-4-chatbot-workflow-parameters.png)

## Workflow

`answer_question` coordinates the request. Each helper sends its result back to that function.

```mermaid
flowchart TD
    U["Caller"]
    A["answer_question(question, articles, generate)"]
    M["extract_metadata(question)"]
    R["retrieve_articles(question, metadata, articles, limit=3)"]
    P["build_prompt(question, articles)"]
    G["generate(prompt)"]
    U -->|Customer question, help articles, generator| A
    A -->|Question| M
    M -.->|Category and plan| A
    A -->|Question, metadata, and articles| R
    R -.->|Matching articles or an empty list| A
    A -->|Question and matching articles| P
    P -.->|Grounded prompt| A
    A -->|Prompt if there are matches| G
    G -.->|Answer text| A
    A -.->|Answer and source IDs, or fallback| U
```

### Functions to implement

| Function | What it receives | What it returns |
| --- | --- | --- |
| `extract_metadata(question)` | The customer’s question | A dict with `category` and `plan`. Use `None` for each one that is unspecified. |
| `retrieve_articles(question, metadata, articles, *, limit=3)` | The question, metadata, catalog of articles, and optional result limit | Relevant articles ranked with the best match first. Return at most `limit`, or `[]` when nothing matches. |
| `build_prompt(question, articles)` | The question and retrieved articles | One string with the question, each article’s ID, title and body, and instructions to answer using the supplied articles. |
| `answer_question(question, articles, generate)` | The question, help-center articles, and a callable that takes a prompt and returns text | `{"answer": "...", "source_ids": [...]}` with the IDs of the articles passed into the prompt, in order. |

For retrieval, apply a category filter when the question has a category. If the question specifies a plan, include articles for that plan and articles that apply to every plan. Rank the remaining articles by meaningful word overlap with the question. Common words like *the* and *how* alone should yield zero matches. For an empty question or empty retrieval result, return the value of `NO_ANSWER` with `source_ids=[]` and skip the generator.

### Metadata examples

| Customer question | Expected metadata |
| --- | --- |
| How do I download an invoice? | `{"category": "billing", "plan": None}` |
| How do I export a CSV on the Pro plan? | `{"category": "troubleshooting", "plan": "pro"}` |
| How do I invite a teammate? | `{"category": "onboarding", "plan": None}` |
| What is the capital of Italy? | `{"category": None, "plan": None}` |

The allowed categories are `account`, `billing`, `onboarding`, and `troubleshooting`. The plans are `basic` and `pro`. In [the article data](help_center.json), `"plan": null` means the article applies to all plans. Article IDs are stable references for the response.

## Run locally

Open this folder in VS Code. Use Python 3.10 or later. The starter and tests use the Python standard library.

```sh
python3 -m unittest test_data -v
python3 -m unittest -v
```

The first command validates the sample data. The second runs the full suite. Each chatbot test that reaches an unfinished function will report `NotImplementedError` until you replace that function’s placeholder body. The generation tests use a mock callable, so the suite runs without an API key.

Implement the functions in table order. To run just the metadata tests while working on the first function, use:

```sh
python3 -m unittest test_chatbot.MetadataTests -v
```
