import argparse
import time

from storage import open_chain
from miner import Mempool
from node import Node


def main():
    p = argparse.ArgumentParser(description="Run a Pagoda node")
    p.add_argument("--db", default=None)
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--peer", action="append", default=[], help="host:port, repeatable")
    args = p.parse_args()

    from pathlib import Path
    db = args.db or str(Path.home() / ".pagoda" / "chain.db")
    storage, chain = open_chain(db)
    peers = [(h, int(pt)) for h, _, pt in (p.partition(":") for p in args.peer)]
    node = Node(chain, storage, Mempool(), host="0.0.0.0", port=args.port, peers=peers)
    node.start()
    print("Pagoda node running on port %d, height %d" % (args.port, chain.height))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        node.stop()


if __name__ == "__main__":
    main()
