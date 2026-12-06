import time

from crypto import canonical_json
from rules import (INITIAL_DIFFICULTY, GENESIS_TIME, MAX_FUTURE_TIME,
                   MAX_TX_PER_BLOCK, MAX_BLOCK_BYTES)
from block import BlockError, block_hash, meets_target, check_block_structure
from tx import apply_tx, tx_id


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


class Chain:
    def __init__(self):
        self.blocks = [make_genesis()]
        self.balances = {}      # address -> base units
        self.counters = {}      # address -> last used counter

    @property
    def height(self):
        return len(self.blocks) - 1

    def tip_hash(self):
        return block_hash(self.blocks[-1])

    def expected_difficulty(self):
        return INITIAL_DIFFICULTY       # phase 6 replaces this with the 10-block adjustment

    def validate_block(self, block, now=None):
        """Full check against the current tip. Changes nothing.
        Returns the new (balances, counters) if valid, raises BlockError/TxError if not."""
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
        if len(txs) > MAX_TX_PER_BLOCK:
            raise BlockError("too many transactions")
        if len(canonical_json(block)) > MAX_BLOCK_BYTES:
            raise BlockError("block too big")
        if len({tx_id(t) for t in txs}) != len(txs):
            raise BlockError("duplicate transaction")
        if not meets_target(block):
            raise BlockError("proof of work too weak")

        balances, counters = dict(self.balances), dict(self.counters)
        for t in txs:
            apply_tx(t, balances, counters)     # raises TxError on any bad transaction
        return balances, counters

    def add_block(self, block, now=None):
        balances, counters = self.validate_block(block, now)
        self.balances, self.counters = balances, counters    # only changed if everything passed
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
