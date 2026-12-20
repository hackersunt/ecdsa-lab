# ecdsa-lab
Educational lab: Dual_EC_DRBG backdoor (P-256), ECDSA nonce reuse attack (secp256k1), and parameter audit for NIST curves. No dependencies, Python 3.8+. Demonstrates what's broken, what's clean, and what's unproven.

Educational laboratory for elliptic curve cryptography concepts.

## What this does

Six modules, each self-contained:

- **[0] Hash vs encryption** — SHA-256 avalanche demo
- **[1] Dual_EC_DRBG backdoor** — real attack on P-256 (5/5 predicted outputs)
- **[2] Generator invariance** — why swapping G doesn't hide a backdoor
- **[3] Parameter audit** — secp256k1, P-521, plus weak toy curves as positive control
- **[4] Seed provenance** — partial search for P-521 `b` derivation
- **[5] ECDSA nonce reuse** — private key recovery from two signatures with same `k`

## What this does NOT do

- Does not break ECDLP on secp256k1
- Does not prove Bitcoin is secure
- Does not demonstrate any vulnerability in Bitcoin's ECDSA
- Does not claim NIST curves have a backdoor in their parameters

## Key takeaways

- Dual_EC_DRBG had a real backdoor — but Bitcoin doesn't use it
- Nonce reuse breaks ECDSA instantly — but modern wallets use RFC 6979
- secp256k1 passes known weakness classes — but that's "no known weakness", not "provably secure"

## Usage

python btc_lab.py all
python btc_lab.py 1
python btc_lab.py 5
