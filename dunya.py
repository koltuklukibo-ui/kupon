"""Dünya defteri (29.12, kullanıcı: "verileri nasıl çekebilirsin daha fazla"): İddaa'nın açmadıkları dahil SportScore'daki bütün canlı maçlardan beş anda
sayılar ve yabancı şirketlerin canlı oranı, maç bitince sonuç. İddaa'nın canlıya açtığı maç günde 50-90; bununla aynı soruya ("maçtaki şut, atak, bizim hesap
canlı oranın bilmediği bir şey söylüyor mu") birkaç kat hızlı yanıt çıkar. Karara girmez, yalnız kayıt. Ham veri yayınlanmaz (SportScore şartı 5)."""
import json
import time

DILIM = (22, 38, 52, 66, 80)  # her maçtan en çok beş an
GUN = 60
TUR_HAKKI = 8                 # turda en çok istek; öneri maçlarının okuması bitince, artan hakla


def dilim(dk):
    return sum(dk >= x for x in DILIM)


def dakika(m, an=None):
    """Maçın dakikası; devre arası ve bilinmeyen None."""
    s = str((m or {}).get("live_minute") or "").replace("'", "").split("+")[0].strip()
    return int(s) if s.isdigit() and 0 < int(s) <= 130 else None


def _oran(m, sirket="pinnacle"):
    """Bir şirketin ham canlı oranı: [1, 0, 2, çizgi, üst, alt]; yoksa None (eksik parça None)."""
    y = [None] * 6
    for mk in ((m or {}).get("odds") or {}).get("markets") or []:
        for r in mk.get("rows") or []:
            if str(r.get("company")).lower() != sirket:
                continue
            if mk.get("key") == "1x2":
                y[:3] = [r.get(k) for k in ("home", "draw", "away")]
            elif mk.get("key") == "ou" and y[3] is None:
                y[3:] = [r.get("line"), r.get("over"), r.get("under")]
    return y if any(z is not None for z in y) else None


def pz_kisa(pz):
    return [*pz["ms"], *(pz["ou"] or [None, None]), pz["n"]] if pz else None


def olaylar(m, tur):
    """[[dakika, 0 ev / 1 dep]]: tur "gol" ya da "kirmizi"."""
    v = []
    for z in m.get("incidents") or []:
        t = str(z.get("type")).lower()
        uygun = ("goal" in t and "miss" not in t and "cancel" not in t and "disallow" not in t) if tur == "gol" else ("red" in t or "second yellow" in t)
        if uygun and z.get("side") in ("home", "away") and str(z.get("time")).isdigit():
            v.append([int(z["time"]), int(z["side"] == "away")])
    return sorted(v)


def skor(m):
    try:
        return [int(m["home_score"]), int(m["away_score"])]
    except (KeyError, TypeError, ValueError):
        return None


def an_yaz(D, no, lig, m, sayi, pz, t=None):
    """Okunan canlı ayrıntıdan, yeni bir dilime girildiyse tek an: [dk, ev gol, dep gol, sut, isabet, korner, atak, kart, yabancı oran, Pinnacle ham]."""
    dk, sk = dakika(m), skor(m or {})
    if dk is None or sk is None or not dilim(dk) or dk > 88 or str(m.get("status")) != "live":
        return False
    x = D.setdefault(no, {"l": lig, "a": [m.get("home"), m.get("away")], "t": round(t or time.time()), "s": []})
    if x.get("son") or x["s"] and dilim(x["s"][-1][0]) >= dilim(dk):
        return False
    s = sayi or {}
    x["s"].append([dk, *sk, s.get("sut"), s.get("isabet"), s.get("korner"), s.get("atak"), s.get("kart"), pz_kisa(pz), _oran(m)])
    x["g"] = round(t or time.time())
    return True


def bitir(D, no, m, sayi, pz):
    """Biten maçın sonucu, devre skoru, gol ve kırmızı kart dakikaları, maç öncesi oranı (bitince ayrıntıda maç öncesi oran duruyor)."""
    x, sk = D.get(no), skor(m or {})
    if x is None or not m or str(m.get("status")) != "finished" or sk is None:
        return False
    try:
        dv = [int(m["home_ht_score"]), int(m["away_ht_score"])]
    except (KeyError, TypeError, ValueError):
        dv = None
    x.update(son=sk, dv=dv, gol=olaylar(m, "gol"), kr=olaylar(m, "kirmizi"), on=pz_kisa(pz), tam=[(sayi or {}).get(k) for k in ("sut", "isabet", "korner", "atak", "kart")])
    return True


def sira(D, liste, okunan, an):
    """Bu turda okunacak maçlar: önce dilimi geçmek üzere olan canlılar, sonra listeden düşmüş (bitmiş olması beklenen) olanlar. liste: spk_liste; okunan:
    no -> son okuma anı (öneri maçları zaten sık okunuyor)."""
    v, canli = [], {z["id"] for z in liste}
    for z in liste:
        dk = (an - z["bas"]) / 60
        dk = dk if dk <= 47 else 46 if dk <= 62 else dk - 16  # yaklaşık; kesin dakika ayrıntıdan gelir
        if dk < DILIM[0] or dk > 90 or an - okunan.get(z["id"], 0) < 240:
            continue
        s = (D.get(z["id"]) or {}).get("s") or []
        if not s or dilim(s[-1][0]) < dilim(dk):
            v.append((0, -dk, z["id"], z["lig"]))
    for no, x in D.items():
        if not x.get("son") and no not in canli and an - x.get("g", x["t"]) > 900 and an - x["t"] < 3 * 86400 and x.get("d", 0) < 6 and an - x.get("b", 0) > 1500:
            v.append((1, x["t"], no, x["l"]))
    return [(no, lig) for _, _, no, lig in sorted(v)[:TUR_HAKKI]]


def oku(dosya):
    try:
        return json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        return {}


def yaz(dosya, D, an):
    """Sonucu 3 günde gelmeyenler ve GUN'den eskiler atılır."""
    for no in [no for no, x in D.items() if x["t"] < an - (GUN if x.get("son") else 3) * 86400]:
        del D[no]
    dosya.write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def ozet(D):
    b = [x for x in D.values() if x.get("son")]
    return (f"{len(D)} maç, sonucu gelen {len(b)}, {len({x['l'] for x in D.values()})} lig; an {sum(len(x['s']) for x in D.values())}, şutu olan "
            f"{sum(bool(s[3]) for x in D.values() for s in x['s'])}, yabancı oranı olan {sum(bool(s[8]) for x in D.values() for s in x['s'])}")
