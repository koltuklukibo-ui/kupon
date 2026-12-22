"""PitchAPI (ücretsiz anahtar, kullanıcı 22.12.2026'da ekledi): 6 ligin oyuncu, baskı ve olay verisi. Anahtar yalnız ortam
değişkeninden okunur, günlüğe yazılmaz. indir: iki sezonun biten maçlarını toplar (önbellekli)."""
import gzip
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
LIG = {"T1": "l_0S1uaf", "E0": "l_4WFCIZ", "SP1": "l_0ErfuF", "I1": "l_0ALvwF", "D1": "l_1Isor4", "F1": "l_3FJFUl"}
UCLAR = ("momentum", "events", "shots", "players")
GUNLUK = 13800          # ücretsiz hak günde 15.000; canlıya pay kalsın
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


def temiz(x):
    if isinstance(x, dict):
        return {k: temiz(v) for k, v in x.items() if k not in ("image_url", "Shotmap")}
    return [temiz(v) for v in x] if isinstance(x, list) else x


def _oku(p, yoksa):
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:
        return yoksa


def indir():
    """İki sezonun biten maçları: momentum, olaylar, şutlar, oyuncular. Her maç bir dosya; eksik uç sonraki koşuda tamamlanır."""
    depo = KLASOR / "mac"
    depo.mkdir(parents=True, exist_ok=True)
    gun = time.strftime("%Y-%m-%d", time.gmtime())
    kota = _oku(KLASOR / "kota.json", {})
    kota = kota if kota.get("gun") == gun else {"gun": gun, "n": 60}
    bas = time.time()
    liste = []
    for lig, kod in LIG.items():
        for sezon in ("2026/2027", "2025/2026"):
            M = ac(al(f"/leagues/{kod}/matches", season=sezon, status="played"))
            M = [m for m in M if isinstance(m, dict) and m.get("status") == "finished"] if isinstance(M, list) else []
            print(f"LISTE {lig} {sezon}: {len(M)} biten maç")
            liste += [(m["date"], lig, sezon, temiz(m)) for m in M]
    liste.sort(key=lambda x: x[0], reverse=True)
    dur = threading.Event()

    def bir(x):
        tarih, lig, sezon, m = x
        p = depo / f"{m['id']}.json.gz"
        try:
            k = json.loads(gzip.decompress(p.read_bytes())) if p.exists() else {}
        except Exception:
            k = {}
        eksik = [u for u in UCLAR if u not in k]
        if not eksik or dur.is_set():
            return 0
        k.update(mac=m, lig=lig, sezon=sezon)
        for u in eksik:
            if kota["n"] + SAYAC["istek"] > GUNLUK or time.time() - bas > 70 * 60:
                dur.set()
                break
            v = al(f"/matches/{m['id']}/{u}")
            if isinstance(v, dict) and "data" in v:
                k[u] = temiz(v["data"])
            elif isinstance(v, dict) and v.get("_hata") == 404:
                k[u] = None
        p.write_bytes(gzip.compress(json.dumps(k, ensure_ascii=False, separators=(",", ":")).encode(), 6))
        return 1

    n = 0
    with ThreadPoolExecutor(8) as h:
        for s, r in enumerate(h.map(bir, liste), 1):
            n += r
            if s % 300 == 0:
                print(f"{s}/{len(liste)} maç, {SAYAC['istek']} istek, {time.time() - bas:.0f} sn", flush=True)
    kota["n"] += SAYAC["istek"]
    (KLASOR / "kota.json").write_text(json.dumps(kota), "utf-8")
    dosya = list(depo.glob("*.json.gz"))
    print(f"BITTI: {n} maç yazıldı, depoda {len(dosya)} maç, {sum(f.stat().st_size for f in dosya) / 1e6:.0f} MB, günlük hak {kota['n']}, hata {SAYAC['hata']}, {'yarım kaldı' if dur.is_set() else 'tam'}")
    if dosya:
        k = json.loads(gzip.decompress(dosya[0].read_bytes()))
        print("ORNEK " + json.dumps((k.get("players") or [None])[0], ensure_ascii=False)[:4500])
        print("ORNEKOLAY " + json.dumps((k.get("events") or {}).get("events", [])[:12], ensure_ascii=False)[:2500])


if __name__ == "__main__":
    KLASOR.mkdir(parents=True, exist_ok=True)
    {"indir": indir}[sys.argv[1] if len(sys.argv) > 1 else "indir"]()
