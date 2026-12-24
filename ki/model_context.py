"""Admission and output budgets for Creator requests."""

from . import diagnostics

OUTPUT_RESERVE = 8192


def window(status):
    limits = [status.get(key) for key in ("active_context", "native_context")]
    limits = [value for value in limits if type(value) is int and value > 0]
    # A native limit alone cannot establish what the active server allocated.
    return min(limits) if limits and status.get("active_context") else None


def budget(status, prompt_tokens, requested=OUTPUT_RESERVE):
    limit = window(status)
    if not limit:
        raise diagnostics.RunFailure("context-unavailable")
    reserved = min(requested, max(1, limit // 4))
    record = {"model": status.get("model"), "context_limit": limit,
              "prompt_tokens": prompt_tokens, "output_reserved": reserved}
    if prompt_tokens + reserved > limit:
        error = diagnostics.RunFailure("context-limit")
        error.budget = record
        raise error
    return record
