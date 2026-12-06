CHAIN_NAME = "pagoda-mainnet"
DECIMALS = 8
COIN = 10 ** DECIMALS                 # 1 PAGODA = 100,000,000 base units
MAX_SUPPLY = 16_000 * COIN
START_REWARD = 2 * COIN
HALVING_INTERVAL = 4_000
BLOCK_TIME = 300                      # seconds
MAX_TX_PER_BLOCK = 10
MAX_BLOCK_BYTES = 10 * 1024
MIN_FEE = COIN // 100                 # 0.01 PAGODA
DIFFICULTY_INTERVAL = 10
INITIAL_DIFFICULTY = 1000             # expected hashes per block; raise it before launch
GENESIS_TIME = 1796515200             # 2026-12-06 00:00 UTC, frozen forever at launch
MAX_FUTURE_TIME = 2 * 60 * 60         # blocks may not be more than 2 hours ahead of your clock
MIN_DIFFICULTY = 1
MAX_ADJUST = 4                        # difficulty may change at most 4x per adjustment
MAX_POOL_TX = 1000                    # pending transactions a node will hold
MAX_PEERS = 50                        # friend IP addresses a node will track
