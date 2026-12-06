import copy

from crypto import generate_private_key, private_to_public, public_to_address
from rules import COIN, MIN_FEE, GENESIS_TIME, MAX_TX_PER_BLOCK, START_REWARD
from tx import create_tx, make_reward_tx
from block import meets_target
from chain import Chain
from miner import mine_block

NOW = GENESIS_TIME + 1_000_000


def addr_of(priv):
    return public_to_address(private_to_public(priv))


alice, bob, carol = (generate_private_key() for _ in range(3))
alice_addr, bob_addr, carol_addr = addr_of(alice), addr_of(bob), addr_of(carol)


def rejected(fn):
    try:
        fn()
    except ValueError:      # BlockError and TxError are ValueErrors
        return
    raise SystemExit("FAIL: this should have been rejected")


def mine(chain, txs=(), miner=carol_addr):
    return mine_block(chain, list(txs), miner, chain.blocks[-1]["time"] + 300)


def remine(block):
    """Redo the proof of work after an edit, so only the edit itself can make the block invalid."""
    block["nonce"] = 0
    while not meets_target(block):
        block["nonce"] += 1
    return block


def pay(chain, amount=COIN // 10, n=0):
    """Alice pays Bob, using her next valid counter (plus n)."""
    return create_tx(alice, bob_addr, amount, MIN_FEE, chain.counters.get(alice_addr, 0) + 1 + n)


# ---- build a good chain by really mining ----
assert Chain().tip_hash() == Chain().tip_hash()           # genesis identical everywhere
c = Chain()
for _ in range(3):
    c.add_block(mine(c, [], alice_addr), NOW)             # Alice mines 3 blocks
assert c.balances[alice_addr] == 3 * START_REWARD and c.issued == 3 * START_REWARD

c.add_block(mine(c, [pay(c)]), NOW)                       # Carol mines Alice's payment
assert c.balances[bob_addr] == COIN // 10
assert c.balances[alice_addr] == 6 * COIN - COIN // 10 - MIN_FEE
assert c.balances[carol_addr] == START_REWARD + MIN_FEE   # miner gets reward + fee

c.add_block(mine(c, [pay(c), pay(c, n=1)]), NOW)
assert c.height == 5
assert sum(c.balances.values()) == c.issued               # no coins appear or vanish

# ---- rebuilding from scratch gives the same result ----
good = copy.deepcopy(c.blocks)
r = Chain.from_blocks(good, NOW)
assert r.tip_hash() == c.tip_hash() and r.balances == c.balances
assert r.counters == c.counters and r.issued == c.issued


# ---- editing anything in old history is detected ----
def tampered(edit):
    blocks = copy.deepcopy(good)
    edit(blocks)
    rejected(lambda: Chain.from_blocks(blocks, NOW))


tampered(lambda bs: bs[4]["transactions"][1].update(amount=1))                 # change old amount
tampered(lambda bs: bs[4]["transactions"][1].update(receiver=alice_addr))      # redirect payment
tampered(lambda bs: bs[4]["transactions"].pop())                               # remove a payment
tampered(lambda bs: bs[2]["transactions"][0].update(amount=100 * COIN))        # bigger old reward
tampered(lambda bs: bs[4].update(time=bs[4]["time"] + 1))                      # change time
tampered(lambda bs: bs[4].update(nonce=bs[4]["nonce"] + 1))                    # change nonce
tampered(lambda bs: bs[3].update(prev_hash="1" * 64))                          # break the link
tampered(lambda bs: bs[5]["transactions"][1].update(amount=2 * COIN))          # edit newest block
tampered(lambda bs: bs.pop(2))                                                 # delete a block
tampered(lambda bs: bs.__setitem__(slice(1, 3), [bs[2], bs[1]]))               # reorder blocks
tampered(lambda bs: bs[0].update(time=bs[0]["time"] + 1))                      # wrong genesis

# ---- bad new blocks are rejected (each one is re-mined, so only the edit is wrong) ----
before = (c.height, c.tip_hash(), dict(c.balances), dict(c.counters), c.issued)


def bad_block(edit):
    b = mine(c, [pay(c)])
    edit(b)
    rejected(lambda: c.add_block(remine(b), NOW))


bad_block(lambda b: b.update(index=b["index"] + 1))
bad_block(lambda b: b.update(prev_hash="0" * 64))
bad_block(lambda b: b.update(time=c.blocks[-1]["time"]))                  # not later than previous
bad_block(lambda b: b.update(time=c.blocks[-1]["time"] - 1))              # earlier than previous
bad_block(lambda b: b.update(time=NOW + 3 * 3600))                        # too far in the future
bad_block(lambda b: b.update(time=float(b["time"])))                      # float
bad_block(lambda b: b.update(difficulty=1))                               # easier than allowed
bad_block(lambda b: b.update(extra=1))                                    # extra field
bad_block(lambda b: b["transactions"][1].update(amount=2 * COIN))         # edited payment
bad_block(lambda b: b.update(transactions=b["transactions"][1:]))         # no reward transaction
bad_block(lambda b: b["transactions"][0].update(amount=b["transactions"][0]["amount"] + 1))  # greedy
bad_block(lambda b: b["transactions"][0].update(amount=b["transactions"][0]["amount"] - 1))  # not exact
bad_block(lambda b: b["transactions"][0].update(height=b["index"] + 5))   # reward for another height
bad_block(lambda b: b["transactions"][0].update(receiver="x" * 48))       # bad miner address
bad_block(lambda b: b["transactions"].append(make_reward_tx(b["index"], carol_addr, START_REWARD)))  # 2nd reward
bad_block(lambda b: b["transactions"].reverse())                          # reward not first
bad_block(lambda b: b.update(transactions=[b["transactions"][0], pay(c, 1000 * COIN)]))   # too poor
bad_block(lambda b: b.update(transactions=[b["transactions"][0], pay(c, n=-1)]))          # reused counter
bad_block(lambda b: b["transactions"].append(b["transactions"][1]))       # same payment twice

weak = mine(c, [pay(c)])                                                  # not enough work
while meets_target(weak):
    weak["nonce"] += 1
rejected(lambda: c.add_block(weak, NOW))

many = [pay(c, 1, n=i) for i in range(MAX_TX_PER_BLOCK)]                  # 10 payments + reward = 11
rejected(lambda: c.add_block(mine(c, many), NOW))

assert (c.height, c.tip_hash(), c.balances, c.counters, c.issued) == before   # nothing changed

nine = [pay(c, 1, n=i) for i in range(MAX_TX_PER_BLOCK - 1)]              # 9 payments + reward = 10: allowed
c.add_block(mine(c, nine), NOW)
assert c.height == 6 and sum(c.balances.values()) == c.issued

print("chain tests (phase 5 + 6): all passed")
