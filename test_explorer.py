import json
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path

from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME
from tx import create_tx
from storage import open_chain, add_and_save
from miner import mine_block
import explorer

tmp = Path(tempfile.mkdtemp())
NOW = GENESIS_TIME + 1_000_000


def addr_of(priv):
    return public_to_address(private_to_public(priv))


alice, bob = generate_private_key(), generate_private_key()
alice_addr, bob_addr = addr_of(alice), addr_of(bob)

db_path = tmp / "chain.db"
storage, chain = open_chain(db_path)
add_and_save(chain, storage, mine_block(chain, [], alice_addr, chain.blocks[-1]["time"] + 300), NOW)
tx1 = create_tx(alice, bob_addr, COIN // 4, MIN_FEE, 1)
add_and_save(chain, storage, mine_block(chain, [tx1], alice_addr, chain.blocks[-1]["time"] + 300), NOW)
storage.close()

server = explorer.make_server(str(db_path), port=8099)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()


def get(path):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8099" + path, timeout=5) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


status, body = get("/")
assert status == 200
assert "Height: 2" in body
assert "/block/1" in body and "/block/2" in body

status, body = get("/block/2")
assert status == 200
assert "Block 2" in body
assert bob_addr in body and alice_addr in body
assert "0.25" in body                                 # the payment amount

status, body = get("/block/999")
assert status == 404

status, body = get("/address/" + bob_addr)
assert status == 200
assert "0.25" in body                                 # bob's balance
assert "received" in body

status, body = get("/address/" + alice_addr)
assert status == 200
assert "mined" in body and "sent" in body

status, body = get("/not-a-real-route")
assert status == 404

status, body = get("/block/abc")                      # not a number: falls through to 404, not a crash
assert status == 404

server.shutdown()
print("phase 10 (explorer): all tests passed")
