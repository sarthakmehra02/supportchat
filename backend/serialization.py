"""Normalize scientific values before persistence and HTTP serialization."""
from typing import Any


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    if type(value).__module__.split('.')[0] == 'numpy':
        if hasattr(value, 'tolist'):
            return json_safe(value.tolist())
        return json_safe(value.item())
    return value
