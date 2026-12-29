"""Takım dosyaları (29.12.2026, kullanıcı: "her takımın özelliklerini didik didik etmelisin, geçen sezon ve bu sezon; her sezon yeniden yapacak bir sistem olmalı").

Her gece: (1) oynadığımız liglerin puan durumu, (2) takımların son maçları, (3) geçen sezonun sonuçları (birkaç geceye yayılır), (4) kalan hakla biten maçların
ilk yarısı, korneri ve kartı. Kaynak SportScore (https://sportscore.com, "Powered by SportScore"); ham veri yayınlanmaz, yalnız çıkarılan özet gösterilir.

Sezon kendiliğinden değişir: puan durumunda oynanan maç sayısı geriye düşünce yeni sezon başlamıştır; o ana dek "bu sezon" olan maçlar "geçen sezon" olur, ondan
eskisi atılır, yeni yükselen takımlar tabloyla gelir. Elle hiçbir şey yapılmaz.

Ne işe yarar (geçmişte sınandı, 26.607 ve 8.910 maç): sezon durumu tek başına güçlü bilgi (maç sonucunu 100'de 49 biliyor, "hep ev sahibi" 43) ama oran 51 biliyor ve
üstüne bir şey katmıyor. Kart ve şutta oranın bilmediğini söylüyor (z 6.8 ve 6.7). O yüzden hesaba girmez; bildirimde ve sayfada takımları tanıtır."""
import json
import math
import os
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KLASOR = Path.home() / "KuponTakim"
DOSYA = KLASOR / "takim.json"
SINIR = 2600      # bir gecede en çok istek (servisin günlük sınırı ~10.000; canlı nöbet en çok 8.000'le sınırlı, gece 2-4 bin kalıyor)
SURE = 45 * 60
GUC_K = 15.0      # takım gücünü lig ortalamasına çeken maç sayısı (aralıkta 2.449 maçta 4-30 arası denendi; %35/40/49/59/72 dediği %35/41/48/63/70 tuttu)
GERI_GUN = 330    # geçen sezonun aranacağı süre
ILK_LIGLER = """english-premier-league english-football-league-championship english-football-league-one english-football-league-two english-national-league
eng-national-league-north eng-national-league-south english-isthmian-premier-league english-southern-football-league english-northern-premier-league turkish-super-league turkish-1-league
spanish-la-liga italian-serie-a italian-serie-b bundesliga french-ligue-1 netherlands-eredivisie portuguese-primeira-liga liga-portugal-2 portuguese-u23-league belgian-pro-league
scottish-premiership scottish-championship scottish-league-two greek-super-league welsh-premier-league albanian-super-league azerbaijan-premier-league
egyptian-premier-league egyptian-division-2 algerian-ligue-professionnelle-1 algerian-ligue-professionnelle-2 the-botola-pro morocco-botola-2 tunisian-professional-league-1
rwandan-national-league ethiopia-premier-league nigeria-premier-league ghana-premier-league senegal-premier-league mali-premiere-division tanzanian-premier-league uganda-premier-league
zambia-super-league gambia-league-first-division sierra-leone-premier-league thai-league-1 thai-league-2 indonesian-super-league indian-super-league australia-a-league
saudi-arabia-division-1 saudi-arabia-division-2 saudi-professional-league united-arab-emirates-adnoc-pro-league united-arab-emirates-division-1-group-a iraq-stars-league
jordan-premier-league bahrain-premier-league bahrain-division-2 oman-professional-league lebanese-premier-league qatari-stars-league iran-pro-league
israel-b-league jamaica-premier-league burkina-faso-division-1 cameroon-elite-one""".split()


def ek(n, tur="de"):
    """Sayının eki: ek(7) -> "7'sinde", ek(4, "i") -> "4'ünü", ek(65, "") -> "65'i"."""
    n = int(n)
    son = {1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}.get(n % 10) or {10: "u", 20: "si", 30: "u", 40: "ı", 50: "si", 60: "ı", 70: "i", 80: "i", 90: "ı"}.get(n % 100) or ("ü" if n % 1000 else "ı")
    if n == 0:
        son = "ı"
    kalin = son[-1] in "ıu"
    return f"{n}'{son}" + {"de": "nda" if kalin else "nde", "i": "n" + son[-1], "": ""}[tur]


def oku():
    try:
        return json.loads(DOSYA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def yaz(D):
    KLASOR.mkdir(parents=True, exist_ok=True)
    gecici = DOSYA.with_suffix(".yeni")
    gecici.write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    gecici.replace(DOSYA)


# --- toplama ---
class Bitti(Exception):
    """Bu gecenin hakkı ya da süresi doldu."""


def alici(spk_al, durum_, sinir=SINIR, sure=SURE):
    """SportScore'a tek tek soran işlev; hak dolunca Bitti. 404 -> None. durum_: canli._SPK (sayaç ve bekleme süresi)."""
    bas, say = time.time(), {"n": 0}

    def al(yol):
        for deneme in range(3):
            if say["n"] >= sinir or time.time() - bas > sure:
                raise Bitti
            bekle = durum_["dur"] - time.time()
            if bekle > 0:
                if bekle > 400 or time.time() + bekle - bas > sure:
                    raise Bitti
                time.sleep(bekle + 1)
            say["n"] += 1
            try:
                return spk_al(yol)
            except Exception as h:
                if getattr(h, "code", 0) in (400, 404):
                    return None
                time.sleep(2)
        return None
    al.say = say
    return al


def tablo_isle(D, slug, y, bugun):
    """Puan durumunu kaydeder; oynanan maç sayısı geriye düştüyse sezon değişmiştir."""
    satir = [[r.get("team_slug"), r.get("team"), *[int(r.get(k) or 0) for k in ("p", "w", "d", "l", "gf", "ga", "pts")], g.get("group") or ""]
             for g in (y or {}).get("tables") or [] for r in g.get("rows") or [] if r.get("team_slug")]
    L = D.setdefault("lig", {}).setdefault(slug, {})
    if not satir:
        L["bos"] = L.get("bos", 0) + 1
        return False
    n = sum(r[2] for r in satir)
    if L.get("n") and n < 0.5 * L["n"] and L.get("s0"):  # yeni sezon: eskisi "geçen sezon" oldu
        L.update(g0=L["s0"], g1=bugun, s0=None, geri={"bitti": True}, eks=None, sezon=L.get("sezon", 0) + 1)
        print(f"Yeni sezon: {slug} ({L['n'] // 2} maç oynanmıştı, tablo {n // 2} maça döndü)")
    L.update(n=n, tab=satir, ad=(y or {}).get("competition") or slug, gor=bugun, bos=0)
    for r in satir:
        D.setdefault("ad", {})[r[0]] = r[1]
    return True


def mac_ekle(D, x):
    """Biten maç: [gün, ev, dep, ev gol, dep gol, lig]. Yeni eklendiyse True."""
    try:
        if x.get("status") != "finished" or x.get("home_score") in (None, "") or not x.get("home_slug") or not x.get("away_slug"):
            return False
        no = str(x["url"]).strip("/").split("/")[-1]
        yeni = no not in D.setdefault("mac", {})
        eski = D["mac"].get(no) or []
        D["mac"][no] = [str(x["time"])[:10], x["home_slug"], x["away_slug"], int(x["home_score"]), int(x["away_score"]), x.get("competition_slug") or "", *eski[6:]]
        for k in ("home", "away"):
            D.setdefault("ad", {}).setdefault(x[f"{k}_slug"], x.get(k) or x[f"{k}_slug"])
        return yeni
    except (KeyError, TypeError, ValueError):
        return False


def sezon_basi(D, slug):
    """Ligin bu sezonunun ilk günü: tabloda yazan maç sayısı kadar geriye sayılır (devre arası ya da yaz tatili varsayımı gerekmez)."""
    L = D["lig"].get(slug) or {}
    gun = sorted((m[0] for m in D.get("mac", {}).values() if m[5] == slug), reverse=True)
    k = L.get("n", 0) // 2
    if not gun or not k:
        return L.get("s0")
    for i in range(1, len(gun)):  # elimizde eksik maç varsa geçen sezona taşmasın: 40 günlük boşluk sezon arasıdır (sayının en az yarısı bulunduysa)
        if i >= k or i >= 0.5 * k and (date.fromisoformat(gun[i - 1]) - date.fromisoformat(gun[i])).days >= 40:
            return gun[i - 1]
    return gun[-1]


def ayrinti(m):
    """Maç ayrıntısı -> [ilk yarı ev, dep, korner ev, dep, sarı ev, dep, kırmızı ev, dep, [gol dakikaları: ev artı, dep eksi]]; bilinmeyen None."""
    y = {str(z.get("label")).strip().lower(): (z.get("home"), z.get("away")) for z in (m or {}).get("stats") or []}
    olay = [(str(z.get("type")).lower(), z.get("side"), z.get("time")) for z in (m or {}).get("incidents") or []]

    def cift(ad):
        v = y.get(ad)
        try:
            return [int(float(v[0])), int(float(v[1]))]
        except (TypeError, ValueError, IndexError):
            return [None, None]
    gol = [int(t) * (1 if s == "home" else -1) for a, s, t in olay if "goal" in a and "disallow" not in a and "cancel" not in a and str(t or "").isdigit() and s in ("home", "away")]
    sari, kir = cift("yellow cards"), cift("red cards")
    if kir == [None, None] and sari != [None, None]:
        kir = [0, 0]
    return [(m or {}).get("home_ht_score"), (m or {}).get("away_ht_score"), *cift("corners"), *sari, *kir, gol]


def topla(D, al, ligler, bugun=None):
    """Bir gecelik iş. Önce tablolar, sonra dünün sonuçları, eksik takımlar, geçen sezon, en son ayrıntılar. Hak bitince kaldığı yerden ertesi gece sürer."""
    bugun = bugun or f"{datetime.now(timezone.utc):%Y-%m-%d}"
    gun = lambda n, t=None: f"{date.fromisoformat(t or bugun) - timedelta(days=n):%Y-%m-%d}"
    ozet = defaultdict(int)
    try:
        for s in ligler:
            if (D.get("lig", {}).get(s) or {}).get("bos", 0) >= 5 or (D.get("lig", {}).get(s) or {}).get("gor") == bugun:
                continue  # beş gece üst üste tablosu yok (kupa, genç ligi): bir daha sorulmaz
            ozet["tablo"] += tablo_isle(D, s, al(f"/api/v1/standings/?sport=football&slug={s}"), bugun)
        acik = [s for s in ligler if (D["lig"].get(s) or {}).get("tab")]
        for s in acik:  # son sorulan günden bu yana biten maçlar
            L = D["lig"][s]
            for g in range(min(10, (date.fromisoformat(bugun) - date.fromisoformat(L.get("gunluk") or gun(3))).days), -1, -1):
                y = al(f"/api/v1/fixtures/?sport=football&status=finished&limit=200&date={gun(g)}&competition={s}")
                ozet["yeni maç"] += sum(mac_ekle(D, x) for x in (y or {}).get("matches") or [])
            L["gunluk"] = bugun
        D["fik"] = [x for x in D.get("fik", []) if x[0] >= time.time() - 6 * 3600]
        for s in acik:  # bugünün ve yarının maçları
            if D["lig"][s].get("fikg") == bugun:
                continue
            D["fik"] = [x for x in D["fik"] if x[3] != s]
            for g in (0, 1):
                for x in (al(f"/api/v1/fixtures/?sport=football&status=upcoming&limit=200&date={gun(-g)}&competition={s}") or {}).get("matches") or []:
                    try:
                        D["fik"].append([int(datetime.fromisoformat(str(x["time"]).replace("Z", "+00:00")).timestamp()), x["home_slug"], x["away_slug"], s])
                        ozet["yaklaşan maç"] += 1
                    except (KeyError, TypeError, ValueError):
                        continue
            D["lig"][s]["fikg"] = bugun
        for s in acik:  # tabloda yazan maç sayısı elimizdekinden çoksa takımların son maçları
            L = D["lig"][s]
            if L.get("takim") == L.get("sezon", 0) and L.get("s0"):
                continue
            for r in L["tab"]:
                if D.setdefault("tk", {}).get(r[0]) == L.get("sezon", 0):
                    continue
                y = al(f"/api/v1/team/?sport=football&slug={r[0]}&limit=30")
                ozet["yeni maç"] += sum(mac_ekle(D, x) for x in (y or {}).get("matches") or [])
                D["tk"][r[0]] = L.get("sezon", 0)
                ozet["takım"] += 1
            L["takim"] = L.get("sezon", 0)
            L["s0"] = sezon_basi(D, s)
        for s in acik:
            D["lig"][s]["s0"] = sezon_basi(D, s) or D["lig"][s].get("s0")
        def gunleri(s, pay=0.93):
            """Haftanın bu ligde maçların en az %93'ünün oynandığı günleri."""
            hf = defaultdict(int)
            for m in D["mac"].values():
                if m[5] == s:
                    hf[date.fromisoformat(m[0]).weekday()] += 1
            v = []
            for w in sorted(hf, key=lambda w: -hf[w]):
                if sum(hf[z] for z in v) < pay * sum(hf.values()):
                    v.append(w)
            return v

        def sor(s, g):
            y = (al(f"/api/v1/fixtures/?sport=football&status=finished&limit=200&date={g}&competition={s}") or {}).get("matches") or []
            return len(y), sum(mac_ekle(D, x) for x in y)

        for s in acik:  # bu sezonun eksik maçları (takım listesi en çok son 15 maçı veriyor): önce geriye doğru, sonra aradaki boşluklar
            L = D["lig"][s]
            if not L.get("s0") or L.get("tam") == L.get("sezon", 0):
                continue
            k = L.get("n", 0) // 2
            elde = lambda: sum(m[5] == s and m[0] >= L["s0"] for m in D["mac"].values())
            E = L.get("eks") or {"son": L["s0"], "bos": 0, "yon": -1}
            L["eks"] = E
            gl = gunleri(s)
            while elde() < 0.97 * k:
                if E["yon"] < 0 and E["bos"] >= 14:
                    E.update(yon=1, son=L["s0"])
                E["son"] = gun(-E["yon"], E["son"])
                if E["son"] >= bugun:
                    break
                if date.fromisoformat(E["son"]).weekday() not in gl:
                    continue
                n_, y_ = sor(s, E["son"])
                ozet["yeni maç"] += y_
                E["bos"] = 0 if n_ else E["bos"] + 1
                if y_:
                    L["s0"] = sezon_basi(D, s)
            L["s0"] = sezon_basi(D, s)
            L["tam"] = L.get("sezon", 0)
            L.pop("eks", None)
        for s in acik:  # geçen sezon: haftanın bu ligde maç oynanan günleri, yeniden eskiye
            L = D["lig"][s]
            if not L.get("s0") or (L.get("geri") or {}).get("bitti"):
                continue
            G = L.get("geri") or {"son": L["s0"], "bos": 0, "n": 0, "basla": L["s0"]}
            L["geri"] = G
            gunler = gunleri(s)
            while True:
                G["son"] = gun(1, G["son"])
                if (date.fromisoformat(G["basla"]) - date.fromisoformat(G["son"])).days > GERI_GUN + 90 or G["n"] and G["bos"] >= 14:
                    G["bitti"] = True  # sezonun başına gelindi (elli güne yakın maç yok) ya da süre doldu
                    L.setdefault("g0", None)
                    eski = [m[0] for m in D["mac"].values() if m[5] == s and m[0] < L["s0"]]
                    L["g0"], L["g1"] = (min(eski), L["s0"]) if eski else (None, None)
                    ozet["geçen sezonu biten lig"] += 1
                    break
                if date.fromisoformat(G["son"]).weekday() not in gunler:
                    continue
                n_, y_ = sor(s, G["son"])
                ozet["geçen sezon maçı"] += y_
                G["bos"], G["n"] = 0 if n_ else G["bos"] + 1, G["n"] + n_
        sira = {s: i for i, s in enumerate(acik)}
        for no, m in sorted(D["mac"].items(), key=lambda z: (sira.get(z[1][5], 999), z[1][0]), reverse=False):  # kalan hakla ayrıntılar, çok oynadığımız ligden başlayarak
            if len(m) > 6 or m[5] not in sira or m[0] < (D["lig"][m[5]].get("s0") or "9"):
                continue
            y = al(f"/api/widget/match/?sport=football&id={no}")
            m.append(ayrinti((y or {}).get("match")))
            ozet["ayrıntı"] += 1
    except Bitti:
        ozet["hak doldu"] = 1
    alt = gun(800)
    D["mac"] = {k: m for k, m in D.get("mac", {}).items() if m[0] >= max(alt, (D.get("lig", {}).get(m[5]) or {}).get("g0") or alt)}
    D["t"] = time.time()
    return dict(ozet)


# --- dosya: iki sezonun özeti ---
_DIZIN = {}


def dizin(D):
    """takım -> maçları (eskiden yeniye); her kayıt için bir kez kurulur."""
    if _DIZIN.get("no") != (id(D), D.get("t")):
        v = defaultdict(list)
        for m in sorted(D.get("mac", {}).values(), key=lambda m: m[0]):
            v[m[1]].append(m)
            v[m[2]].append(m)
        _DIZIN.update(no=(id(D), D.get("t")), v=v)
    return _DIZIN["v"]


def donem(maclar, tk):
    """Bir takımın verilen maçlardaki özeti."""
    n = len(maclar)
    if not n:
        return None
    g = [((m[3], m[4]) if m[1] == tk else (m[4], m[3])) for m in maclar]
    say = lambda v: [sum(a > b for a, b in v), sum(a == b for a, b in v), sum(a < b for a, b in v)]
    ev, dis = [x for x, m in zip(g, maclar) if m[1] == tk], [x for x, m in zip(g, maclar) if m[2] == tk]
    ort = lambda v, i: round(sum(x[i] for x in v) / len(v), 2) if v else None
    r = {"n": n, "gbm": say(g), "at": ort(g, 0), "ye": ort(g, 1), "ev": [len(ev), *say(ev), ort(ev, 0), ort(ev, 1)], "dis": [len(dis), *say(dis), ort(dis, 0), ort(dis, 1)],
         "ust": sum(a + b > 2 for a, b in g), "kg": sum(a > 0 and b > 0 for a, b in g), "yemedi": sum(b == 0 for _, b in g), "atamadi": sum(a == 0 for a, _ in g)}
    ek = [(m[6], m[1] == tk, x) for m, x in zip(maclar, g) if len(m) > 6 and m[6]]
    iy = [((e[0], e[1]) if i else (e[1], e[0]), x) for e, i, x in ek if e[0] is not None and e[1] is not None]
    if len(iy) >= 4:
        on, ge = [x for y, x in iy if y[0] > y[1]], [x for y, x in iy if y[0] < y[1]]
        r["iy"] = [len(iy), round(sum(y[0] for y, _ in iy) / len(iy), 2), round(sum(y[1] for y, _ in iy) / len(iy), 2), len(on), sum(a > b for a, b in on), len(ge), sum(a >= b for a, b in ge)]
    kr = [((e[4], e[5]) if i else (e[5], e[4])) for e, i, _ in ek if e[4] is not None and e[5] is not None]
    if len(kr) >= 4:
        r["sari"] = [len(kr), round(sum(a for a, _ in kr) / len(kr), 1), round(sum(b for _, b in kr) / len(kr), 1)]
    ko = [((e[2], e[3]) if i else (e[3], e[2])) for e, i, _ in ek if e[2] is not None and e[3] is not None]
    if len(ko) >= 4:
        r["korner"] = [len(ko), round(sum(a for a, _ in ko) / len(ko), 1), round(sum(b for _, b in ko) / len(ko), 1)]
    gec = [(sum(1 for z in e[8] if (z > 0) == i and abs(z) > 75), sum(1 for z in e[8] if (z > 0) != i and abs(z) > 75)) for e, i, _ in ek if len(e) > 8]
    if len(gec) >= 6:
        r["gec"] = [len(gec), sum(a for a, _ in gec), sum(b for _, b in gec)]
    return r


def dosya(D, tk, tarih=None):
    """{"ad", "lig", "sira": [yer, takım sayısı], "bu": dönem, "gecen": dönem, "son5": "GGBMG", "seri": [...]}; bu sezon üç maçı yoksa None. tarih: yalnız ondan önceki maçlar (sınama)."""
    M = [m for m in dizin(D).get(tk, []) if tarih is None or m[0] < tarih]
    if not M:
        return None
    lig = next((s for s, L in D.get("lig", {}).items() if any(r[0] == tk for r in L.get("tab") or []) and any(m[5] == s for m in M)), None)
    if not lig:
        return None
    L = D["lig"][lig]
    s0 = L.get("s0") or "9999"
    LM = [m for m in M if m[5] == lig]
    bu = [m for m in LM if m[0] >= s0]
    if len(bu) < 3:
        return None
    grup = next(r[9] for r in L["tab"] if r[0] == tk)
    T = sorted((r for r in L["tab"] if r[9] == grup), key=lambda r: (-r[8], -(r[6] - r[7]), -r[6]))
    h = ["G" if (m[3] > m[4]) == (m[1] == tk) and m[3] != m[4] else "B" if m[3] == m[4] else "M" for m in bu]
    seri = []
    for ad, iyi in (("yenilmedi", "GB"), ("kazanamadı", "BM"), ("kazandı", "G"), ("kaybetti", "M")):
        k = 0
        while k < len(h) and h[-1 - k] in iyi:
            k += 1
        if k >= (4 if len(iyi) == 2 else 3):
            seri.append([ad, k])
    return {"ad": D.get("ad", {}).get(tk) or tk, "lig": L.get("ad") or lig, "slug": lig, "sira": [[r[0] for r in T].index(tk) + 1, len(T)] if tarih is None else None, "bu": donem(bu, tk),
            "gecen": donem([m for m in M if L.get("g0") and L["g0"] <= m[0] < s0 and m[5] not in ("",)], tk) if L.get("g0") else None, "son5": "".join(h[-5:]), "seri": seri[:2]}


def lig_ort(D, slug, tarih=None):
    s0 = (D["lig"].get(slug) or {}).get("s0") or "9999"
    v = [m for m in D["mac"].values() if m[5] == slug and m[0] >= s0 and (tarih is None or m[0] < tarih)]
    return (sum(m[3] for m in v) / len(v), sum(m[4] for m in v) / len(v), len(v)) if len(v) >= 20 else None


def tahmin(D, ev, dep, tarih=None):
    """İki dosyadan beklenen goller ve ihtimaller: ev sahibinin içerideki hücumu x konuğun dışarıdaki savunması; geçen sezon yarı ağırlıkta, az maç ortalamaya çekilir."""
    A, B = dosya(D, ev, tarih), dosya(D, dep, tarih)
    if not A or not B or A["slug"] != B["slug"]:
        return None
    o = lig_ort(D, A["slug"], tarih)
    if not o or min(o[:2]) <= 0:
        return None
    genel = (o[0] + o[1]) / 2

    def guc(X, yer, i):
        """i: 0 attığı, 1 yediği; lig ortalamasına oranı."""
        taban = o[0] if (yer == "ev") == (i == 0) else o[1]
        t = n = 0.0
        for d_, w in ((X["bu"], 1.0), (X["gecen"], 0.5)):
            if d_:
                q = d_[yer]
                if q[0]:
                    t, n = t + w * q[0] * q[4 + i] / taban, n + w * q[0]
                t, n = t + w * 0.6 * d_["n"] * d_["at" if i == 0 else "ye"] / genel, n + w * 0.6 * d_["n"]
        return (t + GUC_K) / (n + GUC_K)
    lh, la = o[0] * guc(A, "ev", 0) * guc(B, "dis", 1), o[1] * guc(B, "dis", 0) * guc(A, "ev", 1)
    z = ((o[0] + o[1]) / (lh + la)) ** 0.35  # toplam gol taraf farkından daha belirsiz: ortalamaya biraz daha çekilir
    lh, la = lh * z, la * z
    p = lambda k, l: math.exp(-l) * l ** k / math.factorial(k)
    J = [[p(i, lh) * p(j, la) for j in range(10)] for i in range(10)]
    top = sum(map(sum, J))
    f = lambda k: sum(J[i][j] for i in range(10) for j in range(10) if k(i, j)) / top
    return {"gol": [round(lh, 2), round(la, 2)], "1": f(lambda i, j: i > j), "0": f(lambda i, j: i == j), "2": f(lambda i, j: i < j), "ust": f(lambda i, j: i + j > 2), "kg": f(lambda i, j: i and j), "ev": A, "dep": B}


# --- yorum: iki dosyayı birbirine bağlar ---
def _huy(X):
    b, v = X["bu"], []
    yz = lambda a, n: round(100 * a / n)
    if b["n"] >= 6:
        if yz(b["ust"], b["n"]) >= 65:
            v.append(("gollü", f"maçlarının %{ek(yz(b['ust'], b['n']), '')} 2.5 üst"))
        elif yz(b["ust"], b["n"]) <= 32:
            v.append(("kısır", f"maçlarının yalnız %{ek(yz(b['ust'], b['n']), '')} 2.5 üst"))
        if yz(b["atamadi"], b["n"]) >= 40:
            v.append(("golsüz", f"{b['n']} maçın {ek(b['atamadi'])} gol atamadı"))
        if yz(b["yemedi"], b["n"]) >= 45:
            v.append(("duvar", f"{b['n']} maçın {ek(b['yemedi'])} gol yemedi"))
    return v


def yorum(D, ev, dep, tarih=None):
    """{"cumle": [...], "gorus": "...", "karsi": "...", "p": tahmin}. Önce taban sıklık, sonra eşleşme, sonra karşı görüş (iyi tahmincilerin sırası)."""
    t = tahmin(D, ev, dep, tarih)
    if not t:
        return None
    A, B, c_ = t["ev"], t["dep"], []
    E, K = A["bu"]["ev"], B["bu"]["dis"]
    kisa = lambda q: f"{q[1]}G {q[2]}B {q[3]}M"
    if E[0] and K[0]:
        c_.append(f"{A['ad']} evinde {kisa(E)} (maç başı {E[4]:.1f} atıyor, {E[5]:.1f} yiyor); {B['ad']} deplasmanda {kisa(K)} ({K[4]:.1f} atıyor, {K[5]:.1f} yiyor).")
    lo = lig_ort(D, A["slug"], tarih)
    if E[0] >= 4 and K[0] >= 4:
        guclu_h, zayif_s = E[4] >= 1.25 * lo[0], K[5] >= 1.25 * lo[0]
        if guclu_h and zayif_s:
            c_.append(f"Eşleşme ev sahibinden yana: {A['ad']} evinde lig ortalamasının üstünde atıyor, {B['ad']} dışarıda ortalamanın üstünde yiyor.")
        elif E[4] <= 0.8 * lo[0] and K[5] <= 0.8 * lo[0]:
            c_.append(f"{A['ad']} evinde az atıyor, {B['ad']} dışarıda az yiyor: ev sahibinin golü zor.")
        if K[4] >= 1.25 * lo[1] and E[5] >= 1.25 * lo[1]:
            c_.append(f"Lig ortalamasına göre {B['ad']} deplasmanda iyi atıyor, {A['ad']} evinde çok yiyor: konuk gol bulabilir.")
        elif K[4] <= 0.75 * lo[1] and E[5] <= 0.8 * lo[1]:
            c_.append(f"{B['ad']} dışarıda az atıyor, {A['ad']} evinde az yiyor: konuğun golü zor.")
    for X in (A, B):
        hu = _huy(X)
        if hu:
            c_.append(f"{X['ad']}: {hu[0][1]}.")
        if X["seri"] and X["seri"][0][1] >= 5:
            c_.append(f"{X['ad']} son {X['seri'][0][1]} lig maçında {X['seri'][0][0]}." if X["seri"][0][0] in ("yenilmedi", "kazanamadı") else f"{X['ad']} üst üste {X['seri'][0][1]} maç {X['seri'][0][0]}.")
        iy = X["bu"].get("iy")
        if iy and iy[3] >= 4 and (iy[4] / iy[3] >= 0.9 or iy[4] / iy[3] <= 0.5):
            c_.append(f"{X['ad']} ilk yarıyı önde kapattığı {iy[3]} maçın {ek(iy[4], 'i')} kazandı.")
        if iy and iy[5] >= 4 and iy[6] / iy[5] >= 0.45:
            c_.append(f"{X['ad']} ilk yarıyı geride kapattığı {iy[5]} maçın {ek(iy[6])} puan aldı: geriden gelebiliyor.")
    if A["bu"].get("sari") and B["bu"].get("sari"):
        s = A["bu"]["sari"], B["bu"]["sari"]
        c_.append(f"Kart: {A['ad']} maçlarında ortalama {s[0][1] + s[0][2]:.1f}, {B['ad']} maçlarında {s[1][1] + s[1][2]:.1f} sarı çıkıyor.")
    if A["gecen"] and A["gecen"]["n"] >= 10 and abs(sum(A["gecen"]["gbm"][:1]) / A["gecen"]["n"] - A["bu"]["gbm"][0] / A["bu"]["n"]) >= 0.2:
        yon = "daha iyi" if A["bu"]["gbm"][0] / A["bu"]["n"] > A["gecen"]["gbm"][0] / A["gecen"]["n"] else "daha kötü"
        c_.append(f"{A['ad']} geçen sezona göre {yon} (geçen sezon {A['gecen']['n']} maçta {A['gecen']['gbm'][0]} galibiyet).")
    sec = max((("1", f"{A['ad']} kazanır"), ("0", "beraberlik"), ("2", f"{B['ad']} kazanır")), key=lambda z: t[z[0]])
    gol = ("2.5 üst", t["ust"]) if t["ust"] >= 0.5 else ("2.5 alt", 1 - t["ust"])
    gorus = f"{sec[1]} (%{100 * t[sec[0]]:.0f}), {gol[0]} (%{100 * gol[1]:.0f}), beklenen gol {t['gol'][0]:.1f}-{t['gol'][1]:.1f}"
    karsi = f"Tutmama ihtimali %{100 * (1 - t[sec[0]]):.0f}" + ("; iki takım birbirine yakın" if t[sec[0]] < 0.42 else "")
    if min(A["bu"]["n"], B["bu"]["n"]) < 8:
        karsi += f"; bu sezon az maç var ({min(A['bu']['n'], B['bu']['n'])}), dikkatli oku"
    return {"cumle": c_, "gorus": gorus, "karsi": karsi, "p": {k: round(t[k], 3) for k in ("1", "0", "2", "ust", "kg")}, "gol": t["gol"]}


def karne(D, gun=14, bugun=None):
    """Son günlerin maçlarında, yalnız o günden önceki maçlara bakılarak yapılan görüşlerin tutması."""
    bugun = bugun or f"{datetime.now(timezone.utc):%Y-%m-%d}"
    alt = f"{date.fromisoformat(bugun) - timedelta(days=gun):%Y-%m-%d}"
    n = ms = ev = ust = 0
    for m in list(D.get("mac", {}).values()):
        if not alt <= m[0] < bugun or not (D.get("lig", {}).get(m[5]) or {}).get("s0"):
            continue
        t = tahmin(D, m[1], m[2], m[0])
        if not t:
            continue
        son = "1" if m[3] > m[4] else "0" if m[3] == m[4] else "2"
        n, ms, ev, ust = n + 1, ms + (max("102", key=lambda k: t[k]) == son), ev + (son == "1"), ust + ((t["ust"] >= 0.5) == (m[3] + m[4] > 2))
    return {"n": n, "ms": ms, "ev": ev, "ust": ust}


def bildirim_satiri(D, ev, dep):
    """Canlı bildirime eklenen kısa takım yorumu; dosya yoksa boş."""
    y = yorum(D, ev, dep)
    if not y:
        return ""
    return "Takımlar: " + " ".join(y["cumle"][:3]) + f" Maç önü görüşüm: {y['gorus']}."


def sayfa(D, simdi, tr):
    """Sitedeki "Takımlar" sekmesi: bugünün ve yarının maçlarında iki takımı bağlayan yorum, altında liglerin iki sezonluk takım tablosu."""
    import html
    e = html.escape
    if not D.get("lig"):
        return "<section><h2>Takım dosyaları</h2><p>Dosyalar bu gece ilk kez toplanacak.</p></section>"
    k = karne(D)
    top = [f"<section><h2>Takım dosyaları</h2><p>Oynadığımız liglerin her takımı: bu sezon ve geçen sezon. Her gece yenilenir, sezon değişince kendini yeniden kurar.</p>"]
    if k["n"] >= 30:
        top.append(f"<div class='karne'><p><b>Yorumlarımın karnesi (son 14 gün)</b></p><ul><li>{k['n']} maçta maç sonucu <b>%{100 * k['ms'] / k['n']:.0f}</b> tuttu (hep ev sahibi deseydim %{100 * k['ev'] / k['n']:.0f})</li>"
                   f"<li>2.5 alt/üst <b>%{100 * k['ust'] / k['n']:.0f}</b></li></ul><p>Oranlar bu bilgilerin çoğunu zaten biliyor: maç sonucunda oran 100'de 51, bu yorum 49 biliyor. O yüzden kupon seçmez; maçı tanıman için.</p></div>")
    lig = defaultdict(list)
    for t, a, b, s in sorted(D.get("fik", [])):
        if t >= simdi.timestamp() - 3 * 3600:
            y = yorum(D, a, b)
            if y:
                lig[s].append((t, a, b, y))
    ad = lambda q: e(D.get("ad", {}).get(q) or q)
    bugun = f"{simdi:%d.%m}"
    for s in sorted(lig, key=lambda s: (-len(lig[s]), s)):
        ic = []
        for t, a, b, y in lig[s]:
            z = datetime.fromtimestamp(t, tr)
            ic.append(f"<details><summary>{z:%H:%M}{'' if format(z, '%d.%m') == bugun else ' yarın'} · {ad(a)} - {ad(b)}</summary><div class='karne'><p><b>Görüşüm:</b> {e(y['gorus'])}</p><p><small><b>Karşı görüş:</b> {e(y['karsi'])}.</small></p>"
                      + "".join(f"<p>{e(c)}</p>" for c in y["cumle"]) + "</div></details>")
        top.append(f"<p><b>{e(D['lig'][s].get('ad') or s)}</b></p>" + "".join(ic))
    if not lig:
        top.append("<p>Bugün ve yarın bu liglerde dosyası hazır maç yok.</p>")
    top.append("</section><section><h2>Liglerin takım tablosu</h2>")
    onde = [s for s in lig] + [s for s in D["lig"] if s not in lig and D["lig"][s].get("tab")]
    for s in onde[:60]:
        sat = []
        for r in sorted(D["lig"][s].get("tab") or [], key=lambda r: (r[9], -r[8], -(r[6] - r[7])))[:40]:
            X = dosya(D, r[0])
            if not X:
                continue
            b, g = X["bu"], X["gecen"]
            gb = lambda q: f"{q[1]}-{q[2]}-{q[3]}" if q[0] else "–"
            gs = lambda q: f"{q['gbm'][0]}-{q['gbm'][1]}-{q['gbm'][2]} ({q['at']:.1f} / {q['ye']:.1f})" if q else "toplanıyor"
            sat.append(f"<tr><td>{e(X['ad'])}</td><td>{b['gbm'][0]}-{b['gbm'][1]}-{b['gbm'][2]}</td><td>{b['at']:.1f} / {b['ye']:.1f}</td><td>{gb(b['ev'])}</td><td>{gb(b['dis'])}</td><td>%{100 * b['ust'] / b['n']:.0f}</td><td>%{100 * b['kg'] / b['n']:.0f}</td>"
                       f"<td>{X['son5']}</td><td>{gs(g)}</td></tr>")
        if sat:
            top.append(f"<details><summary>{e(D['lig'][s].get('ad') or s)} ({len(sat)} takım)</summary><div class='kaydir'><table><thead><tr><th>Takım</th><th>G-B-M</th><th>Attığı / yediği</th><th>Evinde</th><th>Deplasmanda</th><th>2.5 üst</th><th>KG var</th>"
                       f"<th>Son 5</th><th>Geçen sezon</th></tr></thead><tbody>{''.join(sat)}</tbody></table></div></details>")
    top.append("<p><small>Veri: <a href='https://sportscore.com' rel='nofollow noopener' target='_blank'>Powered by SportScore</a></small></p></section>")
    return "".join(top)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    import canli
    canli.SPK_ARA = 0.55
    D = oku()
    gun_ = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and D.get("gece") == gun_:
        print("Bu gece zaten toplandı")  # ikinci zamanlayıcı yalnız ilki atlanırsa çalışır; servisin günlük hakkı canlı nöbete kalsın
        sys.exit(0)
    D["gece"] = gun_
    try:
        ek_ = json.loads((Path.home() / "KuponCanli" / "canli.json").read_text(encoding="utf-8")).get("spk_slug") or {}
    except (OSError, ValueError):
        ek_ = {}
    ligler = list(dict.fromkeys([s for s, _ in sorted(ek_.items(), key=lambda z: -z[1][0])] + ILK_LIGLER))  # en çok oynadığımız lig önce
    al = alici(canli.spk_al, canli._SPK, sinir=int(os.environ.get("TAKIM_SINIR") or SINIR))
    o = topla(D, al, ligler)
    yaz(D)
    L = D.get("lig", {})
    print("Takım dosyaları:", o, f"| istek {al.say['n']}, lig {sum(bool(x.get('tab')) for x in L.values())}, takım {len(D.get('tk', {}))}, maç {len(D.get('mac', {}))}, "
          f"geçen sezonu tamam lig {sum(bool((x.get('geri') or {}).get('bitti')) for x in L.values())}, ayrıntılı maç {sum(len(m) > 6 for m in D['mac'].values())}, dosya {DOSYA.stat().st_size // 1024} KB")
