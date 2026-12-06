from crypto import *

# 1. Known SHA-256 test vector (empty input)
assert sha256_hex(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
assert sha256_hex(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

# 2. Key order must not matter
a = {"amount": 5, "to": "bob", "fee": 1}
b = {"fee": 1, "to": "bob", "amount": 5}
assert hash_obj(a) == hash_obj(b)

# 3. Nested data also stable
assert hash_obj({"x": {"b": 1, "a": 2}}) == hash_obj({"x": {"a": 2, "b": 1}})

# 4. Any change gives a different hash
assert hash_obj(a) != hash_obj({"amount": 6, "to": "bob", "fee": 1})

# 5. Output is exactly 64 hex characters
assert len(hash_obj(a)) == 64

# 6. Floats rejected
try:
    hash_obj({"amount": 1.5})
    raise SystemExit("FAIL: float was accepted")
except ValueError:
    pass

# 7. Exact bytes are fixed (so every node agrees)
assert canonical_json({"b": 1, "a": [1, 2]}) == b'{"a":[1,2],"b":1}'


# ---------- phase 3 ----------
# Known secp256k1 values (from the public standard)
G_HEX = "0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"
TWO_G_HEX = "02c6047f9441ed7d6d3045406e95c07cd85c778e4b8cef3ca7abac09b95c709ee5"
assert private_to_public(f"{1:064x}") == G_HEX
assert private_to_public(f"{2:064x}") == TWO_G_HEX
assert scalar_mult(N, G) is None          # N * G wraps to zero

priv = generate_private_key()
pub = private_to_public(priv)
msg = b"send 5 to bob"
sig = sign(priv, msg)

assert len(priv) == 64 and len(pub) == 66 and len(sig) == 128
assert generate_private_key() != generate_private_key()
assert sign(priv, msg) == sig             # deterministic: same input, same signature

assert verify(pub, msg, sig) is True
assert verify(pub, b"send 6 to bob", sig) is False                 # changed message fails
other_pub = private_to_public(generate_private_key())
assert verify(other_pub, msg, sig) is False                        # wrong key fails
bad_sig = sig[:-1] + ("0" if sig[-1] != "0" else "1")
assert verify(pub, msg, bad_sig) is False                          # changed signature fails
assert verify(pub, msg, "zz" * 64) is False                        # garbage fails safely
high_s = sig[:64] + f"{N - int(sig[64:], 16):064x}"
assert verify(pub, msg, high_s) is False                           # non-canonical s rejected

addr = public_to_address(pub)
assert len(addr) == 48 and is_valid_address(addr)
assert not is_valid_address(addr[:-1] + ("0" if addr[-1] != "0" else "1"))  # typo caught
assert not is_valid_address("abc")

print("phase 3: all tests passed")
