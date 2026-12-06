# Pagoda Rules

These rules are frozen at launch. Code must read all numbers from here.

## Identity
- Name: Pagoda
- Symbol: TBD
- Chain name (used in signatures): pagoda-mainnet

## Units
- Decimals: 8
- 1 PAGODA = 100,000,000 base units
- All amounts are stored and calculated as integers in base units. Never use floats.

## Supply
- Max supply: 16,000 PAGODA = 1,600,000,000,000 base units
- Starting block reward: 2 PAGODA = 200,000,000 base units
- Halving interval: 4,000 blocks
- Reward at height h = 200,000,000 >> (h // 4000), rounded down by integer shift
- Total issued must never exceed max supply. Reward is cut to fit if needed.
- Reward is 0 once the shifted value reaches 0.

## Blocks
- Target block time: 300 seconds (5 minutes)
- Max transactions per block: 10 (includes the reward transaction)
- Max block size: 10 KB (optional extra limit)
- Block timestamp: must be greater than previous block and not more than 2 hours in the future

## Mining
- Proof of work: SHA-256, block hash must be below target
- Difficulty adjusts every 10 blocks, based on actual vs expected time (10 x 300 s)
- Adjustment is limited to a factor of 4 up or down per period
- Miner receives: block reward + total fees of included transactions

## Transactions
- Fields: sender public key, receiver address, amount, fee, counter, chain name
- Signature covers all fields
- Minimum fee: 0.01 PAGODA = 1,000,000 base units
- Amount must be greater than 0
- Counter must equal sender's last used counter + 1
- Sender balance must cover amount + fee

## Genesis
- Genesis block is fixed in code and has the same hash on every node
- Genesis block index: 0, previous hash: 64 zeros
