import copy

from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME, MAX_TX_PER_BLOCK
from tx import create_tx
from block import block_hash, meets_target
from chain import Chain, make_genesis

NOW = GENESIS_TIME + 1_000_000

alice, bob = generate_private_key(), generate_private_key()
alice_addr = public_to_address(private_to_public(alice))
bob_addr = public_to_address(private_to_public(bob))


def rejected(fn):
    try:
        fn()
    except ValueError:      # BlockError and TxError are ValueErrors
        return
    raise SystemExit("FAIL: this should have been rejected")


class FundedChain(Chain):
    """TEST ONLY: Alice starts with coins, because mining rewards arrive in phase 6."""
    def __init__(self):
        super().__init__()
        self.balances[alice_addr] = 100 * COIN


def mine(chain, txs, when=None):
    prev = chain.blocks[-1]
    block = {
        "index": prev["index"] + 1,
        "time": prev["time"] + 300 if when is None else when,
        "transactions": txs,
        "prev_hash": block_hash(prev),
        "difficulty": chain.expected_difficulty(),
        "nonce": 0,
    }
    while not meets_target(block):
        block["nonce"] += 1
    return block


def pay(counter, amount=COIN):
    return create_tx(alice, bob_addr, amount, MIN_FEE, counter)


# ---- build a good chain ----
assert Chain().tip_hash() == Chain().tip_hash()          # genesis identical everywhere
c = FundedChain()
assert c.height == 0 and c.blocks[0] == make_genesis()
c.add_block(mine(c, [pay(1, 10 * COIN)]), NOW)
c.add_block(mine(c, []), NOW)                            # empty blocks are allowed
c.add_block(mine(c, [pay(2), pay(3)]), NOW)
assert c.height == 3
assert c.balances[bob_addr] == 12 * COIN
assert c.balances[alice_addr] == 88 * COIN - 3 * MIN_FEE

# ---- rebuilding from scratch gives the same result ----
good = copy.deepcopy(c.blocks)
r = FundedChain.from_blocks(good, NOW)
assert r.tip_hash() == c.tip_hash() and r.balances == c.balances and r.counters == c.counters

# ---- editing anything in old history is detected ----
def tampered(edit):
    blocks = copy.deepcopy(good)
    edit(blocks)
    rejected(lambda: FundedChain.from_blocks(blocks, NOW))

tampered(lambda bs: bs[1]["transactions"][0].update(amount=1))                  # change old amount
tampered(lambda bs: bs[1]["transactions"][0].update(receiver=alice_addr))       # redirect payment
tampered(lambda bs: bs[1]["transactions"].pop())                                # remove a payment
tampered(lambda bs: bs[1].update(time=bs[1]["time"] + 1))                       # change time
tampered(lambda bs: bs[1].update(nonce=bs[1]["nonce"] + 1))                     # change nonce
tampered(lambda bs: bs[2].update(prev_hash="1" * 64))                           # break the link
tampered(lambda bs: bs[3]["transactions"][0].update(amount=2 * COIN))          # edit newest block
tampered(lambda bs: bs.pop(2))                                                  # delete a block
tampered(lambda bs: bs.__setitem__(slice(1, 3), [bs[2], bs[1]]))                # reorder blocks
tampered(lambda bs: bs[0].update(time=bs[0]["time"] + 1))                       # wrong genesis

# ---- bad new blocks are rejected and leave the chain untouched ----
before = (c.height, c.tip_hash(), dict(c.balances), dict(c.counters))

def bad_block(edit):
    b = mine(c, [pay(4)])
    edit(b)
    rejected(lambda: c.add_block(b, NOW))

bad_block(lambda b: b.update(index=b["index"] + 1))
bad_block(lambda b: b.update(prev_hash="0" * 64))
bad_block(lambda b: b.update(time=c.blocks[-1]["time"]))             # not later than previous
bad_block(lambda b: b.update(time=c.blocks[-1]["time"] - 1))         # earlier than previous
bad_block(lambda b: b.update(time=NOW + 3 * 3600))                   # too far in the future
bad_block(lambda b: b.update(time=float(b["time"])))                 # float
bad_block(lambda b: b.update(difficulty=1))                          # easier than allowed
bad_block(lambda b: b.update(extra=1))                               # extra field
bad_block(lambda b: b["transactions"][0].update(amount=2 * COIN))    # edited payment
bad_block(lambda b: b.update(transactions=[pay(4, 1000 * COIN)]))    # not enough coins
bad_block(lambda b: b.update(transactions=[pay(3)]))                 # reused counter
bad_block(lambda b: b.update(transactions=[b["transactions"][0]] * 2))   # same payment twice

weak = mine(c, [pay(4)])                                             # not enough work
while True:
    weak["nonce"] += 1
    if not meets_target(weak):
        break
rejected(lambda: c.add_block(weak, NOW))

f = FundedChain()                                                    # too many transactions
rejected(lambda: f.add_block(mine(f, [pay(i) for i in range(1, MAX_TX_PER_BLOCK + 2)]), NOW))

assert (c.height, c.tip_hash(), c.balances, c.counters) == before    # nothing changed
c.add_block(mine(c, [pay(4)]), NOW)                                  # and a good block still works
assert c.height == 4

print("phase 5: all tests passed")
