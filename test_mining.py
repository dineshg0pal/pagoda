import chain as chain_mod
import miner as miner_mod
from crypto import generate_private_key, private_to_public, public_to_address
from rules import (COIN, MIN_FEE, GENESIS_TIME, START_REWARD, HALVING_INTERVAL,
                   MAX_SUPPLY, INITIAL_DIFFICULTY, DIFFICULTY_INTERVAL)
from tx import create_tx
from block import meets_target
from chain import Chain, block_reward, subsidy, next_difficulty
from miner import Mempool, mine_block, mine_next, build_block

NOW = GENESIS_TIME + 1_000_000


def addr_of(priv):
    return public_to_address(private_to_public(priv))


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise SystemExit("FAIL: this should have been rejected")


def remine(block):
    block["nonce"] = 0
    while not meets_target(block):
        block["nonce"] += 1
    return block


def mine_to(chain, who, txs=(), step=300):
    return mine_block(chain, list(txs), who, chain.blocks[-1]["time"] + step)


miner_addr = addr_of(generate_private_key())

# ---------- halving and max supply ----------
assert block_reward(0) == START_REWARD == 2 * COIN
assert block_reward(HALVING_INTERVAL - 1) == 2 * COIN
assert block_reward(HALVING_INTERVAL) == COIN
assert block_reward(2 * HALVING_INTERVAL) == COIN // 2
assert block_reward(8 * HALVING_INTERVAL) == 781250
assert block_reward(40 * HALVING_INTERVAL) == 0
assert block_reward(10 ** 12) == 0
total = sum(block_reward(h) for h in range(40 * HALVING_INTERVAL))
assert 0 <= MAX_SUPPLY - total < COIN // 1000            # whole schedule ends just under 16,000
assert subsidy(5, MAX_SUPPLY - 7) == 7                   # cap cuts the last reward
assert subsidy(5, MAX_SUPPLY) == 0
assert subsidy(5, MAX_SUPPLY + 1) == 0

# ---------- difficulty adjustment rule (synthetic blocks, instant) ----------
def fake(spacing, count=DIFFICULTY_INTERVAL, diff=1000):
    return [{"time": GENESIS_TIME + i * spacing, "difficulty": diff} for i in range(count)]


assert next_difficulty(fake(300)) == 1000                # right speed: unchanged
assert next_difficulty(fake(150)) == 2000                # twice too fast: twice as hard
assert next_difficulty(fake(600)) == 500                 # twice too slow: twice as easy
assert next_difficulty(fake(1)) == 4000                  # capped at 4x harder
assert next_difficulty(fake(100000)) == 250              # capped at 4x easier
assert next_difficulty(fake(100000, diff=2)) == 1        # never below 1
assert next_difficulty(fake(150, count=7)) == 1000       # not an adjustment height
assert next_difficulty(fake(150, count=11)) == 1000

# ---------- difficulty on a really mined chain ----------
c = Chain()
for _ in range(20):
    c.add_block(mine_to(c, miner_addr, step=150), NOW)   # blocks come twice as fast as the target
assert [b["difficulty"] for b in c.blocks[1:10]] == [INITIAL_DIFFICULTY] * 9
assert c.blocks[10]["difficulty"] == 2 * INITIAL_DIFFICULTY
assert c.blocks[19]["difficulty"] == 2 * INITIAL_DIFFICULTY
assert c.blocks[20]["difficulty"] == 4 * INITIAL_DIFFICULTY

r = Chain.from_blocks(c.blocks[:10], NOW)                # a block that ignores the adjustment is rejected
stale = build_block(r, [], miner_addr, r.blocks[-1]["time"] + 150)
assert stale["difficulty"] == 2 * INITIAL_DIFFICULTY
stale["difficulty"] = INITIAL_DIFFICULTY
rejected(lambda: r.add_block(remine(stale), NOW))
r.add_block(mine_to(r, miner_addr, step=150), NOW)       # while the honest one is accepted
assert r.height == 10

# ---------- mempool: highest fee first, but a sender's counters stay in order ----------
a, b, cc, d = (generate_private_key() for _ in range(4))
aa, ba, ca = addr_of(a), addr_of(b), addr_of(cc)         # d is never funded
dest = addr_of(generate_private_key())
ch = Chain()
for who in (aa, ba, ca):
    ch.add_block(mine_to(ch, who), NOW)


def t(priv, counter, fee_units):
    return create_tx(priv, dest, COIN // 10, fee_units * MIN_FEE, counter)


txs = [t(a, 1, 1), t(a, 2, 9), t(a, 3, 2), t(b, 1, 3), t(cc, 1, 5), t(d, 1, 8)]
pool = Mempool()
for x in txs:
    pool.add(x, ch)
assert len(pool) == 6
rejected(lambda: pool.add(txs[0], ch))                   # duplicate
rejected(lambda: pool.add(t(a, 1, 4), ch))               # same sender and counter already pending

fees = [x["fee"] // MIN_FEE for x in pool.select(ch)]
assert fees == [5, 3, 1, 9, 2]       # a#2 (fee 9) must wait for a#1; d has no coins so is never chosen
assert [x["fee"] // MIN_FEE for x in pool.select(ch, limit=3)] == [5, 3, 1]

blk = mine_next(ch, pool, miner_addr, ch.blocks[-1]["time"] + 300)
ch.add_block(blk, NOW)
assert len(blk["transactions"]) == 1 + 5
assert blk["transactions"][0]["amount"] == START_REWARD + 20 * MIN_FEE        # reward + all fees
assert ch.balances[miner_addr] == START_REWARD + 20 * MIN_FEE
assert sum(ch.balances.values()) == ch.issued

pool.prune(ch)
assert len(pool) == 1                                    # only d's unaffordable transaction is left
rejected(lambda: pool.add(txs[0], ch))                   # that counter is already used on the chain

old_limit = miner_mod.MAX_POOL_TX
miner_mod.MAX_POOL_TX = 1
try:
    rejected(lambda: pool.add(t(d, 2, 1), ch))           # pool full
finally:
    miner_mod.MAX_POOL_TX = old_limit

# ---------- max supply enforced inside the chain ----------
m = Chain()
m.issued = MAX_SUPPLY - 5                                # TEST ONLY: pretend nearly everything exists
blk = mine_to(m, miner_addr)
assert blk["transactions"][0]["amount"] == 5             # last reward is cut to fit
m.add_block(blk, NOW)
assert m.issued == MAX_SUPPLY
blk = mine_to(m, miner_addr)
assert blk["transactions"][0]["amount"] == 0             # nothing left to create
m.add_block(blk, NOW)
greedy = mine_to(m, miner_addr)
greedy["transactions"][0]["amount"] = 1
rejected(lambda: m.add_block(remine(greedy), NOW))
assert m.issued == MAX_SUPPLY

# ---------- halving inside the chain (interval shortened to 2 for this test only) ----------
old_interval = chain_mod.HALVING_INTERVAL
chain_mod.HALVING_INTERVAL = 2
try:
    h = Chain()
    for _ in range(4):
        h.add_block(mine_to(h, miner_addr), NOW)         # heights 1, 2, 3, 4
    assert h.balances[miner_addr] == 2 * COIN + COIN + COIN + COIN // 2
    wrong = mine_to(h, miner_addr)                       # height 5 must pay 0.5, not 2
    wrong["transactions"][0]["amount"] = 2 * COIN
    rejected(lambda: h.add_block(remine(wrong), NOW))
finally:
    chain_mod.HALVING_INTERVAL = old_interval

# ---------- stop() abandons a search ----------
hard = Chain()
hard.blocks[0]["difficulty"] = 10 ** 12                  # TEST ONLY: impossible target
assert mine_block(hard, [], miner_addr, GENESIS_TIME + 300, stop=lambda: True) is None

print("phase 6: all tests passed")
