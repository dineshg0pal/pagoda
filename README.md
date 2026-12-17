 <p align="center">
  <img src="docs/assets/images/pagoda_logo.png" width="180" alt="Pagoda logo">
</p>

<h1 align="center">Pagoda</h1>

<p align="center">
  <strong>A Cryptocurrency Built from Scratch in Python.</strong>
</p>

<p align="center">
  Learn blockchain. Understand cryptocurrency. Build something of your own.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.8%2B-blue" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/dependencies-none-brightgreen" alt="No dependencies">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License">
  <img src="https://img.shields.io/badge/status-learning%20project-orange" alt="Learning project">
</p>

---

## About Pagoda

Pagoda is an educational cryptocurrency implementation written entirely in Python.

It demonstrates how a cryptocurrency works internally, from cryptographic operations and transaction validation to mining, consensus, and peer-to-peer networking.

No blockchain library. No cryptography library. Just Python's standard library.

### Features

- **Cryptography:** SHA-256 hashing and secp256k1 digital signatures.
- **Blockchain:** Proof-of-work consensus with difficulty adjustment and block reward halving.
- **Peer-to-peer networking:** Nodes communicate and share transactions and blocks.
- **Wallet:** Password-protected encrypted private keys.
- **Mining:** Built-in proof-of-work mining.
- **Block explorer:** Browser-based interface for exploring the blockchain.
- **Persistent storage:** SQLite-based blockchain storage and validation.

---

## Quick Start

### Requirements

- Python 3.8 or newer.
- No external dependencies.

Clone the repository:

```bash
git clone https://github.com/dineshg0pal/pagoda.git
cd pagoda
```

Start Pagoda:

```bash
python3 pagoda.py start
```

On the first run, you will be asked to set a wallet password.

### Available Commands

| Command | Description |
|---|---|
| `address` | Show your wallet address |
| `balance` | Check your balance |
| `send` | Send coins |
| `history` | View transaction history |
| `browser` | Open the block explorer |
| `mine-on` | Start mining |
| `mine-off` | Stop mining |
| `quit` | Exit Pagoda |

Mining is disabled by default. Use `mine-on` to start mining.

Mining runs slowly by design to avoid unnecessarily consuming CPU resources.

### Connect with a Friend

Pagoda supports peer-to-peer communication between nodes.

Both users should run their nodes on the same private network, such as Wi-Fi or a VPN.

```bash
python3 pagoda.py start --peer 192.168.1.42:9000
```

Replace the IP address with your friend's node address.

You can also use a VPN such as Tailscale to connect nodes across different networks.

---

## Architecture

Pagoda is organized into independent modules, each responsible for a specific part of the cryptocurrency.

```text
crypto.py
    |
    v
tx.py
    |
    v
block.py
    |
    v
chain.py
    |
    +------ storage.py
    +------ miner.py
    +------ node.py
                 |
                 v
       wallet.py / explorer.py / pagoda.py
```

### Project Structure

| Module | Responsibility |
|---|---|
| `rules.py` | Economic settings, supply, rewards, fees, and block time |
| `crypto.py` | Hashing, keys, addresses, signing, and verification |
| `tx.py` | Transaction structure and validation |
| `block.py` | Block structure, hashing, and proof-of-work |
| `chain.py` | Ledger, balances, rewards, halving, difficulty, and validation |
| `miner.py` | Transaction pool and proof-of-work mining |
| `storage.py` | SQLite persistence and blockchain validation |
| `keystore.py` | Private-key encryption using scrypt |
| `node.py` | Peer-to-peer networking, synchronization, and fork resolution |
| `wallet.py` | Command-line wallet |
| `explorer.py` | Browser-based blockchain explorer |
| `pagoda.py` | Main application integrating wallet, node, and mining |
| `run_node.py` | Runs a node for relaying without mining or holding funds |

For the complete economic specification, see [RULES.md](RULES.md).

---

## Running Tests

Pagoda includes self-checking test modules for its components.

Run the tests individually:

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

Run the full test suite whenever you modify core functionality.

---

## Contributing

Pagoda is an open-source educational project, and contributions are welcome!

Whether you are a beginner learning blockchain development or an experienced developer interested in improving the implementation, you are welcome to participate.

You can contribute by:

- Reporting bugs and suggesting improvements.
- Improving documentation.
- Adding tests.
- Improving existing modules.
- Exploring new blockchain features.
- Submitting pull requests.

Feel free to fork the repository, experiment with the code, and build your own ideas on top of Pagoda.

---

## Security and Limitations

**Pagoda is a research and learning project, not production-ready cryptocurrency software.**

Please understand the following limitations:

- Pagoda coins have no real-world value. They are not money, currency, or an investment.
- Do not buy, sell, or trade goods or services for Pagoda coins.
- Do not store valuable assets or funds using Pagoda.
- The implementation has not undergone a professional security audit.
- Mining is single-threaded Python and is designed for experimentation, not performance.
- Peer connections do not have authentication. Only run nodes on trusted private networks.
- Consensus, networking, cryptography, and wallet security are intended for educational experimentation.

Use Pagoda to learn, experiment, and understand how cryptocurrency systems work.

---

## License

Pagoda is released under the **MIT License**.

You are free to use, study, modify, distribute, and build upon the project.

See [LICENSE](LICENSE) for details.

---

## Credits

Created by **Dinesh G**.
Security Researcher.

If you find Pagoda useful for learning or experimentation, consider giving the repository a ⭐.

<p align="center">
  <strong>Built with Python. Open to everyone.</strong>
</p>
