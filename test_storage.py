import json
import os
import sqlite3
import stat
import tempfile
from pathlib import Path

from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME
from tx import create_tx
from chain import Chain
from miner import mine_block
from storage import Storage, StorageError, load_chain, open_chain, add_and_save
from keystore import create_keystore, load_private_key, read_public_info, KeystoreError

NOW = GENESIS_TIME + 1_000_000
tmp = Path(tempfile.mkdtemp())


def addr_of(priv):
    return public_to_address(private_to_public(priv))


def rejected(fn, kind=ValueError):
    try:
        fn()
    except kind:
        return
    raise SystemExit("FAIL: this should have been rejected")


def mine(chain, txs=(), who=None):
    return mine_block(chain, list(txs), who, chain.blocks[-1]["time"] + 300)


alice, bob = generate_private_key(), generate_private_key()
alice_addr, bob_addr = addr_of(alice), addr_of(bob)

# ================= blocks database =================
path = tmp / "pagoda.db"
storage, chain = open_chain(path)
assert chain.height == 0 and storage.height() == 0

for _ in range(3):
    add_and_save(chain, storage, mine(chain, [], alice_addr), NOW)
add_and_save(chain, storage, mine(chain, [create_tx(alice, bob_addr, COIN // 2, MIN_FEE, 1)], alice_addr), NOW)
add_and_save(chain, storage, mine(chain, [create_tx(alice, bob_addr, COIN // 4, MIN_FEE, 2)], bob_addr), NOW)
assert storage.height() == 5
tip, balances = chain.tip_hash(), dict(chain.balances)
storage.close()

# restart: same chain comes back, fully revalidated
storage, chain = open_chain(path)
assert chain.height == 5 and chain.tip_hash() == tip and chain.balances == balances
assert sum(chain.balances.values()) == chain.issued

# an invalid block is never saved
bad = mine(chain, [], alice_addr)
bad["transactions"][0]["amount"] += 1
rejected(lambda: add_and_save(chain, storage, bad, NOW))
assert storage.height() == 5 and chain.height == 5

# blocks must be saved in order
rejected(lambda: storage.save_block(dict(mine(chain, [], alice_addr), index=9)), StorageError)
rejected(lambda: storage.save_block(chain.blocks[3]), StorageError)           # already stored

# truncate (used for reorgs later)
storage.truncate(3)
assert storage.height() == 3
add_and_save_chain = load_chain(storage)
assert add_and_save_chain.height == 3
storage.close()


# ---- tampering with the file is caught at startup ----
def fresh_db(name):
    p = tmp / name
    s, c = open_chain(p)
    for _ in range(2):
        add_and_save(c, s, mine(c, [], alice_addr), NOW)
    add_and_save(c, s, mine(c, [create_tx(alice, bob_addr, COIN // 2, MIN_FEE, 1)], alice_addr), NOW)
    s.close()
    return p


def tamper(name, sql, args=()):
    p = fresh_db(name)
    db = sqlite3.connect(str(p))
    with db:
        db.execute(sql, args)
    db.close()
    rejected(lambda: open_chain(p), StorageError)


def edit_block(name, change):
    p = fresh_db(name)
    db = sqlite3.connect(str(p))
    data = json.loads(db.execute("SELECT data FROM blocks WHERE idx=3").fetchone()[0])
    change(data)
    with db:
        db.execute("UPDATE blocks SET data=? WHERE idx=3", (json.dumps(data),))
    db.close()
    return p


tamper("t1.db", "DELETE FROM blocks WHERE idx=2")                                 # missing block
tamper("t2.db", "UPDATE blocks SET data='not json' WHERE idx=2")                  # garbage
tamper("t3.db", "UPDATE blocks SET hash=? WHERE idx=2", ("0" * 64,))              # hash mismatch
tamper("t4.db", "UPDATE meta SET value='other-chain' WHERE key='chain'")          # different chain
tamper("t5.db", "UPDATE meta SET value='f' * 1 WHERE key='genesis'")              # different genesis

p = edit_block("t6.db", lambda d: d["transactions"][1].update(amount=1))           # edit a payment
rejected(lambda: open_chain(p), StorageError)

# attacker edits the block AND fixes the stored hash: the chain rules still catch it
p = fresh_db("t7.db")
db = sqlite3.connect(str(p))
from block import block_hash
data = json.loads(db.execute("SELECT data FROM blocks WHERE idx=3").fetchone()[0])
data["transactions"][0]["amount"] += 10 ** 12
with db:
    db.execute("UPDATE blocks SET data=?, hash=? WHERE idx=3", (json.dumps(data), block_hash(data)))
db.close()
rejected(lambda: open_chain(p), StorageError)

# a file that is not a database at all
junk = tmp / "junk.db"
junk.write_bytes(b"this is not sqlite" * 100)
rejected(lambda: Storage(junk), StorageError)

# a clean database still opens after all that
s, c = open_chain(fresh_db("t8.db"))
assert c.height == 3
s.close()

# ================= key file =================
FAST = dict(n=2 ** 10)          # fast scrypt, for the tests only
kpath = tmp / "keys" / "wallet.json"
addr = create_keystore(kpath, "correct horse battery", **FAST)
info = read_public_info(kpath)
assert info["address"] == addr and len(addr) == 48

assert stat.S_IMODE(os.stat(kpath).st_mode) == 0o600                  # owner only
assert stat.S_IMODE(os.stat(kpath.parent).st_mode) == 0o700

priv = load_private_key(kpath, "correct horse battery")
assert public_to_address(private_to_public(priv)) == addr
assert priv not in kpath.read_text()                                   # never stored in plain text

rejected(lambda: load_private_key(kpath, "wrong password!!"), KeystoreError)
rejected(lambda: load_private_key(kpath, ""), KeystoreError)
rejected(lambda: create_keystore(kpath, "another good password", **FAST), KeystoreError)   # no overwrite
rejected(lambda: create_keystore(tmp / "short.json", "short", **FAST), KeystoreError)     # weak password
assert load_private_key(kpath, "correct horse battery") == priv         # file untouched by the failures

# importing an existing key, and two files never look alike
key2 = generate_private_key()
create_keystore(tmp / "k2.json", "password number two", priv_hex=key2, **FAST)
assert load_private_key(tmp / "k2.json", "password number two") == key2
create_keystore(tmp / "k3.json", "password number two", priv_hex=key2, **FAST)
d2, d3 = json.loads((tmp / "k2.json").read_text()), json.loads((tmp / "k3.json").read_text())
assert d2["salt"] != d3["salt"] and d2["ciphertext"] != d3["ciphertext"]

# any edit to the key file is detected
good = json.loads(kpath.read_text())


def broken(**changes):
    p = tmp / "broken.json"
    p.write_text(json.dumps(dict(good, **changes)))
    rejected(lambda: load_private_key(p, "correct horse battery"), KeystoreError)


broken(ciphertext="0" * 64)
broken(salt="1" * 32)
broken(public_key=private_to_public(generate_private_key()))
broken(mac="0" * 64)
broken(n=2 ** 11)                       # changing settings breaks the MAC
broken(n=2 ** 30)                       # memory bomb is refused before any work
broken(p=100)
broken(version=2)
broken(address="0" * 48)
(tmp / "broken.json").write_text("{ not json")
rejected(lambda: load_private_key(tmp / "broken.json", "x"), KeystoreError)
(tmp / "broken.json").write_text("x" * 10000)
rejected(lambda: load_private_key(tmp / "broken.json", "x"), KeystoreError)
rejected(lambda: load_private_key(tmp / "missing.json", "x"), KeystoreError)
assert not list(kpath.parent.glob("*.tmp*"))                           # no leftover temp files

print("phase 7: all tests passed")
