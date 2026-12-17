"""Compare two live chatbot runs, including the final answer call."""

import argparse
import json
from math import isfinite
from time import perf_counter

from openai import OpenAIError
from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import utils
from semantic_search import article_vector, ensure_encoder
from support_chatbot import FAQ, PRODUCT_ARTICLES, answer_query
from utils import active_tracer, generate_with_single_input


def token_sum(calls, field):
    """Report unknown if any model request omitted the requested counter."""
    counts = [call.attributes.get(field) for call in calls]
    return None if None in counts else sum(counts)


def summarize(spans, elapsed_ms, reply, rates=None):
    """Count model spans only. Adding parent durations would double-count time."""
    calls = sorted((s for s in spans if s.name.startswith("model.")), key=lambda s: s.start_time)
    root = next((s for s in spans if s.parent is None), None)
    if root is None or not calls:
        raise RuntimeError("The comparison needs recorded spans. Check OpenTelemetry settings.")
    names = {s.context.span_id: s.name for s in spans}
    inputs = token_sum(calls, "input_tokens")
    outputs = token_sum(calls, "output_tokens")
    known = inputs is not None and outputs is not None
    estimate = None
    if known and rates is not None:
        estimate = (inputs * rates[0] + outputs * rates[1]) / 1_000_000

    return {
        "mode": root.name,
        "answer": reply["content"],
        "sources": reply["source_ids"],
        "model_calls": len(calls),
        "input_tokens": inputs,
        "output_tokens": outputs,
        "total_tokens": inputs + outputs if known else None,
        "estimated_usd": estimate,
        "elapsed_ms": round(elapsed_ms, 2),
        "trace_id": format(root.context.trace_id, "032x"),
        "steps": [
            {
                "name": s.name,
                "parent": names.get(s.parent.span_id) if s.parent else None,
                "ms": round((s.end_time - s.start_time) / 1_000_000, 2),
                **dict(s.attributes),
            }
            for s in sorted(spans, key=lambda span: span.start_time)
        ],
    }


def compare_query_modes(query: str, *, rates=None) -> list[dict]:
    """Run the same question twice. Each mode gets one independent OpenTelemetry trace."""
    if not query.strip():
        raise ValueError("Provide a non-empty support question.")
    if rates is not None and (len(rates) != 2 or any(x < 0 or not isfinite(x) for x in rates)):
        raise ValueError("Use two non-negative finite prices per million tokens.")

    # Keep one-time SDK and embedding-model initialization outside the timers.
    utils.get_model_client()
    ensure_encoder()
    for doc in FAQ + PRODUCT_ARTICLES:
        article_vector(f"{doc['title']}\n{doc['body']}")

    provider = TracerProvider(sampler=ALWAYS_ON)
    sink = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(sink))
    tracer = provider.get_tracer("customer-support")
    previous = active_tracer.set(tracer)
    try:
        results = []
        for simplified in (False, True):
            sink.clear()
            name = "simplified" if simplified else "standard"
            start = perf_counter()
            # Start a new root even if another application is already tracing the caller.
            with tracer.start_as_current_span(name, context=Context()) as root:
                if not root.is_recording():
                    raise RuntimeError("Enable OpenTelemetry tracing before running comparisons.")
                params = answer_query(query, simplified=simplified)
                reply = generate_with_single_input(**params)
            elapsed_ms = (perf_counter() - start) * 1000
            results.append(summarize(sink.get_finished_spans(), elapsed_ms, reply, rates))
        return results
    finally:
        active_tracer.reset(previous)
        provider.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--rates", nargs=2, type=float, metavar=("INPUT", "OUTPUT"),
                        help="Optional input and output prices in USD per million tokens")
    args = parser.parse_args()
    try:
        results = compare_query_modes(args.question, rates=args.rates)
    except (OpenAIError, OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Comparison error: {error}\n")
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
