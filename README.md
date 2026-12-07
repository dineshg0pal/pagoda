<p align="center">
  <img src="docs/assets/images/pagoda_icon.png" width="180" alt="Pagoda logo">
</p>

<h1 align="center">Pagoda</h1>

<p align="center">
  A cryptocurrency built from scratch in Python.<br>
  No blockchain library. No crypto library. Just the standard library.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.8%2B-blue" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/dependencies-none-brightgreen" alt="No dependencies">
  <img src="https://img.shields.io/badge/status-learning%20project-orange" alt="Status">
</p>

---

## ✨ What is Pagoda?

Pagoda is a small cryptocurrency that runs on your own network. It includes:

-  **SHA-256 hashing** and **secp256k1** implemented signatures
-  **A proof-of-work blockchain** with halving and difficulty adjustment
-  **A peer-to-peer network** that shares transactions and blocks
-  **An encrypted wallet** protected by a password
-  **A built-in block explorer** you open in your browser

---

## Quick Start

```bash
python3 pagoda.py start
```

On first run, you set a wallet password. Then you get a menu:

| Command | What it does |
|---|---|
| `address` | Show your wallet address |
| `balance` | Show your balance |
| `send` | Send coins to someone |
| `history` | View your transactions |
| `browser` | Open the block explorer |
| `mine-on` / `mine-off` | Start or stop mining |
| `quit` | Exit |

Mining is **off by default**. Type `mine-on` to start earning coins. It runs slowly on purpose, so it won't max out your CPU.

### Connect with a friend

Both of you run the node on the same network (same Wi-Fi or hotspot works best):

```bash
python3 pagoda.py start --peer 192.168.1.42:9000
```

Replace the IP with your friend's address. A VPN like Tailscale works across different networks.

---

## Requirements

- Python **3.8** or newer
- No external packages

---

## How It Works

Each module builds on the ones before it:

```
crypto.py → tx.py → block.py → chain.py → storage.py / miner.py / node.py → wallet.py / explorer.py / pagoda.py
```

| File | Purpose |
|---|---|
| `rules.py` | All economic settings (supply, reward, fees, block time) in one place |
| `crypto.py` | Hashing, keys, addresses, signing and verification |
| `tx.py` | Transaction format and validation, including miner rewards |
| `block.py` | Block format, hashing, and proof-of-work check |
| `chain.py` | The ledger: balances, rewards, halving, difficulty, validation |
| `miner.py` | Pending transaction pool and the proof-of-work search |
| `storage.py` | Saves the chain to SQLite and fully re-checks it on startup |
| `keystore.py` | Encrypts your private key with scrypt |
| `node.py` | Peer-to-peer networking, syncing, and fork resolution |
| `wallet.py` | Command-line wallet |
| `explorer.py` | Browser-based block explorer (no frameworks) |
| `pagoda.py` | Wallet, node, mining, and menu in one app |
| `run_node.py` | Runs a node only, for relaying without mining or holding funds |

The economic rules are documented in [`RULES.md`](RULES.md).

---

## Tests

Each module has its own self-checking test file:

```bash
python3 test_crypto.py
python3 test_tx.py
python3 test_chain.py
python3 test_mining.py
python3 test_storage.py
python3 test_node.py
python3 test_consensus.py
python3 test_wallet.py
python3 test_explorer.py
python3 test_pagoda.py
```

If you change any core file, run the full list again.

---

## ⚠️ Warning and Limitations

**Pagoda is a research and learning project.**

- Pagoda coins have **no real value**. They are not money, not currency, and not an investment.
- Do not buy, sell, or trade anything for Pagoda coins.
- Do not use it to store anything you would be upset to lose.
- Not professionally audited.
- Mining is single-threaded Python. It's meant to be gentle, not fast.
- Peers have no authentication. Anyone who can reach your port can connect, so only run it on a private network.
- Built for learning and small trusted groups, not for production use.

---

## License

This project is licensed under the **MIT License**. See [`LICENSE`](LICENSE) for details.

---

## Credits

Created by **Dinesh G**, Security Researcher.
