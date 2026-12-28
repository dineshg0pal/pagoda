# Pagoda FAQ

## Do I need to install any dependencies?

No. Pagoda is built entirely on the Python standard library — no blockchain library, no crypto library, and nothing to `pip install`. Clone the repository and run `python3 pagoda.py --help` (Python 3.10+).

## Is Pagoda real money?

No. Pagoda is a learning project: a cryptocurrency built from scratch to understand how the pieces fit together. It has no market value, no exchange listing, and its security has not been audited. Do not use it to store or transfer real value.

## Why is mining slow, or not starting?

Mining is off by default. Start a node with `--mine-on` (or toggle mining in the shell) if you want it to mine; `mine-now` mines a single block on demand. Mining is slow by design: proof of work is plain Python SHA-256 with a difficulty target, so expect roughly a block every ten seconds at best on a typical machine, and slower as difficulty retargets.

## I forgot my wallet password. Can I recover it?

No. Wallet keys are encrypted at rest with a scrypt-derived key, and there is no recovery mechanism — without the password the wallet file cannot be decrypted. Keep a backup of the password (and the wallet file) somewhere safe, and create a new wallet if both are lost.

## How do I connect to another peer?

Start your node with the peer's address, for example:

```bash
python3 run_node.py --port 9000 --peer 127.0.0.1:9001
```

Only connect to peers you trust, on a private network or VPN: peer traffic is unauthenticated, so do not expose a node port to the public internet.
