import argparse
import getpass
import socket
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from crypto import public_to_address
from rules import COIN, MIN_FEE, MAX_SUPPLY
from tx import create_tx, tx_id
from storage import open_chain
from keystore import create_keystore, load_private_key, read_public_info, KeystoreError, DEFAULT_PATH
from node import send_msg, ProtocolError

DEFAULT_DB = Path.home() / ".pagoda" / "chain.db"


# ======================= PAGODA <-> base units =======================

def to_base_units(text):
    """'1.5' -> 150000000. Never uses float, so this is exact down to the last base unit."""
    try:
        d = Decimal(text)
    except InvalidOperation:
        raise ValueError("not a number: %r" % text)
    units = d * COIN
    if units != units.to_integral_value():
        raise ValueError("Pagoda only has 8 decimal places")
    units = int(units)
    if units <= 0:
        raise ValueError("amount must be greater than zero")
    if units > MAX_SUPPLY:
        raise ValueError("amount is larger than the entire max supply")
    return units


def fmt_amount(units):
    """150000000 -> '1.5'. Always exact, never scientific notation, no trailing zeros."""
    whole, frac = divmod(units, COIN)
    s = "%d.%08d" % (whole, frac)
    s = s.rstrip("0").rstrip(".")
    return s if s else "0"


# ======================= commands =======================

def cmd_create(args):
    path = Path(args.wallet)
    if path.exists() and not args.overwrite:
        print("A wallet already exists at %s (use --overwrite to replace it)" % path)
        sys.exit(1)
    pw = getpass.getpass("Choose a password for this wallet: ")
    pw2 = getpass.getpass("Repeat the password: ")
    if pw != pw2:
        print("Passwords did not match.")
        sys.exit(1)
    try:
        addr = create_keystore(path, pw, overwrite=args.overwrite)
    except KeystoreError as e:
        print("Could not create wallet: %s" % e)
        sys.exit(1)
    print("New wallet created at %s" % path)
    print("Your address: %s" % addr)
    print("Back this file up. If you lose it or forget the password, those coins are gone for good.")


def cmd_address(args):
    try:
        info = read_public_info(args.wallet)
    except KeystoreError as e:
        print("Could not read wallet: %s" % e)
        sys.exit(1)
    print(info["address"])


def _load_chain_readonly(db_path):
    """A snapshot of the chain as it stands right now. Re-opening it fresh each time is
    simple and correct: the database is only ever changed by a running node, never by us."""
    storage, chain = open_chain(db_path)
    storage.close()
    return chain


def cmd_balance(args):
    try:
        addr = read_public_info(args.wallet)["address"]
    except KeystoreError as e:
        print("Could not read wallet: %s" % e)
        sys.exit(1)
    chain = _load_chain_readonly(args.db)
    units = chain.balances.get(addr, 0)
    print("Address: %s" % addr)
    print("Balance: %s PAGODA" % fmt_amount(units))
    print("Chain height: %d" % chain.height)


def cmd_history(args):
    try:
        addr = read_public_info(args.wallet)["address"]
    except KeystoreError as e:
        print("Could not read wallet: %s" % e)
        sys.exit(1)
    chain = _load_chain_readonly(args.db)
    rows = []
    for b in chain.blocks[1:]:
        for i, t in enumerate(b["transactions"]):
            if i == 0:
                if t["receiver"] == addr:
                    rows.append((b["index"], "mined", fmt_amount(t["amount"]), "-"))
                continue
            sender = public_to_address(t["sender"])
            if sender == addr:
                rows.append((b["index"], "sent", fmt_amount(t["amount"] + t["fee"]), t["receiver"]))
            elif t["receiver"] == addr:
                rows.append((b["index"], "received", fmt_amount(t["amount"]), sender))
    if not rows:
        print("No transactions yet for %s" % addr)
        return
    print("%-8s %-10s %-14s %s" % ("BLOCK", "TYPE", "AMOUNT", "OTHER PARTY"))
    for block_i, kind, amt, other in rows:
        print("%-8d %-10s %-14s %s" % (block_i, kind, amt, other))


def cmd_send(args):
    try:
        addr = read_public_info(args.wallet)["address"]
    except KeystoreError as e:
        print("Could not read wallet: %s" % e)
        sys.exit(1)

    try:
        amount = to_base_units(args.amount)
        fee = to_base_units(args.fee) if args.fee else MIN_FEE
    except ValueError as e:
        print("Bad amount or fee: %s" % e)
        sys.exit(1)
    if fee < MIN_FEE:
        print("Fee is below the network minimum (%s PAGODA)" % fmt_amount(MIN_FEE))
        sys.exit(1)
    if not isinstance(args.to, str) or len(args.to) != 48:
        print("That does not look like a valid Pagoda address.")
        sys.exit(1)

    chain = _load_chain_readonly(args.db)
    balance = chain.balances.get(addr, 0)
    if balance < amount + fee:
        print("Not enough balance: you have %s PAGODA" % fmt_amount(balance))
        sys.exit(1)
    counter = chain.counters.get(addr, 0) + 1

    pw = getpass.getpass("Wallet password: ")
    try:
        priv = load_private_key(args.wallet, pw)
    except KeystoreError as e:
        print("Could not unlock wallet: %s" % e)
        sys.exit(1)

    tx = create_tx(priv, args.to, amount, fee, counter)

    host, _, port = args.node.partition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=10) as s:
            send_msg(s, {"type": "tx", "tx": tx})
    except (OSError, ProtocolError, ValueError) as e:
        print("Could not reach your node at %s: %s" % (args.node, e))
        print("Your transaction was NOT sent.")
        sys.exit(1)

    print("Sent %s PAGODA to %s" % (fmt_amount(amount), args.to))
    print("Transaction id: %s" % tx_id(tx))
    print("It will confirm once a miner includes it in a block.")


# ======================= CLI wiring =======================

def build_parser():
    p = argparse.ArgumentParser(prog="wallet.py", description="Pagoda wallet")
    p.add_argument("--wallet", default=str(DEFAULT_PATH), help="path to your wallet key file")
    p.add_argument("--db", default=str(DEFAULT_DB), help="path to your node's chain database")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("create", help="create a new wallet")
    c.add_argument("--overwrite", action="store_true")
    c.set_defaults(func=cmd_create)

    a = sub.add_parser("address", help="show this wallet's address")
    a.set_defaults(func=cmd_address)

    b = sub.add_parser("balance", help="show this wallet's balance")
    b.set_defaults(func=cmd_balance)

    h = sub.add_parser("history", help="show this wallet's transaction history")
    h.set_defaults(func=cmd_history)

    s = sub.add_parser("send", help="send Pagoda to an address")
    s.add_argument("--to", required=True)
    s.add_argument("--amount", required=True, help="e.g. 1.5")
    s.add_argument("--fee", help="defaults to the network minimum")
    s.add_argument("--node", default="127.0.0.1:9000", help="host:port of your running node")
    s.set_defaults(func=cmd_send)

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
