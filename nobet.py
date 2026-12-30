"""Oran nöbeti: GitHub sunucusunda 15 dakikada bir çalışır.

İddaa bültenindeki her seçenek, Pinnacle'ın (en isabetli bahis şirketi) o andaki oranından payı ayıklanmış gerçek
ihtimalle karşılaştırılır. İddaa oranı × gerçek ihtimal 1.03'ü geçerse İddaa ya piyasanın gerisinde kalmıştır ya da
cömert fiyat vermiştir: telefona bildirim gider. Her karşılaştırma kaydedilir; bildirilen bahislerin maç başındaki
(kapanış) değeri de saklanır, böylece uyarıların gerçekten değerli olup olmadığı ölçülür.
Anahtarlar yalnız ortam değişkeninden okunur; kayda ve günlüğe yazılmaz."""
import gzip
import itertools
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

import arsiv
import saglam

KOK = Path(__file__).resolve().parent
_y = SourceFileLoader("kupon_uygulamasi", str(KOK / "KuponUygulamasi.pyw"))
u = module_from_spec(spec_from_loader("kupon_uygulamasi", _y))
_y.exec_module(u)

KLASOR = Path(os.environ.get("NOBET_KLASOR") or (Path.home() / "KuponNobet"))
ESIK = 1.03         # bildirim eşiği: İddaa oranı × Pinnacle adil ihtimali
YAKIN = 0.97        # günlükte "yakın" sayılanlar
PINN_GUNLUK = 60    # nöbetin günlük PinnWire isteği sınırı (ana çalışma ayrıca ~20 kullanır; ücretsiz sınır 100)
PINN_TAZE = 4 * 60  # bu kadar saniyeden yeni tahta yeniden istenmez
PINN_DUZ = 20       # isteklerin bu kadarı güne eşit yayılır, kalanı maçların ilk 11 saatlerine
TUR_ARASI = 270     # bir çalışmada turlar arası (sn)
ADLAR = {"1_1": "Maç sonucu", "2_92": "Çifte şans", "2_101": "", "2_60": "İlk yarı", "2_88": "İlk yarı sonucu",
         "2_77": "İlk yarı çifte şans", "2_36": "İkinci yarı sonucu", "2_603": "Ev sahibi", "2_604": "Deplasman",
         "2_722": "İlk yarı ev sahibi", "2_723": "İlk yarı deplasman", "2_48": "Korner", "2_49": "İlk yarı korner",
         "2_89": "Karşılıklı gol", "2_4": "Toplam gol", "2_698": "Maç sonucu ve karşılıklı gol", "2_7": "Maç sonucu ve alt/üst",
         "2_700": "Alt/üst ve karşılıklı gol", "2_100": "Handikap"}
SECENEK = {"0": "X", "1 ve 0": "1X", "0 ve 2": "X2", "1 ve 2": "12"}
SKOR = "https://statisticsv2.iddaa.com/live-results?sportId=1"
FIRSAT_KOD = {"1_1", "2_92", "2_101", "2_603", "2_604", "2_48"}  # maç sonu skoruyla (ve korner sayısıyla) sonuçlanabilenler
FIRSAT_ESIK = 0.155  # bildirim: 5 oranlı kuponun tutma ihtimali en az bu (İddaa'nın ortalama fiyatıyla 2 bacak ~%13)
# (tür, alt oran, üst oran, bildirim eşiği, günlük en çok bildirim): 2.5-3.5'te sıradan 2 bacak ~%22-27 tutar
FIRSAT_TURLER = (("5", 4.8, 7.5, FIRSAT_ESIK, 4), ("3", 2.5, 3.5, 0.30, 3))


TUREV_KOD = {"2_89", "2_4", "2_698", "2_7", "2_700", "2_100"}  # Pinnacle'da yok: onun oranlarına uyan skor dağılımından


def skorla(kod, sov, n, h, a):
    """Türetilmiş pazarlarda seçenek bu skorda tutar mı (tanınmıyorsa None)."""
    ms = lambda s: {"1": h > a, "0": h == a, "2": h < a}.get(s)
    try:
        if kod == "2_89":
            return {"Var": h > 0 and a > 0, "Yok": not (h > 0 and a > 0)}.get(n)
        if kod == "2_4":
            t = h + a
            return {"0-1 gol": t < 2, "2-3 gol": t in (2, 3), "4-5 gol": t in (4, 5), "6+ gol": t > 5}.get(n)
        if kod == "2_100":
            f = h + float(sov) - a
            return {"1": f > 0, "0": f == 0, "2": f < 0}.get(n)
        if kod not in TUREV_KOD:
            return None
        x, y = str(n).split(" ve ")
        if kod == "2_698":
            r, s = ms(x), {"Var": h > 0 and a > 0, "Yok": not (h > 0 and a > 0)}.get(y)
        elif kod == "2_7":
            r, s = ms(x), {"Alt": h + a < float(sov), "Üst": h + a > float(sov)}.get(y)
        else:
            r, s = {"Alt": h + a < float(sov), "Üst": h + a > float(sov)}.get(x), {"Var": h > 0 and a > 0, "Yok": not (h > 0 and a > 0)}.get(y)
        return None if r is None or s is None else r and s
    except (ValueError, TypeError):
        return None


# 23.12 araştırması: İddaa'nın payı ayıklanmış ihtimali bu türlerde düzenli yanılıyor (9.000 arşiv maçı; yarısında öğrenilip öbür
# yarısında sınandı: sapma puanı 2.34 → 0.50, log-kayıp kazancı z +3.7). Skor modelimiz aynı maçlarda sapmasız (0.91); yarı yarıya
# karışım İddaa'nın hatasını içeri taşıyordu: favori 2+ farkla kazanır %22.8 / gerçek %21.1, Beraberlik ve KG Var %18.9 / %20.2.
# (pazar, çizgi): {seçenek: gerçek / İddaa}. Karşılıklı golde önceki +3.5 puan fazlaymış (gerçek fark 1.5).
IP_DUZ = {
    ("2_100", "-1"): {"1": 0.879, "0": 1.017, "2": 1.048},
    ("2_89", ""): {"Var": 1.026, "Yok": 0.972},
    ("2_100", "1"): {"1": 1.04, "0": 0.973, "2": 0.895},
    ("2_7", "2.5"): {"2 ve Alt": 0.958, "0 ve Üst": 1.085},
    ("2_7", "1.5"): {"1 ve Alt": 1.042, "0 ve Alt": 0.903, "2 ve Alt": 0.958, "1 ve Üst": 0.99, "0 ve Üst": 1.052},
    ("2_700", "2.5"): {"Alt ve Var": 1.013, "Üst ve Var": 1.03, "Alt ve Yok": 0.985, "Üst ve Yok": 0.927},
    ("2_698", ""): {"0 ve Var": 1.063, "0 ve Yok": 0.91, "2 ve Var": 0.992, "2 ve Yok": 0.978},
    ("2_4", ""): {"0-1 gol": 0.978, "2-3 gol": 1.04, "4-5 gol": 0.988, "6+ gol": 0.847},
    ("2_7", "3.5"): {"1 ve Alt": 1.03, "0 ve Alt": 0.992, "2 ve Alt": 1.02, "1 ve Üst": 0.935, "0 ve Üst": 1.074, "2 ve Üst": 0.908},
    ("2_100", "-2"): {"1": 0.891, "0": 0.927, "2": 1.028},
    ("2_100", "2"): {"2": 0.928, "0": 0.921},
}


def beklenti(P, ie, sira):
    """Pinnacle'ın maç sonucu, alt/üst ve takım golü ihtimallerine uyan gol beklentisi (ev, dep); veri eksikse None."""
    g = lambda k, c, n: P.get((k, c, n))
    ms = [g("1_1", "", x) for x in ("1", "0", "2")]
    if None in ms:
        return None
    o = {("home_draw_away", "full_time", None, x): sum(ms) / q for x, q in zip(("home", "draw", "away"), ms)}
    for c in ("1.5", "2.5", "3.5"):
        ust, alt = g("2_101", c, "Üst"), g("2_101", c, "Alt")
        if ust and alt:
            o[("over_under", "full_time", float(c), "over")] = (ust + alt) / ust
            o[("over_under", "full_time", float(c), "under")] = (ust + alt) / alt
    if ("over_under", "full_time", 2.5, "over") not in o:
        return None
    m = {"Div": "NOBET", "HomeTeam": f"{ie.get('i')}-{sira}", "AwayTeam": "x", "Date": "01/01/2000", "Time": "00:00", "oran": o}
    for ad, k in (("Ev sahibi", "2_603"), ("Deplasman", "2_604")):
        for c in ("0.5", "1.5", "2.5"):
            ust, alt = g(k, c, "Üst"), g(k, c, "Alt")
            if ust and alt:
                u.KESKIN_P[(u.mac_no(m), f"{ad} {c} Üst")] = ust / (ust + alt)
    return u.piyasa_beklentisi(m)


def turetilmis(P, ie, sira):
    """22.12: kombine için geniş havuz. İddaa'nın en ucuz sattığı bahis (karşılıklı gol Var) Pinnacle kıyasında yoktu. Pinnacle'ın
    maç sonucu, alt/üst ve takım golü ihtimallerine en iyi uyan gol beklentisinden (31 bin maçla düzeltilmiş skor dağılımı) öbür
    pazarların ihtimali çıkarılır; maç maç hatası şişmesin diye İddaa'nın payı ayıklanmış ihtimaliyle yarı yarıya karıştırılır
    (İddaa'nın türe göre düzenli hatası IP_DUZ ile ayıklanarak). Döner: [(getiri, p, oran, mbs, maç, kod, çizgi, seçenek)]."""
    l_ = beklenti(P, ie, sira)
    if not l_:
        return []
    D = {}
    for (h, a, _, _), v in u.skor_dagilimi(l_[0], l_[1], 0.45).items():
        D[(h, a)] = D.get((h, a), 0.0) + v
    sat = []
    for p_ in ie.get("m") or []:
        kod, sov = f"{p_.get('t')}_{p_.get('st')}", u._sov(p_.get("sov")) if p_.get("sov") not in (None, "") else ""
        sec = [(str(x.get("n")), x.get("odd") or 0) for x in p_.get("o") or []]
        if kod not in TUREV_KOD or len(sec) < 2 or any(od <= 1.0 for _, od in sec):
            continue
        top = sum(1 / od for _, od in sec)
        for n, od in sec:
            v = [(q, skorla(kod, sov, n, h, a)) for (h, a), q in D.items()]
            if any(r is None for _, r in v):
                continue
            ip = 1 / od / top * IP_DUZ.get((kod, sov), {}).get(n, 1.0)
            p = 0.5 * sum(q for q, r in v if r) + 0.5 * ip
            if 0.03 < p < 0.97 and p * od <= 1.0:  # 1.0 üstü çoğunlukla hesabın hatasıdır
                sat.append((od * p, p, od, p_.get("mbc") or ie.get("mbc") or 1, ie, kod, sov, n))
    return sat


def _sonuc(kod, sov, n, h, a, k):
    """Maç sonu skoru (ve toplam korner) ile bacağın sonucu; bilinmiyorsa None."""
    if kod in TUREV_KOD:
        return skorla(kod, sov, str(n), h, a)
    try:
        c = float(sov) if sov not in (None, "") else None
    except ValueError:
        return None
    if kod == "1_1":
        return {"1": h > a, "0": h == a, "2": h < a}.get(str(n))
    if kod == "2_92":
        return {"1 ve 0": h >= a, "0 ve 2": h <= a, "1 ve 2": h != a}.get(str(n))
    deger = {"2_101": h + a, "2_603": h, "2_604": a, "2_48": k}.get(kod)
    if deger is None or c is None:
        return None
    return deger > c if str(n) == "Üst" else deger < c if str(n) == "Alt" else None


def firsat_kuponlari(satirlar, simdi, alt=4.8, ust=7.5, adet=1):
    """Kullanıcı isteği (21.12): "5 oranlı kuponları tutturacak bir şey". 5 oranlı kuponun tutma ihtimali = bacakların
    gerçek ihtimallerinin çarpımı. Gerçek ihtimalin en iyi tahmini Pinnacle'ın payı ayıklanmış fiyatı; İddaa'nın oranı
    ise bacak bacak çok farklı: çoğu 100 TL'de ~82 TL verirken bazıları 87-90 verir. Bu bacaklardan kurulan 1-3 maçlık
    kupon aynı oranda sıradan kupondan sık tutar. 15 dk - 10 saat içinde başlayan maçlar. Döner: maçları çakışmayan en iyi
    `adet` kupon [(p, oran, bacaklar)], aday sayısı."""
    t0 = simdi.timestamp()
    olay = {}
    for x in satirlar:
        g, p, odd, mbs, ie, kod, sov, n = x
        if (kod in FIRSAT_KOD or kod in TUREV_KOD) and u.BACAK_ALT <= odd <= ust and g >= 0.85 and t0 + 900 <= (ie.get("d") or 0) <= t0 + 10 * 3600:
            olay.setdefault(ie.get("i"), []).append(x)
    aday = sorted((x for v in olay.values() for x in sorted(v, key=lambda z: -z[0])[:4]), key=lambda z: -z[0])[:70]
    ks = []
    # tek maç da aday: her bacak İddaa'nın payını bir kez daha keser, aynı oranda tek bahis (MBS 1) daha sık tutabilir
    for r in (1, 2, 3):
        for c in itertools.combinations(aday if r < 3 else aday[:40], r):
            if len({x[4].get("i") for x in c}) < r or any((x[3] or 1) > r for x in c):
                continue
            o = math.prod(x[2] for x in c)
            if alt <= o <= ust:
                ks.append((math.prod(x[1] for x in c), o, c))
    ks.sort(key=lambda z: -z[0])
    kul, v = set(), []
    for k in ks:
        maclar = {x[4].get("i") for x in k[2]}
        if not maclar & kul:
            kul |= maclar
            v.append(k)
            if len(v) >= adet:
                break
    return v, len(aday)


def firsat_kuponu(satirlar, simdi, alt=4.8, ust=7.5):
    v, n = firsat_kuponlari(satirlar, simdi, alt, ust)
    return (v[0] if v else None), n


def dislayan_ciftler(satirlar, simdi, alt=4.4, ust=7.0, en_az=0.83, adet=4):
    """23.12 araştırması: aynı maçtan aynı anda tutamayacak iki tek bahis ("Beraberlik ve KG Var" ile "Ev sahibi tam 1 farkla" gibi).
    Ayrı maçlardaki iki kuponda ihtimaller kısmen üst üste biner (ikisi birden tutar); birbirini dışlayanlarda toplanır. 632 gün, 50 fiyat
    senaryosu: 4 ayrı kuponda en az biri günlerin %53.0'ında, dışlayan 2 + ayrı 2 kuponda %55.9'unda tuttu (z +4.5); dönüş 83 → 86.
    İki kupon ayrı ayrı oynanır, o yüzden MBS 1 şart. Döner: maç başına en iyi çift [(değer, x1, x2)]."""
    t0, olay = simdi.timestamp(), {}
    for x in satirlar:
        g, p, odd, mbs, ie, kod, sov, n = x
        if (kod in FIRSAT_KOD and kod != "2_48" or kod in TUREV_KOD) and (mbs or 1) == 1 and alt <= odd <= ust and g >= en_az \
                and t0 + 900 <= (ie.get("d") or 0) <= t0 + 10 * 3600:
            olay.setdefault(ie.get("i"), []).append(x)
    v = []
    for xs in olay.values():
        kume = [{(h, a) for h in range(9) for a in range(9) if _sonuc(x[5], x[6], str(x[7]), h, a, None)} for x in xs]
        en = None
        for i, j in itertools.combinations(range(len(xs)), 2):
            if kume[i] and kume[j] and not kume[i] & kume[j]:
                d = (xs[i][0] + xs[j][0]) / 2
                if en is None or d > en[0]:
                    en = (d, xs[i], xs[j])
        if en:
            v.append(en)
    return sorted(v, key=lambda z: -z[0])[:adet]


_CANLI = []


def canli_modulu():
    """Canlı nöbetin kadro okuyucusu (canli.py); bir kez yüklenir."""
    if not _CANLI:
        os.environ["CANLI_KLASOR"] = "/tmp/canli_tani"
        os.makedirs("/tmp/canli_tani", exist_ok=True)
        L_ = SourceFileLoader("canli_tani", str(KOK / "canli.py"))
        c_ = module_from_spec(spec_from_loader("canli_tani", L_))
        L_.exec_module(c_)
        _CANLI.append(c_)
    return _CANLI[0]


def uyari_yorumu(ie, kod, sov, n):
    """Kullanıcı isteği (23.12): bildirimde yalnız oran farkı değil, kadro yorumu da olsun. İlk 11'ler maça ~1 saat kala açıklanır."""
    try:
        if (ie.get("d") or 0) - time.time() > 100 * 60:
            return "İlk 11'ler henüz açıklanmadı."
        c_ = canli_modulu()
        kd = c_.kadro_oku(str(ie.get("i")), str(ie.get("mpi") or ""))
        if not kd:
            return "Bu maçın ilk 11'i İddaa'da yok (henüz açıklanmamış olabilir)."
        ev, dep = ie.get("hn"), ie.get("an")
        st = {"1_1": 4, "2_89": 131, "2_92": 129}.get(kod)
        ad = bahis_adi(kod, sov, n)
        if st is None and ad.startswith(("Ev sahibi", "Deplasman")):
            st = 203 if ad.startswith("Ev") else 207
        elif st is None and kod == "2_101":
            st = 14
        y = c_.yorum_kur(st, sov, str(n), ev, dep, {"kd": kd, "sh": None, "bt": None, "lb": None, "gidis": None, "kirmizi": (0, 0),
                                                    "skor": (0, 0), "dk": 0}) if st else {"arti": [], "eksi": []}
        return "\n".join(x for x in (c_.yorum_metni(y), c_.kadro_yazisi(kd, ev, dep)) if x)
    except Exception as h:
        print(f"Uyarı yorumu yazılamadı: {type(h).__name__}: {str(h)[:80]}")
        return ""


def genis_yaz(durum, satirlar, simdi, n_mac):
    """Sayfadaki "geniş havuz" bölümü: İddaa'nın Pinnacle'la doğrulanabilen bütün maçlarından en iyi kombineler."""
    gen = {"an": round(simdi.timestamp()), "mac": n_mac, "k": {}}
    for tur_, alt_, ust_, en_az, adet in (("5", 4.8, 7.5, 0.14, 4), ("3", 2.5, 3.5, 0.28, 3), ("p", 3.2, 3.9, 0.22, 3)):
        v, _ = firsat_kuponlari(satirlar, simdi, alt_, ust_, adet)
        gen["k"][tur_] = [{"p": round(p, 4), "oran": round(o, 2), "b": [
            {"i": x[4].get("i"), "mac": f"{x[4].get('hn')} - {x[4].get('an')}", "bas": x[4].get("d"), "ad": bahis_adi(x[5], x[6], x[7]), "oran": x[2],
             "p": round(x[1], 4), "mbs": x[3] or 1, "tur": "hesap" if x[5] in TUREV_KOD else "pinnacle"} for x in c]}
            for p, o, c in v if p >= en_az]
    try:
        gen["k"]["d"] = [{"p": round(x1[1] + x2[1], 4), "oran": round(min(x1[2], x2[2]), 2), "b": [
            {"i": x[4].get("i"), "mac": f"{x[4].get('hn')} - {x[4].get('an')}", "bas": x[4].get("d"), "ad": bahis_adi(x[5], x[6], x[7]), "oran": x[2],
             "p": round(x[1], 4), "mbs": x[3] or 1, "tur": "hesap" if x[5] in TUREV_KOD else "pinnacle"} for x in (x1, x2)]}
            for _, x1, x2 in dislayan_ciftler(satirlar, simdi)]
    except Exception as h:
        print(f"Dışlayan çift kurulamadı: {type(h).__name__}: {h}")
    yerel = simdi.astimezone(u.TR)
    if yerel.hour >= 10:  # 27.12 kullanıcı isteği: "sabitle". 10.00'dan sonra geniş havuz kuponları da gün boyu aynı kalır
        kl = durum.get("genis_kilit") or {}
        if kl.get("gun") != f"{yerel:%Y-%m-%d}" and any(gen["k"].values()):
            kl = durum["genis_kilit"] = {"gun": f"{yerel:%Y-%m-%d}", "k": gen["k"]}
        if kl.get("gun") == f"{yerel:%Y-%m-%d}":
            gen["k"], gen["kilit"] = kl["k"], 1
    durum["genis"] = gen
    print("Geniş havuz: " + " | ".join(f"{k_} oran: " + ", ".join(f"%{100 * x['p']:.1f} ({x['oran']}, {len(x['b'])} maç)" for x in v)
                                         for k_, v in gen["k"].items()))


def firsat_sonuclandir(durum, t0):
    """Açık fırsat kuponlarını İddaa'nın canlı sonuç servisinden sonuçlandırır (gece de: servis yalnız o günü tutar)."""
    liste = durum.setdefault("firsat", [])
    # sonuçlandır: maçı bitmiş olması gereken açık bacaklar varsa İddaa'nın canlı sonuç servisinden
    acik = [b for k_ in liste for b in k_["b"] if b.get("s") is None and b["bas"] < t0 - 110 * 60]
    # servis varsayılan olarak yalnız içinde bulunulan günü verir: her bacak kendi gününün listesinde aranır
    for ymd in sorted({f"{datetime.fromtimestamp(b['bas'], timezone.utc).astimezone(u.TR):%Y%m%d}" for b in acik}):
        try:
            istek = urllib.request.Request(f"{SKOR}&date={ymd}", headers={"Accept": "application/json",
                                                                          "User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
            with urllib.request.urlopen(istek, timeout=30) as r:
                d = json.loads(r.read()).get("data") or {}
        except Exception as h:
            print(f"Fırsat kuponu sonuçları okunamadı ({ymd}): {type(h).__name__}")
            continue
        ol = d.get("events") or []
        ol = [x for x in (ol if isinstance(ol, list) else ol.values()) if isinstance(x, dict)]
        harita = {str(x.get("eventId")): x for x in ol}
        biten = {}
        for k, sc in (d.get("sc") or {}).items():
            ht, at = (sc or {}).get("ht") or {}, (sc or {}).get("at") or {}
            if int((sc or {}).get("s") or 0) >= 6 and ht.get("c") is not None and at.get("c") is not None and not 0 < int((sc or {}).get("min") or 0) < 85:
                v = (int(ht["c"] if ht.get("r") is None else ht["r"]), int(at["c"] if at.get("r") is None else at["r"]),
                     # İddaa korner tutmadığı maçlara 0-0 yazıyor (22.12): sayı değil, veri yok
                     (int(ht["co"]) + int(at["co"])) if ht.get("co") is not None and at.get("co") is not None and int(ht["co"]) + int(at["co"]) else None)
                x = harita.get(str(k)) or {}
                for a_ in (str(k), str(x.get("mapId") or ""), f"{x.get('homeTeam')} - {x.get('awayTeam')}"):
                    if a_:
                        biten[a_] = v
        for b in acik:
            if b.get("s") is None:
                v = biten.get(str(b["i"])) or biten.get(str(b.get("mpi") or "-")) or biten.get(b["mac"])
                if v:
                    b["s"] = _sonuc(b["kod"], b["sov"], b["n"], v[0], v[1], v[2])
                    b["skor"] = f"{v[0]}-{v[1]}"
        print(f"Sonuç servisi {ymd}: {len(ol)} maç, {len(d.get('sc') or {})} skor, biten {len(biten)} anahtar")
    for b in acik:
        if b.get("s") is None and b["bas"] < t0 - 72 * 3600:
            b["s"] = "bilinmiyor"
    for k_ in liste:
        if k_.get("sonuc") is None and any(b.get("s") is False for b in k_["b"]):
            k_["sonuc"] = False  # tek bacak yattıysa kupon yatmıştır, öbürleri beklenmez
        elif k_.get("sonuc") is None and all(b.get("s") is not None for b in k_["b"]):
            k_["sonuc"] = ("bilinmiyor" if any(b["s"] == "bilinmiyor" or b["s"] is None for b in k_["b"]) and
                           not any(b["s"] is False for b in k_["b"]) else all(b["s"] is True for b in k_["b"]))
    durum["firsat"] = liste = [k_ for k_ in liste if k_["an"] > t0 - 120 * 86400]
    if acik:
        print("Fırsat kuponu sonuçları: " + " || ".join(
            f"{k_['gun']} ({k_.get('tur', '5')} oran grubu) {k_['oran']} "
            + ("tuttu" if k_["sonuc"] is True else "tutmadı" if k_["sonuc"] is False else "bekliyor" if k_.get("sonuc") is None else "bilinmiyor")
            + " [" + ", ".join(f"{b['mac']} {b['ad']} {b.get('skor', '?')}" for b in k_["b"]) + "]" for k_ in liste[-8:]))


def firsat_isle(durum, satirlar, simdi, ts):
    t0 = simdi.timestamp()
    firsat_sonuclandir(durum, t0)
    liste = durum["firsat"]
    for tur_, alt_, ust_, esik_, gunluk_ in FIRSAT_TURLER:
        try:
            _firsat_tur(durum, liste, satirlar, simdi, t0, tur_, alt_, ust_, esik_, gunluk_)
        except Exception as h:
            print(f"Fırsat kuponu ({tur_} oran) kurulamadı: {type(h).__name__}: {h}")


# 27.12 (kullanıcı: "maç önü bildirim vermesin; kazançtan çok kayıpsa"): telefona giden maç önü bildirimlerin karnesi çıkarıldı. "Değerli oran"
# uyarıları 6 bahiste 1 tuttu, 600 TL'ye 336 döndü: telefona gitmez, yalnız kaydedilir. 5 oranlı fırsat kuponları 11'de 4 (1.100 → 1.996), ama
# kârın hepsi 26 Aralık'tan: karne eksiye düşerse telefona gitmesi kendiliğinden durur, artıya geçince yeniden başlar
DEGER_TELEFON = False
MAC_ONU_TELEFON = False  # 27.12 10:47, kullanıcı ikinci kez: "maç önü bildirim atmasın": fırsat kuponu da telefona gitmez; sayfada ve karnede kalır


def firsat_karda(liste, tur_="5", son=20):
    """Son sonuçlanan fırsat kuponları yatırılanı geri getirdi mi: (evet/hayır, kupon, tutan, 100 TL'den dönen)."""
    v = [k_ for k_ in liste if k_.get("sonuc") in (True, False) and k_.get("tur", "5") == tur_][-son:]
    don = sum(k_["oran"] for k_ in v if k_["sonuc"] is True)
    return len(v) < 5 or don >= len(v), len(v), sum(k_["sonuc"] is True for k_ in v), 100 * don / max(1, len(v))


def _firsat_tur(durum, liste, satirlar, simdi, t0, tur_, alt_, ust_, esik_, gunluk_):
    biten = [k_ for k_ in liste if k_.get("sonuc") in (True, False) and k_.get("tur", "5") == tur_]
    if biten:
        print(f"Fırsat kuponu karnesi ({tur_} oran): {len(biten)} kupon sonuçlandı, {sum(k_['sonuc'] is True for k_ in biten)} "
              f"tuttu (Pinnacle ihtimalleriyle beklenen {sum(k_['p'] for k_ in biten):.1f}); ortalama oran "
              f"{statistics.mean(k_['oran'] for k_ in biten):.2f}")
    en, n_aday = firsat_kuponu(satirlar, simdi, alt_, ust_)
    if not en:
        print(f"Fırsat kuponu ({tur_} oran): {n_aday} aday bacak; {alt_}-{ust_} oranlı kupon kurulamadı")
        return
    p, o, c = en
    metin = [f"{x[4].get('hn')} - {x[4].get('an')} ({datetime.fromtimestamp(x[4].get('d'), timezone.utc).astimezone(u.TR):%d.%m %H:%M}): "
             f"{bahis_adi(x[5], x[6], x[7])} · İddaa {x[2]:.2f} (adil {1 / x[1]:.2f})" for x in c]
    siradan = 0.82 ** len(c) / o
    print(f"Fırsat kuponu ({tur_} oran): {n_aday} aday bacak; en iyi {len(c)} bacak, oran {o:.2f}, tutma %{100 * p:.1f} "
          f"(aynı oranda İddaa'nın ortalama fiyatıyla %{100 * siradan:.1f}): " + " | ".join(metin))
    gun = simdi.astimezone(u.TR).date().isoformat()
    bugun = [k_ for k_ in liste if k_.get("gun") == gun and k_.get("tur", "5") == tur_]
    anahtar = sorted(f"{x[4].get('i')}|{x[5]}|{x[6]}|{x[7]}" for x in c)
    if p < esik_ or len(bugun) >= gunluk_ or any(sorted(b["k"] for b in k_["b"]) == anahtar for k_ in bugun) \
            or (bugun and p < bugun[-1]["p"] + 0.01 and {b["i"] for b in bugun[-1]["b"]} & {x[4].get("i") for x in c}):
        return
    karda, n_k, t_k, don_k = firsat_karda(liste)
    konu = os.environ.get("NTFY_KONU", "").strip() if MAC_ONU_TELEFON and u.ANLIK_BILDIRIM and tur_ == "5" and karda else ""  # 3 oranlısı yalnız sayfada (kullanıcı isteği)
    if tur_ == "5":
        print(f"Maç önü bildirimi {'kapalı (kullanıcı isteği)' if not MAC_ONU_TELEFON else 'açık' if karda else 'kapalı (karne ekside)'}: son {n_k} fırsat kuponu, {t_k} tuttu, 100 TL'den {don_k:.0f}")
    if konu:
        try:
            u.bildirim_gonder(konu, f"Fırsat kuponu: oran {o:.2f}, tutma %{100 * p:.0f}",
                              "\n".join("• " + m for m in metin) + f"\nİhtimaller Pinnacle'ın oranlarından. Aynı oranda sıradan kupon "
                              f"%{100 * siradan:.0f} tutar. Oynamadan önce İddaa'daki oranlara bak.", 4, "dart")
            print(f"Fırsat kuponu ({tur_} oran) telefona gönderildi")
        except Exception as h:
            print(f"Fırsat kuponu gönderilemedi: {type(h).__name__}")
            return
    liste.append({"an": t0, "gun": gun, "tur": tur_, "oran": round(o, 2), "p": round(p, 4), "sonuc": None,
                  "b": [{"k": f"{x[4].get('i')}|{x[5]}|{x[6]}|{x[7]}", "i": x[4].get("i"), "mpi": x[4].get("mpi"),
                         "mac": f"{x[4].get('hn')} - {x[4].get('an')}", "ad": bahis_adi(x[5], x[6], x[7]), "kod": x[5],
                         "sov": x[6], "n": x[7], "oran": x[2], "p": round(x[1], 4), "bas": x[4].get("d"), "s": None}
                        for x in c]})


def bahis_adi(kod, sov, n):
    if kod == "2_100":  # İddaa -1 yazar; sitedeki gösterim (0:1)
        d = float(sov)
        return f"Handikap ({int(d) if d > 0 else 0}:{int(-d) if d < 0 else 0}) {SECENEK.get(n, n)}"
    if kod in ("2_698", "2_7"):
        x, y = str(n).split(" ve ")
        return f"Maç sonucu {SECENEK.get(x, x)} ve " + (f"Karşılıklı gol {y}" if kod == "2_698" else f"{sov} {y}")
    if kod == "2_700":
        x, y = str(n).split(" ve ")
        return f"{sov} {x} ve Karşılıklı gol {y}"
    return " ".join(x for x in (ADLAR.get(kod, kod), sov, SECENEK.get(n, n)) if x)


def _ihtimal(o):
    """Pay iki yöntemle ayıklanır (üs ve orantılı); her seçenek için küçük olan (ihtiyatlı) ihtimal alınır."""
    a = u.arindir(o)
    s = sum(1 / x for x in o)
    return [min(x, 1 / y / s) for x, y in zip(a, o)]


def _iki(ust, alt, ih=None):
    o = [u._pinn_fiyat(ust), u._pinn_fiyat(alt)]
    return (ih or _ihtimal)(o) if all(o) and 1.0 <= sum(1 / x for x in o) <= 1.10 else None


def _cizgiler(v):
    """Pinnacle çizgi sözlüğü/listesi -> [(çizgi, üst oranı, alt oranı)], yalnız .5 çizgiler."""
    out = []
    for a_, x in (v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()):
        if not isinstance(x, dict):
            continue
        try:
            c = float(x.get("points", a_))
        except (TypeError, ValueError):
            continue
        if c % 1 == 0.5:
            out.append((c, x.get("over"), x.get("under")))
    return out


def pinn_olasiliklari(e, korner=None, adil=False):
    """(İddaa pazar kodu, çizgi, İddaa seçenek adı) -> Pinnacle'ın ihtiyatlı adil ihtimali; adil: ihtiyat payı olmadan, yalnız üs yöntemi (saglam.py)."""
    ih = u.arindir if adil else _ihtimal
    P = {}
    per = e.get("periods") or {}
    for pk, ms_, cs_, ou_, ev_, dep_ in (("num_0", "1_1", "2_92", "2_101", "2_603", "2_604"),
                                         ("num_1", "2_88", "2_77", "2_60", "2_722", "2_723"),
                                         ("num_2", "2_36", None, None, None, None)):
        pz = per.get(pk) or {}
        if not isinstance(pz, dict):
            continue
        ml = pz.get("money_line")
        o = [u._pinn_fiyat(ml.get(x)) for x in ("home", "draw", "away")] if isinstance(ml, dict) else [None]
        if all(o) and 1.0 <= sum(1 / x for x in o) <= 1.10:
            q = ih(o)
            for n_, p_ in zip(("1", "0", "2"), q):
                P[(ms_, "", n_)] = p_
            if cs_:
                a_, s_ = u.arindir(o), sum(1 / x for x in o)
                b_ = [1 / x / s_ for x in o]
                for n_, (i, j) in (("1 ve 0", (0, 1)), ("0 ve 2", (1, 2)), ("1 ve 2", (0, 2))):
                    P[(cs_, "", n_)] = a_[i] + a_[j] if adil else min(a_[i] + a_[j], b_[i] + b_[j])
        if ou_:
            for c, ust, alt in _cizgiler(pz.get("totals")):
                q = _iki(ust, alt, ih)
                if q:
                    P[(ou_, f"{c:g}", "Üst")], P[(ou_, f"{c:g}", "Alt")] = q
        if ev_:
            for taraf, kod in (("home", ev_), ("away", dep_)):
                adaylar = []
                tt = pz.get("team_total")
                if isinstance(tt, dict) and isinstance(tt.get(taraf), dict):
                    adaylar.append(tt[taraf])
                tts = pz.get("team_totals")
                if isinstance(tts, dict):
                    v_ = tts.get(taraf)
                    adaylar += list(v_.values()) if isinstance(v_, dict) else v_ if isinstance(v_, list) else []
                for c, ust, alt in _cizgiler(adaylar):
                    q = _iki(ust, alt, ih)
                    if q:
                        P[(kod, f"{c:g}", "Üst")], P[(kod, f"{c:g}", "Alt")] = q
    if korner:
        kp = korner.get("periods") or {}
        for pk, kod in (("num_0", "2_48"), ("num_1", "2_49")):
            pz = kp.get(pk) or {}
            for c, ust, alt in _cizgiler(pz.get("totals") if isinstance(pz, dict) else None):
                q = _iki(ust, alt, ih)
                if q:
                    P[(kod, f"{c:g}", "Üst")], P[(kod, f"{c:g}", "Alt")] = q
    return P


def pinn_sirasi(durum, simdi, gelecek):
    """22.12 (kullanıcı: "geç güncellediğine bak"): günde 60 Pinnacle isteği 15 dakikada bire eşit bölünüyordu. Oranlar ise en çok ilk
    11'lerin açıklandığı, maça 80-15 dakika kala oynuyor ve İddaa birkaç dakika geriden geliyor. 20 istek güne eşit, 40'ı o
    dakikalardaki maç sayısına göre dağıtılır (yoğun saatte 5 dakikada bir). Döner: şimdi istek sırası mı."""
    tr = simdi.astimezone(u.TR)
    bas = tr.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
    dilim = [bas + 300 * i for i in range(12 * 15)]
    zaman = [x for x in (e.get("d") or 0 for e in gelecek) if bas < x < bas + 17 * 3600]
    gecmis_ = durum.setdefault("gun_mac", {})  # başlamış maçlar bültenden düşer; günün toplamı kaymasın diye saatleri saklanır
    gun = tr.date().isoformat()
    if gecmis_.get("gun") != gun:
        gecmis_.clear()
        gecmis_.update(gun=gun, d={})
    gecmis_["d"].update({str(e.get("i")): e.get("d") for e in gelecek if (e.get("d") or 0) in zaman})
    zaman = list(gecmis_["d"].values())
    yogun = [sum(15 * 60 <= x - s <= 80 * 60 for x in zaman) for s in dilim]
    simdiki = simdi.timestamp()
    duz = min(1.0, max(0.0, (simdiki - bas) / (15 * 3600)))
    pay = sum(y for s, y in zip(dilim, yogun) if s <= simdiki) / max(1, sum(yogun))
    hak = 1 + PINN_DUZ * duz + (PINN_GUNLUK - PINN_DUZ) * (pay if sum(yogun) else duz)
    kul = durum.get("pinn_istek", 0) if durum.get("pinn_gun") == simdi.date().isoformat() else 0
    return kul < hak, f"kullanılan {kul}, bu saate kadar hak {hak:.1f}"


def gecikme_olc(durum, satirlar, ts):
    """Pinnacle bir ihtimali 2.5+ puan artırdığında İddaa'nın oranı o anda hâlâ eski mi, eskiyse ne kadar değerli? (iki taze tahta arası)"""
    once, yeni = durum.get("onceki_p") or {}, {}
    kay = durum.setdefault("gecikme", [])
    for g, p, odd, mbs, ie, kod, sov, n in satirlar:
        if kod not in ("1_1", "2_101", "2_92", "2_603", "2_604"):
            continue
        k = f"{ie.get('i')}|{kod}|{sov}|{n}"
        yeni[k] = [round(p, 4), odd]
        e = (once.get("v") or {}).get(k)
        if e and p - e[0] >= 0.025 and ts - once.get("t", 0) <= 45 * 60:
            kay.append([ts, k, e[0], round(p, 4), e[1], odd, round((ie.get("d") or ts) - ts), round(g, 3)])
    durum["onceki_p"], durum["gecikme"] = {"t": ts, "v": yeni}, kay[-800:]
    if kay:
        ayni = [x for x in kay if x[5] >= x[4]]
        print(f"Gecikme: Pinnacle'ın 2.5+ puan artırdığı {len(kay)} seçenek; o anda İddaa'nın hâlâ düşürmediği {len(ayni)}"
              + (f", bunlarda 100 TL'den ortalama {100 * sum(x[7] for x in ayni) / len(ayni):.0f} TL, en iyi {100 * max(x[7] for x in ayni):.0f}" if ayni else ""))


def pinn_tahtasi(durum, simdi, gelecek=()):
    """PinnWire'dan bütün maç öncesi futbol maçlarının Pinnacle oranları (tek istek); yeni alınmışsa önbellek."""
    dosya = KLASOR / "pinn_tahta.json"
    yas = simdi.timestamp() - durum.get("pinn_an", 0)
    if yas < PINN_TAZE and dosya.exists():
        return json.loads(dosya.read_text(encoding="utf-8")), f"önbellek ({yas / 60:.0f} dk)"
    anahtar = os.environ.get("PINN_ANAHTAR", "").strip()
    if not anahtar:
        return None, "anahtar yok"
    if durum.get("pinn_gun") != simdi.date().isoformat():
        durum["pinn_gun"], durum["pinn_istek"] = simdi.date().isoformat(), 0
    if durum["pinn_istek"] >= PINN_GUNLUK:
        return None, f"günlük nöbet sınırı doldu ({PINN_GUNLUK})"
    sira, not_ = pinn_sirasi(durum, simdi, gelecek)
    if not sira:
        return None, f"istek sırası değil: {not_}"
    istek = urllib.request.Request(u.PINN_SITE, headers={"x-api-key": anahtar, "User-Agent": "kupon-nobet/1.0",
                                                         "Accept-Encoding": "gzip"})
    durum["pinn_istek"] += 1
    try:
        with urllib.request.urlopen(istek, timeout=90) as r:
            ham = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                ham = gzip.decompress(ham)
    except urllib.error.HTTPError as h:
        return None, f"HTTP {h.code}"
    except Exception as h:
        return None, type(h).__name__
    veri = json.loads(ham)
    durum["pinn_an"] = simdi.timestamp()
    dosya.write_text(json.dumps(veri), encoding="utf-8")
    return veri, "istek"


def _zaman(e):
    t = u._pinn_zaman(e.get("starts", e.get("start_ts")))
    return t.timestamp() if t else None


def esle(iddaa, olaylar, simdi):
    """İddaa maçı -> (Pinnacle maçı, korner olayı). Ad benzerliği + başlama saati + maç sonucu ihtimalleri tutmalı."""
    kornerler = {e.get("parent_id"): e for e in olaylar if str(e.get("units")) == "Corners" and e.get("parent_id") is not None}
    ana = []
    for e in olaylar:
        if str(e.get("units")) not in ("None", "", "Regular"):
            continue
        t = u._pinn_zaman(e.get("starts", e.get("start_ts")))
        ad_ = (str(e.get("home", "")) + str(e.get("away", ""))).lower()
        if t and not any(w in ad_ for w in ("corner", "booking", "(cards)")):
            ana.append((t.timestamp(), e))
    ana.sort(key=lambda z: z[0])
    out, red = {}, 0
    for ie in iddaa:
        d = ie.get("d") or 0
        if d < simdi.timestamp() + 300:
            continue
        en, puan = None, 0.0
        for t, e in ana:
            if abs(t - d) > 2 * 3600:
                continue
            a = u._benzerlik(ie.get("hn", ""), e.get("home", ""))
            b = u._benzerlik(ie.get("an", ""), e.get("away", ""))
            p = (a + b) / 2 - abs(t - d) / 86400
            if (p >= 0.78 or (max(a, b) >= 0.95 and min(a, b) >= 0.4)) and p > puan:
                en, puan = e, p
        if not en:
            continue
        ml = ((en.get("periods") or {}).get("num_0") or {}).get("money_line") or {}
        po = [u._pinn_fiyat(ml.get(x)) for x in ("home", "draw", "away")] if isinstance(ml, dict) else []
        io = next(([o.get("odd") for o in p_.get("o") or []] for p_ in ie.get("m") or []
                   if p_.get("t") == 1 and p_.get("st") == 1), None)
        if len(po) == 3 and all(po) and io and len(io) == 3 and all(x and x > 1.01 for x in io):
            # İddaa geride kaldığında fark büyük olabilir (aranan durum budur); büyük farkta adlar çok iyi tutmalı
            fark = max(abs(x - y) for x, y in zip(u.arindir(po), u.arindir(io)))
            if fark > 0.25 or (fark > 0.12 and puan + abs(float(_zaman(en) or d) - d) / 86400 < 0.9):
                red += 1
                continue
        out[ie.get("i")] = (en, kornerler.get(en.get("event_id")))
    return out, red


def populer_kiyas(durum, pazar_no, satirlar, ts):
    """Kullanıcının fikri: çok oynanan bahis daha kötü fiyatlanıyor mu (İddaa çok oynanan bahsin oranını kısıyor mu)?
    İddaa'nın kendi "Popüler Bahisler" listesi (oynanma sayısıyla) alınır; aynı pazardaki öteki seçeneklerle Pinnacle'a
    göre 100 TL'de dönen karşılaştırılır. Her bahis günde bir kez kayda geçer; oranın sonradan ne kadar kısıldığı da
    gözlemden okunur."""
    istek = urllib.request.Request("https://sportsbookv2.iddaa.com/sportsbook/get-populer-bet-list?sportId=1&limit=100",
                                   headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
    with urllib.request.urlopen(istek, timeout=30) as r:
        veri = json.loads(r.read()).get("data") or {}
    pop = {}
    for grup in (veri.values() if isinstance(veri, dict) else [veri]):
        for x in grup or []:
            try:
                sayi = int(str(x.get("totalPlayedRoundStr", "0")).replace("+", "").replace(".", ""))
            except ValueError:
                sayi = 0
            a_ = (x.get("eventId"), x.get("marketId"), str(x.get("outcomeName")))
            if a_ in pazar_no:
                pop[a_] = max(pop.get(a_, 0), sayi)
    if not pop:
        print("Popüler bahis kıyası: Pinnacle'la eşleşen popüler bahis yok")
        return
    kodlar = {pazar_no[a_][1] for a_ in pop}
    pop_k = {pazar_no[a_][2] for a_ in pop}
    diger = [g for g, p, odd, mbs, ie, kod, sov, n in satirlar
             if kod in kodlar and f"{ie.get('i')}|{kod}|{sov}|{n}" not in pop_k]
    pg = [pazar_no[a_][0] for a_ in pop]
    gun = durum.setdefault("populer", {})
    for a_, sayi in pop.items():
        gun.setdefault(pazar_no[a_][2], [ts, round(pazar_no[a_][0], 4), sayi])
    print(f"Popüler bahis kıyası: İddaa'nın en çok oynanan {len(pop)} bahsi Pinnacle'a göre 100 TL'den "
          f"{100 * statistics.mean(pg):.1f}, aynı pazarlardaki öteki {len(diger)} seçenek {100 * statistics.mean(diger):.1f}; "
          f"en çok oynananlar: " + " | ".join(f"{pazar_no[a_][2].split('|', 1)[1]} {sayi}+ kez → {100 * pazar_no[a_][0]:.0f}"
                                              for a_, sayi in sorted(pop.items(), key=lambda z: -z[1])[:5]))
    goz = durum.get("gozlem", {})
    kayma = [(goz[k]["son"][1] / goz[k]["ilk"][1], goz[k]["son"][2] - goz[k]["ilk"][2]) for k in gun
             if k in goz and goz[k]["son"][0] - goz[k]["ilk"][0] >= 3 * 3600]
    if kayma:
        print(f"Popüler bahislerde oran kayması ({len(kayma)} bahis, en az 3 saat izlenen): İddaa oranı ort. "
              f"{100 * (statistics.mean(k for k, _ in kayma) - 1):+.1f}%, aynı sürede Pinnacle ihtimali {100 * statistics.mean(d for _, d in kayma):+.1f} puan")


def kaydet(durum):
    durum["gozlem"] = {k: v for k, v in durum.get("gozlem", {}).items()
                       if v.get("bas", 0) > time.time() - 6 * 86400}  # 30.12: sonuçla sınamak için 2 günden 6 güne
    durum["gecmis"] = {k: v[-30:] for k, v in durum.get("gecmis", {}).items() if v and v[-1][0] > time.time() - 6 * 3600}
    durum["uyarilar"] = [x for x in durum.get("uyarilar", []) if x.get("bas", 0) > time.time() - 90 * 86400]
    durum["ozet"] = durum.get("ozet", [])[-400:]
    durum["populer"] = {k: v for k, v in durum.get("populer", {}).items() if v[0] > time.time() - 30 * 86400}
    (KLASOR / "nobet_durum.json").write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")


DERIN_EN_COK = 14  # her turda ayrıntısı (özel bahisler, şut, korner...) okunan en çok maç


def _anlik(e):
    """Maçın şu anki oranları: ana ihtimaller (1, 2, 2.5 üst) ve pazar -> oran listesi."""
    m, ana = {}, [None, None, None]
    for p_ in e.get("m") or []:
        kod, sov = f"{p_.get('t')}_{p_.get('st')}", str(p_.get("sov") or "")
        o_ = [o.get("odd") or 0 for o in p_.get("o") or []]
        if len(o_) < 2:
            continue
        m[f"{kod}|{sov}"] = o_
        if min(o_) > 1.0 and (kod == "1_1" and len(o_) == 3 or kod == "2_101" and sov == "2.5"):
            q = [1 / x for x in o_]
            if kod == "1_1":
                ana[0], ana[1] = round(q[0] / sum(q), 4), round(q[2] / sum(q), 4)
            else:
                ana[2] = round(q[1] / sum(q), 4)
    return ana, m


def tazelik(durum, gelecek, ts):
    """Kullanıcı isteği (22.12): "geç güncellediğine bak". Ana oranlar (maç sonucu ya da 2.5 üst) 1.5+ puan oynadığında hangi bahis
    türü aynı anda oynuyor, hangisi yerinde sayıyor? Inter - Lazio'da ana oranlar gün içinde %4-5 değişti, özel bahisler hiç
    kıpırdamadı. Geç kalan tür, haber çıkınca kısa süre ucuza oynanabilen türdür."""
    onceki, yeni = durum.get("anlik") or {}, {}
    say = durum.setdefault("taze", {})
    derin = sorted((e for e in gelecek if (e.get("d") or 0) < ts + 30 * 3600), key=lambda e: -(e.get("oc") or 0))[:DERIN_EN_COK]
    n_derin = 0
    ayrinti = {}
    for e in derin:
        if (e.get("oc") or 0) < 150:
            continue
        try:
            ayrinti[e.get("i")] = u.iddaa_ayrinti(e.get("i"))
            n_derin += 1
        except Exception:
            pass
    oynayan = 0
    for e in gelecek:
        i = str(e.get("i"))
        ana, m = _anlik(ayrinti.get(e.get("i")) or e)
        eski = onceki.get(i)
        dal = [i, ana, m, ts]
        if eski and None not in ana[:2] and None not in eski[0][:2]:
            fark = max(abs(a - b) for a, b in zip(ana, eski[0]) if a is not None and b is not None)
            if fark < 0.015:
                # ana oran yerinde: karşılaştırma noktası eskisi kalır (küçük adımlar birikince de yakalansın); yeni görülen pazarlar eklenir
                yeni[i] = [eski[0], {**{k: v for k, v in m.items() if k not in eski[1]}, **{k: v for k, v in eski[1].items() if k in m or not ayrinti.get(e.get("i"))}}, eski[2]]
                continue
            oynayan += 1
            for k, v in m.items():
                if k in eski[1] and len(eski[1][k]) == len(v):
                    s = say.setdefault(k.split("|")[0], [0, 0])
                    s[0] += 1
                    s[1] += eski[1][k] == v
        yeni[i] = [dal[1], dal[2], ts]
    durum["anlik"] = yeni
    if say:
        print(f"Tazelik: bu turda ana oranı oynayan {oynayan} maç, ayrıntısı okunan {n_derin}; ana oran oynadığı halde AYNI kalan pazarlar (aynı/toplam): "
              + ", ".join(f"{k} {b}/{a}" for k, (a, b) in sorted(say.items(), key=lambda z: -z[1][1] / max(1, z[1][0])) if a >= 3)[:1800])


def mac_onu_kaydet():
    """Kayıt defteri (27.12): bültendeki bütün futbol maçlarının oranları, ilk ve kapanış ayrıntıları, resmî sonuçlar. Gece de çalışır."""
    KLASOR.mkdir(parents=True, exist_ok=True)
    t = time.time()
    df = arsiv.Defter(KLASOR, "once")
    arsiv.once_tur(df, u.iddaa_bulteni(None), arsiv.al, arsiv.SITE, arsiv.SKOR, t, lambda: time.time() - t > 90)
    n = len(df.satir)
    df.bosalt(t)
    x = df.sayim(t)
    (KLASOR / "ham_ozet.json").write_text(json.dumps({"gun": f"{datetime.now(arsiv.TR):%Y-%m-%d}", **x}), encoding="utf-8")
    print(f"Kayıt defteri (maç önü): bu tur {n} satır, {time.time() - t:.0f} sn; bugün {x['mac']} maç, {x['satir']} satır, {x['oran']} oran")


def saglam_isle(durum, eslesme, by_id, simdi):
    """Bütün liglerde maç başına en olası bahis (saglam.py); kupa maçları alınmaz (kullanıcı 22.12: kupa yalnız canlıda)."""
    ligler, maclar = u.iddaa_ligleri(), []
    for i_, (pe, ke) in eslesme.items():
        ie = by_id[i_]
        lig = ligler.get(str(ie.get("ci")), "")
        if u.kupa_mi(lig):
            continue
        P, satir = pinn_olasiliklari(pe, ke, True), []
        for p_ in ie.get("m") or []:
            kod, sov = f"{p_.get('t')}_{p_.get('st')}", u._sov(p_.get("sov")) if p_.get("sov") not in (None, "") else ""
            for o in p_.get("o") or []:
                p = P.get((kod, sov, str(o.get("n"))))
                if p and (o.get("odd") or 0) > 1.01:
                    satir.append((kod, sov, str(o.get("n")), o["odd"], p, p_.get("mbc") or ie.get("mbc") or 1))
        gol = None
        if saglam.sec(satir) or saglam.tek_aday(satir) or (ie.get("d") or 0) < simdi.timestamp() + 30 * 3600:
            try:
                gol = beklenti(P, ie, f"s{len(maclar)}")
            except Exception:
                pass
        maclar.append({"i": i_, "ev": ie.get("hn"), "dep": ie.get("an"), "lig": lig, "bas": ie.get("d"), "gol": [round(x, 2) for x in gol[:2]] if gol else None, "satir": satir,
                       "o15": next((x[3] for x in satir if x[:3] == ("2_101", "1.5", "Üst")), None)})
    say, tek_, biten = saglam.isle(durum, maclar, simdi), saglam.tek_isle(durum, maclar, simdi, u.TR), saglam.sonuclandir(durum, u, simdi)
    k, kt = saglam.karne(durum), saglam.karne(durum, "tek")
    print(f"Gol karşılaştırması: {saglam.gollu_isle(durum, maclar, simdi)} maç (30 saat), Premier Lig {sum((x['lig'] or '').startswith('İngiltere Premier') for x in durum['gollu'])}")
    print(f"En sağlam: {len(maclar)} maçtan {say} seçim, yeni sonuçlanan {biten}; karne {k['n']} maçta {k['tut']} tuttu (beklenen {k['bek']:.1f}, dönüş "
          f"{100 * k['don'] / max(1, k['n']):.0f}); her orana tek maç: {tek_} bekleyen, basamaklar "
          f"{[sum(v['b'] == b for v in durum['tek'].values() if v['bas'] > simdi.timestamp()) for b in range(len(saglam.BASAMAK))]}, tek oynanabilen bahis "
          f"{sum(x[5] <= 1 for m in maclar for x in m['satir'])}/{sum(len(m['satir']) for m in maclar)}, karne {kt['n']} maçta {kt['tut']} (beklenen {kt['bek']:.1f}, dönüş {100 * kt['don'] / max(1, kt['n']):.0f})")


def main():
    KLASOR.mkdir(parents=True, exist_ok=True)
    simdi = datetime.now(timezone.utc)
    arsiv.guvenli("maç önü", mac_onu_kaydet)
    if not 6 <= simdi.hour <= 20 and not os.environ.get("NOBET_HER_SAAT"):
        print("Oran nöbeti: gece (Türkiye saatiyle 00:00-09:00) kontrol yapılmaz; zincir sürüyor")
        try:
            durum = json.loads((KLASOR / "nobet_durum.json").read_text(encoding="utf-8"))
            if any(k_.get("sonuc") is None for k_ in durum.get("firsat") or []):
                firsat_sonuclandir(durum, simdi.timestamp())
                kaydet(durum)
            if saglam.sonuclandir(durum, u, simdi):
                kaydet(durum)
            if not any(v_["bas"] > simdi.timestamp() for v_ in durum.get("saglam", {}).values()):  # liste boşsa gece de bir kez, akşamki tahtayla (yeni istek harcanmaz)
                t_ = json.loads((KLASOR / "pinn_tahta.json").read_text(encoding="utf-8"))
                z_ = u._pinn_zaman(t_.get("generated_at"))
                if z_ and simdi - z_ < timedelta(hours=14):
                    gel_ = [e for e in u.iddaa_bulteni(None) if (e.get("d") or 0) > simdi.timestamp() + 300]
                    es_, _ = esle(gel_, [e for e in t_.get("events") or [] if isinstance(e, dict) and e.get("event_type", "prematch") == "prematch"], simdi)
                    saglam_isle(durum, es_, {e.get("i"): e for e in gel_}, simdi)
                    kaydet(durum)
        except Exception as h:
            print(f"Gece işi yapılamadı: {type(h).__name__}: {h}")
        return
    try:
        durum = json.loads((KLASOR / "nobet_durum.json").read_text(encoding="utf-8"))
    except Exception:
        durum = {}
    try:
        iddaa = u.iddaa_bulteni(None)
    except Exception as h:
        print(f"Oran nöbeti: İddaa bülteni alınamadı ({type(h).__name__})")
        return kaydet(durum)
    kral = [o["odd"] / o["wodd"] for e in iddaa for p_ in e.get("m") or [] for o in p_.get("o") or []
            if (o.get("wodd") or 0) > 1.2 and (o.get("odd") or 0) > 1.2]
    if kral:  # iki fiyat: "odd" iddaa.com ve iddaa bayisindeki Kral Oran (sitede görünen), "wodd" düşük olan
        print(f"Kral Oran farkı: {len(kral)} seçenekte ortalama %{100 * (statistics.mean(kral) - 1):.1f}; Kral Oran işareti olmayan "
              f"maç {sum(1 for e in iddaa if not e.get('kOdd'))}")
    gelecek = [e for e in iddaa if (e.get("d") or 0) > simdi.timestamp() + 300]
    try:
        tazelik(durum, gelecek, round(simdi.timestamp()))
    except Exception as h:
        print(f"Tazelik ölçülemedi: {type(h).__name__}: {h}")
    veri, nereden = pinn_tahtasi(durum, simdi, gelecek)
    print(f"PinnWire bugün nöbetten {durum.get('pinn_istek', 0)} istek (sınır {PINN_GUNLUK}); anahtar "
          f"{'var' if os.environ.get('PINN_ANAHTAR', '').strip() else 'yok'}")
    if not veri:
        print(f"Oran nöbeti: Pinnacle tahtası yok ({nereden})")
        return kaydet(durum)
    olaylar = veri.get("events") if isinstance(veri, dict) else veri
    olaylar = [e for e in (olaylar or []) if isinstance(e, dict) and e.get("event_type", "prematch") == "prematch"]
    if olaylar and not durum.get("yapi"):  # tanı (bir kez): Pinnacle olayının alanları, tazelik alanı var mı
        e0 = next((e for e in olaylar if (e.get("periods") or {}).get("num_0")), olaylar[0])
        durum["yapi"] = 1
        print("Pinnacle olay alanları: " + ", ".join(sorted(e0.keys())) + " | num_0: "
              + ", ".join(sorted(((e0.get("periods") or {}).get("num_0") or {}).keys())))
    eslesme, red = esle(gelecek, olaylar, simdi)
    by_id = {e.get("i"): e for e in gelecek}
    satirlar, turev = [], []  # (getiri, ihtimal, oran, mbs, iddaa maçı, kod, çizgi, seçenek)
    pazar_no = {}  # (İddaa maç no, İddaa pazar no, seçenek) -> (getiri, kod, nöbet anahtarı): popüler bahis kıyası için
    for i_, (pe, ke) in eslesme.items():
        ie = by_id[i_]
        P = pinn_olasiliklari(pe, ke)
        try:
            turev += turetilmis(P, ie, len(turev))
        except Exception as h:
            print(f"Türetilmiş ihtimal hesaplanamadı: {type(h).__name__}: {h}")
        for p_ in ie.get("m") or []:
            kod, sov = f"{p_.get('t')}_{p_.get('st')}", u._sov(p_.get("sov")) if p_.get("sov") not in (None, "") else ""
            for o in p_.get("o") or []:
                odd = o.get("odd") or 0
                p = P.get((kod, sov, o.get("n")))
                if odd > 1.01 and p:
                    satirlar.append((odd * p, p, odd, p_.get("mbc") or ie.get("mbc") or 1, ie, kod, sov, o.get("n")))
                    pazar_no[(ie.get("i"), p_.get("i"), str(o.get("n")))] = (odd * p, kod, f"{ie.get('i')}|{kod}|{sov}|{o.get('n')}")
    ts = round(simdi.timestamp())
    try:
        saglam_isle(durum, eslesme, by_id, simdi)
    except Exception as h:
        print(f"En sağlam listesi kurulamadı: {type(h).__name__}: {h}")
    goz = durum.setdefault("gozlem", {})
    gec = durum.setdefault("gecmis", {})
    for g, p, odd, mbs, ie, kod, sov, n in satirlar:
        k = f"{ie.get('i')}|{kod}|{sov}|{n}"
        x = goz.setdefault(k, {"mac": f"{ie.get('hn')} - {ie.get('an')}", "bas": ie.get("d"), "ad": bahis_adi(kod, sov, n),
                               "ilk": [ts, odd, round(p, 4)], "max": [ts, odd, round(p, 4)], "n": 0})
        x["son"] = [ts, odd, round(p, 4)]
        x["n"] += 1
        if odd * p > x["max"][1] * x["max"][2]:
            x["max"] = [ts, odd, round(p, 4)]
        if g >= 0.9 or k in gec:  # aday sayılabilecek seçeneklerin son 6 saati (Pinnacle'daki kayma için)
            gec.setdefault(k, []).append([ts, odd, round(p, 4)])
    # bildirilmiş uyarıların kapanış değeri: maç başlamışsa son gözlem kapanıştır
    for x in durum.setdefault("uyarilar", []):
        if "kapanis" not in x and x.get("bas", 0) <= simdi.timestamp() and x["k"] in goz:
            s_ = goz[x["k"]]["son"]
            x["kapanis"] = {"oran": s_[1], "p": s_[2], "getiri_uyari_orani": round(x["oran"] * s_[2], 4)}
    if not satirlar:
        print(f"Oran nöbeti: İddaa'da {len(gelecek)} başlamamış maç, Pinnacle'da {len(olaylar)} maç ({nereden}); "
              f"eşleşen {len(eslesme)}, kıyaslanabilen seçenek yok")
        return kaydet(durum)
    try:
        gecikme_olc(durum, satirlar, ts)
    except Exception as h:
        print(f"Gecikme ölçülemedi: {type(h).__name__}: {h}")
    getiriler = sorted(x[0] for x in satirlar)
    q = lambda a: getiriler[min(len(getiriler) - 1, int(a * len(getiriler)))]
    print(f"Oran nöbeti: İddaa'da {len(gelecek)} başlamamış maç, Pinnacle'da {len(olaylar)} maç ({nereden}); eşleşen "
          f"{len(eslesme)} maç ({red} tanesi oranları tutmadığı için reddedildi), kıyaslanan {len(satirlar)} seçenek")
    print(f"Getiri (İddaa oranı × Pinnacle adil ihtimali): ortanca {q(0.5):.3f}, %90 {q(0.9):.3f}, %99 {q(0.99):.3f}, "
          f"en yüksek {getiriler[-1]:.3f}; {YAKIN} üstü {sum(g >= YAKIN for g in getiriler)}, 1.00 üstü "
          f"{sum(g >= 1 for g in getiriler)}, {ESIK} üstü {sum(g >= ESIK for g in getiriler)}")
    tur = {}
    for g, p, odd, *_ , kod, sov, n in satirlar:
        tur.setdefault(ADLAR.get(kod, kod) or "Alt/Üst", []).append(g)
    print("Pazara göre (ort./en iyi/seçenek): " + ", ".join(
        f"{a} {statistics.mean(v):.3f}/{max(v):.3f}/{len(v)}" for a, v in sorted(tur.items(), key=lambda z: -max(z[1]))))
    dilim = {}
    for g, p, odd, *_ in satirlar:
        d_ = "≤1.20" if odd <= 1.2 else "1.21-1.50" if odd <= 1.5 else "1.51-2.00" if odd <= 2 else "2.01-3.00" if odd <= 3 else "3+"
        dilim.setdefault(d_, []).append(g)
    print("İddaa oran dilimine göre (ort./en iyi/seçenek): " + ", ".join(
        f"{a} {statistics.mean(v):.3f}/{max(v):.3f}/{len(v)}" for a, v in sorted(dilim.items())))
    en_iyi = sorted(satirlar, key=lambda z: -z[0])[:8]
    print("En iyi: " + " | ".join(
        f"{ie.get('hn')} - {ie.get('an')} {bahis_adi(kod, sov, n)}: İddaa {odd:.2f}, adil {1 / p:.2f} → {g:.3f}"
        for g, p, odd, mbs, ie, kod, sov, n in en_iyi))
    durum.setdefault("ozet", []).append([ts, len(gelecek), len(eslesme), len(satirlar), round(q(0.5), 4), round(q(0.9), 4),
                                         round(q(0.99), 4), round(getiriler[-1], 4), sum(g >= YAKIN for g in getiriler),
                                         sum(g >= 1 for g in getiriler), sum(g >= ESIK for g in getiriler)])
    try:
        # kupa maçları genel kuponlara girmez (kullanıcı isteği 22.12: kadroları genelde farklı); yalnız canlıda
        ligler = u.iddaa_ligleri()
        kupa = {e.get("i") for e in gelecek if u.kupa_mi(ligler.get(str(e.get("ci")), ""))}
        lig_ = [x for x in satirlar + turev if x[4].get("i") not in kupa]
        print(f"Kupa maçları kuponlara alınmadı: {len(kupa & set(eslesme))} maç" + ("" if ligler else " (yarışma listesi yok)"))
        firsat_isle(durum, lig_, simdi, ts)
        genis_yaz(durum, lig_, simdi, len(set(eslesme) - kupa))
    except Exception as h:
        print(f"Fırsat kuponu kurulamadı: {type(h).__name__}: {h}")
    # bildirim
    gun = simdi.astimezone(u.TR).date().isoformat()
    if durum.get("gun") != gun:
        durum["gun"], durum["gonderilen"] = gun, {}
    gonderilen = durum.setdefault("gonderilen", {})
    yeni = []
    for g, p, odd, mbs, ie, kod, sov, n in sorted(satirlar, key=lambda z: -z[0]):
        if g < ESIK:
            break
        k = f"{ie.get('i')}|{kod}|{sov}|{n}"
        once = gonderilen.get(k)
        if once and g < once[0] + 0.03:
            continue
        h_ = [x for x in gec.get(k, []) if x[0] >= ts - 3 * 3600]
        kayma = (p - h_[0][2]) if len(h_) >= 2 else 0.0
        bas = datetime.fromtimestamp(ie.get("d"), timezone.utc).astimezone(u.TR)
        yeni.append((k, g, f"{ie.get('hn')} - {ie.get('an')} ({bas:%d.%m %H:%M}): {bahis_adi(kod, sov, n)} · İddaa "
                            f"{odd:.2f} · adil oran {1 / p:.2f} · 100 TL'den ~{100 * g:.0f} TL · MBS {mbs}"
                            + (f" · Pinnacle'da 3 saatte %{100 * h_[0][2]:.0f} → %{100 * p:.0f}" if abs(kayma) >= 0.02 else ""),
                     {"k": k, "mac": f"{ie.get('hn')} - {ie.get('an')}", "ad": bahis_adi(kod, sov, n), "bas": ie.get("d"),
                      "an": ts, "oran": odd, "p": round(p, 4), "getiri": round(g, 4), "mbs": mbs,
                      "kayma": round(kayma, 4)}, uyari_yorumu(ie, kod, sov, n) if len(yeni) < 5 else ""))
    if yeni:
        konu = os.environ.get("NTFY_KONU", "").strip() if u.ANLIK_BILDIRIM and DEGER_TELEFON else ""
        metin = "\n".join(t + ("\n" + y_ if y_ else "") for _, _, t, _, y_ in yeni[:5]) + ("\n…" if len(yeni) > 5 else "") + \
            "\nOynamadan önce İddaa'daki oranın aynı olduğuna bak; oran düşmüşse değer kalmamıştır."
        tamam = True
        if konu:
            try:
                u.bildirim_gonder(konu, "İddaa'da değerli oran", metin, 5 if yeni[0][1] >= 1.05 else 4, "moneybag")
                print(f"Bildirim gönderildi: {len(yeni)} bahis")
            except Exception as h:
                tamam = False  # bir sonraki çalışmada yeniden denenir
                print(f"Bildirim gönderilemedi: {type(h).__name__}")
        else:
            print("Anlık bildirim kapalı ya da NTFY_KONU yok; uyarılar yalnız kayda yazıldı")
        if tamam:
            for k, g, _, kayit, y_ in yeni:
                kayit["yorum"] = y_[:400]
                gonderilen[k] = [round(g, 4), ts]
                durum["uyarilar"].append(kayit)
        print("Uyarı: " + " | ".join(t + (f" [{y_[:200]}]" if y_ else "") for _, _, t, _, y_ in yeni[:5]).replace("\n", " / "))
    if durum.get("kadro_tani") != 2:  # bir kez: canlı nöbetin kadro okuyucusunu gerçek veriyle dene
        durum["kadro_tani"] = 2
        try:
            c_ = canli_modulu()
            c_.oyuncu_deposu()
            for e in (c_.al(f"{c_.SITE}/live-events-for-widget?sportId=1").get("data") or []) + sorted(gelecek, key=lambda z: z.get("d") or 0)[:12]:
                k_ = c_.kadro_oku(str(e.get("i")), str(e.get("mpi") or ""))
                if k_:
                    print("Kadro tanısı: " + c_.kadro_yazisi(k_, e.get("hn"), e.get("an")) + f" [{k_[0]['kulup']} / {k_[1]['kulup']}]")
        except Exception as h:
            print(f"Kadro tanısı yapılamadı: {type(h).__name__}: {h}")
    try:
        populer_kiyas(durum, pazar_no, satirlar, ts)
    except Exception as h:
        print(f"Popüler bahis kıyası yapılamadı: {type(h).__name__}")
    biten = [x for x in durum["uyarilar"] if "kapanis" in x]
    if biten:
        print(f"Nöbet karnesi: {len(biten)} uyarının maç başındaki değeri ort. "
              f"{statistics.mean(x['kapanis']['getiri_uyari_orani'] for x in biten):.3f} (uyarı anında "
              f"{statistics.mean(x['getiri'] for x in biten):.3f})")
    kaydet(durum)


if __name__ == "__main__":
    basla = time.time()
    for tur_ in range(3):  # iş 14 dakika sürüyor: bekleyerek geçen sürede de İddaa'ya bakılır
        if tur_:
            kalan = basla + tur_ * TUR_ARASI - time.time()
            if basla + tur_ * TUR_ARASI > basla + 11 * 60 or os.environ.get("NOBET_TEK_TUR"):
                break
            time.sleep(max(0, kalan))
            u._BULTEN.clear()
            print(f"--- tur {tur_ + 1}")
        try:
            main()
        except Exception as h:
            if not tur_:
                raise
            print(f"Tur yarım kaldı: {type(h).__name__}: {h}")
        if not 6 <= datetime.now(timezone.utc).hour <= 20:
            break
