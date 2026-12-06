import hashlib
import json


def sha256_hex(data: bytes) -> str:
    """SHA-256 of raw bytes, returned as a 64-character hex string."""
    return hashlib.sha256(data).hexdigest()


def _reject_floats(obj):
    """Money must be whole integers. Floats are never allowed in hashed data."""
    if isinstance(obj, float):
        raise ValueError("floats are not allowed, use integers")
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ValueError("dict keys must be strings")
            _reject_floats(v)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            _reject_floats(item)


def canonical_json(obj) -> bytes:
    """Same data always gives the same bytes: sorted keys, no spaces, ASCII only."""
    _reject_floats(obj)
    text = json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return text.encode("utf-8")


def hash_obj(obj) -> str:
    """Canonical JSON, then SHA-256."""
    return sha256_hex(canonical_json(obj))
