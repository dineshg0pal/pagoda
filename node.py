import json
import socket
import struct
import threading

from rules import MAX_BLOCK_BYTES, MAX_PEERS
from tx import TxError, tx_id
from block import BlockError, block_hash
from storage import StorageError, add_and_save
from chain import make_genesis, try_build_chain


MAX_MSG_BYTES = MAX_BLOCK_BYTES + 4096      # a block message plus JSON/envelope overhead
RECV_TIMEOUT = 10
HEADER_LEN = 4                              # 4-byte length prefix before every message


class ProtocolError(ValueError):
    pass


# ======================= wire format =======================
# Every message is: 4 bytes (big-endian length) + that many bytes of UTF-8 JSON.
# The length is read and checked BEFORE the payload is read, so a peer can never
# make a node allocate or wait for more than MAX_MSG_BYTES.

def send_msg(sock, obj):
    data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_MSG_BYTES:
        raise ProtocolError("message too big to send")
    sock.sendall(struct.pack(">I", len(data)) + data)


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ProtocolError("connection closed")
        buf += chunk
    return buf


def recv_msg(sock):
    """Read one framed message, or raise ProtocolError. Never trusts the peer:
    the declared length is checked against the limit before any payload is read,
    and a payload that is not clean UTF-8 JSON with a 'type' field is rejected."""
    length = struct.unpack(">I", _recv_exact(sock, HEADER_LEN))[0]
    if length == 0 or length > MAX_MSG_BYTES:
        raise ProtocolError("declared message size is not allowed")
    data = _recv_exact(sock, length)
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProtocolError("not valid JSON")
    if not isinstance(obj, dict) or not isinstance(obj.get("type"), str):
        raise ProtocolError("bad message shape")
    return obj


# ======================= node =======================

class Node:
    """A friend's IP list (self.peers), gossip of transactions and blocks, and a chain
    download for anyone who is behind. All incoming data goes through recv_msg's limits
    and is re-validated by the same chain/tx rules as everything else -- a peer is never
    trusted just for being a peer."""

    def __init__(self, chain, storage, mempool, host="0.0.0.0", port=9000, peers=None):
        self.chain = chain
        self.storage = storage
        self.mempool = mempool
        self.host = host
        self.port = port
        self.peers = set()
        self.lock = threading.RLock()
        for p in (peers or []):
            self.add_peer(*p)
        self.seen_tx = set()
        self.seen_block = set()
        self._server = None
        self._stop = threading.Event()

    # ---- peer list ----

    def add_peer(self, host, port):
        if not isinstance(host, str) or not host or type(port) is not int or not 0 < port < 65536:
            raise ValueError("bad peer address")
        with self.lock:
            if len(self.peers) >= MAX_PEERS:
                raise ValueError("too many peers")
            self.peers.add((host, port))

    # ---- lifecycle ----

    def start(self, sync=True):
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.port))
        self._server.listen(20)
        threading.Thread(target=self._accept_loop, daemon=True).start()
        if sync:
            for peer in list(self.peers):
                threading.Thread(target=self.sync_with, args=(peer,), daemon=True).start()

    def stop(self):
        self._stop.set()
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass

    # ---- accepting connections from peers ----

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _addr = self._server.accept()
            except OSError:
                return
            threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

    def _handle_conn(self, conn):
        conn.settimeout(RECV_TIMEOUT)
        try:
            while True:
                try:
                    msg = recv_msg(conn)
                except (ProtocolError, socket.timeout, OSError):
                    return                       # a bad or slow peer just gets dropped
                try:
                    self._handle_message(msg, conn)
                except Exception:
                    return                       # never let untrusted input crash the node
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _handle_message(self, msg, conn):
        kind = msg.get("type")
        if kind == "tx":
            self._on_tx(msg.get("tx"))
        elif kind == "block":
            self._on_block(msg.get("block"))
        elif kind == "get_height":
            with self.lock:
                height = self.chain.height
            send_msg(conn, {"type": "height", "height": height})
        elif kind == "get_blocks":
            self._send_blocks(msg.get("since"), conn)
        elif kind == "get_work":
            with self.lock:
                work = self.chain.total_work
            send_msg(conn, {"type": "work", "work": work})
        # any other/unknown type is silently ignored, never crashes the node

    def _send_blocks(self, since, conn):
        if type(since) is not int or since < 0:
            raise ProtocolError("bad request")
        with self.lock:
            blocks = list(self.chain.blocks[since + 1:])
        for b in blocks:
            send_msg(conn, {"type": "block", "block": b})
        send_msg(conn, {"type": "sync_done"})

    # ---- receiving and relaying transactions and blocks ----
    # Each is re-validated against the real rules (tx.py / chain.py) no matter where it
    # came from. Nothing is relayed unless it was new and genuinely valid.

    def submit_tx(self, tx):
        """Entry point for a transaction made on this node (e.g. by wallet.py)."""
        self._on_tx(tx)

    def _on_tx(self, tx):
        try:
            tid = tx_id(tx)
        except (ValueError, TypeError):
            return                               # can't even be hashed safely: drop it
        with self.lock:
            if tid in self.seen_tx:
                return
            self.seen_tx.add(tid)
        try:
            self.mempool.add(tx, self.chain)
        except TxError:
            return                               # invalid, already used, or duplicate
        self._broadcast({"type": "tx", "tx": tx})

    def submit_block(self, block):
        """Entry point for a block mined on this node."""
        self._on_block(block)

    def _on_block(self, block):
        try:
            bid = block_hash(block)
        except (ValueError, TypeError, KeyError):
            return
        extended, need_reorg_check = False, False
        with self.lock:
            if bid in self.seen_block:
                return
            self.seen_block.add(bid)
            try:
                add_and_save(self.chain, self.storage, block)
                self.mempool.prune(self.chain)
                extended = True
            except (BlockError, TxError, StorageError):
                # doesn't extend our current tip: could be a competing fork that is
                # actually ahead on total work. Check every peer for a better chain.
                need_reorg_check = True
        if need_reorg_check:
            for peer in list(self.peers):
                if self.try_adopt_better_chain(peer):
                    break
            return
        if extended:
            self._broadcast({"type": "block", "block": block})

    def try_adopt_better_chain(self, peer):
        """Ask one peer for its whole chain. If it is fully valid (every block re-verified
        from genesis) and has more total work than ours, switch to it. Any transaction that
        was only in our old, now-dropped blocks is offered back to the mempool. Returns True
        if we switched chains."""
        received = []
        try:
            with socket.create_connection(peer, timeout=RECV_TIMEOUT) as s:
                send_msg(s, {"type": "get_work"})
                reply = recv_msg(s)
                if reply.get("type") != "work" or type(reply.get("work")) is not int:
                    return False
                with self.lock:
                    mine_work = self.chain.total_work
                if reply["work"] <= mine_work:
                    return False                 # not better than what we already have
                send_msg(s, {"type": "get_blocks", "since": 0})
                while True:
                    msg = recv_msg(s)
                    if msg.get("type") == "sync_done":
                        break
                    if msg.get("type") != "block":
                        return False
                    received.append(msg.get("block"))
        except (OSError, ProtocolError):
            return False                         # peer unreachable: fine, try again later

        candidate = try_build_chain([make_genesis()] + received)   # verifies every block again
        if candidate is None:
            return False

        with self.lock:
            if candidate.total_work <= self.chain.total_work:
                return False                     # stale info, or peer sent something weaker
            old_txs = {tx_id(t): t for b in self.chain.blocks[1:] for t in b["transactions"][1:]}
            new_tx_ids = {tx_id(t) for b in candidate.blocks[1:] for t in b["transactions"][1:]}
            dropped = [t for tid, t in old_txs.items() if tid not in new_tx_ids]

            self.storage.truncate(0)
            for b in candidate.blocks[1:]:
                self.storage.save_block(b)
            self.chain = candidate

            for t in dropped:
                try:
                    self.mempool.add(t, self.chain)      # still valid here? put it back
                except TxError:
                    pass                                  # no longer valid (e.g. double spend): drop it
            self.mempool.prune(self.chain)
        return True

    def _broadcast(self, msg):
        for peer in list(self.peers):
            threading.Thread(target=self._send_to_peer, args=(peer, msg), daemon=True).start()

    def _send_to_peer(self, peer, msg):
        try:
            with socket.create_connection(peer, timeout=RECV_TIMEOUT) as s:
                send_msg(s, msg)
        except (OSError, ProtocolError):
            pass                                  # a peer being offline is normal, not an error

    # ---- catching up a new or behind node ----

    def sync_with(self, peer):
        """Entry point for catching up with one peer, whether we are a brand-new node with
        just the genesis block or simply behind. This is the same total-work comparison as
        try_adopt_better_chain, so a tiny fork is resolved exactly the same way a full catch-up is."""
        return self.try_adopt_better_chain(peer)
