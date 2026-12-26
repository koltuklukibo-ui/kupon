"""Çözümleme için oran ve sonuç kayıtlarını (kişisel veri ve anahtar YOK) günlüğe ŞİFRELİ yazar. Özel anahtar yalnız geliştirme ortamında."""
import base64
import gzip
import json
import re
import subprocess
import tempfile
from pathlib import Path

EV = Path.home()
ADLAR = ("iddaa_kayit", "keskin_kayit", "hareket_kayit", "model_pazar", "yorumcu", "kart_kayit_v2", "gecmis", "hareket_capa", "pinn_ilk",
         "oyuncu_kayit", "kirmizi_kayit", "piyasa_gunluk")
paket = {}
for ad in ADLAR:
    try:
        paket[ad] = json.loads((EV / "KuponUygulamasi" / f"{ad}.json").read_text(encoding="utf-8"))
    except Exception as h:
        print(ad, type(h).__name__)
for klasor in ("KuponNobet", "KuponCanli"):
    for y in sorted((EV / klasor).glob("*.json")):
        print(klasor, y.name, y.stat().st_size // 1024, "KB")
        if y.stat().st_size < 12_000_000 and y.stem not in ("profil",):
            try:
                paket[f"{klasor}/{y.stem}"] = json.loads(y.read_text(encoding="utf-8"))
            except Exception:
                pass
kod = (Path(__file__).resolve().parent.parent / "KuponUygulamasi.pyw").read_text(encoding="utf-8")
with tempfile.TemporaryDirectory() as t:
    pem = Path(t) / "a.pem"
    pem.write_text(re.search(r'AKTAR_PEM = """(.+?)"""', kod, re.S)[1] + "\n", encoding="utf-8")
    s = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(pem)],
                       input=gzip.compress(json.dumps(paket, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9),
                       capture_output=True, check=True)
b = base64.b64encode(s.stdout).decode()
for i in range(0, len(b), 30000):
    print(f"AKT{i // 30000:05d} {b[i:i + 30000]}")
print("Aktarım:", len(paket), "dosya,", len(b) // 1024, "KB")
