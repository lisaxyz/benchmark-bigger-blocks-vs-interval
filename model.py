#!/usr/bin/env python3
"""Capacity / interval / on-spend model for SHRINCS-era Bitcoin.
Payment model (bounty): 1-in 2-out Taproot 154 vB, stateful SHRINCS 298 vB,
stateless 1605 vB. Serialized bytes re-derived: non-witness 82 B? We use
weight = 4*vB and bytes from witness discount: tx bytes = vB + 3/4*witness.
Witness bytes approx: taproot 66, stateful 66+484=550, stateless 66+5229=5295
(sig delta 548-64=484; 5777-64=5713 -> check: 1605-154=1451 vB = 5804 WU,
witness delta = 5804 WU so sig delta in witness = 5804 B? No: witness WU =
witness bytes. 1451*4=5804. Hmm sig delta 5713 + pk/script delta 91.
We state bytes = weight/4 + 0.75*witness_bytes with witness from vB math:
witness = (vB - nonwitness_vB)*4 ... simpler: use entries' consensus
39.3 MB for 42M all-stateless => bytes/WU = 0.936. We compute per mix from
payment counts x serialized payment bytes (203 / 781 / 6009 B, re-derived
in entry #3 and consistent with 39.3MB/6535 payments=6013B).
"""
import math, json, statistics

PAY = {  # vB, serialized bytes
 "taproot": (154, 203), "stateful": (298, 781), "stateless": (1605, 6009)}
MIXES = {"all_stateful": {"stateful": 1.0},
         "50_50": {"stateful": 0.5, "stateless": 0.5},
         "all_stateless": {"stateless": 1.0}}

def mix_vb(m): return sum(PAY[k][0]*f for k, f in m.items())
def mix_bytes(m): return sum(PAY[k][1]*f for k, f in m.items())

print("== b. Bigger blocks (full blocks, 600s interval) ==")
print(f"{'WU':>10} {'mix':<14} {'pay/blk':>8} {'TPS':>6} {'MB/blk':>7} {'GB/yr':>8} {'sync1yr@50Mbps_h':>16} {'sync1yr@10Mbps_h':>16}")
for W in (4_000_000, 8_000_000, 42_000_000):
    for name, m in MIXES.items():
        pay = W/4/mix_vb(m); mb = pay*mix_bytes(m)/1e6
        gb = mb*144*365/1000
        print(f"{W:>10} {name:<14} {pay:>8.0f} {pay/600:>6.2f} {mb:>7.2f} {gb:>8.0f} "
              f"{gb*8e9/50e6/3600:>16.1f} {gb*8e9/10e6/3600:>16.1f}")
base = 4_000_000/4/154
print(f"today taproot payments/blk={base:.0f} TPS={base/600:.2f}")
for name, m in MIXES.items():
    print(f"weight to restore today count {name}: {base*mix_vb(m)*4/1e6:.1f}M WU")

print("\n== c. Shorter intervals (4M WU) stale=1-exp(-tau/T) ==")
# tau from stale-blocks dataset cited by entries: 78/52560=0.148% at 600s
tau = -600*math.log(1-78/52560)
print(f"tau_calibrated_s={tau:.2f} (78 stale / 52560 heights)")
for T in (600, 300, 120, 60):
    stale = 1-math.exp(-tau/T)
    # selfish mining threshold Eyal-Sirer alpha*=(1-gamma)/(3-2gamma), gamma=0.5 -> 0.25;
    # stale-adjusted effective: pool share needed approx alpha*(1+stale) (stated approx)
    print(f"T={T:>4}s stale={stale*100:.3f}% stale/yr={stale*365*86400/T:.0f} "
          f"headers_MB/yr={80*365*86400/T/1e6:.1f} alpha*_gamma0.5=0.250")
for name, m in MIXES.items():
    pay = 4_000_000/4/mix_vb(m); mb = pay*mix_bytes(m)/1e6
    print(f"data/yr {name} @60s: {mb*1440*365/1000:.0f} GB/yr (10x of 600s)")

print("\n== d. On-spend Poisson: P(attack t finishes before k-th block)=P(Poisson(t/T)<k) ==")
for T in (600, 300, 120, 60):
    for t in (21, 292):
        x = t/T
        p1 = math.exp(-x); p2 = math.exp(-x)*(1+x)
        print(f"T={T:>4}s t={t:>3}s next={p1*100:.2f}% second={p2*100:.2f}%")

print("\n== real chain anchor (mempool.space, 300 blocks) ==")
b = json.load(open("blocks_300.json"))
w = [x["weight"] for x in b]; s = [x["size"] for x in b]; tx = [x["tx_count"] for x in b]
print(f"heights {b[-1]['height']}..{b[0]['height']} n={len(b)}")
print(f"weight median {statistics.median(w):.0f} util {statistics.median(w)/40000:.2f}% "
      f"size median {statistics.median(s):.0f} B tx/blk median {statistics.median(tx):.0f}")
print(f"real bytes/WU median {statistics.median([si/wi for si,wi in zip(s,w)]):.3f}")
print(f"real chain growth at median size: {statistics.median(s)*144*365/1e9:.1f} GB/yr")
