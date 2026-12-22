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


def yari():
    """Oyuncuların ilk yarı / ikinci yarı istatistikleri (maç başına 1 istek). İlk 60 maçın çoğunda yoksa durur, hakkı harcamaz."""
    gun = time.strftime("%Y-%m-%d", time.gmtime())
    kota = _oku(KLASOR / "kota.json", {})
    kota = kota if kota.get("gun") == gun else {"gun": gun, "n": 60}
    dosya = sorted((KLASOR / "mac").glob("*.json.gz"))
    dur, var, yok = threading.Event(), [0], [0]

    def bir(p):
        k = json.loads(gzip.decompress(p.read_bytes()))
        if "halves" in k or dur.is_set():
            return
        if kota["n"] + SAYAC["istek"] > 14850 or (yok[0] > 50 and var[0] < yok[0] / 4):
            dur.set()
            return
        v = al(f"/matches/{k['mac']['id']}/players/halves")
        if isinstance(v, dict) and "data" in v:
            k["halves"], var[0] = temiz(v["data"]), var[0] + 1
        elif isinstance(v, dict) and v.get("_hata") == 404:
            k["halves"], yok[0] = None, yok[0] + 1
        else:
            if isinstance(v, dict) and v.get("_hata") == 429:
                dur.set()
            return
        p.write_bytes(gzip.compress(json.dumps(k, ensure_ascii=False, separators=(",", ":")).encode(), 6))
        if var[0] == 1:
            print("YAPI " + sekil(k["halves"])[:1500], flush=True)

    with ThreadPoolExecutor(8) as h:
        list(h.map(bir, dosya))
    kota["n"] += SAYAC["istek"]
    (KLASOR / "kota.json").write_text(json.dumps(kota), "utf-8")
    print(f"YARI BITTI: var {var[0]}, yok {yok[0]}, günlük hak {kota['n']}, hata {SAYAC['hata']}, {'durdu' if dur.is_set() else 'tam'}")


def _deger(v):
    """İstatistik değeri: sayı ya da [sayı, toplam] (iç içe sözlükten)."""
    while isinstance(v, dict) and "value" not in v:
        v = v.get("stat") or next((y for y in v.values() if isinstance(y, dict)), None)
    if not isinstance(v, dict):
        return v if isinstance(v, (int, float)) else None
    a, b = v.get("value"), v.get("total")
    return [a, b] if b not in (None, 0) else a


def ozet(k):
    """Bir maçın çözümlemeye yeten özeti: yan 1 = ev, 0 = deplasman."""
    m = k["mac"]
    ev = m["home_team"]["id"]
    mo = ((k.get("momentum") or {}).get("points")) or []
    ol = ((k.get("events") or {}).get("events")) or []
    su = [(p.get("period"), s) for p in ((k.get("shots") or {}).get("periods") or []) for s in p.get("shots") or []]
    oy = k.get("players") or []
    oy = oy if isinstance(oy, list) else next((v for v in oy.values() if isinstance(v, list)), [])
    pl = []
    for o in oy:
        s = {}
        for g in o.get("stats") or []:
            for ad, v in (g.get("stats") or {}).items():
                d = _deger(v)
                if d is not None and ad not in s:
                    s[ad] = d
        if s:
            pl.append([o["player"]["id"], o["player"]["name"], o["player"].get("position_id"), int(o.get("team_id") == ev), s])
    return {"i": m["id"], "l": k["lig"], "z": k["sezon"], "t": m["date"], "u": m.get("time_utc"), "e": m["home_team"]["name"], "d": m["away_team"]["name"],
            "s": [m.get("score_home"), m.get("score_away")], "mo": [[round(x["minute"], 2), x["value"]] for x in mo],
            "ol": [[x.get("event_type"), x.get("minute"), x.get("minute_added"), x.get("period"), int(x.get("team_id") == ev), (x.get("player") or {}).get("id"),
                    int(bool(x.get("is_own_goal"))), int(bool(x.get("is_penalty"))), (x.get("sub_in_player") or {}).get("id")] for x in ol],
            "su": [[p, s.get("minute"), int(s.get("team_id") == ev), s.get("expected_goals"), s.get("expected_goals_on_target"), int(bool(s.get("is_on_target"))),
                    s.get("event_type"), s.get("situation"), int(bool(s.get("is_inside_box")))] for p, s in su], "pl": pl}


def yari_ozet(k):
    """[oyuncu, yan, {ilk yarı}, {ikinci yarı}]"""
    ev, o = k["mac"]["home_team"]["id"], []
    for p in (k.get("halves") or {}).get("players") or []:
        y = {}
        for d in p.get("periods") or []:
            s = {}
            for g in d.get("stats") or []:
                for ad, v in (g.get("stats") or {}).items():
                    x = _deger(v)
                    if x is not None and ad not in s:
                        s[ad] = x
            y[d.get("period")] = s
        o.append([p["player"]["id"], int(p.get("team_id") == ev), y.get("FirstHalf") or {}, y.get("SecondHalf") or {}])
    return o


def aktar():
    """Özetleri ve aynı iki sezonun sonuç + kapanış oranı dosyalarını (football-data.co.uk) günlüğe ŞİFRELİ yazar."""
    import base64
    import re
    import subprocess
    M, yalniz_yari = [], os.environ.get("YALNIZ_YARI") == "1"
    for f in sorted((KLASOR / "mac").glob("*.json.gz")):
        k = json.loads(gzip.decompress(f.read_bytes()))
        M.append({"i": k["mac"]["id"], "pl": [], "y": yari_ozet(k)} if yalniz_yari else ozet(k))
    anahtarlar = {}
    for m in M:
        for p in m["pl"]:
            for ad in p[4]:
                anahtarlar.setdefault(ad, len(anahtarlar))
    for m in M:
        for p in m["pl"]:
            p[4] = {anahtarlar[a]: v for a, v in p[4].items()}
        for p in m.get("y") or []:
            for j in (2, 3):
                p[j] = {anahtarlar.setdefault(a, len(anahtarlar)): v for a, v in p[j].items()}
    csvler = {}
    for z in ("2526", "2627"):
        for l in LIG:
            try:
                istek = urllib.request.Request(f"https://www.football-data.co.uk/mmz4281/{z}/{l}.csv", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(istek, timeout=40) as r:
                    csvler[z + l] = r.read().decode("utf-8-sig", "replace")
            except Exception as h:
                print("oran dosyası alınamadı", z, l, h)
    paket = gzip.compress(json.dumps({"mac": M, "ad": list(anahtarlar), "csv": csvler}, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)
    pem = KLASOR / "aktar.pem"
    pem.write_text(re.search(r'AKTAR_PEM = """(.+?)"""', Path("KuponUygulamasi.pyw").read_text("utf-8"), re.S)[1] + "\n", "utf-8")
    s = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(pem)], input=paket, capture_output=True, timeout=300)
    if s.returncode:
        print("şifrelenemedi")
        return
    b = base64.b64encode(s.stdout).decode()
    for i in range(0, len(b), 30000):
        print(f"AKT{i // 30000:05d} {b[i:i + 30000]}")
    print(f"AKTARILDI {len(M)} maç, {len(paket) / 1e6:.1f} MB, istatistik adları: {list(anahtarlar)}")


# ---- Oyuncu tablosu: şut, isabetli şut, gol, sarı kart ----
# 22.12: 6 ligin 2.946 maçından. Sezonun ilk ve ikinci yarısı birbirini görmeden sınandı (ilk 11'de başlayan 9.775 oyuncu-maç):
# şut 1+ "%45" denince %44, "%65" denince %63, "%74"te %75; isabetli 1+ "%35"te %34, "%64"te %64; gol "%25"te %25. Eski yöntem
# (bu sezonki sayı / ilk 11 maçı) bazı oyuncularda 10-13 puan yanılıyordu. Hız: 90 dakika başına, 200 günde yarılanan ağırlıkla,
# az oynayanda rolün (rakip ceza sahası teması) ortalamasına çekilir.
ROL_SINIR = (0.6, 1.3, 2.2, 3.5, 5.0)
ROL_ORT = {"s": [0.4235, 0.6579, 1.0173, 1.5396, 2.359, 3.0214], "i": [0.107, 0.1818, 0.3109, 0.5223, 0.8971, 1.217],
           "x": [0.0257, 0.0525, 0.088, 0.1531, 0.3058, 0.4366], "g": [0.0209, 0.046, 0.0875, 0.1608, 0.3102, 0.4608],
           "k": [0.2026, 0.2005, 0.1825, 0.1683, 0.1498, 0.1433], "f": [1.0868, 1.0771, 1.1094, 1.1262, 1.2429, 1.1468]}
CEKME = {"s": 4, "i": 5, "x": 5, "g": 8, "k": 12, "f": 5}
ALAN = {"s": "Total shots", "i": "Shots on target", "g": "Goals", "f": "Fouls committed", "x": "Expected goals (xG)", "kt": "Touches in opposition box"}


def _al(s, ad):
    v = s.get(ad)
    return (v[0] if isinstance(v, list) else v) or 0


def tablo_kur(M, csvler, bitis=None):
    """M: ozet() listesi; csvler: football-data dosyaları (gol beklentisi için kapanış oranları). bitis: sınama için son gün."""
    import csv
    import io
    import math
    from collections import Counter, defaultdict
    from datetime import date, timedelta
    import canli
    gun = lambda x: date.fromisoformat(x["t"])
    M = sorted((m for m in M if not bitis or m["t"] < bitis), key=lambda m: (m["t"], m.get("u") or ""))
    if not M:
        return {}
    son_gun = date.fromisoformat(bitis) if bitis else gun(M[-1])
    sezon = max(m["z"] for m in M)
    fd = defaultdict(list)
    for a, metin in csvler.items():
        for r in csv.DictReader(io.StringIO(metin)):
            try:
                g = date(*(int(x) for x in reversed(r["Date"].split("/"))))
                od = [float(r[k]) for k in ("AvgCH", "AvgCD", "AvgCA", "AvgC>2.5", "AvgC<2.5")]
                fd[(a[4:], g)].append((r["HomeTeam"], r["AwayTeam"], [int(float(r["FTHG"])), int(float(r["FTAG"]))], od))
            except Exception:
                continue
    ada = lambda m: [x for d in (-1, 0, 1) for x in fd.get((m["l"], gun(m) + timedelta(d)), []) if x[2] == m["s"]]
    es = defaultdict(Counter)
    for m in M:
        for x in ada(m):
            es[(m["l"], m["e"])][x[0]] += 1
            es[(m["l"], m["d"])][x[1]] += 1
    es = {k: v.most_common(1)[0][0] for k, v in es.items()}
    H, TS, LO, ILK, TAKIM = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list), {}
    for m in M:
        x = [x for x in ada(m) if x[0] == es.get((m["l"], m["e"])) and x[1] == es.get((m["l"], m["d"]))]
        od = x[0][3] if x else None
        lb = canli.beklenti({"ms": od[:3], "au": {"2.5": [od[4], od[3]]}}) if od else (1.5, 1.2)
        if sum(_al(p[4], "Minutes played") > 0 for p in m["pl"]) < 22:
            continue
        giren = {o[8] for o in m["ol"] if o[0] == "substitution" and len(o) > 8}
        sari = {o[5] for o in m["ol"] if o[0] == "yellowcard"}
        T = {1: [0] * 4, 0: [0] * 4}
        ilkler = {1: set(), 0: set()}
        for pid, ad, _, yan, st in m["pl"]:
            for j, a in enumerate(("Total shots", "Shots on target", "Fouls committed", "Was fouled")):
                T[yan][j] += _al(st, a)
            dk = _al(st, "Minutes played")
            if not dk or "Saves" in st:
                continue
            ilk = pid not in giren
            if ilk:
                ilkler[yan].add(pid)
            v = {k: _al(st, a) for k, a in ALAN.items()}
            H[pid].append(dict(v, k=int(pid in sari), dk=dk, ilk=ilk, z=m["z"], gn=gun(m), lam=lb[1 - yan], lamr=lb[yan]))
            TAKIM[pid] = (m["l"], m["e"] if yan else m["d"], ad, m["t"])
        for yan, t in ((1, m["e"]), (0, m["d"])):
            TS[(m["l"], t)].append((T[1 - yan][0], T[1 - yan][1], T[yan][3]))
            LO[m["l"]].append((T[yan][0], T[yan][1], T[yan][3]))
            ILK[(m["l"], t)].append(ilkler[yan])
    lig = {}
    for (l, t), v in TS.items():
        o = [sum(x[j] for x in LO[l][-400:]) / len(LO[l][-400:]) for j in range(3)]
        v = v[-19:]
        lig.setdefault(l, {"takim": {}, "oyuncu": []})["takim"][t] = [es.get((l, t))] + [
            round(math.log((sum(x[j] for x in v) + 8 * o[j]) / ((len(v) + 8) * o[j])), 4) for j in range(3)]
    for m in M:  # özel bahislerin sonucu: [yedek kart, yedek gol, bir oyuncu 2+, 3+, kendi kalesine, ceza sahası dışından], goller
        if (son_gun - gun(m)).days > 60 or m["l"] not in lig:
            continue
        giren = {o[8] for o in m["ol"] if o[0] == "substitution" and len(o) > 8}
        gol = [o for o in m["ol"] if o[0] == "goal"]
        kim = Counter(o[5] for o in gol if not o[6])
        lig[m["l"]].setdefault("sonuc", {})[f"{m['e']}|{m['d']}|{m['t']}"] = [
            [int(any(o[0] in ("yellowcard", "redcard") and o[5] in giren for o in m["ol"])), int(any(o[5] in giren and not o[6] for o in gol)),
             int(max(kim.values(), default=0) >= 2), int(max(kim.values(), default=0) >= 3), int(any(o[6] for o in gol)),
             int(any(s[6] == "Goal" and not s[8] and s[7] != "Penalty" for s in m["su"]))],
            [[min(90, o[1] or 1), o[4], int(o[3] == "FirstHalf")] for o in gol], m["s"]]
    for pid, h in H.items():
        l, t, ad, son = TAKIM[pid]
        h = h[-70:]
        bu = [x for x in h if x["z"] == sezon]
        bas = [x["dk"] for x in h if x["ilk"]][-15:]
        if (son_gun - date.fromisoformat(son)).days > 75 or not bu or not bas:
            continue
        w = [0.5 ** ((son_gun - x["gn"]).days / 200) for x in h]
        wd = sum(a * x["dk"] / 90 for a, x in zip(w, h))
        kt = 90 * sum(x["kt"] for x in h) / sum(x["dk"] for x in h)
        rol = sum(kt >= s for s in ROL_SINIR)
        hiz = {a: (sum(b * x[a] for b, x in zip(w, h)) + CEKME[a] * ROL_ORT[a][rol]) / (wd + CEKME[a]) for a in CEKME}
        ag = [a * x["dk"] for a, x in zip(w, h)]
        gl = [sum(a * math.log(x[k]) for a, x in zip(ag, h)) / sum(ag) for k in ("lam", "lamr")]
        son10 = ILK[(l, t)][-10:]
        lig[l]["oyuncu"].append([ad, t] + [round(hiz[a], 4) for a in ("s", "i", "x", "g", "k", "f")]
                                + [round(kt, 2), round(sum(bas) / len(bas), 1), round(gl[0], 4), round(gl[1], 4), len(bu), sum(x["ilk"] for x in bu),
                                   round(sum(pid in x for x in son10) / max(1, len(son10)), 2), son]
                                + [round(sum(x[a] for x in bu), 1) for a in ("s", "i", "g", "x", "k")] + [round(sum(x["dk"] for x in bu))])
    return {"gun": M[-1]["t"], "mac": len(M), "sezon": sezon, "lig": lig}


def tablo():
    csvler = {}
    for z in ("2526", "2627"):
        for l in LIG:
            try:
                istek = urllib.request.Request(f"https://www.football-data.co.uk/mmz4281/{z}/{l}.csv", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(istek, timeout=40) as r:
                    csvler[z + l] = r.read().decode("utf-8-sig", "replace")
            except Exception as h:
                print("oran dosyası alınamadı", z, l, type(h).__name__)
    M = [ozet(json.loads(gzip.decompress(f.read_bytes()))) for f in sorted((KLASOR / "mac").glob("*.json.gz"))]
    T = tablo_kur(M, csvler)
    if not T or len(T["lig"]) < 6:
        print("tablo kurulamadı")
        return
    hedef = Path.home() / "KuponPitchTablo"
    hedef.mkdir(parents=True, exist_ok=True)
    (hedef / "tablo.json").write_text(json.dumps(T, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"TABLO: {T['mac']} maç, son gün {T['gun']}, " + ", ".join(f"{l} {len(v['takim'])} takım {len(v['oyuncu'])} oyuncu" for l, v in T["lig"].items())
          + f", {(hedef / 'tablo.json').stat().st_size // 1024} KB")


def gunluk():
    """Her gün: yeni biten maçlar + oyuncu tablosu."""
    if ANAHTAR:
        indir()
    tablo()


if __name__ == "__main__":
    KLASOR.mkdir(parents=True, exist_ok=True)
    {"indir": indir, "aktar": aktar, "yari": yari, "tablo": tablo, "gunluk": gunluk}[sys.argv[1] if len(sys.argv) > 1 else "gunluk"]()
