from crypto import generate_private_key, private_to_public, public_to_address, canonical_json, sign
from rules import COIN, CHAIN_NAME, MIN_FEE, MAX_SUPPLY
from tx import create_tx, check_tx, apply_tx, tx_id, TxError


def rejected(fn):
    try:
        fn()
    except ValueError:             # TxError is a ValueError
        return
    raise SystemExit("FAIL: this should have been rejected")


alice, bob, mallory = generate_private_key(), generate_private_key(), generate_private_key()
alice_pub = private_to_public(alice)
alice_addr = public_to_address(alice_pub)
bob_addr = public_to_address(private_to_public(bob))
mallory_addr = public_to_address(private_to_public(mallory))


def forge(priv, **changes):
    """Properly signed transaction with chosen (possibly illegal) values."""
    t = {"chain": CHAIN_NAME, "sender": private_to_public(priv), "receiver": bob_addr,
         "amount": COIN, "fee": MIN_FEE, "counter": 1}
    t.update(changes)
    return dict(t, signature=sign(priv, canonical_json(t)))


balances = {alice_addr: 100 * COIN}
counters = {}

# 1. a good payment works and moves exactly the right amounts
t1 = create_tx(alice, bob_addr, 10 * COIN, MIN_FEE, 1)
assert apply_tx(t1, balances, counters) == MIN_FEE
assert balances[alice_addr] == 90 * COIN - MIN_FEE
assert balances[bob_addr] == 10 * COIN
assert counters[alice_addr] == 1

# 2. replaying the same signed payment fails and changes nothing
snapshot = (dict(balances), dict(counters))
rejected(lambda: apply_tx(t1, balances, counters))
assert (balances, counters) == snapshot

# 3. skipping a counter is rejected, the next one is accepted
rejected(lambda: apply_tx(create_tx(alice, bob_addr, COIN, MIN_FEE, 3), balances, counters))
apply_tx(create_tx(alice, bob_addr, 5 * COIN, MIN_FEE, 2), balances, counters)
assert counters[alice_addr] == 2

# 4. changing any signed field breaks the signature
for k, v in [("amount", 11 * COIN), ("receiver", mallory_addr), ("fee", 2 * MIN_FEE), ("counter", 9)]:
    bad = dict(t1, **{k: v})
    rejected(lambda: check_tx(bad))

# 5. nobody can spend someone else's coins: Mallory names Alice as sender but signs with her own key
t = {"chain": CHAIN_NAME, "sender": alice_pub, "receiver": mallory_addr,
     "amount": COIN, "fee": MIN_FEE, "counter": 3}
stolen = dict(t, signature=sign(mallory, canonical_json(t)))
rejected(lambda: check_tx(stolen))

# 6. a valid signature is not enough: Mallory has no coins
rejected(lambda: apply_tx(create_tx(mallory, bob_addr, COIN, MIN_FEE, 1), balances, counters))

# 7. bad amounts: zero, negative, float, bool, string, above max supply
for bad_amount in [0, -5, 1.5, True, "5", MAX_SUPPLY + 1]:
    rejected(lambda: check_tx(forge(alice, amount=bad_amount)))

# 8. bad fees: zero, below minimum, negative, float
for bad_fee in [0, MIN_FEE - 1, -1, 0.01]:
    rejected(lambda: check_tx(forge(alice, fee=bad_fee)))

# 9. bad counters
for bad_counter in [0, -1, 1.0, True]:
    rejected(lambda: check_tx(forge(alice, counter=bad_counter)))

# 10. wrong chain, and a payment from another chain cannot be replayed here
rejected(lambda: check_tx(forge(alice, chain="other-chain")))
other = forge(alice, chain="other-chain")
other["chain"] = CHAIN_NAME
rejected(lambda: check_tx(other))

# 11. extra or missing fields are rejected
rejected(lambda: check_tx(dict(t1, extra=1)))
rejected(lambda: check_tx({k: v for k, v in t1.items() if k != "fee"}))

# 12. bad receiver address (typo)
rejected(lambda: check_tx(forge(alice, receiver=bob_addr[:-1] + ("0" if bob_addr[-1] != "0" else "1"))))

# 13. exact balance works, one unit short fails
b = {alice_addr: COIN + MIN_FEE}
apply_tx(create_tx(alice, bob_addr, COIN, MIN_FEE, 1), b, {})
assert b[alice_addr] == 0
b2 = {alice_addr: COIN + MIN_FEE - 1}
rejected(lambda: apply_tx(create_tx(alice, bob_addr, COIN, MIN_FEE, 1), b2, {}))

# 14. tx id is stable and changes with any change
assert tx_id(t1) == tx_id(dict(t1))
assert tx_id(t1) != tx_id(dict(t1, amount=t1["amount"] + 1))

# 15. no coins created or lost (only the fees leave the users, to be paid to the miner)
assert sum(balances.values()) == 100 * COIN - 2 * MIN_FEE

print("phase 4: all tests passed")
