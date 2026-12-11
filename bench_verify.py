#!/usr/bin/env python3
"""SHRINCS vs BIP-340 Schnorr verification benchmark.

Machine: whatever runs this; record `uname -a`, CPU model, flags.
- Schnorr: coincurve 21.0.0 (libsecp256k1) verify of a 32-byte message.
- SHRINCS: reference impl/shrincs.py @ shrincs-bip HEAD (Python).
  We count hashlib.sha256 calls during verify (each call hashes <=~128 B,
  i.e. 1-2 compressions; we also record total bytes hashed) and time the
  Python verify honestly (interpreter-bound, NOT a native number).
- Native estimate: measured OpenSSL SHA-256 (hashlib, SHA-NI) cost per
  64-byte compression on this CPU x counted compressions (bytes/64 rounded
  up per call). This is a derived estimate, labelled as such.
"""
import hashlib, statistics, sys, time
sys.path.insert(0, "shrincs-bip/impl")
import shrincs
from coincurve import PrivateKey, PublicKeyXOnly

MSG = b"benchmark bigger blocks vs shorter intervals"
CTX = b""

def timeit(fn, n):
    ts = []
    for _ in range(n):
        t0 = time.perf_counter_ns(); r = fn(); ts.append(time.perf_counter_ns() - t0)
    return r, statistics.median(ts) / 1000.0  # us

# --- Schnorr (libsecp256k1 via coincurve) ---
sk = PrivateKey(b"\x01" * 32)
pkx = PublicKeyXOnly.from_secret(b"\x01" * 32)
MSG32 = hashlib.sha256(MSG).digest()
sig64 = sk.sign_schnorr(MSG32)
assert pkx.verify(sig64, MSG32)
_, schnorr_us = timeit(lambda: pkx.verify(sig64, MSG32), 2000)
print(f"schnorr_verify_us_median={schnorr_us:.2f} sig_bytes=64 ns_per_byte={schnorr_us*1000/64:.1f}")

# --- SHA-256 compression cost (OpenSSL via hashlib, SHA-NI) ---
block = b"\x00" * 64
_, sha_us = timeit(lambda: hashlib.sha256(block).digest(), 20000)
# hashlib call overhead included; also 1 MiB throughput for pure compression cost
big = b"\x00" * (1 << 20)
_, big_us = timeit(lambda: hashlib.sha256(big).digest(), 200)
comp_ns_pure = big_us * 1000 / (len(big) / 64)
print(f"sha256_64B_call_us={sha_us:.3f} sha256_compression_ns_pure={comp_ns_pure:.1f} "
      f"kappa_pure={schnorr_us*1000/comp_ns_pure:.0f}")

# --- SHRINCS keygen/sign/verify, counting sha256 calls ---
real_sha256 = hashlib.sha256
counter = {"calls": 0, "bytes": 0, "compressions": 0}
def counting_sha256(data=b"", *a, **kw):
    counter["calls"] += 1; counter["bytes"] += len(data)
    counter["compressions"] += -(-(len(data) + 9) // 64)  # padded blocks
    return real_sha256(data, *a, **kw)

seed = bytes(range(48))
# unbalanced depth 1 -> first stateful leaf is shallowest (548 B class)
for label, structure, ctr in [("stateful_unbalanced_d1_ctr0", bytes([0, 1]), 0),
                              ("stateless", bytes([0, 1]), None)]:
    skb, pkb = shrincs.shrincs_keygen(seed, structure)
    sig = shrincs.shrincs_sign(MSG, CTX, skb, ctr, None)
    assert isinstance(sig, (bytes, bytearray)), sig
    counter.update(calls=0, bytes=0, compressions=0)
    hashlib.sha256 = counting_sha256
    try:
        ok = shrincs.shrincs_verify(MSG, bytes(sig), CTX, pkb)
    finally:
        hashlib.sha256 = real_sha256
    assert ok, label
    calls, nbytes = counter["calls"], counter["bytes"]
    # compressions: each call hashes len+9 bytes padded to 64B blocks
    _, py_us = timeit(lambda: shrincs.shrincs_verify(MSG, bytes(sig), CTX, pkb), 20)
    est_us = counter["compressions"] * comp_ns_pure / 1000.0
    print(f"{label}: sig_bytes={len(sig)} sha256_calls={calls} compressions={counter['compressions']} bytes_hashed={nbytes} "
          f"python_verify_us_median={py_us:.0f} native_est_us>={est_us:.1f} "
          f"per_byte_ratio_vs_schnorr_native_est={ (schnorr_us/64) / (est_us/len(sig)):.2f}x "
          f"per_sig_ratio_native_est={est_us/schnorr_us:.2f}x")

# worst-of-12 stateless messages (signer-chosen grinding direction)
skb, pkb = shrincs.shrincs_keygen(seed, bytes([0, 1]))
worst = 0
for i in range(12):
    m = MSG + bytes([i])
    s = shrincs.shrincs_sign(m, CTX, skb, None, None)
    counter.update(calls=0, bytes=0, compressions=0)
    hashlib.sha256 = counting_sha256
    try:
        assert shrincs.shrincs_verify(m, bytes(s), CTX, pkb)
    finally:
        hashlib.sha256 = real_sha256
    worst = max(worst, counter["compressions"])
    print(f"stateless_sample_{i}: compressions={counter['compressions']}")
print(f"stateless_worst_of_12_compressions={worst} native_est_us>={worst*comp_ns_pure/1000:.1f} "
      f"per_byte_ratio={(schnorr_us/64)/((worst*comp_ns_pure/1000)/5777):.2f}x")
