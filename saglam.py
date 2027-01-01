"""En sağlam: İddaa'nın bütün liglerinde (dünya) maç başına en olası bahis. Nöbet (nobet.py) 15 dakikada bir çalıştırır, sayfa "En sağlam" sekmesinde gösterir.

30.12 (kullanıcı: "gelmeyen ligleri getir", "tutma %61-63'e çıkacak, ya da daha fazla"). Maç önü kaynağımız 30 lig veriyordu; Pinnacle tahtası ise İddaa'daki maçların
çoğunu fiyatlıyor. Nöbetin 25-29 Aralık kaydı (447 maç, 8.943 bahis, bütün ligler) sonuçlarla eşlendi:
- Pinnacle'ın payı ayıklanmış ihtimali her dilimde gerçek: %55 dediği 54, %62 dediği 61, %67 dediği 69, %73 dediği 73, %77 dediği 81.
- Pay ayıklama: "üs" yöntemi 50.065 kapanış oranında orantılı yöntemden doğru (favoride orantılı %74 derken gerçek %79). Nöbetin uyarıları ikisinin küçüğünü alır, burada üs kullanılır.
- Seçim (oran ≥ 1.25, ihtimal ≥ %58, ihtimal x oran ≥ 0.86, en olası tek bahis): 214 maçta 152 tuttu (%71, söylenen %66), oran 1.33, 100 TL'den 94 ± 4. İddaa'nın sıradan bahsi 82.
  Bizim kaynağımızda olmayan 135 maçta 88 (%65, söylenen %65). Oranı ≥ 1.40 olanlar 102'de 62 (%61). Her günün ihtimali en yüksek 10'u: 34 maçta 27.
- Kâr yok: İddaa'nın payı %17-20 ve Pinnacle doğru olduğundan ihtimal x oran 0.93'ü geçmiyor.
- Tek maç basamakları (30.12, kullanıcı: "çok az geri dönüş"): İddaa her maçta ayrı pay keser. Aynı 447 maçta hesaplanan dönüş (100 TL'den): 2.5 orana tek maçla 88, iki maçla 80,
  üç maçla 71, dört maçla 63; 5 orana 83, 78, 71, 64, beş maçla 57. O güne dek kuponlarımız ortalama 75 idi. Değeri .87-.90 olan bahisler 162 maçta gerçekten 93 ± 8 döndü, .80 altı 74 ± 5.
  tek_isle: her oran basamağında payı en düşük, tek oynanabilen (MBS 1) bahisler.
- Toplu özel bahisler ("haftanın 10 maçı", "salı maçları") tuzak: 47 seçeneğin hesaplanan değeri 21-99, ortalama ~60."""
import html
import math
import re
from collections import defaultdict
from datetime import datetime, timedelta

ORAN, IHTIMAL, DEGER = 1.25, 0.58, 0.86
SINAMA = (214, 152)
BASAMAK, TEK_DEGER, TEK_UST, TEK_SAYI = ((1.60, 1.90), (1.90, 2.40), (2.40, 3.20), (3.20, 4.50), (4.50, 6.50)), 0.84, 1.10, 3  # .84: iki maçlı kuponun ortalaması .80; .87 ile üst basamaklar boş kalıyordu (30.12: tek oynanabilen bahis 1303'te 364)
AY_YARI = ("2_60", "2_88", "2_77", "2_722", "2_723", "2_36")


def tut(kod, c, n, s):
    """Bahis bu skorda tuttu mu. s: [ev gol, dep gol, ilk yarı ev, ilk yarı dep, toplam korner, ilk yarı korner] (bilinmeyen None). Dönüş: True / False / None."""
    h, a, x, y, k, k1 = (list(s) + [None] * 6)[:6]
    if h is None or a is None:
        return None
    try:
        c = float(c) if c not in (None, "") else 0.0
    except ValueError:
        return None
    ms = lambda p, q: {"1": p > q, "0": p == q, "2": p < q}.get(n)
    cs = lambda p, q: {"1 ve 0": p >= q, "0 ve 2": p <= q, "1 ve 2": p != q}.get(n)
    ou = lambda t: None if t is None or t == c or n not in ("Üst", "Alt") else (t > c) == (n == "Üst")
    if kod in ("1_1", "2_92"):
        return (ms if kod == "1_1" else cs)(h, a)
    if kod in ("2_101", "2_603", "2_604", "2_48"):
        return ou({"2_101": h + a, "2_603": h, "2_604": a, "2_48": k}[kod])
    if kod == "2_49":
        return ou(k1)
    if x is None or y is None or kod not in AY_YARI:
        return None
    if kod in ("2_88", "2_77"):
        return (ms if kod == "2_88" else cs)(x, y)
    return ms(h - x, a - y) if kod == "2_36" else ou({"2_60": x + y, "2_722": x, "2_723": y}[kod])


def ad(kod, c, n, ev, dep):
    """Bahsin düz Türkçesi."""
    y = "İlk yarı " if kod in AY_YARI and kod != "2_36" else ""
    if kod in ("1_1", "2_88", "2_36"):
        t = {"1": ev, "2": dep}.get(n)
        if kod == "1_1":
            return f"{t} kazanır" if t else "Maç berabere"
        if kod == "2_88":
            return f"İlk yarıyı {t} önde kapatır" if t else "İlk yarı berabere"
        return f"İkinci yarıyı {t} kazanır" if t else "İkinci yarı berabere"
    if kod in ("2_92", "2_77"):
        t = {"1 ve 0": f"{ev} kaybetmez", "0 ve 2": f"{dep} kaybetmez", "1 ve 2": "berabere bitmez"}[n]
        return f"{y}{t}" if y or n != "1 ve 2" else "Maç berabere bitmez"
    try:
        s = f"en az {math.floor(float(c)) + 1}" if n == "Üst" else f"en fazla {math.floor(float(c))}" if float(c) > 1 or kod in ("2_48", "2_49") else "gol yok"
    except ValueError:
        s = ""
    if kod in ("2_48", "2_49"):
        return f"{'İlk yarı k' if kod == '2_49' else 'K'}orner {c} {n} ({s} korner)"
    kim = {"2_603": ev, "2_722": ev, "2_604": dep, "2_723": dep}.get(kod)
    return f"{y}{kim + ' ' if kim else ''}{c} {n} ({s if s == 'gol yok' else s + ' gol'})"


def sec(satir):
    """[(kod, çizgi, seçenek, oran, ihtimal, mbs)] -> en olası uygun bahis ya da None."""
    v = [x for x in satir if x[3] >= ORAN and x[4] >= IHTIMAL and x[3] * x[4] >= DEGER]
    return max(v, key=lambda x: (x[4], x[3])) if v else None


def tek_aday(satir):
    """{basamak: en az pay kesilen, tek başına oynanabilen bahis}. Değeri 1.10'u geçen satır eşleştirme hatası sayılır."""
    d = {}
    for x in satir:
        if x[5] <= 1 and TEK_DEGER <= x[3] * x[4] <= TEK_UST:
            b = next((i for i, (a, u_) in enumerate(BASAMAK) if a <= x[3] < u_), None)
            if b is not None and (b not in d or x[3] * x[4] > d[b][3] * d[b][4]):
                d[b] = x
    return d


def tek_isle(durum, maclar, simdi, tz=None):
    """durum["tek"]: günün her oran basamağında en çok TEK_SAYI tek maç; başlamayanlar her turda yeniden seçilir, başlayan kilitlenir. Bir maç günde bir basamakta."""
    an, D = simdi.timestamp(), durum.get("tek", {})
    D = {k: v for k, v in D.items() if an - 150 * 86400 < v["bas"] <= an}
    gun = lambda t: f"{datetime.fromtimestamp(t, tz):%Y-%m-%d}"
    dolu, sayi = {(gun(v["bas"]), k.split("|")[0]) for k, v in D.items()}, defaultdict(int)
    for v in D.values():
        sayi[gun(v["bas"]), v["b"]] += 1
    aday = [(x[3] * x[4], b, x, m) for m in maclar if m["bas"] > an for b, x in tek_aday(m["satir"]).items()]
    for _, b, x, m in sorted(aday, key=lambda z: (-z[0], -z[2][4], str(z[3]["i"]))):
        g = gun(m["bas"])
        if (g, str(m["i"])) in dolu or sayi[g, b] >= TEK_SAYI:
            continue
        dolu.add((g, str(m["i"])))
        sayi[g, b] += 1
        D[f"{m['i']}|{b}"] = {"ev": m["ev"], "dep": m["dep"], "lig": m["lig"], "bas": m["bas"], "kod": x[0], "c": x[1], "n": x[2], "oran": x[3], "p": round(x[4], 4), "mbs": 1, "b": b,
                              "gol": m.get("gol"), "an": round(an), "s": None}
    durum["tek"] = D
    return sum(v["bas"] > an for v in D.values())


def isle(durum, maclar, simdi):
    """maclar: [{"i", "mpi", "ev", "dep", "lig", "bas", "gol", "satir"}]. Her maçın seçimi maç başlayana dek güncellenir; bahis artık uymuyorsa düşer (sayılan, son hali)."""
    D, an = durum.setdefault("saglam", {}), simdi.timestamp()
    say = 0
    for m in maclar:
        k, x = str(m["i"]), sec(m["satir"])
        if m["bas"] <= an:
            continue
        if not x:
            D.pop(k, None)
            continue
        say += 1
        D[k] = {"ev": m["ev"], "dep": m["dep"], "lig": m["lig"], "bas": m["bas"], "kod": x[0], "c": x[1], "n": x[2], "oran": x[3], "p": round(x[4], 4), "mbs": x[5],
                "gol": m.get("gol"), "an": round(an), "s": None}
    sinir = an - 150 * 86400
    durum["saglam"] = {k: v for k, v in D.items() if v["bas"] > sinir}
    return say


def sonuclandir(durum, u, simdi):
    """Biten maçların sonucu İddaa'nın sonuç servisinden; 3 gün gelmezse sayılmaz."""
    an = simdi.timestamp()
    acik = defaultdict(list)
    for d_ in ("saglam", "tek"):
        for k, v in durum.get(d_, {}).items():
            if v["bas"] < an - 110 * 60 and (v["s"] is None or v["s"] != "yok" and v["kod"] in KORNER_KOD and "kor" not in v and v["bas"] > an - 5 * 86400):
                acik[k.split("|")[0]].append(v)
    hepsi = [v for w in acik.values() for v in w]
    yeni = 0
    for g in sorted({datetime.fromtimestamp(v["bas"], u.TR).date() for v in hepsi}):
        u._IDDAA_SONUC.pop(f"{g:%Y%m%d}", None)
        for _, _, sc in u._iddaa_gun_sonuclari(g):
            w = [v for v in acik.get(str(sc.get("id")), []) if v["s"] is None or "kor" not in v]
            if not w or not u.iddaa_bitti(sc):
                continue
            h, a = sc.get("ht") or {}, sc.get("at") or {}
            top = lambda z: h[z] + a[z] if h.get(z) is not None and a.get(z) is not None and (h.get("co") or 0) + (a.get("co") or 0) else None
            for v in w:
                if v["kod"] in KORNER_KOD:
                    v["kor"] = [h["co"], a["co"], h.get("hco"), a.get("hco")] if top("co") is not None else None
                if v["s"] is not None:
                    continue
                r = tut(v["kod"], v["c"], v["n"], [h.get("r"), a.get("r"), h.get("ht"), a.get("ht"), top("co"), top("hco")])
                if r is not None:
                    v["s"], v["skor"], yeni = bool(r), f"{h['r']}-{a['r']}", yeni + 1
    for v in hepsi:
        if v["s"] is None and v["bas"] < an - 3 * 86400:
            v["s"] = "yok"
    return yeni


def karne(durum, hangi="saglam"):
    v = [x for x in durum.get(hangi, {}).values() if x["s"] in (True, False)]
    return {"n": len(v), "tut": sum(x["s"] for x in v), "bek": sum(x["p"] for x in v), "don": sum(x["oran"] * x["s"] for x in v), "oran": sum(x["oran"] for x in v)}


def _sahadaki(D, tk, icerde, kod, c, n, dizin):
    """Takımın bu sezon içerideki (ya da dışarıdaki) maçlarında aynı bahis kaç kez tutardı: (maç, tutan)."""
    slug = next((s for s, L in D.get("lig", {}).items() if any(r[0] == tk for r in L.get("tab") or [])), None)
    s0 = (D["lig"][slug].get("s0") or "9999") if slug else "9999"
    v = []
    for m in dizin.get(tk, []):
        if m[0] >= s0 and m[1 if icerde else 2] == tk:
            y = m[6] if len(m) > 6 and m[6] else [None] * 4
            t = lambda i: y[i] + y[i + 1] if y[i] is not None and y[i + 1] is not None else None
            r = tut(kod, c, n, [m[3], m[4], y[0], y[1], t(2), None])
            if r is not None:
                v.append(r)
    return len(v), sum(v)


def neden(x, D, dizin, benzerlik):
    """Seçimin gerekçesi: piyasanın beklediği gol ve iki takımın bu sezon bu sahalardaki maçlarında aynı bahsin tutma sayısı."""
    s = lambda z: f"{z:.1f}".replace(".", ",")
    c_ = []
    if x.get("gol"):
        a, b = x["gol"]
        c_.append(f"Beklenen gol {x['ev']} {s(a)}, {x['dep']} {s(b)}" + (f" (ilk yarıda toplam {s(0.45 * (a + b))})." if x["kod"] in AY_YARI else "."))
    for f in (D or {}).get("fik", []):
        if abs(f[0] - x["bas"]) <= 1800:
            A, B = (D.get("ad", {}).get(z) or z for z in f[1:3])
            if min(benzerlik(x["ev"], A), benzerlik(x["dep"], B)) >= 0.5:
                (n1, t1), (n2, t2) = _sahadaki(D, f[1], True, x["kod"], x["c"], x["n"], dizin), _sahadaki(D, f[2], False, x["kod"], x["c"], x["n"], dizin)
                if n1 >= 3 and n2 >= 3:
                    c_.append(f"Bu bahis bu sezon {x['ev']} evindeyken {n1} maçta {t1} kez, {x['dep']} deplasmandayken {n2} maçta {t2} kez tuttu.")
                break
    return " ".join(c_)


KORNER_KOD = ("2_48", "2_49")
_s1 = lambda z: f"{z:.1f}".replace(".", ",")


def _korner_ort(v):
    """v: [(takımın korneri, rakibinki, takımın ilk yarı korneri, rakibinki)] -> {"n", "y1", "y2", "mac", "rakip", "top", "top1"}; üç maçtan azsa None.
    İlk yarısı bilinen maçlar yetiyorsa bütün sayılar yalnız onlardan (1. yarı + 2. yarı = maç tutsun)."""
    y = [x for x in v if x[2] is not None and x[3] is not None and x[2] <= x[0] and x[3] <= x[1]]
    v, iki = (y, True) if len(y) >= 3 and len(y) >= 0.6 * len(v) else (v, False)
    if len(v) < 3:
        return None
    o = lambda f: sum(map(f, v)) / len(v)
    return {"n": len(v), "mac": o(lambda x: x[0]), "rakip": o(lambda x: x[1]), "y1": o(lambda x: x[2]) if iki else None, "y2": o(lambda x: x[0] - x[2]) if iki else None,
            "top": [x[0] + x[1] for x in v], "top1": [x[2] + x[3] for x in v] if iki else []}


def korner_gecmisi(x, ham, D, dizin, benzerlik, dis=None):
    """Korner bahsinin altına (01.01.2027 10.36, kullanıcı: "hangi takımın kaç korner kullandığı yazsın, ilk yarı, ikinci yarı, tüm maç"): ev sahibinin bu sezon evinde, deplasmanın dışarıda
    kullandığı korner. dis: u.espn_korner_gecmisi (devresiyle); yoksa ham: {lig: maç satırları}, o da yoksa takım dosyaları (yalnız tüm maç). Dönüş: (ev, dep) ya da None."""
    say = lambda z: int(float(z)) if z not in (None, "") else None
    d_ = tuple(map(_korner_ort, (dis or {}).get((x["ev"], x["dep"])) or ([], [])))  # ESPN: devresi de var
    if all(d_) and all(z["y1"] is not None for z in d_):
        return d_
    en = None
    for maclar in (ham or {}).values():
        ad_ = {m.get("HomeTeam") for m in maclar if m.get("HC") not in (None, "")} - {None}
        if len(ad_) < 4:
            continue
        (b1, A), (b2, B) = (max((benzerlik(x[k], t), t) for t in ad_) for k in ("ev", "dep"))
        if A != B and min(b1, b2) >= 0.6 and (en is None or (b1 + b2, len(maclar)) > en[0]):
            en = ((b1 + b2, len(maclar)), A, B, maclar)
    if en:
        r = [[], []]
        for m in en[3]:
            for i, t in ((0, "HomeTeam"), (1, "AwayTeam")):
                if m.get(t) == en[1 + i]:
                    try:
                        k = [say(m.get(z)) for z in ("HC", "AC", "HC1", "AC1")]
                    except (TypeError, ValueError):
                        continue
                    if k[0] is not None and k[1] is not None and k[0] + k[1] > 0:
                        r[i].append((k[0], k[1], k[2], k[3]) if i == 0 else (k[1], k[0], k[3], k[2]))
        o = tuple(map(_korner_ort, r))
        if all(o) and (all(z["y1"] is not None for z in o) or not all(d_) or min(z["n"] for z in o) >= min(z["n"] for z in d_)):
            return o
    if all(d_):
        return d_
    for f in (D or {}).get("fik", []):
        if abs(f[0] - x["bas"]) <= 1800 and min(benzerlik(x[k], D.get("ad", {}).get(z) or z) for k, z in (("ev", f[1]), ("dep", f[2]))) >= 0.5:
            r = []
            for i, tk in enumerate(f[1:3]):
                s0 = next((L.get("s0") for L in D.get("lig", {}).values() if any(q[0] == tk for q in L.get("tab") or [])), None) or "9999"
                w = [m[6] for m in dizin.get(tk, []) if m[0] >= s0 and m[1 + i] == tk and len(m) > 6 and m[6] and m[6][2] is not None and m[6][3] is not None and m[6][2] + m[6][3] > 0]
                r.append(_korner_ort([(y[2 + i], y[3 - i], None, None) for y in w]))
            return tuple(r) if all(r) else None
    return None


def korner_kutusu(x, g):
    """Korner bahsinin altındaki tablo: takım takım 1. yarı, 2. yarı, maç; bahsin baktığı sütun renkli. Altında aynı bahsin bu maçlarda kaç kez tuttuğu."""
    if not g:
        return "<p class='mk-not'>Bu ligde takım takım korner verimiz yok.</p>"
    e, ilk = html.escape, x["kod"] == "2_49"
    sut = [("1. yarı", "y1"), ("2. yarı", "y2"), ("maç", "mac")] if all(z["y1"] is not None for z in g) else [("maç", "mac")]
    renk = "y1" if ilk else "mac"
    hucre = lambda d, k: f"<b{' class=en' if k == renk else ''}>{_s1(d)}</b>"
    y = [f"<div class='mk-etiket'>Bu sezon kullandığı korner, maç başına</div><div class='korner' style='grid-template-columns:1fr repeat({len(sut)},minmax(46px,auto))'><span></span>"
         + "".join(f"<small>{a}</small>" for a, _ in sut)]
    for k, z, yer in (("ev", g[0], "evinde"), ("dep", g[1], "deplasmanda")):
        y.append(f"<span>{e(x[k])}<small>{yer} {z['n']} maç, rakipleri {_s1(z['rakip'])}</small></span>" + "".join(hucre(z[a], a) for _, a in sut))
    y.append("<span class='top'>İkisinin toplamı</span>" + "".join(hucre(g[0][a] + g[1][a], a) for _, a in sut) + "</div>")
    v = [[tut("2_48", x["c"], x["n"], [0, 0, None, None, t, None]) for t in z["top1" if ilk else "top"]] for z in g]
    if all(v):
        y.append(f"<p class='mk-not'>Bu bahis bu sezon {e(x['ev'])} evindeyken {len(v[0])} maçta {sum(map(bool, v[0]))} kez, {e(x['dep'])} deplasmandayken {len(v[1])} maçta {sum(map(bool, v[1]))} kez tuttu.</p>")
    elif ilk:
        y.append("<p class='mk-not'>Bu ligin kaynağı korneri yarı yarı vermiyor, yalnız tüm maç sayısı var.</p>")
    return "".join(y)


def skor_yazisi(x):
    """Son sonuçlarda skor; korner bahsinde korner sayıları da (bahis ancak onunla doğrulanır)."""
    k = x.get("kor")
    if x["kod"] not in KORNER_KOD or not k:
        return x.get("skor", "")
    return f"{x.get('skor', '')}, korner {k[0]}-{k[1]}" + (f" (ilk yarı {k[2]}-{k[3]})" if k[2] is not None and k[3] is not None else "")


PAY77 = 0.782  # 77. dakikaya kadar atılan gollerin payı (207 bin gol)


def gollu_isle(durum, maclar, simdi):
    """durum["gollu"]: önümüzdeki 30 saatin maçları, iki takımın gol beklentisiyle (30.12 17.21, kullanıcı: "iki takımı karşılaştıracaksın, 77'ye kadar olan golleri söyle").
    15.631 maçta doğru çıktı: en gollü beşte birde 77'ye kadar en az 1 gol %93 dedik, %94 oldu; en az 2 gol %75 / %77; en golsüzde %83 / %84 ve %53 / %54."""
    an = simdi.timestamp()
    durum["gollu"] = [{"ev": m["ev"], "dep": m["dep"], "lig": m["lig"], "bas": m["bas"], "gol": m["gol"], "oran": m.get("oran") or {}}
                      for m in sorted(maclar, key=lambda m: m["bas"]) if m.get("gol") and an < m["bas"] < an + 30 * 3600]
    durum["gollu_t"] = an
    return len(durum["gollu"])


GOL_ORAN = {("2_101", "1.5", "Üst"): "u15", ("2_101", "2.5", "Üst"): "u25", ("2_101", "2.5", "Alt"): "a25", ("2_101", "3.5", "Üst"): "u35", ("2_89", "", "Var"): "kg",
            ("1_1", "", "1"): "1", ("1_1", "", "0"): "0", ("1_1", "", "2"): "2"}


def gol_oranlari(ie, sov_):
    """Maçın İddaa oranları, doğrudan bültenden. 31.12 (kullanıcı: "en gollü maçların oranı yazmıyor, yazsın"): eskiden yalnız Pinnacle'la eşleşen 1.5 Üst yazılıyordu;
    İddaa en gollü maçlarda onu kapatıyor (30 saatteki 71 maçın 37'sinde açık; 2.5 Üst 66, KG Var 70). 1.00 kapalı demek, yazılmaz."""
    r = {}
    for p in ie.get("m") or []:
        kod, sov = f"{p.get('t')}_{p.get('st')}", sov_(p.get("sov")) if p.get("sov") not in (None, "") else ""
        for o in p.get("o") or []:
            k = GOL_ORAN.get((kod, sov, str(o.get("n"))))
            if k and (o.get("odd") or 0) > 1.01:
                r[k] = o["odd"]
    return r


def kutu(ad_, deger):
    return f"<span><small>{ad_}</small>{deger}</span>"


def oran_kutulari(o, az=False):
    """İddaa oranları kutu kutu; az: az gollü liste (2.5 Alt önde)."""
    y = [kutu(a, f"{o[k]:.2f}") for k, a in ((("a25", "2.5 Alt"), ("u25", "2.5 Üst"), ("u15", "1.5 Üst"), ("kg", "KG Var")) if az else
                                              (("u15", "1.5 Üst"), ("u25", "2.5 Üst"), ("u35", "3.5 Üst"), ("kg", "KG Var"))) if o.get(k)]
    ms = [kutu(f"MS {k}", f"{o[k]:.2f}") for k in "102" if o.get(k)]
    return "".join(f"<div class='kutular oranlar'>{''.join(v)}</div>" for v in (y, ms) if v)


def bahis_kutusu(bahis, oran, p, mbs=1, etiket=""):
    """Seçilen bahis, oranı ve tutma çubuğu (31.12, kullanıcı: "kutucuklu, modern")."""
    return ((f"<div class='mk-etiket'>{etiket}</div>" if etiket else "") + f"<div class='mk-bahis'><span>{html.escape(bahis)}</span><b>{oran:.2f}</b></div>"
            f"<div class='mk-olc'><i style='width:{100 * p:.0f}%'></i></div><div class='mk-alt'><span>tutma <b>%{100 * p:.0f}</b></span>"
            + (f"<span>en az {mbs} maçlık kuponda</span>" if mbs > 1 else "") + "</div>")


def gol77(a, b):
    """(77'ye kadar en az 1 gol, en az 2 gol, ilk golü ev sahibinin atması - gol olursa)"""
    m = (a + b) * PAY77
    return 1 - math.exp(-m), 1 - math.exp(-m) * (1 + m), a / (a + b)


def gollu_bolumu(durum, simdi, zaman):
    e, v = html.escape, [x for x in durum.get("gollu", []) if x["bas"] > simdi.timestamp() and min(x["gol"]) > 0]
    if not v:
        return ""
    bug = min(zaman(x["bas"]).date() for x in v)
    v = [x for x in v if zaman(x["bas"]).date() == bug]

    def satir(x, az=False):
        b1, b2, ev_ = gol77(*x["gol"])
        ilk = f"{x['ev']} %{100 * ev_:.0f}" if ev_ >= .55 else f"{x['dep']} %{100 * (1 - ev_):.0f}" if ev_ <= .45 else "ortada"
        g = [f"{z:.1f}".replace(".", ",") for z in x["gol"]]
        az_ = [" class='az'" if x["gol"][i] < x["gol"][1 - i] else "" for i in (0, 1)]
        return (f"<li class='mk'><div class='mk-ust'><b>{zaman(x['bas']):%H:%M}</b><span>{e(x['lig'] or '')}</span><span class='mk-sag'>beklenen gol</span></div>"
                f"<div class='mk-skor'><span>{e(x['ev'])}</span><b{az_[0]}>{g[0]}</b><span>{e(x['dep'])}</span><b{az_[1]}>{g[1]}</b></div>"
                f"<div class='kutular'>{kutu('77. dakikaya kadar 1+ gol', f'%{100 * b1:.0f}')}{kutu('77. dakikaya kadar 2+ gol', f'%{100 * b2:.0f}')}</div>"
                + (f"<div class='mk-etiket'>İddaa oranları</div>{oran_kutulari(x['oran'], az) or '<p class=mk-not>Şu an hepsi kapalı.</p>'}" if "oran" in x else "")
                + f"<div class='mk-alt'><span>ilk golü atması daha olası: <b>{e(ilk)}</b></span></div></li>")
    pl = [x for x in v if (x["lig"] or "").startswith("İngiltere Premier")]
    ob = sorted((x for x in v if x not in pl), key=lambda x: -sum(x["gol"]))
    y = ["<section class='liste-bolum'><h2>İki takım karşılaştırması: gol beklentisi</h2><p>Her maç için iki takımın atması beklenen gol. 15.631 maçta denendi: 77. dakikaya kadar en az 2 gol için "
         "%75 dediğimizde %77, %53 dediğimizde %54 çıktı.</p>"]
    if pl:
        y.append(f"<h3>Premier Lig ({bug:%d.%m})</h3><ul class='ms-liste'>{''.join(map(satir, sorted(pl, key=lambda x: -sum(x['gol']))))}</ul>")
    if ob:
        y.append(f"<h3>Öbür liglerde en gollü {min(10, len(ob))} maç</h3><ul class='ms-liste'>{''.join(map(satir, ob[:10]))}</ul>")
    if len(ob) > 14:
        y.append(f"<details><summary><b>En az gol beklenen 5 maç</b></summary><ul class='ms-liste'>{''.join(satir(x, True) for x in ob[:-6:-1])}</ul></details>")
    ne = f"Oranların okunduğu saat: {zaman(durum['gollu_t']):%H:%M}. " if durum.get("gollu_t") else ""
    return "".join(y) + f"<p><small>{ne}1.5 Üst yazmayan maçta İddaa o bahsi açmamış ya da kapatmış. İlk gol yüzdesi, maçta gol olursa diye okunur. İddaa oranı bu beklentiyi zaten içerir; liste bilgi içindir.</small></p></section>"


def tek_bolumu(durum, satir, simdi, zaman):
    """Sayfa: her oran basamağında, 100 TL'den en çok dönen tek maçlar; en yakın gün."""
    an, T = simdi.timestamp(), durum.get("tek", {})
    v = [x for x in T.values() if x["bas"] > an and x["s"] is None]
    g = min((zaman(x["bas"]).date() for x in v), default=None)
    v = [x for x in v if zaman(x["bas"]).date() == g]
    k = karne(durum, "tek")
    if not v and not k["n"]:
        return ""
    y = [f"<section class='liste-bolum'><h2>Her orana tek maç</h2><p>İddaa her maçta ayrı pay keser; kupona maç ekledikçe geri dönüş düşer. 447 maçta hesaplandı, <b>toplam 2.5 oranda</b> 100 TL'den ortalama dönen: "
         "tek maç <b>88</b>, iki maç 80, üç maç 71, dört maç 63 TL. Burada her oran için payı en az kesilen, tek başına oynanabilen maçlar var.</p>"]
    if k["n"]:
        y.append(f"<p><b>Karnesi (30 Aralık'tan beri): {k['n']} maçta {k['tut']} tuttu</b>; {k["bek"]:.1f} bekliyorduk. 100 TL'den ortalama {100 * k['don'] / k['n']:.0f} TL.</p>")
    if g:
        y.append(f"<h3>{'Bugün' if g == simdi.astimezone(zaman(an).tzinfo).date() else f'{g:%d.%m}'}</h3>")
    for b, (a, c) in enumerate(BASAMAK):
        w = sorted((x for x in v if x["b"] == b), key=lambda x: -x["oran"] * x["p"])
        if w:
            o = sum(x["oran"] * x["p"] for x in w) / len(w)
            y.append(f"<p><b>{a:.2f} - {c:.2f} oran</b> <small>100 TL'den ortalama {100 * o:.0f} TL döner</small></p><ul class='ms-liste'>{''.join(map(satir, w))}</ul>")
    son = sorted((x for x in T.values() if x["s"] in (True, False)), key=lambda x: -x["bas"])[:30]
    if son:
        y.append("<details><summary><b>Son sonuçlar</b></summary><ul class='sonuc-liste'>" + "".join(
            f"<li>{'✅' if x['s'] else '❌'} {html.escape(x['ev'])} - {html.escape(x['dep'])} {html.escape(skor_yazisi(x))}: "
            f"{html.escape(ad(x['kod'], x['c'], x['n'], x['ev'], x['dep']))} · {x['oran']:.2f}</li>" for x in son) + "</ul></details>")
    return "".join(y) + "<p><small>100'ün altı uzun vadede kayıp demek. Bu liste kaybı en aza indirir, kâr ettirmez.</small></p></section>"


def sayfa(durum, D, u, simdi, ham=None, korner=None):
    e, an = html.escape, simdi.timestamp()
    v = [x for x in durum.get("saglam", {}).values() if x["bas"] > an and x["s"] is None]
    dz = {}
    if D:
        import takim
        dz = takim.dizin(D)
    zaman = lambda t: datetime.fromtimestamp(t, u.TR)
    gunler = defaultdict(list)
    for x in v:
        gunler[zaman(x["bas"]).date()].append(x)
    k = karne(durum)
    top = [f"<section class='liste-bolum'><h2>En sağlam</h2><p>İddaa'daki bütün liglerden, maç başına tek bahis: tutma ihtimali en yüksek olan ve oranı bunu karşılayan. "
           f"25-29 Aralık'ta denenince {SINAMA[0]} maçta {SINAMA[1]} tuttu (%{100 * SINAMA[1] / SINAMA[0]:.0f}, ortalama oran 1.33). Uzun vadede %65-68 bekle.</p>"]
    if k["n"]:
        top.append(f"<p><b>Karnesi (30 Aralık'tan beri): {k['n']} maçta {k['tut']} tuttu (%{100 * k['tut'] / k['n']:.0f})</b>; biz %{100 * k['bek'] / k['n']:.0f} demiştik. "
                   f"Ortalama oran {k['oran'] / k['n']:.2f}, 100 TL'den ortalama {100 * k['don'] / k['n']:.0f} TL.</p>")
    top.append("<p><small>Seçimler maç başlayana dek yenilenir, maça yakın bak. Çok tutar ama oranı düşüktür, tek başına kâr ettirmez.</small></p>")

    def satir(x):
        kor = korner_kutusu(x, korner_gecmisi(x, ham, D, dz, u._benzerlik, korner)) if x["kod"] in KORNER_KOD else ""
        ned = neden(x, None if kor else D, dz, u._benzerlik)
        return (f"<li class='mk'><div class='mk-ust'><b>{zaman(x['bas']):%H:%M}</b><span>{e(x['lig'] or '')}</span></div><div class='mk-ad'>{e(x['ev'])} - {e(x['dep'])}</div>"
                + bahis_kutusu(ad(x['kod'], x['c'], x['n'], x['ev'], x['dep']), x['oran'], x['p'], x["mbs"]) + kor + (f"<p class='mk-not'>{e(ned)}</p>" if ned else "") + "</li>")
    for g in sorted(gunler)[:3]:
        w = sorted(gunler[g], key=lambda x: -x["p"])
        b = "Bugün" if g == simdi.date() else "Yarın" if g == simdi.date() + timedelta(days=1) else f"{g:%d.%m}"
        top.append(f"<h3>{b}: en sağlam {min(10, len(w))}</h3><ul class='ms-liste'>{''.join(map(satir, w[:10]))}</ul>")
        if w[10:]:
            top.append(f"<details><summary><b>Öbür {len(w) - 10} maç</b></summary><ul class='ms-liste'>{''.join(map(satir, w[10:]))}</ul></details>")
    if not v:
        top.append("<p>Şu an seçim yok. Liste 09:00 ile 23:45 arasında 15 dakikada bir hazırlanır.</p>")
    son = sorted((x for x in durum.get("saglam", {}).values() if x["s"] in (True, False)), key=lambda x: -x["bas"])[:40]
    if son:
        top.append("<details><summary><b>Son sonuçlar</b></summary><ul class='sonuc-liste'>" + "".join(
            f"<li>{'✅' if x['s'] else '❌'} {e(x['ev'])} - {e(x['dep'])} {e(skor_yazisi(x))}: {e(ad(x['kod'], x['c'], x['n'], x['ev'], x['dep']))} · {x['oran']:.2f}</li>" for x in son) + "</ul></details>")
    if D:
        top.append("<p><small>Takım verisi: <a href='https://sportscore.com' rel='nofollow noopener' target='_blank'>Powered by SportScore</a></small></p>")
    return gollu_bolumu(durum, simdi, zaman) + tek_bolumu(durum, satir, simdi, zaman) + "".join(top) + "</section>"
