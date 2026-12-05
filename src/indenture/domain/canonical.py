"""Deterministic pure-Python canonical JSON serialization and SHA-256 digests."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence

DEFAULT_ENGINE_VERSION = "0.1.0"

_SAFE_ASCII_JSON_RE = re.compile(r"^[\x20\x21\x23-\x5b\x5d-\x7e]*\Z")

_ESCAPES: dict[str, str] = {
    '"': '\\"',
    "\\": "\\\\",
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


def _encode_json_string(value: str) -> str:
    """Encode a string identically to ``json.dumps(value, ensure_ascii=True)``."""
    if _SAFE_ASCII_JSON_RE.match(value) is not None:
        return f'"{value}"'
    out: list[str] = ['"']
    for ch in value:
        escaped = _ESCAPES.get(ch)
        if escaped is not None:
            out.append(escaped)
            continue
        code = ord(ch)
        if code < 0x20:
            out.append(f"\\u{code:04x}")
        elif code <= 0x7E:
            out.append(ch)
        elif code <= 0xFFFF:
            out.append(f"\\u{code:04x}")
        else:
            adjusted = code - 0x10000
            high = 0xD800 + (adjusted >> 10)
            low = 0xDC00 + (adjusted & 0x3FF)
            out.append(f"\\u{high:04x}\\u{low:04x}")
    out.append('"')
    return "".join(out)


_MAX_CANONICAL_JSON_DEPTH = 64


def canonical_json_encode(value: object, *, _depth: int = 0) -> str:
    """Serialize JSON-compatible values deterministically without stdlib ``json`` I/O."""
    if _depth > _MAX_CANONICAL_JSON_DEPTH:
        raise ValueError(f"Canonical JSON nesting exceeds {_MAX_CANONICAL_JSON_DEPTH} depth limit.")
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return _encode_json_string(value)
    if isinstance(value, Mapping):
        items: list[str] = []
        sorted_keys = sorted(value.keys(), key=str)
        for key in sorted_keys:
            if not isinstance(key, str):
                raise TypeError(
                    f"Canonical JSON object keys must be str, got {type(key).__name__}."
                )
            encoded_val = canonical_json_encode(value[key], _depth=_depth + 1)
            items.append(f"{_encode_json_string(key)}:{encoded_val}")
        return "{" + ",".join(items) + "}"
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return (
            "[" + ",".join(canonical_json_encode(item, _depth=_depth + 1) for item in value) + "]"
        )
    raise TypeError(f"Unsupported type in canonical JSON encoding: {type(value).__name__}.")


def sha256_canonical_json(value: object) -> str:
    """Return ``sha256:<hex>`` digest over the canonical JSON encoding of ``value``."""
    encoded = canonical_json_encode(value).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"
