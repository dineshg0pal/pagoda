import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from crypto import (canonical_json, generate_private_key, private_to_public,
                    public_to_address, _is_hex)

# Outside the project folder on purpose, so it can never be committed to GitHub by accident.
DEFAULT_PATH = Path.home() / ".pagoda" / "wallet.json"

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 15, 8, 1     # about 0.1 s and 32 MB per password try
MIN_PASSWORD_LEN = 8
_FIELDS = {"version", "kdf", "n", "r", "p", "salt", "public_key", "address", "ciphertext", "mac"}


class KeystoreError(ValueError):
    pass


def _derive(password, salt, n, r, p):
    """Password -> (encryption key, MAC key). Settings come from the file, so they are checked
    first: a hostile file must not be able to demand gigabytes of memory."""
    ok = (type(n) is int and type(r) is int and type(p) is int
          and 2 ** 10 <= n <= 2 ** 17 and n & (n - 1) == 0 and 1 <= r <= 8 and 1 <= p <= 4)
    if not ok:
        raise KeystoreError("unsafe key-derivation settings")
    out = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p,
                         maxmem=256 * 1024 * 1024, dklen=64)
    return out[:32], out[32:]


def _keystream(enc_key):
    """32 secret bytes, the same length as a private key. The key is new for every file
    (random salt), so this stream is never reused."""
    return hmac.new(enc_key, b"pagoda-keystore-v1", hashlib.sha256).digest()


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _mac(mac_key, doc):
    body = {k: v for k, v in doc.items() if k != "mac"}
    return hmac.new(mac_key, canonical_json(body), hashlib.sha256).hexdigest()


def _read(path):
    path = Path(path)
    try:
        size = path.stat().st_size
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise KeystoreError("cannot read key file")
    if size > 4096:
        raise KeystoreError("key file is too big")
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        raise KeystoreError("key file is not valid JSON")
    if (not isinstance(doc, dict) or set(doc) != _FIELDS or doc["version"] != 1
            or doc["kdf"] != "scrypt"
            or not _is_hex(doc["salt"], 32) or not _is_hex(doc["ciphertext"], 64)
            or not _is_hex(doc["mac"], 64) or not _is_hex(doc["public_key"], 66)
            or not _is_hex(doc["address"], 48)):
        raise KeystoreError("bad key file format")
    return doc


def _write_private(path, text, overwrite):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise KeystoreError("key file already exists, refusing to overwrite it")
    tmp = path.with_name(path.name + ".tmp" + secrets.token_hex(4))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)    # owner-only from the start
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)               # all-or-nothing: no half-written key file
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def create_keystore(path, password, priv_hex=None, overwrite=False,
                    n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P):
    """Encrypt a private key (a new random one unless given) into a file. Returns the address."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LEN:
        raise KeystoreError("password must be at least %d characters" % MIN_PASSWORD_LEN)
    priv_hex = priv_hex or generate_private_key()
    pub = private_to_public(priv_hex)                       # also validates the key
    salt = secrets.token_bytes(16)
    enc_key, mac_key = _derive(password, salt, n, r, p)
    doc = {
        "version": 1, "kdf": "scrypt", "n": n, "r": r, "p": p,
        "salt": salt.hex(),
        "public_key": pub,
        "address": public_to_address(pub),
        "ciphertext": _xor(bytes.fromhex(priv_hex), _keystream(enc_key)).hex(),
    }
    doc["mac"] = _mac(mac_key, doc)
    _write_private(path, json.dumps(doc, indent=2) + "\n", overwrite)
    return doc["address"]


def read_public_info(path):
    """Public key and address, no password needed (they are public anyway)."""
    doc = _read(path)
    try:
        ok = public_to_address(doc["public_key"]) == doc["address"]
    except ValueError:
        ok = False
    if not ok:
        raise KeystoreError("address does not match public key")
    return {"public_key": doc["public_key"], "address": doc["address"]}


def load_private_key(path, password):
    doc = _read(path)
    enc_key, mac_key = _derive(password, bytes.fromhex(doc["salt"]), doc["n"], doc["r"], doc["p"])
    if not hmac.compare_digest(_mac(mac_key, doc), doc["mac"]):
        raise KeystoreError("wrong password, or the key file was changed")
    priv = _xor(bytes.fromhex(doc["ciphertext"]), _keystream(enc_key)).hex()
    if private_to_public(priv) != doc["public_key"]:
        raise KeystoreError("key file is corrupted")
    return priv
