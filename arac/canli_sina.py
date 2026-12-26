"""Canlı ölçüm kaydıyla kural sınaması: yalnız toplam sayıları yazar, hiçbir şeyi değiştirmez."""
import json, math, sys
from collections import defaultdict
from pathlib import Path
d = json.loads((Path.home() / "KuponCanli" / "olcum.json").read_text(encoding="utf-8"))
d = d.get("_olcum", d) if isinstance(d, dict) else d
sat = []
for kid, m in d.items():
    if not isinstance(m, dict) or not m.get("son"):
        continue
    for x in m["s"]:
        for o in x["o"]:
            if len(o) > 6 and o[6] is not None:
                sat.append((kid, x, *o[:7]))
print("maç", len({s[0] for s in sat}), "oran", len(sat), "sürüm", sorted({s[1].get("sr") for s in sat}, key=str))
sr = max((s[1].get("sr") or 0) for s in sat)
sat = [s for s in sat if s[1].get("sr") == sr]


def ters(x, st, n):
    g = x.get("gd")
    return bool(g and st in (4, 23, 34) and n in ("1", "2") and g[n == "2"] <= -0.03)


def yaz(ad, f):
    y = [s for s in sat if f(*s)]
    if not y:
        return print(f"{ad:46s} yok")
    mac = defaultdict(lambda: [0.0, 0])
    for kid, x, st, sov, n, od, q, p, r in y:
        mac[kid][0] += od * r; mac[kid][1] += 1
    don = [a / b for a, b in mac.values()]
    n_ = len(y); ort = sum(don) / len(don)
    sd = math.sqrt(sum((z - ort) ** 2 for z in don) / max(1, len(don) - 1) / len(don)) if len(don) > 1 else 0
    print(f"{ad:46s} {n_:5d} oran {len(mac):3d} maç tuttu {sum(s[8] for s in y):4d} İddaa {sum(s[6] for s in y):6.1f} hesap {sum(s[7] for s in y):6.1f} "
          f"100 TL'den {100 * sum(s[5] * s[8] for s in y) / n_:4.0f} | maç ağırlıklı {100 * ort:4.0f} ±{100 * sd:3.0f}")


simdiki = lambda p, q, od, a, b, pm=0.15: 0.03 <= p - q <= 0.15 and p * od >= (b if od >= 3 else a) and (od < 3 or p >= pm)
for rc in (None, 1, 0):
    e = lambda x, rc=rc: rc is None or (x.get("rc", 1) == rc)
    print("\n== kırmızı kart bilgisi:", {None: "hepsi", 1: "var", 0: "yok"}[rc])
    yaz("bütün oranlar", lambda k, x, st, sov, n, od, q, p, r: e(x))
    for a, b in ((1.10, 1.20), (1.07, 1.14), (1.05, 1.10), (1.02, 1.05), (1.0, 1.0)):
        yaz(f"eşik {a}/{b}", lambda k, x, st, sov, n, od, q, p, r: e(x) and simdiki(p, q, od, a, b, 0.12))
        yaz(f"   yalnız 3.00 üstü {b}", lambda k, x, st, sov, n, od, q, p, r: e(x) and od >= 3 and simdiki(p, q, od, a, b, 0.12))
        yaz(f"   2.00-3.00 {a}", lambda k, x, st, sov, n, od, q, p, r: e(x) and 2 <= od < 3 and simdiki(p, q, od, a, b, 0.12))
print("\n== ters gidiş kuralı (eşik 1.05/1.10)")
yaz("ters değil", lambda k, x, st, sov, n, od, q, p, r: simdiki(p, q, od, 1.05, 1.10, 0.12) and not ters(x, st, n))
yaz("ters", lambda k, x, st, sov, n, od, q, p, r: simdiki(p, q, od, 1.05, 1.10, 0.12) and ters(x, st, n))
print("\n== dakikaya göre (1.05/1.10)")
for a, b in ((0, 30), (30, 60), (60, 75), (75, 200)):
    yaz(f"dk {a}-{b}", lambda k, x, st, sov, n, od, q, p, r: a <= x["dk"] < b and simdiki(p, q, od, 1.05, 1.10, 0.12))
print("\n== türe göre (1.05/1.10)")
for t, ad in ((4, "maç sonucu"), (23, "maçın kalanı"), (34, "sıradaki gol"), (14, "alt/üst"), (18, "alt/üst 2"), (131, "KG")):
    yaz(ad, lambda k, x, st, sov, n, od, q, p, r: st == t and simdiki(p, q, od, 1.05, 1.10, 0.12))
yaz("kupa", lambda k, x, st, sov, n, od, q, p, r: x.get("kupa") and simdiki(p, q, od, 1.05, 1.10, 0.12))
yaz("fark 15 üstü", lambda k, x, st, sov, n, od, q, p, r: p - q > 0.15 and p * od >= 1.05)
