
"""
pagoda.py -- one friendly front door for everything you already built.

It does not change how crypto.py, tx.py, block.py, chain.py, miner.py, storage.py,
keystore.py or node.py work. It only wires them together behind a single menu:
create/unlock your wallet, run a node, mine in the background, and send/check coins
from one terminal instead of juggling several.
"""

import argparse
import getpass
import sys
import threading
import time
import webbrowser
from pathlib import Path

from crypto import private_to_public, public_to_address
from rules import MIN_FEE
from tx import create_tx
from storage import open_chain
from keystore import create_keystore, load_private_key, read_public_info, KeystoreError, DEFAULT_PATH
from miner import Mempool, mine_next
from node import Node
from wallet import to_base_units, fmt_amount, DEFAULT_DB
import explorer


MENU = """
1. My address          (use: address)
2. My balance          (use: balance)
3. Send coins          (use: send)
4. Transaction history (use: history)
5. View in browser     (use: browser)
6. Start mining        (use: mine-on)
7. Stop mining         (use: mine-off)
8. Quit                (use: quit)
"""


# ======================= setup: get a usable wallet =======================

def unlock_or_create_wallet(wallet_path):
    """Returns (private_key_hex, address). Never leaves a half-written wallet file."""
    path = Path(wallet_path)

    if not path.exists():
        print("No wallet found at %s" % path)
        print("Let's create one. Choose a password you won't forget -- there is no reset.")

        while True:
            pw = getpass.getpass("Choose a password: ")
            pw2 = getpass.getpass("Repeat it: ")

            if pw == pw2 and len(pw) >= 8:
                break

            print("Passwords must match and be at least 8 characters. Try again.")

        addr = create_keystore(path, pw)
        priv = load_private_key(path, pw)

        print("New wallet created. Your address: %s" % addr)
        return priv, addr

    info = read_public_info(path)

    while True:
        pw = getpass.getpass("Wallet password: ")

        try:
            priv = load_private_key(path, pw)
            return priv, info["address"]

        except KeystoreError:
            print("Wrong password. Try again (Ctrl+C to give up).")


# ======================= background mining =======================

def mining_loop(node, miner_addr, shutdown_event, mining_event):
    """
    Mines only when the user explicitly enables mining.

    Mining stops cooperatively when mine-off is selected, when the node
    shuts down, or when the blockchain tip changes.
    """
    while not shutdown_event.is_set():

        # Wait until the user enables mining.
        if not mining_event.wait(timeout=0.2):
            continue

        if shutdown_event.is_set():
            break

        start_height = node.chain.height

        block = mine_next(
            node.chain,
            node.mempool,
            miner_addr,
            stop=lambda: (
                shutdown_event.is_set()
                or not mining_event.is_set()
                or node.chain.height != start_height
            ),
        )

        if (
            block is not None
            and mining_event.is_set()
            and not shutdown_event.is_set()
        ):
            node.submit_block(block)


# ======================= menu actions =======================

def do_address(ctx):
    print(ctx["address"])


def do_balance(ctx):
    with ctx["node"].lock:
        units = ctx["node"].chain.balances.get(ctx["address"], 0)
        height = ctx["node"].chain.height

    print("Balance: %s PAGODA  (chain height: %d)" % (fmt_amount(units), height))


def do_history(ctx):
    node, addr = ctx["node"], ctx["address"]
    rows = []

    with node.lock:
        for b in node.chain.blocks[1:]:
            for i, t in enumerate(b["transactions"]):

                if i == 0:
                    if t["receiver"] == addr:
                        rows.append((b["index"], "mined", fmt_amount(t["amount"]), "-"))
                    continue

                sender = public_to_address(t["sender"])

                if sender == addr:
                    rows.append((
                        b["index"],
                        "sent",
                        fmt_amount(t["amount"] + t["fee"]),
                        t["receiver"]
                    ))

                elif t["receiver"] == addr:
                    rows.append((
                        b["index"],
                        "received",
                        fmt_amount(t["amount"]),
                        sender
                    ))

    if not rows:
        print("No transactions yet.")
        return

    print("%-8s %-10s %-14s %s" % ("BLOCK", "TYPE", "AMOUNT", "OTHER PARTY"))

    for block_i, kind, amt, other in rows:
        print("%-8d %-10s %-14s %s" % (block_i, kind, amt, other))


def do_send(ctx):
    node = ctx["node"]

    to = input("Send to address: ").strip()

    if len(to) != 48:
        print("That does not look like a valid Pagoda address (expected 48 characters).")
        return

    amount_text = input("Amount (PAGODA, e.g. 1.5): ").strip()

    try:
        amount = to_base_units(amount_text)

    except ValueError as e:
        print("Bad amount: %s" % e)
        return

    with node.lock:
        balance = node.chain.balances.get(ctx["address"], 0)
        counter = node.chain.counters.get(ctx["address"], 0) + 1

    if balance < amount + MIN_FEE:
        print(
            "Not enough balance: you have %s PAGODA (need %s plus a fee)."
            % (fmt_amount(balance), fmt_amount(amount))
        )
        return

    confirm = input(
        "Send %s PAGODA to %s? [y/N] "
        % (fmt_amount(amount), to)
    ).strip().lower()

    if confirm != "y":
        print("Cancelled.")
        return

    tx = create_tx(ctx["priv"], to, amount, MIN_FEE, counter)

    node.submit_tx(tx)
    print("Sent. It will confirm once a block includes it.")


def do_browser(ctx):
    if ctx["explorer_server"] is None:
        server = explorer.make_server(
            ctx["db_path"],
            port=ctx["explorer_port"]
        )

        threading.Thread(
            target=server.serve_forever,
            daemon=True
        ).start()

        ctx["explorer_server"] = server

    url = "http://127.0.0.1:%d" % ctx["explorer_port"]

    print("Explorer running at %s" % url)

    try:
        webbrowser.open(url)

    except Exception:
        pass  # no display available: the printed link still works


def do_mine_on(ctx):
    mining_event = ctx["mining_event"]

    if mining_event.is_set():
        print("Mining is already running.")
        return

    mining_event.set()
    print("Mining started.")


def do_mine_off(ctx):
    mining_event = ctx["mining_event"]

    if not mining_event.is_set():
        print("Mining is already stopped.")
        return

    mining_event.clear()
    print("Mining stopped.")


# ======================= commands =======================

COMMANDS = {
    "1": do_address,
    "address": do_address,
    "addr": do_address,

    "2": do_balance,
    "balance": do_balance,
    "bal": do_balance,

    "3": do_send,
    "send": do_send,

    "4": do_history,
    "history": do_history,
    "hist": do_history,

    "5": do_browser,
    "browser": do_browser,
    "explorer": do_browser,

    "6": do_mine_on,
    "mine-on": do_mine_on,

    "7": do_mine_off,
    "mine-off": do_mine_off,
}


# ======================= main loop =======================

def run(args):
    peers = []

    for p in args.peer:
        host, _, port = p.partition(":")
        peers.append((host, int(port)))

    priv, address = unlock_or_create_wallet(args.wallet)

    storage, chain = open_chain(args.db)

    node = Node(
        chain,
        storage,
        Mempool(),
        host="0.0.0.0",
        port=args.port,
        peers=peers
    )

    node.start()

    # Mining is OFF by default.
    shutdown_event = threading.Event()
    mining_event = threading.Event()

    mining_thread = threading.Thread(
        target=mining_loop,
        args=(node, address, shutdown_event, mining_event),
        daemon=True
    )

    mining_thread.start()

    ctx = {
        "node": node,
        "priv": priv,
        "address": address,
        "db_path": args.db,
        "explorer_server": None,
        "explorer_port": args.explorer_port,
        "mining_event": mining_event,
    }

    print("\nPagoda is running.")
    print("Address: %s" % address)
    print("Node listening on port %d." % args.port)
    print("Mining is OFF. Use 'mine-on' to start mining.")
    print(MENU)

    try:
        while True:
            try:
                choice = input("> ").strip().lower()

            except EOFError:
                break

            if choice in ("8", "quit", "exit", "q"):
                break

            if choice in ("", "menu", "help"):
                print(MENU)
                continue

            action = COMMANDS.get(choice)

            if action is None:
                print("Didn't recognize that. Type 'menu' to see the options again.")
                continue

            try:
                action(ctx)

            except KeyboardInterrupt:
                raise

            except Exception as e:
                print("Something went wrong: %s" % e)

    except KeyboardInterrupt:
        print()

    finally:
        print("Shutting down...")

        # Stop mining and wake the mining thread so it can exit.
        shutdown_event.set()
        mining_event.set()

        node.stop()

        if ctx["explorer_server"] is not None:
            ctx["explorer_server"].shutdown()

        storage.close()

        print("Goodbye.")


# ======================= application entry point =======================

def main(argv=None):
    p = argparse.ArgumentParser(prog="pagoda.py")

    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser(
        "start",
        help="create/unlock your wallet, run a node, and open the menu"
    )

    s.add_argument("--wallet", default=str(DEFAULT_PATH))
    s.add_argument("--db", default=str(DEFAULT_DB))
    s.add_argument("--port", type=int, default=9000)
    s.add_argument("--explorer-port", type=int, default=8080)

    s.add_argument(
        "--peer",
        action="append",
        default=[],
        help="a friend's host:port, repeatable"
    )

    s.set_defaults(func=run)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
