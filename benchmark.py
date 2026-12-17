"""Replay labeled decisions and measure real retrieval and prompt text without an API key."""

import json
from pathlib import Path
from unittest.mock import patch

import tiktoken

from support_chatbot import answer_query


def measure(case, simplified, encoding):
    """Supply only the known labels. The chatbot builds all the actual prompts."""
    prompts = []

    def use_label(prompt, **kwargs):
        prompts.append(prompt)
        step = prompt.splitlines()[0]
        if step == "Task: route":
            return {"content": case["route"]}
        if step == "Task: nature":
            return {"content": case["task"]}
        if step == "Task: metadata":
            return {"content": json.dumps({"category": case["category"], "plan": case["plan"]})}
        raise AssertionError(f"Unexpected preparation step: {step}")

    # This patch affects only this benchmark. No live model or invented answers.
    with patch("support_chatbot.generate_with_single_input", side_effect=use_label):
        params = answer_query(case["question"], simplified=simplified)
    final = params["prompt"]
    prompts.append(final)
    context = next(line for line in final.splitlines() if line.startswith("Context JSON: "))
    docs = json.loads(context.removeprefix("Context JSON: "))
    ids = [doc["id"] for doc in docs]
    plan = case.get("plan")
    return {
        "calls": len(prompts),  # How many hosted requests this path would make.
        "tokens": sum(len(encoding.encode_ordinary(text)) for text in prompts),
        "sources": ids,
        "hit": case["source"] in ids,
        "mixed_plan": bool(plan and any(doc["plan"] not in (None, plan) for doc in docs)),
    }


def report(cases):
    encoding = tiktoken.get_encoding("o200k_base")
    pairs = [(case, measure(case, False, encoding), measure(case, True, encoding)) for case in cases]
    lines = [
        "# Retrieval and prompt benchmark",
        "",
        "Both modes use the same [labeled questions](evaluation.json). The benchmark supplies the "
        "route, task and standard filters, then runs the real ranking and prompt-building functions. "
        "The expected source ID is used only for scoring.",
        "",
        "## Results",
        "",
        "| Questions | Mode | Planned calls | Prompt tokens | Expected source in context | Different plan also present |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for route in ("FAQ", "Product", "All"):
        subset = [row for row in pairs if route == "All" or row[0]["route"] == route]
        count = len(subset)
        specified = sum(bool(row[0].get("plan")) for row in subset)
        for index, name in [(1, "Standard"), (2, "Simplified")]:
            rows = [row[index] for row in subset]
            calls = sum(r["calls"] for r in rows)
            tokens = sum(r["tokens"] for r in rows)
            hits = sum(r["hit"] for r in rows)
            mixed = sum(r["mixed_plan"] for r in rows)
            conflict = f"{mixed}/{specified}" if specified else "—"
            lines.append(f"| {route} | {name} | {calls} | {tokens:,} | {hits}/{count} | {conflict} |")

    lines += [
        "",
        "The token count covers every prompt string, including the final answer prompt, using "
        "tiktoken’s o200k_base encoding. It excludes chat formatting and generated output. "
        "Planned calls count one request per prompt. This run made zero hosted requests.",
        "",
        "A hit means the expected article appeared anywhere in the context. Standard FAQ always "
        "includes all six articles. Mixed plans count questions naming a plan where the context "
        "also includes an article for a different plan.",
        "",
        "## Per-question evidence",
        "",
        "The source columns list retrieved IDs in the order sent to the answer prompt. "
        "The standard FAQ column uses “all six” for brevity.",
        "",
        "| Expected source | Standard tokens | Simplified tokens | Standard sources | Simplified sources |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    for case, standard, simplified in pairs:
        left = "all six" if case["route"] == "FAQ" else ", ".join(standard["sources"])
        right = ", ".join(simplified["sources"])
        lines.append(f"| {case['source']} | {standard['tokens']} | {simplified['tokens']} "
                     f"| {left or 'none'} | {right or 'none'} |")
    lines += [
        "",
        "## Limits",
        "",
        "These examples exercise one question per article. They do not measure routing accuracy, "
        "answer correctness, hosted latency or actual charges. A prompt can contain the right "
        "article alongside misleading ones. Compare the returned citations with the policies.",
        "",
        "Regenerate this file from the project directory with "
        "\x60python benchmark.py > BENCHMARK.md\x60. See [the README](README.md) for setup.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    data = Path(__file__).with_name("evaluation.json")
    print(report(json.loads(data.read_text(encoding="utf-8"))))
