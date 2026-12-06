from crypto import sha256_hex, canonical_json, hash_obj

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

print("phase 2: all tests passed")
