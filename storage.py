import json
import sqlite3

from crypto import canonical_json
from rules import CHAIN_NAME
from block import block_hash
from chain import Chain, make_genesis
from pathlib import Path

SCHEMA_VERSION = "1"


class StorageError(ValueError):
    pass


class Storage:
    """Blocks 1, 2, 3 ... in one SQLite file. The genesis block is not stored, it lives in the code.
    This file is only a cache of the chain: everything in it is revalidated on every startup."""

    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        try:
            self.db.execute("PRAGMA synchronous=FULL")      # wait until data is really on disk
            with self.db:
                self.db.execute("CREATE TABLE IF NOT EXISTS meta "
                                "(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                self.db.execute("CREATE TABLE IF NOT EXISTS blocks "
                                "(idx INTEGER PRIMARY KEY, hash TEXT NOT NULL UNIQUE, data TEXT NOT NULL)")
            self._check_meta()
        except sqlite3.DatabaseError:
            self.db.close()
            raise StorageError("not a usable Pagoda database")
        except StorageError:
            self.db.close()
            raise

    def _check_meta(self):
        expected = {"schema": SCHEMA_VERSION, "chain": CHAIN_NAME, "genesis": block_hash(make_genesis())}
        stored = dict(self.db.execute("SELECT key, value FROM meta"))
        if not stored:
            if self.db.execute("SELECT COUNT(*) FROM blocks").fetchone()[0]:
                raise StorageError("database has blocks but no chain information")
            with self.db:
                self.db.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", expected.items())
        elif stored != expected:
            raise StorageError("this database belongs to a different chain or version")

    def close(self):
        self.db.close()

    def height(self):
        return self.db.execute("SELECT MAX(idx) FROM blocks").fetchone()[0] or 0

    def save_block(self, block):
        """Append the next block. All or nothing."""
        if block["index"] != self.height() + 1:
            raise StorageError("blocks must be saved in order, one after the other")
        try:
            with self.db:
                self.db.execute("INSERT INTO blocks (idx, hash, data) VALUES (?, ?, ?)",
                                (block["index"], block_hash(block), canonical_json(block).decode()))
        except sqlite3.Error as e:
            raise StorageError("could not save block: %s" % e)

    def truncate(self, height):
        """Forget every block above `height` (used when a better chain replaces ours, phase 9)."""
        if type(height) is not int or height < 0:
            raise StorageError("bad height")
        with self.db:
            self.db.execute("DELETE FROM blocks WHERE idx > ?", (height,))

    def load_blocks(self):
        """Stored blocks in order. Checks that nothing is missing or mismatched, nothing more:
        whether they are valid blocks is decided by load_chain."""
        blocks = []
        rows = self.db.execute("SELECT idx, hash, data FROM blocks ORDER BY idx").fetchall()
        for pos, (idx, stored_hash, data) in enumerate(rows, start=1):
            if idx != pos:
                raise StorageError("block %d is missing" % pos)
            try:
                block = json.loads(data)
            except ValueError:
                raise StorageError("block %d is not valid JSON" % idx)
            if not isinstance(block, dict) or block.get("index") != idx:
                raise StorageError("block %d has the wrong index inside" % idx)
            try:
                same = block_hash(block) == stored_hash
            except (KeyError, TypeError, ValueError):
                same = False
            if not same:
                raise StorageError("block %d does not match its stored hash" % idx)
            blocks.append(block)
        return blocks


def load_chain(storage, now=2 ** 62):
    """Startup: rebuild the chain from disk and re-verify every block, signature and rule.
    The 'not too far in the future' rule is skipped on purpose: it is for new blocks arriving
    from outside, and a wrong clock must not stop you loading your own history."""
    chain = Chain()
    for block in storage.load_blocks():
        try:
            chain.add_block(block, now)
        except (ValueError, KeyError, TypeError) as e:
            raise StorageError("stored block %d is invalid: %s" % (block["index"], e))
    return chain


def open_chain(path):
    """Open the database and load the chain. Returns (storage, chain)."""
    storage = Storage(path)
    try:
        return storage, load_chain(storage)
    except Exception:
        storage.close()
        raise


def add_and_save(chain, storage, block, now=None):
    """Validate a new block, apply it, then save it. An invalid block is never saved.
    If saving itself fails the in-memory chain is ahead of the disk, so the node must stop;
    on restart the chain is rebuilt from disk and the block can be fetched again."""
    chain.add_block(block, now)
    storage.save_block(block)
