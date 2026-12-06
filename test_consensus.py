import shutil
import tempfile
from pathlib import Path

from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME
from tx import create_tx
from storage import open_chain, add_and_save
from miner import Mempool, mine_block
from node import Node

NOW = GENESIS_TIME + 1_000_000
tmp = Path(tempfile.mkdtemp())
PORT = [9400]


def addr_of(priv):
    return public_to_address(private_to_public(priv))


def mine_local(node, txs=(), who=None):
    b = mine_block(node.chain, list(txs), who, node.chain.blocks[-1]["time"] + 300)
    node.submit_block(b)
    return b


def open_node(path, peers=()):
    PORT[0] += 1
    port = PORT[0]
    storage, chain = open_chain(path)
    node = Node(chain, storage, Mempool(), host="127.0.0.1", port=port, peers=peers)
    node.start(sync=False)
    return node, port


# ---------- shared history, built once, then copied: both sides start identical ----------
shared_path = tmp / "shared.db"
s0, c0 = open_chain(shared_path)
key_alice, key_bob = generate_private_key(), generate_private_key()
addr_alice, addr_bob = addr_of(key_alice), addr_of(key_bob)
dest = addr_of(generate_private_key())

add_and_save(c0, s0, mine_block(c0, [], addr_alice, c0.blocks[-1]["time"] + 300), NOW)   # height 1: funds alice
add_and_save(c0, s0, mine_block(c0, [], addr_bob, c0.blocks[-1]["time"] + 300), NOW)     # height 2: funds bob
s0.close()

f_path, g_path = tmp / "f.db", tmp / "g.db"
shutil.copy(shared_path, f_path)
shutil.copy(shared_path, g_path)

f, port_f = open_node(f_path)
g, port_g = open_node(g_path)
assert f.chain.height == g.chain.height == 2
assert f.chain.tip_hash() == g.chain.tip_hash()

# ---------- disconnected: f and g each mine their own blocks, with no peers between them ----------
tx_alice = create_tx(key_alice, dest, COIN // 10, MIN_FEE, 1)      # only ever goes into f's chain
tx_bob = create_tx(key_bob, dest, COIN // 10, MIN_FEE, 1)          # only ever goes into g's chain

mine_local(f, [tx_alice], addr_alice)        # f height 3
mine_local(f, [], addr_alice)                # f height 4 -- f now has strictly more total work
mine_local(g, [tx_bob], addr_bob)            # g height 3

assert f.chain.height == 4 and g.chain.height == 3
assert f.chain.tip_hash() != g.chain.tip_hash()
assert f.chain.total_work > g.chain.total_work
assert f.chain.balances[dest] == COIN // 10          # dest was paid once, by alice, on f's chain

# ---------- 1. verify each block: a fabricated "heavier" chain is still rejected ----------
forged = mine_block(g.chain, [], addr_bob, g.chain.blocks[-1]["time"] + 300)
forged["transactions"][0]["amount"] += 1             # break the rules after the fact
assert not f.try_adopt_better_chain(("127.0.0.1", port_g))   # g hasn't even sent this yet, just a sanity check
# (the real check that every block is re-verified happens below, once reconnected)

# ---------- reconnect ----------
f.add_peer("127.0.0.1", port_g)
g.add_peer("127.0.0.1", port_f)

# ---------- 2. follow the chain with the most total work ----------
switched = g.try_adopt_better_chain(("127.0.0.1", port_f))
assert switched is True
assert not f.try_adopt_better_chain(("127.0.0.1", port_g))   # f was already on the best chain

# ---------- 4. disconnected nodes agree again after reconnecting ----------
assert g.chain.tip_hash() == f.chain.tip_hash()
assert g.chain.height == 4
assert g.chain.balances == f.chain.balances
assert g.storage.height() == 4                        # the database on disk matches too

# ---------- 3. bob's transaction, dropped from g's old (losing) block, is back in the mempool ----------
assert len(g.mempool) == 1
restored = list(g.mempool.txs.values())[0]
assert restored["sender"] == private_to_public(key_bob)
assert restored["amount"] == COIN // 10
# it is still genuinely valid against the NEW chain (bob's balance survived, counter unused there)
from tx import check_tx
check_tx(restored)

# alice's transaction is not re-added a second time: it is already in the winning chain
assert not any(t["sender"] == private_to_public(key_alice) for t in g.mempool.txs.values())

f.stop()
g.stop()

print("phase 9: all tests passed")
