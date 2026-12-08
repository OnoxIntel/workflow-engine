from __future__ import annotations

import random
from typing import Any

from engine.handlers.registry import register


@register("llm_eval.score")
def score(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Mock LLM evaluation scoring handler.

    Deterministic by default (seeded) so demos/tests are reproducible.
    """
    prompt = str(params.get("prompt", ""))
    seed = int(params.get("seed", 42))
    rng = random.Random(seed)
    relevance = round(rng.uniform(0.7, 0.99), 3)
    faithfulness = round(rng.uniform(0.7, 0.99), 3)
    return {
        "prompt": prompt,
        "scores": {"relevance": relevance, "faithfulness": faithfulness},
        "passed": relevance >= 0.75 and faithfulness >= 0.75,
    }


@register("demo.flaky")
def flaky(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """A handler that fails the first N attempts, then succeeds.

    Useful to demonstrate retries. Controlled by `fail_times` param.
    """
    fail_times = int(params.get("fail_times", 1))
    attempt = int(context.get("attempt_number", 1))
    if attempt <= fail_times:
        raise RuntimeError(f"Intentional failure (attempt {attempt}/{fail_times + 1})")
    return {"ok": True, "attempt": attempt}
