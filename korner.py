"""Korner uzmanı (30.12, kullanıcı: "tahminlerimizi isabetli yapacak elle tutulur bir yorum gücü"). Kupon hattından ayrı çalışır.

Neden korner: 38 maç, 730 sonuçlanan İddaa korner bahsinde sonucu hesabımız açıklıyor (ağırlık 1.95 ± 0.74), İddaa'nın kendi ihtimali üstüne bir şey katmıyor
(-0.56 ± 0.57). Gol bahislerinde durum tersine. Hesap 11.055 maçlık arşivde söylediği kadar tutuyor (toplam korner: 55 dediği 56, 64 dediği 66, 73 dediği 71).
Seçim: maç başına bir bahis, ihtimal x oran en az 0.93 olanların en olası olanı. İhtimali %52'den, oranı 1.40'tan az olan seçilmez. Kayıtta 21 maçta 16 tuttu (%76, ortalama oran 1.57, başa baş %64); hesabın kendi beklentisi %64.

İki düzeltme: ilk yarı korner payı 0.45 değil 0.486 (İddaa sonuçları, 200 maç); taraf bahislerinde (kim daha çok, handikap) hesap %10 fazla emin (arşiv eğimi 0.88-0.91)."""
import html, json, math
from datetime import datetime

LIGLER = ("E0", "E1", "E2", "E3", "SC0", "SP1", "I1", "I2", "D1", "D2", "F1", "N1", "B1", "P1", "T1", "G1")
PAZAR = ("2_48", "2_49", "2_52", "2_53", "2_822", "2_823", "2_863", "2_67")
ILK_PAY, GUVEN, DEGER = 0.486, 0.9, 0.93     # hesabın payı (kalanı İddaa'nın), en az ihtimal x oran
ORAN, EN_AZ, FARK_UST = (1.40, 2.60), 0.52, 0.30
SAAT = 40                                      # kaç saat içindeki maçlar
AD = {"N. Madeira": "Nacional", "Nacional da Madeira": "Nacional", "CF Estrela": "Estrela", "Sporting Lizbon": "Sp Lisbon", "Sporting de Braga": "Sp Braga", "Braga": "Sp Braga",
      "St. Truidense": "St Truiden", "Zulte Waregem": "Waregem", "Union SG": "St. Gilloise", "Manchester United": "Man United", "Manchester City": "Man City",
      "Nottingham Forest": "Nott'm Forest", "Wolverhampton": "Wolves", "Verona": "Verona", "Hellas Verona": "Verona", "Athletic Bilbao": "Ath Bilbao", "Atletico Madrid": "Ath Madrid",
      "Atlético Madrid": "Ath Madrid", "Real Sociedad": "Sociedad", "PSG": "Paris SG", "Paris Saint Germain": "Paris SG", "Bayern Münih": "Bayern Munich", "B. Leverkusen": "Leverkusen",
      "B. Mönchengladbach": "M'gladbach", "Standard Liege": "Standard", "Vitoria Guimaraes": "Guimaraes", "Avs": "AVS", "Estoril Praia": "Estoril", "Dundee Utd": "Dundee United", "Ss Arezzo": "Arezzo"}


def _lo(p):
    p = min(0.985, max(0.015, p))
    return math.log(p / (1 - p))


def _ex(z):
    return 1 / (1 + math.exp(-z))


def dagilim(mu, phi, n=36):
    """Ortalaması mu, varyansı phi x mu olan sayımın dağılımı."""
    r = mu / (phi - 1) if phi > 1.02 else None
    p, v = math.exp(-mu) if r is None else (1 / phi) ** r, []
    for i in range(n):
        v.append(p)
        p *= mu / (i + 1) if r is None else (i + r) / (i + 1) * (1 - 1 / phi)
    return v


def olasiliklar(kod, cizgi, md):
    """Pazarın seçeneklerinin hesaplanan ihtimali: {seçenek: p}. md: {"ev", "dep", "phi_tek", "phi_top"} beklenen kornerler."""
    ilk = kod in ("2_49", "2_53")
    k = ILK_PAY if ilk else 1.0
    a, b = md["ev"] * k, md["dep"] * k
    c = float(cizgi) if cizgi else 0.0
    if kod in ("2_48", "2_49", "2_822", "2_823"):
        mu, phi = (a + b, md["phi_top"]) if kod in ("2_48", "2_49") else (a if kod == "2_822" else b, md["phi_tek"])
        u = sum(p for i, p in enumerate(dagilim(mu, phi)) if i > c)
        return {"Üst": u, "Alt": 1 - u}
    if kod == "2_67":
        v = dagilim(a + b, md["phi_top"])
        return {"0-8": sum(v[:9]), "9-11": sum(v[9:12]), "12+": sum(v[12:])}
    x, y = dagilim(a, md["phi_tek"]), dagilim(b, md["phi_tek"])
    ev = sum(p * q for i, p in enumerate(x) for j, q in enumerate(y) if i + c > j)
    dep = sum(p * q for i, p in enumerate(x) for j, q in enumerate(y) if i + c < j)
    s = {"1": ev, "2": dep} if kod == "2_863" else {"1": ev, "0": 1 - ev - dep, "2": dep}
    s = {n: _ex(0.9 * _lo(p)) for n, p in s.items()}
    return {n: p / sum(s.values()) for n, p in s.items()}


def bahis_adi(kod, cizgi, n, ev, dep):
    c = cizgi or ""
    if kod in ("2_48", "2_49"):
        return f"{'İlk yarı toplam' if kod == '2_49' else 'Toplam'} korner {c} {n}"
    if kod in ("2_822", "2_823"):
        return f"{ev if kod == '2_822' else dep} korneri {c} {n}"
    if kod == "2_67":
        return f"Toplam korner {n}"
    if kod == "2_863":
        return f"Korner handikap ({float(c):+g}) {ev if n == '1' else dep}"
    return ("İlk yarı " if kod == "2_53" else "") + ("korner eşit" if n == "0" else f"daha çok korneri {ev if n == '1' else dep} kullanır")


def tuttu(kod, cizgi, n, r):
    """Sonuç satırı {"HC", "AC", "HC1", "AC1"} -> True / False / None (sayı yok)."""
    h, a = (r.get("HC1"), r.get("AC1")) if kod in ("2_49", "2_53") else (r.get("HC"), r.get("AC"))
    if h is None or a is None:
        return None
    h, a, c = float(h), float(a), float(cizgi) if cizgi else 0.0
    if kod in ("2_48", "2_49", "2_822", "2_823"):
        t = h + a if kod in ("2_48", "2_49") else h if kod == "2_822" else a
        return (t > c) == (n == "Üst")
    if kod == "2_67":
        return {"0-8": h + a <= 8, "9-11": 9 <= h + a <= 11, "12+": h + a >= 12}.get(n)
    return {"1": h + c > a, "2": h + c < a, "0": h + c == a}.get(n)


def sec(pazarlar, md):
    """pazarlar: {(kod, çizgi): {seçenek: oran}}. Döner: bütün değerli bahisler, en olası önce."""
    v = []
    for (kod, c), o in pazarlar.items():
        P = olasiliklar(kod, c, md)
        if set(o) != set(P) or any(not x or x <= 1.01 for x in o.values()):
            continue  # yarısı kapalı pazar
        T = sum(1 / x for x in o.values())
        for n, od in o.items():
            q, pi = P[n], 1 / od / T
            p = _ex(_lo(pi) + GUVEN * (_lo(q) - _lo(pi)))
            if ORAN[0] <= od <= ORAN[1] and p >= EN_AZ and p * od >= DEGER and abs(p - pi) <= FARK_UST:
                v.append({"kod": kod, "c": c, "n": n, "oran": od, "p": round(p, 4), "pi": round(pi, 4)})
    return sorted(v, key=lambda x: -x["p"])


def yorum(b, md, ev, dep):
    """Bahsin gerekçesi, iki takımın kendi rakamlarıyla."""
    e, d = md["e"], md["d"]
    s = lambda x: f"{x:.1f}".replace(".", ",")
    t = [f"{ev} maç başına {s(e[2])} korner kullanıyor, {s(e[3])} veriyor. {dep} {s(d[2])} kullanıyor, {s(d[3])} veriyor.",
         f"Bu eşleşmede beklenen: {ev} {s(md['ev'])}, {dep} {s(md['dep'])}, toplam {s(md['ev'] + md['dep'])}"
         + (f" (ilk yarıda {s((md['ev'] + md['dep']) * ILK_PAY)})" if b["kod"] in ("2_49", "2_53") else "") + "."]
    if b["kod"] in ("2_48", "2_49", "2_822", "2_823"):
        mu = {"2_48": md["ev"] + md["dep"], "2_49": (md["ev"] + md["dep"]) * ILK_PAY, "2_822": md["ev"], "2_823": md["dep"]}[b["kod"]]
        t.append(f"İddaa çizgiyi {b['c']}'e koymuş, beklentimiz bunun {s(abs(mu - float(b['c'])))} {'üstünde' if mu > float(b['c']) else 'altında'}.")
    t.append(f"Tutma ihtimali bize göre %{100 * b['p']:.0f}, İddaa'nın oranına göre %{100 * b['pi']:.0f}.")
    return " ".join(t)


def oku(u):
    try:
        return json.loads((u.veri_klasoru() / "korner_uzman.json").read_text(encoding="utf-8"))
    except Exception:
        return {"mac": {}}


def karne(D):
    v = [x for x in D["mac"].values() if x.get("sonuc") in (True, False)]
    return len(v), sum(x["sonuc"] for x in v), sum(1 / x["oran"] for x in v), sum(x["p"] for x in v), sum(x["oran"] * x["sonuc"] for x in v)


def calis(u, simdi):
    D, an = oku(u), simdi.timestamp()
    bitmis = 0
    for k, x in D["mac"].items():  # sonuçlar: İddaa'nın kendi korner sayısı
        if x.get("sonuc") is None and x["d"] + 2.4 * 3600 < an < x["d"] + 6 * 86400:
            try:
                r = u.iddaa_sonucu_tamamla(datetime.fromtimestamp(x["d"], u.TR).date(), x["ev"], x["dep"], None)
            except Exception:
                r = None
            s = tuttu(x["kod"], x["c"], x["n"], r) if r else None
            if s is not None:
                x["sonuc"], x["olan"], bitmis = bool(s), [r.get("HC"), r.get("AC"), r.get("HC1"), r.get("AC1")], bitmis + 1
    olay = [e for e in u.iddaa_bulteni(None) if e.get("d") and an + 600 < e["d"] < an + SAAT * 3600 and e.get("hn") and e.get("an")]
    y = simdi.year if simdi.month >= 7 else simdi.year - 1
    kod, ham, dizin = f"{y % 100:02d}{(y + 1) % 100:02d}", {}, {}
    adlar = {e[k] for e in olay for k in ("hn", "an")}
    for l_ in LIGLER:
        try:
            v = [r for r in u._csv_coz(u._saklanan_indir(f"{u.FDCO}/mmz4281/{kod}/{l_}.csv", f"fdco_{l_}_{kod}.csv", 12 * 3600)) if r.get("HomeTeam") and r.get("AwayTeam")]
        except Exception as h:
            print(f"Korner uzmanı: {l_} sezon dosyası alınamadı ({type(h).__name__})")
            continue
        tk = {r[k] for r in v for k in ("HomeTeam", "AwayTeam")}
        es = {n: t for t, z in u.ad_esle(tk, adlar).items() for n in z}
        es.update({n: t for n, t in AD.items() if n in adlar and t in tk})
        ham[l_] = v
        for e in olay:
            for x, z in ((e["hn"], e["an"]), (e["an"], e["hn"])):  # rakibi bu ligde bulunan takımın adı farklı yazılmışsa en benzeyeni
                if z in es and x not in es:
                    en = max(tk, key=lambda t: u._benzerlik(x, t))
                    if u._benzerlik(x, en) >= 0.6:
                        es[x] = en
            if es.get(e["hn"]) and es.get(e["an"]) and es[e["hn"]] != es[e["an"]]:
                dizin.setdefault(str(e["i"]), (e, l_, es[e["hn"]], es[e["an"]]))
    kullan = {l_: ham[l_] for l_ in {x[1] for x in dizin.values()}}
    if kullan:
        u.gecen_sezon_yukle(kullan, kod, None)
    say = {"eşleşen maç": len(dizin), "korner açılmış": 0, "öneri": 0, "sonuçlanan": bitmis}
    for i, (e, l_, H, A) in dizin.items():
        o = {}
        for m in e.get("m") or []:
            if f"{m.get('t')}_{m.get('st')}" in ("1_1", "2_101") and (m.get("st") == 1 or str(m.get("sov")) == "2.5"):
                o.update({("ms" if m["st"] == 1 else "ou", str(z.get("n"))): z.get("odd") for z in m.get("o") or []})
        try:
            if o.get(("ms", "1")) and o.get(("ms", "2")) and o.get(("ou", "Alt")) and o.get(("ou", "Üst")):
                u.KORNER_ORAN[(H, A)] = (math.log(o[("ms", "2")] / o[("ms", "1")]), math.log(o[("ou", "Alt")] / o[("ou", "Üst")]))
            md = u.stat_modeli(ham[l_], H, A, "C")
            d_ = u.iddaa_ayrinti(e["i"]) if md else None
        except Exception as h:
            print(f"Korner uzmanı: {e['hn']} - {e['an']} okunamadı ({type(h).__name__}: {str(h)[:60]})")
            continue
        P, mbs = {}, {}
        for m in (d_ or {}).get("m") or []:
            k = f"{m.get('t')}_{m.get('st')}"
            if k in PAZAR and m.get("s", 1) == 1:
                kk = (k, u._sov(m.get("sov")))
                P[kk], mbs[kk] = {str(z.get("n")): z.get("odd") for z in m.get("o") or []}, m.get("mbc") or (d_ or {}).get("mbc") or 1
        if not P:
            continue
        say["korner açılmış"] += 1
        v = sec(P, md)
        if not v:
            if D["mac"].get(i, {}).get("sonuc") is None:
                D["mac"].pop(i, None)  # oran düştü, değer kalmadı
            continue
        b = v[0]
        say["öneri"] += 1
        D["mac"][i] = {**b, "ev": e["hn"], "dep": e["an"], "lig": l_, "d": e["d"], "t": an, "mbs": mbs.get((b["kod"], b["c"]), 1), "ad": bahis_adi(b["kod"], b["c"], b["n"], e["hn"], e["an"]),
                       "yorum": yorum(b, md, e["hn"], e["an"]), "mu": [round(md["ev"], 2), round(md["dep"], 2)], "sonuc": None}
    D["mac"] = {k: x for k, x in D["mac"].items() if x["d"] > an - 400 * 86400}
    D["t"] = an
    (u.veri_klasoru() / "korner_uzman.json").write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    n, tut, gerek, bek, don = karne(D)
    print(f"Korner uzmanı: {say}; karne {n} maçta {tut} tuttu (gereken {gerek:.1f}, beklenen {bek:.1f})")
    return D


def ozet(u, simdi):
    """Ana sayfanın başındaki kısa bağlantı; açık seçim yoksa boş."""
    n = sum(x["d"] > simdi.timestamp() and x.get("sonuc") is None for x in oku(u)["mac"].values())
    return f"<p><button onclick=\"sekme('korner')\">Korner uzmanı: {n} maçta seçim var</button></p>" if n else ""


def sayfa(u, simdi):
    """Sayfadaki Korner sekmesi."""
    D, an, e = oku(u), simdi.timestamp(), html.escape
    n, tut, gerek, bek, don = karne(D)
    acik = sorted((x for x in D["mac"].values() if x["d"] > an and x.get("sonuc") is None), key=lambda x: x["d"])
    biten = sorted((x for x in D["mac"].values() if x.get("sonuc") in (True, False)), key=lambda x: -x["d"])[:20]
    zaman = lambda t: datetime.fromtimestamp(t, u.TR)
    li = "".join(f"<li><b>{e(x['ev'])} - {e(x['dep'])}</b> <small>{e(u.LIGLER.get(x['lig'], x['lig']))}, {zaman(x['d']):%d.%m %H.%M}</small><br>"
                 f"<b>{e(x['ad'])}</b> · oran {x['oran']:.2f} · tutma %{100 * x['p']:.0f}" + (f" · en az {x['mbs']} maç" if x["mbs"] > 1 else "") + f"<br><small>{e(x['yorum'])}</small></li>" for x in acik)
    gec = "".join(f"<li>{'✅' if x['sonuc'] else '❌'} {e(x['ev'])} - {e(x['dep'])}: {e(x['ad'])} · {x['oran']:.2f} <small>(korner {x['olan'][0]}-{x['olan'][1]})</small></li>" for x in biten)
    kr = (f"Bu bölümün kendi karnesi: {n} maçta {tut} tuttu (%{100 * tut / n:.0f}), 100 TL'den ortalama {100 * don / n:.0f} TL." if n else "Bu bölümün kendi karnesi 30 Aralık'ta başladı.")
    return (f"<section><h2>Korner uzmanı</h2><p>Korner, İddaa'nın oranı en zayıf kurduğu pazar: hesabımız ayrıldığında haklı çıkıyor. Her maçın en olası, oranı da değen tek korner bahsi, "
            f"iki takımın kendi rakamlarıyla. Eski kayıtta böyle 21 maçın 16'sı tuttu (%76, ortalama oran 1.57); 3 günlük kayıt, uzun vadede %62-65 beklenir.</p><p><b>{kr}</b></p>"
            + (f"<ul class='ms-liste'>{li}</ul>" if li else "<p>Önümüzdeki 40 saatte korner bahsi açılmış uygun maç yok. İddaa korneri genelde Premier Lig, Championship, Serie B, Portekiz, Belçika "
               "ve tatilden dönen büyük liglerde açar.</p>") + (f"<details><summary><b>Son sonuçlar</b></summary><ul class='ms-liste'>{gec}</ul></details>" if gec else "") + "</section>")


if __name__ == "__main__":  # yayinla.py sayfadan önce çalıştırır
    import importlib.util
    from importlib.machinery import SourceFileLoader
    from pathlib import Path
    _y = SourceFileLoader("kupon_uygulamasi", str(Path(__file__).resolve().with_name("KuponUygulamasi.pyw")))
    u_ = importlib.util.module_from_spec(importlib.util.spec_from_loader("kupon_uygulamasi", _y))
    _y.exec_module(u_)
    calis(u_, datetime.now(u_.TR))
