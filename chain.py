import time

from crypto import canonical_json
from rules import (INITIAL_DIFFICULTY, MIN_DIFFICULTY, GENESIS_TIME, MAX_FUTURE_TIME,
                   MAX_TX_PER_BLOCK, MAX_BLOCK_BYTES, MAX_SUPPLY, START_REWARD,
                   HALVING_INTERVAL, DIFFICULTY_INTERVAL, BLOCK_TIME, MAX_ADJUST)
from block import BlockError, block_hash, meets_target, check_block_structure
from tx import apply_tx, tx_id, check_reward_tx


def make_genesis():
    """Fixed forever. Every node builds the identical block, no premine."""
    return {
        "index": 0,
        "time": GENESIS_TIME,
        "transactions": [],
        "prev_hash": "0" * 64,
        "difficulty": INITIAL_DIFFICULTY,
        "nonce": 0,
    }


def block_reward(height):
    """Halves every HALVING_INTERVAL blocks. Whole numbers only (right shift)."""
    return START_REWARD >> (height // HALVING_INTERVAL)


def subsidy(height, issued):
    """New coins this block may create: the scheduled reward, but never past MAX_SUPPLY."""
    return max(0, min(block_reward(height), MAX_SUPPLY - issued))


def next_difficulty(blocks):
    """Difficulty required for the block that will come after `blocks`."""
    index = len(blocks)
    prev = blocks[-1]
    if index % DIFFICULTY_INTERVAL != 0:
        return prev["difficulty"]
    first = blocks[index - DIFFICULTY_INTERVAL]
    expected = (DIFFICULTY_INTERVAL - 1) * BLOCK_TIME           # 10 blocks = 9 gaps
    actual = prev["time"] - first["time"]
    actual = max(expected // MAX_ADJUST, min(expected * MAX_ADJUST, actual))
    return max(MIN_DIFFICULTY, prev["difficulty"] * expected // actual)


class Chain:
    def __init__(self):
        self.blocks = [make_genesis()]
        self.balances = {}      # address -> base units
        self.counters = {}      # address -> last used counter
        self.issued = 0         # total coins created by rewards so far

    @property
    def height(self):
        return len(self.blocks) - 1

    @property
    def total_work(self):
        """Work done by every block, genesis included. Since every honest chain shares
        the same genesis, comparing this number between chains is what decides a fork."""
        return sum(b["difficulty"] for b in self.blocks)

    def tip_hash(self):
        return block_hash(self.blocks[-1])

    def expected_difficulty(self):
        return next_difficulty(self.blocks)

    def next_subsidy(self):
        return subsidy(len(self.blocks), self.issued)

    def validate_block(self, block, now=None):
        """Full check against the current tip. Changes nothing.
        Returns the new (balances, counters, issued) if valid, raises BlockError/TxError if not."""
        now = int(time.time()) if now is None else now
        check_block_structure(block)
        prev = self.blocks[-1]

        if block["index"] != prev["index"] + 1:
            raise BlockError("bad index")
        if block["prev_hash"] != block_hash(prev):
            raise BlockError("does not link to previous block")
        if block["difficulty"] != self.expected_difficulty():
            raise BlockError("wrong difficulty")
        if not prev["time"] < block["time"] <= now + MAX_FUTURE_TIME:
            raise BlockError("bad timestamp")

        txs = block["transactions"]
        if not txs:
            raise BlockError("missing reward transaction")
        if len(txs) > MAX_TX_PER_BLOCK:
            raise BlockError("too many transactions")
        if len(canonical_json(block)) > MAX_BLOCK_BYTES:
            raise BlockError("block too big")
        if len({tx_id(t) for t in txs}) != len(txs):
            raise BlockError("duplicate transaction")
        if not meets_target(block):
            raise BlockError("proof of work too weak")

        balances, counters = dict(self.balances), dict(self.counters)
        fees = 0
        for t in txs[1:]:
            fees += apply_tx(t, balances, counters)     # raises TxError on any bad transaction

        new_coins = subsidy(block["index"], self.issued)
        check_reward_tx(txs[0], block["index"], new_coins + fees)   # must be exactly reward + fees
        miner = txs[0]["receiver"]
        balances[miner] = balances.get(miner, 0) + txs[0]["amount"]
        return balances, counters, self.issued + new_coins

    def add_block(self, block, now=None):
        balances, counters, issued = self.validate_block(block, now)
        self.balances, self.counters, self.issued = balances, counters, issued   # only if all passed
        self.blocks.append(block)

    @classmethod
    def from_blocks(cls, blocks, now=None):
        """Rebuild and re-verify a whole chain from scratch (startup, downloads from peers)."""
        if not blocks or canonical_json(blocks[0]) != canonical_json(make_genesis()):
            raise BlockError("wrong genesis block")
        chain = cls()
        for b in blocks[1:]:
            chain.add_block(b, now)
        return chain

def try_build_chain(blocks, now=None):
    """Like Chain.from_blocks, but returns None instead of raising. Used when a candidate
    chain comes from a peer and might simply be invalid, rather than a programming error."""
    try:
        return Chain.from_blocks(blocks, now)
    except (BlockError, ValueError):
        return None
