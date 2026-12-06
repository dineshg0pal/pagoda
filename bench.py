import time
from crypto import hash_obj
h = {"index": 1, "time": 1, "tx_root": "0" * 64, "prev_hash": "0" * 64, "difficulty": 1, "nonce": 0}
t = time.time()
for i in range(100000):
    h["nonce"] = i
    hash_obj(h)
print(int(100000 / (time.time() - t)), "hashes/sec")
