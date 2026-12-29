"""En sağlam: İddaa'nın bütün liglerinde (dünya) maç başına en olası bahis. Nöbet (nobet.py) 15 dakikada bir çalıştırır, sayfa "En sağlam" sekmesinde gösterir.

30.12 (kullanıcı: "gelmeyen ligleri getir", "tutma %61-63'e çıkacak, ya da daha fazla"). Maç önü kaynağımız 30 lig veriyordu; Pinnacle tahtası ise İddaa'daki maçların
çoğunu fiyatlıyor. Nöbetin 25-29 Aralık kaydı (447 maç, 8.943 bahis, bütün ligler) sonuçlarla eşlendi:
- Pinnacle'ın payı ayıklanmış ihtimali her dilimde gerçek: %55 dediği 54, %62 dediği 61, %67 dediği 69, %73 dediği 73, %77 dediği 81.
- Pay ayıklama: "üs" yöntemi 50.065 kapanış oranında orantılı yöntemden doğru (favoride orantılı %74 derken gerçek %79). Nöbetin uyarıları ikisinin küçüğünü alır, burada üs kullanılır.
- Seçim (oran ≥ 1.25, ihtimal ≥ %58, ihtimal x oran ≥ 0.86, en olası tek bahis): 214 maçta 152 tuttu (%71, söylenen %66), oran 1.33, 100 TL'den 94 ± 4. İddaa'nın sıradan bahsi 82.
  Bizim kaynağımızda olmayan 135 maçta 88 (%65, söylenen %65). Oranı ≥ 1.40 olanlar 102'de 62 (%61). Her günün ihtimali en yüksek 10'u: 34 maçta 27.
- Kâr yok: İddaa'nın payı %17-20 ve Pinnacle doğru olduğundan ihtimal x oran 0.93'ü geçmiyor.
- Toplu özel bahisler ("haftanın 10 maçı", "salı maçları") tuzak: 47 seçeneğin hesaplanan değeri 21-99, ortalama ~60."""
import html
import math
import re
from collections import defaultdict
from datetime import datetime, timedelta

ORAN, IHTIMAL, DEGER = 1.25, 0.58, 0.86
SINAMA = (214, 152)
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
    acik = {k: v for k, v in durum.get("saglam", {}).items() if v["s"] is None and v["bas"] < an - 110 * 60}
    yeni = 0
    for g in sorted({datetime.fromtimestamp(v["bas"], u.TR).date() for v in acik.values()}):
        u._IDDAA_SONUC.pop(f"{g:%Y%m%d}", None)
        for _, _, sc in u._iddaa_gun_sonuclari(g):
            v = acik.get(str(sc.get("id")))
            if not v or v["s"] is not None or not u.iddaa_bitti(sc):
                continue
            h, a = sc.get("ht") or {}, sc.get("at") or {}
            top = lambda z: h[z] + a[z] if h.get(z) is not None and a.get(z) is not None and (h.get("co") or 0) + (a.get("co") or 0) else None
            r = tut(v["kod"], v["c"], v["n"], [h.get("r"), a.get("r"), h.get("ht"), a.get("ht"), top("co"), top("hco")])
            if r is not None:
                v["s"], v["skor"], yeni = bool(r), f"{h['r']}-{a['r']}", yeni + 1
    for v in acik.values():
        if v["s"] is None and v["bas"] < an - 3 * 86400:
            v["s"] = "yok"
    return yeni


def karne(durum):
    v = [x for x in durum.get("saglam", {}).values() if x["s"] in (True, False)]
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


def sayfa(durum, D, u, simdi):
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
    top = [f"<section><h2>En sağlam</h2><p>İddaa'daki bütün liglerden, maç başına tek bahis: tutma ihtimali en yüksek olan ve oranı bunu karşılayan. "
           f"25-29 Aralık'ta denenince {SINAMA[0]} maçta {SINAMA[1]} tuttu (%{100 * SINAMA[1] / SINAMA[0]:.0f}, ortalama oran 1.33). Uzun vadede %65-68 bekle.</p>"]
    if k["n"]:
        top.append(f"<p><b>Karnesi (30 Aralık'tan beri): {k['n']} maçta {k['tut']} tuttu (%{100 * k['tut'] / k['n']:.0f})</b>; biz %{100 * k['bek'] / k['n']:.0f} demiştik. "
                   f"Ortalama oran {k['oran'] / k['n']:.2f}, 100 TL'den ortalama {100 * k['don'] / k['n']:.0f} TL.</p>")
    top.append("<p><small>Seçimler maç başlayana dek yenilenir, maça yakın bak. Çok tutar ama oranı düşüktür, tek başına kâr ettirmez.</small></p>")

    def satir(x):
        ned = neden(x, D, dz, u._benzerlik)
        return (f"<li><b>{e(x['ev'])} - {e(x['dep'])}</b> <small>{e(x['lig'] or '')}, {zaman(x['bas']):%H:%M}</small><br><b>{e(ad(x['kod'], x['c'], x['n'], x['ev'], x['dep']))}</b> · oran {x['oran']:.2f}"
                f" · tutma %{100 * x['p']:.0f}" + (f" · en az {x['mbs']} maçlık kuponda" if x["mbs"] > 1 else "") + (f"<br><small>{e(ned)}</small>" if ned else "") + "</li>")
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
        top.append("<details><summary><b>Son sonuçlar</b></summary><ul class='ms-liste'>" + "".join(
            f"<li>{'✅' if x['s'] else '❌'} {e(x['ev'])} - {e(x['dep'])} {e(x.get('skor', ''))}: {e(ad(x['kod'], x['c'], x['n'], x['ev'], x['dep']))} · {x['oran']:.2f}</li>" for x in son) + "</ul></details>")
    if D:
        top.append("<p><small>Takım verisi: <a href='https://sportscore.com' rel='nofollow noopener' target='_blank'>Powered by SportScore</a></small></p>")
    return "".join(top) + "</section>"
