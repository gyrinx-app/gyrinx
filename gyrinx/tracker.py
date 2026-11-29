import json
import logging
import re
from typing import Any
from uuid import UUID

logger = logging.getLogger("gyrinx.tracker")
_SENSITIVE_KEY = re.compile(
    r"password|passwd|passphrase|secret|token|authorization|cookie|api[_-]?key|credential|signature|raw[_-]?body|body[_-]?preview|payload[_-]?preview|data[_-]?preview",
    re.IGNORECASE,
)
_MAX_STRING = 512
_MAX_ITEMS = 30
_MAX_DEPTH = 4


def _bounded(value: Any, *, key: str = "", depth: int = 0) -> Any:
    """Redact credential-like labels and bound attacker-controlled structures."""
    if _SENSITIVE_KEY.search(key):
        return "[redacted]"
    if depth >= _MAX_DEPTH:
        return "[truncated]"
    if isinstance(value, str):
        return value[:_MAX_STRING]
    if isinstance(value, dict):
        return {
            str(item_key)[:128]: _bounded(item, key=str(item_key), depth=depth + 1)
            for item_key, item in list(value.items())[:_MAX_ITEMS]
        }
    if isinstance(value, (list, tuple)):
        return [_bounded(item, depth=depth + 1) for item in value[:_MAX_ITEMS]]
    return value


def track(event: str, n: int = 1, value: float | None = None, **labels: Any) -> None:
    """Emit a JSON log event with an optional count, value and labels.

    Keep JSON-serialisable labels. Convert object IDs and UUID labels to
    strings; omit other unsupported values and log their types at debug level.
    """
    payload = {
        "event": event,
        "n": n,
    }
    if value is not None:
        payload["value"] = value

    if labels:
        filtered_labels = {}
        for key, val in labels.items():
            val = _bounded(val, key=key)
            try:
                json.dumps(val)
                filtered_labels[key] = val
            except TypeError, ValueError:
                if hasattr(val, "id"):
                    filtered_labels[key] = str(val.id)
                elif isinstance(val, UUID):
                    filtered_labels[key] = str(val)
                else:
                    logger.debug(
                        f"Dropping non-serializable label '{key}' with type {type(val).__name__} for event '{event}'"
                    )
        payload["labels"] = filtered_labels

    # The configured logging handler determines the destination and outer format.
    logger.info(json.dumps(payload))
