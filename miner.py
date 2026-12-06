import time

from crypto import hash_obj
from rules import MAX_POOL_TX, MAX_TX_PER_BLOCK
from block import block_hash, tx_root, target_for, meets_target
from tx import TxError, check_tx, apply_state, tx_id, sender_address, make_reward_tx


class Mempool:
    """Valid transactions that are waiting for a block."""

    def __init__(self):
        self.txs = {}       # tx_id -> tx
        self.slots = {}     # (sender address, counter) -> tx_id

    def __len__(self):
        return len(self.txs)

    def add(self, tx, chain):
        check_tx(tx)                                         # format, fee, signature
        tid = tx_id(tx)
        if tid in self.txs:
            raise TxError("already in pool")
        slot = (sender_address(tx), tx["counter"])
        if tx["counter"] <= chain.counters.get(slot[0], 0):
            raise TxError("counter already used")
        if slot in self.slots:
            raise TxError("counter already pending")
        if len(self.txs) >= MAX_POOL_TX:
            raise TxError("pool full")
        self.txs[tid] = tx
        self.slots[slot] = tid
        return tid

    def prune(self, chain):
        """Drop transactions whose counter the chain has already used (call after every new block)."""
        for tid, tx in list(self.txs.items()):
            slot = (sender_address(tx), tx["counter"])
            if tx["counter"] <= chain.counters.get(slot[0], 0):
                del self.txs[tid]
                self.slots.pop(slot, None)

    def select(self, chain, limit=MAX_TX_PER_BLOCK - 1):
        """Highest fee first, among transactions that are valid right now.
        A sender's counter 2 cannot go before their counter 1, so it waits."""
        balances, counters = dict(chain.balances), dict(chain.counters)
        ordered = sorted(((tx_id(t), t) for t in self.txs.values()),
                         key=lambda p: (-p[1]["fee"], p[1]["counter"], p[0]))
        chosen, picked = [], set()
        while len(chosen) < limit:
            for tid, t in ordered:
                if tid in picked:
                    continue
                try:
                    apply_state(t, balances, counters)
                except TxError:
                    continue                                 # not valid yet, may be after another pick
                picked.add(tid)
                chosen.append(t)
                break
            else:
                break                                        # nothing valid is left
        return chosen


def build_block(chain, txs, miner_addr, when=None):
    """Reward transaction first (new coins + all fees), then the chosen transactions."""
    prev = chain.blocks[-1]
    index = prev["index"] + 1
    fees = sum(t["fee"] for t in txs)
    reward = make_reward_tx(index, miner_addr, chain.next_subsidy() + fees)
    if when is None:
        when = max(int(time.time()), prev["time"] + 1)
    return {
        "index": index,
        "time": when,
        "transactions": [reward] + list(txs),
        "prev_hash": block_hash(prev),
        "difficulty": chain.expected_difficulty(),
        "nonce": 0,
    }


def mine_block(chain, txs, miner_addr, when=None, stop=None):
    """Change the nonce until the hash is below the target.
    stop is an optional function; if it returns True the search is abandoned (returns None),
    which a node uses when a new block arrives from the network."""
    block = build_block(chain, txs, miner_addr, when)
    header = {                                               # same fields as block_hash, root computed once
        "index": block["index"],
        "time": block["time"],
        "tx_root": tx_root(block["transactions"]),
        "prev_hash": block["prev_hash"],
        "difficulty": block["difficulty"],
        "nonce": 0,
    }
    target = target_for(block["difficulty"])
    n = 0
    while int(hash_obj(header), 16) >= target:
        n += 1
        header["nonce"] = n
        if stop is not None and n % 1000 == 0 and stop():
            return None
    block["nonce"] = n
    if not meets_target(block):                              # guards against the two hashes drifting apart
        raise RuntimeError("miner header does not match block_hash")
    return block


def mine_next(chain, pool, miner_addr, when=None, stop=None):
    """One step of a miner: take the best pending transactions and mine a block with them."""
    return mine_block(chain, pool.select(chain), miner_addr, when, stop)
