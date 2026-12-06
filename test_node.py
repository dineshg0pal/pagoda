import json
import socket
import struct
import tempfile
import time
from pathlib import Path

from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME, MAX_BLOCK_BYTES
from tx import create_tx
from storage import open_chain
from miner import Mempool, mine_block
from node import Node, MAX_MSG_BYTES, HEADER_LEN

NOW = GENESIS_TIME + 1_000_000
tmp = Path(tempfile.mkdtemp())
PORT = [9100]


def addr_of(priv):
    return public_to_address(private_to_public(priv))


def wait_until(fn, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if fn():
            return True
        time.sleep(0.02)
    return False


def new_node(name, peers=()):
    PORT[0] += 1
    port = PORT[0]
    storage, chain = open_chain(tmp / (name + ".db"))
    node = Node(chain, storage, Mempool(), host="127.0.0.1", port=port, peers=peers)
    node.start()
    return node, port


def mine_local(node, txs=(), who=None):
    """Mine directly onto a node's own chain (standing in for its own miner loop)."""
    b = mine_block(node.chain, list(txs), who, node.chain.blocks[-1]["time"] + 300)
    node.submit_block(b)
    return b


alice, bob = generate_private_key(), generate_private_key()
alice_addr, bob_addr = addr_of(alice), addr_of(bob)

# ---------- peer list ----------
a, port_a = new_node("a")
b, port_b = new_node("b", peers=[("127.0.0.1", port_a)])
a.add_peer("127.0.0.1", port_b)
c, port_c = new_node("c", peers=[("127.0.0.1", port_a), ("127.0.0.1", port_b)])
a.add_peer("127.0.0.1", port_c)
b.add_peer("127.0.0.1", port_c)

assert ("127.0.0.1", port_b) in a.peers and ("127.0.0.1", port_c) in a.peers
try:
    a.add_peer("not a port", "x")
    raise SystemExit("FAIL: bad peer accepted")
except ValueError:
    pass
try:
    a.add_peer("127.0.0.1", 70000)
    raise SystemExit("FAIL: bad port accepted")
except ValueError:
    pass

# ---------- sharing a new transaction ----------
mine_local(a, [], alice_addr)                      # a mines a reward for alice, locally
time.sleep(0.2)                                     # let it finish broadcasting (nothing to send yet)

tx1 = create_tx(alice, bob_addr, COIN // 10, MIN_FEE, 1)
a.submit_tx(tx1)
assert wait_until(lambda: len(b.mempool) == 1 and len(c.mempool) == 1)
assert list(b.mempool.txs.values())[0]["receiver"] == bob_addr

# duplicate submission is dropped quietly, not relayed again
a.submit_tx(tx1)
time.sleep(0.2)
assert len(b.mempool) == 1 and len(c.mempool) == 1

# ---------- sharing a new block ----------
blk = mine_local(a, [tx1], alice_addr)
assert wait_until(lambda: b.chain.height == 2 and c.chain.height == 2)
assert b.chain.tip_hash() == a.chain.tip_hash() == c.chain.tip_hash()
assert b.chain.balances[bob_addr] == COIN // 10
assert wait_until(lambda: len(b.mempool) == 0 and len(c.mempool) == 0)   # mempool pruned after the block

# ---------- a bad transaction from "outside" is rejected and never spreads ----------
bad_tx = dict(tx1, amount=tx1["amount"] + 1)        # breaks the signature
a.submit_tx(bad_tx)
time.sleep(0.3)
assert len(b.mempool) == 0 and len(c.mempool) == 0

# ---------- a bad block is rejected and never spreads ----------
bad_block = mine_block(a.chain, [], alice_addr, a.chain.blocks[-1]["time"] + 300)
bad_block["transactions"][0]["amount"] += 1
a.submit_block(bad_block)                           # should be refused locally too
time.sleep(0.3)
assert a.chain.height == 2 and b.chain.height == 2 and c.chain.height == 2

# ---------- a new node downloads the whole chain ----------
for _ in range(3):
    mine_local(a, [], alice_addr)
assert wait_until(lambda: b.chain.height == 5 and c.chain.height == 5)

d, port_d = new_node("d", peers=[("127.0.0.1", port_a)])
assert wait_until(lambda: d.chain.height == 5)
assert d.chain.tip_hash() == a.chain.tip_hash()
assert d.chain.balances == a.chain.balances

# a node that is already caught up gains nothing from a sync
e, port_e = new_node("e", peers=[("127.0.0.1", port_a)])
assert wait_until(lambda: e.chain.height == 5)
e.sync_with(("127.0.0.1", port_a))
time.sleep(0.2)
assert e.chain.height == 5

# ---------- raw-socket attacks: untrusted data must never break a node ----------
def raw_send(port, payload_bytes, declared_len=None):
    s = socket.create_connection(("127.0.0.1", port), timeout=3)
    try:
        n = len(payload_bytes) if declared_len is None else declared_len
        s.sendall(struct.pack(">I", n) + payload_bytes)
        s.settimeout(1)
        try:
            return s.recv(4096)
        except (socket.timeout, ConnectionResetError, OSError):
            return b""          # the node is allowed to just drop a bad connection
    finally:
        s.close()


raw_send(port_a, b"this is not json at all")                          # garbage payload
raw_send(port_a, b"{}")                                                # valid json, no "type"
raw_send(port_a, b'{"type": 5}')                                       # type is not a string
raw_send(port_a, b'{"type": "tx", "tx": "not a dict"}')                # tx is the wrong shape
raw_send(port_a, b'{"type": "tx", "tx": {"amount": 1.5}}')             # float inside, can't be hashed
raw_send(port_a, b'{"type": "unknown_command"}')                       # unknown message type
raw_send(port_a, b"short", declared_len=MAX_MSG_BYTES + 1)             # declared size over the limit
raw_send(port_a, b"\xff\xfe\xfa")                                      # invalid UTF-8

# node must still be alive and answer a normal request after all of that
reply = raw_send(port_a, json.dumps({"type": "get_height"}).encode())
length = struct.unpack(">I", reply[:HEADER_LEN])[0]
obj = json.loads(reply[HEADER_LEN:HEADER_LEN + length])
assert obj == {"type": "height", "height": 5}

# an oversized get_blocks response is never possible: MAX_MSG_BYTES >= MAX_BLOCK_BYTES, checked at send time
assert MAX_MSG_BYTES >= MAX_BLOCK_BYTES

# ---------- forged "get_blocks" with a bad 'since' does not crash the node ----------
raw_send(port_a, json.dumps({"type": "get_blocks", "since": -1}).encode())
raw_send(port_a, json.dumps({"type": "get_blocks", "since": "nope"}).encode())
reply = raw_send(port_a, json.dumps({"type": "get_height"}).encode())
assert reply.startswith(struct.pack(">I", len(reply) - HEADER_LEN))   # node is still responsive

for node in (a, b, c, d, e):
    node.stop()

print("phase 8: all tests passed")
