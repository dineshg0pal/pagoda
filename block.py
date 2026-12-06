from crypto import hash_obj, _is_hex
from tx import tx_id

BLOCK_FIELDS = {"index", "time", "transactions", "prev_hash", "difficulty", "nonce"}


class BlockError(ValueError):
    pass


def tx_root(txs):
    """One hash that commits to every transaction and their order."""
    return hash_obj([tx_id(t) for t in txs])


def block_hash(block):
    return hash_obj({
        "index": block["index"],
        "time": block["time"],
        "tx_root": tx_root(block["transactions"]),
        "prev_hash": block["prev_hash"],
        "difficulty": block["difficulty"],
        "nonce": block["nonce"],
    })


def target_for(difficulty):
    return 2 ** 256 // difficulty


def meets_target(block):
    """Proof of work: the hash, read as a number, must be below the target."""
    return int(block_hash(block), 16) < target_for(block["difficulty"])


def check_block_structure(b):
    if not isinstance(b, dict) or set(b.keys()) != BLOCK_FIELDS:
        raise BlockError("wrong or missing block fields")
    for k in ("index", "time", "difficulty", "nonce"):
        if type(b[k]) is not int:
            raise BlockError(k + " must be a whole number")
    if b["index"] < 0 or b["time"] < 0 or b["difficulty"] < 1 or not 0 <= b["nonce"] < 2 ** 64:
        raise BlockError("value out of range")
    if not _is_hex(b["prev_hash"], 64):
        raise BlockError("bad prev_hash")
    if not isinstance(b["transactions"], list):
        raise BlockError("transactions must be a list")
