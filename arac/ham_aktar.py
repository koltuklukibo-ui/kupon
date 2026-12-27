"""Kayıt defterinin özeti ve son iki günün ŞİFRELİ aktarımı (kişisel veri ve anahtar yok; yalnız maç, oran, sonuç)."""
import base64
import gzip
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
import arsiv  # noqa: E402

EV = Path.home()
KL = [EV / "KuponCanli", EV / "KuponNobet"]
gunler = sorted({y.name[:10] for k in KL for y in (k / "ham").glob("2*.jsonl")})
for k in KL:
    for y in sorted((k / "ham").glob("*")):
        print(y.name, f"{y.stat().st_size / 1e6:.2f} MB")
paket = {}
for g in gunler[-2:]:
    v = paket[g] = arsiv.gun_topla(g, KL)
    say = Counter((x["ad"], x["y"]) for x in v["satir"])
    print(g, len({x["i"] for x in v["satir"]}), "maç;", ", ".join(f"{a}/{b}: {n}" for (a, b), n in sorted(say.items())))
b = json.dumps(paket, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
z = gzip.compress(b, 9)
print(f"Toplam {len(b) / 1e6:.1f} MB, sıkışmış {len(z) / 1e6:.2f} MB")
if len(z) < 12_000_000:
    pem = re.search(r'AKTAR_PEM = """(.+?)"""', (KOK / "KuponUygulamasi.pyw").read_text(encoding="utf-8"), re.S)[1] + "\n"
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "a.pem").write_text(pem, encoding="utf-8")
        s = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(Path(t) / "a.pem")], input=z, capture_output=True, check=True)
    m = base64.b64encode(s.stdout).decode()
    for i in range(0, len(m), 30000):
        print(f"AKT{i // 30000:05d} {m[i:i + 30000]}")
