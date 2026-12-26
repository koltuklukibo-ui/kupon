"""Araştırma: football-data.co.uk arşivinden açılış ve kapanış oranlarını, sonuçları toplar; günlüğe ŞİFRELİ yazar (veri yeniden yayımlanmaz)."""
import base64
import csv
import gzip
import io
import json
import re
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LIG = "E0 E1 E2 E3 EC SC0 SC1 SC2 SC3 D1 D2 I1 I2 SP1 SP2 F1 F2 N1 B1 P1 T1 G1".split()
SEZON = "1920 2021 2122 2223 2324 2425 2526 2627".split()
KOL = ["FTHG", "FTAG", "HTHG", "HTAG"]
for on in ("PS", "Avg", "B365", "BFE", "Max"):
    KOL += [on + x for x in "HDA"] + [on + "C" + x for x in "HDA"]
for on in ("P", "Avg", "B365", "BFE", "Max"):
    KOL += [on + ">2.5", on + "<2.5", on + "C>2.5", on + "C<2.5"]
KOL += ["AHh", "AHCh", "PAHH", "PAHA", "PCAHH", "PCAHA"]


def sayi(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def cek(a):
    s, l = a
    try:
        ist = urllib.request.Request(f"https://www.football-data.co.uk/mmz4281/{s}/{l}.csv", headers={"User-Agent": "kupon-uygulamasi/1.0"})
        with urllib.request.urlopen(ist, timeout=40) as r:
            ham = r.read()
    except Exception as h:
        return s, l, str(h)[:50], []
    v = []
    for x in csv.DictReader(io.StringIO(ham.decode("utf-8-sig", "replace"))):
        if sayi(x.get("FTHG")) is None:
            continue
        v.append([x.get("Date"), x.get("Time") or "", x.get("HomeTeam"), x.get("AwayTeam")] + [sayi(x.get(k)) for k in KOL])
    return s, l, "", v


mac = []
with ThreadPoolExecutor(4) as h:
    for s, l, hata, v in h.map(cek, [(s, l) for s in SEZON for l in LIG]):
        if hata:
            print(s, l, hata)
        mac += [[s, l] + x for x in v]
i = {k: n + 6 for n, k in enumerate(KOL)}
for s in SEZON:
    v = [m for m in mac if m[0] == s]
    print(s, len(v), {k: sum(m[i[k]] is not None for m in v) for k in ("PSH", "PSCH", "P>2.5", "PC>2.5", "AvgH", "AvgCH", "BFEH", "BFECH", "AHCh")})
kod = (Path(__file__).resolve().parent.parent / "KuponUygulamasi.pyw").read_text(encoding="utf-8")
with tempfile.TemporaryDirectory() as t:
    pem = Path(t) / "a.pem"
    pem.write_text(re.search(r'AKTAR_PEM = """(.+?)"""', kod, re.S)[1] + "\n", encoding="utf-8")
    c = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(pem)],
                       input=gzip.compress(json.dumps({"kol": KOL, "mac": mac}, separators=(",", ":")).encode(), 9), capture_output=True, check=True)
b = base64.b64encode(c.stdout).decode()
for n in range(0, len(b), 30000):
    print(f"AKT{n // 30000:05d} {b[n:n + 30000]}")
print("Aktarım:", len(mac), "maç,", len(b) // 1024, "KB")
