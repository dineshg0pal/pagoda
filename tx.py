from crypto import (canonical_json, hash_obj, sign, verify,
                    private_to_public, public_to_address, is_valid_address)
from rules import CHAIN_NAME, MAX_SUPPLY, MIN_FEE

FIELDS = {"chain", "sender", "receiver", "amount", "fee", "counter", "signature"}
MAX_COUNTER = 2 ** 53


class TxError(ValueError):
    pass


def _is_int(v):
    return type(v) is int          # rejects floats, strings AND True/False


def signing_bytes(tx):
    """Everything except the signature is signed."""
    return canonical_json({k: v for k, v in tx.items() if k != "signature"})


def tx_id(tx):
    return hash_obj(tx)


def sender_address(tx):
    return public_to_address(tx["sender"])


def check_tx(tx):
    """Stateless checks. Raises TxError if the transaction is invalid."""
    if not isinstance(tx, dict) or set(tx.keys()) != FIELDS:
        raise TxError("wrong or missing fields")
    if tx["chain"] != CHAIN_NAME:
        raise TxError("wrong chain")
    try:
        public_to_address(tx["sender"])
    except ValueError:
        raise TxError("bad sender public key")
    if not is_valid_address(tx["receiver"]):
        raise TxError("bad receiver address")
    if not _is_int(tx["amount"]) or not 0 < tx["amount"] <= MAX_SUPPLY:
        raise TxError("bad amount")
    if not _is_int(tx["fee"]) or not MIN_FEE <= tx["fee"] <= MAX_SUPPLY:
        raise TxError("bad fee")
    if not _is_int(tx["counter"]) or not 1 <= tx["counter"] <= MAX_COUNTER:
        raise TxError("bad counter")
    if not verify(tx["sender"], signing_bytes(tx), tx["signature"]):
        raise TxError("bad signature")


def check_state(tx, balance, last_counter):
    """Checks that need the ledger: counter order and enough coins."""
    if tx["counter"] != last_counter + 1:
        raise TxError("bad counter (must be last used + 1)")
    if balance < tx["amount"] + tx["fee"]:
        raise TxError("insufficient balance")


def apply_state(tx, balances, counters):
    """Ledger rules only (counter order, enough coins), then move the coins.
    No signature check, so call it only on a transaction that passed check_tx.
    Returns the fee. Nothing changes if it raises."""
    s = sender_address(tx)
    check_state(tx, balances.get(s, 0), counters.get(s, 0))
    balances[s] = balances.get(s, 0) - tx["amount"] - tx["fee"]
    balances[tx["receiver"]] = balances.get(tx["receiver"], 0) + tx["amount"]
    counters[s] = tx["counter"]
    return tx["fee"]


def apply_tx(tx, balances, counters):
    """Full validation, then move the coins. Returns the fee."""
    check_tx(tx)
    return apply_state(tx, balances, counters)


def create_tx(priv_hex, receiver, amount, fee, counter):
    """Build and sign a transaction (used by wallet.py later)."""
    unsigned = {
        "chain": CHAIN_NAME,
        "sender": private_to_public(priv_hex),
        "receiver": receiver,
        "amount": amount,
        "fee": fee,
        "counter": counter,
    }
    tx = dict(unsigned, signature=sign(priv_hex, canonical_json(unsigned)))
    check_tx(tx)
    return tx

# ---------------- reward (coinbase) transaction ----------------

REWARD_FIELDS = {"chain", "height", "receiver", "amount"}


def make_reward_tx(height, receiver, amount):
    """The first transaction of every block. It has no sender and no signature."""
    return {"chain": CHAIN_NAME, "height": height, "receiver": receiver, "amount": amount}


def check_reward_tx(tx, height, expected_amount):
    if not isinstance(tx, dict) or set(tx.keys()) != REWARD_FIELDS:
        raise TxError("first transaction must be the reward transaction")
    if tx["chain"] != CHAIN_NAME:
        raise TxError("wrong chain in reward")
    if type(tx["height"]) is not int or tx["height"] != height:
        raise TxError("reward height mismatch")
    if not is_valid_address(tx["receiver"]):
        raise TxError("bad reward receiver")
    if type(tx["amount"]) is not int or tx["amount"] != expected_amount:
        raise TxError("wrong reward amount")

