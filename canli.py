"""Canlı nöbet (kullanıcı isteği, 20.12.2026): maç sırasında İddaa'nın canlı oranlarını dakika dakika izler.

Her canlı maç için maç öncesi güç (İddaa'nın maç öncesi maç sonucu ve alt/üst oranlarından beklenen goller), skor,
dakika ve kırmızı kartlarla kalan sürenin skor dağılımı hesaplanır; İddaa'nın canlı oranı bu hesaptan belirgin
yüksekse telefona gerekçeli bildirim gider ("dakika 63, skor 0-0, kalan sürede 1.2 gol bekleniyor, 0.5 Üst %70,
İddaa 1.70 veriyor"). Yüksek oranlı fırsatlar ayrıca işaretlenir.

Bütün öneriler kaydedilir ve maç bitince sonuçlanır: canlı karne bu fikrin gerçekte işe yarayıp yaramadığını ölçer.
Veri yalnız İddaa'nın kendi herkese açık servislerinden: canlı bülten (oran ve skor) ve maç öncesi bülten."""
import json
import math
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

KOK = Path(__file__).resolve().parent
_y = SourceFileLoader("kupon_uygulamasi", str(KOK / "KuponUygulamasi.pyw"))
u = module_from_spec(spec_from_loader("kupon_uygulamasi", _y))
_y.exec_module(u)

KLASOR = Path(os.environ.get("CANLI_KLASOR") or (Path.home() / "KuponCanli"))
DOSYA = KLASOR / "canli.json"
SITE = "https://sportsbookv2.iddaa.com/sportsbook"
SKOR = "https://statisticsv2.iddaa.com/live-results?sportId=1"
TR = timezone(timedelta(hours=3))

# öneri eşikleri: hesabın ihtimali × İddaa oranı (100 TL'den beklenen dönüş / 100)
ESIK = 1.10           # normal öneri
ESIK_YUKSEK = 1.20    # oran 3.00 ve üstü ("yüksek oran" öneri): model hatasına karşı daha temkinli
FARK_UST = 0.15       # hesabım İddaa'nın kendi ihtimalinden 15 puandan fazla yüksekse bilmediğim bir şey vardır
GUNLUK_EN_COK = 20    # günde en çok bildirim
MAC_SAATTE = 2        # bir maç için saatte en çok bildirim


def al(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
    with urllib.request.urlopen(istek, timeout=20) as r:
        return json.loads(r.read())


def pois(k, l):
    return math.exp(-l) * l ** k / math.factorial(k)


def adil(oranlar):
    t = sum(1 / o for o in oranlar)
    return [(1 / o) / t for o in oranlar]


def beklenti(on):
    """Maç öncesi İddaa oranlarından (maç sonucu + alt/üst) beklenen goller (ev, dep)."""
    ms, au = on.get("ms"), on.get("au") or {}
    if not ms or len(ms) != 3 or min(ms) <= 1.0:
        return None
    p1 = adil(ms)[0]
    toplam = 2.6
    if au:
        cz = min(au, key=lambda s: abs(float(s) - 2.5))
        alt, ust = au[cz]
        if alt > 1.0 and ust > 1.0:
            p_alt = adil([alt, ust])[0]
            sinir = math.floor(float(cz))
            lo, hi = 0.3, 7.0
            for _ in range(40):  # P(toplam ≤ sınır) = p_alt olacak toplam beklenti
                orta = (lo + hi) / 2
                if sum(pois(k, orta) for k in range(sinir + 1)) > p_alt:
                    lo = orta
                else:
                    hi = orta
            toplam = (lo + hi) / 2
    lo, hi = -toplam + 0.1, toplam - 0.1
    for _ in range(40):  # ev sahibinin kazanma ihtimali p1 olacak fark
        d = (lo + hi) / 2
        lh, la = (toplam + d) / 2, (toplam - d) / 2
        pk = sum(pois(i, lh) * pois(j, la) for i in range(11) for j in range(11) if i > j)
        if pk < p1:
            lo = d
        else:
            hi = d
    d = (lo + hi) / 2
    return max(0.05, (toplam + d) / 2), max(0.05, (toplam - d) / 2)


def kalan_beklenti(lh, la, dk, h, a, kh, ka):
    """Kalan sürede beklenen goller. Gollerin ~%55'i ikinci yarıda; kırmızı kart gören takım %30 az atar, rakibi
    %20 çok; son 30 dakikada geride olan takım açılır (kendisi %15, rakip %10 daha çok gol bulur)."""
    if dk < 45:
        kalan = (45 - dk) / 45 * 0.45 + 0.55
    else:
        kalan = max(0.0, 94 - dk) / 49 * 0.55
    rh = lh * kalan * 0.7 ** kh * 1.2 ** ka
    ra = la * kalan * 0.7 ** ka * 1.2 ** kh
    if dk >= 60 and h != a:
        if h < a:
            rh, ra = rh * 1.15, ra * 1.10
        else:
            rh, ra = rh * 1.10, ra * 1.15
    return rh, ra


def ihtimal(st, sov, n, h, a, rh, ra):
    """Canlı pazardaki seçeneğin hesaplanan ihtimali; tanımadığım pazarda None."""
    def toplam(f):
        return sum(pois(i, rh) * pois(j, ra) for i in range(9) for j in range(9) if f(i, j))
    n = str(n)
    if st == 4:  # maç sonucu
        return {"1": toplam(lambda i, j: h + i > a + j), "0": toplam(lambda i, j: h + i == a + j),
                "2": toplam(lambda i, j: h + i < a + j)}.get(n)
    if st in (14, 18) and sov:  # alt/üst
        L = float(sov)
        return {"Alt": toplam(lambda i, j: h + a + i + j < L), "Üst": toplam(lambda i, j: h + a + i + j > L)}.get(n)
    if st == 34:  # sıradaki golü kim atar
        yok = math.exp(-(rh + ra))
        return {"1": rh / (rh + ra) * (1 - yok) if rh + ra else 0.0, "2": ra / (rh + ra) * (1 - yok) if rh + ra else 0.0,
                "Olmaz": yok}.get(n)
    if st == 131:  # karşılıklı gol
        var = toplam(lambda i, j: h + i > 0 and a + j > 0)
        return {"Var": var, "Evet": var, "Yok": 1 - var, "Hayır": 1 - var}.get(n)
    if st == 23:  # maçın kalanını kim kazanır
        return {"1": toplam(lambda i, j: i > j), "0": toplam(lambda i, j: i == j), "2": toplam(lambda i, j: i < j)}.get(n)
    return None


def bahis_adi(st, sov, n, ev, dep, h, a):
    n = str(n)
    if st == 4:
        return {"1": f"{ev} kazanır", "0": "maç berabere biter", "2": f"{dep} kazanır"}.get(n, n)
    if st in (14, 18):
        return f"maç sonunda {sov} {'Üst (en az ' + str(int(float(sov)) + 1) + ' gol)' if n == 'Üst' else 'Alt (en fazla ' + str(int(float(sov))) + ' gol)'}"
    if st == 34:
        return {"1": f"sıradaki golü {ev} atar", "2": f"sıradaki golü {dep} atar", "Olmaz": "başka gol olmaz"}.get(n, n)
    if st == 131:
        return "iki takım da gol atar" if n in ("Var", "Evet") else "iki takımdan biri gol atamaz"
    if st == 23:
        return {"1": f"maçın kalanını {ev} kazanır", "0": "maçın kalanı berabere", "2": f"maçın kalanını {dep} kazanır"}.get(n, n)
    return n


ISTAT = "https://statisticsv2.iddaa.com/statistics/soccer"
_BASKI, _ICGORU = {}, {}  # canlı maç no -> (zaman, veri): 3 dakika (baskı) ve 5 dakika (içgörü) önbellek


def baski(kid, dk):
    """İddaa'nın dakika dakika baskı (momentum) verisi: son 10 dakikada ev sahibinin baskı payı (0-1) ya da None."""
    x = _BASKI.get(kid)
    if not x or time.time() - x[0] > 180:
        try:
            mo = (al(f"{ISTAT}/momentum/{kid}").get("data") or {}).get("mo") or []
        except Exception:
            mo = []
        x = _BASKI[kid] = (time.time(), mo)
    son = [y for y in x[1] if isinstance(y, dict) and dk - 10 <= (y.get("m") or 0) <= dk]
    h_, a_ = sum(y.get("h") or 0 for y in son), sum(y.get("a") or 0 for y in son)
    return h_ / (h_ + a_) if len(son) >= 5 and h_ + a_ > 0 else None


def icgoruler(kid):
    """İddaa'nın maç içi veri notları (Opta benzeri, Türkçe): en yeni 3 not."""
    x = _ICGORU.get(kid)
    if not x or time.time() - x[0] > 300:
        try:
            bi = (al(f"{ISTAT}/bet-insights/{kid}").get("data") or {}).get("bi") or []
        except Exception:
            bi = []
        x = _ICGORU[kid] = (time.time(), bi)
    return [str(y.get("f")).strip() for y in x[1][:3] if isinstance(y, dict) and y.get("f")]


def on_mac_topla(durum, simdi):
    """Maç öncesi bülten: başlamasına 30 saatten az kalan maçların son maç sonucu ve alt/üst oranları (maç başlayınca
    bültenden düştüğü için başlamadan önce kaydedilir; 10 dakikada bir yenilenir, son görülen oran kalır)."""
    olaylar = al(f"{SITE}/events?st=1&type=0&version=0")["data"]["events"]
    on = durum.setdefault("on", {})
    for e in olaylar:
        if not e.get("d") or not (simdi.timestamp() - 600 <= e["d"] <= simdi.timestamp() + 30 * 3600):
            continue
        x = {"ad": f"{e.get('hn')} - {e.get('an')}", "d": e["d"], "t": simdi.timestamp(), "au": {}}
        for m in e.get("m") or []:
            kod = f"{m.get('t')}_{m.get('st')}"
            o = {str(y.get("n")): y.get("odd") for y in m.get("o") or []}
            if kod == "1_1" and all(o.get(k) for k in ("1", "0", "2")):
                x["ms"] = [o["1"], o["0"], o["2"]]
            elif kod == "2_101" and m.get("sov") and o.get("Alt") and o.get("Üst"):
                x["au"][str(m["sov"])] = [o["Alt"], o["Üst"]]
        if x.get("ms"):
            on[str(e["i"])] = x
    sinir = simdi.timestamp() - 2 * 86400
    durum["on"] = {k: v for k, v in on.items() if v.get("d", 0) >= sinir}


def skor_oku(sc):
    """Canlı skor kutusu: (ev gol, dep gol, dakika, ev kırmızı, dep kırmızı, durum kodu)."""
    if not sc:
        return None
    ht, at = sc.get("ht") or {}, sc.get("at") or {}
    if ht.get("c") is None or at.get("c") is None:
        return None
    return int(ht["c"]), int(at["c"]), int(sc.get("min") or 0), int(ht.get("rc") or 0), int(at.get("rc") or 0), sc.get("s")


def sonuclandir(o, h, a, ilk):
    """Önerinin sonucu: son skor (h, a) ve öneriden sonraki ilk golü atan (ilk: '1', '2' ya da None)."""
    st, sov, n = o["st"], o.get("sov"), str(o["n"])
    h0, a0 = o["skor"]
    if st == 4:
        return {"1": h > a, "0": h == a, "2": h < a}.get(n)
    if st in (14, 18):
        return (h + a > float(sov)) if n == "Üst" else (h + a < float(sov))
    if st == 34:
        return {"Olmaz": ilk is None, "1": ilk == "1", "2": ilk == "2"}.get(n)
    if st == 131:
        return (h > 0 and a > 0) if n in ("Var", "Evet") else not (h > 0 and a > 0)
    if st == 23:
        return {"1": h - h0 > a - a0, "0": h - h0 == a - a0, "2": h - h0 < a - a0}.get(n)
    return None


def karne(durum):
    v = {}
    for o in durum.get("oneriler", []):
        if o.get("sonuc") is None:
            continue
        for k in ("genel", "yüksek oran" if o["oran"] >= 3.0 else "normal"):
            n, t, e, d = v.get(k, (0, 0, 0.0, 0.0))
            v[k] = (n + 1, t + bool(o["sonuc"]), e + o["p"], d + (o["oran"] if o["sonuc"] else 0.0))
    durum["karne"] = {k: list(x) for k, x in v.items()}
    return v


def dongu(durum, simdi, konu):
    """Bir tur: canlı maçlar, öneriler, sonuçlar."""
    canli = al(f"{SITE}/live-events-for-widget?sportId=1").get("data") or []
    on = durum.get("on", {})
    gonderilen = durum.setdefault("gonderilen", {})
    gun = f"{simdi:%Y-%m-%d}"
    bugun_gonderilen = sum(1 for o in durum.get("oneriler", []) if o.get("gun") == gun and o.get("bildirildi"))
    son = durum.setdefault("son_skor", {})
    yeni = []
    for e in canli:
        sk = skor_oku(e.get("sc"))
        if not sk:
            continue
        h, a, dk, kh, ka, durum_kodu = sk
        kid = str(e.get("i"))
        onceki = son.get(kid)
        son[kid] = [h, a, dk, simdi.timestamp(), str(e.get("mpi") or "")]
        # açık önerilerin "sıradaki gol" sonucu için ilk gol değişimi
        if onceki and (h, a) != (onceki[0], onceki[1]):
            kim = "1" if h > onceki[0] else "2"
            for o in durum.get("oneriler", []):
                if o["canli"] == kid and o.get("sonuc") is None and o.get("ilk_gol") is None and o["t"] < simdi.timestamp():
                    o["ilk_gol"] = kim
        mp = str(e.get("mpi") or "")
        bilgi = on.get(mp) or next((v for v in on.values() if v["ad"] == f"{e.get('hn')} - {e.get('an')}"), None)
        if not bilgi or not 8 <= dk <= 85:
            continue
        lb = beklenti(bilgi)
        if not lb:
            continue
        lh, la = lb
        rh, ra = kalan_beklenti(lh, la, dk, h, a, kh, ka)
        # son 10 dakikanın baskısı: baskı kuran takımın kalan sürede gol bulma hızı biraz artar (en çok %20)
        sh = baski(kid, dk)
        if sh is not None:
            rh *= min(1.2, max(0.85, 1 + 0.5 * (sh - 0.5)))
            ra *= min(1.2, max(0.85, 1 + 0.5 * (0.5 - sh)))
        for m in e.get("m") or []:
            if m.get("s") != 1 or m.get("t") != 4:
                continue
            st, sov = m.get("st"), m.get("sov")
            secenek = [(str(y.get("n")), y.get("odd") or 0) for y in m.get("o") or []]
            if len(secenek) < 2 or any(od <= 1.0 for _, od in secenek):
                continue
            ip_ = adil([od for _, od in secenek])
            for (n, od), ipi in zip(secenek, ip_):
                p = ihtimal(st, sov, n, h, a, rh, ra)
                if p is None or p < 0.08 or od < 1.15:
                    continue
                g = p * od
                yuksek = od >= 3.0
                if g < (ESIK_YUKSEK if yuksek else ESIK) or (yuksek and p < 0.15):
                    continue
                if not (0.03 <= p - ipi <= FARK_UST):
                    continue  # ya fark yok ya da benim bilmediğim bir şey var (sakatlık, oyundan atılma, hava)
                k = f"{kid}|{st}|{sov}|{n}"
                if k in gonderilen and simdi.timestamp() - gonderilen[k] < 20 * 60:
                    continue
                yeni.append((g, e, m, n, od, p, ipi, (h, a, dk, kh, ka), (lh, la, rh, ra, sh), k))
    yeni.sort(key=lambda x: -x[0])
    for g, e, m, n, od, p, ipi, (h, a, dk, kh, ka), (lh, la, rh, ra, sh), k in yeni:
        kid = str(e.get("i"))
        saatte = sum(1 for o in durum.get("oneriler", []) if o["canli"] == kid and simdi.timestamp() - o["t"] < 3600)
        if saatte >= MAC_SAATTE:
            continue
        ev, dep = e.get("hn"), e.get("an")
        ad = bahis_adi(m.get("st"), m.get("sov"), n, ev, dep, h, a)
        kirmizi = (f", kırmızı kart: {ev} {kh}" if kh else "") + (f", {dep} {ka}" if ka else "")
        metin = (f"Dakika {dk}, skor {h}-{a}{kirmizi}.\nÖneri: {ad} · İddaa {od:.2f}\n"
                 f"Neden: maç öncesi oranlara göre beklenen skor {lh:.1f}-{la:.1f} idi; kalan sürede {rh:.1f}-{ra:.1f} gol "
                 f"bekleniyor. Hesabım %{100 * p:.0f} (adil oran {1 / p:.2f}); İddaa'nın oranı %{100 * ipi:.0f} diyor. "
                 f"100 TL'den ortalama {100 * g:.0f} TL.")
        if sh is not None:
            usten = ev if sh >= 0.5 else dep
            metin += f"\nSon 10 dakikada baskı: {usten} %{100 * max(sh, 1 - sh):.0f} (İddaa baskı verisi)."
        notlar = icgoruler(kid)
        if notlar:
            metin += "\nVeri notu: " + notlar[0]
        if od >= 3.0:
            metin += f"\nYüksek oran: 10 denemede yaklaşık {10 * p:.0f} tutar."
        metin += "\nDeneme aşamasında; oynamadan önce İddaa'daki oranın aynı olduğuna bak."
        kayit = {"t": simdi.timestamp(), "gun": f"{simdi:%Y-%m-%d}", "canli": kid, "mpi": str(e.get("mpi") or ""),
                 "mac": f"{ev} - {dep}", "st": m.get("st"), "sov": m.get("sov"), "n": n, "ad": ad, "oran": od,
                 "p": round(p, 4), "iddaa_p": round(ipi, 4), "dk": dk, "skor": [h, a], "sonuc": None, "bildirildi": False,
                 "baski": round(sh, 3) if sh is not None else None, "not": (notlar[0] if notlar else "")}
        if konu and bugun_gonderilen < GUNLUK_EN_COK:
            try:
                u.bildirim_gonder(konu, f"Canlı: {ev} - {dep} ({dk}')", metin, 4, "stopwatch")
                kayit["bildirildi"] = True
                bugun_gonderilen += 1
            except Exception as h_:
                print(f"Bildirim gönderilemedi: {type(h_).__name__}")
        durum.setdefault("oneriler", []).append(kayit)
        gonderilen[k] = simdi.timestamp()
        print(f"{simdi:%H:%M} öneri: {ev} - {dep} dk {dk} {h}-{a}: {ad} @ {od:.2f}, hesap %{100 * p:.0f}, "
              f"İddaa %{100 * ipi:.0f}, dönüş {100 * g:.0f}")
    return len(canli)


def sonuclari_isle(durum, simdi):
    """Bitmiş maçların önerilerini sonuçlandırır: İddaa'nın canlı sonuç servisi (biten maç) ya da canlı bültenden
    düşmüş, son görüldüğünde 88. dakikayı geçmiş ve 15 dakikadır görünmeyen maç."""
    acik = [o for o in durum.get("oneriler", []) if o.get("sonuc") is None]
    if not acik:
        return
    biten = {}
    try:
        d = al(SKOR).get("data") or {}
        olay = d.get("events") or []
        olay = olay if isinstance(olay, list) else list(olay.values())
        harita = {str(x.get("eventId")): str(x.get("mapId") or "") for x in olay if isinstance(x, dict)}
        for k, sc in (d.get("sc") or {}).items():
            sk = skor_oku(sc)
            if sk and (sk[5] or 0) >= 6:  # 6+: maç bitti
                biten[str(k)] = sk
                if harita.get(str(k)):
                    biten[harita[str(k)]] = sk
    except Exception as h:
        print(f"Canlı sonuç servisi okunamadı: {type(h).__name__}")
    son = durum.get("son_skor", {})
    for o in acik:
        sk = biten.get(o["canli"]) or biten.get(o.get("mpi") or "-")
        if not sk:
            s_ = son.get(o["canli"])
            if s_ and s_[2] >= 88 and simdi.timestamp() - s_[3] > 15 * 60:
                sk = (s_[0], s_[1])
        if sk:
            h, a = sk[0], sk[1]
            ilk = o.get("ilk_gol")
            if o["st"] == 34 and ilk is None and (h, a) != tuple(o["skor"]):
                continue  # gol olmuş ama kimin attığını görmedik: sonuçlandırılmaz
            r = sonuclandir(o, h, a, ilk)
            if r is not None:
                o["sonuc"] = bool(r)
                o["son_skor"] = [h, a]


def main():
    KLASOR.mkdir(parents=True, exist_ok=True)
    try:
        durum = json.loads(DOSYA.read_text(encoding="utf-8"))
    except Exception:
        durum = {}
    konu = os.environ.get("NTFY_KONU", "").strip()
    sure = float(os.environ.get("CANLI_SURE", "280")) * 60
    bas = time.time()
    son_on = son_sonuc = 0.0
    turlar = 0
    while time.time() - bas < sure:
        simdi = datetime.now(TR)
        try:
            if time.time() - son_on > 600:
                on_mac_topla(durum, simdi)
                son_on = time.time()
            n_canli = dongu(durum, simdi, konu)
            if time.time() - son_sonuc > 300:
                sonuclari_isle(durum, simdi)
                son_sonuc = time.time()
        except Exception as h:
            print(f"{simdi:%H:%M} tur hatası: {type(h).__name__}: {str(h)[:120]}")
            n_canli = 0
        sinir = simdi.timestamp() - 3 * 86400
        durum["oneriler"] = [o for o in durum.get("oneriler", []) if o["t"] >= sinir]
        durum["son_skor"] = {k: v for k, v in durum.get("son_skor", {}).items() if v[3] >= sinir}
        durum["gonderilen"] = {k: v for k, v in durum.get("gonderilen", {}).items() if v >= sinir}
        karne(durum)
        durum["son_tur"] = simdi.timestamp()
        DOSYA.write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")
        turlar += 1
        if turlar == 1 or turlar % 15 == 0:
            on_ = durum.get("on", {})
            print(f"{simdi:%H:%M} tur {turlar}: canlı maç {n_canli}, maç öncesi gücü bilinen {len(on_)} maç, "
                  f"bugünkü öneri {sum(1 for o in durum.get('oneriler', []) if o.get('gun') == f'{simdi:%Y-%m-%d}')}")
        yakin = any(simdi.timestamp() - 300 <= v.get("d", 0) <= simdi.timestamp() + 5400 for v in durum.get("on", {}).values())
        time.sleep(60 if (n_canli or yakin) else 300)
    sonuclari_isle(durum, datetime.now(TR))
    k = karne(durum)
    DOSYA.write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")
    print(f"Canlı nöbet bitti: {turlar} tur, bugünkü öneri "
          f"{sum(1 for o in durum.get('oneriler', []) if o.get('gun') == f'{datetime.now(TR):%Y-%m-%d}')}; karne: "
          + "; ".join(f"{a}: {n} sonuçlanan, {t} tuttu (hesap {e:.1f} bekliyordu), 100 TL'den {100 * d / n:.0f}"
                      for a, (n, t, e, d) in k.items() if n) )


if __name__ == "__main__":
    main()
