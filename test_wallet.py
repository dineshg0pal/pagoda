import tempfile
import time
from pathlib import Path

import wallet
from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME
from storage import open_chain, add_and_save
from miner import Mempool, mine_block
from node import Node

tmp = Path(tempfile.mkdtemp())
NOW = GENESIS_TIME + 1_000_000


def addr_of(priv):
    return public_to_address(private_to_public(priv))


def rejected(fn, kind=SystemExit):
    try:
        fn()
    except kind:
        return
    raise SystemExit("FAIL: this should have exited/raised")


def wait_until(fn, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if fn():
            return True
        time.sleep(0.02)
    return False


# ======================= unit conversion =======================
assert wallet.to_base_units("1") == COIN
assert wallet.to_base_units("1.5") == COIN + COIN // 2
assert wallet.to_base_units("0.00000001") == 1
assert wallet.to_base_units("16000") == 16000 * COIN
rejected(lambda: wallet.to_base_units("0.000000001"), ValueError)   # too many decimals
rejected(lambda: wallet.to_base_units("0"), ValueError)             # not positive
rejected(lambda: wallet.to_base_units("-1"), ValueError)
rejected(lambda: wallet.to_base_units("abc"), ValueError)
rejected(lambda: wallet.to_base_units("1e400"), ValueError)

assert wallet.fmt_amount(COIN) == "1"
assert wallet.fmt_amount(COIN + COIN // 2) == "1.5"
assert wallet.fmt_amount(1) == "0.00000001"
assert wallet.fmt_amount(0) == "0"
assert wallet.fmt_amount(2 * COIN) == "2"


# ======================= CLI: create / address / balance / history =======================
class NS:
    def __init__(self, **kw):
        self.__dict__.update(kw)


passwords = iter(["a good password", "a good password"])   # choose + repeat
old_getpass = wallet.getpass.getpass
wallet.getpass.getpass = lambda prompt="": next(passwords)

wpath = tmp / "alice.json"
args = NS(wallet=str(wpath), overwrite=False)
wallet.cmd_create(args)
assert wpath.exists()

info_addr = None
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_address(NS(wallet=str(wpath)))
alice_addr = buf.getvalue().strip()
assert len(alice_addr) == 48

# creating again without --overwrite refuses, and leaves the old wallet usable
rejected(lambda: wallet.cmd_create(NS(wallet=str(wpath), overwrite=False)))

# wrong repeat password is refused before anything is written
mismatched = iter(["one password", "a different one"])
wallet.getpass.getpass = lambda prompt="": next(mismatched)
rejected(lambda: wallet.cmd_create(NS(wallet=str(tmp / "mismatch.json"), overwrite=False)))
assert not (tmp / "mismatch.json").exists()

wallet.getpass.getpass = old_getpass

# ---- balance / history against a real chain db, before any node is involved ----
db_path = tmp / "chain.db"
storage, chain = open_chain(db_path)
add_and_save(chain, storage, mine_block(chain, [], alice_addr, chain.blocks[-1]["time"] + 300), NOW)  # height1
storage.close()

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_balance(NS(wallet=str(wpath), db=str(db_path)))
out = buf.getvalue()
assert "2" in out and alice_addr in out            # 2 PAGODA starting reward

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_history(NS(wallet=str(wpath), db=str(db_path)))
assert "mined" in buf.getvalue()

# a wallet with zero transactions says so instead of printing an empty table
bpath = tmp / "bob.json"
pw_iter = iter(["bob password here", "bob password here"])
wallet.getpass.getpass = lambda prompt="": next(pw_iter)
wallet.cmd_create(NS(wallet=str(bpath), overwrite=False))
wallet.getpass.getpass = old_getpass

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_history(NS(wallet=str(bpath), db=str(db_path)))
assert "No transactions yet" in buf.getvalue()


# ======================= CLI: send, against a real running node =======================
PORT = 9500
node_storage, node_chain = open_chain(db_path)
node = Node(node_chain, node_storage, Mempool(), host="127.0.0.1", port=PORT)
node.start(sync=False)

bob_addr_buf = io.StringIO()
with contextlib.redirect_stdout(bob_addr_buf):
    wallet.cmd_address(NS(wallet=str(bpath)))
bob_addr = bob_addr_buf.getvalue().strip()

pw_iter = iter(["a good password"])
wallet.getpass.getpass = lambda prompt="": next(pw_iter)
send_args = NS(wallet=str(wpath), db=str(db_path), to=bob_addr, amount="0.5", fee=None,
              node="127.0.0.1:%d" % PORT)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_send(send_args)
wallet.getpass.getpass = old_getpass
assert "Sent 0.5 PAGODA" in buf.getvalue()
assert wait_until(lambda: len(node.mempool) == 1)
sent_tx = list(node.mempool.txs.values())[0]
assert sent_tx["amount"] == COIN // 2
assert sent_tx["fee"] == MIN_FEE                      # defaulted to the network minimum
assert sent_tx["receiver"] == bob_addr

# wrong password refuses to unlock and send nothing
wrong_iter = iter(["totally wrong"])
wallet.getpass.getpass = lambda prompt="": next(wrong_iter)
rejected(lambda: wallet.cmd_send(NS(wallet=str(wpath), db=str(db_path), to=bob_addr,
                                    amount="0.1", fee=None, node="127.0.0.1:%d" % PORT)))
wallet.getpass.getpass = old_getpass
assert len(node.mempool) == 1                         # nothing new arrived

# sending more than the balance is refused before ever asking for the password
rejected(lambda: wallet.cmd_send(NS(wallet=str(wpath), db=str(db_path), to=bob_addr,
                                    amount="999999", fee=None, node="127.0.0.1:%d" % PORT)))

# a fee below the minimum is refused
rejected(lambda: wallet.cmd_send(NS(wallet=str(wpath), db=str(db_path), to=bob_addr,
                                    amount="0.1", fee="0.000000001", node="127.0.0.1:%d" % PORT)))

# a garbage address is refused before touching the network
rejected(lambda: wallet.cmd_send(NS(wallet=str(wpath), db=str(db_path), to="not-an-address",
                                    amount="0.1", fee=None, node="127.0.0.1:%d" % PORT)))

# if the node is unreachable, send fails loudly and does not pretend to succeed
pw_iter2 = iter(["a good password"])
wallet.getpass.getpass = lambda prompt="": next(pw_iter2)
rejected(lambda: wallet.cmd_send(NS(wallet=str(wpath), db=str(db_path), to=bob_addr,
                                    amount="0.1", fee=None, node="127.0.0.1:9")))
wallet.getpass.getpass = old_getpass

# mine the pending transaction in, then balance/history reflect it
blk = mine_block(node.chain, list(node.mempool.txs.values()), alice_addr, node.chain.blocks[-1]["time"] + 300)
node.submit_block(blk)

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_balance(NS(wallet=str(bpath), db=str(db_path)))
assert "0.5" in buf.getvalue()

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    wallet.cmd_history(NS(wallet=str(wpath), db=str(db_path)))
assert "sent" in buf.getvalue()

node.stop()

print("phase 10 (wallet): all tests passed")
