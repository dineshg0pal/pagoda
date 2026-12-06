import hashlib
import json
import hmac
import secrets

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


# ======================= secp256k1 curve: y^2 = x^3 + 7 (mod P) =======================

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFF_FFFFFFFF_FFFFFFFF_FFFFFFFE_BAAEDCE6_AF48A03B_BFD25E8C_D0364141  # group order
GX = 0x79BE667E_F9DCBBAC_55A06295_CE870B07_029BFCDB_2DCE28D9_59F2815B_16F81798
GY = 0x483ADA77_26A3C465_5DA4FBFC_0E1108A8_FD17B448_A6855419_9C47D08F_FB10D4B8
G = (GX, GY)  # base point. None means the "point at infinity" (the zero of the curve)


def point_add(p1, p2):
    """Add two curve points. Uses the modular inverse for the slope."""
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % P == 0:
        return None  # P + (-P) = infinity
    if p1 == p2:
        m = (3 * x1 * x1) * pow(2 * y1, -1, P) % P          # tangent slope (doubling)
    else:
        m = (y2 - y1) * pow((x2 - x1) % P, -1, P) % P       # slope through both points
    x3 = (m * m - x1 - x2) % P
    y3 = (m * (x1 - x3) - y1) % P
    return (x3, y3)


def scalar_mult(k, point):
    """k * point using double-and-add. This is how a public key is made."""
    if k < 0:
        raise ValueError("k must not be negative")
    result = None
    addend = point
    while k:
        if k & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        k >>= 1
    return result


# ======================= encoding helpers =======================

def _is_hex(s, length):
    """Strict lowercase hex of an exact length (so one value has only one text form)."""
    return isinstance(s, str) and len(s) == length and all(c in "0123456789abcdef" for c in s)


def _compress(pt):
    x, y = pt
    return (b"\x02" if y % 2 == 0 else b"\x03") + x.to_bytes(32, "big")


def _decompress(b):
    if len(b) != 33 or b[0] not in (2, 3):
        raise ValueError("bad public key format")
    x = int.from_bytes(b[1:], "big")
    if x >= P:
        raise ValueError("bad public key")
    y2 = (pow(x, 3, P) + 7) % P
    y = pow(y2, (P + 1) // 4, P)
    if y * y % P != y2:
        raise ValueError("point is not on the curve")
    if y % 2 != b[0] - 2:
        y = P - y
    return (x, y)


# ======================= keys and addresses =======================

def generate_private_key():
    """Random private key as 64 hex characters. Keep this secret."""
    return f"{secrets.randbelow(N - 1) + 1:064x}"


def private_to_public(priv_hex):
    """Compressed public key as 66 hex characters."""
    d = int(priv_hex, 16)
    if not 1 <= d < N:
        raise ValueError("private key out of range")
    return _compress(scalar_mult(d, G)).hex()


def public_to_address(pub_hex):
    """Address = first 40 hex of SHA-256(public key) + 8 hex checksum (48 characters)."""
    if not _is_hex(pub_hex, 66):
        raise ValueError("bad public key")
    _decompress(bytes.fromhex(pub_hex))  # must be a real point on the curve
    body = sha256_hex(bytes.fromhex(pub_hex))[:40]
    checksum = sha256_hex(body.encode())[:8]
    return body + checksum


def is_valid_address(addr):
    if not _is_hex(addr, 48):
        return False
    return sha256_hex(addr[:40].encode())[:8] == addr[40:]


# ======================= signing =======================

def _hash_to_int(message):
    return int.from_bytes(hashlib.sha256(message).digest(), "big")


def _deterministic_k(d, z):
    """RFC 6979: the nonce comes from the key and message, never random.
    A repeated or weak nonce leaks the private key, so this is not optional."""
    x = d.to_bytes(32, "big")
    h1 = (z % N).to_bytes(32, "big")
    v = b"\x01" * 32
    k = b"\x00" * 32
    k = hmac.new(k, v + b"\x00" + x + h1, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    k = hmac.new(k, v + b"\x01" + x + h1, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha256).digest()
        candidate = int.from_bytes(v, "big")
        if 1 <= candidate < N:
            return candidate
        k = hmac.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k, v, hashlib.sha256).digest()


def sign(priv_hex, message):
    """Sign bytes. Returns 128 hex characters (r then s)."""
    d = int(priv_hex, 16)
    if not 1 <= d < N:
        raise ValueError("private key out of range")
    z = _hash_to_int(message)
    k = _deterministic_k(d, z)
    r = scalar_mult(k, G)[0] % N
    s = pow(k, -1, N) * (z + r * d) % N
    if r == 0 or s == 0:
        raise ValueError("bad nonce")
    if s > N // 2:
        s = N - s  # "low-s" rule: only one valid form per signature
    return f"{r:064x}{s:064x}"


def verify(pub_hex, message, sig_hex):
    """True only if sig_hex was made by the owner of pub_hex for exactly this message."""
    try:
        if not _is_hex(sig_hex, 128) or not _is_hex(pub_hex, 66):
            return False
        r = int(sig_hex[:64], 16)
        s = int(sig_hex[64:], 16)
        if not (1 <= r < N and 1 <= s <= N // 2):
            return False
        q = _decompress(bytes.fromhex(pub_hex))
        z = _hash_to_int(message)
        w = pow(s, -1, N)
        pt = point_add(scalar_mult(z * w % N, G), scalar_mult(r * w % N, q))
        return pt is not None and pt[0] % N == r
    except (ValueError, TypeError):
        return False
