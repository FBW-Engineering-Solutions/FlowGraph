"""Normalize saved parameter values without executing a workflow node."""

import ast
import math
from typing import Any


def parse_float_list(value: Any) -> list[float]:
    """Read a finite list of real numbers from a list or its editor text."""
    if isinstance(value, str):
        text = value.strip()
        # The editor accepts both bracketed lists and comma-separated numbers.
        if not text.startswith("[") and text:
            text = f"[{text}]"
        try:
            value = ast.literal_eval(text)
        except (SyntaxError, ValueError):
            raise TypeError("Unable to parse the configured float list") from None
    if not isinstance(value, list) or any(type(item) not in (int, float) for item in value):
        raise TypeError("The configured float list must contain only numbers")
    try:
        normalized = [float(item) for item in value]
    except OverflowError:
        raise ValueError("The configured float list must contain only finite numbers") from None
    if not all(math.isfinite(item) for item in normalized):
        raise ValueError("The configured float list must contain only finite numbers")
    return normalized
