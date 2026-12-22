"""PitchAPI (ücretsiz anahtar, kullanıcı 22.12.2026'da ekledi): 6 ligin oyuncu, baskı ve olay verisi. Anahtar yalnız ortam
değişkeninden okunur, günlüğe yazılmaz. tani: alanların yapısını yazar; indir: iki sezonun biten maçlarını toplar (önbellekli)."""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KOK = "https://api.pitchapi.dev/v1"
KLASOR = Path(os.environ.get("PITCH_KLASOR") or (Path.home() / "KuponPitch"))
ANAHTAR = os.environ.get("PITCH_ANAHTAR", "").strip()
LIG = {"T1": ("super lig", "tur"), "E0": ("premier league", "eng"), "SP1": ("laliga", "spa"), "I1": ("serie a", "ita"),
       "D1": ("bundesliga", "ger"), "F1": ("ligue 1", "fra")}
_kilit, _son = threading.Lock(), [0.0]
SAYAC = {"istek": 0, "hata": {}}


def al(yol, **par):
    """GET; dakikada en çok ~480 istek. Hata kodu sayılır, 429'da beklenir."""
    adres = KOK + yol + ("?" + urllib.parse.urlencode(par) if par else "")
    for deneme in range(4):
        with _kilit:
            bekle = _son[0] + 0.125 - time.time()
            if bekle > 0:
                time.sleep(bekle)
            _son[0] = time.time()
            SAYAC["istek"] += 1
        try:
            istek = urllib.request.Request(adres, headers={"X-API-KEY": ANAHTAR, "Accept": "application/json",
                                                           "User-Agent": "kupon-uygulamasi (kisisel kullanim)"})
            with urllib.request.urlopen(istek, timeout=40) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as h:
            SAYAC["hata"][h.code] = SAYAC["hata"].get(h.code, 0) + 1
            if h.code == 429:
                time.sleep(min(60, float(h.headers.get("Retry-After") or 10)))
                continue
            if h.code >= 500:
                time.sleep(3 * (deneme + 1))
                continue
            return {"_hata": h.code, "_metin": h.read()[:300].decode("utf-8", "replace")}
        except Exception as h:
            SAYAC["hata"][type(h).__name__] = SAYAC["hata"].get(type(h).__name__, 0) + 1
            time.sleep(2)
    return {"_hata": "vazgeçildi"}


def sekil(x, d=0):
    """Yapı: anahtar adları ve örnek değer (kısa)."""
    if isinstance(x, dict):
        return "{" + ", ".join(f"{k}: {sekil(v, d + 1)}" for k, v in list(x.items())[:60]) + "}" if d < 6 else "{…}"
    if isinstance(x, list):
        return f"[{len(x)}× {sekil(x[0], d + 1)}]" if x else "[]"
    return json.dumps(x, ensure_ascii=False)[:40]


def ac(x):
    """{"data": {"leagues": [...]}} gibi zarfın içindeki ilk liste (ya da veri)."""
    d = x.get("data") if isinstance(x, dict) and "data" in x else x
    if isinstance(d, dict):
        return next((v for v in d.values() if isinstance(v, list)), d)
    return d


def tani():
    print(f"Anahtar: {'var' if ANAHTAR else 'YOK'}, pk_live_ ile başlıyor: {ANAHTAR.startswith('pk_live_')}")
    v = ac(al("/leagues"))
    print("LIGADLARI " + json.dumps([[x.get("id"), x.get("name"), x.get("country_code"), x.get("seasons"), x.get("is_free")] for x in v
                                     if x.get("country_code") in ("TUR", "ENG", "ESP", "ITA", "GER", "FRA", "INT", "EUR")], ensure_ascii=False)[:5000])
    sl = next((x for x in v if x.get("country_code") == "TUR" and "super" in x["name"].lower().replace("ü", "u")), v[0])
    d = []
    for par in ({}, {"season": "2025/2026"}, {"season": "2026/2027", "status": "finished"}):
        M = al(f"/leagues/{sl['id']}/matches", **par)
        d = ac(M)
        print(f"MACLAR {par}: " + (f"{len(d)} maç " if isinstance(d, list) else "") + sekil(M)[:900])
    d = [x for x in d if isinstance(x, dict) and str(x.get("status")).lower() in ("finished", "ft", "ended")] if isinstance(d, list) else []
    if not d:
        return
    i = d[-1]["id"]
    for yol in ("", "/players", "/momentum", "/stats", "/events", "/lineups", "/live"):
        print(f"UC {yol or '/'}: " + sekil(al(f"/matches/{i}{yol}"))[:3800])
    print("SAYAC", SAYAC)


if __name__ == "__main__":
    KLASOR.mkdir(parents=True, exist_ok=True)
    {"tani": tani}[sys.argv[1] if len(sys.argv) > 1 else "tani"]()
