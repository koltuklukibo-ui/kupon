"""Günlük kupon uygulaması.
Veri: github.com/oladeeayo/open-matchday (yalnızca bu sezon), Premier League sakatlıkları: fantasy.premierleague.com.
Çift tıklayınca kendini kurar: açılışta, her gün 12.00 ve 21.30'da yenilenir."""
import argparse, csv, gzip, html, io, itertools, json, math, os, re, shutil, statistics, subprocess, sys, tempfile, time, unicodedata, urllib.error, urllib.parse, urllib.request, webbrowser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AD = "KuponUygulamasi"
LIGLER = {"T1": "Süper Lig", "E0": "Premier League", "E1": "Championship", "SP1": "La Liga",
          "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1", "N1": "Eredivisie",
          "B1": "Belçika", "P1": "Portekiz", "G1": "Yunanistan", "SC0": "İskoçya",
          "T2": "TFF 1. Lig", "E2": "İngiltere League One", "E3": "İngiltere League Two", "N2": "Hollanda 2. Lig",
          "UCL": "Şampiyonlar Ligi", "UEL": "Avrupa Ligi", "UECL": "Konferans Ligi",
          "HR": "Hırvatistan", "PL": "Polonya", "CH": "İsviçre", "JP": "Japonya", "EG": "Mısır",
          "D2": "Almanya 2. Bundesliga", "I2": "İtalya Serie B", "D3": "Almanya 3. Lig",
          "SC1": "İskoçya Championship", "P2": "Portekiz 2. Lig", "B2": "Belçika 2. Lig",
          "E4": "İngiltere National League"}
AVRUPA = ("UCL", "UEL", "UECL")
BUYUK = ("T1", "E0", "SP1", "I1", "D1", "F1")  # Süper Lig + 5 büyük lig
SITE = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data"
KLASORLER = {"UCL": "UEFA_1_champions-league", "UEL": "UEFA_1_europa-league",
             "UECL": "UEFA_1_conference-league", "T1": "TUR_1_super-lig", "E0": "ENG_1_premier-league", "E1": "ENG_2_championship",
             "SP1": "ESP_1_la-liga", "I1": "ITA_1_serie-a", "D1": "GER_1_bundesliga", "F1": "FRA_1_ligue-1",
             "N1": "NED_1_eredivisie", "B1": "BEL_1_pro-league", "P1": "POR_1_primeira-liga",
             "G1": "GRE_1_super-league", "SC0": "SCO_1_premiership", "T2": "TUR_2_1-lig", "E2": "ENG_3_league-one",
             "E3": "ENG_4_league-two", "N2": "NED_2_eerste-divisie", "HR": "CRO_1_hnl", "PL": "POL_1_ekstraklasa",
             "CH": "SUI_1_super-league", "JP": "JPN_1_j1-league", "EG": "EGY_1_premier-league",
             "D2": "GER_2_2-bundesliga", "I2": "ITA_2_serie-b", "D3": "GER_3_3-liga", "SC1": "SCO_2_championship",
             "P2": "POR_2_liga-portugal-2", "B2": "BEL_2_challenger-pro-league", "E4": "ENG_5_national-league"}
FPL = "https://fantasy.premierleague.com/api/bootstrap-static/"
FPL_AD = {"Coventry City": "Coventry",
          "Hull City": "Hull", "Ipswich Town": "Ipswich"}
MIN_MAC = 6
TR = timezone(timedelta(hours=3))
UYARILAR = []
DENETIM = Counter()  # veri tutarlılık denetiminde atılan/temizlenen kayıtlar
TEKRARLAR = set()


def indir(url, klasor, deneme=1):
    if klasor:
        yol = "bootstrap-static.json" if url == FPL else url[len(SITE) + 1:]
        return (Path(klasor) / yol).read_bytes()
    for i in range(deneme):
        try:
            istek = urllib.request.Request(url, headers={"User-Agent": "kupon-uygulamasi/1.0"})
            with urllib.request.urlopen(istek, timeout=30) as r:
                return r.read()
        except Exception:
            if i == deneme - 1:
                raise
            time.sleep(30)  # açılışta internet henüz hazır olmayabilir


def oku(lig, dosya, sezon, klasor, deneme=1):
    url = f"{SITE}/{KLASORLER[lig]}/{dosya}_{sezon}.csv"
    return list(csv.DictReader(io.StringIO(indir(url, klasor, deneme).decode("utf-8-sig"))))


def sonuclar(lig, sezon, klasor, deneme):
    cikti, gordum = [], set()
    for x in oku(lig, "results", sezon, klasor, deneme):
        anahtar_ = (x.get("date"), x.get("home"), x.get("away"))
        if anahtar_ in gordum:  # aynı maç iki kez yazılmışsa bir kez say
            TEKRARLAR.add((lig,) + anahtar_)
            DENETIM["tekrar eden maç kaydı"] = len(TEKRARLAR)
            continue
        gordum.add(anahtar_)
        cikti.append({"Date": date.fromisoformat(x["date"]).strftime("%d/%m/%Y"),
                      "HomeTeam": x["home"], "AwayTeam": x["away"], "FTHG": x["ft_home"], "FTAG": x["ft_away"],
                      "HST": x.get("home_target"), "AST": x.get("away_target"),
                      "HS": x.get("home_shots"), "AS": x.get("away_shots"),
                      "HF": x.get("home_fouls"), "AF": x.get("away_fouls"), "DK": x.get("goal_minutes"),
                      "HTHG": x.get("ht_home"), "HTAG": x.get("ht_away"),
                      "HC": x.get("home_corners"), "AC": x.get("away_corners"),
                      "HC1": x.get("home_corners_1h"), "AC1": x.get("away_corners_1h"),
                      "HY": x.get("home_yellow"), "AY": x.get("away_yellow"),
                      "HR": x.get("home_red"), "AR": x.get("away_red")})
    return takma_adlari_birlestir(lig, cikti)


FIKSTUR_ADLARI = set()  # oranı yayımlanmış maçlardaki takım adları: aynı takımın iki adı varsa bunlar tercih edilir


def takma_adlari_birlestir(lig, cikti):
    """Bazı maçlar iki kaynaktan farklı takım adlarıyla iki kez yazılmış (ör. Slavia Prague / Slavia Praha,
    Iberia 1999 / Iberia Tbilisi). Aynı gün, aynı skorlu iki kayıtta bir taraf aynı takımsa bu ikisi aynı maçtır (bir
    takım aynı gün iki maç oynamaz); diğer taraftaki iki ad aynı takımdır. Böyle bulunan adlar birleştirilir, tekrar
    eden kayıt atılır. Birleşen adlarla başka tekrarlar da ortaya çıkabildiği için bu, değişiklik kalmayana dek sürer."""
    ana = {}

    def kok(x):
        while ana.get(x, x) != x:
            x = ana[x]
        return x

    grup = {}
    for r in cikti:
        grup.setdefault((r["Date"], r["FTHG"], r["FTAG"]), []).append(r)
    grup = [v for v in grup.values() if len(v) > 1]
    degisti = bool(grup)
    while degisti:
        degisti = False
        for v in grup:
            for i in range(len(v)):
                for j in range(i + 1, len(v)):
                    h1, a1 = kok(v[i]["HomeTeam"]), kok(v[i]["AwayTeam"])
                    h2, a2 = kok(v[j]["HomeTeam"]), kok(v[j]["AwayTeam"])
                    for ayni, x, y in ((h1 == h2, a1, a2), (a1 == a2, h1, h2)):
                        if ayni and x != y:
                            ana[y] = x
                            degisti = True
    if not ana:
        return cikti
    say = Counter(t for r in cikti for t in (r["HomeTeam"], r["AwayTeam"]))
    uyeler = {}
    for t in say:
        uyeler.setdefault(kok(t), []).append(t)
    secilen = {}
    for v in uyeler.values():
        if len(v) > 1:
            ad = min(v, key=lambda t: (t not in FIKSTUR_ADLARI, -say[t], t))
            for t in v:
                secilen[t] = ad
            TAKMA_ADLAR[(lig, ad)] = sorted(set(v) - {ad})
    v, gordum = [], set()
    for r in cikti:
        r = dict(r, HomeTeam=secilen.get(r["HomeTeam"], r["HomeTeam"]), AwayTeam=secilen.get(r["AwayTeam"], r["AwayTeam"]))
        k_ = (r["Date"], r["HomeTeam"], r["AwayTeam"])
        if k_ in gordum:
            TEKRARLAR.add((lig,) + k_)
            DENETIM["tekrar eden maç kaydı"] = len(TEKRARLAR)
            continue
        gordum.add(k_)
        v.append(r)
    return v


TAKMA_ADLAR = {}  # (lig, kullanılan ad) -> aynı takımın veride geçen diğer adları


def fikstur(lig, sezon, klasor, esik, deneme):
    """Henüz başlamamış, oranı yayımlanmış maçlar. Oran: bahis şirketlerinin orta (medyan) değeri."""
    maclar = {}
    for x in oku(lig, "odds_fixtures", sezon, klasor, deneme):
        t = datetime.fromisoformat(x["kickoff_utc"].replace("Z", "+00:00")).astimezone(TR)
        if t >= esik:
            maclar[x["match_id"]] = {"Div": lig, "Date": t.strftime("%d/%m/%Y"), "Time": t.strftime("%H:%M"),
                                     "HomeTeam": x["home"], "AwayTeam": x["away"], "guncelleme": x["update_utc"]}
    if not maclar:
        return []
    oranlar, acilis = {}, {}
    for x in oku(lig, "odds_markets", sezon, klasor, deneme):
        o = sayi(x["odds"])
        if o and o > 1 and x["match_id"] in maclar:
            cizgi = sayi(x["line"])
            anahtar = (x["market"], x["scope"], cizgi, x["selection"])
            oranlar.setdefault((x["match_id"], anahtar), []).append(o)
            ilk = sayi(x.get("odds_open"))
            if ilk and ilk > 1:
                acilis.setdefault((x["match_id"], anahtar), []).append(ilk)
    for m in maclar.values():
        m["oran"], m["acilis"] = {}, {}
    for (mid, k), v in oranlar.items():
        if len(v) >= 3:  # en az 3 bahis şirketi
            maclar[mid]["oran"][k] = round(statistics.median(v), 2)
            if len(acilis.get((mid, k), [])) >= 3:
                maclar[mid]["acilis"][k] = round(statistics.median(acilis[(mid, k)]), 2)
    return list(maclar.values())


def sayi(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def tarih(x):
    for f in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(x, f).date()
        except (TypeError, ValueError):
            pass
    return None


def istatistik(maclar):
    takim, ev_gol, dep_gol, n = {}, 0, 0, 0
    for m in maclar:
        h, a = sayi(m.get("FTHG")), sayi(m.get("FTAG"))
        if h is None or a is None:
            continue
        n, ev_gol, dep_gol = n + 1, ev_gol + h, dep_gol + a
        for ad, yer, attigi, yedigi in ((m["HomeTeam"], "ev", h, a), (m["AwayTeam"], "dep", a, h)):
            t = takim.setdefault(ad, {"ev": [0, 0, 0], "dep": [0, 0, 0]})[yer]
            t[0] += 1
            t[1] += attigi
            t[2] += yedigi
    if not n or not ev_gol or not dep_gol:
        return None
    return takim, ev_gol / n, dep_gol / n


def sinirla(x, alt, ust):
    return max(alt, min(ust, x))


# Az dakikada mevki ortalamasına yaklaşmak için 90 dakikalık ön değerler
ON_XG = {1: 0.0, 2: 0.05, 3: 0.15, 4: 0.35}
MEVKI = {1: "kaleci", 2: "defans", 3: "orta saha", 4: "forvet"}


def oyuncu_ozeti(oyuncular):
    """FPL oyuncularından bahse aday olanlar: düzenli ilk 11 oynayan ve hazır olanlar."""
    mac = max(max((p.get("minutes") or 0 for p in oyuncular), default=0) / 90,
              max((p.get("starts") or 0 for p in oyuncular), default=0))
    takim_xg = sum(float(p.get("expected_goals") or 0) for p in oyuncular)
    if mac < 5 or not takim_xg:
        return []
    sonuc = []
    for p in oyuncular:
        dk, ilk = p.get("minutes") or 0, p.get("starts") or 0
        sans = p.get("chance_of_playing_next_round")
        hazir = p["status"] == "a" or (p["status"] == "d" and (sans or 0) >= 75)
        if not hazir or ilk < 0.4 * mac or p["element_type"] == 1:
            continue
        n = dk / 90
        xg90 = (float(p.get("expected_goals") or 0) + 5 * ON_XG.get(p["element_type"], 0.1)) / (n + 5)
        sure = min(90, dk / ilk)
        sonuc.append({"ad": p["web_name"], "tam": f"{p.get('first_name') or ''} {p.get('second_name') or ''}".strip(),
                      "id": p.get("id"), "mevki": MEVKI.get(p["element_type"], "oyuncu"), "sure": sure,
                      "pay": xg90 / (takim_xg / mac), "gol": p.get("goals_scored") or 0,
                      "xg": float(p.get("expected_goals") or 0),
                      "ilk": ilk, "mac": round(mac), "penalti": p.get("penalties_order") == 1,
                      "supheli": p["status"] == "d"})
    return sonuc


class Detay:
    def __init__(self):
        self.fpl_durum = {}  # (lig, takım) -> [(tam ad, kısa ad, durum, oynama ihtimali)]: Premier League resmi listesi
        self.gecmis, self.gol_sut, self.sakat, self.aciklama = {}, {}, {}, {}
        self.skorlar, self.ilk_yari, self.beklenti = {}, {}, {}
        self.kadro = {}
        self.secenekler = {}
        self.yalniz_isim = set()  # mevki/durum yok: tahmine katılmaz
        self.lig_maclari, self.gucler, self.tum = {}, {}, {}
        self.xg, self.ilk11, self.xg_kaynak = {}, {}, {}
        self.xpuan = {}  # (lig, takım) -> (puan, xG'ye göre hak edilen puan): Football Edge
        self.oyuncu = {}
        self.oyuncu_aday, self.hakemler, self.lig_sari = {}, [], 0
        self.baglam = {}
        self.bbs_mesaj = {}  # (lig, takım) -> sakat servisinin liste vermeme nedeni

    def ekle(self, lig, maclar):
        gol = sut = 0
        for m in maclar:
            h, a, t = sayi(m.get("FTHG")), sayi(m.get("FTAG")), tarih(m.get("Date"))
            if h is None or a is None or not t:
                continue
            hs, as_ = sayi(m.get("HST")), sayi(m.get("AST"))
            var = hs is not None and as_ is not None
            if var:
                gol, sut = gol + h + a, sut + hs + as_
            self.gecmis.setdefault((lig, m["HomeTeam"]), []).append((t, h, a, hs, as_, var))
            self.gecmis.setdefault((lig, m["AwayTeam"]), []).append((t, a, h, as_, hs, var))
        for k, v in self.gecmis.items():
            if k[0] == lig:
                v.sort(key=lambda x: x[0])
        if sut:
            self.gol_sut[lig] = gol / sut

    def guc(self, lig):
        """Rakip gücüne göre düzeltilmiş hücum ve savunma puanları (1 = lig ortalaması).
        Güçlü savunmaya atılan gol daha değerli sayılır. (ev gol ort., dep gol ort., hücum, savunma)"""
        if lig not in self.gucler:
            g = self.lig_maclari.get(lig)
            if not g:
                return None
            # gol sayısına isabetli şutu da kat: şansa bağlı skorların etkisi azalır
            sutlu = [x for x in g if x[6] is not None and x[7] is not None]
            verim = sum(x[2] + x[3] for x in sutlu) / max(1, sum(x[6] + x[7] for x in sutlu))
            g = [(x[0], x[1], x[2] if x[6] is None else (x[2] + verim * x[6]) / 2,
                  x[3] if x[7] is None else (x[3] + verim * x[7]) / 2) for x in g]
            eo, do = sum(x[2] for x in g) / len(g) or 1, sum(x[3] for x in g) / len(g) or 1
            takimlar = {t for x in g for t in x[:2]}
            hucum, savunma = dict.fromkeys(takimlar, 1.0), dict.fromkeys(takimlar, 1.0)
            for _ in range(15):
                h_, s_ = {t: [10, 10] for t in takimlar}, {t: [10, 10] for t in takimlar}
                for ev, dep, i, j in g:
                    for liste, takim, gol, beklenen in ((h_, ev, i, eo * savunma[dep]), (h_, dep, j, do * savunma[ev]),
                                                        (s_, ev, j, do * hucum[dep]), (s_, dep, i, eo * hucum[ev])):
                        liste[takim][0] += gol
                        liste[takim][1] += beklenen
                hucum = {t: v[0] / v[1] for t, v in h_.items()}
                savunma = {t: v[0] / v[1] for t, v in s_.items()}
            self.gucler[lig] = (eo, do, hucum, savunma)
        return self.gucler[lig]

    def skor_ekle(self, lig, maclar):
        self.gucler.pop(lig, None)
        self.lig_maclari[lig] = [(m["HomeTeam"], m["AwayTeam"], sayi(m.get("FTHG")), sayi(m.get("FTAG")),
                                  *(sayi(m.get(k)) for k in ("HS", "AS", "HST", "AST")))
                                 for m in maclar
                                 if sayi(m.get("FTHG")) is not None and sayi(m.get("FTAG")) is not None]
        self.tum[lig] = maclar
        ilk = tum = 0
        for m in maclar:
            h, a, hh, ha = (sayi(m.get(k)) for k in ("FTHG", "FTAG", "HTHG", "HTAG"))
            if h is None or a is None:
                continue
            if hh is not None and ha is not None:
                ilk, tum = ilk + hh + ha, tum + h + a
            self.skorlar.setdefault((lig, m["HomeTeam"], "ev"), []).append((h, a, hh, ha))
            self.skorlar.setdefault((lig, m["AwayTeam"], "dep"), []).append((h, a, hh, ha))
        # 21 sezonluk sınamada lige ya da takıma özgü ilk yarı payı, sabit %44.5'ten kötü tahmin etti: güçlü çekme
        self.ilk_yari[lig] = sinirla((ilk + 0.445 * 300) / (tum + 300), 0.38, 0.52)

    def son5(self, lig, ad):
        son, at, ye, form = self.gecmis.get((lig, ad), [])[-5:], 0, 0, ""
        for _, a, y, s, rs, var in son:
            form += "G" if a > y else "B" if a == y else "M"
            k = self.gol_sut.get(lig, 0)
            if var and k > 0:
                a, y = (a + s * k) / 2, (y + rs * k) / 2
            at, ye = at + a, ye + y
        n = len(son)
        return (at / n if n else 0), (ye / n if n else 0), form, n

    def duzelt(self, st, m, l1, l2):
        lig, ev, dep = m["Div"], m["HomeTeam"], m["AwayTeam"]
        ort = (st[1] + st[2]) / 2
        ea, ey, ef, en = self.son5(lig, ev)
        da, dy, df, dn = self.son5(lig, dep)
        if en >= 3 and dn >= 3 and ort > 0:
            l1 *= sinirla(((ea / ort) * (dy / ort)) ** 0.15, 0.85, 1.15)
            l2 *= sinirla(((da / ort) * (ey / ort)) ** 0.15, 0.85, 1.15)

        def dinlenme(ad):
            g, t = self.gecmis.get((lig, ad)), tarih(m.get("Date"))
            return (t - g[-1][0]).days if g and t else -1

        eg, dg = dinlenme(ev), dinlenme(dep)
        if 0 <= eg <= 3 and dg > eg:
            l1 *= 0.95
        if 0 <= dg <= 3 and eg > dg:
            l2 *= 0.95
        bos = (0, 0, [])
        es, ds = self.sakat.get((lig, ev), bos), self.sakat.get((lig, dep), bos)
        once_ = None
        if lig in AVRUPA:
            el = elo_beklenti(ev, dep, st[1] + st[2])
            if el:  # 5-6 Avrupa maçı yerine aynı cetveldeki güç puanı
                l1, l2 = 0.9 * el[0] + 0.1 * l1, 0.9 * el[1] + 0.1 * l2
            pb = piyasa_beklentisi(m) if m.get("oran") else None
            if pb:  # oranlar varsa (takımları en iyi tanıyan kaynak) beklentinin %80'i oranlardan; eksikler yalnız
                # bizim hesabımıza işlenir, çünkü oranlar bilinen eksikleri zaten fiyatlar
                once_ = (0.8 * pb[0] + 0.2 * l1, 0.8 * pb[1] + 0.2 * l2)
                l1 = 0.8 * pb[0] + 0.2 * l1 * (1 - es[0]) * (1 + ds[1])
                l2 = 0.8 * pb[1] + 0.2 * l2 * (1 - ds[0]) * (1 + es[1])
                es = ds = bos
        once = once_ or (l1, l2)
        l1 *= (1 - es[0]) * (1 + ds[1])
        l2 *= (1 - ds[0]) * (1 + es[1])
        self.beklenti[(lig, ev, dep)] = (once, (l1, l2))

        def yaz(ad, yer, form, g, s):
            x = f"{ad} ({yer}): son maçlar {form} (sağdaki en yeni)"
            if g >= 0:
                x += f", son lig maçından beri {g} gün"
            if s[2]:
                x += ", eksik/şüpheli: " + ", ".join(s[2])
            elif (lig, ad) in KILIT:
                x += ", kilit oyuncu eksiği görünmüyor"
            elif lig != "E0":
                x += ", sakatlık verisi yok (hesaba katılmadı)"
            return x

        self.aciklama[(lig, ev, dep)] = [yaz(ev, "ev sahibi", ef, eg, es), yaz(dep, "deplasman", df, dg, ds)]
        return l1, l2

    def fpl(self, klasor):
        v = json.loads(indir(FPL, klasor, 3))
        toplam, notlar = {}, {}
        tak_ad = {t["id"]: FPL_AD.get(t["name"], t["name"]) for t in v["teams"]}
        for p in v["elements"]:  # oyuncu düzeyinde resmi durum: kilit oyuncu kararında kullanılır
            self.fpl_durum.setdefault(("E0", tak_ad.get(p["team"], "")), []).append(
                (f"{p.get('first_name') or ''} {p.get('second_name') or ''}", p.get("web_name") or "", p["status"],
                 p["chance_of_playing_next_round"]))
        for p in v["elements"]:
            x = toplam.setdefault(p["team"], [0, 0, 0, 0])  # katkı, sav. dk, eksik katkı, eksik dk
            katki = p["goals_scored"] + p["assists"]
            sav = p["element_type"] in (1, 2)
            x[0] += katki
            if sav:
                x[1] += p["minutes"]
            if p["status"] not in ("i", "d", "s"):  # sakat, şüpheli, cezalı
                continue
            sans = p["chance_of_playing_next_round"]
            yok = 1 - sans / 100 if sans is not None else 0.5 if p["status"] == "d" else 1
            if yok <= 0 or not p["minutes"]:
                continue
            x[2] += yok * katki
            if sav:
                x[3] += yok * p["minutes"]
            notlar.setdefault(p["team"], []).append(f"{p['web_name']} (oynamama %{yok * 100:.0f})")
        for t in v["teams"]:
            x = toplam.get(t["id"], [0, 0, 0, 0])
            hucum = sinirla(0.5 * x[2] / x[0], 0, 0.25) if x[0] else 0
            savunma = sinirla(0.5 * x[3] / x[1], 0, 0.20) if x[1] else 0
            takim = FPL_AD.get(t["name"], t["name"])
            self.sakat[("E0", takim)] = (hucum, savunma, notlar.get(t["id"], []))
            # bu sezon en çok süre alan 11 oyuncu = as kadro
            oyuncular = [p for p in v["elements"] if p["team"] == t["id"]]
            as_kadro = {p["web_name"] for p in sorted(oyuncular, key=lambda p: -p["minutes"])[:11]}
            cumleler = []
            for p in sorted(oyuncular, key=lambda p: -p["minutes"]):
                if p["status"] not in ("i", "d", "s") or not p["minutes"]:
                    continue
                sans = p["chance_of_playing_next_round"]
                if p["status"] == "d" and sans == 100:
                    continue
                yer = {1: "kaleci", 2: "defans", 3: "orta saha", 4: "forvet"}.get(p["element_type"], "oyuncu")
                onem = "as kadrodan " if p["web_name"] in as_kadro else "yedeklerden "
                durum = {"i": "sakat", "s": "cezalı", "d": "oynaması şüpheli"}[p["status"]]
                if p["status"] == "d" and sans is not None:
                    durum += f" (oynama ihtimali %{sans:.0f})"
                elif sans:
                    durum += f" (yine de oynama ihtimali %{sans:.0f})"
                cumleler.append(f"{onem}{yer} {p['web_name']} {durum}")
            def liste(anahtar, yaz):
                v = sorted((p for p in oyuncular if p.get(anahtar) and p["status"] != "u"),
                           key=lambda p: -p[anahtar])[:4]
                return ", ".join(yaz(p) + (" (sakat/şüpheli)" if p["status"] != "a" else "") for p in v)

            satirlar = []
            golcu = liste("goals_scored", lambda p: f"{p['web_name']} {p['goals_scored']} gol"
                          + (f" (xG {float(p['expected_goals']):.1f})" if p.get("expected_goals") else ""))
            kart = liste("yellow_cards", lambda p: f"{p['web_name']} {p['yellow_cards']} sarı")
            penalti = [p["web_name"] for p in oyuncular if p.get("penalties_order") == 1 and p["status"] != "u"]
            if golcu:
                satirlar.append(f"{takim} golcüleri (resmi FPL): {golcu}.")
            if kart:
                satirlar.append(f"{takim} en çok sarı kart görenleri (resmi FPL): {kart}.")
            if penalti:
                satirlar.append(f"{takim} ilk penaltıcısı (resmi FPL): {penalti[0]}.")
            self.oyuncu[("E0", takim)] = satirlar
            self.oyuncu_aday[takim] = oyuncu_ozeti(oyuncular)
            xg = sum(float(p.get("expected_goals") or 0) for p in oyuncular)
            xga = sum(float(p.get("expected_goals_conceded") or 0) for p in oyuncular if p["element_type"] == 1)
            if xg and xga:
                self.xg[("E0", takim)] = (xg, xga)
                self.xg_kaynak["E0"] = "resmi FPL verisi"
            hazir = sorted((p for p in oyuncular
                            if p["status"] == "a" or (p["status"] == "d" and
                                                      (p["chance_of_playing_next_round"] or 0) >= 75)),
                           key=lambda p: (-(p.get("starts") or 0), -p["minutes"]))
            on_bir = ([p for p in hazir if p["element_type"] == 1][:1]
                      + [p for p in hazir if p["element_type"] != 1][:10])
            if len(on_bir) == 11:
                self.ilk11[("E0", takim)] = [p["web_name"] for p in sorted(on_bir, key=lambda p: p["element_type"])]
            self.kadro[("E0", takim)] = (f"{takim}: " + "; ".join(cumleler) + "." if cumleler
                                         else f"{takim}: bildirilen sakat veya cezalı oyuncu yok.")

    def bbs(self, maclar, anahtar, klasor):
        """bigballsdata.com: takım takım sakat listesi (ücretsiz anahtar ister)."""
        hata_say = 0
        for m in maclar:
            for takim in (m["HomeTeam"], m["AwayTeam"]):
                k = (m["Div"], takim)
                if k in self.kadro or hata_say >= 3:
                    continue
                try:
                    if klasor:
                        ham_veri = (Path(klasor) / "bbs.json").read_bytes()
                    else:
                        onb_dosya = veri_klasoru() / "bbs_onbellek.json"
                        try:
                            onb = json.loads(onb_dosya.read_text(encoding="utf-8"))
                        except Exception:
                            onb = {}
                        kay = onb.get(takim)
                        if kay and time.time() - kay.get("t", 0) < 6 * 3600:
                            ham_veri = kay["v"].encode("utf-8")  # günlük istek sınırını korumak için 6 saat
                        else:
                            url = "https://api.bigballsdata.com/v1/injuries?" + urllib.parse.urlencode(
                                {"sport": "soccer", "team": takim})
                            istek = urllib.request.Request(url, headers={"x-api-key": anahtar,
                                                                         "User-Agent": "kupon-uygulamasi/1.0"})
                            with urllib.request.urlopen(istek, timeout=20) as r:
                                ham_veri = r.read()
                            (veri_klasoru() / "sakat_ornek.json").write_bytes(ham_veri)
                            onb[takim] = {"t": time.time(), "v": ham_veri.decode("utf-8", "replace")}
                            try:
                                onb_dosya.write_text(json.dumps(onb, ensure_ascii=False), encoding="utf-8")
                            except Exception:
                                pass
                    v = json.loads(ham_veri)
                    veri_ = v.get("data", v) if isinstance(v, dict) else v
                    liste = veri_.get("injuries") if isinstance(veri_, dict) else veri_
                    meta = v.get("meta") if isinstance(v, dict) else None
                    meta = meta if isinstance(meta, dict) else {}
                    if isinstance(liste, dict) and isinstance(liste.get("value"), list):
                        liste = liste["value"]
                    # satırın kendisi oyuncu olabilir
                    if isinstance(liste, list):
                        liste = [{"player": x} if isinstance(x, dict) and "player" not in x
                                 and (x.get("full_name") or x.get("display_name")) else x for x in liste]
                    # oyuncu nesne yerine düz isim olarak da gelebilir
                    if isinstance(liste, list):
                        liste = [dict(x, player={"name": x["player"]}) if isinstance(x, dict)
                                 and isinstance(x.get("player"), str) else x for x in liste]
                    if liste is None and (meta.get("message") or meta.get("coverage") is False):
                        # servisin bu takım için verisi yok (ör. “No data available for this sport/league”)
                        self.bbs_mesaj[k] = "serviste bu takımın verisi yok"
                        continue
                    if not isinstance(liste, list) or not all(
                            isinstance(x, dict) and isinstance(x.get("player") or {}, dict) for x in liste):
                        self.bbs_mesaj[k] = "cevap tanınamadı: " + _yapi(v)[:300]
                        uyari = ("Sakat servisinin cevabı tanınamadı; sakat_ornek.json dosyasını "
                                 f"geliştiriciye gönder ({veri_klasoru()}).")
                        if uyari not in UYARILAR:
                            UYARILAR.append(uyari)
                        continue
                    cumleler, hucum, savunma = [], 0, 0
                    for x in liste:
                        o = x.get("player") or {}
                        ad = o.get("name") or o.get("full_name") or o.get("display_name")
                        durum = str(x.get("status") or "")
                        if not ad or durum.lower() in ("active", "healthy", "fit", "available"):
                            continue
                        agirlik = 0.5 if any(w in durum.lower() for w in ("doubt", "question")) else 1
                        yer = str(o.get("position") or "")
                        ilk = yer.lower()[:1]
                        if ilk in ("f", "a"):
                            hucum += 0.04 * agirlik
                        elif ilk in ("d", "g"):
                            savunma += 0.04 * agirlik
                        neden = x.get("injury_type") or x.get("comment") or ""
                        cumleler.append(f"{ad}{f' ({yer})' if yer else ''}: {durum}{f', {neden}' if neden else ''}")
                    if not liste and (meta.get("message") or meta.get("stale")):
                        self.bbs_mesaj[k] = str(meta.get("message") or "liste eski")[:80]
                        continue  # servis bu takım için veri veremiyor
                    if liste and not any((x.get("player") or {}).get(a) for x in liste
                                         for a in ("name", "full_name", "display_name")):
                        self.bbs_mesaj[k] = "cevap tanınamadı: " + _yapi(v)[:300]
                        uyari = ("Sakat servisinin cevabı tanınamadı; sakat_ornek.json dosyasını "
                                 f"geliştiriciye gönder ({veri_klasoru()}).")
                        if uyari not in UYARILAR:
                            UYARILAR.append(uyari)
                        continue
                    tarih_ = str(meta.get("as_of") or "")[:10]
                    if liste and not any(x.get("status") for x in liste):
                        try:
                            gun = date.fromisoformat(tarih_)
                        except ValueError:
                            continue
                        if (tarih(m["Date"]) - gun).days > 21:
                            continue  # çok eski liste gösterilmez
                        isimler = ", ".join((x["player"].get("display_name") or x["player"].get("full_name")
                                             or x["player"].get("name")) for x in liste)
                        self.kadro[k] = f"{takim}: {gun:%d.%m} tarihli maçta forma giyemeyenler: {isimler}."
                        self.yalniz_isim.add(k)
                        continue
                    ek = f" Liste tarihi: {tarih_}." if tarih_ else ""
                    if meta.get("stale"):
                        ek += " Dikkat: liste eski olabilir."
                    self.kadro[k] = (f"{takim}: " + "; ".join(cumleler) + "." if cumleler
                                     else f"{takim}: serviste kayıtlı eksik görünmüyor (kesin değil).") + ek
                    self.sakat[k] = (min(hucum, 0.12), min(savunma, 0.12), cumleler)
                except Exception as h:
                    hata_say += 1
                    if hata_say == 3:
                        ayrinti = ""
                        if isinstance(h, urllib.error.HTTPError):
                            try:
                                ayrinti = " - " + str((json.loads(h.read()).get("error") or {}).get("message") or "")
                            except Exception:
                                pass
                            ayrinti += {401: " (anahtar tanınmıyor ya da iptal edilmiş)",
                                        403: " (bu paket sakat listesini kapsamıyor ya da anahtar durdurulmuş)",
                                        429: " (günlük ya da dakikalık istek sınırı doldu)"}.get(h.code, "")
                        UYARILAR.append(f"Sakat servisi yanıt vermiyor veya anahtar geçersiz: {h!r}{ayrinti}")

    def apisports(self, maclar, anahtar, klasor):
        """API-Football (ücretli plan): maç gününe ait sakat/cezalı listesi, mevki kadrodan alınır."""
        ligler = {"T1": 203, "E0": 39, "SP1": 140, "I1": 135, "D1": 78, "F1": 61}

        def iste(yol, ornek):
            if klasor:
                v = json.loads((Path(klasor) / ornek).read_bytes())
            else:
                istek = urllib.request.Request("https://v3.football.api-sports.io/" + yol,
                                               headers={"x-apisports-key": anahtar})
                with urllib.request.urlopen(istek, timeout=20) as r:
                    v = json.loads(r.read())
            if v.get("errors"):
                raise RuntimeError(str(v["errors"]))
            return v["response"]

        def sade(ad):
            ad = unicodedata.normalize("NFKD", ad.replace("ı", "i")).encode("ascii", "ignore").decode().lower()
            kelimeler = [w for w in "".join(c if c.isalnum() else " " for c in ad).split()
                         if w not in ("fc", "cf", "sc", "ac", "afc", "ssc", "as", "rc", "rcd", "de", "fk", "sk", "cd")]
            es = {"spurs": "tottenham", "man utd": "manchester united", "man city": "manchester city"}
            x = " ".join(kelimeler)
            return es.get(x, x)

        def ayni(a, b):
            a, b = sade(a), sade(b)
            return a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))

        try:
            gunler = {m["Div"] + "|" + m["Date"]: (m["Div"], tarih(m["Date"])) for m in maclar if m["Div"] in ligler}
            listeler = {g: iste(f"injuries?date={g.isoformat()}&timezone=Europe/Istanbul", "api_injuries.json")
                        for g in {g for _, g in gunler.values()}}
            mevkiler = {}
            for m in maclar:
                if m["Div"] not in ligler:
                    continue
                liste = [x for x in listeler[tarih(m["Date"])] if x["league"]["id"] == ligler[m["Div"]]]
                for takim in (m["HomeTeam"], m["AwayTeam"]):
                    eksik = {x["player"]["id"]: x for x in liste if ayni(x["team"]["name"], takim)}
                    if not eksik:
                        continue
                    tid = next(iter(eksik.values()))["team"]["id"]
                    if tid not in mevkiler:
                        kadro = iste(f"players/squads?team={tid}", "api_squads.json")
                        mevkiler[tid] = {p["id"]: p["position"] for k in kadro for p in k["players"]}
                    cumleler, hucum, savunma = [], 0, 0
                    for pid, x in eksik.items():
                        o = x["player"]
                        mevki = mevkiler[tid].get(pid, "")
                        supheli = o.get("type") == "Questionable"
                        agirlik = 0.5 if supheli else 1
                        if mevki == "Attacker":
                            hucum += 0.04 * agirlik
                        elif mevki in ("Defender", "Goalkeeper"):
                            savunma += 0.04 * agirlik
                        yer = {"Attacker": "forvet", "Midfielder": "orta saha", "Defender": "defans",
                               "Goalkeeper": "kaleci"}.get(mevki, "oyuncu")
                        durum = "oynaması şüpheli" if supheli else "oynamayacak"
                        cumleler.append(f"{yer} {o['name']} {durum} ({o.get('reason') or 'sebep yazılmamış'})")
                    k = (m["Div"], takim)
                    self.kadro[k] = f"{takim}: " + "; ".join(cumleler) + "."
                    self.sakat[k] = (min(hucum, 0.12), min(savunma, 0.12), cumleler)
                    self.yalniz_isim.discard(k)
        except Exception as h:
            UYARILAR.append(f"API-Football sakat listesi alınamadı: {h}")

    def ilgi(self, m, ad):
        """Eksiklerin bu bahse etkisi, sayıyla."""
        if (kategori(ad) in (KART, 4) or ad.startswith("Kırmızı")):
            return ("Bu bahis takımların bu sezonki kart, korner veya şut sayılarına dayanıyor. Sakatlıklar "
                    "bu hesabı değiştirmedi.")
        if not all((m["Div"], m[k]) in self.kadro for k in ("HomeTeam", "AwayTeam")):
            return "İki takımın sakat bilgisi tam olmadığı için bu bahisle ilişkisi hesaplanamadı."
        if any((m["Div"], m[k]) in self.yalniz_isim for k in ("HomeTeam", "AwayTeam")):
            return ("Bu ligin eksik listesinde yalnızca isimler var. Bahsin ihtimali bu isimlere göre "
                    "değiştirilmedi.")
        v = self.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
        kosul = bahis_kosulu(ad)
        if ad == IKI_YARI:
            kosul = lambda h, a, x, y: x > 0 and y > 0 and h > x and a > y
        if not v or not kosul:
            return "Bu bahis için etki hesaplanamadı."
        pay = self.ilk_yari.get(m["Div"], 0.45)
        once, sonra = (100 * sum(q for sk, q in skor_dagilimi(*l, pay).items() if kosul(*sk)) for l in v)
        if abs(sonra - once) < 0.5:
            return "Eksikler bu bahsin ihtimalini neredeyse hiç değiştirmiyor."
        yon = "destekliyor" if sonra > once else "zayıflatıyor"
        return f"Eksikler bu bahsi {yon}: modelin ihtimali %{once:.0f} iken %{sonra:.0f} oldu."

    def kadro_yazisi(self, m):
        """Sade cümlelerle kadro durumu; her satır ayrı."""
        if m["Div"] in AVRUPA and any((m["Div"], m[k]) in self.kadro for k in ("HomeTeam", "AwayTeam")):
            v = [self.kadro.get((m["Div"], m[k])) or (f"{m[k]}: bu takımın ligi için ücretsiz sakat listesi yok; "
                                                      "kadroya bakılmadı.") for k in ("HomeTeam", "AwayTeam")]
            return v + ["Avrupa maçında eksiklerin etkisi yalnız bizim hesabımıza işlendi; oranlar bilinen "
                        "eksikleri zaten fiyatlar."]
        if m["Div"] != "E0" and not all((m["Div"], m[k]) in self.kadro for k in ("HomeTeam", "AwayTeam")):
            return ["Bu ligde sakat ve cezalı oyuncu bilgisine ulaşamıyoruz. Bu tahmin yapılırken kadroya "
                    "bakılmadı. Oynamadan önce iki takımın ilk 11'ini kontrol et."]
        takimlar = [m["HomeTeam"], m["AwayTeam"]]
        satirlar = [self.kadro.get((m["Div"], t)) for t in takimlar]
        if not all(satirlar):
            return ["Sakat listesi alınamadı. Bu tahmin yapılırken kadroya bakılmadı. Oynamadan önce ilk 11'i "
                    "kontrol et."]
        if any((m["Div"], t) in self.yalniz_isim for t in takimlar):
            return satirlar + ["Bu liste eski olabilir; kimin sakat, kimin cezalı olduğu ve mevkisi belli değil. "
                               "Tahmine katılmadı, oynamadan önce ilk 11'i kontrol et."]
        for t in takimlar:
            hucum, savunma, _ = self.sakat.get((m["Div"], t), (0, 0, []))
            etki = []
            if hucum >= 0.01:
                etki.append("gol atması daha zor")
            if savunma >= 0.01:
                etki.append("gol yemesi daha kolay")
            satirlar.append(f"Tahmine etkisi: eksikler yüzünden {t} için " + " ve ".join(etki) + " sayıldı."
                            if etki else f"Tahmine etkisi: {t} için eksikler sonucu değiştirecek düzeyde değil.")
        return satirlar


# ---- Kilit oyuncular: ESPN'in açık maç servisi (kadro sayıları, son lig maçının kadrosu, kartlar, açıklanan ilk 11) ----
ESPN_LIG = {"E0": "eng.1", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1", "F1": "fra.1", "T1": "tur.1"}
ESPN_ADRES = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/{}"
SARI_SINIR = {"E0": 5, "SP1": 5, "I1": 5, "D1": 5, "F1": 3, "T1": 4}  # kaçıncı sarıda bir maç ceza (yaklaşık)
MEVKI_TR = {"G": "kaleci", "D": "defans", "M": "orta saha", "F": "forvet", "?": "oyuncu"}
KILIT = {}  # (lig, takım) -> {"eksik": [(ad, mevki, neden, güven)], "kilit": [ad], "ilk11": bool, "son": tarih}
KILIT_BILGI = {"hata": [], "lig": {}}
OYUNCU_VERI = {}  # (maç no, takım) -> ESPN kadrosu (sezon sayıları: maç, yedek, şut, isabetli şut, sarı) ve ilk 11
OYUNCU_REF = {}   # (maç no, bahis adı) -> [ESPN lig kodu, maç id, oyuncu id, sayı adı, en az]: sonucu bulmak için


def _espn_al(lig_kodu, yol, zaman_asimi=25):
    istek = urllib.request.Request(ESPN_ADRES.format(lig_kodu, yol), headers={
        "User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)", "Accept": "application/json"})
    with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
        return json.loads(r.read())


def _espn_sayilar(o):
    """ESPN istatistik bloğundaki {'name': ..., 'value': ...} kayıtlarını düz sözlüğe çevirir."""
    v = {}

    def gez(x):
        if isinstance(x, dict):
            if isinstance(x.get("name"), str) and isinstance(x.get("value"), (int, float)) \
                    and not isinstance(x.get("value"), bool):
                v.setdefault(x["name"], x["value"])
            for y in x.values():
                if isinstance(y, (dict, list)):
                    gez(y)
        elif isinstance(x, list):
            for y in x:
                gez(y)
    gez(o)
    return v


def _espn_mevki(p):
    poz = p.get("position") or {}
    ad = f"{poz.get('name') or ''} {poz.get('displayName') or ''}".lower()
    kis = str(poz.get("abbreviation") or "").upper()
    if "goal" in ad or kis in ("G", "GK"):
        return "G"
    if "defen" in ad or "back" in ad or kis.startswith(("D", "CB", "LB", "RB")):
        return "D"
    if "midfield" in ad or kis.startswith(("M", "CM", "DM", "AM")):
        return "M"
    if any(w in ad for w in ("forward", "striker", "wing", "attack")) or kis.startswith(("F", "CF", "ST", "LW", "RW")):
        return "F"
    return "?"


def espn_kadro(lig_kodu, tid, depo):
    """Takımın kadrosu ve bu sezonki sayıları (20 saatte bir): [{id, ad, mevki, mac, yedek, gol, asist, sari, kirmizi, sakat}]"""
    a_ = f"k|{lig_kodu}|{tid}"
    x = depo.get(a_)
    if x and time.time() - x["t"] < 20 * 3600 and (not x["v"] or "sut" in x["v"][0]):  # eski kayıtta şut sayısı yok
        return x["v"]
    j = _espn_al(lig_kodu, f"teams/{tid}/roster")
    duz = []
    for a in j.get("athletes") or []:
        if isinstance(a, dict) and isinstance(a.get("items"), list):
            duz += [b for b in a["items"] if isinstance(b, dict)]
        elif isinstance(a, dict):
            duz.append(a)
    v = []
    for a in duz:
        st = _espn_sayilar(a.get("statistics") or {})
        sak = [i for i in a.get("injuries") or [] if isinstance(i, dict)]
        v.append({"id": str(a.get("id") or ""), "ad": a.get("displayName") or a.get("fullName") or "",
                  "mevki": _espn_mevki(a), "mac": int(st.get("appearances") or 0), "yedek": int(st.get("subIns") or 0),
                  "gol": int(st.get("totalGoals") or 0), "asist": int(st.get("goalAssists") or 0),
                  "sari": int(st.get("yellowCards") or 0), "kirmizi": int(st.get("redCards") or 0),
                  "sut": st.get("totalShots"), "isut": st.get("shotsOnTarget"), "faul": st.get("foulsCommitted"),
                  "sakat": "; ".join(str(i.get("status") or (i.get("type") or {}).get("description") or "sakat")
                                     for i in sak)})
    depo[a_] = {"t": time.time(), "v": v}
    return v


def _espn_ince_mevki(p):
    """İlk 11'deki yerden ince mevki: ESPN dizilişindeki ad (Center Left Defender, Left Back, Attacking Midfielder...)."""
    poz = p.get("position") or {}
    ad = f"{poz.get('name') or ''} {poz.get('displayName') or ''}".lower()
    kis = str(poz.get("abbreviation") or "").upper()
    if not ad.strip() or "substitute" in ad or kis == "SUB":
        return ""
    if "goal" in ad or kis in ("G", "GK"):
        return "kaleci"
    if "back" in ad or kis in ("LB", "RB", "LWB", "RWB"):
        return "bek"
    if "defender" in ad or kis.startswith("CD"):
        return "stoper"
    if "defensive mid" in ad or kis.startswith("DM"):
        return "ön libero"
    if "attacking mid" in ad or kis.startswith("AM"):
        return "10 numara"
    if "midfield" in ad:
        return "kanat" if ("left" in ad or "right" in ad) and "center" not in ad else "merkez orta saha"
    if "wing" in ad or kis in ("LW", "RW"):
        return "kanat"
    if "forward" in ad or "striker" in ad or kis.startswith(("CF", "F", "ST")):
        return "kanat" if ("left" in ad or "right" in ad) and "center" not in ad else "santrafor"
    return ""


def espn_mac_kadrosu(lig_kodu, eid, depo, taze):
    """Maçın kadroları {takım id: {kadro, ilk11, kirmizi, sari, mevki}}. Biten maç bir kez alınır; başlamamış maçınki
    (ilk 11 açıklandıysa dolu) 30 dakikada bir yenilenir."""
    a_ = f"m2|{lig_kodu}|{eid}"
    x = depo.get(a_)
    if x and (not taze or time.time() - x["t"] < 1800):
        return x["v"]
    j = _espn_al(lig_kodu, f"summary?event={eid}")
    v = {}
    for ro in j.get("rosters") or []:
        tid = str((ro.get("team") or {}).get("id") or "")
        kad, ilk, kir, sar, mev = [], [], [], [], {}
        for p in ro.get("roster") or []:
            if not isinstance(p, dict):
                continue
            aid = str((p.get("athlete") or {}).get("id") or "")
            if not aid:
                continue
            kad.append(aid)
            if p.get("starter"):
                ilk.append(aid)
                if _espn_ince_mevki(p):
                    mev[aid] = _espn_ince_mevki(p)
            st = _espn_sayilar(p.get("stats") or [])
            oyun = [q for q in p.get("plays") or [] if isinstance(q, dict)]
            if (st.get("redCards") or 0) > 0 or any(q.get("redCard") for q in oyun):
                kir.append(aid)
            if (st.get("yellowCards") or 0) > 0 or any(q.get("yellowCard") for q in oyun):
                sar.append(aid)
        if tid:
            v[tid] = {"kadro": kad, "ilk11": ilk, "kirmizi": kir, "sari": sar, "mevki": mev}
    depo[a_] = {"t": time.time(), "v": v}
    return v


def _espn_olaylar(j):
    """Fikstür/takım programı cevabından sade maç listesi: [{id, t, bitti, ev: [id, ad, kısa ad], dep: [...]}]"""
    ev = []
    for y in j.get("events") or []:
        c = (y.get("competitions") or [{}])[0]
        tak = {q.get("homeAway"): q.get("team") or {} for q in c.get("competitors") or []}
        durum = ((c.get("status") or y.get("status") or {}).get("type") or {})
        yan = lambda t: [str(t.get("id") or ""), t.get("displayName") or t.get("name") or "", t.get("shortDisplayName") or ""]
        ev.append({"id": str(y.get("id") or ""), "t": y.get("date") or "", "bitti": bool(durum.get("completed")),
                   "ev": yan(tak.get("home") or {}), "dep": yan(tak.get("away") or {})})
    return ev


def espn_fikstur(lig_kodu, gun, depo):
    """Ligin o günkü maçları (2 saatte bir)."""
    a_ = f"f|{lig_kodu}|{gun:%Y%m%d}"
    x = depo.get(a_)
    if x and time.time() - x["t"] < 2 * 3600:
        return x["v"]
    v = _espn_olaylar(_espn_al(lig_kodu, f"scoreboard?dates={gun:%Y%m%d}"))
    depo[a_] = {"t": time.time(), "v": v}
    return v


def espn_program(lig_kodu, tid, depo):
    """Takımın bu sezonki lig maçları (6 saatte bir); son lig maçlarını bulmak için."""
    a_ = f"s|{lig_kodu}|{tid}"
    x = depo.get(a_)
    if x and time.time() - x["t"] < 6 * 3600:
        return x["v"]
    v = _espn_olaylar(_espn_al(lig_kodu, f"teams/{tid}/schedule"))
    depo[a_] = {"t": time.time(), "v": v}
    return v


def _espn_zaman(x):
    try:
        return datetime.fromisoformat(str(x["t"]).replace("Z", "+00:00"))
    except ValueError:
        return None


# Eksik oyuncu başına çarpan (kendi golü, yenen gol, kendi isabetli şutu). 11 lig, 5 sezon, 25 367 takım-maç sınaması
# (maç kadrosunda yok, takımların sezon gücüne göre; eksik_sinama). Anlamlılığa göre küçültüldü: çarpan^(min(1, |z|/2.5)).
EKSIK_CARPAN = {
    "kaleci": (1.0, 1.072, 1.0), "stoper": (0.997, 1.010, 0.996), "bek": (0.964, 1.009, 0.987),
    "ön libero": (1.0, 1.032, 1.0), "merkez orta saha": (0.988, 1.002, 0.984), "10 numara": (0.931, 1.0, 0.944),
    "kanat": (0.944, 1.0, 0.981), "santrafor": (0.955, 1.0, 0.992),
    # mevki ayrıntısı yoksa ESPN'in kaba mevkisi
    "defans": (0.981, 1.014, 0.990), "orta saha": (0.974, 1.014, 0.979), "forvet": (0.949, 1.0, 0.983)}
KATKI_KATSAYI = math.log(0.809)  # takımın gol+asistindeki payı %100 olan oyuncu eksikse: gol x0.809 (z -5.1)
HUCUMCU = {"10 numara", "kanat", "santrafor", "forvet"}


def eksik_etkisi(ince, ga_pay, guven):
    """(kendi gol çarpanı, yenen gol çarpanı, isabetli şut çarpanı); güven < 1 ise etki o oranda küçülür. Hücumcuda
    gol etkisi mevki ortalaması ile oyuncunun gol+asist payının etkisinin geometrik ortalaması."""
    k_, y_, s_ = EKSIK_CARPAN.get(ince, (1.0, 1.0, 1.0))
    if ince in HUCUMCU:
        k_ = math.sqrt(k_ * math.exp(KATKI_KATSAYI * ga_pay))
    return k_ ** guven, y_ ** guven, s_ ** guven


def eksik_etki_yazisi(takim, kendi, yenen, sut):
    parca = []
    if kendi < 0.995:
        parca.append(f"gol beklentisi %{100 * (kendi - 1):.0f}")
    if sut < 0.995:
        parca.append(f"isabetli şut %{100 * (sut - 1):.0f}")
    if yenen > 1.005:
        parca.append(f"yiyeceği gol %+{100 * (yenen - 1):.0f}")
    return f"Etkisi ({takim}): " + ", ".join(parca) + "." if parca else "Bu eksiklerin gole etkisi küçük."


def _fpl_bul(ad, liste):
    """ESPN adını Premier League resmi listesindeki oyuncuyla eşler: (durum, oynama ihtimali) ya da None."""
    w = _hakem_sozcuk(ad)
    if not w:
        return None
    for tam, kisa, durum, sans in liste:
        t_, k_ = _hakem_sozcuk(tam), _hakem_sozcuk(kisa)
        if t_ and (t_ == w or (t_[-1] == w[-1] and t_[0][0] == w[0][0])):
            return durum, sans
        if k_ and set(k_) <= set(w) and k_[-1] == w[-1]:
            return durum, sans
    return None


def kilit_oyuncular(gelecek, detay, simdi, klasor):
    """5 büyük lig ve Süper Lig: her takımın kilit oyuncuları (bu sezon ilk 11'e çıkma payı, gol+asist payı) ve oynayamama
    işaretleri: açıklanan ilk 11'de yok; ESPN'de sakat; son lig maçında kırmızı kart; son lig maçında ceza sınırındaki
    sarıyı gördü; son lig maçının kadrosunda yoktu (sakat ya da cezalı olabilir). Eksiklerin gol beklentisine etkisi
    tahmine işlenir (Premier League'de resmi FPL listesi önce gelir). Dönüş: eksiği bulunan takım sayısı."""
    KILIT.clear()
    OYUNCU_VERI.clear()
    KILIT_BILGI.update(hata=[], lig={})
    if klasor:
        return 0
    dosya = veri_klasoru() / "espn_onbellek.json"
    try:
        depo = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        depo = {}
    depo = {a: x for a, x in depo.items() if time.time() - x.get("t", 0) < 7 * 86400}
    ufuk = simdi + timedelta(days=3)
    bas_ = lambda m: datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
    gorev = []  # (lig, ESPN kodu, maç, olay)
    for lig, kod_ in ESPN_LIG.items():
        maclar = [m for m in gelecek if m["Div"] == lig and simdi < bas_(m) <= ufuk]
        if not maclar:
            continue
        bilgi = KILIT_BILGI["lig"].setdefault(lig, {"mac": len(maclar), "eslesen": 0, "takim": 0, "eksik": 0})
        olay = []
        for i_ in range((ufuk.date() - simdi.date()).days + 1):
            try:
                olay += espn_fikstur(kod_, simdi.date() + timedelta(days=i_), depo)
            except Exception as h:
                KILIT_BILGI["hata"].append(f"{lig} fikstür: {str(h)[:80]}")
        acik = [y for y in olay if not y["bitti"]]
        for m in maclar:
            x = None
            for i_ in (1, 2):
                al = lambda y, i_=i_: ((_espn_zaman(y) or simdi).astimezone(TR).date(), y["ev"][i_], y["dep"][i_])
                x = _mac_bul(acik, m["HomeTeam"], m["AwayTeam"], tarih(m["Date"]), al)
                if x:
                    break
            if x:
                bilgi["eslesen"] += 1
                gorev.append((lig, kod_, m, x, olay))
    # ağ isteklerini toplu ve paralel yap: önce kadrolar ve takım programları, sonra son iki lig maçının kadroları ve
    # (maça 2 saatten az kaldıysa) açıklanan ilk 11
    def getir(t):
        try:
            if t[0] == "k":
                espn_kadro(t[1], t[2], depo)
            elif t[0] == "s":
                espn_program(t[1], t[2], depo)
            else:
                espn_mac_kadrosu(t[1], t[2], depo, t[0] == "o")
            return None
        except Exception as h:
            return f"{t[0]} {t[2]}: {str(h)[:50]}"
    istek = {(t_, kod_, tid) for lig, kod_, m, x, olay in gorev for tid in (x["ev"][0], x["dep"][0]) for t_ in ("k", "s")}
    with ThreadPoolExecutor(6) as h_:
        hatalar = [z for z in h_.map(getir, sorted(istek)) if z]
    son_iki = {}
    for lig, kod_, m, x, olay in gorev:
        for tid in (x["ev"][0], x["dep"][0]):
            prg = (depo.get(f"s|{kod_}|{tid}") or {}).get("v") or []
            son_iki[(kod_, tid, mac_no(m))] = sorted((y for y in prg if y["bitti"] and (_espn_zaman(y) or simdi) < bas_(m)),
                                                     key=lambda y: _espn_zaman(y) or simdi)[-2:]
    istek2 = {("m", kod_, y["id"]) for (kod_, _, _), v in son_iki.items() for y in v}
    istek2 |= {("o", kod_, x["id"]) for lig, kod_, m, x, olay in gorev if bas_(m) - simdi <= timedelta(hours=2)}
    with ThreadPoolExecutor(6) as h_:
        hatalar += [z for z in h_.map(getir, sorted(istek2)) if z]
    KILIT_BILGI["hata"] += hatalar[:5]
    KILIT_BILGI["istek"] = (len(istek) + len(istek2), len(hatalar))
    n_ = 0
    for lig, kod_, m, x, olay in gorev:
        bilgi = KILIT_BILGI["lig"][lig]
        on_kadro = (depo.get(f"m2|{kod_}|{x['id']}") or {}).get("v") or {} if bas_(m) - simdi <= timedelta(hours=2) else {}
        for tid, takim in ((x["ev"][0], m["HomeTeam"]), (x["dep"][0], m["AwayTeam"])):
            kadro = [dict(p) for p in ((depo.get(f"k|{kod_}|{tid}") or {}).get("v") or [])]
            tm_mac = max([p["mac"] for p in kadro] or [0])
            if tm_mac < 4:
                continue
            bilgi["takim"] += 1
            ga_top = sum(p["gol"] + p["asist"] for p in kadro) or 1
            for p in kadro:
                p["ilk"] = max(0, p["mac"] - p["yedek"])
                p["ilk_pay"] = min(1.0, p["ilk"] / tm_mac)
                p["ga_pay"] = (p["gol"] + p["asist"]) / ga_top
            # kilit = ilk 11'in düzenli oyuncusu (sınamadaki tanım: lig maçlarının %60'ında ilk 11) ya da gol+asistin dörtte biri
            kilit = [p for p in kadro if p["ga_pay"] >= 0.25 or (tm_mac >= 6 and p["ilk_pay"] >= 0.6)]
            once = son_iki.get((kod_, tid, mac_no(m))) or []
            mk = lambda y: ((depo.get(f"m2|{kod_}|{y['id']}") or {}).get("v") or {}).get(tid)
            son = mk(once[-1]) if once else None
            sonda = mk(once[0]) if len(once) == 2 else None
            ilk11 = (on_kadro.get(tid) or {}).get("ilk11") or []
            OYUNCU_VERI[(mac_no(m), takim)] = {"kod": kod_, "eid": x["id"], "tid": tid, "kadro": kadro, "ilk11": ilk11}
            sinir = SARI_SINIR.get(lig, 5)
            eksik = []
            resmi = detay.fpl_durum.get((lig, takim)) if lig == "E0" else None
            for p in kilit:
                neden = None
                fd = _fpl_bul(p["ad"], resmi) if resmi else None
                if len(ilk11) >= 11:
                    if p["id"] not in ilk11:
                        neden = ("açıklanan ilk 11'de yok", 1.0)
                elif fd:  # Premier League resmi listesi ESPN işaretlerinden önce gelir
                    durum_, sans_ = fd
                    if durum_ in ("i", "s", "d"):
                        yok_ = 1 - sans_ / 100 if sans_ is not None else (0.5 if durum_ == "d" else 1.0)
                        if yok_ > 0:
                            neden = ({"i": "sakat", "s": "cezalı", "d": "oynaması şüpheli"}[durum_]
                                     + (f" (oynama ihtimali %{sans_:.0f})" if sans_ is not None and durum_ != "s" else "")
                                     + ", Premier League resmi listesi", yok_)
                elif p["sakat"]:
                    neden = (f"sakat ({p['sakat']})", 0.9)
                elif son and p["id"] in son["kirmizi"]:
                    neden = ("son lig maçında kırmızı kart gördü: cezalı", 1.0)
                elif son and p["id"] in son["sari"] and p["sari"] and p["sari"] % sinir == 0:
                    neden = (f"son lig maçında {p['sari']}. sarı kartını gördü: cezalı olabilir", 0.8)
                elif son and son["kadro"] and p["id"] not in son["kadro"]:
                    if sonda and p["id"] in sonda["kirmizi"]:
                        continue  # son maçı kırmızı kart cezasıyla kaçırdı, şimdi dönüyor
                    if sonda and p["id"] in sonda["sari"] and p["sari"] and p["sari"] % sinir == 0:
                        continue  # sarı kart cezasını son maçta çekti
                    neden = ("muhtemelen sakat: son lig maçının kadrosunda yoktu, kart cezası yok", 0.7)
                if neden:
                    ince = next((x["mevki"].get(p["id"]) for x in (son, sonda) if x and x.get("mevki", {}).get(p["id"])),
                                None) or {"G": "kaleci", "D": "defans", "M": "orta saha", "F": "forvet"}.get(p["mevki"], "")
                    eksik.append((p, neden, ince) + eksik_etkisi(ince, p["ga_pay"], neden[1]))
            # mevkiye göre etki (11 lig, 5 sezon sınaması): kendi golü, yenen gol, kendi isabetli şutu
            kendi = math.prod(z[3] for z in eksik)
            yenen = math.prod(z[4] for z in eksik)
            hucum = min(0.25, 1 - kendi)
            savunma = min(0.20, yenen - 1)
            sirali = sorted(kilit, key=lambda p: -(p["ga_pay"] + 0.5 * p["ilk_pay"]))
            KILIT[(lig, takim)] = {"eksik": [(p["ad"], ince, n__[0], n__[1], ke, ye, se_) for p, n__, ince, ke, ye, se_ in eksik],
                                   "kilit": [p["ad"] for p in sirali], "ilk11": len(ilk11) >= 11,
                                   "son": once[-1]["t"][:10] if once else None,
                                   "etki": (kendi, yenen, math.prod(z[5] for z in eksik))}
            if not eksik:
                pass
            else:
                n_ += 1
                bilgi["eksik"] += len(eksik)
            if lig == "E0" and (lig, takim) in detay.kadro and len(ilk11) < 11:
                # Premier League: resmi listedeki bütün eksikler yazıda kalır; gol beklentisine kilit oyuncuların
                # sınamayla ölçülen etkisi işlenir
                detay.sakat[(lig, takim)] = (hucum, savunma, [f"{p['ad']} ({ince}, {n__[0]})" for p, n__, ince, *_ in eksik]
                                             or (detay.sakat.get((lig, takim)) or (0, 0, []))[2])
                if eksik:
                    detay.kadro[(lig, takim)] += " " + eksik_etki_yazisi(takim, kendi, yenen, KILIT[(lig, takim)]["etki"][2])
                continue
            kilit_ad = ", ".join(p["ad"] for p in sirali[:6])
            notlar = [f"{p['ad']} ({ince}, {n__[0]})" for p, n__, ince, *_ in eksik]
            detay.sakat[(lig, takim)] = (hucum, savunma, notlar)
            detay.kadro[(lig, takim)] = (
                f"{takim}: kilit oyunculardan " + "; ".join(notlar) + ". " + eksik_etki_yazisi(takim, kendi, yenen,
                                                                                               KILIT[(lig, takim)]["etki"][2])
                + f" Kilit oyuncular: {kilit_ad}." if eksik else
                f"{takim}: kilit oyuncuların ({kilit_ad}) hepsi " + ("açıklanan ilk 11'de." if len(ilk11) >= 11 else
                                                                    "son lig maçının kadrosundaydı; bilinen kart cezası yok."))
            detay.yalniz_isim.discard((lig, takim))
    try:
        dosya.write_text(json.dumps(depo, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return n_


def kilit_karari(detay, m, s):
    """Kilit oyuncu eksikse bu bahis için kısa karar: (sınıf, metin) ya da None."""
    eks = {t: [f"{x[0]} ({x[1]}, {_kisa_neden(x[2])})" for x in (KILIT.get((m["Div"], t)) or {}).get("eksik", [])]
           for t in (m["HomeTeam"], m["AwayTeam"])}
    if not any(eks.values()):
        return None
    adlar = "; ".join(f"{t}: {', '.join(v[:3])}" for t, v in eks.items() if v)
    ad = s[0]
    v = detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
    kosul = bahis_kosulu(ad)
    if ad == IKI_YARI:
        kosul = lambda h, a, x, y: x > 0 and y > 0 and h > x and a > y
    if not v or not kosul or kategori(ad) in (KART, 4) or ad.startswith("Kırmızı"):
        return ("orta", f"Kilit eksik: {adlar}. Bu bahis skora bağlı değil; eksiklerin etkisi ölçülmedi, ilk 11'i kontrol et.")
    pay = detay.ilk_yari.get(m["Div"], 0.45)
    once, sonra = (sum(q for sk, q in skor_dagilimi(*l, pay).items() if kosul(*sk)) for l in v)
    o = IDDAA.get((mac_no(m), ad), (s[1],))[0]
    deg = f"ihtimal %{100 * once:.0f} → %{100 * sonra:.0f}"
    if sonra <= once - 0.04:
        return ("kotu", f"Oynanmaz: kilit eksik ({adlar}) bu bahsi zayıflatıyor, {deg}.")
    if sonra < once - 0.02:
        return ("orta", f"Dikkatli oyna: kilit eksik ({adlar}), {deg}"
                        + (f"; {o:.2f} oranla 100 TL'den {100 * sonra * o:.0f}." if o else "."))
    if sonra >= once + 0.02:
        return ("iyi", f"Oynanır: eksik bu bahsin lehine ({adlar}), {deg}.")
    return ("iyi", f"Oynanır: kilit eksik var ({adlar}) ama bu bahsi pek etkilemiyor ({deg}).")


def _kisa_neden(n):
    for a, b in (("muhtemelen sakat", "muhtemelen sakat"), ("ilk 11'de yok", "ilk 11'de yok"), ("kırmızı", "cezalı"),
                 ("sarı", "cezalı olabilir"), ("şüpheli", "oynaması şüpheli"), ("cezalı", "cezalı"), ("sakat", "sakat")):
        if a in n:
            return b
    return "eksik"


def kilit_rozeti(detay, m, s):
    """Kilit eksik yalnız bu bahsi gerçekten etkiliyorsa gösterilir (kullanıcı isteği, 20.12: bahisle ilgisi olmayan
    eksik "sistem saçmalıyor" hissi veriyor): zayıflatıyor, dikkat gerektiriyor ya da bahsin lehine. Etkisi ölçülmeyen
    (kart, korner) ve "pek etkilemiyor" durumları açılır kısımda kalır."""
    k_ = kilit_karari(detay, m, s)
    goster = k_ and ("skora bağlı değil" not in k_[1] and "pek etkilemiyor" not in k_[1])
    return (f"<small class='kilit {k_[0]}-yazi'>{html.escape(k_[1])}</small>" if goster else "") + nobet_rozeti(m, s)


NOBET_ACIK = {}  # nöbet anahtarı -> (uyarı, son gözlem): maçı başlamamış uyarılar (bir kez okunur)


def nobet_rozeti(m, s):
    """Kupondaki bahis için oran nöbetinin açık uyarısı varsa: İddaa oranı Pinnacle'ın adil oranının üstünde."""
    if not NOBET_ACIK:
        d_ = nobet_durumu() or {}
        goz_ = d_.get("gozlem", {})
        NOBET_ACIK.update({x["k"]: (x, goz_.get(x["k"], {}).get("son")) for x in d_.get("uyarilar", [])
                           if x.get("bas", 0) > time.time()} or {"": None})
    olay, k = IDDAA_OLAY.get(mac_no(m)), _iddaa_secenek(s[0])
    if not olay or not k:
        return ""
    v = NOBET_ACIK.get(f"{olay[0]}|{k[0]}|{_sov(k[1]) if k[1] else ''}|{k[2]}")
    if not v:
        return ""
    x, son = v
    g_ = son[1] * son[2] if son and son[2] else x["getiri"]
    return (f"<small class='kilit iyi-yazi'>Oran nöbeti: İddaa {x['oran']:.2f} verdiğinde adil oran {1 / x['p']:.2f} idi; "
            f"son kontrolde 100 TL'den {100 * g_:.0f}. Oran hâlâ aynıysa değerli.</small>")


EKSIK_BULGU_HTML = (
    "<p><b>Eksik oyuncu neyi değiştiriyor?</b> 11 lig, 5 sezon, 25 bin takım-maç: düzenli ilk 11 oyuncusu maç kadrosunda "
    "yokken takımın sonucu, takım gücüne göre beklenenle karşılaştırıldı.</p><ul class='karar'>"
    "<li><b>Kaleci</b> eksikse takım %7 daha çok gol yiyor (en büyük savunma etkisi).</li>"
    "<li><b>Ön libero</b> eksikse %3, <b>stoper</b> ya da <b>bek</b> eksikse %1 daha çok gol yiyor: stoperin etkisi beklenenden "
    "küçük, rakibin isabetli şutu %2 artıyor.</li>"
    "<li><b>10 numara</b> eksikse gol %7, isabetli şut %6 düşüyor; <b>merkez orta saha</b> eksikse isabetli şut %2 düşüyor. "
    "Ön libero eksikliği şutu değil, savunmayı bozuyor.</li>"
    "<li><b>Kanat</b> eksikse gol %6, <b>santrafor</b> eksikse %4.5 düşüyor. Takımın gol ve asistinde payı büyük oyuncunun "
    "eksikliği daha çok etkiliyor (payı %30 olan oyuncu: gol yaklaşık %6 az).</li></ul>"
    "<p><small>Piyasa (kapanış oranları) bu eksiklerin çoğunu zaten fiyatlıyor; fiyatlamadığı ya da az fiyatladığı yerler: "
    "kaleci (%5 daha çok gol) ve kanat oyuncusu (%4 daha az gol). Bu etkiler gol beklentisine işlendi; kupon seçimleri buna "
    "göre değişiyor.</small></p>")


def kilit_html(havuz, detay):
    """Kilit oyuncu eksikleri ve maç sonucu / gol bahislerine etkisi."""
    e = html.escape
    sat = []
    for m, _ in havuz:
        eks = [(t, x) for t in (m["HomeTeam"], m["AwayTeam"]) for x in (KILIT.get((m["Div"], t)) or {}).get("eksik", [])]
        if not eks:
            continue
        v = detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
        etki = ""
        if v:
            pay = detay.ilk_yari.get(m["Div"], 0.45)
            D0, D1 = (skor_dagilimi(*l, pay) for l in v)
            p_ = lambda D, f: 100 * sum(q for sk, q in D.items() if f(*sk)) / (sum(D.values()) or 1)
            etki = " · ".join(f"{a_} %{p_(D0, f):.0f} → %{p_(D1, f):.0f}" for a_, f in (
                ("ev kazanır", lambda h, a, x, y: h > a), ("beraberlik", lambda h, a, x, y: h == a),
                ("deplasman kazanır", lambda h, a, x, y: h < a), ("2.5 üst", lambda h, a, x, y: h + a > 2.5)))
        sat.append(f"<li><b>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</b> <small>{e(m['Date'][:5])} {e(m['Time'])} · "
                   f"{e(LIGLER.get(m['Div'], m['Div']))}</small><br>"
                   + "<br>".join(f"{e(t)}: <b>{e(x[0])}</b> ({e(x[1] or 'oyuncu')}) {e(x[2])}" for t, x in eks)
                   + "".join(f"<br><small>{e(eksik_etki_yazisi(t, *KILIT[(m['Div'], t)]['etki']))}</small>"
                             for t in (m["HomeTeam"], m["AwayTeam"]) if (KILIT.get((m["Div"], t)) or {}).get("eksik"))
                   + (f"<br><small>Tahmine etkisi: {e(etki)}</small>" if etki else "") + "</li>")
    kap = ", ".join(f"{LIGLER.get(l, l)} {b['eslesen']}/{b['mac']} maç" for l, b in KILIT_BILGI.get("lig", {}).items())
    return ("<section><h2>Kilit oyuncu eksikleri</h2>" + EKSIK_BULGU_HTML + "<p><small>5 büyük lig ve Süper Lig, önümüzdeki 3 gün. Kilit oyuncu: bu "
            "sezon lig maçlarının en az %60'ında ilk 11'e çıkan ya da takımın gol ve asistinin dörtte birini yapan oyuncu. "
            "Premier League'de resmi sakat/cezalı listesi kullanılır. Öteki liglerde işaretler: açıklanan ilk 11 (maça 2 saatten az kala), son lig maçındaki kırmızı kart ve ceza "
            "sınırındaki sarı, son lig maçının kadrosunda olmamak (sakat ya da cezalı olabilir). Eksikler gol "
            "beklentisine işlendi; her kupon bahsinin altında oynanır/oynanmaz kararı var."
            + (f" Kapsam: {e(kap)}." if kap else "") + "</small></p>"
            + (f"<ul class='kilit-liste'>{''.join(sat)}</ul>" if sat else "<p>Şu an kilit oyuncusu eksik görünen maç yok.</p>")
            + "</section>")


def isaret(a, b):
    return "1" if a > b else "x" if a == b else "2"


def bahisler():
    """(tür, olasılıkların toplamı, [(ad, oran anahtarı, koşul(ev, dep, iy_ev, iy_dep))])"""
    g = []

    def ekle(tur, toplam, liste):
        g.append((tur, toplam, liste))

    for scope, on, iy in (("full_time", "", 0), ("first_half", "İlk yarı ", 1), ("second_half", "İkinci yarı ", 2)):
        def skor(f, iy=iy):
            if iy == 0:
                return lambda h, a, x, y: f(h, a)
            if iy == 1:
                return lambda h, a, x, y: None if x is None or y is None else f(x, y)
            return lambda h, a, x, y: None if x is None or y is None else f(h - x, a - y)

        def k(piyasa, secim, cizgi=None, scope=scope):
            return (piyasa, scope, cizgi, secim)

        ekle("taraf", 1, [(on + ("Maç sonucu " if not iy else "sonucu ") + ad, k("home_draw_away", s),
                           skor(lambda h, a, i=ad: isaret(h, a) == i.lower()))
                          for ad, s in (("1", "home"), ("X", "draw"), ("2", "away"))])
        ekle("taraf", 2, [(on + "Çifte şans " + ad, k("double_chance", ad),
                           skor(lambda h, a, i=ad: isaret(h, a) in i.lower()))
                          for ad in ("1X", "12", "X2")])
        for c in ((0.5, 1.5, 2.5, 3.5, 4.5, 5.5) if not iy else (0.5, 1.5, 2.5)):
            ekle("gol", 1, [(f"{on}{c} {ad}", k("over_under", s, c), skor(lambda h, a, c=c, u=u: (h + a > c) == u))
                            for ad, s, u in (("Üst", "over", True), ("Alt", "under", False))])
        ekle("gol", 1, [(on + "Karşılıklı gol " + ad, k("both_teams_to_score", s),
                         skor(lambda h, a, v=v: (h > 0 and a > 0) == v))
                        for ad, s, v in (("Var", "yes", True), ("Yok", "no", False))])
        ekle("gol", 1, [(on + "Toplam gol " + ad, k("odd_or_even", s), skor(lambda h, a, t=t: (h + a) % 2 == t))
                        for ad, s, t in (("Tek", "odd", 1), ("Çift", "even", 0))])
    for c in (-3.0, -2.0, -1.0, 1.0, 2.0, 3.0):
        yazi = f"Handikap ({f'{c:.0f}:0' if c > 0 else f'0:{-c:.0f}'}) "
        ekle("taraf", 1, [(yazi + ad, ("european_handicap", "full_time", -c if s == "away" else c, s),
                           lambda h, a, x, y, c=c, i=ad: isaret(h + c, a) == i.lower())
                          for ad, s in (("1", "home"), ("X", ""), ("2", "away"))])
    ekle("taraf", 1, [(f"İlk yarı/Maç sonucu {i.upper()}/{t.upper()}", ("half_full_time", "full_time", None, f"{i}/{t}"),
                       lambda h, a, x, y, i=i, t=t: None if x is None or y is None
                       else isaret(x, y) == i and isaret(h, a) == t)
                      for i in "1x2" for t in "1x2"])
    return g


BAHISLER = bahisler()


def turev_bahisler():
    """Kaynakta oranı olmayan bahisler. İhtimalleri piyasanın ima ettiği gol beklentisinden hesaplanır."""
    g = []
    for takim, i in (("Ev sahibi", 0), ("Deplasman", 1)):
        for c in (0.5, 1.5, 2.5):
            for ad, u in (("Üst", True), ("Alt", False)):
                g.append((f"{takim} {c} {ad}", lambda h, a, x, y, i=i, c=c, u=u: ((h, a)[i] > c) == u))
    for ad, k in (("Maç sonucu 1", lambda h, a: h > a), ("Maç sonucu 2", lambda h, a: h < a),
                  ("Çifte şans 1X", lambda h, a: h >= a), ("Çifte şans X2", lambda h, a: h <= a)):
        for c, u, yazi in ((1.5, True, "1.5 Üst"), (2.5, True, "2.5 Üst"), (3.5, False, "3.5 Alt"),
                           (4.5, False, "4.5 Alt")):
            g.append((f"{ad} ve {yazi}", lambda h, a, x, y, k=k, c=c, u=u: k(h, a) and (h + a > c) == u))
    g.append(("Karşılıklı gol Var ve 2.5 Üst", lambda h, a, x, y: h > 0 and a > 0 and h + a > 2))
    for alt, ust, yazi in ((0, 1, "0-1"), (2, 3, "2-3"), (4, 5, "4-5"), (4, 99, "4 ve üzeri")):
        g.append((f"Toplam gol {yazi}", lambda h, a, x, y, alt=alt, ust=ust: alt <= h + a <= ust))
    for ad, k in (("1", lambda h, a: h > a), ("X", lambda h, a: h == a), ("2", lambda h, a: h < a)):
        for yazi, v in (("Var", True), ("Yok", False)):
            g.append((f"Maç sonucu {ad} ve Karşılıklı gol {yazi}",
                      lambda h, a, x, y, k=k, v=v: k(h, a) and (h > 0 and a > 0) == v))

    def yarili(f):  # ilk yarı skoru yoksa sonuç bilinmiyor
        return lambda h, a, x, y: None if x is None or y is None else f(x, y, h - x, a - y)

    g += [("Toplam gol: daha çok gol ilk yarıda", yarili(lambda x, y, u, v: x + y > u + v)),
          ("Toplam gol: daha çok gol ikinci yarıda", yarili(lambda x, y, u, v: x + y < u + v)),
          ("Toplam gol: iki yarıda eşit", yarili(lambda x, y, u, v: x + y == u + v)),
          ("İki yarıda da 0.5 Üst", yarili(lambda x, y, u, v: x + y > 0 and u + v > 0)),
          ("İki yarıda da 1.5 Alt", yarili(lambda x, y, u, v: x + y < 2 and u + v < 2)),
          ("Ev sahibi iki yarıda da gol atar", yarili(lambda x, y, u, v: x > 0 and u > 0)),
          ("Deplasman iki yarıda da gol atar", yarili(lambda x, y, u, v: y > 0 and v > 0)),
          ("Ev sahibi gol yemeden kazanır", lambda h, a, x, y: h > 0 and a == 0),
          ("Deplasman gol yemeden kazanır", lambda h, a, x, y: a > 0 and h == 0),
          ("Ev sahibi iki yarıdan birini kazanır", yarili(lambda x, y, u, v: x > y or u > v)),
          ("Deplasman iki yarıdan birini kazanır", yarili(lambda x, y, u, v: y > x or v > u))]
    for yari, al in (("İlk yarı", lambda x, y, u, v: (x, y)), ("İkinci yarı", lambda x, y, u, v: (u, v))):
        for takim, i in (("Ev sahibi", 0), ("Deplasman", 1)):
            for c, yon, u_ in ((0.5, "Üst", True), (0.5, "Alt", False), (1.5, "Alt", False)):
                g.append((f"{yari} {takim} {c} {yon}",
                          yarili(lambda x, y, u, v, al=al, i=i, c=c, u_=u_: (al(x, y, u, v)[i] > c) == u_)))
    return g


TUREV = turev_bahisler()


def arindir(oranlar):
    """Bahis şirketinin payını çıkarır (üs yöntemi: yüksek oranlılardan daha çok pay düşülür)."""
    alt, ust = 0.5, 2.0
    for _ in range(40):
        k = (alt + ust) / 2
        if sum((1 / o) ** k for o in oranlar) > 1:
            alt = k
        else:
            ust = k
    return [(1 / o) ** k for o in oranlar]


# Düşük skor düzeltmesi (Dixon-Coles): iki takımın golleri tam bağımsız değildir; 0-0 ve 1-1 bağımsız Poisson'un
# dediğinden biraz sık, 1-0 ve 0-1 biraz seyrek olur. Bu sezonun 830 maçında bütün pazarların oranlarıyla sınandı:
# 2.5 dışındaki alt/üst, karşılıklı gol, handikap, İY/MS gibi pazarlarda modelin piyasaya uzaklığı %7 azaldı.
DC_RHO = -0.05

# Skor modelinin kör noktaları (21.12; 20 lig, 5 sezon, 31.390 maç). Model (Poisson + düşük skor düzeltmesi) maç
# sonucu ve 2.5 alt/üst kapanış oranlarına uydurulunca gerçekte: 2-2, 3-3 gibi gollü beraberlikler ve geri dönüşler
# (İY 1 / MS 2) daha sık; 4-0, 4-1 gibi farklı galibiyetler ve 0-0 daha seyrek. Bu çarpanlar uydurmanın içine ve skor
# dağılımına konunca, ilk 3 sezonda öğrenilip son 2 sezonda (9.197 maç, görmediği veri) sınandığında 143 seçeneğin
# 125'inde isabet arttı: KG Var model %52.4 → %54.0 (gerçek %54.6), Handikap (0:1) 1 %23.8 → %21.9 (gerçek %21.3),
# Deplasman 0.5 Üst %68.8 → %69.9 (gerçek %70.4), 4.5 Alt %84.7 → %85.0 (gerçek %86.0). Çarpanlar 5 sezonun tamamından
# (her hücre 200 maçlık ön bilgiyle 1'e çekilerek). İddaa'nın gol pazarları da aynı modelle fiyatlanıyor (2_699'da
# ilişki 0.999): düzeltilmiş ihtimal, İddaa'nın sistemli yanıldığı yeri gösterir. SKOR_F1: maç sonu skoru (4'ten büyük
# skorlar sonuca göre), SKOR_F2: ilk yarı sonucu / maç sonucu.
SKOR_F1 = {('diğer', '1'): 0.829, ('diğer', '2'): 0.865, ('diğer', 'X'): 1.204, (0, 0): 0.94, (0, 1): 1.02, (0, 2): 0.962, (0, 3): 1.037, (0, 4): 0.945, (1, 0): 1.08, (1, 1): 1.015, (1, 2): 1.055, (1, 3): 0.952, (1, 4): 0.897, (2, 0): 0.913, (2, 1): 1.088, (2, 2): 1.168, (2, 3): 1.012, (2, 4): 0.759, (3, 0): 0.961, (3, 1): 0.969, (3, 2): 1.101, (3, 3): 1.167, (3, 4): 1.036, (4, 0): 0.881, (4, 1): 0.838, (4, 2): 0.959, (4, 3): 1.043, (4, 4): 1.124}
SKOR_F2 = {('1', '1'): 0.987, ('1', '2'): 1.3, ('1', 'X'): 1.078, ('2', '1'): 1.177, ('2', '2'): 0.958, ('2', 'X'): 1.052, ('X', '1'): 0.97, ('X', '2'): 0.989, ('X', 'X'): 0.984}


def _harf(p, q):
    return "1" if p > q else "X" if p == q else "2"


def skor_carpani(h, a, x=None, y=None):
    f = SKOR_F1.get((h, a) if h <= 4 and a <= 4 else ("diğer", _harf(h, a)), 1.0)
    return f * SKOR_F2.get((_harf(x, y), _harf(h, a)), 1.0) if x is not None else f


_SKOR_F1M = [[skor_carpani(i, j) for j in range(16)] for i in range(16)]
# seçenek başına 5 sezon ortalaması: düzeltilmiş / düzeltmesiz model ihtimali (İddaa fiyatı da aynı yanlılığı taşıyor mu
# sınaması için; yalnız %2'den çok kayanlar)
SKOR_R = {'Ev sahibi 0.5 Alt': 0.952, 'Ev sahibi 2.5 Üst': 0.96, 'Deplasman 0.5 Üst': 1.021, 'Deplasman 0.5 Alt': 0.955, 'Deplasman 1.5 Üst': 1.025, 'Deplasman 2.5 Üst': 0.969, 'Maç sonucu 1 ve 1.5 Üst': 0.97, 'Maç sonucu 2 ve 1.5 Üst': 0.979, 'Çifte şans 1X ve 2.5 Üst': 1.028, 'Çifte şans X2 ve 1.5 Üst': 1.028, 'Çifte şans X2 ve 2.5 Üst': 1.044, 'Karşılıklı gol Var ve 2.5 Üst': 1.039, 'Maç sonucu 1 ve Karşılıklı gol Yok': 0.965, 'Maç sonucu X ve Karşılıklı gol Var': 1.094, 'Maç sonucu X ve Karşılıklı gol Yok': 0.924, 'Maç sonucu 2 ve Karşılıklı gol Yok': 0.965, 'Ev sahibi gol yemeden kazanır': 0.965, 'Deplasman gol yemeden kazanır': 0.965, 'Ev sahibi iki yarıdan birini kazanır': 1.024, 'Deplasman iki yarıdan birini kazanır': 1.031, 'Maç sonucu X': 1.042, '0.5 Alt': 0.924, '4.5 Üst': 0.957, '5.5 Üst': 0.937, 'Karşılıklı gol Var': 1.039, 'Karşılıklı gol Yok': 0.959, 'Toplam gol Tek': 1.024, 'Toplam gol Çift': 0.977, 'İlk yarı Toplam gol Tek': 1.023, 'İkinci yarı sonucu 2': 1.022, 'İkinci yarı 0.5 Alt': 0.974, 'Handikap (0:3) 1': 0.856, 'Handikap (0:3) X': 0.914, 'Handikap (0:2) 1': 0.891, 'Handikap (0:2) X': 0.927, 'Handikap (0:2) 2': 1.028, 'Handikap (0:1) 1': 0.911, 'Handikap (0:1) X': 1.08, 'Handikap (1:0) X': 1.032, 'Handikap (1:0) 2': 0.924, 'Handikap (2:0) X': 0.921, 'Handikap (2:0) 2': 0.928, 'Handikap (3:0) X': 0.956, 'Handikap (3:0) 2': 0.874, 'İlk yarı/Maç sonucu 1/1': 0.964, 'İlk yarı/Maç sonucu 1/X': 1.156, 'İlk yarı/Maç sonucu 1/2': 1.31, 'İlk yarı/Maç sonucu 2/1': 1.235, 'İlk yarı/Maç sonucu 2/X': 1.128, 'İlk yarı/Maç sonucu 2/2': 0.943}


def dc_carpani(i, j, l1, l2, rho=DC_RHO):
    if i == 0 and j == 0:
        return max(0.0, 1 - l1 * l2 * rho)
    if i == 0 and j == 1:
        return max(0.0, 1 + l1 * rho)
    if i == 1 and j == 0:
        return max(0.0, 1 + l2 * rho)
    if i == 1 and j == 1:
        return max(0.0, 1 - rho)
    return 1.0


_PIYASA_BEK = {}
_PIYASA_POIS = {i: [math.exp(-i / 20) * (i / 20) ** k / math.factorial(k) for k in range(10)] for i in range(4, 81)}


def piyasa_beklentisi(m, taze=True):
    """Oranlara en iyi uyan (ev, deplasman) gol beklentisi. Maç sonucu ve 2.5 alt/üstün yanında, varsa 1.5 ve 3.5
    alt/üst ile karşılıklı gol oranları da kullanılır (yalnız iki pazara uydurulan dağılım öbür pazarlarda piyasadan
    daha çok sapıyordu); skor dağılımında düşük skor düzeltmesi var."""
    taraf = [m["oran"].get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
    gol = [m["oran"].get(("over_under", "full_time", 2.5, x)) for x in ("over", "under")]
    if not all(taraf) or not all(gol):
        return None
    hedef = {"1": 0, "X": 0, "2": 0}
    hedef["1"], hedef["X"], hedef["2"] = arindir(taraf)
    hedef["Ü2.5"] = arindir(gol)[0]
    for c in (1.5, 3.5):
        o = [m["oran"].get(("over_under", "full_time", c, x)) for x in ("over", "under")]
        if all(o) and 0.98 <= sum(1 / v for v in o) <= 1.3:
            hedef[f"Ü{c}"] = arindir(o)[0]
    o = [m["oran"].get(("both_teams_to_score", "full_time", None, x)) for x in ("yes", "no")]
    if all(o) and 0.98 <= sum(1 / v for v in o) <= 1.3:
        hedef["KG"] = arindir(o)[0]
    if taze and KESKIN_P:  # maça yakın keskin oran (Pinnacle / borsa) sabahki konsensüs oranından daha isabetli
        mn_ = mac_no(m)
        k1 = [KESKIN_P.get((mn_, f"Maç sonucu {x}")) for x in "1X2"]
        if all(v is not None for v in k1):
            hedef["1"], hedef["X"], hedef["2"] = k1
        for c in (1.5, 2.5, 3.5):
            v = KESKIN_P.get((mn_, f"{c:g} Üst"))
            if v is not None:
                hedef[f"Ü{c}"] = v
        for takim, h_ in (("Ev sahibi", "E"), ("Deplasman", "D")):  # takım golleri: iki takımın beklentisini ayırır
            for c in (0.5, 1.5, 2.5):
                v = KESKIN_P.get((mn_, f"{takim} {c:g} Üst"))
                if v is not None:
                    hedef[f"{h_}{c}"] = v
    anahtar_ = (mac_no(m), tuple(sorted((a, round(v, 5)) for a, v in hedef.items())))
    if anahtar_ in _PIYASA_BEK:
        return _PIYASA_BEK[anahtar_]
    pois = _PIYASA_POIS

    def hata(a, b):
        l1, l2 = a / 20, b / 20
        t = dict.fromkeys(hedef, 0.0)
        top = 0.0
        for i, x in enumerate(pois[a]):
            for j, y in enumerate(pois[b]):
                q = x * y * (dc_carpani(i, j, l1, l2) if i < 2 and j < 2 else 1.0) * _SKOR_F1M[i][j]
                top += q
                t["1" if i > j else "X" if i == j else "2"] += q
                if i + j > 2:
                    t["Ü2.5"] += q
                if "Ü1.5" in t and i + j > 1:
                    t["Ü1.5"] += q
                if "Ü3.5" in t and i + j > 3:
                    t["Ü3.5"] += q
                if "KG" in t and i > 0 and j > 0:
                    t["KG"] += q
                for c in (0.5, 1.5, 2.5):
                    if f"E{c}" in t and i > c:
                        t[f"E{c}"] += q
                    if f"D{c}" in t and j > c:
                        t[f"D{c}"] += q
        return sum((t[a_] / top - v) ** 2 for a_, v in hedef.items())

    en = min(((a, b) for a in range(4, 81, 4) for b in range(4, 81, 4)), key=lambda x: hata(*x))
    en = min(((a, b) for a in range(max(4, en[0] - 3), min(80, en[0] + 3) + 1)
              for b in range(max(4, en[1] - 3), min(80, en[1] + 3) + 1)), key=lambda x: hata(*x))
    _PIYASA_BEK[anahtar_] = (en[0] / 20, en[1] / 20)
    return _PIYASA_BEK[anahtar_]


ELO = {}  # takım adı (bizdeki yazım) -> ClubElo güç puanı
ELO_TUM = {}  # verimizdeki bütün takımlar (lig ve kupa yazımıyla) -> güç puanı: geçmiş rakiplerin gücünü kıyaslamak için


ELO_TAHMIN = {}  # güç puanı listesinde olmayan kulüpler: Avrupa sonuçlarından ya da bugünkü maçın oranlarından


def _elo_gercek(t):
    return ELO_TUM.get(t, ELO.get(t))


def _elo(t):
    """Rakip gücü kıyaslaması için puan: listede yoksa tahmini (sayfada “Elo” diye gösterilmez)."""
    v = _elo_gercek(t)
    return v if v is not None else ELO_TAHMIN.get(t)


def elo_tahmini_ekle(havuz, ham):
    """Güç puanı listesinde olmayan kulüpler (ör. Kıbrıs, Sırbistan, İsviçre ligleri) için rakip gücü kıyaslamasında
    kullanılacak tahmini puan: önce bugünkü maçın oranlarından (rakibinin puanı biliniyorsa; 84 bin maçta gol farkı =
    0.32 + 0.502 × puan farkı / 100), sonra Avrupa kupasındaki sonuçlarından (puanı bilinen en az 3 rakibe karşı
    performans puanı: rakiplerin ortalaması + 400 × (galibiyet - mağlubiyet) / maç)."""
    ELO_TAHMIN.clear()
    if not (ELO_TUM or ELO):
        return 0
    for m, _ in havuz:
        if m["Div"] not in AVRUPA or not m.get("oran"):
            continue
        pb = piyasa_beklentisi(m)
        ev, dep = m["HomeTeam"], m["AwayTeam"]
        if not pb or (_elo(ev) is None) == (_elo(dep) is None):
            continue
        fark = (pb[0] - pb[1] - 0.32) / 0.502 * 100  # ev - deplasman
        if _elo(ev) is None:
            ELO_TAHMIN[ev] = _elo(dep) + fark
        else:
            ELO_TAHMIN[dep] = _elo(ev) - fark
    for _ in range(2):  # ikinci turda yeni tahminler başka kulüplerin rakibi olarak kullanılır
        kayit = {}
        for lig in AVRUPA:
            for r in ham.get(lig, []):
                h, a = sayi(r.get("FTHG")), sayi(r.get("FTAG"))
                if h is None or a is None:
                    continue
                for t, o, ic, sonuc in ((r["HomeTeam"], r["AwayTeam"], True, (h > a) - (h < a)),
                                        (r["AwayTeam"], r["HomeTeam"], False, (a > h) - (a < h))):
                    if _elo(t) is None and _elo(o) is not None:
                        kayit.setdefault(t, []).append((_elo(o) + (-65 if ic else 65), sonuc))
        for t, v in kayit.items():
            if len(v) >= 3:
                ELO_TAHMIN[t] = min(1900.0, max(1150.0, sum(x for x, _ in v) / len(v) + 400 * sum(s for _, s in v) / len(v)))
    return len(ELO_TAHMIN)
ELO_BILGI = {"tarih": "", "kaynak": ""}


_ELO_HARF = str.maketrans({"ø": "o", "Ø": "O", "æ": "ae", "Æ": "Ae", "ß": "ss", "đ": "d", "Đ": "D", "ł": "l", "Ł": "L"})
# ClubElo ve açık veri setindeki kısa yazımlar (ör. “Ath Madrid”, “Sp Lisbon”) -> bizim sade anahtarımız
_ELO_TAKMA = {"ath madrid": "atletico madrid", "atletico": "atletico madrid", "lisbon": "sporting",
              "man united": "manchester united", "dortmund": "borussia dortmund", "betis": "real betis",
              "real betis balompie": "real betis", "sociedad": "real sociedad", "olympiakos": "olympiacos",
              "nijmegen": "nec", "n e c": "nec", "st gilloise": "union st gilloise", "st gillis": "union st gilloise",
              "st truiden": "sint truidense", "psv eindhoven": "psv", "aek athens": "aek", "u craiova": "craiova",
              "lech poznan": "lech", "ath bilbao": "athletic bilbao", "athletic": "athletic bilbao",
              "slavia praha": "slavia prague", "sparta praha": "sparta prague", "plzen": "viktoria plzen",
              "dinamo zagreb": "dinamo", "l red imps": "lincoln red imps", "lincoln": "lincoln red imps"}


def _elo_anahtar(ad, bizim=True):
    """Bizim adlarımızda “Paris” Avrupa kupalarında PSG'dir; ClubElo adlarında “Paris” Paris FC olabilir."""
    k = ad_anahtari(ad.translate(_ELO_HARF), bizim)
    k = _ELO_TAKMA.get(k, k)
    k2 = k.replace("ae", "a").replace("oe", "o").replace("ue", "u")
    return list(dict.fromkeys((k, _ELO_TAKMA.get(k2, k2))))


def elo_esle(bizim, elo_adlari):
    """Bizim takım adlarımız -> ClubElo'daki adı. Önce sade anahtar birebir ve tek kulübe çıkıyorsa; yoksa tek ve
    belirgin bir benzerlik (iki yönde de tek aday)."""
    anahtar = {}
    for ad in elo_adlari:
        for k in _elo_anahtar(ad, False):
            anahtar.setdefault(k, set()).add(ad)
    esle = {}
    for t in bizim:
        b = next((anahtar[k] for k in _elo_anahtar(t) if len(anahtar.get(k, ())) == 1), None)
        if b:
            esle[t] = next(iter(b))
    kalan = [t for t in bizim if t not in esle]
    if kalan:
        kullanilan = set(esle.values())
        serbest = [a for a in elo_adlari if a not in kullanilan]
        aday = {}
        for a, ts in ad_esle(serbest, kalan, True).items():  # kısa yazım bizde (ör. “PSV” / “PSV Eindhoven”)
            for t in ts:
                aday.setdefault(t, set()).add(a)
        # kısa yazım ClubElo'da (ör. “Hajduk” / “Hajduk Split”); “Paris” gibi Avrupa'da başka anlama gelen ad hariç
        for t, es in ad_esle([t for t in kalan if t not in aday and ad_anahtari(t) == ad_anahtari(t, True)],
                             serbest).items():
            aday.setdefault(t, set()).update(es)
        esle.update({t: next(iter(a)) for t, a in aday.items() if len(a) == 1})
    return esle


def elo_yukle(adlar, klasor, ham=None, kod=None, tum_adlar=None):
    """ClubElo (ücretsiz, anahtarsız): bütün Avrupa kulüplerinin aynı cetveldeki güç puanı. Avrupa kupalarında
    takımları farklı liglerden olduğu için 5-6 Avrupa maçından tanımak yanıltıyor; 2012-2026 sınamasında 5-6 maçlık
    model maç başına -1.138, Elo -1.013 log-olabilirlik verdi. Günlük liste önbelleğe alınır (site kapalıysa 7 güne
    kadar eskisi kullanılır)."""
    ELO.clear()
    ELO_TUM.clear()
    satirlar = None
    if klasor:
        dosya = Path(klasor) / "elo.csv"
        satirlar = dosya.read_text(encoding="utf-8") if dosya.exists() else None
        ELO_BILGI.update(tarih="sınama", kaynak="dosya")
    else:
        onbellek = veri_klasoru() / "elo.csv"
        bugun = datetime.now(TR).date()
        hatalar = []
        for gun_ in (bugun, bugun - timedelta(days=1)):
            for adres in (f"http://api.clubelo.com/{gun_.isoformat()}", f"https://api.clubelo.com/{gun_.isoformat()}"):
                try:
                    with urllib.request.urlopen(urllib.request.Request(
                            adres, headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi)"}), timeout=20) as r:
                        satirlar = r.read().decode("utf-8", errors="replace")
                    if satirlar.count("\n") > 100:
                        onbellek.write_text(satirlar, encoding="utf-8")
                        ELO_BILGI.update(tarih=gun_.isoformat(), kaynak="ClubElo")
                        break
                    hatalar.append(f"{adres}: {satirlar.count(chr(10))} satır")
                    satirlar = None
                except Exception as h:
                    hatalar.append(f"{adres}: {h}")
                    satirlar = None
            if satirlar:
                break
        ELO_BILGI["hata"] = "; ".join(hatalar[:2]) if not satirlar else ""
        if satirlar is None and onbellek.exists() and \
                (time.time() - onbellek.stat().st_mtime) < 7 * 86400:
            satirlar = onbellek.read_text(encoding="utf-8")
            ELO_BILGI.update(tarih=datetime.fromtimestamp(onbellek.stat().st_mtime).date().isoformat(),
                             kaynak="ClubElo (önbellek)")
    if not satirlar:
        if ham is not None:
            kendi, t_ = kendi_elo(ham, kod, klasor)
            if kendi:
                ELO.update({t: v for t, v in kendi.items() if t in set(adlar)})
                ELO_TUM.update(kendi)
                ELO_BILGI.update(kaynak=f"kendi hesabımız (ClubElo {t_} + bu sezonun maçları)", tarih="")
        return
    puan = {}
    for x in csv.DictReader(io.StringIO(satirlar)):
        try:
            puan[x.get("Club") or x.get("club")] = float(x.get("Elo") or x.get("elo"))
        except (TypeError, ValueError):
            continue
    ELO.update({t: puan[a] for t, a in elo_esle(set(adlar), list(puan)).items()})
    if tum_adlar:
        ELO_TUM.update({t: puan[a] for t, a in elo_esle(set(tum_adlar) - set(adlar), list(puan)).items()})
    ELO_TUM.update(ELO)


ELO_TOHUM_ADRES = ("https://raw.githubusercontent.com/xgabora/Club-Football-Match-Data-2000-2025/main/data/"
                   "EloRatings.csv")


def elo_tohumu(klasor):
    """ClubElo'nun açık veri setindeki son puanları (kulüp -> puan, tarih); haftada bir yenilenir."""
    dosya = (Path(klasor) if klasor else veri_klasoru()) / "elo_tohum.json"
    try:
        v = json.loads(dosya.read_text(encoding="utf-8"))
        if klasor or time.time() - dosya.stat().st_mtime < 7 * 86400:
            return v["puan"], v["tarih"]
    except Exception:
        v = None
    if klasor:
        return {}, ""
    try:
        with urllib.request.urlopen(urllib.request.Request(ELO_TOHUM_ADRES, headers={"User-Agent": "kupon-uygulamasi"}),
                                    timeout=60) as r:
            ham_ = r.read().decode("utf-8", errors="replace")
        son, puan = "", {}
        for x in csv.DictReader(io.StringIO(ham_)):
            if x["date"] > son:
                son, puan = x["date"], {}
            if x["date"] == son:
                puan[x["club"]] = float(x["elo"])
        dosya.write_text(json.dumps({"tarih": son, "puan": puan}, ensure_ascii=False), encoding="utf-8")
        return puan, son
    except Exception:
        return (v["puan"], v["tarih"]) if v else ({}, "")


def kendi_elo(ham, kod, klasor):
    """ClubElo'ya ulaşılamadığında: açık veri setindeki son ClubElo puanları, bu sezonun o tarihten sonraki bütün
    maçlarıyla (bizdeki ligler ve Avrupa kupaları) ClubElo yöntemiyle güncellenir (K=20, ev avantajı 65, gol farkı
    çarpanı). Başlangıç puanı olmayan kulübe puan verilmez."""
    tohum, tarih_ = elo_tohumu(klasor)
    if not tohum:
        return {}, ""
    maclar, lig_adlari = [], {}
    for lig in set(ham) | set(AVRUPA) | set(YURTICI_ADAY):
        rs = ham.get(lig)
        if rs is None:
            try:
                rs = sonuclar(lig, kod, klasor, 2)
            except Exception:
                rs = []
        rs = [r for r in rs if sayi(r.get("FTHG")) is not None and tarih(r["Date"])]
        maclar += [(tarih(r["Date"]), r) for r in rs]
        lig_adlari[lig] = {t for r in rs for t in (r["HomeTeam"], r["AwayTeam"])}
    maclar.sort(key=lambda z: z[0])
    adlar = {t for _, r in maclar for t in (r["HomeTeam"], r["AwayTeam"])}
    esle = elo_esle(adlar, list(tohum))
    # Avrupa'daki adı doğrudan eşlenemeyen kulüp, ligdeki adı üzerinden bağlanır (kupa takvimindeki eşleştirmeyle aynı)
    avr_ad = {t for lig in AVRUPA for t in lig_adlari.get(lig, ())} - set(esle)
    for lig in YURTICI_ADAY:
        if not avr_ad:
            break
        for t, karsilik in ad_esle(lig_adlari.get(lig, set()), avr_ad, True).items():
            if t in esle:
                for ta in karsilik:
                    esle.setdefault(ta, esle[t])
                avr_ad -= set(karsilik)
    # Aynı kulübün ligdeki ve Avrupa'daki yazımı farklı olabilir (ör. “Paris Saint-Germain” / “Paris”): ikisi de
    # aynı ClubElo kulübüne bağlanıp tek puan üzerinden güncellenir. Başlangıç puanı olmayan kulüp (veri setinde
    # ülkesi yok) rakip olarak 1450'den hesaba katılır ama kendisine puan verilmez: sınanmamış bir tahmin olurdu.
    kulup = {t: esle.get(t, "§" + t) for t in adlar}
    puan = {esle[t]: tohum[esle[t]] for t in esle}
    say = Counter()
    sinir = date.fromisoformat(tarih_) if tarih_ else date(2000, 1, 1)
    gorulen = set()
    for d, r in maclar:
        ev, dep = kulup[r["HomeTeam"]], kulup[r["AwayTeam"]]
        if d <= sinir or (d, ev, dep) in gorulen:
            continue
        gorulen.add((d, ev, dep))
        pe, pd = puan.get(ev, 1450.0), puan.get(dep, 1450.0)
        h, a = sayi(r["FTHG"]), sayi(r["FTAG"])
        beklenen = 1 / (1 + 10 ** (-(pe + 65 - pd) / 400))
        fark = abs(h - a)
        carpan = 1 if fark <= 1 else 1.5 if fark == 2 else (11 + fark) / 8
        oynama = 20 * carpan * ((1 if h > a else 0.5 if h == a else 0) - beklenen)
        puan[ev], puan[dep] = pe + oynama, pd - oynama
        say[ev] += 1
        say[dep] += 1
    return {t: puan[k] for t, k in kulup.items() if t in esle and k in puan}, tarih_


def elo_beklenen_puan(e_t, e_r, ic):
    """Güç puanı farkından (ev avantajı 65) bir maçtan beklenen puan: galibiyet 3, beraberlik 1; beraberlik ihtimali
    güçler denkken en yüksek (%26)."""
    we = 1 / (1 + 10 ** (-(e_t - e_r + (65 if ic else -65)) / 400))
    beraberlik = 0.26 * (1 - (2 * we - 1) ** 2)
    return 3 * we - 0.5 * beraberlik


def elo_beklenti(ev, dep, toplam):
    """Elo farkından (ev, deplasman) gol beklentisi: 2012-2026 arası 84 bin maçta gol farkı = 0.32 + 0.502 × (Elo
    farkı / 100); toplam gol yarışmanın bu sezonki ortalaması."""
    if ev not in ELO or dep not in ELO or not toplam:
        return None
    s = 0.32 + 0.502 * (ELO[ev] - ELO[dep]) / 100
    return max(0.2, (toplam + s) / 2), max(0.2, (toplam - s) / 2)


def beklenen_goller(st, detay, m):
    takim, eo, do = st
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    if ev not in takim or dep not in takim:
        return None
    if any(t["ev"][0] + t["dep"][0] < (5 if m["Div"] in AVRUPA else MIN_MAC) for t in (takim[ev], takim[dep])):
        return None

    g = detay.guc(m["Div"])
    if not g:
        return None
    eo, do, hucum, savunma = g
    l1 = max(0.15, eo * hucum.get(ev, 1) * savunma.get(dep, 1))
    l2 = max(0.15, do * hucum.get(dep, 1) * savunma.get(ev, 1))
    return detay.duzelt(st, m, l1, l2)


_SKOR_DAG = {}


def skor_dagilimi(l1, l2, pay, duz=True):
    """{(maç sonu ev, dep, ilk yarı ev, dep): olasılık}; iki yarı ayrı Poisson, maç sonu 0-0, 1-0, 0-1, 1-1 için
    düşük skor düzeltmesi (DC_RHO), sonra skor modelinin kör nokta çarpanları (SKOR_F1/F2; duz=False ise yok: eski
    kör nokta sınamaları düzeltmesiz modele göre ölçüldü)."""
    anahtar_ = (round(l1, 4), round(l2, 4), round(pay, 4), duz)
    if anahtar_ in _SKOR_DAG:
        return dict(_SKOR_DAG[anahtar_])

    def pois(l):
        v = [math.exp(-l) * l ** k / math.factorial(k) for k in range(7)]
        return [x / sum(v) for x in v]

    a, b, c, d = pois(l1 * pay), pois(l2 * pay), pois(l1 * (1 - pay)), pois(l2 * (1 - pay))
    r = {}
    for i in range(7):
        for j in range(7):
            for k in range(7):
                for n in range(7):
                    anahtar = (i + k, j + n, i, j)
                    r[anahtar] = r.get(anahtar, 0) + a[i] * b[j] * c[k] * d[n]
    if DC_RHO:
        for anahtar in r:
            if anahtar[0] < 2 and anahtar[1] < 2:
                r[anahtar] *= dc_carpani(anahtar[0], anahtar[1], l1, l2)
        top = sum(r.values())
        r = {a_: v / top for a_, v in r.items()}
    if duz:
        r = {a_: v * skor_carpani(*a_) for a_, v in r.items()}
        top = sum(r.values())
        r = {a_: v / top for a_, v in r.items()}
    if len(_SKOR_DAG) < 20000:
        _SKOR_DAG[anahtar_] = r
    return dict(r)


def gerceklesme(detay, m, kosul):
    yazi = []
    for ad, yer, metin in ((m["HomeTeam"], "ev", "iç sahada"), (m["AwayTeam"], "dep", "deplasmanda")):
        v = [kosul(*x) for x in detay.skorlar.get((m["Div"], ad, yer), [])]
        v = [x for x in v if x is not None]
        if v:
            yazi.append(f"{ad} {metin} oynadığı {len(v)} maçın {sum(v)} tanesinde")
    return "Bu sezon " + ", ".join(yazi) + " bu sonuç çıktı." if yazi else ""


ISTATISTIKLER = (("Korner", "HC", "AC", (5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5, 12.5, 13.5)),
                 ("Sarı kart", "HY", "AY", (2.5, 3.5, 4.5, 5.5)),
                 ("İsabetli şut", "HST", "AST", (6.5, 7.5, 8.5, 9.5, 10.5)),
                 ("Ev sahibi korner", "HC", None, (2.5, 3.5, 4.5, 5.5, 6.5)),
                 ("Deplasman korner", "AC", None, (2.5, 3.5, 4.5, 5.5, 6.5)),
                 ("Ev sahibi sarı kart", "HY", None, (0.5, 1.5, 2.5, 3.5)),
                 ("Deplasman sarı kart", "AY", None, (0.5, 1.5, 2.5, 3.5)),
                 ("Ev sahibi isabetli şut", "HST", None, (2.5, 3.5, 4.5, 5.5)),
                 ("Deplasman isabetli şut", "AST", None, (2.5, 3.5, 4.5, 5.5)))


def toplamlar(maclar, ev_sutun, dep_sutun, secim=lambda m: True):
    r = []
    for m in maclar:
        a, b = sayi(m.get(ev_sutun)), sayi(m.get(dep_sutun)) if dep_sutun else 0
        if a is not None and b is not None and secim(m):
            r.append(a + b)
    return r


# Rakip gücüne göre beklenen korner / sarı kart / isabetli şut. "Ön" değer, az maçta lig
# ortalamasına ne kadar yaklaşılacağıdır (istatistiği olan 19 ligde sınanarak seçildi).
STAT_ON = {"C": 12, "Y": 25, "T": 10, "S": 10, "F": 15}
STAT_BIRIM = {"C": "korner", "Y": "sarı kart", "T": "isabetli şut", "S": "şut", "F": "faul"}
# Sınamayı geçen ek değişkenler: (sabit, {değişken: katsayı}). 19 ligde, hep önceki maçlarla
# öğrenilip sonraki maçlarda kontrol edildi. Dinlenme günü, maç saati, hafta sonu, son 5 maç formu
# ve kırmızı kart eğilimi tahmini iyileştirmediği için yok.
STAT_EK = {"C": (-0.0047, {"favori": 0.173}),
           "Y": (0.0445, {"favori": -0.0755, "faul": 0.362}),
           "T": (0.0036, {"sut": 0.358, "favori": 0.0194}),
           "S": (0.0, {}), "F": (0.0, {})}  # takım şut ve faul pazarları için (ek değişken sınanmadı)
STAT_EK_AD = {"favori": "favorilik durumu", "faul": "faul eşleşmesi", "sut": "şut sayıları"}


def ek_degiskenler(maclar, ev, dep):
    """(ev sahibi için, deplasman için) {değişken: değer}; 0 lig ortalaması demek."""
    def oran(takim, ev_s, dep_s, rakip=False):
        lig, v = [], []
        for m in maclar:
            h, a = sayi(m.get(ev_s)), sayi(m.get(dep_s))
            if h is None or a is None:
                continue
            lig += [h, a]
            if m["HomeTeam"] == takim:
                v.append(a if rakip else h)
            if m["AwayTeam"] == takim:
                v.append(h if rakip else a)
        ort = sum(lig) / len(lig) if lig else 0
        return (sum(v) + 10 * ort) / ((len(v) + 10) * ort) if ort else 1.0

    goller = [(sayi(m.get("FTHG")), sayi(m.get("FTAG"))) for m in maclar]
    goller = [(h, a) for h, a in goller if h is not None and a is not None]
    gh, ga = (sum(x[k] for x in goller) / len(goller) for k in (0, 1))
    hucum = lambda t: oran(t, "FTHG", "FTAG")
    savunma = lambda t: oran(t, "FTHG", "FTAG", True)
    lam = [gh * hucum(ev) * savunma(dep), ga * hucum(dep) * savunma(ev)]
    sonuc = []
    for i, (t, r) in enumerate(((ev, dep), (dep, ev))):
        sonuc.append({"favori": math.log(lam[i] / lam[1 - i]) if lam[0] and lam[1] else 0.0,
                      "faul": math.log(oran(t, "HF", "AF") * oran(r, "HF", "AF", True) or 1),
                      "sut": math.log(oran(t, "HS", "AS") * oran(r, "HS", "AS", True) or 1)})
    return sonuc


def stat_modeli(maclar, ev, dep, tur):
    """tur: "C" korner (HC/AC), "Y" sarı kart (HY/AY), "T" isabetli şut (HST/AST)."""
    hs, as_ = {"C": ("HC", "AC"), "Y": ("HY", "AY"), "T": ("HST", "AST"), "S": ("HS", "AS"), "F": ("HF", "AF")}[tur]
    v = [(m["HomeTeam"], m["AwayTeam"], sayi(m.get(hs)), sayi(m.get(as_))) for m in maclar]
    v = [x for x in v if x[2] is not None and x[3] is not None]
    if len(v) < 40:
        return None
    mh, ma = (sum(x[k] for x in v) / len(v) for k in (2, 3))
    if not mh or not ma:
        return None
    on, orta = STAT_ON[tur], (mh + ma) / 2

    def guc(takim):
        """(ürettiği, rakibe verdirdiği): 1.0 lig ortalaması."""
        u = [(x[2], mh, x[3], ma) for x in v if x[0] == takim] + [(x[3], ma, x[2], mh) for x in v if x[1] == takim]
        oran = lambda k: (sum(z[k] for z in u) + on * orta) / (sum(z[k + 1] for z in u) + on * orta)
        ort = lambda k: sum(z[k] for z in u) / len(u) if u else 0
        return oran(0), oran(2), ort(0), ort(2)

    def yayilim(x):
        m = sum(x) / len(x)
        return max(1.0, sum((z - m) ** 2 for z in x) / (len(x) - 1) / m)

    e, d = guc(ev), guc(dep)
    sabit, katsayi = STAT_EK[tur]
    ek = ek_degiskenler(maclar, ev, dep)
    carpan = [math.exp(sabit + sum(c * x[k] for k, c in katsayi.items())) for x in ek]
    etki = [{k: math.exp(c * x[k]) - 1 for k, c in katsayi.items()} for x in ek]
    return {"ev": mh * e[0] * d[1] * carpan[0], "dep": ma * d[0] * e[1] * carpan[1], "e": e, "d": d, "etki": etki, "orta": orta,
            "phi_tek": yayilim([x[2] for x in v] + [x[3] for x in v]),
            "phi_top": yayilim([x[2] + x[3] for x in v])}


def sayim_ustu(c, mu, phi):
    """Ortalaması mu, varyansı phi*mu olan sayımın c çizgisini aşma ihtimali."""
    r = mu / (phi - 1) if phi > 1.02 else None
    p = math.exp(-mu) if r is None else (1 / phi) ** r
    toplam = p
    for i in range(1, int(c) + 1):
        p *= mu / i if r is None else (i - 1 + r) / i * (1 - 1 / phi)
        toplam += p
    return max(0.0, 1 - toplam)


STAT_MU = {}  # (ev, dep, ev sütunu, dep sütunu) -> (beklenen sayı, yayılım): istatistik_tahmini'nin son hesabı


def istatistik_tahmini(maclar, ev, dep, a, b, cizgiler, carpan=1.0):
    """(yazı, ihtimal, gerekçe) ya da veri yetersizse None."""
    lig = toplamlar(maclar, a, b)
    e = toplamlar(maclar, a, b, lambda m: m["HomeTeam"] == ev)
    d = toplamlar(maclar, a, b, lambda m: m["AwayTeam"] == dep)
    yer = ("iç sahada", "deplasmanda")
    if (len(e) < 4 or len(d) < 4) and any(m.get("_kk") for m in maclar[-400:]):
        # İddaa'nın son 6 maç verisiyle kurulan liglerde iç saha/deplasman ayrımı için maç az: bütün maçlarına bakılır
        e = toplamlar(maclar, a, b, lambda m: ev in (m["HomeTeam"], m["AwayTeam"]))
        d = toplamlar(maclar, a, b, lambda m: dep in (m["HomeTeam"], m["AwayTeam"]))
        yer = ("son maçlarında", "son maçlarında")
        if len(e) < 5 or len(d) < 5:
            return None
    elif len(e) < 4 or len(d) < 4:
        return None
    tur = "T" if a.endswith("ST") else a[-1]
    model = stat_modeli(maclar, ev, dep, tur)
    if not model:
        return None
    if b:
        mu, phi = model["ev"] + model["dep"], model["phi_top"]
    else:
        mu, phi = model["ev" if a.startswith("H") else "dep"], model["phi_tek"]
    if tur != "Y":
        carpan = 1.0  # hakem yalnızca kartı etkiler
    mu *= carpan
    # eşik payı ve kısa gerekçe için: beklenen sayı, yayılım ve bileşenler (takımların ortalaması, hakem)
    STAT_MU[(ev, dep, a, b)] = (mu, phi, {"ev": model["e"][2], "dep": model["d"][2], "ev_r": model["e"][3],
                                          "dep_r": model["d"][3], "orta": model.get("orta"), "hakem": carpan})
    birim = STAT_BIRIM[tur]
    fiil = {"C": ("kullandı", "verdirdi"), "Y": ("gördü", "gösterildi"), "T": ("attı", "izin verdi")}[tur]
    anlat = lambda ad, g: (f"{ad} maç başına {g[2]:.1f} {birim} {fiil[0]}, rakiplerine "
                           + (f"{g[3]:.1f} kart " if tur == "Y" else f"{g[3]:.1f} {birim} ") + f"{fiil[1]}")
    adaylar_ = []
    for c in cizgiler:
        for ust in (True, False):
            say = lambda v: sum((x > c) == ust for x in v)
            p = sayim_ustu(c, mu, phi)
            p = p if ust else 1 - p
            neden = (f"{anlat(ev, model['e'])}. {anlat(dep, model['d'])}. İki takımın gücü birlikte "
                     f"hesaplanınca bu maçta beklenen {birim}: {mu:.1f}. Geçmişte {ev} {yer[0]} {len(e)} maçın "
                     f"{say(e)} tanesinde, {dep} {yer[1]} {len(d)} maçın {say(d)} tanesinde oldu "
                     f"(lig geneli %{100 * say(lig) / len(lig):.0f}).")
            for ad_, etki in zip((ev, dep), model["etki"]):
                if a.startswith("H" if ad_ == dep else "A") and not b:
                    continue  # tek takım bahsinde yalnızca o takımın etkisi
                v = [f"{STAT_EK_AD[k]} %{100 * x:+.0f}" for k, x in etki.items() if abs(x) >= 0.02]
                if v:
                    neden += f" {ad_} için ek etkiler: " + ", ".join(v) + "."
            if carpan != 1.0:
                neden += f" Hakemin kart eğilimi beklentiyi %{(carpan - 1) * 100:+.0f} değiştirdi."
            adaylar_.append((f"{c} {'Üst' if ust else 'Alt'}", p, neden))
    # çok bariz olmayan ama güçlü seçim: %68'e en yakın
    return min(adaylar_, key=lambda x: abs(x[1] - 0.68))


def gecmis_sayisi(detay, m, kosul):
    v = [kosul(*x) for ad, yer in ((m["HomeTeam"], "ev"), (m["AwayTeam"], "dep"))
         for x in detay.skorlar.get((m["Div"], ad, yer), [])]
    v = [x for x in v if x is not None]
    return sum(v), len(v)


IKI_YARI = "Her iki yarıda karşılıklı gol Var"
KIRMIZI = "Kırmızı kart olur"


def ozel_surpriz(havuz, stats, detay, ham):
    """Verinin lig ortalamasının üstünde gösterdiği zor bahislerden 2-3 maçlık kupon."""
    iki = lambda h, a, x, y: None if x is None or y is None else x > 0 and y > 0 and h > x and a > y
    adaylar_ = []
    for m, secenekler in havuz:
        lig, ev, dep = m["Div"], m["HomeTeam"], m["AwayTeam"]
        maclar = ham.get(lig, [])
        beklenti = beklenen_goller(stats[lig], detay, m)
        dagilim = skor_dagilimi(*beklenti, yari_payi(detay, m))
        secim = []  # (lig ortalamasına göre fark, seçenek)

        def ekle(ad, p, taban, neden, oran=None):
            if taban > 0 and p / taban >= 1.15:
                o = oran or round(0.90 / p, 2)
                aday = (ad, o, p, "özel", neden, 3, p, oran is None)
                kaynak_ = next((x for x in secenekler if x[0] == ad), aday)  # gerçek oranlı seçenek varsa o
                if not gerekcesiz_bahis(detay, m, kaynak_):  # senaryoya ters ya da kanıtsız sürpriz alınmaz
                    secim.append((p / taban, aday))

        v = [iki(*x) for ad, yer in ((ev, "ev"), (dep, "dep")) for x in detay.skorlar.get((lig, ad, yer), [])]
        v = [x for x in v if x is not None]
        lv = [iki(*x) for (l, _, yer), liste in detay.skorlar.items() if l == lig and yer == "ev" for x in liste]
        lv = [x for x in lv if x is not None]
        if len(v) >= 8 and sum(v) >= 2 and lv:  # tek seferlik olay veri sayılmaz
            taban = sum(lv) / len(lv)
            model = sum(q for skor, q in dagilim.items() if iki(*skor))
            p = 0.5 * model + 0.5 * (sum(v) + 10 * taban) / (len(v) + 10)
            ekle(IKI_YARI, p, taban, f"İki takımın {len(v)} maçının {sum(v)} tanesinde oldu; lig ortalaması "
                 f"%{taban * 100:.0f}. Gol beklentisi {beklenti[0]:.1f} - {beklenti[1]:.1f}. Oran tahminidir.")

        def kirmizi(secim_=lambda x: True):
            return [t > 0 for t in toplamlar(maclar, "HR", "AR", secim_)]

        lv = kirmizi()
        e_, d_ = kirmizi(lambda x: x["HomeTeam"] == ev), kirmizi(lambda x: x["AwayTeam"] == dep)
        if len(e_) >= 4 and len(d_) >= 4 and lv:
            taban = sum(lv) / len(lv)
            p = (sum(e_) + sum(d_) + 12 * taban) / (len(e_) + len(d_) + 12)
            ekle(KIRMIZI, p, taban, f"{ev} iç sahada {len(e_)} maçın {sum(e_)} tanesinde, {dep} deplasmanda "
                 f"{len(d_)} maçın {sum(d_)} tanesinde kırmızı kart çıktı; lig ortalaması %{taban * 100:.0f}. "
                 "Oran tahminidir.")

        ust = next((x for x in secenekler if x[0] == "3.5 Üst"), None)
        lv = [t > 3.5 for t in toplamlar(maclar, "FTHG", "FTAG")]
        if ust and lv:
            ekle("3.5 Üst", ust[2], sum(lv) / len(lv), ust[4], ust[1])
        if secim:
            fark, sec = max(secim, key=lambda x: x[0])
            adaylar_.append((fark, m, sec))
    en = sorted(adaylar_, key=lambda x: -x[0])[:3]
    if len(en) < 2:
        return None
    sec = [(m, x) for _, m, x in en]
    return sum(math.log(x[2]) for _, x in sec), math.prod(x[1] for _, x in sec), sec


def veri_klasoru():
    k = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / AD
    k.mkdir(parents=True, exist_ok=True)
    return k


def bahis_sonucu(ad, r):
    """True tuttu, False yattı, None veri henüz yok."""
    sayilar = {k: sayi(r.get(k)) for k in ("FTHG", "FTAG", "HTHG", "HTAG")}
    h, a, x, y = (sayilar[k] for k in ("FTHG", "FTAG", "HTHG", "HTAG"))
    if h is None or a is None:
        return None
    if re.fullmatch(r"(Ev sahibi|Deplasman|Maçta toplam) (şut|isabetli şut|faul) \d+\+", ad):
        return takim_istatistik_sonucu(ad, r)
    for isim, ev_s, dep_s, _ in ISTATISTIKLER:
        if re.fullmatch(re.escape(isim) + r" \d+\.5 (Alt|Üst)", ad):
            cizgi, yon = ad[len(isim) + 1:].split()
            u, v = sayi(r.get(ev_s)), sayi(r.get(dep_s)) if dep_s else 0
            return None if u is None or v is None else (u + v > float(cizgi)) == (yon == "Üst")
    if ad == KIRMIZI:
        u, v = sayi(r.get("HR")), sayi(r.get("AR"))
        return None if u is None or v is None else u + v > 0
    x_ = re.fullmatch(r"Toplam kart (\d+\.5) (Alt|Üst)", ad)
    if x_:  # İddaa kuralı: sarı 1, kırmızı 2 kart sayılır
        k_ = [sayi(r.get(c)) for c in ("HY", "AY", "HR", "AR")]
        if None in k_:
            return None
        say = k_[0] + k_[1] + 2 * (k_[2] + k_[3])
        u_ = _kart_ust(say, k_[2] + k_[3], float(x_[1]), 1.0)
        if 0 < u_ and say <= float(x_[1]):
            return False  # kırmızı ikinci sarıdan mı belli değil: hangi taraf olursa olsun kaybetmiş sayılır (temkin)
        return (say > float(x_[1])) == (x_[2] == "Üst")
    if ad == IKI_YARI:
        return None if x is None or y is None else x > 0 and y > 0 and h > x and a > y
    kr_ = korner_sonucu(ad, r)
    if kr_ is not None or "korner" in ad.lower():
        return kr_
    for isim, kosul in TUREV + [(i, k) for _, _, liste in BAHISLER for i, _, k in liste]:
        if isim == ad:
            return kosul(h, a, x, y)
    return None


def korner_sonucu(ad, r):
    """Ek korner pazarlarının sonucu (veri yoksa None)."""
    c = [sayi(r.get(k)) for k in ("HC", "AC", "HC1", "AC1")]
    x = re.fullmatch(r"İlk yarı korner (\d+\.5) (Alt|Üst)", ad)
    if x:
        return None if None in c[2:] else (c[2] + c[3] > float(x[1])) == (x[2] == "Üst")
    if None in c[:2]:
        return None
    x = re.fullmatch(r"(İlk yarı k|K)im daha çok korner kullanır (1|X|2)", ad)
    if x:
        u, v = (c[2], c[3]) if x[1] == "İlk yarı k" else (c[0], c[1])
        if u is None or v is None:
            return None
        return {"1": u > v, "X": u == v, "2": u < v}[x[2]]
    x = re.fullmatch(r"Korner handikap \(([+-][\d.]+)\) (1|2)", ad)
    if x:
        h = float(x[1])
        return (c[0] + h > c[1]) if x[2] == "1" else (c[0] + h < c[1])
    x = re.fullmatch(r"Toplam korner (\d+)(?:-(\d+)|\+)", ad)
    if x:
        return int(x[1]) <= c[0] + c[1] <= (int(x[2]) if x[2] else 99)
    return None


def _ft_karsiligi(ad):
    """Yarı bahsinin maç sonu karşılığı: “İlk yarı sonucu 1” -> “Maç sonucu 1”, “İlk yarı 1.5 Üst” -> “1.5 Üst”."""
    for on in ("İlk yarı ", "İkinci yarı "):
        if ad.startswith(on):
            govde = ad[len(on):]
            return "Maç sonucu " + govde[len("sonucu "):] if govde.startswith("sonucu ") else govde
    return None


def tutmama_nedeni(ad, r, pay=1.0):
    """Yatan bahsin nedeni, maçın kendi istatistikleriyle (uzman yorumlarındaki hataların incelenmesinden):
    şanssızlık (oyun bahsi destekledi, sonuç gelmedi), yanlış okuma (oyun da bahsin tersine aktı), denk maç,
    ek şart (asıl senaryo doğru çıktı; zamanlama, fark ya da birleşik bahsin öbür parçası tutmadı), kıl payı,
    kırmızı kart.
    Dönüş: [tür, açıklama] ya da None."""
    g = lambda k: sayi(r.get(k))
    h, a, x, y = g("FTHG"), g("FTAG"), g("HTHG"), g("HTAG")
    if h is None or a is None:
        return None
    skor, ev, dep = f"{h:.0f}-{a:.0f}", r.get("HomeTeam", "ev sahibi"), r.get("AwayTeam", "deplasman")
    hst, ast, hs, as_ = g("HST"), g("AST"), g("HS"), g("AS")
    hr, ar = g("HR") or 0, g("AR") or 0
    if " ve " in ad:
        for parca in bilesenler(ad):
            if bahis_sonucu(parca, r) is False:
                alt = tutmama_nedeni(parca, r) or ["veri yok", f"Skor {skor}."]
                tur = "ek şart" if any(bahis_sonucu(q, r) for q in bilesenler(ad) if q != parca) and \
                    alt[0] in ("şanssızlık", "denk maç") else alt[0]
                return [tur, f"“{parca}” kısmı tutmadı. {alt[1]}"]
        return ["belirsiz", f"Skor {skor}."]
    for isim, ev_s, dep_s, _ in ISTATISTIKLER:
        if re.fullmatch(re.escape(isim) + r" \d+\.5 (Alt|Üst)", ad):
            cizgi, _yon = ad[len(isim) + 1:].split()
            u, v = g(ev_s), (g(dep_s) if dep_s else 0)
            if u is None or v is None:
                return ["veri yok", f"Skor {skor}; maçın {isim.lower()} verisi yok."]
            if abs(u + v - float(cizgi)) <= 1:
                return ["kıl payı", f"{isim} {u + v:.0f} oldu, çizgi {cizgi}: kıl payı kaçtı."]
            return ["yanlış okuma", f"{isim} {u + v:.0f} oldu, çizgi {cizgi}: beklentiden uzak kaldı."]
    if ad.endswith((" Tek", " Çift")):
        return ["şanssızlık", f"Tek/çift bahsi büyük ölçüde şansa bağlıdır; skor {skor}"
                + (f", ilk yarı {x:.0f}-{y:.0f}." if x is not None else ".")]
    ft = _ft_karsiligi(ad)
    if ft and bahis_sonucu(ft, r):
        return ["ek şart", f"Maç {skor} bitti ve “{ft}” tuttu ama ilk yarı {x:.0f}-{y:.0f} bitmişti: beklenen şey "
                f"{'ikinci' if ad.startswith('İlk') else 'ilk'} yarıda oldu." if x is not None else
                f"Maç {skor} bitti ve “{ft}” tuttu ama bahis yarıya bağlıydı."]
    if ft:  # maçın tamamında da olmadı: yarı bahsi, maçın şut sayılarıyla (golün ~%45'i ilk yarıda) değerlendirilir
        alt = tutmama_nedeni(ft, r, 0.45 if ad.startswith("İlk") else 0.55)
        if alt and alt[0] != "ek şart":
            return [alt[0], f"Yarı bahsi; maçın tamamına bakınca: {alt[1]}"]
    t = bahis_tarafi(ad)
    if t is not None and not ad.startswith(("Ev sahibi", "Deplasman")) or ad.startswith(("Ev sahibi kazanır",
                                                                                         "Deplasman kazanır")):
        takim = ev if t == 0 else dep
        if (h > a if t == 0 else a > h) and not ad.startswith("İlk yarı"):
            return ["ek şart", f"{takim} kazandı ({skor}) ama bahsin istediği fark çıkmadı."]
        if (t == 0 and hr) or (t == 1 and ar):
            return ["kırmızı kart", f"{takim} kırmızı kart gördü ve 10 kişi kaldı; skor {skor}."]
        if hst is None or ast is None:
            return ["veri yok", f"Skor {skor}; maçın şut verisi yok."]
        st, so, sh, oh = (hst, ast, hs, as_) if t == 0 else (ast, hst, as_, hs)
        if st - so >= 2 or (sh is not None and oh is not None and sh - oh >= 6 and st - so >= 1):
            return ["şanssızlık", f"{takim} oyunda üstündü (isabetli şut {st:.0f}-{so:.0f}) ama skor {skor} oldu."]
        if so - st >= 2:
            return ["yanlış okuma", f"Rakip daha etkiliydi (isabetli şut {so:.0f}-{st:.0f}); {takim} beklenen "
                    "üstünlüğü kuramadı."]
        return ["denk maç", f"Maç denk geçti (isabetli şut {hst:.0f}-{ast:.0f}); küçük farklar sonucu belirledi."]
    if hst is None or ast is None:
        return ["veri yok", f"Skor {skor}; maçın şut verisi yok."]
    takim_gol = re.fullmatch(r"(Ev sahibi|Deplasman) (\d+\.5) (Alt|Üst)", ad)
    toplam = re.fullmatch(r"(\d+\.5) (Alt|Üst)", ad)
    if toplam or takim_gol:
        cizgi, yon = (float(toplam[1]), toplam[2]) if toplam else (float(takim_gol[2]), takim_gol[3])
        sut = hst + ast if toplam else (hst if takim_gol[1] == "Ev sahibi" else ast)
        gol = h + a if toplam else (h if takim_gol[1] == "Ev sahibi" else a)
        kim = "iki takım toplam" if toplam else ev if takim_gol[1] == "Ev sahibi" else dep
        bek = 0.3 * sut * pay  # isabetli şut başına ortalama ~0.3 gol; yarı bahsinde o yarıya düşen pay
        if yon == "Üst":
            return (["şanssızlık", f"Pozisyon vardı ({kim} {sut:.0f} isabetli şut) ama {gol:.0f} gol çıktı."]
                    if bek >= cizgi else ["yanlış okuma", f"Maç kapalı geçti: {kim} {sut:.0f} isabetli şut."
                                          if toplam else f"{kim} etkisiz kaldı: yalnızca {sut:.0f} isabetli şut."])
        return (["şanssızlık", f"Az pozisyona rağmen ({kim} {sut:.0f} isabetli şut) {gol:.0f} gol çıktı."]
                if bek <= cizgi else ["yanlış okuma", f"Maç açık geçti: {kim} {sut:.0f} isabetli şut." if toplam
                                      else f"{kim} beklenenden etkili oynadı: {sut:.0f} isabetli şut."])
    if ad == "Karşılıklı gol Var":
        atamayan = [(ev, hst, hr) if h == 0 else None, (dep, ast, ar) if a == 0 else None]
        atamayan = [z for z in atamayan if z]
        if any(k_ for _, _, k_ in atamayan):
            return ["kırmızı kart", f"{atamayan[0][0]} kırmızı kart gördü ve gol atamadı; skor {skor}."]
        if all(sut >= 4 for _, sut, _ in atamayan):
            return ["şanssızlık", " ".join(f"{t_} {sut:.0f} isabetli şuta rağmen gol atamadı." for t_, sut, _ in atamayan)]
        return ["yanlış okuma", " ".join(f"{t_} yalnızca {sut:.0f} isabetli şut çekebildi." for t_, sut, _ in atamayan)]
    if ad == "Karşılıklı gol Yok":
        t_, sut = min(((ev, hst), (dep, ast)), key=lambda z: z[1])
        return (["şanssızlık", f"{t_} yalnızca {sut:.0f} isabetli şutla gol buldu; skor {skor}."] if sut <= 2 else
                ["yanlış okuma", f"İki takım da pozisyon buldu (isabetli şut {hst:.0f}-{ast:.0f}); skor {skor}."])
    if ad == "Maç sonucu X":
        return (["şanssızlık", f"Maç denk geçti (isabetli şut {hst:.0f}-{ast:.0f}) ama bir taraf kazandı; skor {skor}."]
                if abs(hst - ast) <= 2 else
                ["yanlış okuma", f"Bir taraf açık üstündü (isabetli şut {hst:.0f}-{ast:.0f}); beraberlik beklentisi "
                                 f"tutmadı, skor {skor}."])
    if ad == "Çifte şans 12":
        return (["şanssızlık", f"Bir taraf üstündü (isabetli şut {hst:.0f}-{ast:.0f}) ama maç {skor} berabere bitti."]
                if abs(hst - ast) >= 2 else
                ["yanlış okuma", f"Maç denk geçti (isabetli şut {hst:.0f}-{ast:.0f}); beraberlik sürpriz değildi."])
    return ["belirsiz", f"Skor {skor}, isabetli şut {hst:.0f}-{ast:.0f}."]


def bahis_ailesi(ad):
    """Öğrenme için bahis türü."""
    if " ve " in ad:
        return "birleşik"
    if ad.startswith(("İlk yarı", "İkinci yarı", "Toplam gol:")) or "yarıda" in ad:
        return "yarı"
    for anahtar, aile in (("Korner", "korner"), ("korner", "korner"), ("kart", "kart"), ("Kırmızı", "kart"),
                          ("şut", "şut"), ("Handikap", "handikap"), ("Karşılıklı gol", "karşılıklı gol")):
        if anahtar in ad:
            return aile
    if ad.startswith(("Maç sonucu", "Çifte şans")) or "kazanır" in ad:
        return "maç sonucu"
    if re.fullmatch(r"(Ev sahibi|Deplasman) \d+\.5 (Alt|Üst)", ad):
        return "takım golü"
    if re.search(r"\d+\.5 (Alt|Üst)$", ad) or ad.startswith("Toplam gol"):
        return "toplam gol"
    return "diğer"


OGRENILEN = {}  # bahis ailesi -> (öncelik cezası, açıklama): kendi yatan bahislerimizden öğrenilen


def kapanis_guncelle(havuz, klasor, simdi):
    """Kapanış oranı karnesi için: sonuçlanmamış ve başlamamış her takipteki bahsin şu anki oranını yazar. Maç
    başladıktan sonra son yazılan oran “kapanış oranı” sayılır (uygulama 2 saatte bir çalıştığı için maça en fazla
    ~2 saat kala). Aldığımız oran kapanıştan yüksekse piyasa bizim yönümüze gitmiş demektir: profesyonellerin bahis
    kalitesini ölçtüğü yol budur, sonuç şansından bağımsızdır."""
    dosya = veri_klasoru() / "gecmis.json" if not klasor else Path("gecmis.json")
    try:
        gecmis = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        return
    simdiki = {}
    for m, sec in havuz:
        for x in sec:
            if not x[7]:
                simdiki[(m["HomeTeam"], m["AwayTeam"], m["Date"], x[0])] = (x[1], x[9] if len(x) > 9 else None)
    degisti = 0
    for k in gecmis.values():
        for b in k["maclar"]:
            if b.get("sonuc") is not None or b.get("tahmini"):
                continue
            try:
                bas = datetime.strptime(f"{b['tarih']} {b.get('saat') or '23:59'}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
            except ValueError:
                continue
            x = simdiki.get((b["ev"], b["dep"], b["tarih"], b["ad"]))
            if x and simdi < bas:
                b["son_oran"], b["son_piyasa"] = x[0], (round(x[1], 4) if x[1] else None)
                b["son_zaman"] = simdi.strftime("%Y-%m-%d %H:%M")
                degisti += 1
    if degisti:
        try:
            gecici = dosya.with_suffix(".tmp")
            gecici.write_text(json.dumps(gecmis, ensure_ascii=False), encoding="utf-8")
            gecici.replace(dosya)
        except Exception as h:
            UYARILAR.append(f"Kapanış oranları kaydedilemedi: {h}")


def clv(b):
    """Aldığımız oranın kapanışa göre avantajı (+0.05 = kapanıştan %5 iyi oran almışız) ya da None."""
    if b.get("tahmini") or not b.get("son_oran") or not b.get("oran"):
        return None
    return b["oran"] / b["son_oran"] - 1


_IDDAA_SONUC = {}
DERS_KURAL = set()   # derslerden çıkan kurallar: "rotasyon", "motivasyon", "sakatlık" (kupon_listesi uygular)
DERS_SAYAC = Counter()
LIG_KOTU = {}  # lig -> ders: bahislerimiz bu ligde beklenenden anlamlı az tutuyor (kupon_listesi bu ligi almaz)
TANI_DERS = Counter()


def iddaa_mac_ozeti(gun, ev, dep):
    """Biten maçın İddaa verisi: (ev sahibinin maç boyu baskı payı ya da None, ev kırmızı, dep kırmızı)."""
    ymd = f"{gun:%Y%m%d}"
    if ymd not in _IDDAA_SONUC:
        try:
            istek = urllib.request.Request(f"https://statisticsv2.iddaa.com/live-results?sportId=1&date={ymd}",
                                           headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
            with urllib.request.urlopen(istek, timeout=20) as r_:
                _IDDAA_SONUC[ymd] = json.loads(r_.read()).get("data") or {}
        except Exception:
            _IDDAA_SONUC[ymd] = {}
    d = _IDDAA_SONUC[ymd]
    olay = d.get("events") or []
    olay = olay if isinstance(olay, list) else list(olay.values())
    en, puan = None, 0.0
    for x in olay:
        if not isinstance(x, dict):
            continue
        p_ = (_benzerlik(x.get("homeTeam", ""), ev) + _benzerlik(x.get("awayTeam", ""), dep)) / 2
        if p_ >= 0.8 and p_ > puan:
            en, puan = x, p_
    if not en:
        return None
    sc = (d.get("sc") or {}).get(str(en.get("eventId"))) or {}
    kh, ka = (sc.get("ht") or {}).get("rc") or 0, (sc.get("at") or {}).get("rc") or 0
    pay = None
    try:
        istek = urllib.request.Request(f"https://statisticsv2.iddaa.com/statistics/soccer/momentum/{en.get('mapId')}",
                                       headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
        with urllib.request.urlopen(istek, timeout=20) as r_:
            mo = (json.loads(r_.read()).get("data") or {}).get("mo") or []
        h_, a_ = sum(y.get("h") or 0 for y in mo if isinstance(y, dict)), sum(y.get("a") or 0 for y in mo if isinstance(y, dict))
        if len(mo) >= 60 and h_ + a_ > 0:
            pay = h_ / (h_ + a_)
    except Exception:
        pass
    if pay is None:
        # İddaa maç bitince baskı verisini vermeyebiliyor: canlı nöbetin maç defterine maç sırasında yazdığı baskı
        try:
            dft = json.loads((Path.home() / "KuponCanli" / "defter.json").read_text(encoding="utf-8"))
        except Exception:
            dft = {}
        for v in dft.values():
            if v.get("gun") in (f"{gun:%Y-%m-%d}", f"{gun + timedelta(days=1):%Y-%m-%d}") and v.get("baski") \
                    and (_benzerlik(v.get("ev", ""), ev) + _benzerlik(v.get("dep", ""), dep)) / 2 >= 0.8:
                b_ = [x for x in v["baski"] if x is not None]
                if len(b_) >= 4:
                    pay = sum(b_) / len(b_)
                    kh = kh or sum(1 for o in v.get("o") or [] if o[1] == "r" and o[2] == 0)
                    ka = ka or sum(1 for o in v.get("o") or [] if o[1] == "r" and o[2] == 1)
                break
    return pay, kh, ka


def ders_cikar(gecmis, simdi):
    """Kullanıcı isteği (20.12): "tutmazsa not alsın, neleri kaçırdığını kendisi okusun ve ders alsın". Son 3 günün
    yatan bahisleri için: (1) maçın şut verisi yoksa İddaa'nın maç boyu baskı verisiyle nedeni bulunur (şanssızlık
    mı, yanlış okuma mı); (2) yapay zeka maç sonu haberlerini okuyup nedenini ve dersini tek cümle yazar (günde en
    çok 6 maç). Son 30 günde aynı kaçınılabilir neden (rotasyon, motivasyon, sakatlık) 4+ kez çıktıysa kural olur."""
    yatan = [b for k in gecmis.values() for b in k["maclar"] if b.get("sonuc") is False
             and 0 <= (simdi.date() - tarih(b["tarih"])).days <= 3]
    gorulen, iddaa_ = set(), 0
    for b in yatan:
        a_ = (b["tarih"], b["ev"], b["dep"], b["ad"])
        if a_ in gorulen:
            continue
        gorulen.add(a_)
        nd = b.get("neden") or ["veri yok", ""]
        if nd[0] in ("veri yok", "belirsiz") and not b.get("iddaa_bakildi") and iddaa_ < 12:
            b["iddaa_bakildi"] = True
            iddaa_ += 1
            oz = iddaa_mac_ozeti(tarih(b["tarih"]), b["ev"], b["dep"])
            t_ = bahis_tarafi(b["ad"]) if kategori(b["ad"]) == 0 else (
                0 if b["ad"].startswith("Ev sahibi") else 1 if b["ad"].startswith("Deplasman") else None)
            TANI_DERS["bakılan"] += 1
            TANI_DERS["maç bulundu"] += bool(oz)
            TANI_DERS["baskı verisi var"] += bool(oz and oz[0] is not None)
            TANI_DERS["taraf bahsi"] += t_ is not None
            if oz and t_ is not None:
                pay, kh, ka = oz
                takim = (b["ev"], b["dep"])[t_]
                if (kh if t_ == 0 else ka):
                    b["neden"] = ["kırmızı kart", f"{takim} kırmızı kart gördü; skor {b.get('skor', '?')}."]
                elif pay is not None:
                    kendi = pay if t_ == 0 else 1 - pay
                    b["neden"] = (["şanssızlık", f"İddaa'nın baskı verisine göre maç boyu {takim} üstündü (%{100 * kendi:.0f}) "
                                                 f"ama skor {b.get('skor', '?')} oldu."] if kendi >= 0.6 else
                                  ["yanlış okuma", f"İddaa'nın baskı verisine göre rakip üstündü ({takim} yalnız "
                                                   f"%{100 * kendi:.0f}); beklenen üstünlük kurulamadı."] if kendi <= 0.4 else
                                  ["denk maç", f"İddaa'nın baskı verisine göre maç denkti ({takim} %{100 * kendi:.0f})."])
    # yapay zeka maç sonu okuması
    yz = gemini_anahtari()
    okunan = 0
    for b in yatan:
        if not yz or okunan >= 6 or b.get("ders") or not b.get("skor") or _GEMINI.get("kota"):
            continue
        try:
            haber_ = [x for x in bing_haberleri(f"{b['ev']} {b['dep']}", "tr")
                      + (bing_haberleri(f"{b['ev']} {b['dep']} report", "en") if b["lig"] not in ("T1", "T2") else [])
                      if x[0].date() >= tarih(b["tarih"])][:5]
        except Exception:
            haber_ = []
        okunan += 1
        if not haber_:
            b["ders"] = ["diğer", "Maç sonu haberi bulunamadı.", ""]
            continue
        soru = (f"Futbol maçı: {b['ev']} - {b['dep']}, skor {b['skor']}. Bizim bahsimiz: {b['ad']} (tutma ihtimali "
                f"%{100 * (b.get('p') or 0):.0f}). Bahis tutmadı. Maç sonu haberleri:\n"
                + "\n".join(f"- {x[1]}: {x[3][:300]}" for x in haber_)
                + "\nBu haberlere göre bahis neden tutmadı? Yalnız haberlerde yazanı kullan, uydurma. JSON yaz: "
                '{"kategori":"sakatlık|kırmızı kart|rotasyon|motivasyon|erken gol|hakem|şanssızlık|yanlış okuma|diğer",'
                '"neden":"tek cümle Türkçe","ders":"benzer bahiste gelecekte neye bakılmalı, tek cümle Türkçe"}. '
                'Haberlerde neden yoksa kategori "diğer" olsun.')
        try:
            cevap, _ = gemini_sor(yz, soru)
            j = json.loads(cevap[cevap.find("{"):cevap.rfind("}") + 1])
            kat = str(j.get("kategori") or "diğer").strip().lower()
            b["ders"] = [kat, str(j.get("neden") or "").strip()[:220], str(j.get("ders") or "").strip()[:220]]
        except Exception as h:
            print(f"Maç sonu okunamadı ({b['ev']} - {b['dep']}): {type(h).__name__}")
    # son 30 günün dersleri: kaçınılabilir neden 4+ kez çıktıysa kural
    DERS_SAYAC.clear()
    gorulen.clear()
    for k in gecmis.values():
        for b in k["maclar"]:
            a_ = (b["tarih"], b["ev"], b["dep"], b["ad"])
            if b.get("ders") and a_ not in gorulen and (simdi.date() - tarih(b["tarih"])).days <= 30:
                gorulen.add(a_)
                DERS_SAYAC[b["ders"][0]] += 1
    DERS_KURAL.clear()
    DERS_KURAL.update(k_ for k_ in ("rotasyon", "motivasyon", "sakatlık") if DERS_SAYAC[k_] >= 4)
    if okunan or iddaa_:
        print(f"Ders defteri: {iddaa_} yatan bahsin nedenine İddaa baskı verisiyle bakıldı, {okunan} maçın maç sonu "
              f"haberi okundu; son 30 gün: {dict(DERS_SAYAC)}; kural: {sorted(DERS_KURAL) or 'yok'}; tanı: {dict(TANI_DERS)}")


def ders_defteri_html(gecmis, simdi):
    e = html.escape
    v = sorted({(b["tarih"], b["ev"], b["dep"], b["ad"]): b for k in gecmis.values() for b in k["maclar"]
                if b.get("ders") and b["ders"][0] != "diğer"}.values(), key=lambda b: tarih(b["tarih"]), reverse=True)
    if not v and not DERS_KURAL and not LIG_KOTU:
        return ""
    kural_ = {"rotasyon": "rotasyon riski olan maçlar hiçbir kupona girmiyor",
              "motivasyon": "motivasyon sorunu işaretli maçlar hiçbir kupona girmiyor",
              "sakatlık": "kilit eksiği bahsi zayıflatan maçlar hiçbir kupona girmiyor"}
    return ("<div class='karne'><p><b>Ders defteri</b> (yatan bahislerin maç sonu haberlerinden; yapay zeka okur)</p><ul>"
            + "".join(f"<li><span class='cip orta'>{e(b['ders'][0])}</span> <b>{e(b['ev'])} - {e(b['dep'])}</b>, "
                      f"{e(b['ad'])} ({e(b.get('skor', ''))}): {e(b['ders'][1])}"
                      + (f" <small>Ders: {e(b['ders'][2])}</small>" if len(b['ders']) > 2 and b['ders'][2] else "")
                      + "</li>" for b in v[:8]) + "</ul>"
            + ("<p><b>Uygulanan kurallar:</b> " + "; ".join(kural_[k] for k in sorted(DERS_KURAL)) + ".</p>"
               if DERS_KURAL else "<p><small>Aynı kaçınılabilir neden (rotasyon, motivasyon, sakatlık) son 30 günde 4 kez "
               "çıkarsa kurala dönüşür ve o tür maçlar kupona girmez.</small></p>")
            + ("<p><b>Lig dersleri:</b></p><ul>" + "".join(f"<li>{e(x)}</li>" for x in LIG_KOTU.values()) + "</ul>"
               if LIG_KOTU else "") + "</div>")


def tekil_bacaklar(gecmis, simdi, gun_=60):
    """Aynı bahis birden çok kupona girebildiği için maç ve bahis başına tek kayıt (son gün_ gün)."""
    v = {}
    for k in gecmis.values():
        for b in k["maclar"]:
            if b.get("sonuc") is not None and (simdi.date() - tarih(b["tarih"])).days <= gun_:
                v[(b["tarih"], b["ev"], b["dep"], b["ad"])] = b
    return list(v.values())


AILE_DUZELTME = {}  # kategori (0 taraf, 1 gol, 2 yarı, 3 kart, 4 korner/şut) -> (çarpan, n, tutan, beklenen)


def aile_duzeltmesi_ogren(gecmis, simdi):
    """Kullanıcı itirazı (21.12): "ana kupon 17'de 1 tuttu, hatan nerede". Kupon geçmişinin bacaklarına bakınca: kart
    bacakları %65-75 tutar diye seçilmiş, gerçekte yarısından azı tutmuş (Eredivisie'de üç “Toplam kart 4.5 Alt” bir
    kupona girmiş, üçü de yatmış). Sistem artık her bahis türünde son 60 günde kuponlara giren bacakların gerçekte
    tutma oranını, seçerken verdiği ihtimalle karşılaştırır; tür fazla iyimserse o türün ihtimalleri bu oranda
    düşürülür (az veride 1'e çekilir: 5 bacaklık ön bilgi). Böylece kendi yanılgısını kendisi düzeltir."""
    AILE_DUZELTME.clear()
    grup = {}
    for b in tekil_bacaklar(gecmis, simdi):
        if b.get("sonuc") is None or not b.get("p"):
            continue
        x = grup.setdefault(kategori(b["ad"]), [0, 0, 0.0])
        x[0] += 1
        x[1] += bool(b["sonuc"])
        x[2] += b["p"]
    for k, (n, t_, bek) in grup.items():
        if n >= 10:
            ort = bek / n
            c = max(0.6, min(1.15, (t_ + 10 * ort) / (bek + 10 * ort)))
            # 22.12: bir haftalık şans ihtimali şişirmesin; yukarı düzeltme ancak fark tesadüf sınırını aşınca (z >= 1.64)
            # ve o zaman bile 100 bahislik ön bilgiyle, en çok x1.08 (sistem tek bahis türüne takılmasın)
            if c > 1:
                c = (min(1.08, (t_ + 100 * ort) / (bek + 100 * ort))
                     if (t_ - bek) / math.sqrt(max(bek * (1 - ort), 1e-9)) >= 1.64 else 1.0)
            AILE_DUZELTME[k] = (c, n, t_, bek)
    ad_ = {0: "taraf", 1: "gol", 2: "yarı", 3: "kart", 4: "korner/şut"}
    if AILE_DUZELTME:
        print("Bahis türü düzeltmesi (kupon bacaklarının gerçek tutması / seçerken verilen ihtimal, son 60 gün): " + ", ".join(
            f"{ad_.get(k, k)} {t_}/{n} tuttu, beklenen {bek:.1f} → ihtimal x{c:.2f}"
            for k, (c, n, t_, bek) in sorted(AILE_DUZELTME.items())))


GECMIS_SINAMA = {}  # (strateji, oran bandı) -> (kupon, tutan, beklenen): geriye dönük kupon sınaması


def kupon_geriye_sinama(kayit):
    """Kullanıcı isteği (21.12): "ne yapıp edip tutturma oranını artır, elle tutulur bir şey ver". Kaydedilmiş binlerce
    sonuçlanmış İddaa bahsiyle (maç öncesi piyasa ihtimali ve İddaa oranı) her gün için kuponlar yeniden kurulur:
    hangi oran bandı ve hangi seçim kuralı gerçekte en sık tutturuyor? Her gün maçları çakışmayan 2 kupon; bacak
    başına bir maç. Kurallar: (A) en yüksek ihtimal çarpımı (ana kupondaki yöntem); (B) A + yalnız fiyatı iyi bacaklar
    (ihtimal × İddaa oranı ≥ 0.88); (C) A + yalnız %55+ bacaklar; (D) B + C. Sonuç günlüğe ve sayfaya yazılır;
    canlıda kullanılacak kural buradan seçilir."""
    GECMIS_SINAMA.clear()
    gun_ = {}
    for a, v in kayit.items():
        if v[3] is None or not v[0] or v[0] < 1.12 or not v[1]:
            continue
        gun, lig, ev_, dep_, bahis = a.split("|", 4)
        if bahis.startswith(("Oyuncu", "Ev sahibi şut", "Deplasman şut", "Maçta toplam")):
            continue
        gun_.setdefault(gun, {}).setdefault((lig, ev_, dep_), []).append((bahis, v[0], v[1], v[3], v[2] or 1))
    kurallar = {"A": lambda b: True, "B": lambda b: b[2] * b[1] >= 0.88, "C": lambda b: b[2] >= 0.55,
                "D": lambda b: b[2] * b[1] >= 0.88 and b[2] >= 0.55}
    bantlar = {"1.5-2.3": (1.5, 2.3), "2.5-3.5": (2.5, 3.5), "5-10": (5.0, 10.0)}
    for gun, maclar in gun_.items():
        if len(maclar) < 6:
            continue
        for kr, kosul in kurallar.items():
            for bn, (lo, hi) in bantlar.items():
                kullanilan = set()
                for _ in range(2):
                    aday = []
                    for mk, bahisler in maclar.items():
                        if mk in kullanilan:
                            continue
                        v = sorted((b for b in bahisler if kosul(b) and b[1] <= hi), key=lambda b: -b[2] * b[1])[:3]
                        aday += [(mk, b) for b in v]
                    # adaylar fiyat kalitesine göre (ihtimal × oran): yüksek bantta orta oranlı bacaklar da aday olsun
                    aday = sorted(aday, key=lambda x: -x[1][2] * x[1][1])[:20 if hi > 4 else 26]
                    en = None
                    for n in ((2, 3, 4) if hi > 4 else (2, 3)):
                        for c in itertools.combinations(aday, n):
                            if len({mk for mk, _ in c}) < n:
                                continue
                            o_ = math.prod(b[1] for _, b in c)
                            if not lo <= o_ <= hi or any(b[4] > n for _, b in c):
                                continue
                            p_ = math.prod(b[2] for _, b in c)
                            if en is None or p_ > en[0]:
                                en = (p_, c)
                    if not en:
                        break
                    kullanilan |= {mk for mk, _ in en[1]}
                    x = GECMIS_SINAMA.setdefault((kr, bn), [0, 0, 0.0, 0, 0.0])
                    x[0] += 1
                    x[1] += all(b[3] for _, b in en[1])
                    x[2] += en[0]
                    x[3] += len(en[1])
                    x[4] += math.prod(b[1] for _, b in en[1])
    if GECMIS_SINAMA:
        gunler = len([g for g, m in gun_.items() if len(m) >= 6])
        print(f"Geriye dönük kupon sınaması ({gunler} gün, günde 2 kupon; tuttu/kupon, beklenen, ort. maç, ort. oran): "
              + " | ".join(f"{kr}{bn}: {t_}/{n} (%{100 * t_ / n:.0f}; beklenen %{100 * e_ / n:.0f}; {mm / n:.1f} maç; "
                           f"oran {oo / n:.1f})" for (kr, bn), (n, t_, e_, mm, oo) in sorted(GECMIS_SINAMA.items())))


def yorumcu_ustunlugu():
    """Kayıtlarımızda oranları geçen tek bilgi kaynağı: maç önü yorumcuları. 21.12 karnesi: İddaa yazarlarının 158
    tahmininden 84'ü tuttu (oranlar 78.3 bekliyordu), öbür yorumcuların 58 tahmininden 36'sı (oranlar 31.7). Toplamda
    oranların söylediğinden ~%9 fazla. Bu üstünlük az veride sıfıra çekilerek (300 tahminlik ön bilgi) bahis başına
    ihtimal artışına çevrilir; karne büyüdükçe kendiliğinden güncellenir, yorumcular oranları geçmez olursa sıfırlanır."""
    n = t_ = e_ = 0.0
    for kaynak in (YORUMCU_KARNE.get("genel"), IDDAA_YAZAR_KARNE.get("genel")):
        if kaynak:
            n, t_, e_ = n + kaynak[0], t_ + kaynak[1], e_ + kaynak[2]
    if n < 30:
        return 0.0, n, t_, e_
    return max(0.0, (t_ - e_) / n) * n / (n + 300), n, t_, e_


SKOR_R_PIYASA = [False]  # skor kör nokta düzeltmesi piyasa (İddaa) ihtimaline de uygulansın mı (kayıtta sınanınca)


def piyasa_skor_duzelt(havuz, detay):
    """Skor modelinin kör noktaları İddaa'nın fiyatında da varsa (SKOR_R_PIYASA, kayıtlı bahislerde sınanır) oranlı gol
    bahislerinin piyasa ihtimali de maç maç düzeltilir: düzeltilmiş / düzeltmesiz skor dağılımı oranı (0.85-1.20)."""
    if not SKOR_R_PIYASA[0]:
        return havuz, 0
    yeni, say = [], 0
    for m, sec in havuz:
        l_ = piyasa_beklentisi(m) if m.get("oran") else None
        if not l_:
            yeni.append((m, sec))
            continue
        pay = yari_payi(detay, m)
        D1, D0 = skor_dagilimi(l_[0], l_[1], pay), skor_dagilimi(l_[0], l_[1], pay, duz=False)
        v = []
        for s in sec:
            k = bahis_kosulu(s[0]) if s[0] in SKOR_R and not s[7] and len(s) > 9 else None
            if k and s[3] not in ("korner", "oyuncu", "kart", "takım"):
                p0 = sum(q for c, q in D0.items() if k(*c))
                if p0 > 0.02:
                    r = max(0.85, min(1.2, sum(q for c, q in D1.items() if k(*c)) / p0))
                    if abs(r - 1) >= 0.005:
                        p2 = min(0.97, s[2] * r)
                        s = s[:2] + (p2,) + s[3:6] + (min(0.99, max(0.01, s[6] + p2 - s[2])),) + s[7:9] + (
                            (min(0.97, s[9] * r) if s[9] else s[9]),) + s[10:]
                        say += 1
            v.append(s)
        yeni.append((m, v))
    return yeni, say


IDDAA_AD_DUZ = {}  # bahis adı -> çarpan: piyasa ihtimaliyle bu bahis gerçekte ne kadar sık geldi (sınamada işe yararsa)


def iddaa_ad_kalibrasyonu(kayit, K=30.0):
    """Kullanıcı isteği (21.12): "tutma oranı artsın". Kaydedilen İddaa bahislerinde (piyasa ihtimali + sonuç) her bahis
    adının gerçekte oranından ne kadar sık/seyrek geldiği. Dilim düzeltmesinden sonra kalan fark ölçülür; her ad 30
    bahislik ön bilgiyle 1'e çekilir, çarpan 0.85-1.15. Önce eski %60'ta öğrenilip sonraki %40'ta sınanır; ancak
    sınamada log-kayıp azalırsa uygulanır. Döner: (bütün veriden çarpanlar, (eğitim, sınama, binde kazanç, kapsanan))."""
    tablo = piyasa_kalibrasyonu()
    sat = []
    for a, v in kayit.items():
        if v[3] is None or not v[1]:
            continue
        g_ = tarih(a.split("|")[0])
        if g_:
            sat.append((g_, a.split("|", 4)[4], min(0.97, max(0.03, kalibre_p(v[1], tablo))), v[3], a.rsplit("|", 1)[0]))
    if len(sat) < 400:
        return {}, None
    sat.sort(key=lambda z: z[0])

    def ogren(v):
        d = {}
        for _, ad, p, y, _m in v:
            x = d.setdefault(ad, [0, 0, 0.0])
            x[0] += 1; x[1] += y; x[2] += p
        return {ad: max(0.85, min(1.15, (t_ + K) / (e_ + K))) for ad, (n, t_, e_) in d.items() if n >= 15}

    kes = sat[int(len(sat) * 0.6)][0]
    eg, te = [z for z in sat if z[0] < kes], [z for z in sat if z[0] >= kes]
    if len(eg) < 200 or len(te) < 100:
        return ogren(sat), None
    c = ogren(eg)

    def ll(p, y):
        p = min(0.97, max(0.03, p))
        return -math.log(p if y else 1 - p)
    frk = [(m_, ll(p, y) - ll(p * c.get(ad, 1.0), y)) for _, ad, p, y, m_ in te]
    return ogren(sat), (len(eg), len(te), 1000 * sum(d for _, d in frk) / len(te), sum(z[1] in c for z in te), kumeli_z(frk))


def piyasa_kalibrasyonu():
    """Kaydedilen binlerce İddaa bahsinden (21.12: 3.633 sonuçlanan) piyasa ihtimalinin dilim dilim gerçekte ne kadar
    tuttuğu. Bulgu: piyasanın %70-80 dediği bahisler %71.9, %60-70 dediği %63.0 tuttu (piyasa %74.6 ve %64.6 demişti);
    %35 altı dediği %24.0 tuttu (%22.9 demişti). Payı ayıklama yöntemimiz favoriye biraz fazla ihtimal veriyor. Her
    dilimin düzeltme çarpanı (az veride 1'e çekilir) ve dilim ortaları arasında yumuşak geçiş döner."""
    orta = {"%35 altı": 0.20, "%35-50": 0.43, "%50-60": 0.55, "%60-70": 0.65, "%70-80": 0.75, "%80+": 0.86}
    v = []
    for d, o_ in orta.items():
        x = IDDAA_KARNE.get("p:" + d)
        if x and x[0] >= 60:
            n, t_, e_ = x[:3]
            v.append((o_, (t_ + 30 * e_ / n) / (e_ + 30 * e_ / n)))
    return sorted(v)


def kalibre_p(p, tablo):
    if not tablo:
        return p
    if p <= tablo[0][0]:
        c = tablo[0][1]
    elif p >= tablo[-1][0]:
        c = tablo[-1][1]
    else:
        (a, ca), (b, cb) = next((x, y) for x, y in zip(tablo, tablo[1:]) if x[0] <= p <= y[0])
        c = ca + (cb - ca) * (p - a) / (b - a)
    return min(0.99, max(0.01, p * max(0.9, min(1.1, c))))


def duzeltilmis(s):
    """Bahis türünün geçmiş isabetine göre düzeltilmiş seçenek (ihtimal alanları çarpanla; 0.99 üstü kırpılır)."""
    c = (AILE_DUZELTME.get(s[5]) or (1.0,))[0]
    if abs(c - 1) < 0.01:
        return s
    k = lambda x: min(0.99, x * c) if isinstance(x, float) else x
    return (s[0], s[1], k(s[2]), s[3], s[4], s[5], k(s[6]), s[7]) + tuple(
        [k(s[8])] if len(s) > 8 else []) + tuple(s[9:])  # piyasa (s[9]) düzeltilmez: o bizim tahminimiz değil


def ogren(gecmis, simdi):
    """Kendi hatalarımızdan öğrenme: bir bahis türü son 60 günde beklenenden belirgin az tuttuysa ve yatanların
    çoğunda oyun da bahsin tersine aktıysa (şanssızlık değil yanlış okuma), o tür kuponlarda geri sıraya alınır.
    Şanssızlıkla yatan bahisler cezalandırılmaz: yöntem doğruysa tek sonuca bakıp vazgeçilmez."""
    aile = {}
    for b in tekil_bacaklar(gecmis, simdi):
        x = aile.setdefault(bahis_ailesi(b["ad"]), [0, 0, 0.0, 0])
        x[0] += 1
        x[1] += bool(b["sonuc"])
        x[2] += b.get("p") or 0
        x[3] += (b.get("neden") or [""])[0] == "yanlış okuma"
    # lig karnesi (21.12): bir ligde son 60 günde bahislerimiz beklenenden anlamlı az tuttuysa o lig kupona girmez
    lig_ = {}
    for b in tekil_bacaklar(gecmis, simdi):
        x = lig_.setdefault(b.get("lig", "?"), [0, 0, 0.0])
        x[0] += 1
        x[1] += bool(b["sonuc"])
        x[2] += b.get("p") or 0
    LIG_KOTU.clear()
    for l, (n, k, bek) in lig_.items():
        if n >= 15 and k < bek - 1.5 * math.sqrt(max(1.0, bek * (1 - bek / n))):
            LIG_KOTU[l] = (f"{LIGLER.get(l, l)}: son 60 günde {n} bahsimizden {k} tanesi tuttu, ihtimallere göre {bek:.0f} "
                           "tutmalıydı. Bu lig kuponlara alınmıyor; verisi ya da oranları bizim hesabımıza uymuyor.")
    v = {}
    for ad, (n, k, bek, w) in aile.items():
        if n >= 25 and bek - k >= 0.10 * n and w >= 0.5 * (n - k):
            v[ad] = (0.05, f"Öğrenilen ders: son 60 günde {n} {ad} bahsimizden {k} tanesi tuttu, ihtimallere göre "
                           f"{bek:.0f} tutmalıydı; yatanların çoğunda oyun da bahsin tersine aktı. Bu tür bahisler "
                           "kuponlarda geri sıraya alındı.")
    # kapanış oranı: sonuçtan çok daha az şansa bağlı; piyasa bir bahis türünde sürekli bizim tersimize gidiyorsa
    kap = {}
    for b in tekil_bacaklar(gecmis, simdi):
        c = clv(b)
        if c is not None:
            kap.setdefault(bahis_ailesi(b["ad"]), []).append(c)
    for ad, x in kap.items():
        n = len(x)
        if n >= 30:
            ort = sum(x) / n
            sd = (sum((y - ort) ** 2 for y in x) / (n - 1)) ** 0.5
            if ort <= -0.02 and sd and ort / (sd / n ** 0.5) <= -2 and ad not in v:
                v[ad] = (0.05, f"Öğrenilen ders: {ad} bahislerimizde piyasa genelde tersimize gidiyor (son {n} bahiste "
                               f"aldığımız oran kapanıştan ortalama %{-100 * ort:.1f} kötü). Bu tür bahisler geri "
                               "sıraya alındı.")
    return v


def _iddaa_gun_sonuclari(gun):
    """İddaa sonuç servisinin o günkü bütün futbol maçları: [(ev, dep, skor kutusu)]."""
    ymd = f"{gun:%Y%m%d}"
    if ymd not in _IDDAA_SONUC:
        try:
            istek = urllib.request.Request(f"https://statisticsv2.iddaa.com/live-results?sportId=1&date={ymd}",
                                           headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
            with urllib.request.urlopen(istek, timeout=20) as r_:
                _IDDAA_SONUC[ymd] = json.loads(r_.read()).get("data") or {}
        except Exception:
            _IDDAA_SONUC[ymd] = {}
    d = _IDDAA_SONUC[ymd]
    olay = d.get("events") or []
    olay = olay if isinstance(olay, list) else list(olay.values())
    sc = d.get("sc") or {}
    return [(x.get("homeTeam", ""), x.get("awayTeam", ""), sc.get(str(x.get("eventId"))) or {}) for x in olay if isinstance(x, dict)]


def iddaa_sonucu_tamamla(gun, ev, dep, r):
    """Kaynağımızda devre skoru (ya da devre korneri) olmayan biten maçın eksik alanlarını İddaa'nın sonuç servisinden
    doldurur. 22.12 denetimi: 143 kupon bacağının 43'ü "sonuç bilinmiyor" kalmıştı; bir bacağı yatan kupon yine de
    "tutmadı" sayılıyor, bilinen bacakları tutan kupon ise hiç sayılmıyordu: karne olduğundan kötü çıkıyordu.
    Yanlış eşleşme olmasın: iki takımın adı benzemeli ve (biliniyorsa) maç sonucu aynı olmalı. Döner: satır ya da None."""
    fh, fa = sayi((r or {}).get("FTHG")), sayi((r or {}).get("FTAG"))
    en, puan = None, 0.0
    for g_ in (gun, gun + timedelta(days=1), gun - timedelta(days=1)):
        for h_, a_, sc in _iddaa_gun_sonuclari(g_):
            ht, at = sc.get("ht") or {}, sc.get("at") or {}
            if int(sc.get("s") or 0) < 6 or ht.get("r") is None or at.get("r") is None:
                continue
            if fh is not None and (ht["r"], at["r"]) != (fh, fa):
                continue
            b1, b2 = _benzerlik(h_, ev), _benzerlik(a_, dep)
            esik = 0.45 if fh is not None else 0.75  # skor da tutuyorsa ad benzerliğinde daha az katı olunabilir
            # bir takım günde tek maç oynar: adı birebir tutuyor ve skor aynıysa öbür ad Türkçe yazılmış olabilir (Kızılyıldız)
            tek = fh is not None and max(b1, b2) >= 0.9
            if (tek or min(b1, b2) >= esik and (b1 + b2) / 2 >= esik + 0.15) and b1 + b2 > puan:
                en, puan = (ht, at), b1 + b2
        if en:
            break
    if not en:
        return None
    ht, at = en
    yeni = dict(r or {"HomeTeam": ev, "AwayTeam": dep, "Date": f"{gun:%d/%m/%Y}"})
    for alan, x, k in (("FTHG", ht, "r"), ("FTAG", at, "r"), ("HTHG", ht, "ht"), ("HTAG", at, "ht"), ("HC", ht, "co"),
                       ("AC", at, "co"), ("HC1", ht, "hco"), ("AC1", at, "hco")):
        if sayi(yeni.get(alan)) is None and x.get(k) is not None:
            yeni[alan] = x[k]
    return yeni


ESPN_DEVRE_LIG = {"E0": "eng.1", "E1": "eng.2", "E2": "eng.3", "E3": "eng.4", "E4": "eng.5", "SP1": "esp.1", "SP2": "esp.2",
                  "I1": "ita.1", "I2": "ita.2", "D1": "ger.1", "D2": "ger.2", "F1": "fra.1", "F2": "fra.2", "T1": "tur.1",
                  "N1": "ned.1", "N2": "ned.2", "P1": "por.1", "B1": "bel.1", "G1": "gre.1", "SC0": "sco.1", "JP": "jpn.1",
                  "UCL": "uefa.champions", "UEL": "uefa.europa", "UECL": "uefa.europa.conf"}
_ESPN_GUN = {}


def espn_sonucu_tamamla(lig, gun, ev, dep, r):
    """Devre skorunu ESPN'in gol dakikalarından tamamlar (İddaa servisi yalnız son birkaç günü tutuyor). Gollerin
    toplamı maç sonucuna eşit çıkmazsa (eksik ya da hatalı kayıt) kullanılmaz."""
    kod = ESPN_DEVRE_LIG.get(lig)
    fh, fa = sayi((r or {}).get("FTHG")), sayi((r or {}).get("FTAG"))
    if not kod or fh is None or fa is None:
        return None
    for g_ in (gun, gun - timedelta(days=1), gun + timedelta(days=1)):
        a_ = (kod, g_)
        if a_ not in _ESPN_GUN:
            _ESPN_GUN[a_] = (_espn_al(kod, f"scoreboard?dates={g_:%Y%m%d}") or {}).get("events") or []
        for e in _ESPN_GUN[a_]:
            y = (e.get("competitions") or [{}])[0]
            kim = {k.get("homeAway"): k for k in y.get("competitors") or []}
            if len(kim) != 2 or (sayi(kim["home"].get("score")), sayi(kim["away"].get("score"))) != (fh, fa):
                continue
            ad = lambda k: (kim[k].get("team") or {}).get("displayName") or ""
            b1, b2 = _benzerlik(ad("home"), ev), _benzerlik(ad("away"), dep)
            if not (max(b1, b2) >= 0.8 or min(b1, b2) >= 0.45):
                continue
            kid = {str((kim[k].get("team") or {}).get("id")): k for k in kim}
            tum, devre = Counter(), Counter()
            for d in y.get("details") or []:
                if d.get("scoringPlay") and not d.get("shootout"):
                    k = kid.get(str((d.get("team") or {}).get("id")))
                    dk = re.match(r"(\d+)", str((d.get("clock") or {}).get("displayValue") or ""))
                    if k and dk:
                        tum[k] += 1
                        devre[k] += int(dk[1]) <= 45
            if (tum["home"], tum["away"]) == (fh, fa):
                return dict(r, HTHG=devre["home"], HTAG=devre["away"])
    return None


def gecmisi_guncelle(kayit, ham, sezon, klasor, simdi):
    """Geçmiş kuponları okur, günün kuponlarını ekler (ilk hali değişmez), sonuçlanan bahislerin sonucunu ve
    yatanların nedenini yazar, kaydeder. Dönüş: geçmiş sözlüğü ya da None."""
    dosya = veri_klasoru() / "gecmis.json" if not klasor else Path("gecmis.json")
    try:
        gecmis = json.loads(dosya.read_text(encoding="utf-8"))
    except FileNotFoundError:
        gecmis = {}
    except Exception as h:
        UYARILAR.append(f"Geçmiş kuponlar okunamadı: {h}")
        return None
    # aynı kupon (aynı maçlar, aynı bahisler) ertesi gün yeniden kaydedilmesin: karnede iki kez sayılıyordu (21.12)
    var_ = {frozenset((b["tarih"], b["ev"], b["dep"], b["ad"]) for b in k_["maclar"]) for k_ in gecmis.values()}
    for baslik, k in kayit:
        anahtar = f"{simdi:%Y-%m-%d} | {baslik}"
        if frozenset((m["Date"], m["HomeTeam"], m["AwayTeam"], x[0]) for m, x in k[2]) in var_:
            continue
        if anahtar not in gecmis:
            gecmis[anahtar] = {"oran": k[1], "maclar": [
                {"lig": m["Div"], "ev": m["HomeTeam"], "dep": m["AwayTeam"], "tarih": m["Date"],
                 "ad": x[0], "oran": x[1], "p": round(x[2], 4), "sonuc": None, "saat": m.get("Time"),
                 "tahmini": bool(x[7]), "piyasa": round(x[9], 4) if len(x) > 9 and x[9] and not x[7] else None,
                 **({"espn": OYUNCU_REF[(mac_no(m), x[0])]} if (mac_no(m), x[0]) in OYUNCU_REF else {})}
                for m, x in k[2]]}
    sonuc_onbellek = dict(ham)
    for k in gecmis.values():
        for b in k["maclar"]:
            gun = tarih(b["tarih"])
            if gun > simdi.date() or b["sonuc"] is True or (b["sonuc"] is False and "neden" in b):
                continue
            if b["lig"] not in sonuc_onbellek:
                try:
                    sonuc_onbellek[b["lig"]] = sonuclar(b["lig"], sezon, klasor, 2)
                except Exception:
                    sonuc_onbellek[b["lig"]] = []
            for r in sonuc_onbellek[b["lig"]]:
                if (r["HomeTeam"], r["AwayTeam"]) == (b["ev"], b["dep"]) and abs((tarih(r["Date"]) - gun).days) <= 1:
                    b["sonuc"] = oyuncu_sonucu(b, klasor) if b.get("espn") else bahis_sonucu(b["ad"], r)
                    if sayi(r.get("FTHG")) is not None and sayi(r.get("FTAG")) is not None:
                        b["skor"] = f"{sayi(r.get('FTHG')):.0f}-{sayi(r.get('FTAG')):.0f}"
                    if b["sonuc"] is False:
                        try:
                            b["neden"] = tutmama_nedeni(b["ad"], r)
                        except Exception:
                            b["neden"] = None
    if not klasor:
        # sonucu hâlâ bilinmeyen (çoğu devre bahsi) bacaklar: eksik alanlar İddaa'nın sonuç servisinden
        say_, kalan_ = 0, []
        for k in gecmis.values():
            for b in k["maclar"]:
                gun = tarih(b["tarih"])
                if b["sonuc"] is not None or b.get("espn") or not gun or gun > simdi.date() or (simdi.date() - gun).days > 21:
                    continue
                r = next((r for r in sonuc_onbellek.get(b["lig"]) or [] if (r["HomeTeam"], r["AwayTeam"]) == (b["ev"], b["dep"])
                          and abs((tarih(r["Date"]) - gun).days) <= 1 and sayi(r.get("FTHG")) is not None), None)
                try:
                    r2 = iddaa_sonucu_tamamla(gun, b["ev"], b["dep"], r)
                    x = bahis_sonucu(b["ad"], r2) if r2 else None
                    if x is None and r and "korner" not in b["ad"].lower() and gun < simdi.date():
                        r2 = espn_sonucu_tamamla(b["lig"], gun, b["ev"], b["dep"], r)
                        x = bahis_sonucu(b["ad"], r2) if r2 else None
                except Exception as h:
                    print(f"İddaa'dan sonuç tamamlanamadı: {type(h).__name__}: {h}")
                    continue
                if x is None:
                    if gun < simdi.date():
                        kalan_.append(f"{b['ev']}-{b['dep']} {b['ad']}")
                    continue
                b["sonuc"], say_ = x, say_ + 1
                b["skor"] = f"{sayi(r2['FTHG']):.0f}-{sayi(r2['FTAG']):.0f}"
                if x is False:
                    try:
                        b["neden"] = tutmama_nedeni(b["ad"], r2)
                    except Exception:
                        b["neden"] = None
        if say_ or kalan_:
            print(f"Eksik sonuçlar İddaa ve ESPN'den tamamlandı: {say_} bacak; hâlâ bilinmeyen {len(kalan_)}: " + ", ".join(kalan_[:12]))
        try:
            ders_cikar(gecmis, simdi)
        except Exception as h:
            print(f"Ders çıkarılamadı: {type(h).__name__}: {h}")
    try:
        gecici = dosya.with_suffix(".tmp")
        gecici.write_text(json.dumps(gecmis, ensure_ascii=False), encoding="utf-8")
        gecici.replace(dosya)
    except Exception as h:
        UYARILAR.append(f"Geçmiş kuponlar kaydedilemedi: {h}")
    return gecmis


def takip(kayit, ham, sezon, klasor, simdi):
    """Günün kuponlarını saklar (ilk hali değişmez), eskilerin sonucunu ve yatanların nedenini yazar; HTML döndürür."""
    gecmis = gecmisi_guncelle(kayit, ham, sezon, klasor, simdi)
    if gecmis is None:
        return ""
    tek_ = {}
    for an_, k_ in sorted(gecmis.items()):  # aynı kupon iki gün kaydedilmişse karnede bir kez sayılır (21.12)
        tek_.setdefault(frozenset((b["tarih"], b["ev"], b["dep"], b["ad"]) for b in k_["maclar"]), (an_, k_))
    gecmis = dict(tek_.values())

    def durum(k):
        v = [b["sonuc"] for b in k["maclar"]]
        return False if False in v else True if all(x is True for x in v) else None

    def adil(k):
        """Karnede sayılan sonuç: yalnız bütün bacaklarının sonucu belli kupon. 22.12 denetimi: bir bacağı yatan kupon
        hemen "tutmadı" sayılıyor, bir bacağının sonucu bulunamayan ama gerisi tutan kupon hiç sayılmıyordu; karne
        olduğundan kötü çıkıyordu (5+ oranda 43'te 2 görünüyordu, gerçekte 56'da 7)."""
        return None if any(b["sonuc"] is None for b in k["maclar"]) else durum(k)

    bitmis = [adil(k) for k in gecmis.values() if adil(k) is not None]
    bes_ = [(k, adil(k)) for k in gecmis.values() if adil(k) is not None and k["oran"] >= 4.9]
    alt_ = [(k, adil(k)) for k in gecmis.values() if adil(k) is not None and k["oran"] < 4.9]
    isaret_ = {True: "✅", False: "❌", None: "⏳"}
    e = html.escape
    satirlar = ""
    for anahtar, k in sorted(gecmis.items(), reverse=True)[:60]:
        gun, baslik = anahtar.split(" | ", 1)
        maclar = "".join(f"<li>{isaret_[b['sonuc']]} {e(b['ev'])} - {e(b['dep'])}: {e(b['ad'])} ({b['oran']:.2f})"
                         + (f" <small>kapanış {b['son_oran']:.2f} ({100 * clv(b):+.1f}%)</small>"
                            if clv(b) is not None and abs(clv(b)) >= 0.005 else "")
                         + (f"<br><small class='neden-yatti'>Neden tutmadı: {e(b['neden'][1])} "
                            f"<i>({e(b['neden'][0])})</i></small>" if b.get("sonuc") is False and b.get("neden") else "")
                         + "</li>" for b in k["maclar"])
        satirlar += (f"<details><summary>{isaret_[durum(k)]} {date.fromisoformat(gun):%d.%m} · {e(baslik)} · "
                     f"oran {k['oran']:.2f}</summary><ul>{maclar}</ul></details>")
    ozet = (f"<p>Sonuçlanan {len(bitmis)} kupondan <b>{sum(bitmis)}</b> tanesi tuttu. 5 oranın altındakiler: "
            f"<b>{sum(d for _, d in alt_)}/{len(alt_)}</b>; 5 ve üstü oranlılar: <b>{sum(d for _, d in bes_)}/{len(bes_)}</b>. "
            "Yalnız bütün maçlarının sonucu belli olan kuponlar sayılır.</p>" if bitmis
            else "<p>Henüz sonuçlanan kupon yok.</p>")
    kap = [c for b in tekil_bacaklar(gecmis, simdi) if (c := clv(b)) is not None]
    if kap:
        iyi = sum(1 for c in kap if c > 0.005)
        kotu = sum(1 for c in kap if c < -0.005)
        ozet += (f"<div class='karne'><p><b>Kapanış oranı karnesi</b> (son 60 gün, {len(kap)} bahis)</p><ul>"
                 f"<li><b>{iyi}</b> bahiste oran bizden sonra düştü (iyi)</li><li><b>{kotu}</b> bahiste yükseldi</li>"
                 f"<li>ortalama <b>%{100 * sum(kap) / len(kap):+.1f}</b></li></ul><p>Aldığımız oran maç başlarken "
                 "düştüyse piyasa da bizim gördüğümüzü görmüş demektir. Profesyonellerin bahis kalitesini ölçtüğü yol "
                 "budur; tuttu-tutmadı sonucundan çok daha az şansa bağlıdır.</p></div>")
    tum_ = [b for b in tekil_bacaklar(gecmis, simdi) if b.get("sonuc") is not None]
    grup_ = {}
    if tum_:
        for b in tum_:
            grup_.setdefault(bahis_ailesi(b["ad"]), []).append(b)
        ozet += ("<div class='karne'><p><b>Bahis türlerine göre karne</b> (son 60 gün, " + str(len(tum_)) + " bahis; tutan "
                 f"<b>{sum(bool(b['sonuc']) for b in tum_)}</b>)</p><ul>"
                 + "".join(f"<li>{e(a_)}: {len(v_)} bahsin <b>{sum(bool(b['sonuc']) for b in v_)}</b> tanesi tuttu "
                           f"(%{100 * sum(bool(b['sonuc']) for b in v_) / len(v_):.0f}"
                           + (f"; ihtimallere göre beklenen %{100 * sum(b.get('p') or 0 for b in v_) / len(v_):.0f}"
                              if all(b.get('p') for b in v_) else "") + ")</li>"
                           for a_, v_ in sorted(grup_.items(), key=lambda z: -len(z[1])))
                 + "</ul><p>Tutma oranı beklenenin altında kalan ve yatanların çoğu yanlış okuma olan tür, sistem "
                 "tarafından kuponlarda geri sıraya alınır.</p></div>")
    yatan = [b for b in tekil_bacaklar(gecmis, simdi) if b["sonuc"] is False and b.get("neden")]
    if yatan:
        say = Counter(b["neden"][0] for b in yatan)
        veri_yok = say.pop("veri yok", 0) + say.pop("belirsiz", 0)
        ozet += ("<div class='karne'><p><b>Tutmayan bahislerin karnesi</b> (son 60 gün, " + str(len(yatan))
                 + " bahis)</p><ul>" + "".join(f"<li><b>{n}</b> {t}</li>" for t, n in say.most_common())
                 + (f"<li><b>{veri_yok}</b> maç istatistiği yok</li>" if veri_yok else "") + "</ul><p>"
                 + ("Sistem yalnızca yanlış okumalardan ders çıkarır. " + " ".join(x[1] for x in OGRENILEN.values())
                    if OGRENILEN else "Sistem yalnızca yanlış okumalardan ders çıkarır; şu an geri sıraya alınan "
                    "bahis türü yok.")
                 + "</p><details><summary>Bu türler ne demek?</summary><p><b>Şanssızlık:</b> oyun bahsimizi "
                 "destekledi (ör. isabetli şutta üstündük) ama sonuç gelmedi. <b>Yanlış okuma:</b> oyun da bahsin "
                 "tersine aktı. <b>Ek şart:</b> asıl beklenti doğru çıktı ama bahsin ek şartı (ilk yarı, fark, "
                 "ikinci parça) tutmadı. <b>Kıl payı:</b> kart, korner ya da şut çizgisi 1 farkla kaçtı.</p></details>"
                 "</div>")
    if not klasor and os.environ.get("KUPON_DOKUM") == "1":  # geçici tanı (22.12): karne denetimi
        try:
            for an_, k_ in sorted(gecmis.items()):
                print("KDOK " + json.dumps([an_, k_["oran"], [[b["lig"], b["tarih"], b["ev"], b["dep"], b["ad"], b["oran"],
                      b.get("p"), b.get("piyasa"), b.get("sonuc"), b.get("skor")] for b in k_["maclar"]]], ensure_ascii=False,
                      separators=(",", ":")))
            iddaa_mac_ozeti(simdi.date() - timedelta(days=1), "x", "y")
            d_ = _IDDAA_SONUC.get(f"{simdi.date() - timedelta(days=1):%Y%m%d}") or {}
            for a_, v_ in list((d_.get("sc") or {}).items())[:3]:
                print("KSC " + json.dumps(v_, ensure_ascii=False)[:900])
            ol_ = d_.get("events") or []
            print("KEV " + json.dumps((ol_ if isinstance(ol_, list) else list(ol_.values()))[:1], ensure_ascii=False)[:900])
        except Exception as h:
            print(f"Karne dökümü yapılamadı: {type(h).__name__}: {h}")
    if not klasor:  # günlüğe karne özeti (yalnız bilgi; seçimi değiştirmez)
        try:
            kup = [(k, adil(k)) for k in gecmis.values() if adil(k) is not None]
            bek = [math.prod(b.get("p") or 0 for b in k["maclar"]) for k, _ in kup]
            print(f"Kupon karnesi: sonuçlanan {len(kup)} kupon, tutan {sum(d for _, d in kup)}"
                  + (f", ihtimallere göre beklenen {sum(bek):.1f}" if bek and all(bek) else "")
                  + "; oran dilimine göre: " + ", ".join(
                      f"{a}: {sum(d for k, d in kup if lo <= k['oran'] < hi)}/{sum(1 for k, d in kup if lo <= k['oran'] < hi)}"
                      for a, lo, hi in (("<2", 0, 2), ("2-5", 2, 5), ("5-10", 5, 10), ("10+", 10, 1e9))))
            tur_ = {}
            for an_, k_ in gecmis.items():
                d_ = adil(k_)
                if d_ is None:
                    continue
                b_ = an_.split(" | ", 1)[-1].split(" · ")[-1].split(":")[0].split(" (")[0]
                v_ = tur_.setdefault(b_, [0, 0, 0.0])
                v_[0] += 1
                v_[1] += d_
                v_[2] += math.prod(b.get("p") or 0 for b in k_["maclar"])
            for hedef_ in ("Ana kupon", "İkinci kupon", "Yüksek oranlı kupon", "Değer kuponu", "Rahat kupon"):
                sat_ = []
                for an_, k_ in sorted(gecmis.items(), key=lambda z: z[0]):
                    if hedef_ not in an_ or durum(k_) is None:
                        continue
                    sat_.append(f"{an_.split(' | ')[0][:10]} {k_['oran']:.1f} {'✔' if durum(k_) else '✘'} ["
                                + ", ".join(f"{b.get('lig')} {b['ad']} {b.get('oran', 0):.2f} p{100 * (b.get('p') or 0):.0f} "
                                            f"{'✔' if b.get('sonuc') else '✘' if b.get('sonuc') is False else '?'}"
                                            for b in k_["maclar"]) + "]")
                if sat_:
                    print(f"Geçmiş {hedef_}: " + " || ".join(sat_[-20:]))
            if tur_:
                print("Kupon türüne göre: " + "; ".join(f"{a_} {t_}/{n_} (beklenen {e_:.1f})"
                                                        for a_, (n_, t_, e_) in sorted(tur_.items(), key=lambda z: -z[1][0])))
            if tum_:
                print("Bacak karnesi (son 60 gün): " + "; ".join(
                    f"{a_} {sum(bool(b['sonuc']) for b in v_)}/{len(v_)} (beklenen %{100 * sum(b.get('p') or 0 for b in v_) / len(v_):.0f})"
                    for a_, v_ in sorted(grup_.items(), key=lambda z: -len(z[1]))))
            if yatan:
                print("Tutmayanların nedeni: " + ", ".join(f"{t} {n}" for t, n in Counter(b["neden"][0] for b in yatan).most_common()))
            if kap:
                print(f"Kapanış oranı karnesi: {len(kap)} bahis, ortalama {100 * sum(kap) / len(kap):+.1f}%")
            if YORUMCU_KARNE.get("genel"):
                n_, t_, e_ = YORUMCU_KARNE["genel"]
                print(f"Yorumcu karnesi: {n_} tahmin, tutan {t_}, oranların beklediği {e_:.1f}")
        except Exception as h:
            print(f"Kupon karnesi yazılamadı: {type(h).__name__}: {h}")
    ozet += ders_defteri_html(gecmis, simdi) + yorumcu_karnesi_html() + iddaa_karnesi_html() + keskin_karnesi_html()
    return (f"<section><h2>Geçmiş kuponlar: tuttu mu?</h2>{ozet}{satirlar}<p><small>✅ tuttu · ❌ yattı · "
            "⏳ sonuç bekleniyor. Sonuçlar genelde ertesi akşam gelir. 100+ kuponlar takip edilmez.</small></p></section>")


HABERLER = {}  # (ev, dep) -> haber başlığı listesi


def haber(m):
    """Maçın güncel sakat/cezalı ve ilk 11 haberlerine arama bağlantısı."""
    q = urllib.parse.quote_plus(f"{m['HomeTeam']} {m['AwayTeam']} sakat cezalı muhtemel 11 {m['Date']}")
    basliklar = "".join(
        f"<br>• {g:%d.%m %H:%M} <a style='color:var(--yazi)' target='_blank' rel='noopener' href='{html.escape(u)}'>"
        f"{html.escape(b)}</a>" for g, b, u in sorted(
            (x for x in HABERLER.get((m["HomeTeam"], m["AwayTeam"]), [])
             if any(_takim_gecer(t, _sade(x[1])) for t in (m["HomeTeam"], m["AwayTeam"]))), reverse=True)[:3])
    ust = ("<b>Son haberler</b> (tahmine katılmadı):" + basliklar + "<br>") if basliklar else ""
    return (ust + f"<a style='color:var(--vurgu)' target='_blank' rel='noopener' href='https://www.google.com/search?q={q}'>"
            "Güncel kadro haberlerine bak</a>")


def _oran_p(oranlar, anahtarlar):
    o = [oranlar.get(a_) for a_ in anahtarlar]
    return arindir(o) if all(o) and all(x > 1 for x in o) else None


HAREKET_SINAMA = {}  # 5 sezonluk sınama: grup -> [maç, isabet, ilk ihtimal, kapanış ihtimali, dönüşler...]
HAREKET_DURUM = {}   # kendi kaydımız: "düşen"/"yükselen" -> (n, isabet, 100 TL'den dönüş İddaa oranıyla, ort. ihtimal)


def hareket_sinyalleri(havuz, simdi):
    """[(|en büyük değişim|, maç, satırlar, (fark, bahis, önceki, şimdi))]: ihtimali 3 puandan çok değişenler."""
    sat = []
    for m, sec in havuz:
        mn = mac_no(m)
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if bas <= simdi:
            continue
        simdi_p = [KESKIN_P.get((mn, ad)) for ad, _ in _HAREKET_ADLARI]
        if not all(x is not None for x in simdi_p[:3]):
            continue
        k3 = [("home_draw_away", "full_time", None, x) for x in ("home", "draw", "away")]
        k2 = [("over_under", "full_time", 2.5, x) for x in ("over", "under")]
        acilis = (_oran_p(m.get("acilis", {}), k3) or [None] * 3) + [(_oran_p(m.get("acilis", {}), k2) or [None])[0]]
        sabah = (_oran_p(m.get("oran", {}), k3) or [None] * 3) + [(_oran_p(m.get("oran", {}), k2) or [None])[0]]
        ilk_ = PINN_ILK.get(f"{mn}|{m['Date']}", {})
        ilk = [ilk_.get(k_) for _, k_ in _HAREKET_ADLARI]
        satirlar, en = [], (0.0, None)
        for i, (ad, _) in enumerate(_HAREKET_ADLARI):
            now = simdi_p[i]
            if now is None:
                continue
            ref = next((x[i] for x in (acilis, sabah, ilk) if x[i] is not None), None)
            fark = now - ref if ref is not None else 0.0
            if abs(fark) > abs(en[0]):
                en = (fark, ad, ref, now)
            satirlar.append((ad, acilis[i], sabah[i], ilk[i], now, fark))
        if abs(en[0]) >= 0.03:
            sat.append((abs(en[0]), m, satirlar, en))
    sat.sort(key=lambda z: -z[0])
    return sat


def hareket_karari(m, ad, fark, now):
    """Düşen/yükselen kuralı: (sınıf, kısa karar) ya da None. Oranı düşen (ihtimali artan) taraf, İddaa oranı hâlâ
    eskiyse oynanır; oranı yükselen taraf oynanmaz."""
    io_ = IDDAA.get((mac_no(m), ad), (None,))[0]
    if fark < 0:
        return ("kotu", "Oynanmaz: oranı yükselen taraf. Piyasa bu sonucun ihtimalini düşürdü.")
    if not io_:
        return ("orta", "İddaa'da bu bahsin oranı yok.")
    if now * io_ >= 1.0:
        return ("iyi", f"Oynanır: oranı düşüyor ve İddaa {io_:.2f} ile henüz yetişmemiş (100 TL'den {100 * now * io_:.0f}). "
                       "Oynamadan önce oranın değişmediğine bak.")
    return ("orta", f"Fiyat avantajı yok: oranı düşüyor ama İddaa da düşürmüş ({io_:.2f}, 100 TL'den "
                    f"{100 * now * io_:.0f}). Bahsin kendisi kötü değil, yalnız erken yakalama fırsatı kalmadı.")


HAREKET_KOTU = {}  # (maç, bahis) -> (fark, önceki, şimdi): oran hareketlerinde "oynanmaz" denen bahisler


def hareket_kotulerini_bul(havuz, simdi):
    """Kullanıcının fark ettiği çelişki (21.12): Athletic - Betis'te oran hareketleri sekmesi "MS1 oynanmaz" derken
    "kupona en az kaybettiren" listesi MS1 öneriyordu. Artık oran hareketlerinde oynanmaz denen bahis (keskin piyasanın
    ihtimalini 3+ puan düşürdüğü taraf) hiçbir listeye ve kupona girmez; 2.5 Üst ihtimali 3+ puan arttıysa 2.5 Alt da."""
    HAREKET_KOTU.clear()
    for _, m, satirlar, _ in hareket_sinyalleri(havuz, simdi):
        for ad, _, s_, i_, now, fark in satirlar:
            ref = now - fark
            if fark <= -0.03:
                HAREKET_KOTU[(mac_no(m), ad)] = (fark, ref, now)
            elif fark >= 0.03 and ad == "2.5 Üst":
                HAREKET_KOTU[(mac_no(m), "2.5 Alt")] = (-fark, 1 - ref, 1 - now)
    if HAREKET_KOTU:
        print(f"Oran hareketi: {len(HAREKET_KOTU)} bahis 'oynanmaz' (keskin piyasa ihtimalini 3+ puan düşürdü); "
              "kuponlara ve listelere alınmadı")


def hareket_kaydi(havuz, ham, simdi, klasor):
    """Sayfadaki her hareket sinyalini (ihtimali 3+ puan değişen sonuç ve İddaa oranı) ilk görüldüğü anla saklar;
    maç bitince düşen ve yükselen tarafın İddaa oranıyla gerçek dönüşünü hesaplar."""
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "hareket_kayit.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for _, m, satirlar, _ in hareket_sinyalleri(havuz, simdi):
        for ad, _, _, _, now, fark in satirlar:
            io_ = IDDAA.get((mac_no(m), ad), (None,))[0]
            if abs(fark) < 0.03 or not io_:
                continue
            a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}|{ad}"
            if a_ not in kayit:
                kayit[a_] = [io_, round(now, 4), round(fark, 4), f"{simdi:%Y-%m-%dT%H:%M}", None]
    gunluk = {}
    for lig, v_ in ham.items():
        for r in v_:
            gunluk[(lig, r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date")))] = r
    for a_, v in kayit.items():
        if v[4] is None:
            g_, lig, ev, dep, ad = a_.split("|", 4)
            r = gunluk.get((lig, ev, dep, tarih(g_)))
            if r and sayi(r.get("FTHG")) is not None:
                s_ = bahis_sonucu(ad, r)
                if s_ is not None:
                    v[4] = int(s_)
    HAREKET_DURUM.clear()
    for yon, kosul in (("düşen", lambda v: v[2] > 0), ("yükselen", lambda v: v[2] < 0)):
        b_ = [v for v in kayit.values() if v[4] is not None and kosul(v)]
        if b_:
            HAREKET_DURUM[yon] = (len(b_), statistics.mean(v[4] for v in b_), statistics.mean(v[0] * v[4] for v in b_),
                                  statistics.mean(v[1] for v in b_))
    try:
        dosya.write_text(json.dumps(kayit), encoding="utf-8")
    except Exception:
        pass
    if HAREKET_DURUM:
        print("Oran hareketi kaydı (İddaa oranıyla): " + "; ".join(
            f"{y} taraf {n} bahis, tuttu %{100 * i:.0f} (beklenen %{100 * p:.0f}), 100 TL'den {100 * d:.0f}"
            for y, (n, i, d, p) in HAREKET_DURUM.items()))
    return kayit


def hareket_kurali_html():
    """Düşen mi yükselen mi: 5 sezonluk sınama ve kendi kaydımız, kısa."""
    e = html.escape
    s_ = HAREKET_SINAMA
    satir = []
    for grup in ("MS düşen 5+", "MS düşen 3-5", "MS yükselen 3-5", "MS yükselen 5+", "2.5 düşen 3-5", "2.5 düşen 5+",
                 "2.5 yükselen 3-5", "2.5 yükselen 5+"):
        g = s_.get(grup)
        if g and g[0] >= 200:
            satir.append(f"<tr><td>{e(grup.replace('MS ', 'Maç sonucu, ').replace('2.5 ', '2.5 alt/üst, '))}</td><td>{g[0]}</td>"
                         f"<td>{100 * g[4]:.0f}</td><td>{100 * g[5]:.0f}</td><td>{100 * g[6]:.0f}</td></tr>"
                         if g[5] is not None else
                         f"<tr><td>{e(grup)}</td><td>{g[0]}</td><td>{100 * g[4]:.0f}</td><td>-</td><td>{100 * g[6]:.0f}</td></tr>")
    tablo_ = ("<table><tr><th>Grup (ihtimal değişimi, puan)</th><th>Bahis</th><th>Pinnacle ilk oranla</th>"
              "<th>Bet365 ilk oranla</th><th>Kapanış oranıyla</th></tr>" + "".join(satir) + "</table>") if satir else ""
    kendi = ""
    if HAREKET_DURUM:
        kendi = "<p><small>Kendi kaydımız (sayfada gösterilen hareketler, o anki İddaa oranıyla): " + "; ".join(
            f"{y} taraf {n} bahis, %{100 * i:.0f} tuttu, 100 TL'den {100 * d:.0f} TL" for y, (n, i, d, p) in HAREKET_DURUM.items()) \
            + (". Örnek az, hüküm için en az 100 bahis bekleniyor." if min(v[0] for v in HAREKET_DURUM.values()) < 100 else ".") \
            + "</small></p>"
    return ("<section><h2>Düşene mi, yükselene mi?</h2><p><b>Kural: oranı düşen tarafı oyna, ama yalnız İddaa oranı henüz "
            "düşmemişse.</b> Oran düşüyorsa keskin piyasa o sonucun ihtimalini artırıyor demektir. İddaa geç kalırsa eski "
            "yüksek oranı yakalarsın. Oranı yükselen tarafı \u201coran büyüdü\u201d diye oynama: piyasa o tarafın ihtimalini "
            "düşürmüş demektir.</p>"
            + (f"<p><small>5 sezonluk sınama (Pinnacle'da maç öncesi oran → kapanış; 100 TL'den dönüş):</small></p>"
               f"<div style='overflow-x:auto'>{tablo_}</div>" if tablo_ else "") + kendi + "</section>")


NOBET_KLASOR = Path.home() / "KuponNobet"  # oran nöbeti (ayrı iş akışı, 15 dakikada bir) kaydı


def nobet_durumu():
    try:
        return json.loads((NOBET_KLASOR / "nobet_durum.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def nobet_aktif(simdi):
    d = nobet_durumu()
    return bool(d and d.get("ozet") and d["ozet"][-1][0] > simdi.timestamp() - 2 * 3600)


def nobet_html(simdi):
    """Oran nöbeti: İddaa'nın bütün oranları 15 dakikada bir Pinnacle'ın adil oranıyla karşılaştırılır; değerli
    oranlar telefona bildirilir. Burada: son kontrol, açık uyarılar, uyarıların maç başındaki değeri (karne) ve
    bu yolun neden seçildiğini gösteren araştırma."""
    e = html.escape
    d = nobet_durumu()
    yazi = ["<section><h2>Oran nöbeti</h2><p>Her gün 09:00-23:45 arası 15 dakikada bir İddaa'daki bütün maçların "
            "oranları (maç sonucu, çifte şans, bütün alt/üst çizgileri, takım golleri, ilk yarı, korner) Pinnacle'ın o "
            "anki adil oranıyla karşılaştırılır. İddaa'nın oranı adil oranı en az %3 geçerse telefona bildirim gelir.</p>"]
    if not d or not d.get("ozet"):
        yazi.append("<p><small>Nöbet henüz çalışmadı.</small></p>")
    else:
        s_ = d["ozet"][-1]
        yazi.append(f"<p><small>Son kontrol {datetime.fromtimestamp(s_[0], TR):%d.%m %H:%M}: İddaa ile Pinnacle'da ortak "
                    f"{s_[2]} maç, {s_[3]} oran. En iyi oran 100 TL'den {100 * s_[7]:.0f} TL; değerli (103+) {s_[10]} "
                    "oran.</small></p>")
        goz = d.get("gozlem", {})
        acik = sorted((x for x in d.get("uyarilar", []) if x.get("bas", 0) > simdi.timestamp()),
                      key=lambda x: -x.get("getiri", 0))
        if acik:
            satir = []
            for x in acik[:12]:
                g_ = goz.get(x["k"], {}).get("son")
                simdiki = (f"; son kontrolde İddaa {g_[1]:.2f}, adil {1 / g_[2]:.2f} → 100 TL'den {100 * g_[1] * g_[2]:.0f}"
                           if g_ and g_[2] else "")
                satir.append(f"<li><b>{e(x['mac'])}</b> ({datetime.fromtimestamp(x['bas'], TR):%d.%m %H:%M}): "
                             f"{e(x['ad'])}. Uyarıda İddaa {x['oran']:.2f}, adil {1 / x['p']:.2f}, 100 TL'den "
                             f"{100 * x['getiri']:.0f}{simdiki}. MBS {x.get('mbs', 1)}.</li>")
            yazi.append("<p><b>Açık uyarılar</b></p><ul>" + "".join(satir) + "</ul><p><small>MBS 1 ise tek maç "
                        "oynanır. MBS 2 ya da 3 ise yalnız başka değerli bahislerle birleştir: değersiz bahisle "
                        "birleştirmek değeri yok eder. Oynamadan önce İddaa'daki oranın aynı olduğuna bak.</small></p>")
        biten = [x for x in d.get("uyarilar", []) if "kapanis" in x]
        if biten:
            yazi.append(f"<p><small>Karne: biten {len(biten)} uyarı. Uyarı anında 100 TL'den ortalama "
                        f"{100 * statistics.mean(x['getiri'] for x in biten):.0f}; aynı İddaa oranı maç başındaki "
                        f"Pinnacle ihtimaliyle {100 * statistics.mean(x['kapanis']['getiri_uyari_orani'] for x in biten):.0f}. "
                        "İkincisi 100'ün üstündeyse uyarılar gerçekten değerli demektir.</small></p>")
    yazi.append("<details><summary><b>Neden bu yol? (araştırma, 20.12.2026)</b></summary><ul>"
                "<li>İddaa'nın gerçek oranlarıyla 2014-2025 arası 7.422 Türkiye maçında (Süper Lig ve 1. Lig) 132 bahis "
                "seçeneğinin hiçbiri uzun vadede kâr etmedi. En az kaybettirenler çok düşük oranlılar: ilk yarı 2.5 alt "
                "100 TL'den 93, 4.5 alt 92.</li><li>Oran dilimi, lig ve büyük takım (GS, FB, BJK, TS) ayrımıyla 930 alt grup "
                "denendi: 2014-2021'de kârlı görünen 15 grubun hiçbiri 2021-2025'te kârlı çıkmadı.</li><li>İddaa'nın "
                "Süper Lig oranları Pinnacle kadar isabetli. Maç başlarken İddaa oranının Pinnacle'ın adil oranını geçtiği "
                "bahis 10.458 bahiste 7 tane (%0.07).</li><li>Korner modelimiz İddaa'nın korner oranlarını yenemedi "
                "(değerli dediği bahisler 100 TL'den 80-89 döndü).</li><li><b>Açık adayı: İddaa'nın erken oranları.</b> "
                "Ekim-Aralık 2026'da saatlik kaydedilmiş İddaa oranlarında (937 maç) seçeneklerin %1.7'si bir an İddaa'nın "
                "kendi kapanıştaki adil oranını en az %3 geçti. Çoğu deplasman ya da az şanslı taraf, maça 2-3 gün kala. "
                "Değer çoğunlukla 18-57 saat açık kaldı, sonra İddaa oranı düşürdü. Nöbet bu anları Pinnacle'ın o anki "
                "oranıyla doğrulayıp yakalar; karne, uyarıların maç başında gerçekten değerli olup olmadığını "
                "ölçer.</li></ul></details></section>")
    return "".join(yazi)


def nobet_kutusu(simdi):
    """Kuponlar sekmesinin başında: oran nöbetinin hâlâ değerli görünen açık uyarıları (kısa)."""
    d = nobet_durumu() or {}
    goz = d.get("gozlem", {})
    acik = []
    for x in d.get("uyarilar", []):
        son = goz.get(x["k"], {}).get("son")
        g_ = son[1] * son[2] if son and son[2] else x["getiri"]
        if x.get("bas", 0) > simdi.timestamp() and g_ >= 1.0:
            acik.append((g_, x, son))
    if not acik:
        return ""
    e = html.escape
    acik.sort(key=lambda z: -z[0])
    return ("<section class='uyari-kutu'><h2>Oran nöbeti: değerli oran</h2><ul>"
            + "".join(f"<li><b>{e(x['mac'])}</b> ({datetime.fromtimestamp(x['bas'], TR):%d.%m %H:%M}): {e(x['ad'])}, "
                      f"İddaa {(son or [0, x['oran']])[1]:.2f}, adil oran {1 / ((son or [0, 0, x['p']])[2] or x['p']):.2f}, "
                      f"100 TL'den {100 * g_:.0f}. MBS {x.get('mbs', 1)}.</li>" for g_, x, son in acik[:5])
            + "</ul><p><small>İddaa'nın oranı Pinnacle'ın adil oranından yüksek. Oynamadan önce İddaa'daki oranın aynı "
              "olduğuna bak. Ayrıntı ve karne: Oran hareketleri sekmesi.</small></p></section>")


def hareket_sekmesi(havuz, simdi):
    """Oranı en çok değişen maçlar: İngiliz bahis şirketlerinin açılış oranı → sabahki oran → Pinnacle'da bugün ilk
    görülen → Pinnacle'ın şimdiki oranı. Büyük hareket genelde haber demektir (sakatlık, ilk 11, rotasyon); İddaa oranı
    bu hareketin gerisinde kalırsa değer çıkabilir. Altında: İddaa'da yüksek oranlı ama ihtimali makul bahisler."""
    e = html.escape
    sat = hareket_sinyalleri(havuz, simdi)
    bolum = ["<section><h2>Oranı en çok değişen maçlar</h2><p><small>Açılış ve sabah: İngiliz bahis şirketlerinin ortalaması "
             "(payı ayıklanmış). Bugün ilk ve şimdi: Pinnacle. Oran çok değiştiyse genelde bir haber vardır (sakatlık, "
             "ilk 11, rotasyon). Keskin piyasa bu yöne gittiyse ve İddaa oranı hâlâ eskiyse, 100 TL'den dönüş yükselir; "
             "100'ün altı yine kayıp demektir.</small></p></section>", hareket_kurali_html()]
    if not sat:
        bolum.append("<section><p>Şu an ihtimali 3 puandan fazla değişen maç yok.</p></section>")
    for _, m, satirlar, (fark, ad_en, ref, now) in sat[:8]:
        io_ = IDDAA.get((mac_no(m), ad_en), (None,))[0]
        yon = "arttı" if fark > 0 else "düştü"
        cumle = (f"{e(ad_en)} ihtimali %{100 * ref:.0f} → %{100 * now:.0f}: {100 * abs(fark):.0f} puan {yon} "
                 f"(oranı {'düşüyor' if fark > 0 else 'yükseliyor'}).")
        if io_:
            cumle += f" İddaa {io_:.2f} veriyor: 100 TL'den ortalama {100 * now * io_:.0f} TL."
        kararlar = []
        for ad_, _, _, _, now_, f_ in satirlar:
            if abs(f_) >= 0.03:
                k_ = hareket_karari(m, ad_, f_, now_)
                if k_:
                    kararlar.append(f"<li class='{k_[0]}-yazi'><b>{e(ad_)}:</b> {e(k_[1])}</li>")
        if kararlar:
            cumle += "<ul class='karar'>" + "".join(kararlar) + "</ul>"
        tablo_ = "".join(
            f"<tr><td>{e(ad.replace('Maç sonucu ', 'MS '))}</td>" + "".join(f"<td>{'%' + format(100 * x, '.0f') if x is not None else '-'}</td>"
                                               for x in (a1, s1, i1, n1))
            + f"<td class='{'iyi-yazi' if f_ > 0.005 else 'kotu-yazi' if f_ < -0.005 else ''}'>{100 * f_:+.0f}</td>"
            + (f"<td>{IDDAA[(mac_no(m), ad)][0]:.2f}</td>" if (mac_no(m), ad) in IDDAA else "<td>-</td>") + "</tr>"
            for ad, a1, s1, i1, n1, f_ in satirlar)
        bolum.append(f"<section class='hareket'><h2>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</h2>"
                     f"<p><small>{e(m['Date'])} {e(m['Time'])} · {e(LIGLER.get(m['Div'], m['Div']))}</small></p>"
                     f"<p>{cumle}</p><table><tr><th>Bahis</th><th>Açılış</th><th>Sabah</th><th>Bugün ilk</th><th>Şimdi</th>"
                     f"<th>Değişim</th><th>İddaa</th></tr>{tablo_}</table>"
                     f"<details><summary>Haberler</summary><p>{haber(m)}</p></details></section>")
    if KART_FIRSAT:
        n_ = KART_DURUM.get("n", 0)
        olcum = (f"Şu ana kadar {n_} maç sonuçlandı; İddaa kuralıyla (sarı 1, kırmızı 2) Alt 100 TL'den "
                 f"{100 * KART_DURUM['alt']:.0f} TL, Üst {100 * KART_DURUM['ust']:.0f} TL döndü."
                 if n_ else "Henüz sonuçlanan maç yok.")
        if KART_DURUM.get("sn"):
            olcum += (f" Sistemin seçtiği {KART_DURUM['sn']} kart bahsi %{100 * KART_DURUM['sisabet']:.0f} tuttu (beklenen "
                      f"%{100 * KART_DURUM['sp']:.0f}); seçildiği andaki İddaa oranıyla 100 TL'den {100 * KART_DURUM['sdon']:.0f} TL döndü. "
                      "İkinci sarıdan gelen kırmızının belirsiz kaldığı maçlar kaybedilmiş sayılır.")
        bolum.append("<section><h2>İddaa kart 4.5 fırsatları</h2><p><small>İddaa'nın toplam kart pazarı "
                     "(sarı 1, kırmızı 2 sayılır; oyunda olmayanların kartı sayılmaz). 20.12.2026 düzeltmesi: önceki kart "
                     "oranları yanlış pazardan, ilk yarı korner pazarından alınıyordu; gerçek kart pazarı maça göre "
                     "fiyatlanıyor, bu yüzden fırsat seyrek. Aşağıdakiler en az iki bağımsız tahmine (Pinnacle'ın kart çizgisi, ligin bu sezonki sıklığı, takımların "
                     "kart ve faul eğilimine, hakeme ve maç dengesine bakan, 5 sezonda sınanmış kart modelimiz) göre "
                     "ortalamada 100 TL'den 105+ dönmesi beklenen ve hiçbir tahminin zarar "
                     f"demediği bahisler; kuponlara da giriyor. {olcum}</small></p><table>"
                     "<tr><th>Maç</th><th>Bahis</th><th>Tahminler</th><th>İddaa</th><th>100 TL'den</th></tr>"
                     + "".join(f"<tr><td><small>{e(m['Date'][:5])} {e(m['Time'])}</small><br>{e(m['HomeTeam'])} - "
                               f"{e(m['AwayTeam'])}<br><small class='kart-neden'>{e(kart_nedeni(m, taraf))}</small></td>"
                               f"<td>Kart 4.5 {taraf}</td><td><small>"
                               + "<br>".join(f"{e(a_)} %{100 * p_:.0f}" for a_, p_ in ps.items())
                               + f"</small></td><td>{o_:.2f}</td><td><b>{100 * ev:.0f} TL</b></td></tr>"
                               for ev, m, taraf, o_, ps, _ in KART_FIRSAT[:12]) + "</table></section>")
    if KIRMIZI_FIRSAT:
        kd_ = KIRMIZI_DURUM
        olc_ = (f" Sistemin seçtiği {kd_['n']} kırmızı kart bahsi %{100 * kd_['isabet']:.0f} tuttu (beklenen %{100 * kd_['p']:.0f}); "
                f"seçildiği andaki oranla 100 TL'den {100 * kd_['don']:.0f} TL döndü." if kd_.get("n") else " Henüz sonuçlanan yok.")
        bolum.append("<section><h2>İddaa kırmızı kart fırsatları</h2><p><small>İddaa'nın 'kırmızı kart var' pazarı (sahadaki "
                     "22 oyuncudan biri kırmızı görürse tutar). Kırmızı kart sıklığı ligden lige çok değişiyor (son 5 sezonda "
                     "Portekiz %25, İspanya %22, İngiltere %10); İddaa ise oranı dar bir aralıkta tutuyor. Aşağıdakiler 5 sezonda "
                     "sınanmış kırmızı kart modelimize göre İddaa oranıyla 100 TL'den 105+ dönmesi beklenen ve ligin sıklığının "
                     "da zarar demediği bahisler. Yaklaşık 4 maçta 1 tutar: tek tek oynanınca kayıp serisi normaldir; asıl "
                     f"yeri sürpriz kupon.{olc_}</small></p><table>"
                     "<tr><th>Maç</th><th>Tahminler</th><th>İddaa</th><th>100 TL'den</th></tr>"
                     + "".join(f"<tr><td><small>{e(m['Date'][:5])} {e(m['Time'])}</small><br>{e(m['HomeTeam'])} - "
                               f"{e(m['AwayTeam'])}<br><small class='kart-neden'>{e(LIGLER.get(m['Div'], m['Div']))}</small></td><td><small>"
                               + "<br>".join(f"{e(a_)} %{100 * p_:.0f}" for a_, p_ in ps.items())
                               + f"</small></td><td>{o_:.2f}</td><td><b>{100 * ev:.0f} TL</b></td></tr>"
                               for ev, m, o_, ps in KIRMIZI_FIRSAT[:12]) + "</table></section>")
    z_ = ZAMANLAMA
    if z_.get("n", 0) >= 300:
        d_n, d_ilk, d_son = z_["degerli"]
        fark_ = d_ilk - d_son
        hukum = ("Hüküm için en az 50 değerli bahis bekleniyor." if d_n < 50 else
                 "İddaa değerli görünen bahislerin oranını sonradan düşürüyor: <b>erken oynamak</b> daha çok kazandırıyor."
                 if fark_ >= 0.01 else "İddaa değerli görünen bahislerin oranını sonradan yükseltiyor: <b>beklemek</b> daha iyi."
                 if fark_ <= -0.01 else "Erken ya da geç oynamak arasında belirgin fark yok.")
        kart_ = (f" Kart Alt oranları ilk görüldüğü andan maça kadar ortalama %{100 * (z_['kart'][1] - 1):+.1f} değişti "
                 f"({z_['kart'][0]} maç)." if "kart" in z_ and z_["kart"][0] >= 30 else "")
        bolum.append(f"<section><h2>Ne zaman oynamalı?</h2><p><small>Maçı bitmiş {z_['n']} İddaa bahsinde oran, İddaa'da ilk "
                     f"görüldüğü andan maç başlayana kadar %{100 * z_['degisen']:.0f} oranında değişti (ortalama "
                     f"%{100 * (z_['ort'] - 1):+.1f}). İlk anda en cömert görünen {d_n} bahis 100 TL'den ilk oranla "
                     f"{100 * d_ilk:.1f} TL, maç öncesi son oranla {100 * d_son:.1f} TL döndürüyordu. {hukum}{kart_}</small></p></section>")
    # değer tarayıcı: İddaa'da oranı yüksek (1.60+) ama ihtimali makul (%40+) bahisler, beklenen dönüşe göre
    tar = []
    for m, sec in havuz:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if bas <= simdi:
            continue
        for s in sec:
            x = IDDAA.get((mac_no(m), s[0]))
            if not x or x[0] < 1.6 or s[2] < 0.4 or s[5] in (3, 4) and (mac_no(m), s[0]) not in KESKIN_P:
                continue
            tar.append((s[2] * x[0], m, s, x[0], x[1], (mac_no(m), s[0]) in KESKIN_P))
    tar.sort(key=lambda z: -z[0])
    if tar:
        bolum.append("<section><h2>Yüksek oranlı, ihtimali makul İddaa bahisleri</h2><p><small>İddaa oranı 1.60 ve üstü, "
                     "tutma ihtimali %40 ve üstü olanlar arasında 100 TL'den en çok geri dönmesi beklenenler. İhtimal "
                     "Pinnacle'dan (yoksa Pinnacle'a uydurulmuş skor modelinden). 100'ün altı uzun vadede kayıptır; "
                     "100'ün üstü nadirdir ve genelde İddaa'nın oranı geç güncellediği anlardır.</small></p><table>"
                     "<tr><th>Maç</th><th>Bahis</th><th>İhtimal</th><th>İddaa</th><th>100 TL'den</th></tr>"
                     + "".join(f"<tr><td><small>{e(m['Date'][:5])} {e(m['Time'])}</small><br>{e(m['HomeTeam'])} - "
                               f"{e(m['AwayTeam'])}</td><td>{e(s[0])}{'' if kes else ' <small>(model)</small>'}"
                               f"{f' <small>MBS {mbs}</small>' if mbs and mbs > 1 else ''}</td><td>%{100 * s[2]:.0f}</td>"
                               f"<td>{o:.2f}</td><td><b>{100 * ev:.0f} TL</b></td></tr>"
                               for ev, m, s, o, mbs, kes in tar[:12]) + "</table></section>")
    return "".join(bolum)


def bahis_kosulu(ad):
    """Bahsin skora bağlı tutma koşulu; kart, korner, şut için None."""
    return next((k for isim, k in TUREV + [(i, k) for _, _, liste in BAHISLER for i, _, k in liste]
                 if isim == ad), None)


def gecmis_destegi(detay, m, s):
    """(tuttuğu maç, toplam maç): ev sahibinin iç saha ve deplasman takımının dış saha maçlarında."""
    kosul = bahis_kosulu(s[0])
    return gecmis_sayisi(detay, m, kosul) if kosul else (0, 0)


def destekli(detay, m, s):
    """Rakip gücünü hesaba katan model (oranlı bahis) ya da sezon sayıları (tahmini) aynı yönde mi?"""
    if not s[7]:
        return s[8] >= s[2] - 0.04
    tutan, mac = gecmis_destegi(detay, m, s)
    return onayli(s) if mac < 6 else tutan / mac >= s[2] - 0.05


def eslesme_yazisi(detay, m):
    """İki takımın rakip gücüne göre sırası ve benzer güçteki rakiplere karşı yaptıkları."""
    g = detay.guc(m["Div"])
    if not g:
        return []
    _, _, hucum, savunma = g
    n = len(hucum)
    h_sira = sorted(hucum, key=lambda t: -hucum[t])
    s_sira = sorted(savunma, key=lambda t: savunma[t])
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    if ev not in hucum or dep not in hucum:
        return []
    yazi = [f"{t}: hücum gücü {n} takım içinde {h_sira.index(t) + 1}., savunma gücü {s_sira.index(t) + 1}."
            for t in (ev, dep)]
    for takim, rakip in ((ev, dep), (dep, ev)):
        # benzer = savunma sırası rakibe ±2 yakın takımlar (eskiden ligin üçte biri: Real Madrid'e 6. sıradaki benzerdi)
        r_ = s_sira.index(rakip)
        benzer = {t for i, t in enumerate(s_sira) if abs(i - r_) <= 2 and t != takim}
        atilan = [i if h == takim else j for h, a, i, j, *_ in detay.lig_maclari[m["Div"]]
                  if (h == takim and a in benzer) or (a == takim and h in benzer)]
        if len(atilan) >= 2:
            yazi.append(f"{takim}, savunma gücü {rakip} ile benzer takımlara ({', '.join(sorted(benzer - {rakip})[:4])}) "
                        f"karşı {len(atilan)} maçta maç başına {sum(atilan) / len(atilan):.1f} gol attı.")
        else:
            yazi.append(f"{takim} bu sezon savunması {rakip} kadar güçlü bir takımla neredeyse hiç oynamadı; bu kıyas "
                        "yapılamıyor.")
    return yazi


def en_mantiklilar(detay, m, secenekler):
    """Tüm seçenekler aynı ölçüyle: oran 1.40-2.20, geçmiş destekliyor, beklenen kayıp en düşük."""
    v = [s for s in secenekler if 1.40 <= s[1] <= 2.20 and destekli(detay, m, s) and not mantik_kontrolu(detay, m, s)[0]]
    return sorted(v, key=lambda s: (-round(s[2] * s[1], 2), -s[2]))


# hava durumu için ev sahibinin şehri
SEHIRLER = dict(x.split("=") for x in (
    "Alanyaspor=Alanya|Amedspor=Diyarbakır|Besiktas=Istanbul|Erzurumspor=Erzurum|Eyüpspor=Istanbul|"
    "Fenerbahçe=Istanbul|Galatasaray=Istanbul|Gaziantep=Gaziantep|Gençlerbirligi=Ankara|Göztepe=Izmir|"
    "Istanbul Basaksehir=Istanbul|Kasimpasa=Istanbul|Kocaelispor=Izmit|Konyaspor=Konya|Samsunspor=Samsun|"
    "Trabzonspor=Trabzon|Çaykur Rizespor=Rize|Çorum=Çorum|"
    "Arsenal=London|Aston Villa=Birmingham|Bournemouth=Bournemouth|Brentford=London|Brighton=Brighton|"
    "Chelsea=London|Coventry=Coventry|Crystal Palace=London|Everton=Liverpool|Fulham=London|Hull=Hull|"
    "Ipswich=Ipswich|Leeds=Leeds|Liverpool=Liverpool|Man City=Manchester|Man Utd=Manchester|"
    "Newcastle=Newcastle upon Tyne|Nott'm Forest=Nottingham|Spurs=London|Sunderland=Sunderland|"
    "Athletic Club=Bilbao|Atlético de Madrid=Madrid|CA Osasuna=Pamplona|Celta=Vigo|Deportivo Alavés=Vitoria-Gasteiz|"
    "Elche CF=Elche|FC Barcelona=Barcelona|Getafe CF=Getafe|Levante UD=Valencia|Málaga CF=Málaga|"
    "R. Racing Club=Santander|RC Deportivo=A Coruña|RCD Espanyol de Barcelona=Barcelona|Rayo Vallecano=Madrid|"
    "Real Betis=Sevilla|Real Madrid=Madrid|Real Sociedad=San Sebastián|Sevilla FC=Sevilla|Valencia CF=Valencia|"
    "Villarreal CF=Villarreal|"
    "Atalanta=Bergamo|Bologna=Bologna|Cagliari=Cagliari|Como=Como|Fiorentina=Florence|Frosinone=Frosinone|"
    "Genoa=Genoa|Internazionale=Milan|Juventus=Turin|Lazio=Rome|Lecce=Lecce|Milan=Milan|Monza=Monza|"
    "Napoli=Naples|Parma=Parma|Roma=Rome|Sassuolo=Reggio Emilia|Torino=Turin|Udinese=Udine|Venezia=Venice|"
    "1. FC Köln=Cologne|1. FC Union Berlin=Berlin|1. FSV Mainz 05=Mainz|Bayer 04 Leverkusen=Leverkusen|"
    "Borussia Dortmund=Dortmund|Borussia Mönchengladbach=Mönchengladbach|Eintracht Frankfurt=Frankfurt am Main|"
    "FC Augsburg=Augsburg|FC Bayern München=Munich|FC Schalke 04=Gelsenkirchen|Hamburger SV=Hamburg|"
    "RB Leipzig=Leipzig|SC Freiburg=Freiburg im Breisgau|SC Paderborn 07=Paderborn|SV 07 Elversberg=Neunkirchen|"
    "SV Werder Bremen=Bremen|TSG Hoffenheim=Sinsheim|VfB Stuttgart=Stuttgart|"
    "AJ Auxerre=Auxerre|AS Monaco=Monaco|Angers SCO=Angers|ESTAC Troyes=Troyes|FC Lorient=Lorient|"
    "Havre Athletic Club=Le Havre|LOSC Lille=Lille|Le Mans FC=Le Mans|OGC Nice=Nice|Olympique Lyonnais=Lyon|"
    "Olympique de Marseille=Marseille|Paris FC=Paris|Paris Saint-Germain=Paris|RC Lens=Lens|"
    "RC Strasbourg Alsace=Strasbourg|Stade Brestois 29=Brest|Stade Rennais FC=Rennes|Toulouse FC=Toulouse"
).split("|"))


def getir_json(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "kupon-uygulamasi/1.0"})
    with urllib.request.urlopen(istek, timeout=10) as r:
        return json.loads(r.read())


def hava_durumu(havuz):
    """Maç saatindeki hava tahmini (Open-Meteo, ücretsiz, anahtarsız). m["hava"] alanına yazar."""
    def konum_(t):  # Avrupa maçlarında UEFA'nın verdiği stadyum konumu
        if t in UEFA_KONUM:
            return UEFA_KONUM[t]
        aday = [k_ for k_ in UEFA_KONUM if _ayni_takim(t, k_)]
        return UEFA_KONUM[aday[0]] if len(aday) == 1 else None
    for m, _ in havuz:
        if m["HomeTeam"] not in SEHIRLER and m["Div"] in AVRUPA and (kn := konum_(m["HomeTeam"])):
            SEHIRLER[m["HomeTeam"]] = f"@{kn[0]:.4f},{kn[1]:.4f}"
    sehirler = {SEHIRLER[m["HomeTeam"]] for m, _ in havuz if m["HomeTeam"] in SEHIRLER}

    def tahmin(sehir):
        if sehir.startswith("@"):  # doğrudan konum (stadyum)
            enlem, boylam = sehir[1:].split(",")
            yer = {"latitude": enlem, "longitude": boylam}
        else:
            yer = getir_json("https://geocoding-api.open-meteo.com/v1/search?count=1&name="
                             + urllib.parse.quote(sehir))["results"][0]
        return sehir, getir_json(
            f"https://api.open-meteo.com/v1/forecast?latitude={yer['latitude']}&longitude={yer['longitude']}"
            "&hourly=temperature_2m,precipitation_probability,wind_speed_10m&timezone=Europe%2FIstanbul"
            "&forecast_days=16")["hourly"]

    # 20.12: sık çalışma yüzünden Open-Meteo "429 Too Many Requests" verdi: şehir başına 3 saat önbellek, sırayla
    # ve az istekle; alınamayan şehirde son kayıt (24 saate kadar) kullanılır, sayfaya uyarı yazılmaz
    dosya = veri_klasoru() / "hava.json"
    try:
        onb = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        onb = {}
    bulunan, hata = {}, None
    simdi_ = time.time()
    istenecek = [x for x in sehirler if not (x in onb and simdi_ - onb[x]["t"] < 3 * 3600)]
    for x in sehirler:
        if x in onb and x not in istenecek:
            bulunan[x] = onb[x]["v"]
    with ThreadPoolExecutor(2) as h:
        for x, is_ in [(x, h.submit(tahmin, x)) for x in istenecek]:
            try:
                sehir, veri = is_.result()
                bulunan[sehir] = veri
                onb[sehir] = {"t": simdi_, "v": veri}
            except Exception as hata_:
                hata = hata_
                if x in onb and simdi_ - onb[x]["t"] < 86400:
                    bulunan[x] = onb[x]["v"]
    try:
        dosya.write_text(json.dumps({k: v for k, v in onb.items() if simdi_ - v["t"] < 2 * 86400}), encoding="utf-8")
    except OSError:
        pass
    if hata:
        print(f"Hava durumu: {len(istenecek)} şehir istendi, hata: {hata}; {len(bulunan)}/{len(sehirler)} şehrin tahmini var")
    for m, _ in havuz:
        v = bulunan.get(SEHIRLER.get(m["HomeTeam"]))
        if not v:
            continue
        saat = f"{tarih(m['Date']):%Y-%m-%d}T{m['Time'][:2]}:00"
        if saat not in v["time"]:
            continue
        i = v["time"].index(saat)
        derece, yagis, ruzgar = (v[k][i] for k in ("temperature_2m", "precipitation_probability", "wind_speed_10m"))
        if derece is None or ruzgar is None:
            continue
        yazi = f"{derece:.0f}°C, rüzgâr {ruzgar:.0f} km/s"
        if yagis is not None:
            yazi += f", yağış ihtimali %{yagis:.0f}"
        if ruzgar >= 35 or (yagis or 0) >= 70:
            yazi += " (zorlu hava, gol ve korner bahislerinde dikkat)"
        m["hava"] = yazi


# ---- TFF resmi sitesi: Süper Lig hakemleri ve kadroları ----
TFF = "https://www.tff.org/Default.aspx?pageID="
TFF_TAKIMLAR = ("kasimpasa", "fenerbahce", "amed", "goztepe", "konyaspor", "eyupspor", "basaksehir", "erzurum",
                "galatasaray", "alanyaspor", "genclerbirligi", "corum", "samsunspor", "gaziantep", "besiktas",
                "rizespor", "trabzonspor", "kocaelispor")


def sade(ad):
    """Farklı yazımlardaki takım adını tek anahtara indirir."""
    x = ad.replace("İ", "i").replace("I", "i").lower().replace("ı", "i")
    x = "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c))
    return next((t for t in TFF_TAKIMLAR if t in x), x)


def tff_al(sayfa):
    istek = urllib.request.Request(TFF + sayfa, headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
    with urllib.request.urlopen(istek, timeout=20) as r:
        return r.read().decode("windows-1254", "replace")


def tff_mac(h):
    """Maç sayfasından hakem, takımlar, ilk 11 ve kartlar."""
    ara = lambda desen: re.findall(desen, h)
    takim = {n: html.unescape(a).strip() for n, a in ara(r'_lnkTakim([12])"[^>]*>([^<]+)<')}
    if len(takim) != 2:
        return None
    skor = dict(ara(r'_lblTakim([12])Skor"[^>]*>\s*(\d+)\s*<'))
    if len(skor) != 2:  # TFF (Aralık 2026) deplasman skorunun alan adını değiştirdi (Label12): sıradaki iki skor kutusu
        sayi_ = ara(r'class="MacDetaySayi">\s*<span[^>]*>\s*(\d+)\s*<')
        if len(sayi_) >= 2:
            skor = {"1": sayi_[0], "2": sayi_[1]}
    tarih_ = ara(r'_lblTarih"[^>]*>([\d.]+)')
    hakem = ara(r'_lnkHakem"[^>]*>([^<(]+?)\s*\(Hakem\)<')
    ilk11 = {n: [html.unescape(a).strip() for m, a in
                 ara(r'grdTakim([12])_rptKadrolar_ctl\d+_lnkOyuncu"[^>]*>([^<]*)<') if m == n] for n in "12"}
    kart = ara(r'alt="([^"]*Kart[^"]*)"[^>]*/>(?:&nbsp;|\s)*<a id="[^"]*grdTakim([12])_rptKartlar')
    oyuncu = lambda bolum, etiket: [[html.unescape(a).strip() for m, a in
                                    ara(rf'grdTakim([12])_rpt{bolum}_ctl\d+_{etiket}"[^>]*>([^<]*)<') if m == n]
                                   for n in "12"]
    # "(K)" kendi kalesine gol: golcü sayılmaz
    goller = [[x.split(",")[0].strip() for x in yan if not x.rstrip().endswith("(K)")]
              for yan in oyuncu("Goller", "lblGol")]
    return {"goller": goller, "kartlar": oyuncu("Kartlar", "lblKart"), "ev": sade(takim["1"]), "dep": sade(takim["2"]), "tarih": tarih_[0] if tarih_ else "",
            "hakem": html.unescape(hakem[0]).strip() if hakem else "",
            "gol": [int(skor["1"]), int(skor["2"])] if len(skor) == 2 else None,
            "ilk11": [ilk11["1"], ilk11["2"]],
            "sari": sum(k == "Sarı Kart" for k, _ in kart), "kirmizi": sum(k != "Sarı Kart" for k, _ in kart)}


def tff_topla(al=tff_al, dizin=None):
    """(oynanan maçlar, bu haftanın maçları). Oynanan maç sayfaları bir kez indirilip saklanır."""
    dosya = (dizin or veri_klasoru()) / "tff.json"
    try:
        saklanan = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        saklanan = {}
    fikstur_ = al("198")
    oynanan = set(re.findall(r'(?i)macId=(\d+)"[^>]*>\s*\d+ - \d+\s*</a>', fikstur_))
    hafta = list(dict.fromkeys(re.findall(r'href="Default\.aspx\?pageId=29&(?:amp;)?macId=(\d+)"', fikstur_)))
    if not oynanan and not hafta:
        raise ValueError("fikstür sayfası tanınamadı")

    def indir_mac(no):
        try:
            return no, tff_mac(al(f"29&macId={no}"))
        except Exception:
            return no, None

    eksik = sorted(no for no in oynanan if "goller" not in saklanan.get(no, {}))
    with ThreadPoolExecutor(4) as h:
        for no, v in h.map(indir_mac, eksik):
            if v and v["gol"] and v["hakem"]:
                saklanan[no] = v
        gelecek_ = [v for _, v in h.map(indir_mac, hafta) if v]
    try:
        dosya.write_text(json.dumps(saklanan, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return list(saklanan.values()), gelecek_


def golcusuz_notu(ad, takim, oynanan, lig_maclari, resmi11):
    """Takımın en golcüsü ilk 11'de yokken ve varken korner/gol ortalaması (bu sezon)."""
    oyn = [x for x in oynanan if takim in (x["ev"], x["dep"]) and "goller" in x]
    yan = lambda x: 0 if x["ev"] == takim else 1
    say = Counter(o for x in oyn for o in x["goller"][yan(x)])
    if not say or say.most_common(1)[0][1] < 3:
        return []
    golcu, gol = say.most_common(1)[0]
    gruplar = {True: [], False: []}
    for x in oyn:
        try:
            g = datetime.strptime(x["tarih"], "%d.%m.%Y").date()
        except ValueError:
            continue
        for m in lig_maclari:
            ev = sade(m["HomeTeam"]) == takim
            if not (ev or sade(m["AwayTeam"]) == takim) or abs((tarih(m["Date"]) - g).days) > 1:
                continue
            korner, atilan = sayi(m.get("HC" if ev else "AC")), sayi(m.get("FTHG" if ev else "FTAG"))
            if korner is not None and atilan is not None:
                gruplar[golcu in x["ilk11"][yan(x)]].append((korner, atilan))
            break
    notlar = []
    if resmi11 and golcu not in resmi11:
        notlar.append(f"DİKKAT: {ad} takımının en golcüsü {golcu} ({gol} gol) açıklanan ilk 11'de yok.")
    yok, var = gruplar[False], gruplar[True]
    if len(yok) >= 3 and len(var) >= 3:
        ort = lambda v, k: sum(x[k] for x in v) / len(v)
        notlar.append(f"{ad}: {golcu} ilk 11'de yokken ({len(yok)} maç) ortalama {ort(yok, 0):.1f} korner, "
                      f"{ort(yok, 1):.1f} gol; varken ({len(var)} maç) {ort(var, 0):.1f} korner, {ort(var, 1):.1f} gol. "
                      "Örnek az, rakip farkı da etkiler; yüzdeye katılmadı.")
    return notlar


HAKEM_ON = 15
TFF_KAYIT = []  # Süper Lig'in oynanmış maçları (hakem, sarı kart): Avrupa'daki Türk hakemleri için de kullanılır


def tff_ekle(havuz, detay, al=tff_al, dizin=None):
    """Süper Lig maçlarına resmi hakem ve kadro notlarını ekler."""
    maclar = [m for m, _ in havuz if m["Div"] == "T1"]
    if not maclar:
        return
    try:
        oynanan, hafta = tff_topla(al, dizin)
    except Exception as h:
        UYARILAR.append(f"TFF sitesinden hakem ve kadro bilgisi alınamadı: {h}")
        print(f"TFF alınamadı: {type(h).__name__}: {h}")
        return
    gun = lambda v: datetime.strptime(v["tarih"], "%d.%m.%Y").date() if v["tarih"] else date.min
    oynanan.sort(key=gun)
    print(f"TFF: {len(oynanan)} oynanmış maç (hakem ve kart), bu haftanın {len(hafta)} maçından "
          f"{sum(1 for v in hafta if v.get('hakem'))} tanesinin hakemi açıklanmış")
    TFF_KAYIT[:] = [{"tarih": gun(v), "ev": v["ev"], "dep": v["dep"], "hakem": v["hakem"], "sari": v["sari"],
                     "oynandi": True, "kaynak": "TFF"} for v in oynanan if v.get("hakem") and v["tarih"]]
    lig_sari = sum(v["sari"] for v in oynanan) / max(1, len(oynanan))
    # Az maçta 1'e yaklaşan hakem katsayısı (15 maçlık ön değer; 85 maçta sınandı)
    carpan = lambda v: (sum(x["sari"] for x in v) + HAKEM_ON * lig_sari) / ((len(v) + HAKEM_ON) * lig_sari)
    if detay and lig_sari:
        gruplar = {}
        for x in oynanan:
            gruplar.setdefault(x["hakem"], []).append(x)
        detay.hakemler = sorted(
            ((h, len(v), sum(x["sari"] for x in v) / len(v), sum(x["kirmizi"] for x in v) / len(v),
              sum(sum(x["gol"]) for x in v) / len(v), carpan(v)) for h, v in gruplar.items() if h),
            key=lambda x: -x[2])
        detay.lig_sari = lig_sari
    for m in maclar:
        anahtar = (sade(m["HomeTeam"]), sade(m["AwayTeam"]))
        bu = next((v for v in hafta if (v["ev"], v["dep"]) == anahtar
                   and abs((gun(v) - tarih(m["Date"])).days) <= 2), None)
        notlar = []
        hakem = bu and bu["hakem"]
        if hakem:
            v = [x for x in oynanan if x["hakem"] == hakem]
            m["hakem"] = hakem
            if v and lig_sari:
                m["hakem_carpan"] = carpan(v)
            yazi = f"Hakem (TFF): {hakem}."
            if v:
                sari, kirmizi = (sum(x[k] for x in v) / len(v) for k in ("sari", "kirmizi"))
                yazi += (f" Bu sezon yönettiği {len(v)} Süper Lig maçında maç başına {sari:.1f} sarı "
                         f"(lig ortalaması {lig_sari:.1f}), {kirmizi:.2f} kırmızı kart, "
                         f"{sum(sum(x['gol']) for x in v) / len(v):.1f} gol.")
            notlar.append(yazi)
        else:
            notlar.append("Hakem (TFF): henüz açıklanmadı.")
        for i, (ad, takim) in enumerate(zip((m["HomeTeam"], m["AwayTeam"]), anahtar)):
            if bu and len(bu["ilk11"][i]) == 11:
                notlar.append(f"{ad} ilk 11 (TFF, açıklandı): " + ", ".join(bu["ilk11"][i]) + ".")
            son = [x["ilk11"][0 if x["ev"] == takim else 1] for x in oynanan if takim in (x["ev"], x["dep"])][-5:]
            if not son:
                continue
            aciklandi = bu and len(bu["ilk11"][i]) == 11
            say = {}
            for sira, on_bir in enumerate(son):
                for o in on_bir:
                    say[o] = say.get(o, 0) + 1 + sira / 100  # eşitlikte yeni maç öne
            en = sorted(say, key=lambda o: -say[o])[:11]
            if not aciklandi:
                notlar.append(f"{ad} muhtemel ilk 11 (TFF kayıtları, son {len(son)} maçta en çok başlayanlar; "
                          "sakatlık bilgisi içermez): " + ", ".join(en) + ".")
            yan = lambda x: 0 if x["ev"] == takim else 1
            oyn = [x for x in oynanan if takim in (x["ev"], x["dep"]) and "goller" in x]
            for alan, baslik, birim in (("goller", "golcüleri", "gol"), ("kartlar", "en çok kart görenleri", "kart")):
                say = Counter(o for x in oyn for o in x[alan][yan(x)])
                if say:
                    notlar.append(f"{ad} {baslik} (TFF, bu sezon): "
                                  + ", ".join(f"{o} {n} {birim}" for o, n in say.most_common(4)) + ".")
            notlar += golcusuz_notu(ad, takim, oynanan, detay.tum.get("T1", []) if detay else [],
                                    bu["ilk11"][i] if bu and len(bu["ilk11"][i]) == 11 else None)
        m["tff"] = notlar


# ---- Diğer liglerin hakemleri ----
# İngiltere ve İskoçya: football-data.co.uk (anahtarsız; sonuçlarda ve fikstürde hakem yazılı, kartlar da var)
# İspanya, İtalya, Almanya, Fransa, Hollanda, Portekiz: football-data.org (ücretsiz anahtar: fd.txt / FD_ANAHTAR);
#   kartlar bizim maç verimizden aynı gün ve aynı takımlarla eşlenir
# Avrupa kupaları: UEFA'nın resmi maç servisi (anahtarsız): açıklanan hakem; kart eğilimi ligdeki maçlarından
FDCO = "https://www.football-data.co.uk"
FDCO_LIG = ("E0", "E1", "E2", "E3", "SC0")
FDORG = "https://api.football-data.org/v4/competitions/{}/matches?season={}"
FDORG_LIG = {"SP1": "PD", "I1": "SA", "D1": "BL1", "F1": "FL1", "N1": "DED", "P1": "PPL"}
UEFA_MAC = ("https://match.uefa.com/v5/matches?competitionId={}&seasonYear={}&fromDate={}&toDate={}"
            "&order=ASC&offset=0&limit=100")
UEFA_KOD = {"UCL": 1, "UEL": 14, "UECL": 2019}
UEFA_YAKIN = {}  # Avrupa kupası -> yaklaşan maçlar (UEFA maç numarasıyla; resmi ilk 11 için)
HAKEM_BILGI = {"hata": [], "sinama": {}, "kaynak": Counter(), "anahtar": None}


def fd_anahtari():
    """football-data.org ücretsiz anahtarı: football-data.org/client/register adresinden e-postayla gelir."""
    dosya = veri_klasoru() / "fd.txt"
    try:
        return dosya.read_text(encoding="utf-8").strip() if dosya.exists() else ""
    except Exception:
        return ""


def hakem_anahtari(ad):
    """“M Oliver” ile “Michael Oliver” aynı hakem sayılır: adın baş harfi + soyadı."""
    s = unicodedata.normalize("NFKD", str(ad).translate(_ELO_HARF).replace("ı", "i").replace("İ", "I"))
    w = re.findall(r"[a-z]+", s.encode("ascii", "ignore").decode().lower())
    return f"{w[0][0]} {w[-1]}" if len(w) >= 2 else (w[0] if w else "")


def _ayni_takim(a, b, kesin=False):
    """İki kaynağın takım adı aynı takımı mı gösteriyor: sade anahtar aynı ya da birinin sözcükleri ötekinde var
    (ör. “RC Celta de Vigo” / “Celta”). “Atlético de Madrid” / “Real Madrid” gibi yalnız şehir adı ortak olanlar aynı
    sayılmaz. kesin: yalnız sade anahtar aynıysa."""
    ka, kb = ad_anahtari(a, True), ad_anahtari(b, True)
    if ka == kb:
        return True
    if kesin:
        return False
    wa, wb = set(ka.split()), set(kb.split())
    kucuk, buyuk = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    return kucuk <= buyuk and any(len(w) >= 4 and w not in _GENEL for w in kucuk)


def _mac_bul(adaylar, ev, dep, g, al):
    """Aynı ligde aynı maçın öteki kaynaktaki kaydı: önce aynı gün (±1) iki takımı da tutan; yoksa yalnız bir takımı
    tutan tek kayıt (bir takım ±1 gün içinde ligde iki maç oynamaz; ör. “R. Racing Club” / “Real Racing Club de
    Santander” gibi adı hiç benzemeyen taraf için)."""
    yakin = [x for x in adaylar if al(x)[0] and abs((al(x)[0] - g).days) <= 1]
    iki = [x for x in yakin if _ayni_takim(al(x)[1], ev) and _ayni_takim(al(x)[2], dep)]
    if iki:
        return max(iki, key=lambda x: (_ayni_takim(al(x)[1], ev, True) + _ayni_takim(al(x)[2], dep, True),
                                       -abs((al(x)[0] - g).days)))
    tek = [x for x in yakin if _ayni_takim(al(x)[1], ev, True) or _ayni_takim(al(x)[2], dep, True)]
    return tek[0] if len(tek) == 1 else None


def _hakem_indir(url, klasor, dosya, baslik=None):
    if klasor:
        return (Path(klasor) / dosya).read_bytes()
    istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)",
                                                 **(baslik or {})})
    with urllib.request.urlopen(istek, timeout=30) as r:
        return r.read()


_FD_YANIT = {}


def _fd_json(yarisma, kod, anahtar, klasor):
    """football-data.org'dan bir yarışmanın bu sezonki bütün maçları (bir çalışmada bir kez istenir)."""
    url = FDORG.format(yarisma, 2000 + int(kod[:2]))
    if url not in _FD_YANIT:
        _FD_YANIT[url] = json.loads(_hakem_indir(url, klasor, f"fdorg_{yarisma}.json", {"X-Auth-Token": anahtar}))
    return _FD_YANIT[url]


def _fd_kayitlari(j):
    v = []
    for x in j.get("matches") or []:
        ad = next((r.get("name") for r in x.get("referees") or []
                   if r.get("type") == "REFEREE" and r.get("name")), None)
        try:
            g = date.fromisoformat(str(x.get("utcDate") or "")[:10])
        except ValueError:
            continue
        if ad:
            v.append({"tarih": g, "ev": (x.get("homeTeam") or {}).get("name") or "",
                      "dep": (x.get("awayTeam") or {}).get("name") or "", "hakem": ad, "sari": None,
                      "oynandi": x.get("status") == "FINISHED", "kaynak": "football-data.org"})
    return v


def _kart_ekle(v, rs):
    """Sarı kartı yazmayan kaynağın oynanmış maçlarına kartı bizim maç verimizden (aynı gün ±1, aynı takımlar) ekler."""
    gun = {}
    for r in rs or []:
        if tarih(r["Date"]):
            gun.setdefault(tarih(r["Date"]), []).append(r)
    al = lambda r: (tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"])
    for k in v:
        if not k["oynandi"] or k["sari"] is not None:
            continue
        r = _mac_bul([r for d in (-1, 0, 1) for r in gun.get(k["tarih"] + timedelta(days=d), [])],
                     k["ev"], k["dep"], k["tarih"], al)
        if r and sayi(r.get("HY")) is not None and sayi(r.get("AY")) is not None:
            k["sari"] = sayi(r["HY"]) + sayi(r["AY"])
    return v


def fd_denetle(anahtar, kod, ham, klasor=None):
    """Anahtarı ve ücretsiz pakette hakem bilgisinin gelip gelmediğini dener; hakemli maçlara kartı bizim veriden
    ekleyip o ligde hakem etkisi sınamasını da yapar (o gün o ligde maç olmasa da)."""
    lig = next((l for l in FDORG_LIG if l in ham), "SP1")
    try:
        j = _fd_json(FDORG_LIG[lig], kod, anahtar, klasor)
    except Exception as h:
        return f"çalışmıyor ({str(h)[:150]})"
    maclar = j.get("matches") or []
    biten = sum(1 for x in maclar if x.get("status") == "FINISHED")
    v = _fd_kayitlari(j)
    try:
        rs = ham.get(lig) or sonuclar(lig, kod, klasor, 2)
    except Exception:
        rs = []
    _kart_ekle(v, rs)
    oyn = [k for k in v if k["oynandi"]]
    kartli = [k for k in oyn if k["sari"] is not None]
    yakin = sorted((x for x in maclar if x.get("status") in ("TIMED", "SCHEDULED")), key=lambda x: x.get("utcDate") or "")[:10]
    yakin_h = sum(1 for x in yakin if any(r.get("type") == "REFEREE" and r.get("name") for r in x.get("referees") or []))
    yazi = (f"çalışıyor; {LIGLER[lig]} bu sezon {len(maclar)} maç, oynanan {biten} maçın {len(oyn)} tanesinde hakem "
            f"yazılı, {len(kartli)} tanesi bizim veriyle eşlenip kartı bulundu; sıradaki {len(yakin)} maçın {yakin_h} "
            f"tanesinin hakemi açıklanmış")
    ort = hakem_ortalamalari({lig: v}, {lig: rs})
    f, n = hakem_sinamasi({lig: v}, ort).get(lig, (0.0, 0))
    if n:
        yazi += f"; hakem etkisi sınaması {f / n:+.3f}/maç ({n} maç, + iyi)"
    return yazi


def _csv_coz(b):
    for kod_ in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return list(csv.DictReader(io.StringIO(b.decode(kod_))))
        except UnicodeDecodeError:
            continue
    return []


def _lojistik(xs, ys):
    a, b = 0.0, 0.0
    for _ in range(30):
        g0 = g1 = h00 = h01 = h11 = 0.0
        for x, y in zip(xs, ys):
            p = 1 / (1 + math.exp(-max(-30, min(30, a + b * x))))
            d, w = p - y, p * (1 - p)
            g0 += d; g1 += d * x; h00 += w; h01 += w * x; h11 += w * x * x
        det = h00 * h11 - h01 * h01
        if det <= 1e-12:
            break
        da, db = (h11 * g0 - h01 * g1) / det, (h00 * g1 - h01 * g0) / det
        a, b = a - da, b - db
        if abs(da) + abs(db) < 1e-7:
            break
    return a, b


def _lojistik_cok(X, y, ceza=1e-3):
    """Çok değişkenli lojistik bağlanım (Newton, hafif L2)."""
    d = len(X[0])
    w = [0.0] * d
    for _ in range(40):
        g = [0.0] * d
        H = [[0.0] * d for _ in range(d)]
        for x, t in zip(X, y):
            p = 1 / (1 + math.exp(-max(-30, min(30, sum(a * b for a, b in zip(w, x))))))
            e, v = p - t, p * (1 - p)
            for i in range(d):
                g[i] += e * x[i]
                xi = v * x[i]
                Hi = H[i]
                for j in range(i, d):
                    Hi[j] += xi * x[j]
        n = len(X)
        for i in range(d):
            g[i] = g[i] / n + (ceza * w[i] if i else 0)
            for j in range(i, d):
                H[i][j] /= n
                H[j][i] = H[i][j]
            H[i][i] += ceza if i else 1e-9
        A = [H[i][:] + [g[i]] for i in range(d)]  # Gauss eleme ile H·adım = g
        for i in range(d):
            piv = max(range(i, d), key=lambda r: abs(A[r][i]))
            A[i], A[piv] = A[piv], A[i]
            if abs(A[i][i]) < 1e-12:
                return w
            for r in range(d):
                if r != i:
                    f = A[r][i] / A[i][i]
                    for c in range(i, d + 1):
                        A[r][c] -= f * A[i][c]
        adim = [A[i][d] / A[i][i] for i in range(d)]
        w = [a - b for a, b in zip(w, adim)]
        if sum(abs(a) for a in adim) < 1e-8:
            break
    return w


def _kor_cikti(x, y, k, n):
    """Bir maçın (ilk yarı ev x, dep y; ikinci yarı ev k, dep n) hangi İddaa seçeneklerini tutturduğu."""
    h, a = x + k, y + n
    s = lambda p, q: "1" if p > q else "X" if p == q else "2"
    kg = h > 0 and a > 0
    o = [f"İY/MS {s(x, y)}/{s(h, a)}", f"İY {s(x, y)}", f"2Y {s(k, n)}", f"MS {s(h, a)}",
         "En çok gol " + ("İY" if x + y > k + n else "2Y" if k + n > x + y else "eşit"),
         f"İY {s(x, y)} ve İY KG {'Var' if x and y else 'Yok'}", f"MS {s(h, a)} ve KG {'Var' if kg else 'Yok'}",
         "Gol aralığı " + ("0-1" if h + a < 2 else "2-3" if h + a < 4 else "4-5" if h + a < 6 else "6+"),
         "Tek" if (h + a) % 2 else "Çift", f"İY 0.5 {'Üst' if x + y else 'Alt'}", f"İY 1.5 {'Üst' if x + y > 1 else 'Alt'}",
         f"2Y 1.5 {'Üst' if k + n > 1 else 'Alt'}", f"MS {s(h, a)} ve 2.5 {'Üst' if h + a > 2 else 'Alt'}",
         f"KG {'Var' if kg else 'Yok'} ve 2.5 {'Üst' if h + a > 2 else 'Alt'}",
         "Handikap ev -1 " + ("1" if h - a >= 2 else "X" if h - a == 1 else "2"),
         "Handikap dep -1 " + ("2" if a - h >= 2 else "X" if a - h == 1 else "1"),
         f"Ev 1.5 {'Üst' if h > 1 else 'Alt'}", f"Dep 1.5 {'Üst' if a > 1 else 'Alt'}",
         f"Ev 0.5 {'Üst' if h else 'Alt'}", f"Dep 0.5 {'Üst' if a else 'Alt'}"]
    if x > y and k > n: o.append("Ev iki yarıyı da kazanır")
    if y > x and n > k: o.append("Dep iki yarıyı da kazanır")
    if h > a and a == 0: o.append("Ev gol yemeden kazanır")
    if a > h and h == 0: o.append("Dep gol yemeden kazanır")
    if x and k: o.append("Ev iki yarıda da gol atar")
    if y and n: o.append("Dep iki yarıda da gol atar")
    if x and y and k and n: o.append("İki yarıda da KG")
    if h <= 4 and a <= 4: o.append(f"Skor {h}-{a}")
    if x <= 3 and y <= 3: o.append(f"İY skor {x}-{y}")
    if x <= 2 and y <= 2 and h <= 4 and a <= 4: o.append(f"İY/MS skor {x}-{y} {h}-{a}")
    if x > y and h < a: o.append("Geri dönüş (dep)")
    if y > x and a < h: o.append("Geri dönüş (ev)")
    return o


def iddaa_kor_nokta_sinama(maclar, sezonlar, pay=0.445):
    """İddaa'nın gol pazarları bizim modelimizle (Pinnacle'a uydurulmuş Poisson + düşük skor düzeltmesi, yarılara sabit
    pay) birebir örtüşüyor (2_699'da ilişki 0.999). O halde bu modelin gerçekte sistematik yanıldığı seçenek İddaa'nın
    da yanıldığı yerdir. Her maç Pinnacle kapanış 1X2 + 2.5 alt/üst'e uydurulur, her seçeneğin model ihtimali gerçek
    sonuçla karşılaştırılır; ilk 3 ve son 2 sezon ayrı yazılır (tutarlılık)."""
    A = 0.05
    ft_on = {}

    def pois(l, n):
        v = [math.exp(-l) * l ** i / math.factorial(i) for i in range(n)]
        t = sum(v)
        return [q / t for q in v]

    def ft(i1, i2):
        if (i1, i2) not in ft_on:
            l1, l2 = A * i1, A * i2
            a, b = pois(l1, 11), pois(l2, 11)
            pH = pD = pA = pO = top = 0.0
            for i in range(11):
                for j in range(11):
                    q = a[i] * b[j] * (dc_carpani(i, j, l1, l2) if i < 2 and j < 2 else 1)
                    top += q
                    if i > j: pH += q
                    elif i == j: pD += q
                    else: pA += q
                    if i + j > 2: pO += q
            ft_on[(i1, i2)] = (pH / top, pA / top, pO / top)
        return ft_on[(i1, i2)]

    def uydur(tH, tA, tO):
        hata = lambda c: sum((u - v) ** 2 for u, v in zip(ft(*c), (tH, tA, tO)))
        c, adim = (28, 22), 8
        while adim >= 1:
            iyi = True
            while iyi:
                iyi = False
                for d1 in (-adim, 0, adim):
                    for d2 in (-adim, 0, adim):
                        y_ = (max(2, c[0] + d1), max(2, c[1] + d2))
                        if y_ != c and hata(y_) < hata(c):
                            c, iyi = y_, True
            adim //= 2
        return c

    combos = []
    for x in range(7):
        for y in range(7):
            for k_ in range(7):
                for n_ in range(7):
                    combos.append((x, y, k_, n_))
    adlar, idx = {}, []
    for cmb in combos:
        idx.append(tuple(adlar.setdefault(o, len(adlar)) for o in _kor_cikti(*cmb)))
    dag_on = {}

    def dagilim(c):
        if c not in dag_on:
            l1, l2 = A * c[0], A * c[1]
            a, b, cc, d = pois(l1 * pay, 7), pois(l2 * pay, 7), pois(l1 * (1 - pay), 7), pois(l2 * (1 - pay), 7)
            acc = [0.0] * len(adlar)
            top = 0.0
            for (x, y, k_, n_), ids in zip(combos, idx):
                q = a[x] * b[y] * cc[k_] * d[n_]
                h, g = x + k_, y + n_
                if h < 2 and g < 2:
                    q *= dc_carpani(h, g, l1, l2)
                top += q
                for i in ids:
                    acc[i] += q
            dag_on[c] = [v / top for v in acc]
        return dag_on[c]

    test = set(sezonlar[-2:])
    say = {}  # seçenek -> [ayar: n, Σp, Σgerçek, Σp(1-p)], [sınama: ...]
    sayac = 0
    for z in maclar:
        if z.get("pu") is None or z.get("hth") is None or z.get("hta") is None:
            continue
        x, y = int(z["hth"]), int(z["hta"])
        k_, n_ = z["h"] - x, z["a"] - y
        if k_ < 0 or n_ < 0:
            continue
        c = uydur(z["p"][0], z["p"][2], z["pu"])
        ps = dagilim(c)
        gercek = set(_kor_cikti(x, y, k_, n_))
        g = 1 if z["s"] in test else 0
        sayac += 1
        for ad, i in adlar.items():
            v = say.setdefault(ad, [[0, 0.0, 0, 0.0], [0, 0.0, 0, 0.0]])[g]
            p = ps[i]
            v[0] += 1; v[1] += p; v[2] += ad in gercek; v[3] += p * (1 - p)
    sonuc = []
    for ad, (e, t) in say.items():
        n, sp, sy, sv = (e[0] + t[0], e[1] + t[1], e[2] + t[2], e[3] + t[3])
        if sp < 20:
            continue
        sonuc.append((ad, n, round(sp / n, 4), round(sy / sp, 3), round((sy - sp) / math.sqrt(max(sv, 1e-9)), 1),
                      round(e[2] / e[1], 3) if e[1] else None, round(t[2] / t[1], 3) if t[1] else None))
    sonuc.sort(key=lambda r: -abs(r[4]))
    return {"kor_nokta": sonuc, "kor_nokta_mac": sayac, "kor_nokta_kutu": len(dag_on)}


def kart_gecmis_sinama(maclar, sezonlar, alt_oran=1.65, ust_oran=1.67, bu_sezon=False, q=0.5):
    """İddaa 'Toplam kart 4.5' kuralını geçmiş sezonların oynanmış maçlarıyla sınar. Her maçta yalnız o güne kadar
    bilinenler kullanılır: önceki sezonun lig sıklığı + bu sezonun o güne kadarki maçları, iki takımın ve hakemin o güne
    kadarki kart eğilimi. Takım/hakem ağırlıkları ilk sezonlarda ayarlanır, son 2 sezonda sınanır. İddaa oranları
    bugünkü ortanca (Alt 1.65, Üst 1.67) varsayılır; asıl ölçü ise tahmin edilen ihtimalin gerçekleşip gerçekleşmediği."""
    km = sorted((z for z in maclar if z.get("kart") is not None), key=lambda z: z["t"])
    # yeni etkenler için takvim ve o güne kadarki puan durumu (fikstür önceden bellidir; puanlar yalnız önceki maçlardan)
    takvim, uclar, sira_on = {}, {}, {}
    for z in sorted(maclar, key=lambda z: z["t"]):
        for t_ in (z["ev"], z["dep"]):
            takvim.setdefault((z["s"], z["l"], t_), []).append(z["t"])
        u_ = uclar.setdefault((z["s"], z["l"]), [z["t"], z["t"], set()])
        u_[1] = z["t"]; u_[2].update((z["ev"], z["dep"]))
    puan_ = {}
    for z in sorted(maclar, key=lambda z: z["t"]):
        tab = puan_.setdefault((z["s"], z["l"]), {})
        sirali = sorted(tab, key=lambda t_: -tab[t_])
        n_t = len(uclar[(z["s"], z["l"])][2])
        poz = lambda t_: (sirali.index(t_) + 1) if t_ in tab else (n_t + 1) / 2
        sira_on[id(z)] = (poz(z["ev"]), poz(z["dep"]), n_t, len(tab) >= n_t * 0.8)
        tab[z["ev"]] = tab.get(z["ev"], 0) + (3 if z["h"] > z["a"] else 1 if z["h"] == z["a"] else 0)
        tab[z["dep"]] = tab.get(z["dep"], 0) + (3 if z["a"] > z["h"] else 1 if z["h"] == z["a"] else 0)

    def ara_(z, t_, yon):
        g_ = takvim.get((z["s"], z["l"], t_), [])
        i_ = g_.index(z["t"]) if z["t"] in g_ else None
        if i_ is None:
            return None
        j_ = i_ + yon
        return abs((g_[j_] - z["t"]).days) if 0 <= j_ < len(g_) else None

    def etkenler(z):
        sn = [x for x in (ara_(z, z["ev"], 1), ara_(z, z["dep"], 1)) if x is not None]
        on = [x for x in (ara_(z, z["ev"], -1), ara_(z, z["dep"], -1)) if x is not None]
        b_, s_, _ = uclar[(z["s"], z["l"])]
        evre = (z["t"] - b_).days / max(1, (s_ - b_).days)
        pe, pd, n_t, dolu = sira_on[id(z)]
        uc = lambda p: p <= 2 or p >= n_t - 2
        saat = int(z["saat"][:2]) if z.get("saat", "")[:2].isdigit() else None
        return {"kış arası öncesi": bool(sn) and min(sn) >= 18, "milli ara öncesi": bool(sn) and 11 <= min(sn) <= 17,
                "aradan dönüş": bool(on) and min(on) >= 11, "sıkışık fikstür": bool(on) and min(on) <= 3,
                "sezon başı": evre < 0.15, "sezon sonu": evre > 0.85,
                "baskı (son dönem, üst/alt sıra)": evre > 0.6 and dolu and (uc(pe) or uc(pd)),
                "önemsiz maç (son dönem, orta sıra)": evre > 0.8 and dolu and not uc(pe) and not uc(pd)
                and 4 < pe < n_t - 3 and 4 < pd < n_t - 3,
                "yakın sıra": dolu and abs(pe - pd) <= 2, "akşam (19+)": saat is not None and saat >= 19,
                "öğlen (15 öncesi)": saat is not None and saat < 15, "hafta içi": z["t"].weekday() in (1, 2, 3)}
    ls = {}
    alt_ = lambda z: 1 - _kart_ust(z["kart"], z.get("kirmizi") or 0, 4.5, q)  # İddaa kuralıyla Alt (kesirli)
    for z in km:
        v = ls.setdefault((z["l"], z["s"]), [0, 0.0, 0])
        v[0] += 1; v[1] += z["kart"]; v[2] += alt_(z)
    canli, takim, hakem, satir, fl, tf = {}, {}, {}, [], {}, {}
    kir_lig, kir_takim, kir_satir = {}, {}, []  # kırmızı kart: lig, takım (aldığı kırmızı), sınama satırları
    for z in km:
        l_, s_ = z["l"], z["s"]
        i_ = sezonlar.index(s_)
        on = ls.get((l_, sezonlar[i_ - 1])) if i_ > 0 else None
        c = canli.setdefault((l_, s_), [0, 0.0, 0])
        if bu_sezon:
            lam = (c[1] + 4.2 * 20) / (c[0] + 20)
            p_lig = (c[2] + 0.58 * 20) / (c[0] + 20) if c[0] >= 60 else None
        elif on and on[0] >= 100:
            lam = (on[1] / on[0] * 40 + c[1]) / (40 + c[0])
            p_lig = ((on[2] / on[0]) * 40 + c[2]) / (40 + c[0])
        else:
            lam, p_lig = (c[1] + 4.2 * 20) / (c[0] + 20), None

        def egilim(sozluk, anahtar, onceki_anahtar, kk):
            n_, t_ = sozluk.get(anahtar, (0, 0.0))
            on_n, on_t = sozluk.get(onceki_anahtar, (0, 0.0)) if onceki_anahtar else (0, 0.0)
            onsel = 1 + 0.5 * (on_t / on_n - 1) if on_n >= 10 else 1.0
            return (t_ + kk * onsel) / (n_ + kk)
        ok = (sezonlar[i_ - 1], l_) if i_ > 0 and not bu_sezon else None
        r_e = egilim(takim, (s_, l_, z["ev"]), ok and ok + (z["ev"],), 6)
        r_d = egilim(takim, (s_, l_, z["dep"]), ok and ok + (z["dep"],), 6)
        hk = z.get("hakem") or ""
        r_h = egilim(hakem, (s_, hk) if bu_sezon else hk, None, 10) if hk and hakem.get((s_, hk) if bu_sezon else hk, (0,))[0] >= 3 else None
        f_ = fl.setdefault((l_, s_), [0, 0.0])
        lam_f = (f_[1] + 22.0 * 15) / (f_[0] + 15)
        lf = 0.0
        if z.get("faul") is not None and f_[0] >= 20:
            lf = math.log(egilim(tf, (s_, l_, z["ev"]), ok and ok + (z["ev"],), 6)) + math.log(egilim(tf, (s_, l_, z["dep"]), ok and ok + (z["dep"],), 6))
        if p_lig is not None:
            satir.append((s_, l_, lam, p_lig, math.log(r_e) + math.log(r_d), math.log(r_h) if r_h else 0.0,
                          r_h is not None, alt_(z), lf, abs(z["p"][0] - z["p"][2]), (z["pu"] if z.get("pu") else 0.5) - 0.5,
                          etkenler(z)))
        # kırmızı kart (maçta en az bir kırmızı): ligin o güne kadarki sıklığı, iki takımın aldığı kırmızı eğilimi
        cr = kir_lig.setdefault((l_, s_), [0, 0, 0.0])
        lr = (cr[1] + 0.15 * 20) / (cr[0] + 20)  # P(en az bir kırmızı)
        m0 = (cr[2] + 0.08 * 2 * 20) / (2 * (cr[0] + 20))  # takım-maç başına kırmızı
        kt = lambda t_: (kir_takim.get((s_, l_, t_), (0, 0.0))[1] + 15 * m0) / ((kir_takim.get((s_, l_, t_), (0, 0.0))[0] + 15) * m0)
        if p_lig is not None or (bu_sezon and c[0] >= 60):
            kir_satir.append((s_, l_, math.log(lr / (1 - lr)), math.log(kt(z["ev"])) + math.log(kt(z["dep"])),
                              math.log(r_e) + math.log(r_d), math.log(r_h) if r_h else 0.0, lf,
                              abs(z["p"][0] - z["p"][2]), (z["pu"] if z.get("pu") else 0.5) - 0.5, float(z.get("kirmizi", 0) > 0), lr))
        cr[0] += 1; cr[1] += z.get("kirmizi", 0) > 0; cr[2] += z.get("kirmizi", 0)
        for t_, kr_ in ((z["ev"], z.get("hr", 0)), (z["dep"], z.get("ar", 0))):
            v = kir_takim.setdefault((s_, l_, t_), [0, 0.0]); v[0] += 1; v[1] += kr_
        if z.get("faul") is not None:
            f_[0] += 1; f_[1] += z["faul"]
            for a_ in ((s_, l_, z["ev"]), (s_, l_, z["dep"])):
                v = tf.setdefault(a_, [0, 0.0]); v[0] += 1; v[1] += z["faul"] / lam_f
        c[0] += 1; c[1] += z["kart"]; c[2] += alt_(z)
        oran_ = z["kart"] / max(lam, 0.5)
        for a_ in ((s_, l_, z["ev"]), (s_, l_, z["dep"])):
            v = takim.setdefault(a_, [0, 0.0]); v[0] += 1; v[1] += oran_
        if hk:
            v = hakem.setdefault((s_, hk) if bu_sezon else hk, [0, 0.0]); v[0] += 1; v[1] += oran_
    sinav = set(sezonlar[-2:])
    egit = [r for r in satir if r[0] not in sinav]
    test = [r for r in satir if r[0] in sinav]
    if len(egit) < 1000 or len(test) < 1000:
        return {"kart_siklik": {f"{l_}|{s_}": round(v[2] / v[0], 3) for (l_, s_), v in ls.items() if v[0] >= 100}}
    kayip = lambda ps, ys: -sum(math.log(min(max(p, 1e-6), 1 - 1e-6)) if y else math.log(1 - min(max(p, 1e-6), 1 - 1e-6))
                                for p, y in zip(ps, ys)) / len(ys)
    oz = lambda r: [1.0, math.log(r[2]) - math.log(4.5), r[4], r[5], r[8], r[9], r[10]]
    w = _lojistik_cok([oz(r) for r in egit], [r[7] for r in egit])
    w_y = _lojistik_cok([oz(r)[:5] for r in egit], [r[7] for r in egit])  # oran özellikleri olmadan
    w_f = _lojistik_cok([oz(r)[:4] for r in egit], [r[7] for r in egit])  # faul de olmadan
    sig = lambda ww, x: 1 / (1 + math.exp(-max(-30, min(30, sum(a * b for a, b in zip(ww, x))))))
    model = lambda r: sig(w, oz(r))
    bt, bh, bf, a, b = round(w[2], 3), round(w[3], 3), round(w[4], 3), w[0], w[1]
    ys = [r[7] for r in test]
    taban = sum(r[7] for r in egit) / len(egit)
    sonuc = {"kart_test": {"n": len(test), "gercek_alt": round(sum(ys) / len(ys), 3),
                           "kayip_sabit": round(kayip([taban] * len(ys), ys), 4),
                           "kayip_lig": round(kayip([r[3] for r in test], ys), 4),
                           "kayip_model": round(kayip([model(r) for r in test], ys), 4),
                           "kayip_oransiz": round(kayip([sig(w_y, oz(r)[:5]) for r in test], ys), 4),
                           "kayip_faulsuz": round(kayip([sig(w_f, oz(r)[:4]) for r in test], ys), 4),
                           "katsayilar": [round(x, 4) for x in w], "oransiz_katsayilar": [round(x, 4) for x in w_y]}}
    hk_test = [r for r in test if r[6]]
    if len(hk_test) >= 200:
        w_h = w[:3] + [0.0] + w[4:]
        sonuc["kart_hakem"] = (len(hk_test), round(kayip([sig(w_h, oz(r)) for r in hk_test], [r[7] for r in hk_test]), 4),
                               round(kayip([model(r) for r in hk_test], [r[7] for r in hk_test]), 4))
    kal = {}
    for ad, f in (("lig", lambda r: r[3]), ("model", model)):
        kal[ad] = {f"{lo:.2f}-{hi:.2f}": (len(v_), round(sum(f(r) for r in v_) / len(v_), 3), round(sum(r[7] for r in v_) / len(v_), 3))
                   for lo, hi in ((0, 0.45), (0.45, 0.55), (0.55, 0.6), (0.6, 0.65), (0.65, 0.7), (0.7, 1.01))
                   if len(v_ := [r for r in test if lo <= f(r) < hi]) >= 20}
    sonuc["kart_kalibrasyon"] = kal
    donus = {}
    for ad, f in (("lig", lambda r: (r[3],)), ("model", lambda r: (model(r),)), ("ikisi", lambda r: (r[3], model(r)))):
        for taraf, o_ in (("Alt", alt_oran), ("Üst", ust_oran)):
            sec = []
            for r in test:
                ps_ = [p if taraf == "Alt" else 1 - p for p in f(r)]
                if sum(ps_) / len(ps_) * o_ >= 1.05 and min(ps_) * o_ >= 1.0:
                    sec.append((r[7] if taraf == "Alt" else 1 - r[7], r[1]))
            if sec:
                isabet = sum(g for g, _ in sec) / len(sec)
                donus[f"{ad} {taraf}"] = (len(sec), round(isabet, 3), round(isabet * o_, 3),
                                          {l_: (len(w_), round(sum(g for g, _ in w_) / len(w_) * o_, 2))
                                           for l_ in sorted({l for _, l in sec}) if len(w_ := [q for q in sec if q[1] == l_]) >= 20})
    sonuc["kart_donus"] = donus
    sonuc["kart_lig_test"] = {l_: (len(v_), round(sum(r[3] for r in v_) / len(v_), 3), round(sum(r[7] for r in v_) / len(v_), 3))
                              for l_ in sorted({r[1] for r in test}) if len(v_ := [r for r in test if r[1] == l_]) >= 50}
    sonuc["kart_siklik"] = {f"{l_}|{s_}": round(v[2] / v[0], 3) for (l_, s_), v in ls.items() if v[0] >= 100}
    if bu_sezon:
        # yeni etkenler: modelin tahminine göre artık (gerçek Alt - tahmin); ilk 3 ve son 2 sezon ayrı; z = artık / sapma
        adlar_ = list(satir[0][11]) if satir else []
        tablo_ = {}
        for ad_ in adlar_:
            hucre = []
            for grup in (egit, test):
                v_ = [r for r in grup if r[11][ad_]]
                if len(v_) < 30:
                    hucre.append(None)
                    continue
                ps_ = [model(r) for r in v_]
                art = sum(r[7] for r in v_) - sum(ps_)
                hucre.append((len(v_), round(100 * art / len(v_), 1), round(art / math.sqrt(max(1e-9, sum(p * (1 - p) for p in ps_))), 1)))
            tablo_[ad_] = hucre
        sonuc["kart_etken"] = tablo_
        oz2 = lambda r: oz(r) + [float(r[11][a_]) for a_ in adlar_]
        w2 = _lojistik_cok([oz2(r) for r in egit], [r[7] for r in egit])
        # kırmızı kart modeli: ilk 3 sezonda öğren, son 2 sezonda sına; İddaa "Evet" 4.5 varsayımıyla kural dönüşü
        ke = [r for r in kir_satir if r[0] not in sinav]
        kt_ = [r for r in kir_satir if r[0] in sinav]
        if len(ke) > 1000 and len(kt_) > 1000:
            ozk = lambda r: [1.0, r[2], r[3], r[4], r[5], r[6], r[7], r[8]]
            wk = _lojistik_cok([ozk(r) for r in ke], [r[9] for r in ke])
            mk = lambda r: sig(wk, ozk(r))
            yk = [r[9] for r in kt_]
            tabank = sum(r[9] for r in ke) / len(ke)
            sonuc["kirmizi_test"] = {"n": len(kt_), "gercek": round(sum(yk) / len(yk), 3),
                                     "kayip_sabit": round(kayip([tabank] * len(yk), yk), 4),
                                     "kayip_lig": round(kayip([r[10] for r in kt_], yk), 4),
                                     "kayip_model": round(kayip([mk(r) for r in kt_], yk), 4), "katsayilar": [round(x, 4) for x in wk]}
            sonuc["kirmizi_kalibrasyon"] = {f"{lo:.2f}-{hi:.2f}": (len(v_), round(sum(mk(r) for r in v_) / len(v_), 3),
                                                                  round(sum(r[9] for r in v_) / len(v_), 3))
                                            for lo, hi in ((0, 0.1), (0.1, 0.15), (0.15, 0.2), (0.2, 0.25), (0.25, 0.3), (0.3, 1))
                                            if len(v_ := [r for r in kt_ if lo <= mk(r) < hi]) >= 30}
            dk = {}
            for ad_, f_ in (("lig", lambda r: r[10]), ("model", mk)):
                for o_ in (4.0, 4.5, 5.0):
                    sec_ = [(r[9], r[1]) for r in kt_ if f_(r) * o_ >= 1.05]
                    if sec_:
                        h_ = sum(g for g, _ in sec_) / len(sec_)
                        dk[f"{ad_} @{o_}"] = (len(sec_), round(h_, 3), round(h_ * o_, 3),
                                              {l_: (len(w_), round(sum(g for g, _ in w_) / len(w_) * o_, 2))
                                               for l_ in sorted({l for _, l in sec_}) if len(w_ := [q for q in sec_ if q[1] == l_]) >= 30})
            sonuc["kirmizi_donus"] = dk
            sonuc["kirmizi_lig"] = {l_: (len(v_), round(sum(r[9] for r in v_) / len(v_), 3))
                                    for l_ in sorted({r[1] for r in kir_satir}) if len(v_ := [r for r in kir_satir if r[1] == l_]) >= 100}
        sonuc["kart_etken_model"] = {"kayip_eski": round(kayip([model(r) for r in test], ys), 4),
                                     "kayip_yeni": round(kayip([sig(w2, oz2(r)) for r in test], ys), 4),
                                     "katsayi": {a_: round(c_, 3) for a_, c_ in zip(adlar_, w2[7:])}}
    return sonuc


def hareket_sinama(maclar, sezonlar):
    """Düşen mi, yükselen mi: Pinnacle'da maç öncesi oran (football-data.co.uk'nin topladığı an, genelde maçtan 1-3 gün
    önce) ile kapanış arasında ihtimali artan (oranı düşen) ve azalan (oranı yükselen) sonuçlar. Her grupta isabet ve
    100 TL'den dönüş: Pinnacle'ın ilk oranıyla, Bet365'in ilk oranıyla (yavaş kalan bir bahis şirketi yerine) ve kapanış
    oranıyla. İlk 3 ve son 2 sezon ayrı verilir (tutarlılık)."""
    gr = {}

    def ekle(ad, z, kazandi, pi, pc, oi, ob, oc):
        g = gr.setdefault(ad, [0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0.0, [0, 0.0], [0, 0.0]])
        g[0] += 1; g[1] += kazandi; g[2] += pi; g[3] += pc; g[4] += kazandi * oi; g[5] += kazandi * oc
        if ob:
            g[6] += 1; g[7] += kazandi * ob
        y = g[8] if z["s"] in sezonlar[:3] else g[9]
        y[0] += 1; y[1] += kazandi * oi

    def sinif(d):
        return ("düşen 5+" if d >= 0.05 else "düşen 3-5" if d >= 0.03 else "yükselen 5+" if d <= -0.05
                else "yükselen 3-5" if d <= -0.03 else "sabit")

    for z in maclar:
        if z.get("pso") and z.get("pco"):
            pi, pc = arindir(z["pso"]), arindir(z["pco"])
            i_ = 0 if z["h"] > z["a"] else 1 if z["h"] == z["a"] else 2
            for i in range(3):
                ekle("MS " + sinif(pc[i] - pi[i]), z, int(i == i_), pi[i], pc[i], z["pso"][i],
                     (z.get("bo") or [None] * 3)[i], z["pco"][i])
        if z.get("uo") and z.get("uc"):
            pi, pc = arindir(z["uo"]), arindir(z["uc"])
            ust = int(z["h"] + z["a"] > 2.5)
            for i, kaz in ((0, ust), (1, 1 - ust)):
                ekle("2.5 " + sinif(pc[i] - pi[i]), z, kaz, pi[i], pc[i], z["uo"][i], (z.get("ub") or [None] * 2)[i],
                     z["uc"][i])
    cikti = {}
    for ad, g in sorted(gr.items()):
        n = g[0]
        cikti[ad] = [n, round(g[1] / n, 3), round(g[2] / n, 3), round(g[3] / n, 3), round(g[4] / n, 3),
                     round(g[7] / g[6], 3) if g[6] else None, round(g[5] / n, 3),
                     round(g[8][1] / g[8][0], 3) if g[8][0] else None, round(g[9][1] / g[9][0], 3) if g[9][0] else None]
    return {"hareket": cikti}


def profesyonel_sinama(klasor=None):
    """Geçmiş 5 sezonda (football-data.co.uk, Pinnacle kapanış oranları) profesyonellerin ve araştırmaların kullandığı
    sinyalleri sınar: (1) oranların son maçlardaki sürprizlere aşırı tepkisi (Wheatcroft 2020), (2) bitiricilik
    şansı (gol - isabetli şut beklentisi) ortalamaya döner mi, (3) dinlenme günü farkı, (4) gollü sürprizlere aşırı
    tepki (alt/üst). Her sinyal ilk 3 sezonda ayarlanır, son 2 sezonda sınanır. Sonuç bir kez hesaplanıp saklanır."""
    dosya = veri_klasoru() / "profesyonel_sinama_v14.json"
    if dosya.exists():
        try:
            return json.loads(dosya.read_text(encoding="utf-8"))
        except Exception:
            pass
    if klasor:
        return None
    ligler = ("E0", "E1", "E2", "SP1", "I1", "D1", "F1", "N1", "P1", "SC0", "B1", "T1", "G1")
    sezonlar = ("2122", "2223", "2324", "2425", "2526")
    maclar = []
    for s_ in sezonlar:
        for l_ in ligler:
            try:
                istek = urllib.request.Request(f"{FDCO}/mmz4281/{s_}/{l_}.csv", headers={"User-Agent": "kupon-uygulamasi/1.0"})
                with urllib.request.urlopen(istek, timeout=30) as r:
                    satirlar = _csv_coz(r.read())
            except Exception:
                continue
            for x in satirlar:
                try:
                    t = datetime.strptime(x["Date"], "%d/%m/%Y" if len(x["Date"]) > 8 else "%d/%m/%y")
                    h, a = int(x["FTHG"]), int(x["FTAG"])
                except (KeyError, ValueError, TypeError):
                    continue
                o = [sayi(x.get(c)) for c in ("PSCH", "PSCD", "PSCA")]
                if not all(o):
                    o = [sayi(x.get(c)) for c in ("AvgCH", "AvgCD", "AvgCA")]
                g = [sayi(x.get(c)) for c in ("PC>2.5", "PC<2.5")]
                if not all(g):
                    g = [sayi(x.get(c)) for c in ("AvgC>2.5", "AvgC<2.5")]
                if not all(o) or not all(v > 1 for v in o):
                    continue
                _iyi = lambda v: v if all(v) and all(q > 1 for q in v) else None
                _ek = {"pso": _iyi([sayi(x.get(c)) for c in ("PSH", "PSD", "PSA")]),
                       "pco": _iyi([sayi(x.get(c)) for c in ("PSCH", "PSCD", "PSCA")]),
                       "bo": _iyi([sayi(x.get(c)) for c in ("B365H", "B365D", "B365A")]),
                       "uo": _iyi([sayi(x.get(c)) for c in ("P>2.5", "P<2.5")]),
                       "uc": _iyi([sayi(x.get(c)) for c in ("PC>2.5", "PC<2.5")]),
                       "ub": _iyi([sayi(x.get(c)) for c in ("B365>2.5", "B365<2.5")])}
                maclar.append({**_ek, "s": s_, "l": l_, "t": t, "ev": x["HomeTeam"], "dep": x["AwayTeam"], "h": h, "a": a,
                               "p": arindir(o), "pu": arindir(g)[0] if all(g) and all(v > 1 for v in g) else None,
                               "hst": sayi(x.get("HST")), "ast": sayi(x.get("AST")),
                               "hth": sayi(x.get("HTHG")), "hta": sayi(x.get("HTAG")), "hakem": (x.get("Referee") or "").strip(),
                               "saat": (x.get("Time") or "").strip(),
                               "faul": sayi(x.get("HF")) + sayi(x.get("AF")) if sayi(x.get("HF")) is not None and sayi(x.get("AF")) is not None else None,
                               "kirmizi": (sayi(x.get("HR")) or 0) + (sayi(x.get("AR")) or 0),
                               "hr": sayi(x.get("HR")) or 0, "ar": sayi(x.get("AR")) or 0,
                               "kart": (sayi(x.get("HY")) + sayi(x.get("AY")) + 2 * (sayi(x.get("HR")) + sayi(x.get("AR"))))
                               if None not in (sayi(x.get("HY")), sayi(x.get("AY")), sayi(x.get("HR")), sayi(x.get("AR"))) else None})
    if len(maclar) < 3000:
        return None
    maclar.sort(key=lambda z: z["t"])
    gecmis = {}
    for z in maclar:
        k1, k2 = (z["s"], z["l"], z["ev"]), (z["s"], z["l"], z["dep"])
        g1, g2 = gecmis.get(k1, []), gecmis.get(k2, [])
        if len(g1) >= 4 and len(g2) >= 4:
            o1, o2 = g1[-5:], g2[-5:]
            ort = lambda v, i: sum(q[i] for q in v if q[i] is not None) / max(1, sum(q[i] is not None for q in v))
            z["f"] = {"surpriz": ort(o1, 0) - ort(o2, 0), "bitiricilik": ort(o1, 1) - ort(o2, 1),
                      "dinlenme": min(7, (z["t"] - g1[-1][3]).days) - min(7, (z["t"] - g2[-1][3]).days),
                      "gol_surpriz": ort(o1, 2) + ort(o2, 2)}
        p = z["p"]
        pe, pd = 3 * p[0] + p[1], 3 * p[2] + p[1]
        pt_e = 3 if z["h"] > z["a"] else 1 if z["h"] == z["a"] else 0
        pt_d = 3 if z["a"] > z["h"] else 1 if z["h"] == z["a"] else 0
        bit_e = (z["h"] - z["a"]) - 0.31 * (z["hst"] - z["ast"]) if z["hst"] is not None and z["ast"] is not None else None
        gs = None
        if z["pu"] is not None:  # piyasanın beklediği toplam gol (Poisson, 2.5 üst ihtimalinden)
            lo, hi = 0.3, 6.0
            for _ in range(30):
                md = (lo + hi) / 2
                if 1 - math.exp(-md) * (1 + md + md * md / 2) < z["pu"]:
                    lo = md
                else:
                    hi = md
            gs = (z["h"] + z["a"]) - md
        gecmis.setdefault(k1, []).append((pt_e - pe, bit_e, gs, z["t"]))
        gecmis.setdefault(k2, []).append((pt_d - pd, -bit_e if bit_e is not None else None, gs, z["t"]))
    v = [z for z in maclar if "f" in z]
    egit = [z for z in v if z["s"] in sezonlar[:3]]
    sina = [z for z in v if z["s"] in sezonlar[3:]]

    def kayiplar_taraf(veri, ad, b):
        v_ = []
        for z in veri:
            f = z["f"][ad]
            q = [math.log(z["p"][0]) + b * f, math.log(z["p"][1]), math.log(z["p"][2]) - b * f]
            s = sum(math.exp(w) for w in q)
            i = 0 if z["h"] > z["a"] else 1 if z["h"] == z["a"] else 2
            v_.append(-(q[i] - math.log(s)))
        return v_

    def kayiplar_gol(veri, b, a=0.0):
        v_ = []
        for z in veri:
            if z["pu"] is None:
                continue
            lg = math.log(z["pu"] / (1 - z["pu"])) + a + b * z["f"]["gol_surpriz"]
            q = 1 / (1 + math.exp(-lg))
            v_.append(-math.log(q if z["h"] + z["a"] > 2.5 else 1 - q))
        return v_

    def ll_taraf(veri, ad, b):
        v_ = kayiplar_taraf(veri, ad, b)
        return sum(v_) / len(v_)

    def ll_gol(veri, b, a=0.0):
        v_ = kayiplar_gol(veri, b, a)
        return sum(v_) / max(1, len(v_))

    def t_degeri(a_, b_):
        d_ = [x - y for x, y in zip(a_, b_)]
        if len(d_) < 30:
            return 0.0
        o_ = sum(d_) / len(d_)
        sd = math.sqrt(sum((x - o_) ** 2 for x in d_) / (len(d_) - 1)) or 1e-9
        return o_ / (sd / math.sqrt(len(d_)))
    izgara = [x / 100 for x in range(-30, 31, 2)]
    sonuc = {"mac": len(maclar), "egitim": len(egit), "sinama": len(sina), "sinyaller": {}}
    for ad in ("surpriz", "bitiricilik", "dinlenme"):
        b = min(izgara, key=lambda x: ll_taraf(egit, ad, x))
        sonuc["sinyaller"][ad] = {"b": b, "egitim_kazanc": ll_taraf(egit, ad, 0) - ll_taraf(egit, ad, b),
                                  "sinama_kazanc": ll_taraf(sina, ad, 0) - ll_taraf(sina, ad, b),
                                  "t": t_degeri(kayiplar_taraf(sina, ad, 0), kayiplar_taraf(sina, ad, b))}
    kes_izg = [x / 50 for x in range(-10, 11)]
    a0 = min(kes_izg, key=lambda x: ll_gol(egit, 0, x))  # taban: yalnız kalibrasyon
    b, a1 = min(((x, y) for x in izgara for y in kes_izg), key=lambda z: ll_gol(egit, z[0], z[1]))
    sonuc["sinyaller"]["gol_surpriz"] = {"b": b, "egitim_kazanc": ll_gol(egit, 0, a0) - ll_gol(egit, b, a1),
                                        "sinama_kazanc": ll_gol(sina, 0, a0) - ll_gol(sina, b, a1),
                                        "t": t_degeri(kayiplar_gol(sina, 0, a0), kayiplar_gol(sina, b, a1))}
    # (5) özgün: takımın golleri ilk yarıya mı yığılıyor? Lig payı yerine takımların kendi ilk yarı gol payı
    # (sezon içi, önceki maçlardan, lig payına doğru büzülmüş) ilk yarı gol ihtimalini iyileştiriyor mu?
    yari_veri = []
    lig_y, tak_y = {}, {}
    for z in maclar:
        if z["hth"] is None or z["hta"] is None or z["pu"] is None:
            continue
        ky = (z["s"], z["l"])
        lg = lig_y.get(ky, [0.0, 0.0])
        t1, t2 = tak_y.get(ky + (z["ev"],), [0.0, 0.0]), tak_y.get(ky + (z["dep"],), [0.0, 0.0])
        if lg[1] >= 60 and t1[1] >= 8 and t2[1] >= 8 and len(t1) > 2 and t1[2] >= 6 and t2[2] >= 6:
            lo, hi = 0.3, 6.0
            for _ in range(30):
                md = (lo + hi) / 2
                if 1 - math.exp(-md) * (1 + md + md * md / 2) < z["pu"]:
                    lo = md
                else:
                    hi = md
            # tuple(...): o anki değerlerin kopyası; liste verilirse sonraki maçlarla güncellenir (geleceği görür)
            yari_veri.append((z["s"], md, lg[0] / lg[1], tuple(t1), tuple(t2), z["hth"] + z["hta"], z["l"]))
        ilk_, top_ = z["hth"] + z["hta"], z["h"] + z["a"]
        for anahtar_ in (ky, ky + (z["ev"],), ky + (z["dep"],)):
            d_ = (lig_y if len(anahtar_) == 2 else tak_y).setdefault(anahtar_, [0.0, 0.0, 0])
            d_[0] += ilk_
            d_[1] += top_
            d_[2] += 1

    def yari_kayip(veri, kk, c=1.0):
        v_ = []
        for s_, mu, pl, t1, t2, iy, _l in veri:
            if kk is None:
                pay = pl
            else:
                pay = ((t1[0] + kk * pl) / (t1[1] + kk) + (t2[0] + kk * pl) / (t2[1] + kk)) / 2
            q = min(max(1 - math.exp(-mu * pay * c), 0.01), 0.99)  # ilk yarıda en az 1 gol
            v_.append(-math.log(q if iy > 0 else 1 - q))
        return v_
    if len(yari_veri) > 2000:
        egit_y = [x for x in yari_veri if x[0] in sezonlar[:3]]
        sina_y = [x for x in yari_veri if x[0] in sezonlar[3:]]
        c_izg = [0.80 + 0.02 * i for i in range(21)]
        c0 = min(c_izg, key=lambda c: sum(yari_kayip(egit_y, None, c)))  # taban: lig payı, kalibre edilmiş
        kk, c1 = min(((x, c) for x in (5, 10, 20, 40, 80, 160) for c in c_izg), key=lambda z: sum(yari_kayip(egit_y, z[0], z[1])))
        a_, b_ = yari_kayip(sina_y, None, c0), yari_kayip(sina_y, kk, c1)
        sonuc["yari_kalibrasyon"] = {"lig_c": c0, "takim_c": c1}
        sonuc["sinyaller"]["takim_yari_payi"] = {"b": kk, "egitim_kazanc": (sum(yari_kayip(egit_y, None, c0)) - sum(yari_kayip(egit_y, kk, c1))) / len(egit_y),
                                                 "sinama_kazanc": (sum(a_) - sum(b_)) / len(a_), "t": t_degeri(a_, b_)}
        ligk = {}
        for x_, a1, b1 in zip(sina_y, a_, b_):
            ligk.setdefault(x_[6], []).append((a1, b1))
        sonuc["yari_lig"] = {l_: (len(v_), 1000 * sum(p - q for p, q in v_) / len(v_), t_degeri([p for p, _ in v_], [q for _, q in v_]))
                             for l_, v_ in ligk.items()}
        sonuc["yari_ornek"] = {"ilk_yari_golsuz_orani": sum(x_[5] == 0 for x_ in sina_y) / len(sina_y),
                               "lig_payi_ort": sum(x_[2] for x_ in sina_y) / len(sina_y)}
    # (6) özgün: takımın kendi sahasındaki / deplasmandaki ilk yarı payı (yere göre) daha mı iyi?
    # (7) özgün: takımların beraberlik eğilimi (beraberlik - piyasanın beraberlik ihtimali) oranlara sinmiş mi?
    # (8) özgün: takımların az gollü maç eğilimi (1.5 Alt - Poisson'un beklediği) piyasa toplamına göre kalıcı mı?
    yer_y, ber_y, az_y = {}, {}, {}
    yer_v, ber_v, az_v = [], [], []
    lig_y2 = {}
    for z in maclar:
        ky = (z["s"], z["l"])
        p = z["p"]
        ber = int(z["h"] == z["a"])
        # beraberlik eğilimi
        b1, b2 = ber_y.get(ky + (z["ev"],), [0.0, 0]), ber_y.get(ky + (z["dep"],), [0.0, 0])
        if b1[1] >= 6 and b2[1] >= 6:
            ber_v.append((z["s"], p, b1[0] / b1[1] + b2[0] / b2[1], ber, z["h"], z["a"]))
        for t_ in (z["ev"], z["dep"]):
            d_ = ber_y.setdefault(ky + (t_,), [0.0, 0])
            d_[0] += ber - p[1]
            d_[1] += 1
        if z["pu"] is not None:
            lo, hi = 0.3, 6.0
            for _ in range(30):
                md = (lo + hi) / 2
                if 1 - math.exp(-md) * (1 + md + md * md / 2) < z["pu"]:
                    lo = md
                else:
                    hi = md
            az = int(z["h"] + z["a"] <= 1)
            p_az = math.exp(-md) * (1 + md)
            a1, a2 = az_y.get(ky + (z["ev"],), [0.0, 0]), az_y.get(ky + (z["dep"],), [0.0, 0])
            if a1[1] >= 6 and a2[1] >= 6:
                az_v.append((z["s"], p_az, a1[0] / a1[1] + a2[0] / a2[1], az))
            for t_ in (z["ev"], z["dep"]):
                d_ = az_y.setdefault(ky + (t_,), [0.0, 0])
                d_[0] += az - p_az
                d_[1] += 1
            if z["hth"] is not None and z["hta"] is not None:
                lg = lig_y2.get(ky, [0.0, 0.0])
                y1, y2 = yer_y.get(ky + (z["ev"], "ev"), [0.0, 0.0, 0]), yer_y.get(ky + (z["dep"], "dep"), [0.0, 0.0, 0])
                t1, t2 = tak_y.get(ky + (z["ev"],)), tak_y.get(ky + (z["dep"],))
                if lg[1] >= 60 and y1[2] >= 4 and y2[2] >= 4 and t1 and t2:
                    yer_v.append((z["s"], md, lg[0] / lg[1], tuple(y1), tuple(y2), z["hth"] + z["hta"]))
                d_ = lig_y2.setdefault(ky, [0.0, 0.0])
                d_[0] += z["hth"] + z["hta"]
                d_[1] += z["h"] + z["a"]
                for anahtar_ in (ky + (z["ev"], "ev"), ky + (z["dep"], "dep")):
                    d_ = yer_y.setdefault(anahtar_, [0.0, 0.0, 0])
                    d_[0] += z["hth"] + z["hta"]
                    d_[1] += z["h"] + z["a"]
                    d_[2] += 1

    def kayip_ber(veri, b, a0=0.0):
        v_ = []
        for s_, p, f, ber, h, a in veri:
            q = [math.log(p[0]), math.log(p[1]) + a0 + b * f, math.log(p[2])]
            ss = sum(math.exp(w) for w in q)
            i = 0 if h > a else 1 if h == a else 2
            v_.append(-(q[i] - math.log(ss)))
        return v_

    def kayip_az(veri, b, a0=0.0):
        v_ = []
        for s_, p_az, f, az in veri:
            lg_ = math.log(p_az / (1 - p_az)) + a0 + b * f
            q = min(max(1 / (1 + math.exp(-lg_)), 0.01), 0.99)
            v_.append(-math.log(q if az else 1 - q))
        return v_

    def kayip_yer(veri, kk, a0=1.0):
        v_ = []
        for s_, mu, pl, y1, y2, iy in veri:
            pay = pl if kk is None else ((y1[0] + kk * pl) / (y1[1] + kk) + (y2[0] + kk * pl) / (y2[1] + kk)) / 2
            q = min(max(1 - math.exp(-mu * pay * a0), 0.01), 0.99)
            v_.append(-math.log(q if iy > 0 else 1 - q))
        return v_
    izg = [x / 10 for x in range(-20, 21)]
    for ad_, veri_, fonk, aday in (("beraberlik_egilimi", ber_v, kayip_ber, izg), ("az_gol_egilimi", az_v, kayip_az, izg),
                                    ("yere_gore_yari_payi", yer_v, kayip_yer, [5, 10, 20, 40, 80])):
        if len(veri_) < 2000:
            continue
        eg = [x for x in veri_ if x[0] in sezonlar[:3]]
        sn = [x for x in veri_ if x[0] in sezonlar[3:]]
        sifir = None if ad_ == "yere_gore_yari_payi" else 0.0
        kal = [0.80 + 0.02 * i for i in range(21)] if ad_ == "yere_gore_yari_payi" else [x / 25 for x in range(-10, 11)]
        k0 = min(kal, key=lambda c: sum(fonk(eg, sifir, c)))  # taban yalnız kalibrasyonla
        b, k1 = min(((x, c) for x in aday for c in kal), key=lambda z: sum(fonk(eg, z[0], z[1])))
        a_, b_ = fonk(sn, sifir, k0), fonk(sn, b, k1)
        sonuc["sinyaller"][ad_] = {"b": b, "egitim_kazanc": (sum(fonk(eg, sifir, k0)) - sum(fonk(eg, b, k1))) / len(eg),
                                   "sinama_kazanc": (sum(a_) - sum(b_)) / len(a_), "t": t_degeri(a_, b_)}
    # (11) oran hareketi: düşen mi, yükselen mi
    try:
        sonuc.update(hareket_sinama(maclar, sezonlar))
    except Exception as e:
        sonuc["hareket_hata"] = f"{type(e).__name__}: {e}"[:200]
    # (10) İddaa'nın gol modelinin kör noktaları
    try:
        sonuc.update(iddaa_kor_nokta_sinama(maclar, sezonlar))
    except Exception as e:
        sonuc["kor_nokta_hata"] = f"{type(e).__name__}: {e}"[:200]
    # (9) İddaa kart 4.5 kuralının oynanmış maçlarla sınaması
    try:
        sonuc.update(kart_gecmis_sinama(maclar, sezonlar))
        bs_ = kart_gecmis_sinama(maclar, sezonlar, bu_sezon=True)
        sonuc.update({"kart_bu_sezon_" + a_[5:]: v_ for a_, v_ in bs_.items()
                      if a_ in ("kart_test", "kart_hakem", "kart_kalibrasyon", "kart_donus", "kart_etken", "kart_etken_model")})
        sonuc.update({a_: v_ for a_, v_ in bs_.items() if a_.startswith("kirmizi")})
        # en kötü durum: verideki her kırmızı ikinci sarıdan (İddaa'da 1 fazla sayılır)
        sonuc.update({"kart_kotu_" + a_[5:]: v_ for a_, v_ in kart_gecmis_sinama(maclar, sezonlar, bu_sezon=True, q=1.0).items()
                      if a_ in ("kart_test", "kart_donus")})
    except Exception as e:
        sonuc["kart_hata"] = f"{type(e).__name__}: {e}"[:200]
    try:
        dosya.write_text(json.dumps(sonuc), encoding="utf-8")
    except Exception:
        pass
    return sonuc


def hakem_kayitlari(gelecek, ham, kod, klasor):
    """lig -> bu sezonun maçları: {tarih, ev, dep, hakem, sari (None: bilinmiyor), oynandi, kaynak}."""
    ligler = {m["Div"] for m in gelecek}
    kayit, hata = {}, HAKEM_BILGI["hata"]
    fdco = [l for l in FDCO_LIG if l in ligler]
    if fdco:
        try:
            fik = _csv_coz(_hakem_indir(f"{FDCO}/fixtures.csv", klasor, "fdco_fixtures.csv"))
        except Exception as h:
            fik = []
            hata.append(f"football-data.co.uk fikstür: {h}")
        for l in fdco:
            try:
                sat = _csv_coz(_hakem_indir(f"{FDCO}/mmz4281/{kod}/{l}.csv", klasor, f"fdco_{l}.csv"))
            except Exception as h:
                sat = []
                hata.append(f"football-data.co.uk {l}: {h}")
            v = []
            for x in sat + [y for y in fik if y.get("Div") == l]:
                g, ad = tarih((x.get("Date") or "").strip()), (x.get("Referee") or "").strip()
                if not g or not ad:
                    continue
                oyn = sayi(x.get("FTHG")) is not None
                hy, ay = sayi(x.get("HY")), sayi(x.get("AY"))
                v.append({"tarih": g, "ev": x.get("HomeTeam") or "", "dep": x.get("AwayTeam") or "", "hakem": ad,
                          "sari": hy + ay if oyn and hy is not None and ay is not None else None, "oynandi": oyn,
                          "kaynak": "football-data.co.uk"})
            if v:
                kayit[l] = v
    fd = [l for l in FDORG_LIG if l in ligler]
    anahtar = ("test" if (Path(klasor) / f"fdorg_{FDORG_LIG[fd[0]]}.json").exists() else "") if klasor and fd \
        else fd_anahtari()
    HAKEM_BILGI["anahtar"] = bool(anahtar)
    for l in fd if anahtar else []:
        try:
            j = _fd_json(FDORG_LIG[l], kod, anahtar, klasor)
        except Exception as h:
            hata.append(f"football-data.org {FDORG_LIG[l]}: {str(h)[:120]}")
            if "403" in str(h) or "401" in str(h):
                break  # anahtar geçersiz ya da bu lig ücretsiz pakette yok: ötekileri boşuna deneme
            continue
        v = _fd_kayitlari(j)
        if v:
            kayit[l] = v
    for l in AVRUPA:
        gunler = sorted(g for g in (tarih(m["Date"]) for m in gelecek if m["Div"] == l) if g)
        if not gunler:
            continue
        try:
            j = json.loads(_hakem_indir(UEFA_MAC.format(UEFA_KOD[l], 2000 + int(kod[2:]), gunler[0] - timedelta(days=1),
                                                        gunler[-1] + timedelta(days=1)), klasor, f"uefa_{l}.json"))
        except Exception as h:
            hata.append(f"UEFA {l}: {str(h)[:120]}")
            continue
        v = []
        for x in j if isinstance(j, list) else (j.get("data") or j.get("matches") or []):
            ad = next((((r.get("person") or {}).get("translations") or {}).get("name", {}).get("EN")
                       for r in x.get("referees") or [] if r.get("role") == "REFEREE"), None)
            try:
                g = date.fromisoformat(str((x.get("kickOffTime") or {}).get("date") or "")[:10])
            except ValueError:
                continue
            UEFA_YAKIN.setdefault(l, []).append({"tarih": g, "id": str(x.get("id") or ""),
                                                 "ev": (x.get("homeTeam") or {}).get("internationalName") or "",
                                                 "dep": (x.get("awayTeam") or {}).get("internationalName") or ""})
            if ad:
                v.append({"tarih": g, "ev": (x.get("homeTeam") or {}).get("internationalName") or "",
                          "dep": (x.get("awayTeam") or {}).get("internationalName") or "", "hakem": ad,
                          "sari": None, "oynandi": x.get("status") == "FINISHED", "kaynak": "UEFA"})
        if v:
            kayit[l] = v
    # sarı kartı yazmayan kaynakların oynanmış maçlarına kartı bizim maç verimizden ekle
    for l, v in kayit.items():
        _kart_ekle(v, ham.get(l))
    if TFF_KAYIT:
        kayit["T1"] = list(TFF_KAYIT)
    for l, v in kayit.items():
        HAKEM_BILGI["kaynak"][v[0]["kaynak"]] += 1
    return kayit


def hakem_ortalamalari(kayit, ham):
    """Lig -> bu sezon maç başına sarı kart (hakem kaynağının kendi sayımı; azsa bizim maç verimiz)."""
    ort = {}
    for l, v in kayit.items():
        s_ = [k["sari"] for k in v if k["sari"] is not None]
        if len(s_) < 20:
            s_ = [sayi(r.get("HY")) + sayi(r.get("AY")) for r in ham.get(l) or []
                  if sayi(r.get("HY")) is not None and sayi(r.get("AY")) is not None]
        if len(s_) >= 20 and sum(s_):
            ort[l] = sum(s_) / len(s_)
    return ort


def hakem_carpani(v):
    """v: [(sarı, o maçın lig ortalaması)]. Az maçta 1'e yaklaşan katsayı (TFF ile aynı, 15 maçlık ön değer)."""
    if not v:
        return 1.0
    e_ = sum(b for _, b in v) / len(v)
    return (sum(a for a, _ in v) + HAKEM_ON * e_) / (sum(b for _, b in v) + HAKEM_ON * e_)


def hakem_sinamasi(kayit, ort):
    """Bu sezonun maçlarında, sırayla ve yalnız o güne kadarki bilgiyle: sarı kartı lig ortalaması mı, hakem katsayılı
    ortalama mı daha iyi tahmin etti. Lig -> (maç başına Poisson log-olabilirlik farkı toplamı, maç sayısı)."""
    tum = sorted((k["tarih"], l, hakem_anahtari(k["hakem"]), k["sari"]) for l, v in kayit.items() if l in ort
                 for k in v if k["sari"] is not None)
    once, top, say, sonuc = {}, Counter(), Counter(), {}
    for _, l, h, y in tum:
        if say[l] >= 10:
            mu0 = top[l] / say[l]
            if say[l] >= 30 and once.get(h) and mu0 > 0:
                mu1 = mu0 * hakem_carpani(once[h])
                f, n = sonuc.get(l, (0.0, 0))
                sonuc[l] = (f + y * math.log(mu1 / mu0) - (mu1 - mu0), n + 1)
            once.setdefault(h, []).append((y, mu0))
        top[l] += y
        say[l] += 1
    return sonuc


def hakem_ekle(gelecek, ham, kod, klasor):
    """Süper Lig dışındaki maçlara açıklanan hakemi ve bu sezonki kart eğilimini ekler. Katsayı kart tahminine,
    yalnız o ligde (az maçlı ligde bütün liglerde) sezon içi sınama iyileşme gösterdiyse katılır."""
    HAKEM_BILGI.update(hata=[], sinama={}, kaynak=Counter(), anahtar=None)
    UEFA_YAKIN.clear()
    kayit = hakem_kayitlari(gelecek, ham, kod, klasor)
    HAKEM_BILGI["kayit"] = kayit
    if not kayit:
        return 0
    ort = hakem_ortalamalari(kayit, ham)
    sinama = hakem_sinamasi(kayit, ort)
    HAKEM_BILGI["sinama"] = sinama
    genel = (sum(f for f, _ in sinama.values()), sum(n for _, n in sinama.values()))

    def uygula(l):
        f, n = sinama.get(l, (0.0, 0))
        if n >= 30:
            return f >= 0
        return genel[0] >= 0 if genel[1] >= 30 else True  # yöntem Süper Lig'de sınandı (85 maç)

    gecmis = {}
    for l, v in kayit.items():
        for k in v:
            if l in ort and k["sari"] is not None:
                gecmis.setdefault(hakem_anahtari(k["hakem"]), []).append((l, k["sari"], ort[l]))
    bulunan = 0
    for m in gelecek:
        l, g = m["Div"], tarih(m["Date"])
        if l == "T1" or l not in kayit or not g:
            continue
        k = _mac_bul(kayit[l], m["HomeTeam"], m["AwayTeam"], g, lambda k: (k["tarih"], k["ev"], k["dep"]))
        if not k:
            continue
        v = gecmis.get(hakem_anahtari(k["hakem"]), [])
        m["hakem"] = k["hakem"]
        bulunan += 1
        yazi = f"Hakem ({k['kaynak']}): {k['hakem']}."
        if v:
            dagilim = Counter(LIGLER.get(x[0], x[0]) for x in v)
            yazi += (f" Bu sezon yönettiği {len(v)} maçta ({', '.join(f'{a} {b}' for a, b in dagilim.most_common())}) "
                     f"maç başına {sum(x[1] for x in v) / len(v):.1f} sarı kart; aynı maçlarda ligin ortalaması "
                     f"{sum(x[2] for x in v) / len(v):.1f}.")
            c = hakem_carpani([(x[1], x[2]) for x in v])
            m["hakem_egilim"] = c  # sayfada gösterim için (tahmine katılmasa da)
            if l in AVRUPA:
                yazi += " Avrupa maçlarında kart verimiz olmadığı için yüzdeye katılmadı."
            elif uygula(l):
                m["hakem_carpan"] = c
                yazi += f" Kart tahminine az maçta küçültülerek katıldı (etki %{(c - 1) * 100:+.0f})."
            else:
                yazi += " Bu ligde hakem etkisi sezon içi sınamada tahmini iyileştirmediği için yüzdeye katılmadı."
        else:
            yazi += " Bu sezon kart verisi olan maçı yok; yüzdeye katılmadı."
        m["hakem_not"] = [yazi]
    return bulunan


# ---- UEFA'nın resmi maç ve istatistik servisleri: Avrupa kupası maçlarının devre skoru, şut, korner, kart ----
UEFA_LISTE = ("https://match.uefa.com/v5/matches?competitionId={}&seasonYear={}&fromDate={}&toDate={}"
              "&order=ASC&offset={}&limit=100")
UEFA_ISTAT = "https://matchstats.uefa.com/v1/team-statistics/{}"
_UEFA_ALAN = {"attempts": ("HS", "AS"), "attempts_on_target": ("HST", "AST"), "corners": ("HC", "AC"),
              "yellow_cards": ("HY", "AY"), "red_cards": ("HR", "AR"), "fouls_committed": ("HF", "AF"),
              "expected_goals": ("HxG", "AxG"), "xg": ("HxG", "AxG")}
UEFA_BILGI = {}


def _uefa_iy(x):
    """Devre skoru, maçın gol olaylarından (ev, dep). Kendi kalesine gol iki yorumla denenir; gollerin toplamı maç
    skorunu tutmazsa devre skoru yazılmaz (yanlış veri olmasın)."""
    ev_id, dep_id = str((x.get("homeTeam") or {}).get("id")), str((x.get("awayTeam") or {}).get("id"))
    skor = (x.get("score") or {}).get("regular") or (x.get("score") or {}).get("total") or {}
    try:
        h, a = int(skor.get("home")), int(skor.get("away"))
    except (TypeError, ValueError):
        return None
    goller = (x.get("playerEvents") or {}).get("scorers") or []
    for ters in (True, False):
        top, iy, tamam = [0, 0], [0, 0], True
        for g in goller:
            tid = str(g.get("teamId"))
            yan = 0 if tid == ev_id else 1 if tid == dep_id else None
            if yan is None:
                tamam = False
                break
            if ters and g.get("goalType") == "OWN_GOAL":
                yan = 1 - yan
            if g.get("phase") not in ("FIRST_HALF", "SECOND_HALF"):
                continue
            top[yan] += 1
            iy[yan] += g.get("phase") == "FIRST_HALF"
        if tamam and top == [h, a]:
            return iy
    return None


UNDERSTAT_LIG = {"E0": "EPL", "SP1": "La_liga", "I1": "Serie_A", "D1": "Bundesliga", "F1": "Ligue_1"}
XG = {"gecerli": False, "not": ""}  # xG sınaması sonucu


def _understat_indir(us, yil):
    """Understat lig verisi: bu sezon oynanmış maçlar [(ev, dep, ev xG, dep xG, tarih)]. Sitenin kendi veri adresi
    (getLeagueData; tarayıcının arka planda çağırdığı, sıkıştırılmış JSON); birkaç başlık biçimi denenir."""
    import gzip, zlib
    ref = f"https://understat.com/league/{us}/{yil}"
    turler = (
        {"User-Agent": "python-requests/2.32.3", "Accept-Encoding": "gzip, deflate", "Accept": "*/*",
         "X-Requested-With": "XMLHttpRequest", "Referer": ref},
        {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 "
                       "Safari/537.36", "Accept": "application/json, text/javascript, */*; q=0.01",
         "Accept-Encoding": "gzip, deflate", "X-Requested-With": "XMLHttpRequest", "Referer": ref,
         "Accept-Language": "en-US,en;q=0.9"},
    )
    maclar, notlar = None, []
    for i_, bas in enumerate(turler):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://understat.com/getLeagueData/{us}/{yil}",
                                                               headers=bas), timeout=30) as r:
                ham_, kodlama = r.read(), (r.headers.get("Content-Encoding") or "").lower()
            if kodlama == "gzip" or ham_[:2] == b"\x1f\x8b":
                ham_ = gzip.decompress(ham_)
            elif kodlama == "deflate":
                ham_ = zlib.decompress(ham_)
            j_ = json.loads(ham_)
            maclar = j_.get("dates") if isinstance(j_, dict) else None
            if maclar:
                notlar.append(f"biçim {i_ + 1} çalıştı")
                break
            notlar.append(f"biçim {i_ + 1}: maç yok")
        except ValueError:
            notlar.append(f"biçim {i_ + 1}: JSON değil ({len(ham_)} bayt)")
        except Exception as h:
            notlar.append(f"biçim {i_ + 1}: {str(h)[:60]}")
    XG["teshis"] = "; ".join(notlar)
    cikti = []
    for x in maclar or []:
        try:
            if x.get("isResult") in (True, "true", 1):
                cikti.append([x["h"]["title"], x["a"]["title"], float(x["xG"]["h"]), float(x["xG"]["a"]),
                              str(x.get("datetime", ""))[:10]])
        except (KeyError, TypeError, ValueError):
            continue
    return cikti


def understat_ekle(lig, maclar, kod, klasor):
    """Beş büyük ligde bu sezonun maçlarına gol beklentisi (HxG/AxG). Günde iki kez indirilir. Eşlenen maç sayısı."""
    us = UNDERSTAT_LIG.get(lig)
    if not us:
        return 0
    dosya = (Path(klasor) if klasor else veri_klasoru()) / f"xg2_{lig}_{kod}.json"
    try:
        on = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        on = {"zaman": 0, "maclar": []}
    if not klasor and time.time() - on.get("zaman", 0) > 12 * 3600:
        yeni = _understat_indir(us, 2000 + int(kod[:2]))
        if yeni:
            on = {"zaman": time.time(), "maclar": yeni}
            try:
                dosya.write_text(json.dumps(on, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
        else:
            XG["not"] = (XG["not"] + f" {us} alınamadı.").strip()
            try:
                dosya.write_text(json.dumps({"zaman": time.time(), "maclar": on.get("maclar") or []}), encoding="utf-8")
            except Exception:
                pass
    if not on["maclar"]:
        return 0
    bizim = {t for r in maclar for t in (r["HomeTeam"], r["AwayTeam"])}
    es = ad_esle(bizim, {x[0] for x in on["maclar"]} | {x[1] for x in on["maclar"]})
    ters = {v[0]: t for t, v in es.items() if len(v) == 1}
    idx = {(ters.get(x[0]), ters.get(x[1])): x for x in on["maclar"]}
    n = 0
    for r in maclar:
        x = idx.get((r["HomeTeam"], r["AwayTeam"]))
        if x and sayi(r.get("FTHG")) is not None:
            r["HxG"], r["AxG"] = x[2], x[3]
            n += 1
    return n


def xg_sinamasi(ligler):
    """Bu sezonun xG'si olan maçlarında, her maçın toplam golünü o maçtan önceki maçlardan tahmin: ev sahibinin
    evindeki, deplasmanın deplasmandaki maçlarının (en az 5) ham gol / isabetli şut / xG ortalaması. Ortalama kare
    hata karşılaştırılır; xG ham golden ve (ölçülebildiyse) isabetli şuttan iyiyse yorumda ve kontrollerde xG
    kullanılır."""
    hata = {"ham": [0.0, 0], "şut": [0.0, 0], "xG": [0.0, 0]}
    hata_sutlu = {"ham": [0.0, 0], "xG": [0.0, 0]}  # isabetli şut da olan maçlarda (adil kıyas)
    for maclar in ligler:
        rows = sorted((r for r in maclar if sayi(r.get("FTHG")) is not None and r.get("HxG") is not None
                       and tarih(r.get("Date"))), key=lambda r: tarih(r["Date"]))
        sutlu = [r for r in rows if sayi(r.get("HST")) is not None and sayi(r.get("AST")) is not None]
        donusum = (sum(sayi(r["FTHG"]) + sayi(r["FTAG"]) for r in sutlu)
                   / max(1.0, sum(sayi(r["HST"]) + sayi(r["AST"]) for r in sutlu))) if len(sutlu) >= 60 else None
        if len(rows) < 60:
            continue
        ev, dep = {}, {}
        for r in rows:
            h, a = sayi(r["FTHG"]), sayi(r["FTAG"])
            e, d = ev.get(r["HomeTeam"], []), dep.get(r["AwayTeam"], [])
            if len(e) >= 5 and len(d) >= 5:
                tahmin = {ad_: (sum(x[j] for x in e) / len(e) + sum(x[j] for x in d) / len(d)) / 2
                          for ad_, j in (("ham", 0), ("xG", 2))}
                sut_ok = all(x[1] is not None for x in e + d)
                if sut_ok:
                    tahmin["şut"] = (sum(x[1] for x in e) / len(e) + sum(x[1] for x in d) / len(d)) / 2
                for ad_, p in tahmin.items():
                    hata[ad_][0] += (p - h - a) ** 2
                    hata[ad_][1] += 1
                    if sut_ok and ad_ in hata_sutlu:
                        hata_sutlu[ad_][0] += (p - h - a) ** 2
                        hata_sutlu[ad_][1] += 1
            s_ = (donusum * (sayi(r["HST"]) + sayi(r["AST"])) if donusum and sayi(r.get("HST")) is not None
                  and sayi(r.get("AST")) is not None else None)
            satir = (h + a, s_, r["HxG"] + r["AxG"])
            ev.setdefault(r["HomeTeam"], []).append(satir)
            dep.setdefault(r["AwayTeam"], []).append(satir)
    if hata["xG"][1] < 150:
        return None
    sonuc = {a: x[0] / x[1] for a, x in hata.items() if x[1]}
    sut_iyi = hata["şut"][1] >= 100 and hata_sutlu["xG"][1] and \
        hata["şut"][0] / hata["şut"][1] < hata_sutlu["xG"][0] / hata_sutlu["xG"][1]
    XG["gecerli"] = sonuc["xG"] < sonuc["ham"] and not sut_iyi
    return sonuc, hata["xG"][1]


def _mesafe(k1, k2):
    """İki konum arası km (büyük daire)."""
    from math import radians, sin, cos, asin, sqrt
    la1, lo1, la2, lo2 = map(radians, (k1[0], k1[1], k2[0], k2[1]))
    return 2 * 6371 * asin(sqrt(sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2))


UEFA_KONUM = {}  # takım (UEFA adı) -> kendi sahasının konumu (Avrupa maçlarındaki iç saha maçlarından)
UEFA_ZEMIN = {}  # takım (UEFA adı) -> stadyumun zemin bilgisi (suni çim mi)


def deplasman_yolu(m):
    """Avrupa maçında deplasman takımının kendi stadyumundan bu maça yolu (km) ya da None."""
    def konum(t):
        if t in UEFA_KONUM:
            return UEFA_KONUM[t]
        aday = [k_ for k_ in UEFA_KONUM if _ayni_takim(t, k_)]
        return UEFA_KONUM[aday[0]] if len(aday) == 1 else None
    a, b = konum(m["AwayTeam"]), konum(m["HomeTeam"])
    return _mesafe(a, b) if a and b else None



def uefa_verisi_ekle(lig, maclar, kod, klasor, simdi):
    """UEFA'nın resmi servislerinden bu sezonun oynanmış maçları: devre skoru (gol olaylarından) ve iki takımın şut,
    isabetli şut, korner, sarı/kırmızı kart, faul sayıları. Oynanmış maçların verisi önbellekte tutulur (bir kez
    indirilir); bulunanlar maç verimize eklenir. Böylece Avrupa maçlarında yarı bahisleri ve oyun tarzı (şut, korner,
    kart) gerçek veriye dayanır."""
    dosya = (Path(klasor) if klasor else veri_klasoru()) / f"uefa_{lig}_{kod}.json"
    try:
        on = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        on = {"son": None, "maclar": {}}
    bilgi = UEFA_BILGI.setdefault(lig, {"hata": []})
    if not klasor:
        bugun = simdi.date()
        bas = date(2000 + int(kod[:2]), 8, 15)  # play-off turu ve lig aşaması
        if on.get("son") and any(v.get("konum") for v in on["maclar"].values()):
            bas = max(bas, date.fromisoformat(on["son"]) - timedelta(days=4))
        offset = 0
        while offset < 1000:
            try:
                j = json.loads(_hakem_indir(UEFA_LISTE.format(UEFA_KOD[lig], 2000 + int(kod[2:]), bas, bugun, offset),
                                            None, ""))
            except Exception as h:
                bilgi["hata"].append(f"maç listesi: {str(h)[:100]}")
                break
            liste = j if isinstance(j, list) else (j.get("data") or j.get("matches") or [])
            for x in liste:
                if x.get("status") != "FINISHED":
                    continue
                mid = str(x.get("id"))
                v = on["maclar"].get(mid) or {"ist": None}
                v.update(tarih=str((x.get("kickOffTime") or {}).get("date") or "")[:10],
                         ev=(x.get("homeTeam") or {}).get("internationalName") or "",
                         dep=(x.get("awayTeam") or {}).get("internationalName") or "",
                         ev_id=str((x.get("homeTeam") or {}).get("id")), dep_id=str((x.get("awayTeam") or {}).get("id")),
                         iy=_uefa_iy(x))
                geo = ((x.get("stadium") or {}).get("geolocation") or {})
                if geo.get("latitude") is not None and geo.get("longitude") is not None:
                    v["konum"] = [float(geo["latitude"]), float(geo["longitude"])]
                zemin = (x.get("stadium") or {}).get("pitch")
                if zemin:
                    v["zemin"] = str(zemin)[:80]
                on["maclar"][mid] = v
            if len(liste) < 100:
                break
            offset += 100
        on["son"] = str(bugun)
        eksik = sorted((mid for mid, v in on["maclar"].items() if v.get("ist") is None),
                       key=lambda mid: on["maclar"][mid]["tarih"], reverse=True)[:120]

        def al(mid):
            try:
                return mid, json.loads(_hakem_indir(UEFA_ISTAT.format(mid), None, ""))
            except Exception as h:
                return mid, h

        if not eksik and on["maclar"]:  # teşhis: istatistik servisindeki alan adları (ör. gol beklentisi var mı)
            eksik_ = max(on["maclar"], key=lambda mid: on["maclar"][mid]["tarih"])
            _, j_ = al(eksik_)
            if not isinstance(j_, Exception):
                bilgi["adlar"] = sorted({str(s_.get("name")) for t in (j_ if isinstance(j_, list) else [])
                                         for s_ in (t.get("statistics") or [])})
        with ThreadPoolExecutor(6) as hv:
            gelen = list(hv.map(al, eksik))
        for mid, j in gelen:
            v = on["maclar"][mid]
            if isinstance(j, Exception):
                bilgi["hata"].append(f"istatistik: {str(j)[:100]}")
                continue
            ist = {}
            for t in j if isinstance(j, list) else []:
                yan = 0 if str(t.get("teamId")) == v["ev_id"] else 1 if str(t.get("teamId")) == v["dep_id"] else None
                for s_ in (t.get("statistics") or []) if yan is not None else []:
                    alan = _UEFA_ALAN.get(s_.get("name"))
                    if alan and sayi(s_.get("value")) is not None:
                        ist[alan[yan]] = sayi(s_.get("value"))
            try:
                eski = (bugun - date.fromisoformat(v["tarih"])).days > 2
            except ValueError:
                eski = True
            v["ist"] = ist if len(ist) >= 6 else ({} if eski else None)  # boşsa iki gün sonra bir daha denenmez
        try:
            dosya.write_text(json.dumps(on, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    gun = {}
    for r in maclar:
        if tarih(r["Date"]):
            gun.setdefault(tarih(r["Date"]), []).append(r)
    al_ = lambda r: (tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"])
    iy_say = ist_say = 0
    for v in on["maclar"].values():
        try:
            g = date.fromisoformat(v["tarih"])
        except (KeyError, ValueError):
            continue
        r = _mac_bul([r for d in (-1, 0, 1) for r in gun.get(g + timedelta(days=d), [])], v["ev"], v["dep"], g, al_)
        if not r:
            continue
        if v.get("iy") and sayi(r.get("HTHG")) is None:
            r["HTHG"], r["HTAG"] = v["iy"]
            iy_say += 1
        if v.get("ist"):
            for k, deger in v["ist"].items():
                if sayi(r.get(k)) is None:
                    r[k] = deger
            ist_say += 1
    bilgi.update(mac=len(on["maclar"]), iy=iy_say, ist=ist_say)
    for v in on["maclar"].values():  # takımların kendi saha konumu (deplasman yolculuğu için)
        if v.get("konum") and v.get("ev"):
            UEFA_KONUM[v["ev"]] = v["konum"]
        if v.get("zemin") and v.get("ev"):
            UEFA_ZEMIN[v["ev"]] = v["zemin"]
    bilgi["konum"] = sum(1 for v in on["maclar"].values() if v.get("konum"))
    return maclar


UEFA_KADRO = "https://match.uefa.com/v5/matches/{}/lineups"


def _uefa_on_bir(j, yan):
    """Resmi kadro cevabından ilk 11 [(oyuncu no, ad)] ve takım numarası."""
    t = (j or {}).get("homeTeam" if yan == 0 else "awayTeam") or {}
    v = []
    for o in t.get("field") or []:
        p = o.get("player") or {}
        ad = p.get("internationalName") or ((p.get("translations") or {}).get("name") or {}).get("EN") or ""
        if p.get("id") and ad:
            v.append((str(p["id"]), ad))
    return v, str((t.get("team") or {}).get("id") or "")


def uefa_ilk11(gelecek, kod, simdi):
    """UEFA'nın resmi ilk 11'leri (maçtan yaklaşık 1 saat önce yayınlanır). Takımın son 3 Avrupa maçının ilk 11'iyle
    karşılaştırılır: o maçların en az 2'sinde ilk 11'de olup bugün olmayanlar yazılır; 4 ya da fazlası rotasyon
    sayılır (bahis şirketlerinin oranlarına henüz yansımamış olabilir). Dönüş: ilk 11'i bulunan maç sayısı."""
    dosyalar, n = {}, 0
    for m in gelecek:
        lig = m["Div"]
        if lig not in AVRUPA or not UEFA_YAKIN.get(lig):
            continue
        try:
            bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        except (KeyError, ValueError):
            continue
        if not timedelta(minutes=-10) <= bas - simdi <= timedelta(hours=2):
            continue  # kadro maçtan yaklaşık 1 saat önce açıklanır
        k = _mac_bul(UEFA_YAKIN[lig], m["HomeTeam"], m["AwayTeam"], tarih(m["Date"]),
                     lambda k: (k["tarih"], k["ev"], k["dep"]))
        if not k or not k.get("id"):
            continue
        try:
            j = json.loads(_hakem_indir(UEFA_KADRO.format(k["id"]), None, ""))
        except Exception:
            continue
        bugun = [_uefa_on_bir(j, yan) for yan in (0, 1)]
        if any(len(x[0]) != 11 for x in bugun):
            continue  # henüz açıklanmadı
        n += 1
        if lig not in dosyalar:
            yol = veri_klasoru() / f"uefa_{lig}_{kod}.json"
            try:
                dosyalar[lig] = (yol, json.loads(yol.read_text(encoding="utf-8")))
            except Exception:
                dosyalar[lig] = (yol, {"maclar": {}})
        onceki = dosyalar[lig][1].get("maclar", {})
        notlar, eksik = [], {}
        for yan, (on_bir, tid) in enumerate(bugun):
            takim = (m["HomeTeam"], m["AwayTeam"])[yan]
            gecmis = sorted(((mid, v) for mid, v in onceki.items() if tid in (v.get("ev_id"), v.get("dep_id"))),
                            key=lambda x: x[1].get("tarih", ""))[-3:]
            kadrolar = []
            for mid, v in gecmis:
                if not (v.get("xi") or {}).get(tid):
                    try:
                        jj = json.loads(_hakem_indir(UEFA_KADRO.format(mid), None, ""))
                        v["xi"] = {t_: x_ for x_, t_ in (_uefa_on_bir(jj, 0), _uefa_on_bir(jj, 1)) if len(x_) == 11}
                    except Exception:
                        continue
                if (v.get("xi") or {}).get(tid):
                    kadrolar.append({p_: ad_ for p_, ad_ in v["xi"][tid]})
            yazi = f"{takim} ilk 11 (UEFA, resmi): " + ", ".join(ad_ for _, ad_ in on_bir) + "."
            if len(kadrolar) >= 2:
                sayim = Counter(p_ for x in kadrolar for p_ in x)
                duzenli = {p_ for p_, c in sayim.items() if c >= 2}
                yok = [next(x[p_] for x in kadrolar if p_ in x) for p_ in duzenli - {p_ for p_, _ in on_bir}]
                if yok:
                    yazi += (f" Son {len(kadrolar)} Avrupa maçının düzenli ilk 11 oyuncularından bugün oynamayanlar: "
                             + ", ".join(sorted(yok)) + ".")
                    if len(yok) >= 4:
                        eksik[yan] = len(yok)
                else:
                    yazi += " Son Avrupa maçlarının düzenli ilk 11'i sahada."
            notlar.append(yazi)
        m["ilk11_resmi"] = notlar
        if eksik:
            m["uefa_eksik"] = eksik
    for yol, on in dosyalar.values():
        try:
            yol.write_text(json.dumps(on, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    return n


# ---- bigballsdata.com: 5 büyük ligde açıklanan ilk 11'ler (ücretsiz anahtar) ----
BBS = "https://api.bigballsdata.com/v1/stored/matches"
BBS_LIGLER = {"E0": "epl", "SP1": "laliga", "I1": "serie-a", "D1": "bundesliga", "F1": "ligue-1"}
BBS_AD = {"man": "manchester", "utd": "united", "spurs": "tottenham", "internazionale": "inter",
          "nott'm": "nottingham", "munchen": "munich"}
BBS_BOS = {"fc", "cf", "sc", "ac", "as", "rc", "ca", "ud", "cd", "sv", "de", "the", "club", "ssc", "afc"}


def ad_parcalari(ad):
    x = "".join(c for c in unicodedata.normalize("NFKD", ad.lower()) if not unicodedata.combining(c))
    return {BBS_AD.get(w, w) for w in re.split(r"[^a-z0-9']+", x) if w} - BBS_BOS


def _yapi(v, d=0):
    """Tanınmayan bir cevabın yapısı (anahtarlar ve türler), kayda yazmak için."""
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {_yapi(x, d + 1) if d < 2 else type(x).__name__}" for k, x in list(v.items())[:8]) + "}"
    if isinstance(v, list):
        return f"[{len(v)} öğe" + (f": {_yapi(v[0], d + 1)}" if v and d < 2 else "") + "]"
    return type(v).__name__ + (f"={str(v)[:40]!r}" if isinstance(v, str) else "")


def avrupa_sakatlari(detay, gelecek, yurtici, klasor, soru=False):
    """Avrupa kupası maçındaki takımların sakat/cezalı listesi, takımın kendi liginin kaynağından: İngiliz takımları
    resmi FPL verisinden, İspanya, İtalya, Almanya, Fransa takımları BBS'den. Bulunan liste (ve FPL'nin muhtemel ilk
    11'i) Avrupa maçına da yazılır. Dönüş: listesi bulunan takım sayısı."""
    takimlar = [(m["Div"], t, yurtici.get((m["Div"], t)), m) for m in gelecek if m["Div"] in AVRUPA
                for t in (m["HomeTeam"], m["AwayTeam"])]
    takimlar = [(lig, t, y, m) for lig, t, y, m in takimlar if y]
    if not takimlar:
        return [], []
    if not klasor and any(y[0] == "E0" for _, _, y, _ in takimlar) and not any(k[0] == "E0" for k in detay.sakat):
        try:
            detay.fpl(klasor)
        except Exception as h:
            UYARILAR.append(f"Premier League sakat listesi alınamadı: {h}")
    buyuk4 = [(lig, t, y, m) for lig, t, y, m in takimlar if y[0] in ("SP1", "I1", "D1", "F1")
              and (y[0], y[1]) not in detay.kadro]
    if buyuk4:
        anahtar = ("test" if (Path(klasor) / "bbs.json").exists() else "") if klasor else sakat_anahtari(soru)
        if anahtar:
            detay.bbs([{"Div": y[0], "HomeTeam": y[1], "AwayTeam": y[1], "Date": m["Date"]} for _, _, y, m in buyuk4],
                      anahtar, klasor)
    bulunan, eksik = [], []
    for lig, t, (l_, t_), _ in takimlar:
        bulundu = False
        for sozluk in (detay.sakat, detay.kadro, detay.ilk11, detay.oyuncu):
            if (l_, t_) in sozluk:
                sozluk[(lig, t)] = sozluk[(l_, t_)]
                bulundu = True
        if (l_, t_) in detay.yalniz_isim:
            detay.yalniz_isim.add((lig, t))
        if bulundu:
            bulunan.append(t)
        elif l_ in ("E0", "SP1", "I1", "D1", "F1"):
            eksik.append(f"{t} ({t_}" + (f": {detay.bbs_mesaj[(l_, t_)]}" if (l_, t_) in detay.bbs_mesaj else "") + ")")
    return bulunan, eksik


def bbs_al(yol, anahtar):
    istek = urllib.request.Request(BBS + yol, headers={"x-api-key": anahtar, "User-Agent": "kupon-uygulamasi/1.0"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        return json.loads(r.read())


def bbs_kadrolar(havuz, anahtar, al=bbs_al):
    """Yaklaşan maçların yayınlanmış ilk 11'lerini m["ilk11_resmi"] alanına yazar."""
    listeler, hata = {}, 0
    for m, _ in havuz:
        lig = BBS_LIGLER.get(m["Div"])
        gun = tarih(m["Date"])
        if not lig or hata >= 3 or (gun - datetime.now(TR).date()).days > 1:  # kadro maça yakın yayınlanır
            continue
        try:
            if (lig, gun) not in listeler:
                v = al(f"?sport=football&league={lig}&date={gun.isoformat()}&tz=Europe%2FIstanbul&limit=50", anahtar)
                listeler[(lig, gun)] = v.get("data") or []
            aranan = [ad_parcalari(m["HomeTeam"]), ad_parcalari(m["AwayTeam"])]
            en, puan = None, 0
            for x in listeler[(lig, gun)]:
                ortak = [len(a & ad_parcalari(str((x.get(y) or {}).get("name") or "")))
                         for a, y in zip(aranan, ("home", "away"))]
                if all(ortak) and sum(ortak) > puan:
                    en, puan = x, sum(ortak)
            if not en or not en.get("id"):
                continue
            v = al(f"/{urllib.parse.quote(str(en['id']))}/lineups", anahtar)
            notlar = []
            for yan, ad in (("home", m["HomeTeam"]), ("away", m["AwayTeam"])):
                on_bir = [str(o["name"]) for o in (v.get("data") or {}).get(yan) or []
                          if o.get("starter") and o.get("name")]
                if len(on_bir) == 11:
                    notlar.append(f"{ad} ilk 11 (BigBalls, yayınlandı): " + ", ".join(on_bir) + ".")
            if notlar:
                m["ilk11_resmi"] = notlar
        except Exception as h:
            hata += 1
            if hata == 3:
                UYARILAR.append(f"İlk 11 bilgisi alınamadı: {h!r}")


# ---- Football Edge: La Liga, Serie A, Bundesliga, Ligue 1 takım xG'leri ----
# Sitenin indirme notu: "free to reuse, a credit to Football Edge is appreciated"
XG_CSV = "https://footballedgeuk.co.uk/data/ratings.csv"
XG_LIGLER = {"La Liga": "SP1", "Serie A": "I1", "Bundesliga": "D1", "Ligue 1": "F1", "Premier League": "E0",
             "Championship": "E1"}
XG_AD = dict(x.split("=") for x in (  # Football Edge adı=bizdeki ad
    "Barcelona=FC Barcelona|Atletico Madrid=Atlético de Madrid|Alaves=Deportivo Alavés|Sevilla=Sevilla FC|"
    "Espanyol=RCD Espanyol de Barcelona|Osasuna=CA Osasuna|Celta Vigo=Celta|Deportivo La Coruna=RC Deportivo|"
    "Valencia=Valencia CF|Elche=Elche CF|Racing Santander=R. Racing Club|Levante=Levante UD|Getafe=Getafe CF|"
    "Malaga=Málaga CF|Villarreal=Villarreal CF|"
    "Inter=Internazionale|AS Roma=Roma|AC Milan=Milan|"
    "Bayern München=FC Bayern München|Bayer Leverkusen=Bayer 04 Leverkusen|1899 Hoffenheim=TSG Hoffenheim|"
    "FSV Mainz 05=1. FSV Mainz 05|SV Elversberg=SV 07 Elversberg|Union Berlin=1. FC Union Berlin|"
    "Werder Bremen=SV Werder Bremen|"
    "Paris Saint Germain=Paris Saint-Germain|Lens=RC Lens|Toulouse=Toulouse FC|Lorient=FC Lorient|"
    "Lyon=Olympique Lyonnais|Monaco=AS Monaco|Lille=LOSC Lille|Estac Troyes=ESTAC Troyes|Rennes=Stade Rennais FC|"
    "Strasbourg=RC Strasbourg Alsace|Le Mans=Le Mans FC|Nice=OGC Nice|Marseille=Olympique de Marseille|"
    "Le Havre=Havre Athletic Club|Angers=Angers SCO|Auxerre=AJ Auxerre"
).split("|"))


def xg_al():
    """xG tablosu: 12 saat önbellekte; alınamazsa (zaman aşımı) bir kez daha denenir, olmazsa son kayıt kullanılır
    (20.12: sayfada "xG verisi alınamadı: timed out" uyarısı çıkıyordu; xG günde bir değişir)."""
    dosya = veri_klasoru() / "xg.csv"
    try:
        if time.time() - dosya.stat().st_mtime < 12 * 3600:
            return dosya.read_text(encoding="utf-8")
    except OSError:
        pass
    hata = None
    for bekle in (0, 5):
        time.sleep(bekle)
        try:
            istek = urllib.request.Request(XG_CSV, headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
            with urllib.request.urlopen(istek, timeout=40) as r:
                metin = r.read().decode("utf-8-sig")
            try:
                dosya.write_text(metin, encoding="utf-8")
            except OSError:
                pass
            return metin
        except Exception as h:
            hata = h
    try:
        if time.time() - dosya.stat().st_mtime < 7 * 86400:
            print(f"xG tablosu alınamadı ({hata}); {(time.time() - dosya.stat().st_mtime) / 3600:.0f} saatlik kayıt kullanıldı")
            return dosya.read_text(encoding="utf-8")
    except OSError:
        pass
    raise hata


def xg_ekle(detay, sezon, al=xg_al):
    """Takımların maç başı xG'sini ekler. detay.xg toplam tutar, gösterirken maç sayısına bölünür."""
    try:
        satirlar = list(csv.DictReader(io.StringIO(al())))
        yil = f"20{sezon[:2]}/{sezon[2:]}"
        bizim = {}
        for (l_, t_) in detay.gecmis:
            bizim.setdefault(l_, set()).add(t_)
        es = {}  # Football Edge adı -> bizdeki ad (önce elle yazılan karşılıklar, sonra ad eşleme)
        for lig in set(XG_LIGLER.values()):
            onlar = {x["team"] for x in satirlar if XG_LIGLER.get(x["league"]) == lig}
            for t_, v in ad_esle(bizim.get(lig, set()), onlar - set(XG_AD)).items():
                if len(v) == 1:
                    es[(lig, v[0])] = t_
        for x in satirlar:
            lig = XG_LIGLER.get(x["league"])
            if not lig or x["season"] != yil:
                continue
            takim = XG_AD.get(x["team"]) or es.get((lig, x["team"])) or x["team"]
            n = len(detay.gecmis.get((lig, takim), []))
            if not n:
                continue
            if (lig, takim) not in detay.xg:  # Premier Lig'de resmi FPL verisi öncelikli
                detay.xg[(lig, takim)] = (float(x["xgf_per_game"]) * n, float(x["xga_per_game"]) * n)
                detay.xg_kaynak.setdefault(lig, "Football Edge")
            try:
                detay.xpuan[(lig, takim)] = (float(x["points"]), float(x["xpoints"]), int(float(x["played"])))
            except (KeyError, ValueError):
                pass
    except Exception as h:
        print(f"xG verisi alınamadı: {type(h).__name__}: {h}")  # xG yardımcı bilgi: sayfaya uyarı yazılmaz


def golcu_ekle(detay, lig, sezon, klasor):
    """Gol dosyasında oyuncu adı olan liglerde (şu an Bundesliga) takım golcüleri."""
    try:
        satirlar = oku(lig, "goals", sezon, klasor)
    except Exception:
        return
    onceki, say = {}, {}
    for x in satirlar:
        mac = (x["date"], x["home"], x["away"])
        ev, dep = sayi(x.get("score_home")), sayi(x.get("score_away"))
        if ev is None or dep is None:
            continue
        o_ev, o_dep = onceki.get(mac, (0, 0))
        onceki[mac] = (ev, dep)
        if x.get("scorer") and (ev > o_ev) != (dep > o_dep):
            say.setdefault(x["home"] if ev > o_ev else x["away"], Counter())[x["scorer"]] += 1
    toplam = Counter()
    for c in say.values():
        toplam.update(c)
    for takim, c in say.items():
        # iki takıma da yazılan isimler (kendi kalesine) yalnızca çoğunlukta olduğu takımda sayılır
        v = [(o, n) for o, n in c.most_common() if n > toplam[o] - n][:4]
        if v:
            detay.oyuncu[(lig, takim)] = [f"{takim} golcüleri (bu sezon): "
                                          + ", ".join(f"{o} {n} gol" for o, n in v) + "."]


def takim_dosyasi(maclar, takim, ic_saha):
    """Takımın bu sezonki maçlarından çıkarılabilen her şey. ic_saha None: tüm maçlar."""
    v = []  # (maç, kendi öneki, rakip öneki)
    for r in maclar:
        if sayi(r.get("FTHG")) is None or sayi(r.get("FTAG")) is None:
            continue
        if r["HomeTeam"] == takim and ic_saha is not False:
            v.append((r, "H", "A"))
        elif r["AwayTeam"] == takim and ic_saha is not True:
            v.append((r, "A", "H"))
    if not v:
        return {}
    v.sort(key=lambda x: tarih(x[0]["Date"]))

    def ort(sutun, rakip=False):
        x = [sayi(r.get(sutun.format(o=(o if rakip else k)))) for r, k, o in v]
        x = [a for a in x if a is not None]
        return f"{sum(x) / len(x):.1f}" if x else "-"

    def yuzde(kosul):
        x = [kosul(r, k, o) for r, k, o in v]
        x = [a for a in x if a is not None]
        return f"%{100 * sum(x) / len(x):.0f}" if x else "-"

    def gol(r, k, iy=""):
        return sayi(r.get(f"HT{k}G" if iy else f"FT{k}G"))

    def yari(f):
        return lambda r, k, o: None if gol(r, k, 1) is None or gol(r, o, 1) is None else f(r, k, o)

    sonuclar_ = ["G" if gol(r, k) > gol(r, o) else "B" if gol(r, k) == gol(r, o) else "M" for r, k, o in v]
    d_ = {"Maç sayısı": str(len(v)),
          "Galibiyet-beraberlik-mağlubiyet": "-".join(str(sonuclar_.count(x)) for x in "GBM"),
          "Maç başına puan": f"{(3 * sonuclar_.count('G') + sonuclar_.count('B')) / len(v):.2f}",
          "Form (son 5 görünür, sola kaydır: eskiler)": form_seridi(
              [(tarih(r["Date"]), gol(r, k), gol(r, o), k == "H") for r, k, o in v]),
          "Attığı gol": ort("FT{o}G"), "Yediği gol": ort("FT{o}G", True),
          "İlk yarıda attığı": ort("HT{o}G"), "İlk yarıda yediği": ort("HT{o}G", True),
          "İkinci yarıda attığı": "-", "İkinci yarıda yediği": "-",
          "Gol yemediği maç": yuzde(lambda r, k, o: gol(r, o) == 0),
          "Gol atamadığı maç": yuzde(lambda r, k, o: gol(r, k) == 0),
          "Karşılıklı gol olan": yuzde(lambda r, k, o: gol(r, k) > 0 and gol(r, o) > 0),
          "2.5 üst biten": yuzde(lambda r, k, o: gol(r, k) + gol(r, o) > 2),
          "Devreyi önde kapattığı": yuzde(yari(lambda r, k, o: gol(r, k, 1) > gol(r, o, 1))),
          "Şut": ort("{o}S"), "Rakibin şutu": ort("{o}S", True),
          "İsabetli şut": ort("{o}ST"), "Rakibin isabetli şutu": ort("{o}ST", True),
          "Korner": ort("{o}C"), "Rakibin korneri": ort("{o}C", True),
          "Faul": ort("{o}F"), "Sarı kart": ort("{o}Y"), "Kırmızı kartlı maç": yuzde(
              lambda r, k, o: None if sayi(r.get(k + "R")) is None else sayi(r.get(k + "R")) > 0)}
    for isim, sira in (("İkinci yarıda attığı", 0), ("İkinci yarıda yediği", 1)):
        x = [gol(r, (k, o)[sira]) - gol(r, (k, o)[sira], 1) for r, k, o in v if gol(r, (k, o)[sira], 1) is not None]
        if x:
            d_[isim] = f"{sum(x) / len(x):.1f}"
    dk = [[int(t.split("+")[0]) for t in str(r.get("DK") or "").split(",") if t.split("+")[0].strip().isdigit()]
          for r, _, _ in v]
    dk = [x for x in dk if x]
    d_["75. dakikadan sonra gol olan maç"] = f"%{100 * sum(max(x) > 75 for x in dk) / len(dk):.0f}" if dk else "-"
    d_["İlk golün ortalama dakikası"] = f"{sum(min(x) for x in dk) / len(dk):.0f}" if dk else "-"
    return d_


def mac_dosyasi(detay, m):
    """Açılır tablo: iki takımın tüm verileri yan yana."""
    e = html.escape
    maclar = detay.tum.get(m["Div"], [])
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    sutunlar = [takim_dosyasi(maclar, ev, True), takim_dosyasi(maclar, dep, False),
                takim_dosyasi(maclar, ev, None), takim_dosyasi(maclar, dep, None)]
    adlar = next((list(x) for x in sutunlar if x), [])
    if not adlar:
        return ""
    satir = "".join(f"<tr><td>{e(a)}</td>" + "".join(
        f"<td>{x.get(a) if isinstance(x.get(a), HamHTML) else e(x.get(a, '-'))}</td>" for x in sutunlar) + "</tr>"
                    for a in adlar if any(x.get(a, "-") != "-" for x in sutunlar))
    notlar = []
    tablo_ = {}
    for r in maclar:
        h, a = sayi(r.get("FTHG")), sayi(r.get("FTAG"))
        if h is None or a is None:
            continue
        for t, f, y in ((r["HomeTeam"], h, a), (r["AwayTeam"], a, h)):
            x = tablo_.setdefault(t, [0, 0])
            x[0] += 3 if f > y else 1 if f == y else 0
            x[1] += f - y
    sira = sorted(tablo_, key=lambda t: (-tablo_[t][0], -tablo_[t][1]))
    if m["Div"] not in AVRUPA and ev in tablo_ and dep in tablo_:
        notlar.append(f"Puan durumu (hesaplanan): {ev} {sira.index(ev) + 1}. ({tablo_[ev][0]} puan), "
                      f"{dep} {sira.index(dep) + 1}. ({tablo_[dep][0]} puan).")
    ara = [f"{r['Date']} {r['HomeTeam']} {r['FTHG']}-{r['FTAG']} {r['AwayTeam']}" for r in maclar
           if {r["HomeTeam"], r["AwayTeam"]} == {ev, dep} and sayi(r.get("FTHG")) is not None]
    notlar.append("Bu sezon aralarındaki maç: " + ("; ".join(ara) if ara else "yok") + ".")
    oran = []
    for ad, secim in (("1", "home"), ("X", "draw"), ("2", "away")):
        k = ("home_draw_away", "full_time", None, secim)
        if k in m.get("oran", {}):
            ilk = m.get("acilis", {}).get(k)
            oran.append(f"{ad}: {f'{ilk:.2f} → ' if ilk else ''}{m['oran'][k]:.2f}")
    if oran:
        notlar.append("Maç sonucu oranları (açılış → şimdi): " + ", ".join(oran) + ".")
    beklenti = piyasa_beklentisi(m)
    if beklenti:
        notlar.append("En olası skorlar (oranlardan hesaplandı): " + ", ".join(
            f"{i}-{j} (%{100 * p:.0f})" for (i, j), p in skor_tahmini(beklenti)) + ".")
    for t in (ev, dep):
        v = seriler(maclar, t)
        if v:
            notlar.append(f"{t} devam eden serileri: " + ", ".join(v) + ".")
    if m.get("hava"):
        notlar.append("Maç saatinde hava (Open-Meteo): " + m["hava"] + ".")
    notlar += m.get("tff", []) + m.get("hakem_not", []) + m.get("ilk11_resmi", [])
    for t in (ev, dep):
        notlar += detay.oyuncu.get((m["Div"], t), [])
    eksik = [] if m.get("tff") or m.get("hakem") else ["hakem"]
    for t in (ev, dep):
        x, n = detay.xg.get((m["Div"], t)), len(detay.gecmis.get((m["Div"], t), []))
        if x and n:
            notlar.append(f"{t} xG ({detay.xg_kaynak.get(m['Div'], '')}): maç başına {x[0] / n:.2f} beklenen gol, "
                          f"rakiplerine {x[1] / n:.2f}.")
        if (m["Div"], t) in detay.ilk11:
            notlar.append(f"{t} muhtemel ilk 11 (en çok ilk 11 başlayan hazır oyuncular, resmi kadro değil): "
                          + ", ".join(detay.ilk11[(m["Div"], t)]) + ".")
    if not all((m["Div"], t) in detay.xg for t in (ev, dep)):
        eksik.append("xG")
    if m["Div"] != "E0" and not (m.get("tff") or m.get("ilk11_resmi")):
        eksik.append("ilk 11")
    if not m.get("hava"):
        eksik.append("hava durumu")
    if eksik:
        notlar.append("Ücretsiz kaynak bulunamayanlar: " + ", ".join(eksik) + ".")
    kars = ""
    for ad, gorunen in (("Maç başına puan", "Puan"), ("Attığı gol", "Attığı gol"), ("Yediği gol", "Yediği gol"),
                        ("2.5 üst biten", "2.5 üst biten"), ("Karşılıklı gol olan", "Karşılıklı gol"),
                        ("Gol yemediği maç", "Gol yemediği"), ("İsabetli şut", "İsabetli şut"), ("Korner", "Korner"),
                        ("Sarı kart", "Sarı kart")):
        a_, b_ = sutunlar[0].get(ad, "-"), sutunlar[1].get(ad, "-")
        try:
            x, y = float(a_.replace("%", "")), float(b_.replace("%", ""))
        except ValueError:
            continue
        pay = 50 if x + y == 0 else 100 * x / (x + y)
        kars += (f"<div class='kars-s'><b>{e(a_)}</b><div><span>{gorunen}</span><div class='kars-c'>"
                 f"<i style='width:{pay:.0f}%'></i><i style='width:{100 - pay:.0f}%'></i></div></div><b>{e(b_)}</b></div>")
    if kars:
        kars = (f"<p><small>{e(ev)} iç sahada (mor), {e(dep)} deplasmanda (sarı); bu sezon maç başına</small></p>"
                f"<div class='kars'>{kars}</div>")
    return ("<details><summary>Maçın tüm verileri</summary>" + kars + "<div style='overflow-x:auto'><table>"
            f"<tr><th>Veri (maç başına)</th><th>{e(ev)}<br><small>iç saha</small></th>"
            f"<th>{e(dep)}<br><small>deplasman</small></th><th>{e(ev)}<br><small>tümü</small></th>"
            f"<th>{e(dep)}<br><small>tümü</small></th></tr>{satir}</table></div><p><small>"
            + "<br>".join(map(e, notlar)) + "</small></p></details>")


def sut_yazisi(detay, m):
    yazi, maclar = [], detay.lig_maclari.get(m["Div"], [])
    for takim, yer, metin in ((m["HomeTeam"], 0, "iç sahada"), (m["AwayTeam"], 1, "deplasmanda")):
        v = [x for x in maclar if x[yer] == takim and None not in x[4:8]]
        if v:
            ort = lambda i: sum(x[i] for x in v) / len(v)
            yazi.append(f"{takim} {metin} maç başına {ort(4 + yer):.0f} şut, {ort(6 + yer):.1f} isabetli şut, "
                        f"{ort(2 + yer):.1f} gol; rakiplerine {ort(7 - yer):.1f} isabetli şut veriyor "
                        f"({len(v)} maç).")
    return yazi


def anlati(detay, m, s):
    """Seçimin nedeni, düz cümlelerle."""
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    on = round(s[2] * 10)
    yazi = [f"Tutma ihtimali %{s[2] * 100:.0f}. Yani böyle 10 bahsin yaklaşık {on} tanesi tutar, {10 - on} tanesi yatar."]
    if bahis_kosulu(s[0]):
        yazi += sut_yazisi(detay, m) + eslesme_yazisi(detay, m)
        l = detay.beklenti.get((m["Div"], ev, dep))
        if l:
            l = l[1]
            q = sum(v for sk, v in skor_dagilimi(*l, yari_payi(detay, m)).items()
                    if bahis_kosulu(s[0])(*sk))
            yazi.append(f"Rakip güçleri hesaba katılınca beklenen gol {ev} {l[0]:.1f}, {dep} {l[1]:.1f}; "
                        f"bu hesaba göre bahsin ihtimali %{q * 100:.0f} "
                        + ("(oranlarla uyumlu)." if abs(q - s[2]) <= 0.05 else
                           "(oranlardan daha iyimser)." if q > s[2] else "(oranlardan daha karamsar)."))
            yazi.append(f"En az bir gol atma ihtimali: {ev} %{100 * (1 - math.exp(-l[0])):.0f}, "
                        f"{dep} %{100 * (1 - math.exp(-l[1])):.0f}.")
        x = [(t, detay.xg.get((m["Div"], t)), len(detay.gecmis.get((m["Div"], t), []))) for t in (ev, dep)]
        if all(v and n for _, v, n in x):
            yazi.append("Maç başına xG: " + ", ".join(f"{t} {v[0] / n:.2f} (yediği {v[1] / n:.2f})"
                                                      for t, v, n in x) + ".")
        else:
            yazi.append("Bu lig için xG verisi yok; az maça dayanan ortalamalar kesin sayılmaz.")
        if m.get("hava"):
            yazi.append(f"Maç saatinde hava: {m['hava']}.")
    if m.get("tff") or m.get("hakem_not"):
        yazi.append((m.get("tff") or m["hakem_not"])[0])
    if m.get("ilk11_resmi"):
        yazi.append("İlk 11 yayınlandı; maç tablosundan kontrol et.")
        tam = all((m["Div"], t) in detay.kadro and (m["Div"], t) not in detay.yalniz_isim for t in (ev, dep))
        yazi.append("Kadro: " + detay.ilgi(m, s[0]) if tam else
                    "Kadro: bu lig için güvenilir sakatlık verisi yok, maç öncesi kadroyu kontrol et.")
    else:
        yazi.append(s[4].replace(" Oran tahminidir.", ""))
    if s[7]:
        yazi.append(f"Oranı tahmini: İddaa en az {1 / s[2]:.2f} vermiyorsa oynama.")
    return " ".join(yazi)


def mantik_bolumu(havuz, ham, detay):
    e = html.escape
    secimler = [(m, r, len(sec)) for m, sec in havuz
                if (r := [x for x in en_mantiklilar(detay, m, sec) if ters_dusmez(detay, m, x[0])])]
    if not secimler:
        return ""
    secimler.sort(key=lambda x: -x[1][0][2])

    def oran(x):
        return f"{'≈' if x[7] else ''}{x[1]:.2f}"

    satirlar = ""
    for m, r, sayi_ in secimler:
        ilk = r[0]
        digerleri = "".join(f"<li>{e(x[0])} · oran {oran(x)} · ihtimal %{100 * x[2]:.0f}</li>" for x in r[1:4])
        satirlar += (f"<tr class='bacak'><td>{e(m['Date'])} {e(m['Time'])}<br><small>{e(LIGLER[m['Div']])}</small></td>"
                     f"<td>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</td><td class='ad'><b>{e(ilk[0])}</b></td>"
                     f"<td class='oran'>{oran(ilk)}<br><small>değer sınırı {1 / ilk[2]:.2f}</small></td>"
                     f"<td class='risk'>{risk(ilk[2])}</td></tr>"
                     f"<tr class='ayrinti'><td colspan='5'>{bacak_ayrinti(detay, m, ilk)}"
                     f"<p class='neden'><small>Bu maçta {sayi_} seçenek tarandı; oranı 1.40-2.20 arasında olup geçmişin de "
                     f"desteklediği bahisler içinde beklenen kaybı en düşük olan bu.</small></p>"
                     f"<details><summary>Sıradaki seçenekler</summary><ul>{digerleri}</ul></details></td></tr>")
    return ("<section><h2>Her maçın en mantıklı bahsi</h2><p><small>Kupon değil: her maç için tek başına en az kayıp "
            "beklenen bahis.</small></p><table class='bacaklar'>" + satirlar +
            "</table><p><small>≈ işaretli oranlar tahminidir; İddaa'daki oranla karşılaştır. En mantıklı bahis de "
            "kazanç garantisi değildir.</small></p></section>")


def adaylar(fikstur, stats, detay, ham):
    sonuc = []
    for m in fikstur:
        st = stats.get(m.get("Div"))
        beklenti = st and beklenen_goller(st, detay, m)
        if not beklenti:
            continue
        dagilim = skor_dagilimi(*beklenti, yari_payi(detay, m))
        piyasa_gol = piyasa_beklentisi(m)
        piyasa_dagilimi = skor_dagilimi(*piyasa_gol, yari_payi(detay, m)) if piyasa_gol else None
        secenekler = []
        for tur, toplam, liste in BAHISLER:
            oranlar = [m["oran"].get(k) for _, k, _ in liste]
            if not all(oranlar):
                continue
            pay = sum(1 / o for o in oranlar) / toplam
            if not 0.97 <= pay <= 1.45:  # tutarsız oran grubu kullanılmaz
                continue
            temiz = arindir(oranlar) if toplam == 1 else [(1 / o) / pay for o in oranlar]
            for (ad, anahtar, kosul), o, q_ in zip(liste, oranlar, temiz):
                model = sum(q for skor, q in dagilim.items() if kosul(*skor))
                piyasa = min(q_, 0.98)
                p = piyasa  # geçmiş sınamada oranlar modelden daha isabetli çıktı
                yari_not = ""
                if anahtar[1] in ("first_half", "second_half") and piyasa_dagilimi:
                    # yarı pazarlarında (az oynanan, payı yüksek) kendi oranı bu sezon daha az isabetli: 470 maçta maç
                    # sonucu + gol oranlarından gelen skor dağılımı sonuca göre daha iyi (log-kayıp farkı -0.018/maç)
                    pd_ = sum(q for skor, q in piyasa_dagilimi.items() if kosul(*skor))
                    p = piyasa = min(2 / 3 * pd_ + 1 / 3 * piyasa, 0.98)
                    yari_not = (f" Yarı oranları bu sezon maç oranlarından daha az isabetli çıktığı için maç sonucu ve "
                                f"gol oranlarından hesaplanan %{pd_ * 100:.0f} ile harmanlandı: %{p * 100:.0f}.")
                neden = (f"Modelin ihtimali %{model * 100:.0f}, oranların gösterdiği %{min(q_, 0.98) * 100:.0f}.{yari_not} "
                         f"Gol beklentisi: {m['HomeTeam']} {beklenti[0]:.1f}, {m['AwayTeam']} {beklenti[1]:.1f}. "
                         + gerceklesme(detay, m, kosul))
                ilk = m.get("acilis", {}).get(anahtar)
                if ilk and abs(o / ilk - 1) >= 0.05:
                    neden += f" Oran açılışta {ilk:.2f} idi, şimdi {o:.2f}."
                isabet, mac = gecmis_sayisi(detay, m, kosul)
                secenekler.append((ad, o, p, tur, neden, kategori(ad), (isabet + 6 * piyasa) / (mac + 6), False, model, piyasa))
        if piyasa_gol:
            for ad, kosul in TUREV:
                p = sum(q for skor, q in piyasa_dagilimi.items() if kosul(*skor))
                if 0.15 <= p <= 0.80:
                    secenekler.append((ad, round(0.92 / p, 2), p, "türev",
                                       f"Oranlardan hesaplanan gol beklentisi: {m['HomeTeam']} {piyasa_gol[0]:.1f}, "
                                       f"{m['AwayTeam']} {piyasa_gol[1]:.1f}. " + gerceklesme(detay, m, kosul)
                                       + " Oran tahminidir.", kategori(ad), p, True))
        for ad, a, b, cizgiler in ISTATISTIKLER:
            for c in cizgiler:
                t = istatistik_tahmini(ham.get(m["Div"], []), m["HomeTeam"], m["AwayTeam"], a, b, (c,),
                                       m.get("hakem_carpan", 1.0))
                # üst sınır 0.92 (20.12): çizgiden uzak, güvenli çizgiler de seçenek olsun (eskiden 0.75'te kesiliyordu,
                # bu yüzden 3.9 kart beklenen maçta 5.5 Alt hiç aday olamıyor, 4.5 Alt seçiliyordu)
                if t and 0.30 <= t[1] <= 0.92:
                    secenekler.append((f"{ad} {t[0]}", round(0.92 / t[1], 2), t[1], "istatistik",
                                       t[2] + " Oran tahminidir.", kategori(ad), t[1], True))
        secenekler = [x for x in secenekler if x[1] >= 1.05]  # daha düşüğü oynamaya değmez
        if secenekler:
            sonuc.append((m, secenekler))
            detay.secenekler[(m["Div"], m["HomeTeam"], m["AwayTeam"])] = secenekler
    return sonuc


KART = 3


def kategori(ad):
    """0 taraf, 1 gol, 2 yarı, 3 kart, 4 korner/şut."""
    if "sarı kart" in ad.lower() or ad.startswith("Toplam kart") or ad == KIRMIZI:
        return KART
    if "korner" in ad.lower() or "şut" in ad or "faul" in ad:
        return 4
    if ad.startswith(("İlk yarı", "İkinci yarı")):
        return 2
    if ad.endswith((" Alt", " Üst")) or ad.startswith(("Karşılıklı", "Toplam")):
        return 1
    return 0


def alt_benzeri(ad):
    """Az olsun diyen bahis (… Alt, karşılıklı gol Yok): modelin günlük eğilimi yön yön ölçülür."""
    return ad.endswith(" Alt") or ad.endswith("gol Yok")


def ust_benzeri(ad):
    return ad.endswith(" Üst") or ad.endswith("gol Var")


MODEL_SAPMA = {}  # (kategori, yön) -> bugünkü adaylarda modelin (ve sezonun) piyasadan ortalama farkı: ayıklanır
GOL_SAPMA = [0.0]  # bugünkü maçlarda rakip gücü modelinin toplam gol beklentisi − oranların gol beklentisi (ortalama)


def skor_duzeltme_tani(havuz, detay):
    """Bugünkü maçlarda skor modeli kör nokta düzeltmesinin (SKOR_F1/F2) seçeneklere ortalama etkisi (puan)."""
    adlar = ("Karşılıklı gol Var", "Deplasman 0.5 Üst", "Maç sonucu X", "2.5 Üst", "4.5 Alt", "Handikap (0:1) 1",
             "Handikap (0:1) X", "İkinci yarı 0.5 Üst")
    fark, n = dict.fromkeys(adlar, 0.0), 0
    for m, _ in havuz:
        l_ = piyasa_beklentisi(m) if m.get("oran") else None
        if not l_:
            continue
        pay = yari_payi(detay, m)
        D1, D0 = skor_dagilimi(l_[0], l_[1], pay), skor_dagilimi(l_[0], l_[1], pay, duz=False)
        n += 1
        for ad in adlar:
            k = bahis_kosulu(ad)
            if k:
                fark[ad] += sum(q for c, q in D1.items() if k(*c)) - sum(q for c, q in D0.items() if k(*c))
    if n:
        print(f"Skor modeli kör nokta düzeltmesi ({n} maç; 31.390 maçta öğrenildi, görmediği 9.197 maçta 143 seçeneğin "
              "125'inde isabeti artırdı), bugün ortalama: " + ", ".join(f"{ad} {100 * v / n:+.1f}" for ad, v in fark.items()))


def model_sapmasi_ayikla(havuz, detay):
    """Kullanıcı itirazı (21.12): "neredeyse ful Alt oynuyor; onlarca bahis var, bir tanesine takılmış". Nedeni:
    kontrollerin çoğu (onay, kaynak uyumu, "kendi hesabımız zor buluyor") modelin ve sezon sıklığının oranlardan
    düşük olmamasını istiyor. Model gün boyu bütün maçlarda golü oranlardan az görünce her Üst bahsi elenir, Alt kalır.
    Gerçek sonuçlar oranları haklı çıkarıyor (kaydedilen 900 İddaa Alt/Üst bahsinde Alt %46.6 tuttu, oranlar %46.7
    demişti). Bu yüzden her bahis ailesinde (tür × yön) modelin ve sezonun bugünkü ortalama farkı ayıklanır: maçlar
    arasındaki göreli fark (bu maçta golü daha az görüyor) kalır, herkese aynı yönde kayan genel eğilim gider."""
    MODEL_SAPMA.clear()
    fark = {}
    for m, sec in havuz:
        for s in sec:
            if s[7] or len(s) <= 9 or not s[9]:
                continue
            yon = "Alt" if alt_benzeri(s[0]) else "Üst" if ust_benzeri(s[0]) else None
            if yon:
                fark.setdefault((s[5], yon), []).append((s[8] - s[9], s[6] - s[9]))
                fark.setdefault((m["Div"], s[5], yon), []).append((s[8] - s[9], s[6] - s[9]))
    for k, v in fark.items():
        if len(v) >= 8:
            MODEL_SAPMA[k] = (max(-0.10, min(0.10, sum(x for x, _ in v) / len(v))),
                              max(-0.10, min(0.10, sum(y for _, y in v) / len(v))), len(v))
    gl = []
    for m, _ in havuz:
        l_ = (detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"])) or (None, None))[1]
        pl = piyasa_beklentisi(m) if m.get("oran") else None
        if l_ and pl:
            gl.append(sum(l_) - sum(pl))
    GOL_SAPMA[0] = max(-0.5, min(0.5, sum(gl) / len(gl))) if len(gl) >= 5 else 0.0
    yeni = []
    for m, sec in havuz:
        v = []
        for s in sec:
            yon = "Alt" if alt_benzeri(s[0]) else "Üst" if ust_benzeri(s[0]) else None
            d = (MODEL_SAPMA.get((m["Div"], s[5], yon)) or MODEL_SAPMA.get((s[5], yon))) if yon else None
            if d and not s[7] and len(s) > 9:
                s = s[:6] + (min(0.99, max(0.01, s[6] - d[1])), s[7], min(0.99, max(0.01, s[8] - d[0]))) + s[9:]
            v.append(s)
        yeni.append((m, v))
        detay.secenekler[(m["Div"], m["HomeTeam"], m["AwayTeam"])] = v
    ad_ = {0: "taraf", 1: "gol", 2: "yarı", 3: "kart", 4: "korner/şut"}
    print("Modelin bugünkü genel eğilimi (ayıklandı; model − oran, sezon − oran, puan): "
          + (", ".join(f"{LIGLER.get(k[0], k[0]) + ' ' if len(k) == 3 else ''}{ad_.get(k[-2], k[-2])} {k[-1]} "
                       f"{100 * a:+.1f}/{100 * b:+.1f} ({n})"
                       for k, (a, b, n) in sorted(MODEL_SAPMA.items(), key=lambda x: (len(x[0]), str(x[0])))) or "yeterli aday yok")
          + f"; toplam gol beklentisi farkı {GOL_SAPMA[0]:+.2f}")
    return yeni


def onayli(s):
    """Üç kontrol: oran, model ve sezon geçmişi aynı yönde mi?"""
    if s[7]:  # kart, korner, şut: yalnızca geçmiş var
        return s[2] >= 0.55
    model, piyasa = s[8], s[9]
    if s[5] == 0 and s[2] < 0.5:  # maç sonucu: yalnızca açık favori; yazı-tura ve sürpriz sonuçlar kupona girmez
        return False
    return model >= piyasa - 0.03 and s[6] >= piyasa - 0.05


def secim_nedeni(detay, m, s):
    """Sistemin bu bahsi neden aldığı: kontroller, kadro ve elenen en yakın alternatif."""
    satir = []
    isaret_ = lambda tamam: "✔" if tamam else "✘"
    if s[3] == "türev":
        satir.append(f"İhtimal %{s[2] * 100:.0f}: maç sonucu ve gol oranlarından hesaplandı. "
                     "Bu bahsin gerçek oranı kaynakta yok, İddaa'daki orana bak.")
    elif s[7]:
        satir.append(f"{isaret_(s[2] >= 0.55)} Sezon istatistiği: %{s[2] * 100:.0f} (gerçek oran verisi yok).")
    elif len(s) > 9:
        satir.append(f"Oranların gösterdiği ihtimal %{s[9] * 100:.0f}.")
        satir.append(f"{isaret_(s[8] >= s[9] - 0.03)} Model: %{s[8] * 100:.0f}.")
        satir.append(f"{isaret_(s[6] >= s[9] - 0.05)} Sezon geçmişiyle düzeltilmiş ihtimal: %{s[6] * 100:.0f}.")
    if (len(s) > 9 or s[7]) and s[3] != "türev" and not onayli(s):
        satir.append("DİKKAT: bu seçim kontrollerin hepsinden geçmedi; oran hedefi için alındı.")
    tam = all((m["Div"], m[k]) in detay.kadro and (m["Div"], m[k]) not in detay.yalniz_isim
              for k in ("HomeTeam", "AwayTeam"))
    if (kategori(s[0]) in (KART, 4) or s[0].startswith("Kırmızı")):
        satir.append("Kadro: bu tür bahiste karara girmiyor.")
    else:
        satir.append("Kadro: " + detay.ilgi(m, s[0]) if tam else
                     "Kadro: güvenilir veri yok, bu karara girmedi.")
    diger = [x for x in detay.secenekler.get((m["Div"], m["HomeTeam"], m["AwayTeam"]), [])
             if x[0] != s[0] and 0.85 <= x[1] / s[1] <= 1.15]
    if diger:
        x = max(diger, key=lambda x: x[2])
        if not onayli(x):
            sebep = "kontrollerden geçmediği için"
        elif x[2] <= s[2]:
            sebep = "ihtimali daha düşük olduğu için"
        else:
            sebep = "kuponun toplam oranına ve tür çeşitliliğine daha az uyduğu için"
        satir.append(f"En yakın alternatif {x[0]} (oran {x[1]:.2f}, ihtimal %{x[2] * 100:.0f}) {sebep} alınmadı.")
    return satir


def sadelestir(secenekler):
    """Her tür ve oran aralığı için en yüksek ihtimalli seçenek yeterli."""
    en = {}
    for s in secenekler:
        k = (s[5], round(math.log(s[1]) * 12))
        if k not in en or s[2] > en[k][2]:
            en[k] = s
    return list(en.values())


def kupon_kur(havuz, alt, ust, oran_min, oran_max, min_mac, max_mac, onay=True, p_min=0.0, deger=False, kart_sinir=None):
    """Önce yalnızca kontrollerden geçen bahisler; kupon kurulamazsa hepsi (sayfada uyarılır).
    p_min: her bahsin en az bu ihtimalle tutması gerekir (5+ oranlı kuponlarda %50: hiçbir bahis kupona yalnızca
    oranı yükseltmek için girmez)."""
    if onay:
        temiz = [(m, t) for m, s in havuz if (t := [x for x in s if onayli(x)])]
        k = temiz and kupon_kur(temiz, alt, ust, oran_min, oran_max, min_mac, max_mac, False, p_min, deger, kart_sinir)
        if k and len(k[2]) >= min(min_mac, len(havuz)):
            return k
    """Toplam oranı [alt, ust] içinde olan, tutma olasılığı en yüksek karışık kupon.
    Aynı türden en fazla 2 (büyük kuponda 3) bahis; 3+ maçta mümkünse bir kart bahsi."""
    sinir = 2 if max_mac <= 6 else 3
    tah_sinir = 1 if ust <= 60 else 2  # oranı tahmini (İddaa'da farklı olabilecek) bahis sayısı sınırı
    min_mac = max(2, min(min_mac, len(havuz)))  # maçın az olduğu günlerde kupon boş kalmasın
    # hız için en umutlu 16 maç
    havuz = sorted(havuz, key=lambda a: -max(s[1] * s[2] for s in a[1]))[:16]
    durum = {(0, 0, (0, 0, 0, 0, 0, 0)): (0.0, 1.0, [])}
    for m, secenekler in havuz:
        uygun = sadelestir([s for s in secenekler if oran_min <= s[1] <= oran_max and s[2] >= p_min
                            and iddaa_mbs(m, s) <= max_mac])
        yeni = dict(durum)
        for (k, _, sayac), (lp, oran, sec) in durum.items():
            if k == max_mac:
                continue
            for secenek in uygun:
                o, p, c = secenek[1], secenek[2], secenek[5]
                t = oran * o
                # kart bahsi sınırı: gerçek sonuçlar bulguyu doğrularsa (80+ maçta Alt kârlı) kuponda 3 kart bahsi olabilir
                lim_ = sinir + (1 if c == KART and KART_DURUM.get("sn", 0) >= 60 and KART_DURUM.get("sdon", 0) >= 1.0 else 0)
                if c == KART and kart_sinir is not None:
                    lim_ = kart_sinir
                # oranı tahmini bahis sınırı yalnız İddaa'da gerçek oranı olmayanlar için (İddaa oranı varsa tahmin yok)
                tahmini = secenek[7] and (mac_no(m), secenek[0]) not in IDDAA
                if t > ust or sayac[c] >= lim_ or (tahmini and sayac[5] >= tah_sinir):
                    continue
                yeni_sayac = sayac[:c] + (sayac[c] + 1,) + sayac[c + 1:5] + (sayac[5] + bool(tahmini),)
                anahtar = (k + 1, round(math.log(t) * 40), yeni_sayac)
                # değer: tutma ihtimali yerine beklenen dönüş (ihtimal × oran): oranı gerçek ihtimalinden cömert
                # bahisler ve az maç seçilir (her maç payı yeniden keser)
                skor = lp + math.log(p) + (math.log(o) if deger else 0) - CEZA.get((mac_no(m), secenek[0]), 0)
                if anahtar not in yeni or skor > yeni[anahtar][0]:
                    yeni[anahtar] = (skor, t, sec + [(m, secenek)])
        durum = yeni
    sonuc = [(c, v) for (k, _, c), v in durum.items() if k >= min_mac and alt <= v[1] <= ust
             and all(iddaa_mbs(m, s) <= k for m, s in v[2])]
    # aynı ligden en çok 2 bacak (21.12: aynı günün aynı liginden üç kart bacağı birlikte yattı; bir ligin o günkü
    # koşulları — hakem tutumu, hava, veri hatası — bacakları birlikte etkiler); uyan yoksa sınırsız
    lig_sinirli = [x for x in sonuc if max(Counter(m["Div"] for m, _ in x[1][2]).values(), default=0) <= 2]
    sonuc = lig_sinirli or sonuc  # İddaa MBS: bahis en az o kadar maçlı kuponda oynanır
    if max_mac >= 3:
        sonuc = [x for x in sonuc if x[0][KART]] or sonuc
    if not sonuc:
        return None
    _, oran, sec = max((v for _, v in sonuc), key=lambda v: v[0])
    return sum(math.log(s[2]) for _, s in sec), oran, sec  # gösterilen risk cezasız gerçek ihtimal


def risk_sinifi(p):
    r = (1 - p) * 100
    return "r1" if r < 45 else "r2" if r < 70 else "r3"


def risk(p):
    return f"<span class='r {risk_sinifi(p)}'>%{(1 - p) * 100:.1f}</span>"


class HamHTML(str):
    """Kaçışsız basılacak hazır HTML parçası."""


def form_seridi(v):
    """(tarih, attığı, yediği, iç saha mı) eskiden yeniye -> bütün sezonun G/B/M şeridi. Kutu son 5'i gösterir,
    sola kaydırınca eski maçlar görünür; her harfin üstünde tarih, yer ve skor."""
    if not v:
        return HamHTML("-")
    return HamHTML("<span class='form' title='G galibiyet, B beraberlik, M mağlubiyet; sağdaki en yeni, sola kaydır: eski maçlar'>"
                   + "".join(f"<i class='{h}' title='{t:%d.%m} {'iç saha' if ev else 'deplasman'} {int(f)}-{int(a)}'>{h}</i>"
                             for t, f, a, ev in reversed(v) for h in ["G" if f > a else "B" if f == a else "M"]) + "</span>")


def form_rozeti(detay, lig, takim):
    v = takim_maclari(detay.tum.get(lig, []), takim)
    return form_seridi(v) if v else ""


def _bulunma(n):
    """5'inde, 3'ünde, 2'sinde, 6'sında gibi bulunma eki."""
    n = int(n)
    if n % 10 == 0 and n:
        return {10: "unda", 20: "sinde", 30: "unda", 40: "ında", 50: "sinde", 60: "ında", 70: "inde", 80: "inde",
                90: "ında"}.get(n % 100 if n % 100 else 100, "ünde")
    ek = _sayi_eki(n % 10)
    return ek + ("nda" if ek[-1] in "ıu" else "nde")


def _ilk_yari_toplam(r):
    """İlk yarıdaki toplam gol: devre skoru yoksa gol dakikalarından (dakika sayısı skorla tutuyorsa)."""
    hh, ha = sayi(r.get("HTHG")), sayi(r.get("HTAG"))
    if hh is not None and ha is not None:
        return hh + ha
    h, a = sayi(r.get("FTHG")), sayi(r.get("FTAG"))
    dk = [t.split("+")[0].strip() for t in str(r.get("DK") or "").split(",") if t.strip()]
    if h is None or a is None or not all(x.isdigit() for x in dk) or len(dk) != h + a:
        return None
    return sum(int(x) <= 45 for x in dk)


# yalnızca yarıların TOPLAM golüne bakan bahisler: devre skoru yoksa gol dakikalarıyla da değerlendirilebilir
_YARI_TOPLAM = re.compile(r"(İlk yarı|İkinci yarı) (\d+\.5 (Alt|Üst)|Toplam gol (Tek|Çift))|Toplam gol: .*")


def _gecmiste_tuttu(maclar, takim, ic_saha, ad):
    v = []
    for r in maclar:
        if (r["HomeTeam"] if ic_saha else r["AwayTeam"]) != takim:
            continue
        x = bahis_sonucu(ad, r)
        if x is None and _YARI_TOPLAM.fullmatch(ad):
            iy = _ilk_yari_toplam(r)
            if iy is not None:
                x = bahis_sonucu(ad, dict(r, HTHG=iy, HTAG=0))
        if x is not None:
            v.append(x)
    return sum(v), len(v)


def _mac_sayilari(maclar, takim, ic_saha, yari=None):
    """Takımın bu sahadaki maçları için (attığı, yediği) listesi; yari 1: ilk yarı, 2: ikinci yarı."""
    v = []
    for r in maclar:
        if r["HomeTeam"] != takim if ic_saha else r["AwayTeam"] != takim:
            continue
        h, a, hh, ha = (sayi(r.get(k)) for k in ("FTHG", "FTAG", "HTHG", "HTAG"))
        if h is None or a is None:
            continue
        if yari:
            if hh is None or ha is None:
                continue
            h, a = (hh, ha) if yari == 1 else (h - hh, a - ha)
        v.append((h, a) if ic_saha else (a, h))
    return v


def _oran_yazi(v, kosul):
    return f"%{100 * sum(kosul(f, a) for f, a in v) / len(v):.0f}" if len(v) >= 4 else None


_TABLO_ONBELLEK = {}


def _tablo(maclar):
    """puan_tablosu, aynı maç listesi için bir kez hesaplanır."""
    k_ = (id(maclar), len(maclar), tuple(maclar[-1].get(x) for x in ("Date", "HomeTeam", "AwayTeam")) if maclar else None)
    if k_ not in _TABLO_ONBELLEK:
        _TABLO_ONBELLEK[k_] = puan_tablosu(maclar)
    return _TABLO_ONBELLEK[k_]


def benzer_kayitlar(maclar, ev, dep, ad, avrupa=False):
    """Ev sahibinin bugünkü rakibe benzer güçteki takımlara karşı son 3 iç saha maçı ve deplasman takımının benzer
    rakiplere karşı son 3 dış saha maçı: [(takım, iç saha mı, benzerlik yazısı, [(rakip, ev gol, dep gol, bahis tuttu
    mu)])]. Ligde benzerlik puan tablosunun üçte biri; Avrupa kupalarında takımlar farklı liglerden geldiği için
    güç puanı (Elo) farkı 80'den az olan rakipler."""
    if avrupa:
        if ev not in ELO or dep not in ELO:
            return []
        benzer = lambda t, hedef: t in ELO and abs(ELO[t] - ELO[hedef]) <= 80
        yazi = lambda hedef: "güç puanı benzer rakiplere"
    elif ev in ELO and dep in ELO:
        # kullanıcı itirazı (21.12, Deportivo - Real Madrid): "aynı seviyede kimlerle oynamış?" Eskiden puan tablosunun
        # üçte biri “benzer” sayılıyordu: Real Madrid'e karşı 6. sıradaki takımla oynanan maç kıyas oluyordu. Artık
        # güç puanı (Elo) farkı 60'tan az olan rakipler; öyle rakip yoksa kıyas yapılmaz.
        benzer = lambda t, hedef: t in ELO and abs(ELO[t] - ELO[hedef]) <= 60
        yazi = lambda hedef: f"{hedef} seviyesindeki rakiplere"
    else:
        tablo_, sira = _tablo(maclar)
        n = len(sira)
        if n < 9 or ev not in tablo_ or dep not in tablo_:
            return []
        yer = {t: i for i, t in enumerate(sira)}
        benzer = lambda t, hedef: t in yer and abs(yer[t] - yer[hedef]) <= 2
        yazi = lambda hedef: f"puan tablosunda {hedef} ile yakın sıradakilere"
    v = []
    for takim, ic, rakip in ((ev, True, dep), (dep, False, ev)):
        satir = [r for r in maclar if (r["HomeTeam"] if ic else r["AwayTeam"]) == takim
                 and benzer(r["AwayTeam"] if ic else r["HomeTeam"], rakip) and sayi(r.get("FTHG")) is not None]
        satir = sorted(satir, key=lambda r: tarih(r["Date"]))[-3:]
        if not satir:
            continue
        kayit = []
        for r in satir:
            x = bahis_sonucu(ad, r)
            if x is None and _YARI_TOPLAM.fullmatch(ad):
                iy = _ilk_yari_toplam(r)
                x = bahis_sonucu(ad, dict(r, HTHG=iy, HTAG=0)) if iy is not None else None
            kayit.append((r["AwayTeam"] if ic else r["HomeTeam"], sayi(r["FTHG"]), sayi(r["FTAG"]), x))
        v.append((takim, ic, yazi(rakip), kayit))
    return v


def benzer_rakipler(maclar, ev, dep, ad, avrupa=False):
    """benzer_kayitlar'ın okunur hali: “Al Masry evinde (Smouha seviyesindeki rakiplere) Smouha 1-0 ✔”. Bu seviyede
    rakiple oynamamış takım için kıyas olmadığı açıkça yazılır."""
    v = benzer_kayitlar(maclar, ev, dep, ad, avrupa)
    sat = [f"{takim} {'evinde' if ic else 'deplasmanda'} ({ad_}) "
           + ", ".join(f"{r} {h:.0f}-{a:.0f}" + ("" if x is None else " ✔" if x else " ✘") for r, h, a, x in kayit)
           for takim, ic, ad_, kayit in v]
    if ev in ELO and dep in ELO and not avrupa:
        for takim, ic, rakip in ((ev, True, dep), (dep, False, ev)):
            if not any(x[0] == takim and x[1] == ic for x in v):
                sat.append(f"{takim} bu sezon {'evinde' if ic else 'deplasmanda'} {rakip} seviyesinde bir rakiple "
                           "oynamadı; bu kıyas yapılmadı.")
    return sat


def _poisson(k, l):
    return math.exp(-l) * l ** k / math.factorial(k)


_YARI_IZGARA = {}


def yari_tahmini_hesap(maclar, ev, dep, ad, s1):
    """Devre skoru tutulmayan liglerde yarı bahislerinin mantık sağlaması: iki takımın bu sezon bu sahalarda attığı
    ve yediği gollerden (maçın tamamı) beklenen gol bulunur, golün ilk yarıya düşen payıyla yarılara bölünür ve bahsin
    ihtimali hesaplanır. Dönüş: (ihtimal, ilk yarı beklenen gol, ikinci yarı beklenen gol, (ev attığı, ev yediği,
    dep attığı, dep yediği)) ya da None."""
    kosul = bahis_kosulu(ad)
    if not kosul:
        return None
    e, d = _mac_sayilari(maclar, ev, True), _mac_sayilari(maclar, dep, False)
    if len(e) < 4 or len(d) < 4:
        return None
    fe, ae = sum(x[0] for x in e) / len(e), sum(x[1] for x in e) / len(e)
    fd, yd = sum(x[0] for x in d) / len(d), sum(x[1] for x in d) / len(d)
    lh, la = (fe + yd) / 2, (fd + ae) / 2
    k_ = (round(lh, 3), round(la, 3), round(s1, 3))
    if k_ not in _YARI_IZGARA:
        ph1, pa1 = [_poisson(i, lh * s1) for i in range(7)], [_poisson(i, la * s1) for i in range(7)]
        ph2, pa2 = [_poisson(i, lh * (1 - s1)) for i in range(7)], [_poisson(i, la * (1 - s1)) for i in range(7)]
        _YARI_IZGARA[k_] = [(h1 + h2, a1 + a2, h1, a1, w) for h1 in range(7) for a1 in range(7) for h2 in range(7)
                            for a2 in range(7) if (w := ph1[h1] * pa1[a1] * ph2[h2] * pa2[a2]) > 1e-7]
    tut = top = 0.0
    try:
        for h, a, x, y, w in _YARI_IZGARA[k_]:
            r = kosul(h, a, x, y)
            if r is not None:
                top, tut = top + w, tut + w * bool(r)
    except Exception:
        return None
    if top < 0.9:
        return None
    return tut / top, (lh + la) * s1, (lh + la) * (1 - s1), (fe, ae, fd, yd)


# Takımın kendi ilk yarı gol payı. İlk 5 sezonluk sınamada çok güçlü göründü ama sınamada geleceği gören bir hata
# vardı (takım toplamları sonraki maçlarla güncellenen listeydi); düzeltilince etkisi sıfır çıktı (t=-0.2), bu sezonun
# 470 maçında ve eski 21 sezonluk sınamada da yok. "Gölge" modunda kalır: iki tahmin de kaydedilir, yalnız gerçek
# sonuçla en az 300 maçta açıkça (t≥2) daha isabetli çıkarsa devreye girer.
YARI_TAKIM = {"acik": False, "n": 0, "fark": 0.0, "t": 0.0}


def takim_yari_payi(detay, m, lig_payi):
    pay = []
    for t_ in (m["HomeTeam"], m["AwayTeam"]):
        iy = top = n = 0
        for yer in ("ev", "dep"):
            for h, a, hh, ha in detay.skorlar.get((m["Div"], t_, yer), []):
                if hh is not None and ha is not None:
                    iy, top, n = iy + hh + ha, top + h + a, n + 1
        if n < 6:
            return None
        pay.append((iy + 5 * lig_payi) / (top + 5))
    return sinirla(sum(pay) / 2, 0.30, 0.60)


def yari_payi(detay, m, varsayilan=0.45):
    lig_payi = detay.ilk_yari.get(m["Div"], varsayilan)
    if YARI_TAKIM["acik"]:
        return takim_yari_payi(detay, m, lig_payi) or lig_payi
    return lig_payi


def yari_golge_kaydet(havuz, detay, ham, simdi, klasor):
    """Gölge sınama: ilk yarıda gol olur mu, lig payıyla ve takımların kendi payıyla; sonuçla karşılaştırılır."""
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "yari_golge.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for m, _ in havuz:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if simdi >= bas:
            continue
        l_ = piyasa_beklentisi(m) if m.get("oran") else None
        lig_p = detay.ilk_yari.get(m["Div"], 0.45)
        tak_p = takim_yari_payi(detay, m, lig_p)
        if not l_ or tak_p is None:
            continue
        mu = l_[0] + l_[1]
        kayit[f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}"] = [
            round(1 - math.exp(-mu * lig_p), 4), round(1 - math.exp(-mu * tak_p), 4), None]
    sinir = simdi.date() - timedelta(days=200)
    kayit = {a: v for a, v in kayit.items() if (tarih(a.split("|")[0]) or simdi.date()) >= sinir}
    gunluk = {}
    for a, v in kayit.items():
        if v[2] is not None:
            continue
        gun, lig, ev_, dep_ = a.split("|", 3)
        if lig not in gunluk:
            gunluk[lig] = {(r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date"))): r for r in ham.get(lig, [])
                           if sayi(r.get("HTHG")) is not None and sayi(r.get("HTAG")) is not None}
        r = gunluk[lig].get((ev_, dep_, tarih(gun)))
        if r:
            v[2] = int(sayi(r["HTHG"]) + sayi(r["HTAG"]) > 0)
    farklar = []
    for p_l, p_t, t in (v for v in kayit.values() if v[2] is not None):
        L = lambda p: -math.log(min(max(p, 0.01), 0.99) if t else 1 - min(max(p, 0.01), 0.99))
        farklar.append(L(p_l) - L(p_t))
    if len(farklar) >= 30:
        o_ = sum(farklar) / len(farklar)
        sd = math.sqrt(sum((x - o_) ** 2 for x in farklar) / (len(farklar) - 1)) or 1e-9
        YARI_TAKIM.update(n=len(farklar), fark=o_, t=o_ / (sd / math.sqrt(len(farklar))))
        YARI_TAKIM["acik"] = len(farklar) >= 300 and YARI_TAKIM["t"] >= 2.0
    else:
        YARI_TAKIM.update(n=len(farklar))
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass
    print(f"Takım ilk yarı payı (gölge sınama): {len(kayit)} maç kayıtlı, sonuçlanan {YARI_TAKIM['n']}"
          + (f"; takım payı lig payından binde {1000 * YARI_TAKIM['fark']:+.1f} (t={YARI_TAKIM['t']:+.1f})" if YARI_TAKIM['n'] >= 30 else "")
          + ("; DEVREDE" if YARI_TAKIM["acik"] else "; devrede değil (en az 300 maç ve t≥2 gerekir)"))


def ilk_yari_payi(detay):
    """Golün ilk yarıda atılan payı: devre skoru olan bütün liglerin bu sezonki maçlarından (yoksa %44.5)."""
    if getattr(detay, "_yari_payi", None) is None:
        iy = ft = 0
        for maclar in detay.tum.values():
            for r in maclar:
                h, a, x, y = (sayi(r.get(k)) for k in ("FTHG", "FTAG", "HTHG", "HTAG"))
                if None not in (h, a, x, y):
                    iy, ft = iy + x + y, ft + h + a
        detay._yari_payi = iy / ft if ft >= 300 else 0.445
    return detay._yari_payi


def yari_tahmini(detay, m, ad):
    """Yalnızca bu bahsin bu takımların maçlarında doğrudan geçmişi yokken (devre skoru tutulmuyorsa) çalışır."""
    _, n, *_ = gecmis_tutma(detay, m, ad)
    if n >= 5:
        return None
    return yari_tahmini_hesap(detay.tum.get(m["Div"], []), m["HomeTeam"], m["AwayTeam"], ad, ilk_yari_payi(detay))


def kisa_gerekce(detay, m, s):
    """Bu bahis NEDEN seçildi: en fazla 3 kısa madde. 1) bu iki takımın maçlarında bu sonuç ne sıklıkla çıktı,
    2) bahse özgü en önemli sayı, 3) oran yüksekse neden yine de gelebileceği (ya da neden sadece oran için alındığı)."""
    maclar = detay.tum.get(m["Div"], [])
    ev, dep, ad = m["HomeTeam"], m["AwayTeam"], s[0]
    l = detay.beklenti.get((m["Div"], ev, dep))
    bek = "Rakip güçlerine göre"
    if m["Div"] in AVRUPA and m.get("oran") and (pb_ := piyasa_beklentisi(m)):
        l, bek = (None, pb_), "Oranlara göre"  # Avrupa kupasında 5-6 maçlık güç modeli yanıltabilir
    madde = []
    # Avrupa maçında gol bahsinin takım sayıları yorum paragrafında (ligdeki ve Avrupa'daki son 10 maç) yazılıyor:
    # burada 2-3 Avrupa maçından farklı sayılar yazılıp okuyan şaşırtılmaz
    avrupa_yorum = m["Div"] in AVRUPA and bool(
        _gol_cumlesi(m, ad, {i: _yorum_maclari(detay, m, i) for i in (0, 1)}, l[1] if l else None)[0])
    # 1) geçmiş: aynı bahis bu takımların aynı sahadaki maçlarında; benzer güçteki rakiplere karşı skorlarla
    _, _, k1, n1, k2, n2 = gecmis_tutma(detay, m, ad)
    tarz_ = avrupa_tarz_yuzdesi(m, s, detay.baglam.get(mac_no(m), ([], {}))[1])
    if tarz_:  # Avrupa kupasında 5-6 maç az: takımların ligdeki ve Avrupa'daki son maçları
        madde.append(f"İki takımın ligdeki ve Avrupa'daki son maçlarında bu sonuç {tarz_[1]} maçın "
                     f"{tarz_[0]}'{_bulunma(tarz_[0])} oldu (%{100 * tarz_[0] / tarz_[1]:.0f}).")
    elif n1 >= 3 and n2 >= 3:
        cumle = (f"Bu sezon bu sonuç {ev} evindeki {n1} maçın {k1}'{_bulunma(k1)}, "
                 f"{dep} deplasmandaki {n2} maçın {k2}'{_bulunma(k2)} çıktı.")
        benzer = benzer_rakipler(maclar, ev, dep, ad, m["Div"] in AVRUPA)
        if benzer:
            cumle += " Bugünkü rakibe benzer güçtekilere karşı: " + "; ".join(benzer) + "."
        madde.append(cumle)
    # 2) bahse özgü sayı
    yari, govde_ = (1, ad[9:]) if ad.startswith("İlk yarı ") else (2, ad[12:]) if ad.startswith("İkinci yarı ") else (None, ad)
    Yari_adi = {1: "İlk yarıda ", 2: "İkinci yarıda ", None: ""}[yari]
    ort = lambda v, f: sum(f(*x) for x in v) / len(v) if len(v) >= 3 else None
    ozel = ""
    def yari_ort(t, ic):  # (ilk yarı, ikinci yarı) maç başına toplam gol
        v = [(iy, sayi(r["FTHG"]) + sayi(r["FTAG"]) - iy) for r in maclar
             if (r["HomeTeam"] if ic else r["AwayTeam"]) == t and (iy := _ilk_yari_toplam(r)) is not None]
        return (sum(a for a, _ in v) / len(v), sum(b for _, b in v) / len(v)) if len(v) >= 3 else (None, None)
    if ad.startswith("Toplam gol: ") or (yari and _YARI_TOPLAM.fullmatch(ad)):
        (a1, a2), (b1, b2) = yari_ort(ev, True), yari_ort(dep, False)
        i1, i2 = [a1, b1], [a2, b2]
        if None not in i1 + i2:
            ozel = (f"Maç başına gol, ilk yarı / ikinci yarı: {ev} evinde {i1[0]:.1f} / {i2[0]:.1f}, "
                    f"{dep} deplasmanda {i1[1]:.1f} / {i2[1]:.1f}.")
    elif ad.startswith("Toplam gol ") and re.search(r"\d", ad):
        if l:
            ozel = f"{bek} beklenen toplam gol {sum(l[1]):.1f}."
    elif re.fullmatch(r"(\d+\.5) (Alt|Üst)", govde_) or " ve " in ad and re.search(r"\d+\.5 (Alt|Üst)", ad):
        if l and not yari:
            ozel = f"{bek} beklenen toplam gol {sum(l[1]):.1f}."
        elif yari:
            v1 = ort(_mac_sayilari(maclar, ev, True, yari), lambda f, a: f + a)
            v2 = ort(_mac_sayilari(maclar, dep, False, yari), lambda f, a: f + a)
            if v1 is not None and v2 is not None:
                ozel = f"{Yari_adi}maç başına toplam gol: {ev} evinde {v1:.1f}, {dep} deplasmanda {v2:.1f}."
    elif govde_.startswith("Karşılıklı gol") and not yari and not avrupa_yorum:
        e_, d_ = takim_dosyasi(maclar, ev, True), takim_dosyasi(maclar, dep, False)
        if e_ and d_:
            ozel = (f"Gol atamadığı maç oranı: {ev} evinde {e_['Gol atamadığı maç']}, {dep} deplasmanda "
                    f"{d_['Gol atamadığı maç']}; gol yemediği maç oranı {e_['Gol yemediği maç']} ve {d_['Gol yemediği maç']}.")
    elif re.fullmatch(r"(Ev sahibi|Deplasman) (\d+\.5) (Alt|Üst)", govde_) and not avrupa_yorum:
        kim = 0 if govde_.startswith("Ev") else 1
        a_ = ort(_mac_sayilari(maclar, (ev, dep)[kim], kim == 0, yari), lambda f, a: f)
        b_ = ort(_mac_sayilari(maclar, (dep, ev)[kim], kim == 1, yari), lambda f, a: a)
        if a_ is not None and b_ is not None:
            ozel = (f"{Yari_adi}{(ev, dep)[kim]} bu sahada maç başına {a_:.1f} gol atıyor, "
                    f"{(dep, ev)[kim]} maç başına {b_:.1f} gol yiyor.")
    elif "korner" in ad.lower() or "sarı kart" in ad.lower() or "isabetli şut" in ad.lower():
        e_, d_ = takim_dosyasi(maclar, ev, True), takim_dosyasi(maclar, dep, False)
        alan = "Korner" if "korner" in ad.lower() else "Sarı kart" if "sarı kart" in ad.lower() else "İsabetli şut"
        if e_ and d_ and e_.get(alan, "-") != "-" and d_.get(alan, "-") != "-":
            ozel = f"Maç başına {alan.lower()}: {ev} evinde {e_[alan]}, {dep} deplasmanda {d_[alan]}."
            if alan == "Sarı kart" and (m.get("tff") or m.get("hakem_not")):
                ozel += " " + (m.get("tff") or m["hakem_not"])[0]
    elif s[5] == 0 or ad.startswith(("Maç sonucu", "Çifte şans", "Handikap", "İlk yarı/Maç")):
        tablo_, sira = puan_tablosu(maclar)
        if ev in tablo_ and dep in tablo_ and m["Div"] not in AVRUPA:
            ppg = lambda v: sum(_puan(f, a) for f, a in v) / len(v) if v else 0
            ozel = (f"{ev} ligde {sira.index(ev) + 1}., evinde maç başına {ppg(_mac_sayilari(maclar, ev, True)):.1f} puan; "
                    f"{dep} {sira.index(dep) + 1}., deplasmanda {ppg(_mac_sayilari(maclar, dep, False)):.1f} puan alıyor.")
        elif l:
            ozel = f"{bek} beklenen skor {l[1][0]:.1f}-{l[1][1]:.1f}."
    if not madde and not ozel and not avrupa_yorum and (yt := yari_tahmini(detay, m, ad)):
        pt, g1, g2, (fe, ae, fd, yd) = yt
        hangi = {1: f"ilk yarıda beklenen gol {g1:.1f}", 2: f"ikinci yarıda beklenen gol {g2:.1f}",
                 None: f"yarılarda beklenen gol {g1:.1f} ve {g2:.1f}"}[yari]
        ozel = (f"Bu ligde devre skoru tutulmuyor; maçın tamamına bakınca {ev} evinde maç başına {fe:.1f} atıp {ae:.1f} "
                f"yiyor, {dep} deplasmanda {fd:.1f} atıp {yd:.1f} yiyor. Golün %{100 * ilk_yari_payi(detay):.0f}'{_sayi_eki(round(100 * ilk_yari_payi(detay)) % 10)} "
                f"ilk yarıda atıldığına göre {hangi}; bu bahis buna göre yaklaşık %{100 * pt:.0f} tutar"
                + (f", yabancı bahis sitelerinin oranları da %{100 * s[9]:.0f} diyor." if len(s) > 9 and not s[7] else "."))
    if not madde and not ozel and not avrupa_yorum:
        pb = piyasa_beklentisi(m)
        veri_yok = ("Bu iki takımın bu bahsi değerlendirecek kadar maçı yok. " if yari and yari_verisi_var(detay, m["Div"])
                    else "Bu ligde bu bahsin geçmiş verisi yok" + (" (devre skoru tutulmuyor). " if yari else ". "))
        if s[3] == "türev" and pb:
            ozel = (veri_yok + "İhtimal, yabancı bahis sitelerinin maç sonucu ve gol oranlarından hesaplandı: "
                    f"oranlara göre beklenen skor {pb[0]:.1f}-{pb[1]:.1f}.")
        elif not s[7]:
            ozel = (veri_yok + f"İhtimal yabancı bahis sitelerinin oranlarından: yaklaşık "
                    f"%{100 * (s[9] if len(s) > 9 else s[2]):.0f}.")
        elif l:
            ozel = f"{bek} beklenen skor {l[1][0]:.1f}-{l[1][1]:.1f}."
    if ozel:
        madde.append(ozel)
    # 3) oran ve ihtimal: oran yüksekse neden yine de gelebilir?
    piyasa = s[9] if len(s) > 9 and not s[7] else None
    model = s[8] if len(s) > 9 and not s[7] else s[2]
    gecmis = (k1 + k2) / (n1 + n2) if n1 + n2 >= 6 else None  # aynı bahis bu takımların maçlarında
    o = IDDAA.get((mac_no(m), ad), (s[1],))[0]
    if s[2] < 0.5:
        gecer, neden = yuksek_oran_kaniti(detay, m, s)
        if gecer:
            madde.append(f"Oran {o:.2f} yüksek ama bu maçta bu sonuç oranın gösterdiğinden olası: {neden}. Yine de "
                         f"tek başına %{100 * s[2]:.0f} tutar, kuponun riskini artırır.")
        else:
            madde.append(f"Oran {o:.2f}, tutma ihtimali %{100 * s[2]:.0f}: yarıdan az tutar ve takımların verisi bunu "
                         "desteklemiyor; bu yüzden kuponlara alınmaz.")
    elif o >= 1.8:
        destekler = [f"geçmiş maçlarda %{100 * gecmis:.0f}" for _ in [0] if gecmis and gecmis > s[2] + 0.03]
        if piyasa is not None and model > piyasa + 0.02:
            destekler.append(f"hesabımda %{100 * model:.0f}")
        madde.append(f"Oran {o:.2f} yüksek görünse de tutma ihtimali %{100 * s[2]:.0f}"
                     + (f"; {' ve '.join(destekler)} çıkıyor, yani oranın gösterdiğinden sık geliyor." if destekler
                        else ": her 10 bahisten yaklaşık " + f"{round(10 * s[2])} tanesi tutar."))
    else:
        madde.append(f"Oran {o:.2f}, tutma ihtimali %{100 * s[2]:.0f}: her 10 bahisten yaklaşık {round(10 * s[2])} tanesi tutar.")
    sart = ek_sart(ad, ev, dep)
    tarz = tarz_gerekcesi(m, ad)
    if tarz:
        madde = madde[:2] + [tarz] + madde[2:]
    return madde[:3 + bool(tarz)] + ([sart] if sart else [])


def ek_sart(ad, ev, dep):
    """Uzman yorumlarındaki hataların bir kısmı senaryo doğruyken bahsin ek şartından yattı (favori kazandı ama
    ilk yarı 0-0 bitti, ya da tek farkla kazandı). Böyle bahislerde ek şart açıkça yazılır."""
    if ad in ("İlk yarı sonucu 1", "İlk yarı sonucu 2"):
        t = ev if ad.endswith("1") else dep
        return f"Ek şart: {t} ilk yarıyı önde bitirmeli; üstün oynasa bile goller ikinci yarıya kalırsa bu bahis yatar."
    hnd = re.fullmatch(r"Handikap \((\d+):(\d+)\) (1|2)", ad)
    if hnd:
        c = int(hnd[2]) if hnd[3] == "1" else int(hnd[1])
        if c > 0:
            return f"Ek şart: {ev if hnd[3] == '1' else dep} en az {c + 1} farkla kazanmalı; tek farklı galibiyet yetmez."
    bil = re.fullmatch(r"Maç sonucu (1|2) ve (\d+)\.5 Üst", ad)
    if bil:
        return (f"Ek şart: {ev if bil[1] == '1' else dep} kazanması yetmez, maçta en az {int(bil[2]) + 1} gol olmalı.")
    return None

def _ilk_kucuk(x):
    """Cümle ortasına alınırken ilk harf küçük (takım adıyla başlıyorsa olduğu gibi)."""
    return "i" + x[1:] if x.startswith("İki takımın") else x


def _ilk_buyuk(x):
    """Cümle başı büyük harf (Türkçe: i → İ)."""
    return ({"i": "İ", "ı": "I"}.get(x[:1], x[:1].upper()) + x[1:]) if x else x


def bahis_dili(ad, ev, dep):
    """Bahsin düz Türkçesi, yani ne olursa tuttuğu: “Handikap (0:1) 2” → “Copenhagen kaybetmez (kazanır ya da berabere
    kalır)”. Tanınmayan bahiste None."""
    tek = _tek_bahis_dili(ad, ev, dep)
    if tek or " ve " not in ad:
        return tek
    parca = [_tek_bahis_dili(p, ev, dep) for p in ad.split(" ve ")]
    return None if None in parca else " ve ".join(parca)


def _tek_bahis_dili(ad, ev, dep):
    T = {"Ev sahibi": ev, "Deplasman": dep, "1": ev, "2": dep}
    x = re.fullmatch(r"(Ev sahibi|Deplasman|Maçta toplam) (şut|isabetli şut|faul) (\d+)\+", ad)
    if x:
        kim = {"Ev sahibi": ev, "Deplasman": dep}.get(x[1])
        fiil = {"şut": "şut çeker", "isabetli şut": "isabetli şut çeker", "faul": "faul yapar"}[x[2]]
        return (f"{kim} en az {x[3]} {fiil}" if kim else
                f"maçta iki takım toplam en az {x[3]} {x[2]} {'çeker' if x[2] != 'faul' else 'yapar'}")
    x = re.fullmatch(r"Oyuncu (şut|isabetli şut): (.+) (\d+)\+", ad)
    if x:
        return f"{x[2]} maçta en az {x[3]} {'isabetli şut' if x[1] == 'isabetli şut' else 'şut'} çeker"
    x = re.fullmatch(r"Oyuncu sarı kart: (.+) görür", ad)
    if x:
        return f"{x[1]} maçta kart görür"
    x = re.fullmatch(r"İlk yarı korner (\d+)\.5 (Alt|Üst)", ad)
    if x:
        n = int(x[1])
        return f"ilk yarıda en {'az ' + str(n + 1) if x[2] == 'Üst' else 'fazla ' + str(n)} korner olur"
    x = re.fullmatch(r"(İlk yarı k|K)im daha çok korner kullanır (1|X|2)", ad)
    if x:
        de = "ilk yarıda " if x[1] == "İlk yarı k" else ""
        return (f"{de}iki takım eşit sayıda korner kullanır" if x[2] == "X"
                else f"{de}{T[x[2]]} rakibinden daha çok korner kullanır")
    x = re.fullmatch(r"Korner handikap \(([+-][\d.]+)\) (1|2)", ad)
    if x:
        h = float(x[1])
        n = int(abs(h) + 0.5)
        if h < 0:
            return (f"{ev} rakibinden en az {n} fazla korner kullanır" if x[2] == "1"
                    else f"{ev} rakibinden en fazla {n - 1} fazla korner kullanır (ya da {dep} daha çok kullanır)")
        return (f"{dep} rakibinden en fazla {n - 1} fazla korner kullanır (ya da {ev} daha çok kullanır)" if x[2] == "1"
                else f"{dep} rakibinden en az {n} fazla korner kullanır")
    x = re.fullmatch(r"Toplam korner (\d+)(?:-(\d+)|\+)", ad)
    if x:
        return (f"maçta {x[1]} ile {x[2]} arasında korner olur" if x[2] else f"maçta en az {x[1]} korner olur")
    x = re.fullmatch(r"İlk yarı/Maç sonucu (1|X|2)/(1|X|2)", ad)
    if x:
        iy = {"1": f"ilk yarıyı {ev} önde kapatır", "X": "ilk yarı berabere biter", "2": f"ilk yarıyı {dep} önde kapatır"}
        ms = {"1": f"maçı {ev} kazanır", "X": "maç berabere biter", "2": f"maçı {dep} kazanır"}
        return f"{iy[x[1]]}, {ms[x[2]]}"
    x = re.fullmatch(r"Toplam kart (\d+)\.5 (Alt|Üst)", ad)
    if x:
        n = int(x[1])
        return (f"maçta en az {n + 1} kart çıkar (sarı 1, kırmızı 2 sayılır)" if x[2] == "Üst"
                else f"maçta en fazla {n} kart çıkar (sarı 1, kırmızı 2 sayılır)")
    yari, govde = (1, ad[9:]) if ad.startswith("İlk yarı ") else (2, ad[12:]) if ad.startswith("İkinci yarı ") else (None, ad)
    de = {None: "maçta", 1: "ilk yarıda", 2: "ikinci yarıda"}[yari]
    de_ = {None: "", 1: " ilk yarıda", 2: " ikinci yarıda"}[yari]
    x = re.fullmatch(r"(\d+)\.5 (Üst|Alt)", govde)
    if x:
        n = int(x[1])
        return (f"{de} en az {n + 1} gol olur" if x[2] == "Üst" else f"{de} gol olmaz" if n == 0
                else f"{de} en fazla {n} gol olur")
    x = re.fullmatch(r"(Ev sahibi|Deplasman) (\d+)\.5 (Üst|Alt)", govde)
    if x:
        t, n = T[x[1]], int(x[2])
        return (f"{t}{de_} en az {n + 1} gol atar" if x[3] == "Üst" else f"{t}{de_} gol atamaz" if n == 0
                else f"{t}{de_} en fazla {n} gol atar")
    x = re.fullmatch(r"Karşılıklı gol (Var|Yok)", govde)
    if x:
        return f"iki takım da{de_} gol atar" if x[1] == "Var" else f"takımlardan en az biri{de_} gol atamaz"
    x = re.fullmatch(r"(?:Maç )?sonucu (1|X|2)", govde)
    if x:
        if x[1] == "X":
            return {None: "maç berabere biter", 1: "ilk yarı berabere biter",
                    2: "ikinci yarıda iki takım eşit sayıda gol atar"}[yari]
        return {None: f"{T[x[1]]} kazanır", 1: f"{T[x[1]]} ilk yarıyı önde kapatır",
                2: f"{T[x[1]]} ikinci yarıda rakibinden çok gol atar"}[yari]
    x = re.fullmatch(r"Çifte şans (1X|X2|12)", govde)
    if x:
        if x[1] == "12":
            return {None: "maç berabere bitmez", 1: "ilk yarı berabere bitmez",
                    2: "ikinci yarıda takımlar eşit sayıda gol atmaz"}[yari]
        t = ev if x[1] == "1X" else dep
        return {None: f"{t} kaybetmez (kazanır ya da berabere kalır)", 1: f"{t} ilk yarıyı geride kapatmaz",
                2: f"{t} ikinci yarıda rakibinden az gol atmaz"}[yari]
    x = re.fullmatch(r"Handikap \((\d+):(\d+)\) (1|X|2)", govde)
    if x and yari is None:
        a, b, r = int(x[1]), int(x[2]), x[3]
        if r == "X":
            return "maç berabere biter" if a == b else f"{ev if b > a else dep} tam {abs(b - a)} farkla kazanır"
        t, f = (ev, b - a) if r == "1" else (dep, a - b)
        return (f"{t} en az {f + 1} farkla kazanır" if f >= 0 else f"{t} kaybetmez (kazanır ya da berabere kalır)"
                if f == -1 else f"{t} kazanır, berabere kalır ya da en fazla {-f - 1} farkla yenilir")
    x = re.fullmatch(r"(Ev sahibi|Deplasman) (gol yemeden kazanır|iki yarıda da gol atar|iki yarıdan birini kazanır)", ad)
    if x:
        return (f"{T[x[1]]} iki yarıdan en az birinde rakibinden çok gol atar" if x[2].startswith("iki yarıdan")
                else f"{T[x[1]]} {x[2]}")
    x = re.fullmatch(r"İki yarıda da (\d+)\.5 (Üst|Alt)", ad)
    if x:
        n = int(x[1])
        return (f"iki yarıda da en az {n + 1} gol olur" if x[2] == "Üst" else "iki yarı da golsüz geçer" if n == 0
                else f"iki yarıda da en fazla {n} gol olur")
    x = re.fullmatch(r"Toplam gol (\d+)-(\d+)", ad)
    if x:
        a, b = int(x[1]), int(x[2])
        return (f"maçta en fazla {b} gol olur" if a == 0 else f"maçta {a} ya da {b} gol olur" if b == a + 1
                else f"maçta {a} ile {b} arası gol olur")
    x = re.fullmatch(r"Toplam gol (\d+) ve üzeri", ad)
    if x:
        return f"maçta en az {x[1]} gol olur"
    x = re.fullmatch(r"Toplam gol (Tek|Çift)", govde)
    if x:
        return f"{de} toplam gol sayısı {'tek' if x[1] == 'Tek' else 'çift'} olur"
    x = re.fullmatch(r"Toplam gol: (daha çok gol ilk yarıda|daha çok gol ikinci yarıda|iki yarıda eşit)", ad)
    if x:
        return {"daha çok gol ilk yarıda": "ilk yarıda ikinci yarıdan çok gol olur",
                "daha çok gol ikinci yarıda": "ikinci yarıda ilk yarıdan çok gol olur",
                "iki yarıda eşit": "iki yarıda eşit sayıda gol olur"}[x[1]]
    x = re.fullmatch(r"(?:(Ev sahibi|Deplasman) )?(sarı kart|Sarı kart|korner|Korner|isabetli şut|İsabetli şut) "
                     r"(\d+)\.5 (Üst|Alt)", ad)
    if x:
        tur = {"s": "sarı kart", "k": "korner", "i": "isabetli şut"}[{"S": "s", "K": "k", "İ": "i"}.get(x[2][0], x[2][0])]
        olumlu, olumsuz, mac = {"sarı kart": ("görür", "görmez", "çıkar"), "korner": ("kullanır", "kullanmaz", "olur"),
                                "isabetli şut": ("çeker", "çekmez", "olur")}[tur]
        n, ust = int(x[3]), x[4] == "Üst"
        if x[1]:
            t = T[x[1]]
            return (f"{t} en az {n + 1} {tur} {olumlu}" if ust else f"{t} hiç {tur} {olumsuz}" if n == 0
                    else f"{t} en fazla {n} {tur} {olumlu}")
        return f"maçta en az {n + 1} {tur} {mac}" if ust else f"maçta en fazla {n} {tur} {mac}"
    x = re.fullmatch(r"Beraberlikte iade (1|2)", ad)
    if x:
        return f"{T[x[1]]} kazanır (berabere biterse para iade edilir)"
    return None


def _yorum_maclari(detay, m, i):
    """Yorum için takımın maçları [(attığı, yediği, ilk yarı attığı, ilk yarı yediği)] ve kapsamı: ligde bugünkü
    sahasındaki maçları; Avrupa kupasında ligdeki ve Avrupa'daki son 10 maçı (5-6 Avrupa maçı az)."""
    onb = detay.__dict__.setdefault("_yorum_onbellek", {})
    k_ = (mac_no(m), m.get("Date"), i, bool(detay.baglam.get(mac_no(m))))
    if k_ not in onb:
        onb[k_] = _yorum_maclari_(detay, m, i)
    return onb[k_]


def _yorum_maclari_(detay, m, i):
    """(maçlar, kapsam, rakipler): rakipler [(ad, bugünkü rakibe göre güç farkı ya da None)]. Güç farkı Elo
    ölçeğinde: Avrupa'da güç puanı farkı (takımlar farklı liglerden), ligde maç başına puan farkı × 220 (0.36 puan
    ≈ 80 güç puanı)."""
    v, rakip, sut, xg = [], [], [], []
    hedef = (m["HomeTeam"], m["AwayTeam"])[1 - i]  # bugünkü rakip
    if m["Div"] in AVRUPA:
        b = detay.baglam.get(mac_no(m), ([], {}))[1] or {}
        kaynak = [(r, ic) for _, r, ic in ((b.get("son_maclar") or {}).get(i) or [])]
        eh, t_ = _elo(hedef), (m["HomeTeam"], m["AwayTeam"])[i]
        fark = lambda o: (rakip_elo(b, i, t_, o) - eh) if eh is not None and rakip_elo(b, i, t_, o) is not None else None
    else:
        t = (m["HomeTeam"], m["AwayTeam"])[i]
        kaynak = [(r, i == 0) for r in detay.tum.get(m["Div"], []) if r[("HomeTeam", "AwayTeam")[i]] == t]
        ppg = _ppg_tablosu(detay, m["Div"])
        fark = lambda o: 220 * (ppg[o] - ppg[hedef]) if o in ppg and hedef in ppg else None
    for r, ic in kaynak:
        h, a, hh, ha = (sayi(r.get(x)) for x in ("FTHG", "FTAG", "HTHG", "HTAG"))
        if h is None or a is None:
            continue
        iy = ((hh, ha) if ic else (ha, hh)) if hh is not None and ha is not None and hh + ha <= h + a else (None, None)
        v.append(((h, a) if ic else (a, h)) + iy)
        o = r["AwayTeam"] if ic else r["HomeTeam"]
        rakip.append((o, fark(o)))
        st_ = (sayi(r.get("HST")), sayi(r.get("AST")))
        sut.append(None if None in st_ else (st_ if ic else st_[::-1]))
        xg_ = (sayi(r.get("HxG")), sayi(r.get("AxG")))
        xg.append(None if None in xg_ else (xg_ if ic else xg_[::-1]))
    return v, (f"son {len(v)} maçında" if m["Div"] in AVRUPA else ("evinde", "deplasmanda")[i]), rakip, sut, xg


def sezon_xg(detay, m, i):
    """Takımın bu sezonki gol beklentisi (xG; Premier Lig'de resmi FPL, diğer büyük liglerde ve Championship'te
    Football Edge): (attığı, ürettiği xG, yediği, verdiği xG, maç) maç başına ya da None. Yalnız yorumda bilgi:
    geçmişe dönük sınanamadığı için bahis seçimini etkilemez."""
    t = (m["HomeTeam"], m["AwayTeam"])[i]
    x, g = detay.xg.get((m["Div"], t)), detay.gecmis.get((m["Div"], t), [])
    if not x or len(g) < 5 or m["Div"] in AVRUPA:
        return None
    n = len(g)
    return sum(z[1] for z in g) / n, x[0] / n, sum(z[2] for z in g) / n, x[1] / n, n


def sans_payi(detay, m, i):
    """Takımın yorumdaki maçlarında gol ile isabetli şuta göre beklenen gol: (attığı, beklenen, yediği, beklenen,
    maç) maç başına; isabetli şut başına gol ligin ortalamasından (Avrupa'da 0.31). En az 5 maç, yoksa None.
    Fark kalıcı değildir: pozisyon üretmek sürer, bitiricilikteki fazlalık/eksiklik çoğunlukla ortalamaya döner."""
    v = _yorum_maclari(detay, m, i)
    if XG["gecerli"]:  # gol beklentisi (xG) sınamada isabetli şuttan iyi çıktıysa ve yeterli maçta varsa o
        at = ye = bat = bye = n = 0
        for (f, y, *_), x in zip(v[0], v[4]):
            if x is not None:
                at, ye, bat, bye, n = at + f, ye + y, bat + x[0], bye + x[1], n + 1
        if n >= 5:
            return at / n, bat / n, ye / n, bye / n, n, "xg"
    oran = 0.31 if m["Div"] in AVRUPA else detay.gol_sut.get(m["Div"], 0.31)
    at = ye = bat = bye = n = 0
    for (f, y, *_), st in zip(v[0], v[3]):
        if st is not None:
            at, ye, bat, bye, n = at + f, ye + y, bat + oran * st[0], bye + oran * st[1], n + 1
    return (at / n, bat / n, ye / n, bye / n, n, "şut") if n >= 5 else None


def bek_adi(*sp):
    """Yorumda beklenen golün kaynağı: hepsi xG ise “gol beklentisine (xG) göre”, değilse isabetli şut."""
    kay = {x[5] for x in sp if x}
    return ("gol beklentisine (xG) göre" if kay == {"xg"} else "isabetli şutlara göre" if kay == {"şut"}
            else "pozisyon verisine (xG ya da isabetli şut) göre")


def rakip_elo(b, i, t, o):
    """Avrupa takımının geçmiş rakibinin güç puanı; listede yoksa takımın kendi ligindeki puan tablosundan tahmin:
    aynı ligde maç başına 1 puan fark ≈ 220 güç puanı (takımın kendi puanından)."""
    e = _elo(o)
    if e is not None:
        return e
    ppg, ta = ((b or {}).get("lig_ppg") or {}).get(i) or {}, ((b or {}).get("lig_adi") or {}).get(i)
    if o in ppg and ta in ppg and _elo(t) is not None:
        return _elo(t) + 220 * (ppg[o] - ppg[ta])
    return None


def _ppg_tablosu(detay, lig):
    onb = detay.__dict__.setdefault("_ppg_onbellek", {})
    if lig not in onb:
        tablo_, _ = puan_tablosu(detay.tum.get(lig, []))
        onb[lig] = {t: x[0] / x[2] for t, x in tablo_.items() if x[2] >= 4}
    return onb[lig]


YAKIN_GUC = 80  # bugünkü rakibe “yakın güçte” sayılan fark (güç puanı; ligde ~0.36 maç başına puan)


def rakip_sayimi(farklar):
    """(güçlü, benzer, zayıf): rakiplerin bugünkü rakibe göre gücü."""
    return (sum(1 for f in farklar if f is not None and f > YAKIN_GUC),
            sum(1 for f in farklar if f is not None and abs(f) <= YAKIN_GUC),
            sum(1 for f in farklar if f is not None and f < -YAKIN_GUC))


def yakin_rakip_sikligi(detay, m, ad):
    """Bu bahsin sonucu, iki takımın bugünkü rakibine yakın güçteki takımlarla oynadığı maçlarda (her takım bugünkü
    rolüyle: ev sahibi kendi golleriyle ev tarafında) ne sıklıkla oldu: [(olan, maç) ev, (olan, maç) dep] ya da None.
    “Son 5 maçın 4'ünde” sayısı zayıf rakiplere karşı geldiyse bugünkü maç için az şey söyler."""
    kosul = bahis_kosulu(ad)
    if not kosul:
        return None
    sonuc = []
    for i in (0, 1):
        v = _yorum_maclari(detay, m, i)
        olan = n_ = 0
        for (f, y, fi, yi), (_, fark) in zip(v[0], v[2]):
            if fark is None or abs(fark) > YAKIN_GUC:
                continue
            h, a, hx, ay = (f, y, fi, yi) if i == 0 else (y, f, yi, fi)
            try:
                r_ = kosul(h, a, hx, ay)
            except TypeError:
                r_ = None
            if r_ is not None:
                olan, n_ = olan + bool(r_), n_ + 1
        sonuc.append((olan, n_))
    return sonuc


def yakin_rakip_celiskisi(detay, m, s):
    """Rakip gücü hesaba katılınca bahis desteklenmiyor mu: iki takımın bugünkü rakibine yakın güçteki takımlarla
    oynadığı maçlarda (en az 6, her takımdan en az 2) bu sonuç bahsin ihtimalinin 25 puandan fazla altında kaldıysa
    çelişki metni, yoksa None."""
    ys = yakin_rakip_sikligi(detay, m, s[0])
    if not ys or min(n_ for _, n_ in ys) < 2:
        return None
    olan, n_ = sum(o for o, _ in ys), sum(x for _, x in ys)
    if n_ < 6 or olan / n_ >= s[2] - 0.25:
        return None
    return (f"Çelişki: rakip gücü hesaba katılınca bu sonuç, iki takımın bugünkü rakiplerine yakın güçteki takımlarla "
            f"oynadığı {n_} maçın {olan}'{_bulunma(olan)} oldu (%{100 * olan / n_:.0f}); bahsin ihtimali "
            f"%{100 * s[2]:.0f}. Kuponlara alınmadı.")


def _kaybettiren_skorlar(detay, m, ad, en_fazla=2):
    """Bahsi yatıran en olası skorlar (yarı bahsinde o yarının skoru)."""
    d, kosul = mac_dagilimi(detay, m), bahis_kosulu(ad)
    if not d or not kosul:
        return []
    yari = 1 if ad.startswith("İlk yarı ") else 2 if ad.startswith("İkinci yarı ") else None
    c = Counter()
    for (h, a, x, y), w in d[1].items():
        try:
            ok = kosul(h, a, x, y)
        except TypeError:
            return []
        if ok is None or ok:
            continue
        c[(x, y) if yari == 1 else (h - x, a - y) if yari == 2 else (h, a)] += w
    return [f"{h}-{a}" for (h, a), _ in c.most_common(en_fazla)]


def _gol_cumlesi(m, ad, v, l, sp=None):
    """Gol bahsinin dayandığı durum: (cümle ya da None, risk listesi, ters). Takımların bu sahalardaki (Avrupa'da son
    10) maçlarından. Veri bahsin istediği tarafta değilse cümle yazılmaz; çizginin öbür tarafındaysa (ör. maçlarında
    ortalama 2.3 gol çıkarken “en az 3 gol”) `ters` bunu anlatır: böyle bahis kupona girmez, okuyan sorgular."""
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    takim = (ev, dep)
    yari, govde = (1, ad[9:]) if ad.startswith("İlk yarı ") else (2, ad[12:]) if ad.startswith("İkinci yarı ") else (None, ad)
    ya = {None: "", 1: "ilk yarılarda ", 2: "ikinci yarılarda "}[yari]
    yr = {None: "", 1: "ilk yarıda ", 2: "ikinci yarıda "}[yari]

    def ayir(i):
        w = []
        for f, y, fi, yi in v[i][0]:
            if yari is None:
                w.append((f, y))
            elif fi is not None:
                w.append((fi, yi) if yari == 1 else (f - fi, y - yi))
        return w
    a = (ayir(0), ayir(1))
    if len(a[0]) < 4 or len(a[1]) < 4:
        return None, [], None
    ort = lambda w, j: sum(x[j] for x in w) / len(w)
    pay = lambda w, kosul: sum(1 for x in w if kosul(x)) / len(w)
    yz = lambda p: f"%{100 * p:.0f}'{_bulunma(round(100 * p))}"
    avrupa = m["Div"] in AVRUPA
    kap = lambda i: f"son {len(a[i])} maçında" if avrupa else ("evinde", "deplasmanda")[i]
    mac_ = lambda i: f"son {len(a[i])} maçının" if avrupa else ("evindeki", "deplasmandaki")[i] + " maçların"
    x = re.fullmatch(r"(\d+)\.5 (Üst|Alt)", govde) or re.fullmatch(r"Toplam gol (\d+)(?:-\d+| ve üzeri)", ad)
    if x:
        araligi = not govde.endswith(("Üst", "Alt")) and not ad.endswith("ve üzeri")
        cizgi = int(x[1]) - 1 if ad.endswith("ve üzeri") else int(x[1])  # “4 ve üzeri” = 3.5 Üst
        ust = not govde.endswith("Alt")
        o = (ort(a[0], 0) + ort(a[0], 1) + ort(a[1], 0) + ort(a[1], 1)) / 2
        cumle = (f"{ev} {kap(0)} {ya}maç başına {ort(a[0], 0):.1f} gol atıp {ort(a[0], 1):.1f} yiyor, {dep} {kap(1)} "
                 f"{ort(a[1], 0):.1f} atıp {ort(a[1], 1):.1f} yiyor: iki takımın maçlarında {ya}ortalama {o:.1f} gol çıkıyor")
        # isabetli şuta göre beklenen gol: bu sezonun 748 maçında gelecek maçın golünü ham ortalamadan iyi bildi
        # (ortalama kare hata 3.08'e 3.23); karar ham ortalamayla bunun ortasından verilir
        o_k, sut_ = o, ""
        if sp and sp.get(0) and sp.get(1) and yari is None:
            o_s = (sp[0][1] + sp[0][3] + sp[1][1] + sp[1][3]) / 2
            o_k = (o + o_s) / 2
            if abs(o_s - o) >= 0.3:
                sut_ = f", {bek_adi(sp[0], sp[1])} {o_s:.1f} çıkmalıydı"
                cumle += sut_
        if araligi:
            return cumle + ".", [], None
        if (ust and o_k >= cizgi + 0.5) or (not ust and o_k <= cizgi + 0.5):
            sonuc = (" (bol gollü maçlar)" if ust and yari is None and o_k >= 3.0 else
                     " (az gollü maçlar)" if not ust and yari is None and o_k <= 2.3 else "")
            return cumle + sonuc + ".", [], None
        return None, [], f"iki takımın maçlarında {ya}ortalama {o:.1f} gol çıkıyor{sut_}"
    x = re.fullmatch(r"Karşılıklı gol (Var|Yok)", govde)
    if x:
        atti = [pay(a[i], lambda z: z[0] > 0) for i in (0, 1)]
        yemedi = [pay(a[i], lambda z: z[1] == 0) for i in (0, 1)]
        ikisi = [pay(a[i], lambda z: z[0] > 0 and z[1] > 0) for i in (0, 1)]
        if x[1] == "Var":
            zayif = 0 if atti[0] < atti[1] else 1
            if min(atti) >= 0.6:
                return (f"İki takım da gol buluyor: {ev} {mac_(0)} {yz(atti[0])} {yr}gol attı, {dep} {mac_(1)} "
                        f"{yz(atti[1])}" + (f"; ikisi de gol yiyor ({ev} {mac_(0)} yalnız {yz(yemedi[0])}, {dep} "
                                             f"{yz(yemedi[1])} {yr}gol yemedi)" if max(yemedi) <= 0.4 else "") + "."), [], None
            metin = f"{takim[zayif]} {mac_(zayif)} {yz(1 - atti[zayif])} {yr}gol atamadı"
            return (None, [], metin) if atti[zayif] < 0.5 else (None, [metin], None)
        ort_ikisi = (ikisi[0] + ikisi[1]) / 2
        if yari and ort_ikisi <= 0.35:
            return (f"Aynı yarıda iki takımın birden gol bulması zor: {yr}iki takımın da gol attığı maç oranı {ev} "
                    f"{kap(0)} %{100 * ikisi[0]:.0f}, {dep} {kap(1)} %{100 * ikisi[1]:.0f}."), [], None
        if min(ikisi) >= (0.5 if yari else 0.6):
            return None, [], (f"{yr}iki takımın da gol attığı maç oranı {ev} {kap(0)} %{100 * ikisi[0]:.0f}, {dep} "
                              f"{kap(1)} %{100 * ikisi[1]:.0f}")
        zayif = (0 if l[0] < l[1] else 1) if l else (0 if atti[0] < atti[1] else 1)
        guclu_ = 1 - zayif
        if 1 - atti[zayif] >= 0.3 or yemedi[guclu_] >= 0.35:
            return (f"{takim[zayif]} gol bulmakta zorlanıyor: {mac_(zayif)} {yz(1 - atti[zayif])} {yr}gol atamadı; "
                    f"{takim[guclu_]} {mac_(guclu_)} {yz(yemedi[guclu_])} {yr}gol yemedi."), [], None
        return None, [f"{yr}iki takımın da gol attığı maç oranı %{100 * ort_ikisi:.0f}"], None
    x = re.fullmatch(r"(Ev sahibi|Deplasman) (\d+)\.5 (Üst|Alt)", govde)
    if x:
        i = 0 if x[1] == "Ev sahibi" else 1
        n, ust = int(x[2]), x[3] == "Üst"
        at, ye = ort(a[i], 0), ort(a[1 - i], 1)
        if n == 0:
            atti, yemedi = pay(a[i], lambda z: z[0] > 0), pay(a[1 - i], lambda z: z[1] == 0)
            cumle = (f"{takim[i]} {mac_(i)} {yz(atti)} {yr}gol attı; {takim[1 - i]} {mac_(1 - i)} {yz(yemedi)} "
                     f"{yr}gol yemedi.")
            gol_ = (atti + 1 - yemedi) / 2
            if (ust and gol_ >= 0.55) or (not ust and gol_ <= 0.45):
                return cumle, [], None
            if (ust and gol_ < 0.45) or (not ust and gol_ > 0.6):
                return None, [], cumle.rstrip(".")
            return None, [cumle.rstrip(".")], None
        cumle = (f"{takim[i]} {kap(i)} {ya}maç başına {at:.1f} gol atıyor, {takim[1 - i]} {kap(1 - i)} {ya}maç başına "
                 f"{ye:.1f} gol yiyor.")
        o = (at + ye) / 2
        if sp and sp.get(i) and sp.get(1 - i) and yari is None:  # isabetli şuta göre beklenenle ortası
            o_s = (sp[i][1] + sp[1 - i][3]) / 2
            if abs(o_s - o) >= 0.3:
                cumle = cumle[:-1] + f" ({bek_adi(sp[i], sp[1 - i])} {o_s:.1f} olmalıydı)."
            o = (o + o_s) / 2
        if (ust and o >= n + 0.6) or (not ust and o <= n + 0.2):
            return cumle, [], None
        if (ust and o < n + 0.4) or (not ust and o > n + 0.7):
            return None, [], cumle.rstrip(".")
        return None, [cumle.rstrip(".")], None
    if ad.startswith("Toplam gol: "):
        h1 = [(fi + yi) for i in (0, 1) for f, y, fi, yi in v[i][0] if fi is not None]
        h2 = [(f + y - fi - yi) for i in (0, 1) for f, y, fi, yi in v[i][0] if fi is not None]
        if len(h1) >= 8:
            return (f"İki takımın maçlarında ilk yarıda ortalama {sum(h1) / len(h1):.1f}, ikinci yarıda "
                    f"{sum(h2) / len(h2):.1f} gol çıkıyor."), [], None
    return None, [], None


def veri_celiskisi(detay, m, s):
    """Gol bahsi takımların maçlarına ters mi: ör. iki takımın maçlarında ortalama 2.3 gol çıkarken “en az 3 gol”,
    takımın maçlarının yarısından çoğunda gol atamadığı halde “gol atar”. Bileşik bahsin gol parçasına da bakılır.
    Okuyan kişi bunu sorgular; bahis oranlara göre olası görünse de kupona girmez. Çelişki metni ya da None."""
    if s[5] in (3, 4):
        return None
    v = {i: _yorum_maclari(detay, m, i) for i in (0, 1)}
    if len(v[0][0]) < 4 or len(v[1][0]) < 4:
        return None
    d = mac_dagilimi(detay, m)
    for parca in ([s[0]] if s[0].startswith("Toplam gol") or " ve " not in s[0] else s[0].split(" ve ")):
        if _sonuc_yonleri(parca):
            continue
        _, _, ters = _gol_cumlesi(m, parca, v, d[0] if d else None, {i: sans_payi(detay, m, i) for i in (0, 1)})
        if ters:
            return (f"Çelişki: {ters}; bu bahis ise “{bahis_dili(parca, m['HomeTeam'], m['AwayTeam']) or parca}” "
                    "istiyor. Veriyle çeliştiği için kuponlara alınmadı.")
    return None


def uzman_yorumu(detay, m, s):
    """Maç önü yorumu, isabetli yorumcuların sırasıyla: bahsin dayandığı durum, tercih (bahsin düz Türkçesi), risk.
    Gerekçe yapılan her bilgi bahisle aynı yönü gösterir; ters bilgi saklanmaz, “risk” olarak yazılır."""
    ev, dep, ad = m["HomeTeam"], m["AwayTeam"], s[0]
    takim = (ev, dep)
    dil = bahis_dili(ad, ev, dep)
    if not dil:
        return ""
    b = detay.baglam.get(mac_no(m), ([], {}))[1] or {}
    d = mac_dagilimi(detay, m)
    l = d[0] if d else None
    oz = senaryo_ozeti(detay, m)
    guclu = oz[0] if oz else None
    avrupa = m["Div"] in AVRUPA
    v = {i: _yorum_maclari(detay, m, i) for i in (0, 1)}
    durum, risk = [], []
    yanlar = {y for y in _sonuc_yonleri(ad) if y in (0, 1)}
    taraf = bahis_tarafi(ad) if s[5] == 0 else None
    if taraf is not None:
        yanlar.add(taraf)
    if len(yanlar) == 1:
        y = next(iter(yanlar))
        t, r = takim[y], takim[1 - y]
        yer = {0: "evinde", 1: "deplasmanda"}
        if avrupa and _elo_gercek(t) is not None and _elo_gercek(r) is not None:
            et, er = _elo_gercek(t), _elo_gercek(r)
            if er >= et + 50:
                durum.append(f"Elo'da {r} önde ({er:.0f}, {t} {et:.0f}) ama " + (
                    f"{t} evinde oynuyor; ev sahibi avantajıyla oranlar da {t} tarafını öne çıkarıyor." if y == 0 else
                    f"oranlar {t} tarafını öne çıkarıyor: piyasa güncel formu ve eksikleri de hesaba katar."))
        elif not avrupa:
            _, sira = puan_tablosu(detay.tum.get(m["Div"], []))
            vt, vr = v[y][0], v[1 - y][0]
            if t in sira and r in sira and len(vt) >= 3 and len(vr) >= 3:
                st, sr = sira.index(t) + 1, sira.index(r) + 1
                pt = sum(_puan(a, b_) for a, b_, *_ in vt) / len(vt)
                pr = sum(_puan(a, b_) for a, b_, *_ in vr) / len(vr)
                if st < sr and pt >= pr - 0.1:
                    durum.append(f"{t} ligde {st}. sırada ve {yer[y]} maç başına {pt:.1f} puan alıyor; {r} {sr}. sırada, "
                                 f"{yer[1 - y]} {pr:.1f} puanda kalıyor.")
                elif pt >= pr + 0.2:
                    durum.append(f"{t} {yer[y]} maç başına {pt:.1f} puan alıyor, {r} {yer[1 - y]} {pr:.1f}"
                                 + (f"; puan tablosunda {r} önde ({sr}. sıra, {t} {st}.) ama bu sahalardaki performans "
                                    f"{t} lehine." if sr < st else "."))
                elif st < sr:
                    durum.append(f"{t} ligde {st}. sırada, {r} {sr}.")
                    risk.append(f"{r} {yer[1 - y]} maç başına {pr:.1f} puan alıyor, {t} {yer[y]} {pt:.1f}")
                else:
                    risk.append(f"puan durumu {r} lehine ({r} {sr}. sırada, {yer[1 - y]} maç başına {pr:.1f} puan; {t} "
                                f"{st}., {yer[y]} {pt:.1f} puan)")
        form_, hangi = (b["form"], "son 5 lig maçında") if b.get("form") else (son5_puan(b), "son 5 maçta")
        perf = b.get("perf")
        if perf:  # rakiplerin gücü hesaba katılmış form: hangi rakiplere karşı alındığı önemli
            ft, fr = perf[y], perf[1 - y]
            hangi_ = "son 5 maçta" if b.get("perf_kaynak") == "son5" else "son 5 lig maçında"
            puanlar = f"puanlar: {t} {form_[y]}, {r} {form_[1 - y]}" if form_ else ""
            if ft >= fr + 3:
                durum.append(f"Rakiplerin gücü hesaba katılınca {t} daha formda: {hangi_} beklentinin {ft:+.1f} puan "
                             f"farkında, {r} {fr:+.1f}" + (f" ({puanlar})." if puanlar else "."))
            elif fr >= ft + 1.5:
                risk.append(f"rakiplerin gücü hesaba katılınca {hangi_} {r} beklentinin {fr:+.1f}, {t} {ft:+.1f} puan "
                            "farkında")
            else:
                durum.append(f"Rakiplerin gücü hesaba katılınca formlar yakın ({hangi_} beklentinin {t} {ft:+.1f}, "
                             f"{r} {fr:+.1f} puan farkında" + (f"; {puanlar})." if puanlar else ")."))
        elif form_:
            ft, fr = form_[y], form_[1 - y]
            if ft >= fr + 3:
                durum.append(f"{t} formda: {hangi} {ft} puan topladı, {r} {fr}.")
            elif fr >= ft + 3:
                risk.append(f"{hangi} {r} {fr}, {t} {ft} puan topladı")
            elif ft <= 5 and fr <= 5:
                durum.append(f"İki takım da zor bir dönemde ({hangi} {t} {ft}, {r} {fr} puan)"
                             + ((": fark saha avantajı ve kadro gücünden geliyor." if y == 0 else
                                 ": fark kağıt üstündeki güçten geliyor.") if guclu == y else "."))
            else:
                durum.append(f"Formlar yakın ({hangi} {t} {ft}, {r} {fr} puan).")
        zemin_ = next((z for t_, z in UEFA_ZEMIN.items() if t_ == ev or _ayni_takim(ev, t_)), "") if avrupa else ""
        if re.search(r"(?i)artific|synthet|plastic|suni", zemin_):  # suni çim: deplasman takımı zemine alışık değil
            (durum if y == 0 else risk).append(f"{ev} suni çimde oynuyor: deplasman takımları bu zemine alışık "
                                               "değildir" + ("." if y == 0 else ""))
        xp = {i: detay.xpuan.get((m["Div"], takim[i])) for i in (0, 1)}
        for i, xp_ in xp.items():  # sonuçlar oyunun önünde mi gerisinde mi (xG'ye göre hak edilen puan)
            if not xp_ or abs(xp_[0] - xp_[1]) < 4:
                continue
            sansli = xp_[0] > xp_[1]
            cumle = (f"{takim[i]} bu sezon {xp_[2]} maçta {xp_[0]:.0f} puan topladı ama oyununa (xG) göre "
                     f"{xp_[1]:.0f} puan hak etti: sonuçlar oyunun " + ("önünde, bu şans sürmeyebilir" if sansli
                                                                        else "gerisinde, toparlanma beklenir"))
            if (i == y) != sansli:  # tuttuğumuz takım şanssız gidiyor ya da rakip şanslı: destek
                durum.append(cumle + ".")
            else:
                risk.append(cumle)
        km = deplasman_yolu(m) if avrupa else None
        if km and km >= 1500:  # uzun deplasman yolculuğu deplasman takımını yorar
            if y == 0:
                durum.append(f"{dep} bu maç için yaklaşık {km:,.0f} km yol yaptı: uzun yolculuk deplasman takımını "
                             "yorabilir.".replace(",", "."))
            else:
                risk.append(f"{dep} yaklaşık {km:,.0f} km yol yaptı".replace(",", "."))
        rot = b.get("rotasyon") or {}
        if rot.get(1 - y):  # rakip yorgun ya da kadrosunu değiştirecek
            durum.append(f"{r} {rot[1 - y]}: yorgunluk ya da rotasyon {t} tarafına yarayabilir.")
        if rot.get(y):
            risk.append(f"{t} {rot[y]} (yorgunluk ya da rotasyon)")
        if avrupa and len(v[y][0]) >= 6:
            vv = v[y][0]
            g_, m_ = sum(f > a for f, a, *_ in vv), sum(f < a for f, a, *_ in vv)
            if "kaybetmez" in dil and m_ <= len(vv) // 3:
                durum.append(f"{t} {v[y][1]} yalnız {m_} kez kaybetti.")
            elif g_ * 2 >= len(vv):
                durum.append(f"{t} {v[y][1]} {g_} kez kazandı.")
        if "gol yemeden" in ad:
            c_, r_, _ = _gol_cumlesi(m, f"{'Deplasman' if y == 0 else 'Ev sahibi'} 0.5 Alt", v, l)
            if c_:
                durum.append(c_)
    # gol bahsi (bileşik bahsin gol parçası dahil)
    for parca in ([ad] if ad.startswith("Toplam gol") or " ve " not in ad else ad.split(" ve ")):
        if s[5] in (3, 4) or _sonuc_yonleri(parca):
            continue
        c_, r_, ters_ = _gol_cumlesi(m, parca, v, l, {i: sans_payi(detay, m, i) for i in (0, 1)})
        if c_ or r_ or ters_:
            if c_:
                durum.append(c_)
            risk += r_ + ([ters_] if ters_ else [])
            break
    # şans payı: goller isabetli şutlara göre fazla mı az mı (bitiricilik ortalamaya döner, pozisyon üretmek sürer)
    gol_yonu = _GOL_YONU.search(ad)
    kg = re.search(r"Karşılıklı gol (Var|Yok)", ad)
    tg = re.fullmatch(r"(?:(?:İlk|İkinci) yarı )?(Ev sahibi|Deplasman) \d+\.5 (Üst|Alt)", ad)
    yukari = (gol_yonu.group(2) == "Üst" if gol_yonu else kg.group(1) == "Var" if kg else
              tg.group(2) == "Üst" if tg else None)
    if kg and not gol_yonu and s[5] not in (3, 4):
        sp = {i: sans_payi(detay, m, i) for i in (0, 1)}
        if tg:  # takım golü: o takımın hücumu ve rakibin savunması
            i = 0 if tg.group(1) == "Ev sahibi" else 1
            olan = (sp[i][0] + sp[1 - i][2]) / 2 if sp[i] and sp[1 - i] else None
            bek = (sp[i][1] + sp[1 - i][3]) / 2 if olan is not None else None
            kim = f"{takim[i]} maçlarında attığı ve {takim[1 - i]} maçlarında yediği goller"
        else:
            olan = (sp[0][0] + sp[0][2] + sp[1][0] + sp[1][2]) / 2 if sp[0] and sp[1] else None
            bek = (sp[0][1] + sp[0][3] + sp[1][1] + sp[1][3]) / 2 if olan is not None else None
            kim = "İki takımın maçlarında çıkan goller"
        if olan is not None and abs(olan - bek) >= 0.35:
            cumle = (f"{kim} {bek_adi(*sp.values()).replace(' göre', '')} göre beklenenden "
                     f"{'fazla' if olan > bek else 'az'} (maç başına {olan:.1f}, beklenen {bek:.1f})")
            if (olan > bek) == yukari:  # gol sayısı şansla şişmiş ve bahis gol istiyor (ya da tersi): risk
                risk.append(_ilk_kucuk(cumle) + ": bu fark çoğunlukla ortalamaya döner")
            else:
                durum.append(cumle + ": " + ("pozisyon üretiliyor, goller gelebilir." if yukari else
                                             "skorlar şansla şişmiş, gol sayısı düşebilir."))
    sx = {i: sezon_xg(detay, m, i) for i in (0, 1)}
    if yukari is not None and s[5] not in (3, 4) and sx[0] and sx[1]:
        bek_ = (sx[0][1] + sx[1][3]) / 2 + (sx[1][1] + sx[0][3]) / 2  # iki takımın ürettiği ve verdiği xG'den
        cumle = (f"Bu sezonki gol beklentisi (xG): {ev} maç başına {sx[0][1]:.2f} üretip {sx[0][3]:.2f} veriyor, {dep} "
                 f"{sx[1][1]:.2f} üretip {sx[1][3]:.2f} veriyor; buna göre bu maçta yaklaşık {bek_:.1f} gol beklenir")
        cizgi_ = re.search(r"(\d+)\.5 (Üst|Alt)$", ad)
        if cizgi_ and not ad.startswith(("İlk yarı", "İkinci yarı", "Ev sahibi", "Deplasman")):
            n_ = int(cizgi_.group(1)) + 0.5
            (durum if (bek_ > n_) == (cizgi_.group(2) == "Üst") else risk).append(
                cumle + ("." if (bek_ > n_) == (cizgi_.group(2) == "Üst") else ""))
        else:
            durum.append(cumle + ".")
    if m.get("hava") and "zorlu hava" in m["hava"] and (yukari is not None or s[5] == 4):
        hava_ = m["hava"].split(" (")[0]
        if yukari is False:
            durum.append(f"Maç saatinde zorlu hava bekleniyor ({hava_}): oyun yavaşlayabilir, gol bulmak zorlaşabilir.")
        else:
            risk.append(f"maç saatinde zorlu hava bekleniyor ({hava_})")
    if s[5] == 3:  # kart: hakem ve derbi
        if m.get("hakem_not"):
            durum.append(m["hakem_not"][0])
        if b.get("derbi"):
            durum.append("Derbi: bu maçlarda gerginlik ve kart artar.")
    # yorumcular
    yd, yk = yorumcu_uyumu(detay, m, s)
    if yd:
        durum.append("Maç önü yorumlarında da aynı yön: " + "; ".join(
            f"{site} “{bahis}” diyor" + (f" ({neden.rstrip('.')})" if neden else "") for bahis, neden, site in yd[:2]) + ".")
    if yk:
        risk.append("maç önü yorumlarında " + ", ".join(f"{site} “{bahis}” diyor" for bahis, _, site in yk[:2]))
    if not durum and avrupa and (kosul := bahis_kosulu(ad)):
        say = []
        for i in (0, 1):
            olan = n_ = 0
            for f, a_, fi, ai in v[i][0]:
                h, a, hx, ay = (f, a_, fi, ai) if i == 0 else (a_, f, ai, fi)  # takım bugünkü rolüyle
                try:
                    r_ = kosul(h, a, hx, ay)
                except TypeError:
                    r_ = None
                if r_ is not None:
                    olan, n_ = olan + bool(r_), n_ + 1
            say.append((olan, n_))
        if min(n_ for _, n_ in say) >= 5:
            ort_ = (say[0][0] / say[0][1] + say[1][0] / say[1][1]) / 2
            cumle = (f"bu sonuç {ev} son {say[0][1]} maçının {say[0][0]}'{_bulunma(say[0][0])}, {dep} son {say[1][1]} "
                     f"maçının {say[1][0]}'{_bulunma(say[1][0])} oldu")
            if ort_ >= s[2] - 0.15:
                durum.append("İki takımın son maçlarında " + cumle + ".")
            else:
                risk.append("iki takımın son maçlarında " + cumle)
    # rakip gücü: bu sayılar hangi güçteki rakiplere karşı geldi (bugünkü rakibe göre)?
    if s[5] not in (3, 4):
        sayim = []
        for i in (0, 1):
            farklar = [f for _, f in v[i][2]]
            if sum(f is not None for f in farklar) >= 3:
                parca = [f"{x} {ad_}" for x, ad_ in zip(rakip_sayimi(farklar), ("güçlü", "yakın güçte", "zayıf")) if x]
                bilinmeyen = sum(f is None for f in farklar)
                sayim.append(f"{takim[i]} {v[i][1]} bugünkü rakibine göre " + ", ".join(parca) + " takımla oynadı"
                             + (f" ({bilinmeyen} rakibin gücü bilinmiyor)" if bilinmeyen else ""))
        if sayim:
            cumle = "Rakip gücü: " + "; ".join(sayim)
            ys = yakin_rakip_sikligi(detay, m, ad)
            if ys and min(n_ for _, n_ in ys) >= 2:
                cumle += (f". Yakın güçteki rakiplere karşı bu sonuç {ev} {ys[0][1]} maçın {ys[0][0]}'"
                          f"{_bulunma(ys[0][0])}, {dep} {ys[1][1]} maçın {ys[1][0]}'{_bulunma(ys[1][0])} oldu")
            durum.append(cumle + ".")
    tz_ = TAZE.get((mac_no(m), ad))
    if tz_ and abs(tz_[1] - tz_[0]) >= 0.03:  # profesyonellerin izlediği şey: keskin piyasanın sabahtan bu yana yönü
        p0_, p1_ = tz_
        kay_ = KESKIN_KAYNAK.get((mac_no(m), ad), "Pinnacle")
        if p1_ > p0_:
            durum.append(f"Keskin piyasa ({kay_}) bu bahse sabahki oranlardan {100 * (p1_ - p0_):.0f} puan daha fazla şans "
                         f"veriyor (%{100 * p0_:.0f} → %{100 * p1_:.0f}): bilgili para bu yöne gelmiş.")
        else:
            risk.append(f"keskin piyasa ({kay_}) bu bahse sabahkinden {100 * (p0_ - p1_):.0f} puan az şans veriyor "
                        f"(%{100 * p0_:.0f} → %{100 * p1_:.0f})")
    metin = " ".join(durum) + (" " if durum else "") + f"Tercihimiz: {dil}."
    skor = _kaybettiren_skorlar(detay, m, ad)
    yari = 1 if ad.startswith("İlk yarı ") else 2 if ad.startswith("İkinci yarı ") else None
    if s[5] in (3, 4):
        alan = "kart" if s[5] == 3 else "korner" if "korner" in ad.lower() else "şut"
        risk.append({("kart", True): "maç erken koparsa tempo düşer, kart azalır",
                     ("kart", False): "erken bir gol ya da gerginlik maçı sertleştirebilir",
                     ("korner", True): "favori erken öne geçip tempoyu düşürürse korner azalır",
                     ("korner", False): "geride kalan takım baskı kurarsa korner artar",
                     ("şut", True): "erken gelen gol oyunu kapatırsa şut azalır",
                     ("şut", False): "erken gol maçı açarsa şut artar"}[(alan, ad.endswith("Üst"))])
    if skor:
        ad_ = {None: ("skor", "skorlar"), 1: ("ilk yarı skoru", "ilk yarı skorları"),
               2: ("ikinci yarı skoru", "ikinci yarı skorları")}[yari][len(skor) > 1]
        risk.append(f"bahsi yatıran en olası {ad_} {' ve '.join(skor)}")
    if risk:
        metin += " Risk: " + "; ".join(risk[:3]) + "."
    return metin


YORUMCU = {}        # maç no -> [{"bahis", "neden", "tur", "kaynak": [(başlık, adres)]}]: maç önü yorumcu tahminleri
YORUMCU_KARNE = {}  # "genel" / "aile:…" / "tur:…" -> (sonuçlanan tahmin, tutan, oranların beklediği tutan)
_YORUMCU_UYUM = {}
YORUMCU_BAHISLERI = ("Maç sonucu 1", "Maç sonucu X", "Maç sonucu 2", "Çifte şans 1X", "Çifte şans X2", "Çifte şans 12",
                     "1.5 Üst", "2.5 Üst", "2.5 Alt", "3.5 Üst", "3.5 Alt", "Karşılıklı gol Var", "Karşılıklı gol Yok",
                     "Maç sonucu 1 ve 2.5 Üst", "Maç sonucu 2 ve 2.5 Üst", "Karşılıklı gol Var ve 2.5 Üst",
                     "İlk yarı 0.5 Üst", "İlk yarı sonucu 1", "İlk yarı sonucu 2")
YORUMCU_TURLERI = ("form", "eksik", "motivasyon", "tepki", "ev avantajı", "istatistik", "kadro gücü", "taktik", "diğer")


def _site(adres):
    s_ = urllib.parse.urlsplit(adres).netloc.lower()
    return s_[4:] if s_.startswith("www.") else s_


def _karne_kotu(anahtar, en_az=30):
    """Yorumcuların bu türdeki tahminleri oranların beklediğinden anlamlı az tuttuysa (en az `en_az` sonuçlanan)."""
    n, t, e = YORUMCU_KARNE.get(anahtar, (0, 0, 0.0))
    return n >= en_az and t < e - 1.5 * math.sqrt(max(1.0, e * (1 - e / n)))


def yorumcu_uyumu(detay, m, s):
    """Maç önü yorumcularının tahminleri bu bahisle aynı yönde mi: (destekleyen, ters düşen), her biri (yorumcunun
    bahsi, gerekçesi, site). Yön iki bahsin maçın skor dağılımında birlikte tutmasından: yorumcunun dediği olduğunda
    bu bahis %80+ tutuyorsa destek, %25'ten az tutuyorsa ters. Karnesi kötü çıkan tür ve gerekçe hesaba katılmaz."""
    v = YORUMCU.get(mac_no(m)) or []
    destek, karsi = [], []
    if not v:
        return destek, karsi
    k_ = (mac_no(m), m.get("Date"), s[0], len(v))
    if k_ in _YORUMCU_UYUM:
        return _YORUMCU_UYUM[k_]
    _YORUMCU_UYUM[k_] = (destek, karsi)
    d, kb = mac_dagilimi(detay, m), bahis_kosulu(s[0])
    if not d or not kb:
        return destek, karsi
    gorulen = set()
    for y in v:
        ky = bahis_kosulu(y["bahis"])
        site = y.get("site") or (_site(y["kaynak"][0][1]) if y.get("kaynak") else "yorumcu")
        if not ky or (site, y["bahis"]) in gorulen or _karne_kotu("tur:" + y["tur"], 20) \
                or _karne_kotu("aile:" + bahis_ailesi(y["bahis"])):
            continue
        gorulen.add((site, y["bahis"]))
        py = pyb = 0.0
        try:
            for (h, a, x, z), w in d[1].items():
                ty, tb = ky(h, a, x, z), kb(h, a, x, z)
                if ty:
                    py += w
                    pyb += w * bool(tb)
        except TypeError:
            continue
        if py <= 0:
            continue
        kayit = (y["bahis"], y.get("neden", ""), site)
        if pyb / py >= 0.8:
            destek.append(kayit)
        elif pyb / py <= 0.25:
            karsi.append(kayit)
    return destek, karsi


def yorumcu_kaydet(havuz, detay, ham, klasor, simdi):
    """Yorumcu tahminlerini kaydeder, sonuçlananları işaretler ve karneyi çıkarır: yorumcular hangi bahis türünde ve
    hangi gerekçeyle oranların beklediğinden sık ya da az tutturuyor. Sistem bundan öğrenir: karnesi oranlardan
    anlamlı kötü çıkan tür ve gerekçe (ör. “kötü sonuçtan sonra tepki verir”) bahis seçimini artık etkilemez."""
    dosya = (veri_klasoru() if not klasor else Path(tempfile.gettempdir())) / "yorumcu.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for m, sec in havuz:
        for y in YORUMCU.get(mac_no(m)) or []:
            site = y.get("site") or (_site(y["kaynak"][0][1]) if y.get("kaynak") else "yorumcu")
            anahtar = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}|{y['bahis']}|{site}"
            if anahtar in kayit:
                continue
            p = next((x[2] for x in sec if x[0] == y["bahis"]), None)
            if p is None and (d := mac_dagilimi(detay, m)) and bahis_kosulu(y["bahis"]):
                try:
                    p = sum(w for (h, a, x_, z), w in d[1].items() if bahis_kosulu(y["bahis"])(h, a, x_, z))
                except TypeError:
                    p = None
            kayit[anahtar] = {"tur": y["tur"], "p": round(p, 4) if p else None, "aile": bahis_ailesi(y["bahis"]),
                              "sonuc": None, "gun": f"{simdi:%Y-%m-%d}"}
    sinir = f"{simdi - timedelta(days=150):%Y-%m-%d}"
    kayit = {a: r for a, r in kayit.items() if r.get("gun", "") >= sinir}
    for anahtar, r in kayit.items():
        if r["sonuc"] is not None:
            continue
        gun, lig, ev, dep, bahis, _ = anahtar.split("|")
        satir = next((x for x in ham.get(lig, []) if x["HomeTeam"] == ev and x["AwayTeam"] == dep
                      and tarih(x.get("Date")) == tarih(gun) and sayi(x.get("FTHG")) is not None), None)
        if satir:
            r["sonuc"] = bahis_sonucu(bahis, satir)
    YORUMCU_KARNE.clear()
    for r in kayit.values():
        if r["sonuc"] is None or not r["p"]:
            continue
        for a in ("genel", "aile:" + r["aile"], "tur:" + r["tur"]):
            n, t, e = YORUMCU_KARNE.get(a, (0, 0, 0.0))
            YORUMCU_KARNE[a] = (n + 1, t + bool(r["sonuc"]), e + r["p"])
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return len(kayit), sum(1 for r in kayit.values() if r["sonuc"] is not None)


IDDAA_YAZAR_SITE = "https://contentv2.iddaa.com"
IDDAA_YAZAR_KARNE = {}  # yazar adı / "genel" -> (sonuçlanan, tutan, oranların beklediği tutan, tutanların oran toplamı)
IDDAA_YAZAR_KOTU = set()  # karnesi oranların beklediğinden anlamlı kötü yazarlar: tahminleri hesaba katılmaz


_GEREKCE_DESEN = (  # yazarın gerekçesinin türü: hangi düşünce tarzı oranların ötesinde isabetli, karne ölçer
    ("eksik", r"sakat|cezal|eksik|forma giyemey|oynayamay|şüpheli|kadroda yok|yok\b"),
    ("motivasyon", r"motivasyon|şampiyonluk|küme|düşme|zorunlu|kazanma zorunlu|hedef|avrupa kupas|puan farkı|yarış"),
    ("tepki", r"yenilgi(si)? sonra|kayıp sonra|tepki|toparlan|kötü gidiş|seriyi"),
    ("ev avantajı", r"iç saha|evinde|kendi sahas|deplasmanda|dış saha|seyirci"),
    ("form", r"\bform|son \d+ maç|galibiyet serisi|yenilmezlik|kötü seri|üst üste"),
    ("taktik", r"taktik|oyun planı|kontra|press|savunma blo|topa sahip|kanat|duran top"),
    ("kadro gücü", r"kadro (gücü|kalitesi|derinliği)|as kadro|yedek|rotasyon|bireysel kalite|yıldız"),
    ("istatistik", r"\d+ (maç|gol)|ortalama|gol (attı|yedi)|kalesinde|isabetli şut|korner|xg|beklenen gol"),
)


def gerekce_turu(metin):
    """İddaa yazarının yorumundaki ilk belirgin düşünce: eksik, motivasyon, tepki, ev avantajı, form, taktik, kadro
    gücü, istatistik; hiçbiri yoksa “diğer”. Sıra önemli: eksik ve motivasyon gibi oranlara geç yansıyan bilgiler önce."""
    s_ = metin.lower()
    for tur, desen in _GEREKCE_DESEN:
        if re.search(desen, s_):
            return tur
    return "diğer"


def _iddaa_bahis_adi(muk, sov, secenek):
    """İddaa yazar tahmininin (pazar kodu, çizgi, seçenek adı) bizim bahis adımız; eşlenemeyen pazarda None."""
    c = _sov(sov) if sov not in (None, "") else ""
    adlar = ([f"Maç sonucu {x}" for x in "1X2"] + [f"İlk yarı sonucu {x}" for x in "1X2"]
             + [f"İkinci yarı sonucu {x}" for x in "1X2"]
             + [f"{a} {x}" for a in ("Çifte şans", "İlk yarı Çifte şans") for x in ("1X", "X2", "12")]
             + [f"{a} {x}" for a in ("Karşılıklı gol", "İlk yarı Karşılıklı gol") for x in ("Var", "Yok")]
             + [f"Maç sonucu {x} ve Karşılıklı gol {k}" for x in "1X2" for k in ("Var", "Yok")]
             + [f"Toplam gol {x}" for x in ("0-1", "2-3", "4-5")] + ["Toplam gol 6 ve üzeri"])
    if c:
        for t_ in ("Alt", "Üst"):
            adlar += [f"{on}{c} {t_}" for on in ("", "İlk yarı ", "Ev sahibi ", "Deplasman ", "İlk yarı Ev sahibi ",
                                                 "İlk yarı Deplasman ", "Korner ", "Toplam kart ")]
            adlar += [f"Maç sonucu {x} ve {c} {t_}" for x in "1X2"]
            adlar += [f"Karşılıklı gol {k} ve {c} {t_}" for k in ("Var", "Yok")]
    for ad in adlar:
        k_ = _iddaa_secenek(ad)
        if k_ and k_[0] == muk and (_sov(k_[1]) if k_[1] else "") == c and k_[2] == secenek:
            return ad
    return None


def iddaa_yazarlari(havuz, simdi):
    """İddaa'nın kendi sitesindeki yazar yorumları (iddaa.com/yazar-yorumlari, herkese açık; 13 civarı yazar, günde
    10-20 futbol tahmini). Bekleyen tahminler bugünkü maçlarımızdaki yorumcu tahminlerine eklenir: rahat kupon
    yorumcuların çoğunun ters düştüğü bahsi almaz, destek alanı öne koyar (68 bin bahislik araştırma: yorumcu
    çoğunluğunun görüşü oranlarda olmayan bilgi taşıyor). Sonuçlananlarla her yazarın karnesi tutulur; oranların
    beklediğinden anlamlı az tutturan yazar hesaba katılmaz. Dönüş: eklenen tahmin sayısı."""
    if not IDDAA_OLAY:
        return 0

    def al(yol):
        istek = urllib.request.Request(f"{IDDAA_YAZAR_SITE}/{yol}", headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
        with urllib.request.urlopen(istek, timeout=15) as r:
            return json.loads(r.read())

    def tek(y):
        try:
            return y, (al(f"editorDetails/{y.get('editorId')}").get("data") or {})
        except Exception:
            return y, {}

    yazarlar = (al("editors?currentPage=1&pageSize=100").get("data") or {}).get("results") or []
    with ThreadPoolExecutor(max_workers=5) as h:
        ayr = list(h.map(tek, yazarlar))
    dosya = veri_klasoru() / "iddaa_yazar.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    bekleyen = []
    for y, d in ayr:
        ad = (y.get("editorName") or "").strip()
        for c in d.get("comments") or []:
            if c.get("sportId") != 1 or not c.get("odd"):
                continue
            bas = c.get("matchStartDateTime")
            try:
                gun = (datetime.fromtimestamp(bas, TR) if isinstance(bas, (int, float))
                       else datetime.fromisoformat(str(bas).replace("Z", "+00:00")).astimezone(TR))
            except Exception:
                gun = simdi
            bahis = _iddaa_bahis_adi(c.get("muk"), c.get("sov"), c.get("outcomeName"))
            anahtar = f"{y.get('editorId')}|{c.get('eventId')}|{c.get('muk')}|{_sov(c.get('sov'))}|{c.get('outcomeNo')}"
            r = kayit.setdefault(anahtar, {"yazar": ad, "oran": c.get("odd"), "gun": f"{gun:%Y-%m-%d}",
                                           "bahis": bahis or c.get("marketOutcomeInfo") or ""})
            r["sonuc"] = c.get("resultStatus")
            if c.get("resultStatus") == -1:
                bekleyen.append((ad, c, bahis))
    sinir = f"{simdi - timedelta(days=365):%Y-%m-%d}"
    kayit = {a: r for a, r in kayit.items() if r.get("gun", "") >= sinir}
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    # karne: İddaa oranının payı ayıklanınca beklenen tutan
    pay_ = iddaa_pay_ortalamasi() or 1.12
    IDDAA_YAZAR_KARNE.clear()
    for r in kayit.values():
        if r.get("sonuc") not in (0, 1):
            continue
        for a_ in ("genel", r["yazar"]):
            n, t, e, don = IDDAA_YAZAR_KARNE.get(a_, (0, 0, 0.0, 0.0))
            IDDAA_YAZAR_KARNE[a_] = (n + 1, t + r["sonuc"], e + 1 / r["oran"] / pay_, don + (r["oran"] if r["sonuc"] else 0))
    IDDAA_YAZAR_KOTU.clear()
    IDDAA_YAZAR_KOTU.update(a_ for a_, (n, t, e, _) in IDDAA_YAZAR_KARNE.items()
                            if a_ != "genel" and n >= 30 and t < e - 1.5 * math.sqrt(max(1.0, e * (1 - e / n))))
    olay = {v[0]: mn for mn, v in IDDAA_OLAY.items()}
    maclar = {mac_no(m) for m, _ in havuz}
    eklenen, eslenmeyen = 0, Counter()
    for ad, c, bahis in bekleyen:
        mn = olay.get(c.get("eventId"))
        if not mn or mn not in maclar:
            eslenmeyen["maç bizde yok"] += 1
            continue
        if not bahis:
            eslenmeyen[c.get("muk") or "?"] += 1
            continue
        if ad in IDDAA_YAZAR_KOTU:
            eslenmeyen["karnesi kötü"] += 1
            continue
        v = YORUMCU.setdefault(mn, [])
        site = f"İddaa yazarı {ad}"
        if any(x.get("site") == site and x["bahis"] == bahis for x in v):
            continue
        v.append({"bahis": bahis, "neden": (c.get("commentText") or "").strip()[:400],
                  "tur": gerekce_turu(c.get("commentText") or ""),
                  "kaynak": [(f"İddaa yazarı {ad}", "https://www.iddaa.com/yazar-yorumlari")], "site": site})
        eklenen += 1
    g = IDDAA_YAZAR_KARNE.get("genel")
    print(f"İddaa yazarları: {len(yazarlar)} yazar, {len(bekleyen)} bekleyen futbol tahmini, {eklenen} tanesi bugünkü "
          f"maçlarımıza eklendi" + (f" (eklenmeyen: {dict(eslenmeyen)})" if eslenmeyen else "")
          + (f"; karne: {g[0]} sonuçlanan, {g[1]} tuttu, oranların beklediği {g[2]:.1f}, 100 TL'den {100 * g[3] / g[0]:.0f}"
             if g else "") + (f"; hesaba katılmayan: {', '.join(sorted(IDDAA_YAZAR_KOTU))}" if IDDAA_YAZAR_KOTU else ""))
    return eklenen


DIS_YORUMCU_DURUM = {}  # kaynak -> (okunan, eşleşen, eklenen) ya da hata
WDW_ACIK = False


def _dis_sayfa(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) kupon-uygulamasi",
                                                 "Accept-Language": "en-GB,en;q=0.8"})
    with urllib.request.urlopen(istek, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def _dis_mac_bul(havuz, ev, dep, zaman=None, gun=None):
    """Yabancı sitedeki "Ev v Dep" adını havuzdaki maça eşler (İddaa eşlemesindeki benzerlik ve saat kuralıyla)."""
    en, puan = None, 0.0
    for m, _ in havuz:
        if zaman is not None and abs(baslama_ms(m) / 1000 - zaman) > 3 * 3600:
            continue
        if gun is not None and tarih(m["Date"]) != gun:
            continue
        a, b = _benzerlik(ev, m["HomeTeam"]), _benzerlik(dep, m["AwayTeam"])
        p_ = (a + b) / 2
        if (p_ >= 0.78 or (max(a, b) >= 0.95 and min(a, b) >= 0.4)) and p_ > puan:
            en, puan = m, p_
    return en


_OLBG_ONB = {}


def olbg_mac_sayfasi(adres, simdi):
    """OLBG maç sayfasındaki bütün pazarlar: [(pazar, seçim, seçen yorumcu, toplam yorumcu)]. 3 saat önbellekte."""
    dosya = veri_klasoru() / "olbg_mac.json"
    if not _OLBG_ONB:
        try:
            _OLBG_ONB.update(json.loads(dosya.read_text(encoding="utf-8")))
        except Exception:
            _OLBG_ONB["_"] = {}
    k_ = re.search(r"event_id=(\d+)", adres).group(1)
    x = _OLBG_ONB.get(k_)
    if x and simdi.timestamp() - x["t"] < 3 * 3600:
        return [tuple(y) for y in x["v"]]
    h = _dis_sayfa(adres)
    duz = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", re.sub(r"<!--.*?-->", "", h, flags=re.S)))
    duz = re.sub(r"\|[\s|]*", "|", duz)
    v, pazar = [], None
    for y in re.finditer(r"\|([^|]{2,60})\|Hide Selections|\|([^|]{1,60})\|(?:••••••\|)?(\d+) / (\d+) Win Tips", duz):
        if y.group(1):
            pazar = html.unescape(y.group(1)).strip()
        elif pazar:
            v.append((pazar, html.unescape(y.group(2)).strip(), int(y.group(3)), int(y.group(4))))
    _OLBG_ONB[k_] = {"t": simdi.timestamp(), "v": v}
    sinir = simdi.timestamp() - 2 * 86400
    try:
        dosya.write_text(json.dumps({a: b for a, b in _OLBG_ONB.items() if a != "_" and b["t"] >= sinir}), encoding="utf-8")
    except Exception:
        pass
    return v


def dis_yorumcular(havuz, simdi):
    """Kullanıcı isteği (20.12): daha çok yorumcu kaynağı. İki herkese açık tahmin sayfası, yalnız okunur:
    OLBG (bir maçta onlarca yorumcunun hangi sonucu seçtiği: "35/40"; yalnız açık çoğunluk, en az 8 yorumcu ve
    %55+ alınır) ve WinDrawWin (maç başına uzman tahmini ve güveni). Maç sonucu tahminleri yorumcu tahminlerine
    eklenir; karne hangi kaynağın oranların ötesinde tuttuğunu ölçer. Dönüş: eklenen tahmin sayısı."""
    eklenen = 0

    def ekle(m, bahis, neden, tur, site):
        nonlocal eklenen
        v = YORUMCU.setdefault(mac_no(m), [])
        if any(x.get("site") == site and x["bahis"] == bahis for x in v):
            return False
        v.append({"bahis": bahis, "neden": neden, "tur": tur, "kaynak": [(site, "")], "site": site})
        eklenen += 1
        return True

    # OLBG: yorumcu çoğunluğu
    try:
        h = _dis_sayfa("https://www.olbg.com/betting-tips/Football/1")
        oku = esl = ekl = 0
        sayfalar = []
        for blok in h.split('itemtype="http://schema.org/SportsEvent"')[1:]:
            ad = re.search(r'itemprop="name">([^<]+)</h5>', blok)
            zaman = re.search(r'datetime="([^"]+)"', blok)
            sec_ = re.search(r'<h4[^>]*>([^<]+)</h4>', blok)
            pazar = re.search(r'<p class="truncate text-sm">([^<]+)</p>', blok)
            tip = re.search(r'(\d+)/(\d+) Win Tips', blok)
            if not (ad and zaman and sec_ and pazar and tip) or " v " not in ad.group(1):
                continue
            oku += 1
            if pazar.group(1).strip() != "Full Time Result":
                continue
            n_, N_ = int(tip.group(1)), int(tip.group(2))
            ev, dep = (html.unescape(x).strip() for x in ad.group(1).split(" v ", 1))
            try:
                z_ = datetime.fromisoformat(zaman.group(1).replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            m = _dis_mac_bul(havuz, ev, dep, zaman=z_)
            if not m:
                continue
            esl += 1
            adres = re.search(r'href="(https://www\.olbg\.com/betting-tips/Football/[^"]+event_id=\d+)"', blok)
            if adres:  # maç sayfası (gol, karşılıklı gol) maç sonucu çoğunluğu zayıf olsa da okunur
                sayfalar.append((m, html.unescape(adres.group(1))))
            if N_ < 8 or n_ / N_ < 0.55:
                continue
            s_ = html.unescape(sec_.group(1)).strip()
            bahis = ("Maç sonucu X" if s_.lower() == "draw" else "Maç sonucu 1" if _benzerlik(s_, m["HomeTeam"]) >=
                     _benzerlik(s_, m["AwayTeam"]) else "Maç sonucu 2")
            if ekle(m, bahis, f"OLBG'de {N_} yorumcunun {n_}'i bu sonucu seçti (%{100 * n_ / N_:.0f}).", "kalabalık",
                    "OLBG yorumcu çoğunluğu"):
                ekl += 1
        # maç sayfaları: gol ve karşılıklı gol pazarlarında da yorumcu çoğunluğu (3 saat önbellek, en çok 12 maç)
        sec_say = 0
        for m, adres in sayfalar[:12]:
            for pazar, secim, n_, N_ in olbg_mac_sayfasi(adres, simdi):
                bahis = None
                if pazar == "Total Goals" and (g_ := re.fullmatch(r"(Over|Under) (\d+)\.50?", secim)):
                    bahis = f"{g_.group(2)}.5 {'Üst' if g_.group(1) == 'Over' else 'Alt'}"
                    esik_n, esik_p = 5, 0.65
                elif pazar == "Both Teams to Score" and secim in ("Yes", "No"):
                    bahis = "Karşılıklı gol " + ("Var" if secim == "Yes" else "Yok")
                    esik_n, esik_p = 5, 0.65
                if bahis and N_ >= esik_n and n_ / N_ >= esik_p:
                    if ekle(m, bahis, f"OLBG'de bu pazarda {N_} yorumcunun {n_}'i bunu seçti (%{100 * n_ / N_:.0f}).",
                            "kalabalık", "OLBG yorumcu çoğunluğu"):
                        ekl += 1
                        sec_say += 1
        DIS_YORUMCU_DURUM["OLBG"] = (oku, esl, ekl)
        DIS_YORUMCU_DURUM["OLBG maç sayfası"] = (len(sayfalar[:12]), sec_say)
    except Exception as h_:
        DIS_YORUMCU_DURUM["OLBG"] = f"{type(h_).__name__}: {str(h_)[:80]}"
    # WinDrawWin: uzman tahmini (bugün, yarın); yalnız orta ve büyük güvenli olanlar. 20.12: site GitHub'ın
    # sunucularına 403 veriyor (bot engeli); engel aşılmaz, kapalı (WDW_ACIK)
    oku = esl = ekl = 0
    try:
        for yol, gun in () if not WDW_ACIK else (("today", simdi.date()), ("tomorrow", simdi.date() + timedelta(days=1))):
            h = _dis_sayfa(f"https://www.windrawwin.com/predictions/{yol}/")
            for parca_ in h.split('class="wtdesklnk">')[1:]:
                ad = re.match(r'([^<]+)</a>', parca_)
                stk = re.search(r'class="wttd wtstk">([^<]+)<', parca_)
                prd = re.search(r'class="wttd wtprd">([^<]+)<', parca_)
                sk = re.search(r'class="wttd wtsc">(\d+)-(\d+)<', parca_)
                if not (ad and stk and prd) or " v " not in ad.group(1):
                    continue
                oku += 1
                ev, dep = (html.unescape(x).strip() for x in ad.group(1).split(" v ", 1))
                m = _dis_mac_bul(havuz, ev, dep, gun=gun)
                if not m:
                    continue
                esl += 1
                guven = stk.group(1).strip()
                if guven not in ("Medium", "Large"):
                    continue
                bahis = {"Home Win": "Maç sonucu 1", "Draw": "Maç sonucu X", "Away Win": "Maç sonucu 2"}.get(prd.group(1).strip())
                if not bahis:
                    continue
                neden = (f"WinDrawWin uzman tahmini, güven: {'büyük' if guven == 'Large' else 'orta'}"
                         + (f"; skor tahmini {sk.group(1)}-{sk.group(2)}." if sk else "."))
                if ekle(m, bahis, neden, "tahmin sitesi", "WinDrawWin"):
                    ekl += 1
        if WDW_ACIK:
            DIS_YORUMCU_DURUM["WinDrawWin"] = (oku, esl, ekl)
    except Exception as h_:
        DIS_YORUMCU_DURUM["WinDrawWin"] = f"{type(h_).__name__}: {str(h_)[:80]}"
    print("Dış yorumcular (okunan, bizim maçla eşleşen, eklenen): "
          + "; ".join(f"{k}: {v}" for k, v in DIS_YORUMCU_DURUM.items()))
    return eklenen


def iddaa_yazar_karnesi_html():
    g = IDDAA_YAZAR_KARNE.get("genel")
    if not g:
        return ""
    e = html.escape
    satir = "".join(f"<li>{e(a_)}: {t}/{n} tuttu (oranlar {x:.1f} bekliyordu), 100 TL'den {100 * d / n:.0f}"
                    + (" <b>· hesaba katılmıyor</b>" if a_ in IDDAA_YAZAR_KOTU else "") + "</li>"
                    for a_, (n, t, x, d) in sorted(IDDAA_YAZAR_KARNE.items(), key=lambda z: -z[1][0])
                    if a_ != "genel" and n >= 5)
    return (f"<div class='karne'><p><b>İddaa yazarlarının karnesi</b> (iddaa.com yazar yorumları, {g[0]} sonuçlanan "
            f"futbol tahmini)</p><ul><li><b>{g[1]}</b> tuttu (%{100 * g[1] / g[0]:.0f}); oranların beklediği "
            f"%{100 * g[2] / g[0]:.0f}; 100 TL'den {100 * g[3] / g[0]:.0f} TL döndü</li>{satir}</ul>"
            "<p>Yazarların bugünkü tahminleri yorumcu tahminlerine eklenir: rahat kupon çoğunun ters düştüğü bahsi "
            "almaz, destek alanı öne koyar. Oranların beklediğinden anlamlı az tutturan yazar (en az 30 tahminde) "
            "hesaba katılmaz.</p></div>")


def yorumcu_karnesi_html():
    if not YORUMCU_KARNE.get("genel"):
        return iddaa_yazar_karnesi_html()
    n, t, e = YORUMCU_KARNE["genel"]
    turler = sorted((a[4:], x) for a, x in YORUMCU_KARNE.items() if a.startswith("tur:") and x[0] >= 5)
    satir = "".join(f"<li>{html.escape(tur)}: {x[1]}/{x[0]} tuttu (oranlar {x[2]:.1f} bekliyordu)"
                    + (" <b>· artık hesaba katılmıyor</b>" if _karne_kotu("tur:" + tur, 20) else "") + "</li>"
                    for tur, x in turler)
    return (f"<div class='karne'><p><b>Yorumcu karnesi</b> (maç önü yorumlarındaki {n} sonuçlanan tahmin)</p><ul>"
            f"<li><b>{t}</b> tuttu (%{100 * t / n:.0f})</li><li>oranların beklediği %{100 * e / n:.0f}</li>{satir}</ul>"
            "<p>Sistem yorumcuların tahminlerini kendi bahisleriyle karşılaştırır: bir yorumcu bahsin tersini söylüyor ve "
            "aynı yönde yorumcu yoksa o bahis kupona girmez. Yorumcuların tahminleri sonuçlandıkça hangi bahis türünde ve "
            "hangi gerekçeyle (form, eksik oyuncu, tepki…) isabetli oldukları ölçülür; oranlardan anlamlı kötü çıkan "
            "tür ya da gerekçe artık hesaba katılmaz.</p></div>") + iddaa_yazar_karnesi_html()


def gol_disi(ad):
    """Gol sayısına bağlı olmayan bahis (korner, kart, şut, oyuncu): açıklamada gol beklentisi yazılmaz, gol haberi
    bu bahsi etkilemez. Kullanıcı itirazı (21.12): "İlk yarı korner 4.5 Alt'ın altında neden gol beklentisi yazıyor"."""
    return ad.startswith("Oyuncu ") or kategori(ad) in (KART, 4)


def ozel_ozet(s):
    """Korner/kart/oyuncu bahsinin kendi gerekçesinden tek kısa cümle."""
    t_ = s[4] or ""
    x = re.search(r"\):\s*(.+?);\s*modelin", t_)
    if x:
        c = x.group(1)
        return ("İ" if c[:1] == "i" else c[:1].upper()) + c[1:] + "."
    x = re.match(r"(.+?) \((.+?)\) bu sezon ilk 11'de (\d+) maçta.*?toplam \d+ (.+?); ilk 11'e göre maç başına ([\d.]+)"
                 r"(?:, bu maçta rakip gücüne göre ([\d.]+))?", t_)
    if x:
        return (f"{x[1]} ilk 11'de; bu sezon ilk 11'e çıktığı maçlarda maç başına {x[5]} {x[4]}"
                + (f", bu rakibe karşı beklenen {x[6]}" if x[6] else "") + ".")
    ilk = re.split(r"(?<=[.!?])\s", t_, 1)[0]
    return ilk[:160]


def sade_gerekce(detay, m, s):
    """Kullanıcı isteği (20.12): "uzun yazınca mantıklı olmuyor, anlatabilince oluyor". En çok 3 kısa madde:
    1) bahsin dayandığı tek şey (sayılan bahiste beklenen sayı ve çizgiye uzaklık; taraf bahsinde güç farkı; gol
    bahsinde takımların gol atma ihtimali), 2) bu sezon bu sahalarda ne sıklıkla oldu, 3) ne sıklıkla tutar."""
    ev, dep, ad = m["HomeTeam"], m["AwayTeam"], s[0]
    madde = []
    e_ = esik_payi(detay, m, ad)
    d = mac_dagilimi(detay, m)
    if e_:
        z, mu, sd, c, birim = e_
        gerek = (f"en az {int(c) + 1} {birim} yeterli" if ad.endswith("Üst") else f"en fazla {int(c)} {birim} olmalı")
        madde.append(f"Bu maçta yaklaşık {mu:.1f} {birim} bekleniyor; bu bahis için {gerek}"
                     + (f", yani {abs(c - mu):.1f} {birim} pay var." if z > 0 else
                        f". Beklenen çizginin öbür tarafında: riskli."))
    elif gol_disi(ad):
        madde.append(ozel_ozet(s))
    elif d and re.fullmatch(r"(İlk yarı )?Karşılıklı gol (Var|Yok)", ad):
        ilk = ad.startswith("İlk yarı")
        top = sum(d[1].values()) or 1.0
        pe = sum(w for (h, a, x, y), w in d[1].items() if (x if ilk else h) > 0) / top
        pd = sum(w for (h, a, x, y), w in d[1].items() if (y if ilk else a) > 0) / top
        madde.append(f"{'İlk yarıda gol' if ilk else 'Gol'} atma ihtimali: {ev} %{100 * pe:.0f}, {dep} %{100 * pd:.0f}"
                     + (" (ikisi de yüksek)." if ad.endswith("Var") and min(pe, pd) >= 0.65 else
                        " (biri düşük)." if ad.endswith("Yok") and min(pe, pd) <= 0.55 else "."))
    elif d and (s[5] == 0 or ad.startswith(("Maç sonucu", "Çifte şans", "Handikap"))):
        l1, l2 = d[0]
        guclu = ev if l1 - l2 >= 0.35 else dep if l2 - l1 >= 0.35 else None
        satir = (f"Oranlara göre beklenen skor {l1:.1f}-{l2:.1f}: "
                 + (f"{guclu} açık ara daha güçlü." if guclu and abs(l1 - l2) >= 0.9 else
                    f"{guclu} daha güçlü." if guclu else "iki takım denk."))
        _, sira = puan_tablosu(detay.tum.get(m["Div"], []))
        if m["Div"] not in AVRUPA and ev in sira and dep in sira:
            satir += f" Ligde {ev} {sira.index(ev) + 1}., {dep} {sira.index(dep) + 1}. sırada."
        madde.append(satir)
    elif d:
        l1, l2 = d[0]
        madde.append(f"Oranlara göre beklenen skor {l1:.1f}-{l2:.1f} (toplam {l1 + l2:.1f} gol).")
    # kart ve kornerde beklenen sayının nereden geldiği: iki takımın eğilimi ve hakem (kullanıcı, 20.12: "hakem
    # ortalama ama takımlar sert oynuyorsa sistem bunu akıllıca yorumlamalı"; model ikisini birlikte hesaplar)
    bil = next((STAT_MU.get((ev, dep, a_, b_)) for d_, a_, b_, _, _ in _STAT_SAYIM if b_ and re.fullmatch(d_, ad)), None)
    if e_ and bil and len(bil) > 2 and bil[2].get("orta"):
        x = bil[2]
        kart = "kart" in e_[4]
        sert = lambda v: " (sert)" if kart and v >= 1.15 * x["orta"] else " (sakin)" if kart and v <= 0.85 * x["orta"] else ""
        satir = (f"{ev} maç başına {x['ev']:.1f}{sert(x['ev'])}, {dep} {x['dep']:.1f}{sert(x['dep'])} "
                 + ("kart görüyor" if kart else "korner kullanıyor") + f" (ligde takım başına {x['orta']:.1f})")
        if kart:
            h_ = x.get("hakem") or 1.0
            satir += ("; hakem kart vermeye eğilimli" if h_ >= 1.05 else "; hakem az kart verir" if h_ <= 0.95
                      else "; hakem ortalama" if m.get("hakem") else "; hakem henüz belli değil")
            satir += ". Beklenen sayı bunların hepsiyle birlikte hesaplandı."
        else:
            satir += "."
        madde.append(satir)
        n1 = n2 = 0
    else:
        try:
            _, _, k1, n1, k2, n2 = gecmis_tutma(detay, m, ad)
        except Exception:
            n1 = n2 = 0
    if n1 >= 3 and n2 >= 3:
        madde.append(f"Bu sezon bu sonuç {ev} evindeki {n1} maçın {k1}'{_bulunma(k1)}, {dep} deplasmandaki "
                     f"{n2} maçın {k2}'{_bulunma(k2)} oldu.")
    o = IDDAA.get((mac_no(m), ad), (s[1],))[0]
    k = round(10 * s[2])
    madde.append(f"Tutma ihtimali %{100 * s[2]:.0f}: 10 maçın yaklaşık {k}'{_bulunma(k)} tutar (oran {o:.2f}).")
    return madde[:3]


def _haber_yonu(ad, etki, taraf):
    """Haberin etkisi bu bahsi destekliyor mu: +1, -1 ya da 0."""
    if not etki:
        return 0
    if taraf is not None and etki in ("ev_zayif", "dep_zayif", "ev_guclu", "dep_guclu"):
        lehine = {("ev_guclu", 0), ("dep_zayif", 0), ("dep_guclu", 1), ("ev_zayif", 1)}
        return 1 if (etki, taraf) in lehine else -1
    if etki in ("gol_artar", "gol_azalir") and not gol_disi(ad):
        cok_gol = ad.endswith("Üst") or ad.startswith("Karşılıklı gol Var")
        az_gol = ad.endswith("Alt") or ad.startswith("Karşılıklı gol Yok")
        if cok_gol or az_gol:
            return 1 if (etki == "gol_artar") == cok_gol else -1
    return 0


def benim_gorusum(detay, m, s):
    """Kullanıcı isteği (20.12): "1.60 oranda sistemin kendi görüşü ve yorumu olsun". Sistemin kendi kararı, düz
    Türkçe: (sınıf, karar cümlesi, [çünkü...], risk ya da ""). Gerçekçi ihtimal: piyasa ihtimali + hesabımın farkının
    geçmiş sınamada gerçek çıkan kısmı (GORUS_SINAMA); İddaa oranıyla karşılaştırılır. Gerekçeler bahsi destekleyen
    en güçlü iki bilgi; risk en güçlü karşı bilgi."""
    ev, dep, ad = m["HomeTeam"], m["AwayTeam"], s[0]
    o = IDDAA.get((mac_no(m), ad), (s[1],))[0]
    p = gercekci_p(s)  # kuponları kuran hesapla aynı ihtimal (tutarlılık denetimi 21.12)
    deger = p * o
    tipik = iddaa_tipik_deger()
    if deger >= 1.02:
        sinif, karar = "iyi", (f"Oynarım. Oran %{100 / o:.0f} diyor, ben %{100 * p:.0f} görüyorum: bu bahis oranından "
                               "sık gelir.")
    elif p >= 0.70:
        sinif, karar = "iyi", (f"Kupon için uygun: %{100 * p:.0f} tutar. Fiyatı biraz ucuz (İddaa payı), tek başına "
                               "kazandırmaz ama kuponu sağlamlaştırır.")
    elif deger >= 0.95:
        sinif, karar = "orta", f"Fiyatı yaklaşık adil: %{100 * p:.0f} tutar, oran da bunu söylüyor."
    elif deger >= tipik - 0.02:
        sinif, karar = "orta", (f"Fiyatı İddaa'nın ortalamasında: %{100 * p:.0f} tutar. İddaa'nın payı yüzünden tek başına "
                                "kazandırmaz, ama kupona girecek bahislerin en az kaybettirenlerinden.")
    else:
        sinif, karar = "kotu", (f"Bu fiyattan oynamam: %{100 * p:.0f} tutar ama {o:.2f} oran %{100 / o:.0f} gerektiriyor.")
    lehte, aleyhte = [], []
    taraf = bahis_tarafi(ad) if s[5] == 0 else None
    b = (detay.baglam.get(mac_no(m), ([], {}))[1] or {}) if detay is not None else {}
    if taraf is not None and b.get("perf"):
        kendi, rakip = b["perf"][taraf], b["perf"][1 - taraf]
        if kendi >= rakip + 3:
            lehte.append(f"rakiplerin gücüne göre form {(ev, dep)[taraf]} tarafında")
        elif rakip >= kendi + 3:
            aleyhte.append(f"rakiplerin gücüne göre form {(dep, ev)[taraf]} tarafında")
    e_ = esik_payi(detay, m, ad)
    if e_:
        (lehte if e_[0] >= ESIK_RAHAT else aleyhte if e_[0] < ESIK_GENEL else lehte).append(
            f"beklenen {e_[1]:.1f} {e_[4]}, çizgiden {abs(e_[3] - e_[1]):.1f} uzak" if e_[0] >= ESIK_GENEL
            else f"beklenen {e_[1]:.1f} {e_[4]}, çizgiye çok yakın")
    try:
        _, _, k1, n1, k2, n2 = gecmis_tutma(detay, m, ad)
        if n1 + n2 >= 8:
            oran_ = (k1 + k2) / (n1 + n2)
            if oran_ >= p + 0.08:
                lehte.append(f"bu sezon bu sahalarda {n1 + n2} maçın {k1 + k2}'{_bulunma(k1 + k2)} oldu")
            elif oran_ <= p - 0.12:
                aleyhte.append(f"bu sezon bu sahalarda {n1 + n2} maçın yalnız {k1 + k2}'{_bulunma(k1 + k2)} oldu")
    except Exception:
        pass
    if detay is not None:
        yd, yk = yorumcu_uyumu(detay, m, s)
        if len(yd) > len(yk):
            lehte.append(f"{len(yd)} yorumcu aynı yönde" + (f", {len(yk)} ters" if yk else ""))
        elif yk:
            aleyhte.append(f"{len(yk)} yorumcu tersini söylüyor")
    for tr_, oz_, et_ in onemli_istihbarat(m, 4):
        yon_ = _haber_yonu(ad, next((k for k, v in _ETKI_TR.items() if v == et_), ""), taraf)
        if yon_ > 0:
            lehte.insert(0, f"haber: {oz_.rstrip('.')}")
        elif yon_ < 0:
            aleyhte.append(f"haber: {oz_.rstrip('.')}")
    try:
        k_ = kilit_karari(detay, m, s)
    except Exception:
        k_ = None
    if k_ and k_[0] == "kotu":
        aleyhte.insert(0, "kilit eksik bu bahsi zayıflatıyor")
    if not lehte:
        d = mac_dagilimi(detay, m)
        if gol_disi(ad):
            lehte.append(ozel_ozet(s).rstrip("."))
        elif d:
            lehte.append(f"oranlara göre beklenen skor {d[0][0]:.1f}-{d[0][1]:.1f}")
    if aleyhte and sinif == "iyi" and len(aleyhte) >= len(lehte):
        sinif = "orta"
        karar += " Ama karşı bilgiler de var, dikkatli ol."
    return sinif, karar, lehte[:2], (aleyhte[0] if aleyhte else "")


def gorus_kutusu(detay, m, s):
    try:
        sinif, karar, lehte, risk_ = benim_gorusum(detay, m, s)
    except Exception as h:
        print(f"Görüş yazılamadı ({m['HomeTeam']} - {m['AwayTeam']}, {s[0]}): {type(h).__name__}: {h}")
        return ""
    e = html.escape
    return (f"<div class='gorus-kutu {sinif}'><b>Görüşüm:</b> {e(karar)}"
            + (f" <span class='cunku'>{'Lehine olanlar' if sinif == 'kotu' else 'Çünkü'}: {e('; '.join(lehte))}.</span>"
               if lehte else "")
            + (f" <span class='risk-not'>Risk: {e(risk_)}.</span>" if risk_ else "") + "</div>")


def bacak_ayrinti(detay, m, s):
    """Bir bahsin altındaki her şey: kısa gerekçe görünür, uzun kısımlar açılır kapanır."""
    e = html.escape
    yorum, _ = detay.baglam.get(mac_no(m), ([], {}))
    _, uyari = mantik_kontrolu(detay, m, s)
    g = gorus(detay, m, s)
    kisa, uzun = kisa_gerekce(detay, m, s), anlati(detay, m, s)
    destek, karsi = kaynak_uyumu(detay, m, s)
    cip = []
    if s[7]:
        cip.append("<span class='etiket e-orta'>≈ Oran tahmini</span>")
    hab = ISTIHBARAT.get(mac_no(m), [])
    if hab:
        yeni = sum(x["yeni"] for x in hab)
        cip.append(f"<span class='etiket {'e-orta' if yeni else 'e-soluk'}'>Haber: {len(hab)}"
                   f"{f', {yeni} yeni' if yeni else ''}</span>")
    rozet = "".join(f"<span>{e(t)} {form_rozeti(detay, m['Div'], t)}</span>" for t in (m["HomeTeam"], m["AwayTeam"]))
    sen = senaryo_yazisi(detay, m)
    # kullanıcı isteği (20.12): görünen kısım kısa ve düz Türkçe: ne oynuyoruz, neden, ne sıklıkla tutar (en çok 3
    # madde); senaryo, uzun yorum ve kontroller açılır kısımda
    dil = bahis_dili(s[0], m["HomeTeam"], m["AwayTeam"])
    sade = sade_gerekce(detay, m, s)
    metin = (f"<div class='rozetler'>{rozet}{''.join(cip)}</div>"
             + f"<div class='neden sade'><b>Neden bu bahis?</b>"
             + (f" <span class='tercih'>{e(dil[0].upper() + dil[1:])}.</span>" if dil else "")
             + f"<ul>{''.join(f'<li>{e(x)}</li>' for x in sade)}</ul></div>" + gorus_kutusu(detay, m, s))
    haber_ = onemli_istihbarat(m, 2)
    if haber_:
        metin += ("<div class='haber-kisa'><b>Maçtan haber:</b><ul class='haber-kisa'>" + "".join(
            f"<li><span class='cip orta'>{e(tr_)}</span> {e(oz_)}" + (f" <small>({e(et_)})</small>" if et_ else "") + "</li>"
            for tr_, oz_, et_ in haber_) + "</ul></div>")
    if uyari:
        metin += f"<p class='uyari-satir bahse'>⚠ {e(uyari[0])}</p>"
    if g and g[0] and "önermiyorum" in g[1]:
        metin += f"<div class='gorus bahse g{g[0]}'><b>Sistemin görüşü:</b> {e(g[1])}</div>"
    mantik = ("<br>".join("⚠ " + e(u) for u in uyari) if uyari else
              "✔ Takvim, puan durumu, form ve piyasa hareketinde bu bahse ters düşen bir durum yok.")
    metin += (f"<details class='bahse'><summary>Ayrıntılı gerekçe ve kontroller</summary>"
              + (f"<p class='neden'><b>Senaryo:</b> {e(sen[9:] if sen.startswith('Senaryo: ') else sen)}</p>" if sen else "")
              + (f"<p class='neden'><b>Maç yorumu:</b> {e(uy)}</p>" if (uy := uzman_yorumu(detay, m, s)) else "")
              + f"<p class='neden'><b>Sayılarla:</b><br>{'<br>'.join(map(e, kisa))}</p>"
              + (f"<p class='neden'>{e(uzun)}</p>" if uzun else "")
              + (f"<p class='neden'><b>Sistemin görüşü:</b> {e(g[1])}</p>" if g else "")
              + f"<p class='neden'><b>Veriler birbirini destekliyor mu?</b><br>"
              + "<br>".join(["✔ " + e(x) for x in destek] + ["✘ " + e(x) for x in karsi]) + "</p>"
              + f"<p class='neden'><b>Mantık kontrolü:</b><br>{mantik}</p>"
              f"<p class='neden'><b>Sistemin kontrolleri:</b><br>{'<br>'.join(map(e, secim_nedeni(detay, m, s)))}</p>"
              f"<p class='neden'><b>Sayılar:</b> {e(s[4])}</p>"
              f"<p class='neden'><b>Kadronun bu bahse etkisi:</b> {e(detay.ilgi(m, s[0]))}</p>"
              + (f"<p class='neden'><b>Kilit oyuncu kararı:</b> {e(kilit_karari(detay, m, s)[1])}</p>" if kilit_karari(detay, m, s) else "")
              + "</details>")
    if yorum:
        metin += ("<details><summary>Maç yorumu: form, puan durumu, takvim</summary>"
                  + "".join(f"<p class='yorum'>{e(y)}</p>" for y in yorum) + "</details>")
    metin += istihbarat_html(m)
    metin += (f"<details><summary>Kadro ve sakatlık</summary><p class='yorum'>"
              f"{'<br>'.join(map(e, detay.kadro_yazisi(m)))}<br>{haber(m)}</p></details>")
    return metin + mac_dosyasi(detay, m)


def iddaa_mbs(m, s):
    """İddaa'da bu bahsin en az kaç maçlık kuponda oynanabildiği (bülten yoksa ya da bahis bültende yoksa 1)."""
    return IDDAA.get((mac_no(m), s[0]), (0, 1))[1] or 1


def iddaa_suzgeci(bolum, ozet=None):
    """Kullanıcının kararı: İddaa bülteni alınabildiyse kuponlara yalnız İddaa'da oynanabilen bahisler girer (ikinci
    yarı golü, sarı kart gibi İddaa'da olmayan bahisler ve bültende bulunmayan maçlar çıkar). Bülten alınamadıysa
    (ör. bilgisayardaki uygulama Türkiye dışından açıldıysa) kuponlar eskisi gibi kurulur."""
    if not IDDAA_MAC:
        return bolum
    if len(IDDAA_KAPSAM) > 2 and IDDAA_KAPSAM[2] < 30:
        # bülten eksik gelmiş (çok az maç): kuponlar boş kalmasın diye süzgeç uygulanmaz
        if ozet is not None:
            ozet["iddaa eksik"] = 1
        return bolum
    v, cikan, mac_yok = [], 0, 0
    for m, sec in bolum:
        # kullanıcı İddaa'da oynuyor: kuponun oranı (en az 5 kuralı, toplam oran) İddaa'nın kendi oranıyla hesaplanır;
        # yabancı sitelerin oranı İddaa'dan bacak başı %10-15 yüksek olduğu için eskiden "5+" kupon İddaa'da ~4 ediyordu
        kalan = [(s[0], IDDAA[(mac_no(m), s[0])][0]) + tuple(s[2:]) for s in sec if (mac_no(m), s[0]) in IDDAA]
        cikan += len(sec) - len(kalan)
        if kalan:
            v.append((m, kalan))
        else:
            mac_yok += 1
    if ozet is not None:
        ozet["iddaa dışı bahis"] += cikan
        ozet["iddaa dışı maç"] += mac_yok
    return v


IDDAA_OYNANIR = []  # tanı: (bahis sayısı, bültende olmayan, MBS'ye uymayan, olmayanların adları) her kupon için


def iddaa_oynanirlik(sec):
    """Kupon İddaa'da bu haliyle oynanabilir mi: her bahis bültende var mı, MBS (en az kaç maçlık kupon) uyuyor mu.
    İddaa bülteni alınamadıysa hiçbir şey yazmaz."""
    if not IDDAA:
        return ""
    e = html.escape
    yok = [f"{m['HomeTeam']} - {m['AwayTeam']}: {s[0]}" for m, s in sec if (mac_no(m), s[0]) not in IDDAA]
    mbs = [(IDDAA[(mac_no(m), s[0])][1], m, s) for m, s in sec if (mac_no(m), s[0]) in IDDAA]
    asan = [(b, m, s) for b, m, s in mbs if b > len(sec)]
    IDDAA_OYNANIR.append((len(sec), len(yok), len(asan), [s[0] for m, s in sec if (mac_no(m), s[0]) not in IDDAA]))
    if not yok and not asan:
        return ("<p class='fis-not'><small>İddaa'da bu haliyle oynanabilir: bütün bahisler bültende, MBS kuralına "
                "uyuyor.</small></p>")
    satir = []
    if yok:
        satir.append("İddaa bülteninde olmayan bahis: " + "; ".join(e(x) for x in yok)
                     + ". “Bahsi değiştir” ile İddaa'da olan bir seçeneğe geçebilirsin.")
    for b, m, s in asan:
        satir.append(f"{e(m['HomeTeam'])} - {e(m['AwayTeam'])}: {e(s[0])} İddaa'da en az {b} maçlık kuponda "
                     f"oynanabiliyor (MBS {b}); bu kupon {len(sec)} maçlık.")
    return "<p class='fis-not'><small>İddaa notu: " + " ".join(satir) + "</small></p>"


def iddaa_notu(m, s):
    x = IDDAA.get((mac_no(m), s[0]))
    if not x or abs(x[0] - s[1]) < 1e-9:
        return ""
    return f"İddaa {x[0]:.2f}{' · MBS ' + str(x[1]) if x[1] > 1 else ''} · "


def tablo(baslik, kupon, detay):
    e = html.escape
    if not kupon:
        if baslik.startswith("Özel sürpriz"):
            return ""  # veri tabanlı özel sürpriz yalnız gerekçeli aday çıkınca gösterilir
        bos = ("Bugün ince elemeden geçen bahislerle (her biri ya %50+ tutan ve oran, model, sezon geçmişi aynı yönde "
               "olan, ya da yüksek oranlı olup takımların verisiyle gerekçeli) 100 orana ulaşılamadı. Oranı yükseltmek "
               "için gerekçesiz bahis eklenmediği için kupon kurulmadı." if "100+" in baslik
               else "Bu maçlarla bu oran aralığında, her bahsi gerekçeli bir kupon kurulamadı.")
        return (f"<section class='fis'><div class='fis-ust'><h2>{baslik}</h2></div>"
                f"<p class='fis-bos'>{bos}</p></section>")
    lp, oran, sec = kupon
    p = math.exp(lp)
    satir = "".join(
        f"<tr class='bacak' data-mac='{mac_no(m)}' data-oran='{s[1]}' data-p='{s[2]:.4f}' data-tah='{int(s[7])}'"
        f" data-iddaa='{IDDAA.get((mac_no(m), s[0]), ('',))[0]}' data-bas='{baslama_ms(m)}'>"
        f"<td>{e(m['Date'])} {e(m['Time'])}<span class='durum'></span><br><small>{e(LIGLER[m['Div']])}</small></td>"
        f"<td><span class='mac-ac' data-mac='{mac_no(m)}' role='button' tabindex='0'>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</span></td><td class='ad'><b>{s[0]}</b>{kilit_rozeti(detay, m, s)}{esik_rozeti(detay, m, s)}{guven_rozeti(detay, m, s)}</td>"
        f"<td class='oran'>{'≈' if s[7] and (mac_no(m), s[0]) not in IDDAA else ''}{s[1]:.2f}<br><small>{iddaa_notu(m, s)}değer sınırı {1 / s[2]:.2f}</small></td>"
        f"<td class='risk'>{risk(s[2])}</td></tr>"
        f"<tr class='ayrinti'><td colspan='5'>{bacak_ayrinti(detay, m, s)}"
        f"<button onclick='secenekler(this)'>Bahsi değiştir</button><div class='liste'></div></td></tr>"
        for m, s in sec)
    ayrinti = "".join(
        "<p><small>" + "<br>".join(e(x) for x in detay.aciklama[(m["Div"], m["HomeTeam"], m["AwayTeam"])])
        + "</small></p>" for m, _ in sec)
    tur = " data-tur='iddaa'" if baslik.startswith("İddaa kuponu") else ""
    siklik = (f"<p class='fis-not'><small>İnce elendi: her bahis ya %50+ tutuyor ve oran, model, sezon geçmişi aynı "
              f"yönde; ya da yüksek oranlı olup takımların verisiyle gerekçeli (gerekçesi bahsin altında). Bizim "
              f"hesabımıza göre bu kupon yaklaşık {1 / p:.0f} denemede bir tutar; 100 TL'den ortalama "
              f"{100 * p * oran:.0f} TL döner.</small></p>" if "100+" in baslik else "")
    io_ = [IDDAA.get((mac_no(m), s[0]), (None,))[0] for m, s in sec]
    if all(io_):  # İddaa'da oynanırsa gerçek bedel: İddaa her bahiste pay keser, maç sayısı arttıkça katlanır
        ioran = math.prod(io_)
        siklik += (f"<p class='fis-not'><small>İddaa oranlarıyla toplam {ioran:.2f}: bizim ihtimallerimizle 100 TL'den "
                   f"ortalama {100 * p * ioran:.0f} TL geri döner (İddaa'nın her bahiste kestiği pay maç sayısıyla "
                   "katlanır; az maçlı kupon daha az kaybettirir).</small></p>")
    siklik += iddaa_oynanirlik(sec)
    if baslik.startswith("Rahat kupon"):
        siklik = (f"<p class='fis-not'><small>Her bahis tek başına en az %70 tutuyor; sayılan bahislerde çizgi "
                  "beklenenden belirgin uzak; derbi ve rotasyon riski olan maç yok; yorumcular ters demiyor. Bu kupon "
                  f"yaklaşık <b>10 denemede {10 * p:.0f}</b> tutar.</small></p>") + siklik
    siklik += son_hali(sec)
    return (f"<section class='fis'{tur}><div class='fis-ust'><div><h2>{baslik}</h2>"
            f"<p class='fis-alt'>{len(sec)} maçlık kupon</p></div>"
            f"<div class='fis-oran'><span>Toplam oran</span><b class='toplam'>{'≈' if any(s[7] and (mac_no(m), s[0]) not in IDDAA for m, s in sec) else ''}"
            f"{oran:.2f}</b></div></div>"
            f"<div class='fis-risk'><p>Kupon riski <b class='kriski'>{risk(p)}</b></p>"
            f"<div class='cubuk'><i class='{risk_sinifi(p)}' style='width:{100 * (1 - p):.0f}%'></i></div></div>"
            f"{siklik}<div class='delik'></div><table class='bacaklar'>"
            f"<tr class='baslik'><th>Tarih</th><th>Maç</th><th>Tahmin</th><th>Oran</th><th>Risk</th></tr>{satir}</table>"
            f"<div class='fis-alt-kisim'><p><small>Değer kuralı: İddaa oranı <b>değer sınırının</b> üstünde değilse o bahis "
            f"uzun vadede kaybettirir. Bu kuponun toplam değer sınırı: <b class='sinir'>{1 / p:.2f}</b>.</small></p>"
            f"<div class='fis-dugmeler'><button class='ana' onclick='kuponAl(this)'>Bu kuponu kuponuma al</button>"
            f"<button class='paylas' onclick='kuponPaylas(this)'>Kopyala / paylaş</button></div>"
            f"<details><summary>Maçların sonuç geçmişi (G: galibiyet, B: beraberlik, M: mağlubiyet)</summary>{ayrinti}"
            f"</details></div></section>")


def mac_no(m):
    return f"{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}".replace("'", "’")


BETIK = """
function sinif(p){var r=(1-p)*100;return r<45?'r1':r<70?'r2':'r3'}
function renk(p){return "<span class='r "+sinif(p)+"'>%"+((1-p)*100).toFixed(1)+"</span>"}
function secenekler(dugme){
 var kutu=dugme.nextElementSibling; if(kutu.innerHTML){kutu.innerHTML='';return}
 var satir=dugme.closest('tr').previousElementSibling, liste=VERI[satir.dataset.mac].slice();
 if(satir.closest('section').dataset.tur==='iddaa') liste=liste.filter(function(s){return s[6]}).map(function(s){s=s.slice();s[1]=s[6];s[4]=0;return s});
 liste=liste.filter(function(s){return !s[7]});  // gerekçesiz (yalnız oranı yükseltecek) bahis önerilmez
 if(typeof IDDAA_VAR!=='undefined'&&IDDAA_VAR) liste=liste.filter(function(s){return s[6]}).map(function(s){s=s.slice();s[1]=s[6];s[4]=0;return s});  // yalnız İddaa'da oynanabilenler, İddaa oranıyla
 liste.sort(function(a,b){return b[2]-a[2]});
 liste.forEach(function(s){
  var d=document.createElement('div'); d.className='secenek';
  d.innerHTML="<b></b> &middot; oran "+(s[4]?'≈':'')+s[1].toFixed(2)+" &middot; risk "+renk(s[2])+"<br><small></small><br>";
  d.querySelector('b').textContent=s[0]; d.querySelector('small').textContent=s[3];
  var b=document.createElement('button'); b.textContent='Bunu seç';
  b.onclick=function(){
   satir.dataset.oran=s[1]; satir.dataset.p=s[2]; satir.dataset.iddaa=s[6]||'';
   satir.querySelector('.ad b').textContent=s[0];
   satir.dataset.tah=s[4];
   satir.querySelector('.oran').innerHTML=(s[4]?'≈':'')+s[1].toFixed(2)+'<br><small>değer sınırı '+(1/s[2]).toFixed(2)+'</small>';
   satir.querySelector('.risk').innerHTML=renk(s[2]);
   dugme.parentNode.querySelectorAll('.bahse').forEach(function(x){x.remove()});
   dugme.parentNode.querySelectorAll('.neden').forEach(function(x,i){if(i)x.remove()});
   var n=dugme.parentNode.querySelector('.neden'); n.innerHTML='<b>Senin seçimin (sistem seçmedi):</b> ';
   n.appendChild(document.createTextNode(s[3]));
   var kart=satir.closest('section'),o=1,p=1,yak=false;
   kart.querySelectorAll('tr[data-mac]').forEach(function(t){o*=+t.dataset.oran;p*=+t.dataset.p;yak=yak||t.dataset.tah=='1'});
   kart.querySelector('.toplam').textContent=(yak?'≈':'')+o.toFixed(2);
   kart.querySelector('.kriski').innerHTML=renk(p);
   kart.querySelector('.sinir').textContent=(1/p).toFixed(2);
   var cb=kart.querySelector('.cubuk i'); if(cb){cb.className=sinif(p);cb.style.width=((1-p)*100).toFixed(0)+'%'}
   kutu.innerHTML='';
  };
  d.appendChild(b); kutu.appendChild(d);
 });
}
"""


KENDI = """<section id='kendi'><h2>Kuponum</h2>
<p><small>Bir maç seç, bahis ara ve <b>Ekle</b>'ye bas, ya da Kuponlar sekmesinden hazır kuponu al. Her maçtan tek
bahis alınır. İddaa'daki oranı yazıp <b>Oynadım</b> dersen takibe girer.</small></p>
<div class='lig-sec' role='tablist' aria-label='Lig grubu'><button type='button' data-g='1' role='tab'>5 büyük + Süper Lig</button><button type='button' data-g='0' role='tab'>Diğer ligler</button></div>
<input id='ktakim' type='search' placeholder='Takım ara (ör. Walsall)' aria-label='Takım ara'>
<select id='kmac' class='gizli-secim' aria-label='Maç'></select><div id='kmaclar' class='mac-kartlar'></div>
<input id='kara' placeholder='Seçili maçta bahis ara: korner, gol, kart...'>
<div id='sepet'></div><div id='kliste'></div></section>
<section><h2>Oynadıklarım: gerçek kâr-zarar</h2>
<p>Aylık harcama sınırın (TL): <input id='sinir' inputmode='decimal' placeholder='istersen yaz'></p>
<div id='ozet'></div><div id='oynanan'></div>
<p><small>Sonuçlar, veri geldikçe (genelde ertesi akşam) sayfa açılınca kendiliğinden işlenir. Oyuncu bahislerini
elle işaretle. Kayıtlar bu bilgisayardaki tarayıcıda durur; tarayıcı verilerini silersen kayıtlar da silinir.</small></p>
</section>"""

KENDI_BETIK = """
(function(){
 var mac=document.getElementById('kmac'); if(!mac) return;
 var ara=document.getElementById('kara'), liste=document.getElementById('kliste'), kutu=document.getElementById('sepet');
 var GRUP=['Taraf','Gol','Yarı','Kart','Korner ve şut','Oyuncu'], sepet={}, kayit=[];
 function oku(k,v){try{return JSON.parse(localStorage.getItem(k))||v}catch(e){return v}}
 function yaz_(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){alert('Tarayıcı kaydetmeye izin vermiyor.')}}
 sepet=oku('sepet',{}); kayit=oku('oynanan',[]);
 Object.keys(sepet).forEach(function(k){if(!VERI[k]||!MACLAR[k]||sepet[k].mac!==MACLAR[k]) delete sepet[k]});
 function sade(x){return String(x).toLocaleLowerCase('tr').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ı/g,'i')}
 var GRP=(typeof MACGRUP!=='undefined')?MACGRUP:{}, grup=Object.keys(MACLAR).some(function(k){return GRP[k]===1})?1:0;
 var ligDugme=document.querySelectorAll('.lig-sec button');
 function uyan(k,q){return (GRP[k]===1?1:0)===grup && (!q||sade(MACLAR[k]).indexOf(q)>=0)}
 function maclariDiz(q){
  var once=mac.value; mac.innerHTML=''; var n=0;
  if(q && !Object.keys(MACLAR).some(function(k){return uyan(k,q)}) &&
     Object.keys(MACLAR).some(function(k){return (GRP[k]===1?1:0)!==grup && sade(MACLAR[k]).indexOf(q)>=0})) grup=1-grup;  // aranan takım öbür sekmedeyse oraya geç
  ligDugme.forEach(function(b){var s=+b.dataset.g===grup; b.classList.toggle('secili',s); b.setAttribute('aria-selected',s)});
  Object.keys(MACLAR).forEach(function(k){if(!uyan(k,q)||bitmis(k))return;
   var o=document.createElement('option');o.value=k;o.textContent=MACLAR[k];mac.appendChild(o);n++});
  if(!n){var o=document.createElement('option');o.value='';o.textContent=q?'Bu takımın maçı yok':'Bu grupta maç yok';mac.appendChild(o)}
  if(mac.value!==once) mac.dispatchEvent(new Event('change'));
  kartlariCiz();
 }
 // maç seçimi açılır liste yerine gün gün kartlar: saat, maç, lig, hakem; seçilen vurgulu
 var kartlar=document.getElementById('kmaclar');
 function bitmis(k){var y=(MACLAR[k]||'').split(' · ')[0].split(' '), g=(y[0]||'').split('/'), s=(y[1]||'').split(':');
  if(g.length!==3)return false; return Date.now()-new Date(+g[2],+g[1]-1,+g[0],+s[0]||0,+s[1]||0).getTime()>=115*60000}
 function kartlariCiz(){
  if(!kartlar)return; kartlar.innerHTML=''; var gun='';
  [].forEach.call(mac.options,function(o){ if(!o.value){var b=document.createElement('p');b.className='bos';b.textContent=o.textContent;kartlar.appendChild(b);return}
   var y=MACLAR[o.value]||'', p=y.split(' · '), tz=(p[0]||'').split(' '), g=tz[0]||'';
   var gp=g.split('/'), sp=(tz[1]||'').split(':'), bas=gp.length===3?new Date(+gp[2],+gp[1]-1,+gp[0],+sp[0]||0,+sp[1]||0).getTime():0;
   var fark=bas?(Date.now()-bas)/60000:-1;
   if(g!==gun){gun=g;var h=document.createElement('div');h.className='gun-baslik';h.textContent=g;kartlar.appendChild(h)}
   var x=document.createElement('button'); x.type='button'; x.className='mac-kart'+(o.value===mac.value?' secili':'');
   var ad=(p.slice(1).join(' · ')), lig=(ad.match(/\\(([^()]*)\\)$/)||['',''])[1]; ad=ad.replace(/\\s*\\([^()]*\\)$/,'');
   var s1=document.createElement('span');s1.className='saat';s1.textContent=tz[1]||'';
   var s2=document.createElement('span');s2.className='ad';s2.textContent=ad;
   var s3=document.createElement('small');s3.textContent=lig+((typeof HAKEMLER!=='undefined'&&HAKEMLER[o.value])?' · '+HAKEMLER[o.value]:'');
   if(fark>=0){var dr=document.createElement('span');dr.className='durum';dr.textContent=fark<115?'oynanıyor':'bitti';s1.appendChild(dr)}
   x.appendChild(s1);x.appendChild(s2);x.appendChild(s3);
   x.onclick=function(){mac.value=o.value;mac.dispatchEvent(new Event('change'));kartlariCiz();
    var a=document.getElementById('kara'); if(a&&a.scrollIntoView)a.scrollIntoView({block:'center',behavior:'smooth'})};
   kartlar.appendChild(x)});
 }
 var takimAra=document.getElementById('ktakim');
 function aranan(){return takimAra?sade(takimAra.value.trim()):''}
 ligDugme.forEach(function(b){b.onclick=function(){grup=+b.dataset.g; maclariDiz(aranan())}});
 maclariDiz('');
 if(takimAra) takimAra.oninput=function(){maclariDiz(aranan())};
 function el(ad,yazi){var x=document.createElement(ad); if(yazi!==undefined)x.textContent=yazi; return x}
 function sayiya(x){return parseFloat(String(x||'').replace(',','.'))}
 function sakla(){yaz_('sepet',sepet)}
 function kategori(k,ad){var s=(VERI[k]||[]).filter(function(x){return x[0]===ad})[0]; return s?s[5]:5}
 function ekle(k,leg){leg.mac=MACLAR[k];sepet[k]=leg;sakla();ciz()}
 window.kuponAl=function(dugme){
  var satirlar=dugme.closest('section').querySelectorAll('tr[data-mac]'); sepet={};
  satirlar.forEach(function(t){var k=t.dataset.mac; if(!MACLAR[k])return;
   sepet[k]={mac:MACLAR[k],ad:t.querySelector('.ad b').textContent,oran:+t.dataset.oran,p:+t.dataset.p,tah:t.dataset.tah=='1',iddaa:t.dataset.iddaa||''}});
  sakla();ciz();sekme('kuponum');
 };
 window.oyuncuEkle=function(dugme){
  var d=dugme.parentNode,k=d.dataset.mac; if(!MACLAR[k])return;
  ekle(k,{ad:d.dataset.ad,oran:1/+d.dataset.p,p:+d.dataset.p,tah:true}); dugme.textContent='Eklendi ✔';
 };
 function ciz(){
  kutu.innerHTML=''; var k=Object.keys(sepet); if(!k.length){kutu.appendChild(el('p','Kuponun boş.'));return}
  var o=1,p=1,yaz=1,tam=true,tah=false;
  k.forEach(function(i){
   var b=sepet[i], d=el('div'); d.className='secenek';
   d.appendChild(el('div',b.mac)); d.appendChild(el('b',b.ad+' · '+(b.tah?'≈':'')+b.oran.toFixed(2)+' · tutma %'+(100*b.p).toFixed(0)));
   var rs=el('div'); rs.innerHTML='Risk: '+renk(b.p)+' · değer sınırı '+(1/b.p).toFixed(2); d.appendChild(rs);
   var g=el('input'); g.placeholder='İddaa oranı'; g.inputMode='decimal'; g.value=b.iddaa||'';
   g.onchange=function(){b.iddaa=g.value;sakla();ciz()}; d.appendChild(g);
   var s=el('button','Çıkar'); s.onclick=function(){delete sepet[i];sakla();ciz()}; d.appendChild(s);
   var v=sayiya(b.iddaa);
   if(v>1){yaz*=v; d.appendChild(el('div',v>=1/b.p?'✔ Oran değer sınırının üstünde.':'✘ Oran değer sınırının altında; oynama.'))} else tam=false;
   o*=b.oran; p*=b.p; tah=tah||b.tah; kutu.appendChild(d);
  });
  var t=el('p'); t.innerHTML='<b>'+k.length+' maç · toplam oran '+(tah?'≈':'')+o.toFixed(2)+' · kuponun tutma ihtimali %'+(100*p).toFixed(1)+' · toplam değer sınırı '+(1/p).toFixed(2)+'</b>';
  var kr=el('p'); kr.style.fontSize='22px'; kr.innerHTML='Kupon riski: <b>'+renk(p)+'</b>'; kutu.appendChild(kr);
  kutu.appendChild(t);
  if(k.length>=3&&k.length<=8){
   var legs=k.map(function(i){var b=sepet[i],v=sayiya(b.iddaa);return {p:b.p,o:v>1?v:b.oran}});
   var st=sistemTablosu(legs), d=el('details'); d.appendChild(el('summary','Sistem kuponu seçenekleri ('+k.length+' maç)'));
   d.appendChild(el('small','Sistem k/'+k.length+': maçlardan en az k tanesi tutarsa para geri gelir. Kaybetme ihtimali azalır ama '+
    'ortalama dönüş değişmez; bahis şirketinin payı her kuponda yine alınır.'+(legs.some(function(x,i){return !(sayiya(sepet[k[i]].iddaa)>1)})?' İddaa oranını yazmadığın maçlarda yabancı oran kullanıldı.':'')));
   var tb=el('table'); tb.innerHTML='<tr><th>Kupon</th><th>Kupon sayısı</th><th>Bir şey kazanma</th><th>Kâra geçme</th><th>100 TL’den ortalama</th></tr>';
   st.forEach(function(x){var r=el('tr');[x.k===legs.length?'Tam kupon':'Sistem '+x.k+'/'+legs.length,x.maliyet,'%'+(100*x.hic).toFixed(0),'%'+(100*x.kar).toFixed(0),(100*x.beklenen).toFixed(0)+' TL'].forEach(function(h){r.appendChild(el('td',String(h)))});tb.appendChild(r)});
   var sar=el('div');sar.className='kaydir';sar.appendChild(tb);d.appendChild(sar);kutu.appendChild(d);
  }
  if(tam) kutu.appendChild(el('p','İddaa toplam oranı '+yaz.toFixed(2)+': '+(yaz>=1/p?'sınırın üstünde.':'sınırın altında; bu kupon uzun vadede kaybettirir.')));
  if(tam){
   var don=100*p*yaz, d_=el('p','Bu kupona 100 TL yatırırsan, yüzdeler doğruysa uzun vadede ortalama '+don.toFixed(0)+' TL geri döner.');
   d_.style.fontSize='18px'; d_.style.color=don<100?'var(--kotu)':'var(--iyi)'; kutu.appendChild(d_);
   var kotu=k.slice().sort(function(a,b){return sepet[a].p*sayiya(sepet[a].iddaa)-sepet[b].p*sayiya(sepet[b].iddaa)})[0];
   var v_=sepet[kotu].p*sayiya(sepet[kotu].iddaa);
   if(k.length>1&&v_<1) kutu.appendChild(el('p','En zayıf seçim: '+sepet[kotu].mac.split(' (')[0]+', '+sepet[kotu].ad+'. Onu çıkarırsan 100 TL için ortalama dönüş '+(don/v_).toFixed(0)+' TL olur.'));
   if(tah) kutu.appendChild(el('small','Yüzdeler tahmindir; korner, kart ve oyuncu bahislerinde yanılma payı daha yüksektir.'));
  }
  var oneriTL=0, sinirB=sayiya(oku('sinir',''));
  if(sinirB>0){
   var an=new Date(), buAy_=an.getFullYear()+'-'+('0'+(an.getMonth()+1)).slice(-2);
   var ayH=kayit.filter(function(c){return c.gun.slice(0,7)===buAy_}).reduce(function(a,c){return a+c.tl},0);
   var kalanB=Math.max(0,sinirB-ayH), payB=p>=0.5?0.4:p>=0.15?0.25:p>=0.05?0.1:0.05;
   oneriTL=Math.min(kalanB,Math.max(5,Math.round(sinirB/30*payB/5)*5));
   var ob=el('p'); ob.className='butce';
   ob.innerHTML=kalanB>0?('Bütçene göre önerilen miktar: <b>'+oneriTL.toFixed(0)+' TL</b> (bu ay kalan '+kalanB.toFixed(0)+' TL). '+
    'Tutma ihtimali düşük kuponlara az, yüksek olanlara daha çok; bir günde aylık sınırının 30’da 1’inden fazlasını yatırma.')
    :'Bu ayki sınırına ulaştın; bu kuponu oynama.';
   kutu.appendChild(ob);
  }
  var to=el('input'); to.placeholder='İddaa toplam oranı'; to.inputMode='decimal'; if(tam) to.value=yaz.toFixed(2);
  var tl=el('input'); tl.placeholder='Yatırdığın TL'+(oneriTL?' (öneri '+oneriTL.toFixed(0)+')':''); tl.inputMode='decimal';
  var kb=el('button','Oynadım, takibe al'), uyari=el('p');
  kb.onclick=function(){
   var oran=sayiya(to.value), para=sayiya(tl.value);
   if(!(oran>1)||!(para>0)){uyari.textContent="İddaa toplam oranını ve yatırdığın parayı yaz.";return}
   var simdi=new Date(), iki=function(n){return (n<10?'0':'')+n};
   kayit.unshift({id:simdi.getTime(), gun:simdi.getFullYear()+'-'+iki(simdi.getMonth()+1)+'-'+iki(simdi.getDate()), oran:oran, tl:para,
    legs:k.map(function(i){var b=sepet[i];return {key:KIMLIK[i],mac:b.mac,ad:b.ad,p:b.p,kat:kategori(i,b.ad),sonuc:null}})});
   yaz_('oynanan',kayit); sepet={}; sakla(); ciz(); takip();
  };
  kutu.appendChild(to); kutu.appendChild(tl); kutu.appendChild(kb); kutu.appendChild(uyari);
 }
 function sistemTablosu(legs){
  var n=legs.length, sonuc=[];
  for(var k=2;k<=n;k++){
   var kombs=[];(function f(i,s){if(s.length===k){kombs.push(s.slice());return} for(var j=i;j<n;j++){s.push(j);f(j+1,s);s.pop()}})(0,[]);
   var maliyet=kombs.length,ort=0,kar=0,hic=0;
   for(var mask=0;mask<(1<<n);mask++){
    var pr=1;for(var i=0;i<n;i++) pr*=(mask>>i&1)?legs[i].p:1-legs[i].p;
    var don=0;kombs.forEach(function(c){if(c.every(function(i){return mask>>i&1})) don+=c.reduce(function(a,i){return a*legs[i].o},1)});
    ort+=pr*don; if(don>maliyet) kar+=pr; if(don>0) hic+=pr;
   }
   sonuc.push({k:k,maliyet:maliyet,beklenen:ort/maliyet,kar:kar,hic:hic});
  }
  return sonuc;
 }
 function gunNo(t){var a=t.split('/'); return Date.UTC(+a[2],a[1]-1,+a[0])/864e5}
 function sonuclandir(){
  var degisti=false;
  kayit.forEach(function(c){c.legs.forEach(function(l){
   if(l.sonuc!==null) return; var i=SONUC.A.indexOf(l.ad); if(i<0) return;
   var a=l.key.split('|');
   Object.keys(SONUC.M).some(function(m){var b=m.split('|');
    if(b[1]!==a[1]||b[2]!==a[2]||Math.abs(gunNo(b[0])-gunNo(a[0]))>1) return false;
    var v=SONUC.M[m].charAt(i); if(v!=='?'){l.sonuc=v==='1';degisti=true} return true;
   });
  })});
  if(degisti) yaz_('oynanan',kayit);
 }
 function durum(c){var v=c.legs.map(function(l){return l.sonuc}); return v.indexOf(false)>=0?false:v.every(function(x){return x===true})?true:null}
 function takip(){
  var ozet=document.getElementById('ozet'), yer=document.getElementById('oynanan'); ozet.innerHTML=''; yer.innerHTML='';
  var yat=0,don=0,bekleyen=0,ay=0,grup={}, buAy=new Date();
  buAy=buAy.getFullYear()+'-'+('0'+(buAy.getMonth()+1)).slice(-2);
  kayit.forEach(function(c){
   var d=durum(c); if(c.gun.slice(0,7)===buAy) ay+=c.tl;
   if(d===null) bekleyen+=c.tl; else {yat+=c.tl; if(d) don+=c.tl*c.oran}
   c.legs.forEach(function(l){if(l.sonuc===null)return; var g=grup[l.kat]=grup[l.kat]||[0,0,0]; g[0]++; g[1]+=l.sonuc?1:0; g[2]+=l.p});
   var k=el('details'); k.open=d===null;
   k.appendChild(el('summary',(d===null?'⏳':d?'✅':'❌')+' '+c.gun.split('-').reverse().join('.')+' · '+c.tl+' TL · oran '+c.oran.toFixed(2)+(d?' · dönen '+(c.tl*c.oran).toFixed(0)+' TL':'')));
   c.legs.forEach(function(l){
    var r=el('div'); r.className='secenek'; r.appendChild(el('span',(l.sonuc===null?'⏳':l.sonuc?'✅':'❌')+' '+l.mac+': '+l.ad+' '));
    [['Tuttu',true],['Yattı',false]].forEach(function(x){ if(l.sonuc===x[1])return; var b=el('button',x[0]); b.onclick=function(){l.sonuc=x[1];yaz_('oynanan',kayit);takip()}; r.appendChild(b); r.appendChild(document.createTextNode(' '))});
    k.appendChild(r);
   });
   var s=el('button','Kaydı sil'); s.onclick=function(){if(s.textContent!=='Emin misin? Tekrar bas'){s.textContent='Emin misin? Tekrar bas';return} kayit=kayit.filter(function(x){return x!==c});yaz_('oynanan',kayit);takip()}; k.appendChild(s);
   yer.appendChild(k);
  });
  if(!kayit.length){ozet.appendChild(el('p','Henüz takibe aldığın kupon yok.'))} else {
   var net=don-yat, p=el('p'); p.style.fontSize='20px';
   p.innerHTML='Sonuçlanan: <b>'+yat.toFixed(0)+' TL</b> yatırdın, <b>'+don.toFixed(0)+' TL</b> döndü. Net: <b style="color:'+(net<0?'var(--kotu)':'var(--iyi)')+'">'+(net>0?'+':'')+net.toFixed(0)+' TL</b>';
   ozet.appendChild(p); if(bekleyen) ozet.appendChild(el('p','Sonuç bekleyen: '+bekleyen.toFixed(0)+' TL'));
   Object.keys(grup).forEach(function(g){var v=grup[g]; ozet.appendChild(el('div',GRUP[g]+': '+v[0]+' seçimin '+v[1]+' tanesi tuttu (beklenen '+v[2].toFixed(1)+')'))});
  }
  var sinir=sayiya(oku('sinir',''));
  if(sinir>0){var u=el('p','Bu ay yatırdığın: '+ay.toFixed(0)+' / '+sinir.toFixed(0)+' TL'); if(ay>=sinir){u.style.color='var(--kotu)'; u.textContent+=' · Sınırına ulaştın, bu ay oynama. Yeşilay danışma hattı: 115'} ozet.appendChild(u)}
 }
 function listele(){
  liste.innerHTML=''; var k=mac.value; if(!k) return;
  var q=ara.value.toLocaleLowerCase('tr').trim();
  GRUP.slice(0,5).forEach(function(ad,g){
   var v=VERI[k].filter(function(s){return s[5]===g && (!q||s[0].toLocaleLowerCase('tr').indexOf(q)>=0)}).sort(function(a,b){return b[2]-a[2]});
   if(!v.length) return;
   var d=el('details'); if(q) d.open=true; d.appendChild(el('summary',ad+' ('+v.length+')'));
   v.forEach(function(s){
    var r=el('div'); r.className='secenek';
    r.appendChild(el('b',s[0])); r.appendChild(el('span',' · oran '+(s[4]?'≈':'')+s[1].toFixed(2)+' · tutma %'+(100*s[2]).toFixed(0)));
    r.appendChild(el('br')); r.appendChild(el('small',s[3])); r.appendChild(el('br'));
    if(s[6]) r.insertBefore(el('span',' · İddaa '+s[6].toFixed(2)),r.childNodes[2]);
    if(s[7]){var u=el('span',' · ⚠ gerekçesiz: sistem bunu seçmez'); u.style.color='var(--kotu)'; r.insertBefore(u,r.childNodes[2])}
    var b=el('button','Ekle'); b.onclick=function(){ekle(k,{ad:s[0],oran:s[1],p:s[2],tah:!!s[4],iddaa:s[6]?String(s[6]):''})};
    r.appendChild(b); d.appendChild(r);
   });
   liste.appendChild(d);
  });
 }
 var sinirKutu=document.getElementById('sinir'); sinirKutu.value=oku('sinir','');
 sinirKutu.onchange=function(){yaz_('sinir',sinirKutu.value);takip();ciz()};
 mac.onchange=listele; ara.oninput=listele; sonuclandir(); ciz(); listele(); takip();
})();
"""


SEKMELER = (("kupon", "Kuponlar"), ("gun", "Günün maçları"), ("canli", "Canlı"), ("hareket", "Oran hareketleri"), ("tahmin", "Tüm tahminler"),
            ("kuponum", "Kuponum ve takip"), ("oyuncu", "Oyuncu bahisleri"),
            ("hakem", "Hakemler"), ("puan", "Puan durumu"))

SEKME_BETIK = """
var SECLIG='';
function tabloAra(){
 var q=document.getElementById('tara').value.toLocaleLowerCase('tr').trim(), b=document.getElementById('bitenler');
 var goster=b&&b.checked;
 document.querySelectorAll('#ttablo tr[data-gun]').forEach(function(t){
  t.hidden=t.cells[1].textContent.toLocaleLowerCase('tr').indexOf(q)<0||(SECLIG&&t.dataset.lig!==SECLIG)
   ||(!goster&&t.classList.contains('bitti'))});
}
// saat ve maç durumu: başlayan maç "oynanıyor", 115 dakikayı geçen "bitti" (Tüm tahminler'de gizlenir)
function maclarinDurumu(){
 var simdi=Date.now(), s=document.getElementById('saat');
 if(s){var d=new Date();s.textContent=('0'+d.getHours()).slice(-2)+':'+('0'+d.getMinutes()).slice(-2)}
 document.querySelectorAll('[data-bas]').forEach(function(t){
  var bas=+t.dataset.bas; if(!bas)return; var fark=(simdi-bas)/60000;
  var canli=fark>=0&&fark<115, bitti=fark>=115;
  t.classList.toggle('canli',canli); t.classList.toggle('bitti',bitti);
  var d=t.querySelector('.durum'); if(d) d.textContent=canli?'oynanıyor':bitti?'bitti':'';
 });
 if(document.getElementById('ttablo')) tabloAra();
}
document.addEventListener('DOMContentLoaded',function(){maclarinDurumu();setInterval(maclarinDurumu,30000)});
function ligSec(b,lig){
 SECLIG=lig; b.parentNode.querySelectorAll('button').forEach(function(x){x.classList.toggle('secili',x===b)}); tabloAra();
}
function siralaT(th){
 var tablo=th.closest('table'), k=[].indexOf.call(th.parentNode.children,th);
 var v=[].slice.call(tablo.querySelectorAll('tr[data-t]')), yon=th.dataset.yon=th.dataset.yon==='1'?'-1':'1';
 var d=function(t){var c=t.cells[k];return c.dataset.v!==undefined?parseFloat(c.dataset.v):c.textContent};
 v.sort(function(a,b){var x=d(a),y=d(b);return (typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y),'tr'))*(+yon)});
 v.forEach(function(t){t.parentNode.appendChild(t)});
}
var siraYon={};
function sirala(k){
 var tablo=document.getElementById('ttablo'), govde=tablo.tBodies[0];
 var v=[].slice.call(tablo.querySelectorAll('tr[data-gun]'));
 var yon=siraYon[k]=siraYon[k]?-siraYon[k]:(k<2?1:-1);
 var deger=function(t){var c=t.cells[k]; return c.dataset.v!==undefined?c.dataset.v:c.textContent};
 v.sort(function(a,b){return yon*String(deger(a)).localeCompare(String(deger(b)),'tr',{numeric:true})});
 v.forEach(function(t){govde.appendChild(t)});
}
function sekme(ad){
 document.querySelectorAll('.sekme').forEach(function(x){
  var acik=x.id==='s-'+ad; if(acik&&x.hidden){x.classList.remove('giris');void x.offsetWidth;x.classList.add('giris')}
  x.hidden=!acik});
 document.querySelectorAll('nav button,.diger-ic button').forEach(function(x){x.classList.toggle('secili',x.dataset.s===ad);
  if(x.dataset.s===ad&&x.closest('.nav-ic')&&x.scrollIntoView)x.scrollIntoView({block:'nearest',inline:'center',behavior:'smooth'})});
 var dg=document.querySelector(".alt-menu [data-s='diger']");
 if(dg) dg.classList.toggle('secili',['kupon','gun','kuponum'].indexOf(ad)<0);
 digerAc(0);
 window.scrollTo(0,0);
}
function digerAc(ac){var d=document.getElementById('diger'); if(!d)return; d.hidden=ac===0?true:!d.hidden}
// gece modu ve yazı boyutu: tarayıcıda saklanır
function temaDegis(){var h=document.documentElement, y=h.dataset.tema==='koyu'?'':'koyu'; if(y)h.dataset.tema=y; else delete h.dataset.tema;
 try{localStorage.setItem('tema',y)}catch(e){} var mt=document.querySelector("meta[name='theme-color']"); if(mt)mt.content=y?'#17130F':'#EFE6D4';
 var cs=document.querySelector("meta[name='color-scheme']"); if(cs)cs.content=y?'dark':'only light'}
function yaziBoyu(){var h=document.documentElement, y=String(((+(h.dataset.yazi||0))+1)%3); if(y!=='0')h.dataset.yazi=y; else delete h.dataset.yazi;
 try{localStorage.setItem('yazi',y==='0'?'':y)}catch(e){}}
// kuponu kopyala ya da telefonda paylaş (WhatsApp vb.)
function kuponPaylas(b){
 var s=b.closest('section'), bas=s.querySelector('h2').textContent.split(':')[0].split(' (')[0], top=s.querySelector('.toplam'), sat=[];
 s.querySelectorAll('tr.bacak').forEach(function(t){
  var tar=(t.cells[0].childNodes[0].textContent||'').trim(), g=tar.split(' ');
  var o=+(t.dataset.iddaa||t.dataset.oran);
  sat.push((g[0]||'').slice(0,5)+' '+(g[1]||'')+'  '+t.cells[1].textContent.trim()+': '+t.querySelector('.ad b').textContent+' ('+o.toFixed(2)+')')});
 var metin=bas+' · toplam oran '+(top?top.textContent.trim():'')+'\\n'+sat.join('\\n');
 if(navigator.share){navigator.share({text:metin}).catch(function(){});return}
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(metin).then(function(){tamam(b)},function(){eskiKopya(metin,b)})} else eskiKopya(metin,b);
}
function eskiKopya(m,b){var x=document.createElement('textarea');x.value=m;document.body.appendChild(x);x.select();try{document.execCommand('copy');tamam(b)}catch(e){}document.body.removeChild(x)}
function tamam(b){var y=b.textContent;b.textContent='Kopyalandı ✔';setTimeout(function(){b.textContent=y},1800)}
// maç sayfası: maç adına basınca açılır
function macAc(k){var i=(typeof MACSAYFA!=='undefined')?MACSAYFA[k]:undefined, t=document.getElementById('ms-'+i); if(!t)return;
 var c=document.getElementById('mac-icerik'); c.innerHTML=''; c.appendChild(t.content.cloneNode(true));
 var p=document.getElementById('mac-panel'); p.hidden=false; document.body.classList.add('panel-acik'); p.querySelector('.kapat').focus()}
function macKapat(){var p=document.getElementById('mac-panel'); if(p)p.hidden=true; document.body.classList.remove('panel-acik')}
document.addEventListener('click',function(ev){var x=ev.target.closest&&ev.target.closest('.mac-ac'); if(x){ev.preventDefault();macAc(x.dataset.mac)}});
document.addEventListener('keydown',function(ev){if(ev.key==='Escape'){macKapat();digerAc(0)}
 if((ev.key==='Enter'||ev.key===' ')&&ev.target.classList&&ev.target.classList.contains('mac-ac')){ev.preventDefault();macAc(ev.target.dataset.mac)}});
"""


def surpriz_kupon(havuz, detay):
    """100+ oranlı kupon, ince elenip sık dokunarak: her bahis ya tek başına tutmaya daha yakın (%50+) ve oran, model,
    sezon geçmişi aynı yönde; ya da yüksek oranlı olup takımların verisiyle gerekçeli (yuksek_oran_kaniti). Uyarı alan
    ya da oranı tahmini bahis girmez; her maçtan tek bahis; 5-8 maç; toplam oran 100-200. Aynı toplam oranda tutma
    ihtimali en yüksek kombinasyon, beklenen kaybı en az olandır; o seçilir."""
    if detay is None:
        return None
    secilebilir = []
    for m, sec in havuz:
        v = [s for s in sec if not s[7] and (mac_no(m), s[0]) not in UYARILI
             and ((s[2] >= 0.5 and onayli(s)) or (s[0] == KIRMIZI and mac_no(m) in KIRMIZI_SECILEN)
                  or (s[2] < 0.5 and yuksek_oran_kaniti(detay, m, s)[0]))]
        if v:
            secilebilir.append((m, v))
    return kupon_kur(secilebilir, 100, 200, 1.4, 6.0, 5, 8, onay=False)


def saglam_kupon(havuz, adet=5):
    """Oran hedefi olmadan: her maçtan kontrolleri geçen en güçlü seçim, en güçlü maçlar."""
    adaylar_ = []
    for m, secenekler in havuz:
        uygun = [s for s in secenekler if onayli(s) and 1.45 <= s[1] <= 2.6]
        if uygun:
            adaylar_.append((m, sorted(uygun, key=lambda s: -s[2])))
    sec, sayac = [], {}
    for m, uygun in sorted(adaylar_, key=lambda x: -x[1][0][2]):
        s = next((s for s in uygun if sayac.get(s[5], 0) < 2 and not (s[7] and sayac.get("tah", 0) >= 1)), None)
        if s:
            sec.append((m, s))
            sayac[s[5]] = sayac.get(s[5], 0) + 1
            sayac["tah"] = sayac.get("tah", 0) + bool(s[7])
        if len(sec) == adet:
            break
    oran = math.prod(s[1] for _, s in sec)
    if oran < 5:
        return None
    return sum(math.log(s[2]) for _, s in sec), oran, sec


# ---- Eşik payı (kullanıcı isteği, 20.12): "beklenen 3.9 kartta 4.5 Alt" gibi çizginin dibindeki bahis olmaz ----
_GOL_SAYIM = ((r"(\d+\.5) (Alt|Üst)", "gol", lambda h, a, x, y: h + a),
              (r"İlk yarı (\d+\.5) (Alt|Üst)", "ilk yarı golü", lambda h, a, x, y: x + y),
              (r"Ev sahibi (\d+\.5) (Alt|Üst)", "ev sahibi golü", lambda h, a, x, y: h),
              (r"Deplasman (\d+\.5) (Alt|Üst)", "deplasman golü", lambda h, a, x, y: a),
              (r"İlk yarı Ev sahibi (\d+\.5) (Alt|Üst)", "ev sahibinin ilk yarı golü", lambda h, a, x, y: x),
              (r"İlk yarı Deplasman (\d+\.5) (Alt|Üst)", "deplasmanın ilk yarı golü", lambda h, a, x, y: y))
# İddaa'nın toplam kart pazarı kırmızıyı 2 sayar ve ikinci sarıyı da içerir: sarı kart beklentisine 0.3 eklenir
_STAT_SAYIM = ((r"Korner (\d+\.5) (Alt|Üst)", "HC", "AC", "korner", 0.0),
               (r"Sarı kart (\d+\.5) (Alt|Üst)", "HY", "AY", "sarı kart", 0.0),
               (r"Toplam kart (\d+\.5) (Alt|Üst)", "HY", "AY", "kart", 0.3),
               (r"İlk yarı korner (\d+\.5) (Alt|Üst)", "HC1", "AC1", "ilk yarı korneri", 0.0),
               (r"İsabetli şut (\d+\.5) (Alt|Üst)", "HST", "AST", "isabetli şut", 0.0),
               (r"Ev sahibi korner (\d+\.5) (Alt|Üst)", "HC", None, "korner", 0.0),
               (r"Deplasman korner (\d+\.5) (Alt|Üst)", "AC", None, "korner", 0.0),
               (r"Ev sahibi sarı kart (\d+\.5) (Alt|Üst)", "HY", None, "sarı kart", 0.0),
               (r"Deplasman sarı kart (\d+\.5) (Alt|Üst)", "AY", None, "sarı kart", 0.0),
               (r"Ev sahibi isabetli şut (\d+\.5) (Alt|Üst)", "HST", None, "isabetli şut", 0.0),
               (r"Deplasman isabetli şut (\d+\.5) (Alt|Üst)", "AST", None, "isabetli şut", 0.0))
ESIK_GENEL = 0.3   # bütün kuponlar: çizgi beklenenden en az 0.3 sapma uzak (3.9 kartta 4.5 Alt: 0.26, girmez)
ESIK_RAHAT = 0.5   # rahat kupon: en az yarım sapma (3.9 kartta 5.5 Alt: 0.7, girer)
P_GENEL = 0.50     # sayılmayan bahislerde (maç sonucu, karşılıklı gol...) en az yarı yarıya (5+ kuponlar kurulabilsin)


def esik_payi(detay, m, ad):
    """Sayılan bahislerde (gol, korner, kart, şut) çizginin bu maçta beklenen sayıdan uzaklığı:
    (sapma biriminde pay, beklenen, sapma, çizgi, birim) ya da None. Pay artıysa bahis beklenenin doğru tarafında;
    0.5 = çizgi beklenenden yarım sapma uzakta. Gol için maçın skor dağılımı, korner/kart/şut için istatistik modeli."""
    x = None
    for desen, a, b, birim, ek in _STAT_SAYIM:
        x = re.fullmatch(desen, ad)
        if x:
            v = STAT_MU.get((m["HomeTeam"], m["AwayTeam"], a, b))
            if not v or v[0] <= 0:
                return None
            mu, sd = v[0] + ek, math.sqrt(max(v[1], 1.0) * (v[0] + ek))
            break
    else:
        for desen, birim, f in _GOL_SAYIM:
            x = re.fullmatch(desen, ad)
            if x:
                d = mac_dagilimi(detay, m) if detay is not None else None
                if not d:
                    return None
                top = sum(d[1].values()) or 1.0
                mu = sum(w * f(*k) for k, w in d[1].items()) / top
                sd = math.sqrt(max(sum(w * f(*k) ** 2 for k, w in d[1].items()) / top - mu * mu, 1e-6))
                break
        else:
            return None
    c, ust = float(x.group(1)), x.group(2) == "Üst"
    return (((mu - c) if ust else (c - mu)) / sd, mu, sd, c, birim)


def esikten_uzak(detay, m, s, en_az=ESIK_GENEL, p_min=P_GENEL):
    """Sayılan bahiste çizgi beklenenden en az `en_az` sapma uzak olmalı; öbür bahislerde tek başına en az `p_min`
    tutmalı. Kullanıcının itirazı (20.12): "iki takımın ortalaması 3.9 kart, 4.5 Alt diyor: yumurta ağza dayanmış"."""
    e_ = esik_payi(detay, m, s[0]) if detay is not None else None
    if e_:
        return e_[0] >= en_az and s[2] >= min(p_min, 0.50)
    return s[2] >= p_min


def esik_rozeti(detay, m, s):
    """Bahsin altında: beklenen sayı ve çizgiye uzaklığı (okuyan "çizginin dibinde mi" diye bakabilsin)."""
    e_ = esik_payi(detay, m, s[0]) if detay is not None else None
    if not e_:
        return ""
    z, mu, sd, c, birim = e_
    durum = "rahat" if z >= ESIK_RAHAT else "yeterli" if z >= ESIK_GENEL else "çizgiye yakın"
    sinif = "iyi" if z >= ESIK_RAHAT else "orta" if z >= ESIK_GENEL else "kotu"
    return (f"<div class='cipler-s'><span class='cip'>beklenen {mu:.1f} {html.escape(birim)}</span>"
            f"<span class='cip'>çizgi {c:g}</span><span class='cip {sinif}'>{abs(c - mu):.1f} uzak · {durum}</span></div>")


def guven_sinyalleri(detay, m, s):
    """Bahsi destekleyen bağımsız sinyaller [(ad, destekliyor mu)]: model ve sezon geçmişi oranlarla aynı yönde mi,
    yorumcuların çoğu aynı yönde mi, sayılan bahiste çizgiden yeterli pay var mı, kadro bu bahsi zayıflatıyor mu.
    Bilgisi olmayan sinyal sayılmaz (kullanıcı isteği, 20.12: "seçimlerin geleceğine olan eminliği" görünür olsun)."""
    v = []
    if not s[7] and len(s) > 9 and s[9]:
        v.append(("model", s[8] >= s[9] - 0.03))
        v.append(("sezon", s[6] >= s[9] - 0.05))
    else:
        ip = IDDAA_P.get((mac_no(m), s[0]))
        if ip is not None:
            v.append(("İddaa oranı", ip >= s[2] - 0.05))
    if detay is not None:
        yd, yk = yorumcu_uyumu(detay, m, s)
        if yd or yk:
            v.append((f"yorumcular {len(yd)}'e {len(yk)}", len(yd) > len(yk)))
        e_ = esik_payi(detay, m, s[0])
        if e_:
            v.append(("çizgi payı", e_[0] >= ESIK_RAHAT))
        try:
            k_ = kilit_karari(detay, m, s)
        except Exception:
            k_ = None
        if k_ and "skora bağlı değil" not in k_[1]:
            v.append(("kadro", k_[0] == "iyi"))
    return v


def guven_rozeti(detay, m, s):
    v = guven_sinyalleri(detay, m, s)
    # kullanıcının asıl amacı (20.12): "1.60 oranlı bahsin gelme ihtimalini oranın gösterdiğinden yüksek görmek"
    o_ = IDDAA.get((mac_no(m), s[0]), (None,))[0]
    deger_ = (f"<span class='cip iyi'><b>Oranından sık gelir:</b> %{100 * s[2]:.0f}, oran %{100 / o_:.0f} diyor</span>"
              if o_ and s[2] * o_ >= 1.02 else "")
    if len(v) < 2:
        return f"<div class='cipler-s'>{deger_}</div>" if deger_ else ""
    n = sum(ok for _, ok in v)
    sinif = "iyi" if n == len(v) else "orta" if n >= len(v) - 1 else "kotu"
    return (f"<div class='cipler-s'>{deger_}<span class='cip {sinif}'><b>Güven {n}/{len(v)}</b></span>"
            + "".join(f"<span class='cip {'iyi' if ok else 'kotu'}'>{html.escape(a)} {'✔' if ok else '✘'}</span>"
                      for a, ok in v) + "</div>")


IDDAA_ILK11 = {}  # maç no -> {"ilk11": [[ev], [dep]], "eksik": [(takım, oyuncu, neden)]}: İddaa'nın resmi kadro servisi


def iddaa_kadrolar(havuz, simdi):
    """Kullanıcı isteği (21.12): "başka maçlarda da daha isabetli". İddaa'nın kadro servisi bütün liglerde (2. ligler,
    küçük ligler dahil) maçtan yaklaşık 1 saat önce ilk 11'i ve sakat/cezalı/eksik oyuncuları verir; ESPN'in
    kapsamadığı liglerde de "son hali" ve eksikler buradan gelir. Maça 110 dakikadan az kalanlar sorulur."""
    sayac = Counter()
    for m, _ in havuz:
        kalan = baslama_ms(m) / 1000 - simdi.timestamp()
        ol = IDDAA_OLAY.get(mac_no(m))
        if not ol or not -600 < kalan < 110 * 60:
            continue
        sayac["sorulan"] += 1
        try:
            istek = urllib.request.Request(f"https://statisticsv2.iddaa.com/statistics/soccer/lineup/{ol[0]}",
                                           headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
            with urllib.request.urlopen(istek, timeout=15) as r_:
                d = json.loads(r_.read()).get("data") or {}
        except Exception:
            continue
        ilk, eksik = [], []
        for yan, takim in (("h", m["HomeTeam"]), ("a", m["AwayTeam"])):
            ps = (d.get(yan) or {}).get("p") or []
            ilk.append([x.get("n") for x in ps if x.get("r") is False and not (x.get("i") or x.get("m") or x.get("s"))])
            eksik += [(takim, x.get("n"), "sakat" if x.get("i") else "cezalı" if x.get("s") else "kadroda yok")
                      for x in ps if x.get("i") or x.get("s") or x.get("m")]
        if all(len(v) >= 11 for v in ilk):
            IDDAA_ILK11[mac_no(m)] = {"ilk11": ilk, "eksik": eksik}
            sayac["ilk 11 açıklandı"] += 1
    if sayac:
        print(f"İddaa kadro servisi: {dict(sayac)}")


def ilk11_durumu(m):
    """True: iki takımın ilk 11'i açıklandı; False: henüz değil; None: bu maç için kadro bilgisi alınamıyor."""
    if mac_no(m) in IDDAA_ILK11:
        return True
    k1, k2 = KILIT.get((m["Div"], m["HomeTeam"])), KILIT.get((m["Div"], m["AwayTeam"]))
    if k1 and k2:
        return bool(k1.get("ilk11") and k2.get("ilk11"))
    return False if IDDAA_OLAY.get(mac_no(m)) else None


def son_hali(sec):
    """Kuponun ilk 11'lere göre durumu: hepsi açıklandıysa "son hali", değilse ne zaman bakılacağı."""
    bekleyen, bilinmez = [], 0
    for m, _ in sec:
        d_ = ilk11_durumu(m)
        if d_ is None:
            bilinmez += 1
        elif not d_:
            bekleyen.append(m)
    if not bekleyen and not bilinmez:
        return ("<p class='fis-not son-hali'><b>Son hali:</b> bütün maçların ilk 11'i açıklandı; bahisler bu "
                "kadrolara göre yeniden kontrol edildi. Bu haliyle oynayabilirsin.</p>")
    if bekleyen:
        ilk = min(bekleyen, key=lambda m: (tarih(m["Date"]), m["Time"]))
        return (f"<p class='fis-not'><small><b>Henüz son hali değil:</b> {len(bekleyen)} maçın ilk 11'i açıklanmadı "
                f"(ilki {html.escape(ilk['Time'])}). İlk 11'ler maçtan yaklaşık 1 saat önce gelir; sayfa yenilenince "
                "burada “Son hali” yazar. Acele etmiyorsan o zaman oyna.</small></p>")
    return ("<p class='fis-not'><small>Bu ligde ilk 11 verisi yok; oynamadan önce iki takımın ilk 11'ine bak."
            "</small></p>")


def rahat_kupon(havuz, detay, alt=1.5, ust=2.3):
    """Kullanıcı isteği (20.12): "düşük oran olsun ama gönül rahatlığıyla oynayayım". Tutturma oranı yüksek
    oyuncuların yaptığı: az maç, kısa oran, belirsiz maçtan uzak durmak, kalabalığın görüşüne bakmak.
    Her bahis: en az %70 tutar; İddaa'nın gerçek oranıyla (tahmini oran yok); oran, model ve sezon aynı yönde;
    İddaa'nın kendi oranı da en az %62 diyor; sayılan bahiste çizgi beklenenden en az yarım sapma uzak;
    yorumcuların çoğu ters değil; derbi ve rotasyon riski olan maç yok; mantık kontrolünden uyarı almamış.
    1-3 maç, toplam oran 1.5-2.3; bu aralıkta tutma ihtimali en yüksek birleşim (eşitse yorumcu desteği çok olan)."""
    aday, elenen = [], Counter()
    for m, sec in havuz:
        b_ = ((detay.baglam.get(mac_no(m), ([], {}))[1] or {}) if detay is not None else {})
        if b_.get("derbi") or b_.get("rotasyon"):
            elenen["derbi/rotasyon maçı"] += 1
            continue
        v = []
        for s in sec:
            if s[2] < 0.70 or not 1.08 <= s[1] <= 1.85:
                elenen["%70 altı ya da oran dışı"] += 1
                continue
            if (mac_no(m), s[0]) in UYARILI:
                elenen["mantık uyarısı"] += 1
                continue
            if s[7] and (mac_no(m), s[0]) not in IDDAA:
                elenen["tahmini oran"] += 1
                continue
            if not s[7] and not onayli(s):
                elenen["model/sezon onaylamıyor"] += 1
                continue
            ip = IDDAA_P.get((mac_no(m), s[0]))
            if ip is not None and ip < 0.62:
                elenen["İddaa %62 altı diyor"] += 1
                continue
            if detay is not None and not esikten_uzak(detay, m, s, ESIK_RAHAT, 0.70):
                elenen["çizgiye yakın"] += 1
                continue
            yd, yk = yorumcu_uyumu(detay, m, s) if detay is not None else ([], [])
            if yk and len(yk) >= len(yd):
                elenen["yorumcular ters"] += 1
                continue
            v.append((m, s, len({x[2] for x in yd})))
        for grup in (True, False):  # maç başına en iyi Alt yönlü ve en iyi öbür bahis (kuponda Alt sınırı için)
            g_ = [x for x in v if alt_benzeri(x[1][0]) == grup]
            if g_:
                aday.append(max(g_, key=lambda x: (min(x[2], 2), round(x[1][2] * x[1][1], 2), x[1][2])))
    aday = sorted(aday, key=lambda x: (-min(x[2], 2), -x[1][2]))[:18]
    en = None
    for n in (1, 2, 3):
        for c in itertools.combinations(aday, n):
            if len({mac_no(m) for m, _, _ in c}) < n:
                continue
            oran = math.prod(s[1] for _, s, _ in c)
            if not alt <= oran <= ust or any(iddaa_mbs(m, s) > n for m, s, _ in c):
                continue
            p = math.prod(s[2] for _, s, _ in c)
            if p < RAHAT_EN_AZ:
                elenen["birleşim %55'in altında tutuyor"] += 1
                continue
            k_ = (round(p, 2), sum(d for *_, d in c), p * oran)
            if en is None or k_ > en[0]:
                en = (k_, c)
    if detay is not None and not ARG_KLASOR_TEST():
        print(f"Rahat kupon ({len(havuz)} maç): uygun bahsi olan {len(aday)} maç; elenen bahisler: {dict(elenen)}; "
              + (f"seçilen {len(en[1])} maç, oran {math.prod(s[1] for _, s, _ in en[1]):.2f}, tutma "
                 f"%{100 * math.prod(s[2] for _, s, _ in en[1]):.0f}" if en else
                 "kurulamadı (1.5-2.3 aralığında en az %55 tutan birleşim yok)"))
    if not en:
        return None
    sec = [(m, s) for m, s, _ in en[1]]
    return (sum(math.log(s[2]) for _, s in sec), math.prod(s[1] for _, s in sec), sec)


DENGELI_BASLIK = "Dengeli kupon: 2.5-3.5 oran, en sık tutan 2-3 bahis (hedef: 3 denemede 1)"
DENGELI2_BASLIK = "Dengeli kupon 2: başka maçlarla 2.5-3.5 oran (hedef: 3 denemede 1)"
YORUMCU_BASLIK = "Yorumcu kuponu: yorumcuların desteklediği 2-3 bahis, 2-4.5 oran"
RAHAT_EN_AZ = 0.55  # sabah kontrolü (21.12): rahat kupon %44 tutma ile kurulmuştu; rahat kupon, tutma ihtimali
#                     yatma ihtimalinden belirgin yüksek olmalı (gönül rahatlığıyla oynanacak kupon); yoksa kurulmaz


def ARG_KLASOR_TEST():
    return bool(ARG_KLASOR and ARG_KLASOR[0])


def az_kayip(havuz):
    """Bahis şirketi payı en düşük, gerçek oranlı seçimlerden tek maç ve 2'li kuponlar."""
    en = []
    for m, secenekler in havuz:
        v = [s for s in secenekler if not s[7] and onayli(s) and 1.25 <= s[1] <= 2.2]
        if v:
            en.append((m, max(v, key=lambda s: s[2] * s[1])))
    en.sort(key=lambda x: (-round(x[1][2] * x[1][1], 3), -x[1][2]))

    def kupon(sec):
        return (sum(math.log(s[2]) for _, s in sec), math.prod(s[1] for _, s in sec), sec)

    tek = [x for x in en if iddaa_mbs(*x) <= 1][:1]  # İddaa'da tek oynanabilmeli (MBS 1)
    liste = [("Az kayıplı: tek maç", kupon(tek) if tek else None)]
    ikili = [x for x in en if x not in tek and iddaa_mbs(*x) <= 2][:2]
    if len(ikili) == 2:
        liste.append(("Az kayıplı: 2'li kupon", kupon(ikili)))
    return liste


_DAGILIM, _CELISKI = {}, {}


def mac_dagilimi(detay, m):
    """Maçın skor dağılımı {(maç sonu ev, dep, ilk yarı ev, dep): olasılık}: rakip gücüne göre beklenen gollerden,
    yoksa maç sonucu ve alt/üst oranlarından."""
    k_ = (mac_no(m), m.get("Date"))
    if k_ not in _DAGILIM:
        # önce oranlardan (gösterilen ihtimaller de büyük ölçüde onlardan); Avrupa kupalarında rakip gücü modeli
        # yalnızca 5-6 maça dayandığı için yanıltabilir (ör. Atalanta - Mjällby)
        l, kaynak = piyasa_beklentisi(m) if m.get("oran") else None, "oranlara göre"
        if not l:
            l = detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
            l, kaynak = (l[1] if l else None), "rakip güçlerine göre"
        _DAGILIM[k_] = (l, skor_dagilimi(l[0], l[1], yari_payi(detay, m, ilk_yari_payi(detay))),
                        kaynak) if l else None
    return _DAGILIM[k_]


def celisir(detay, m, a, b):
    """İki bahis aynı maç için birbirine ters mi? Birlikte tutma ihtimalleri, birbirinden bağımsız olsalardı
    beklenenin yarısından azsa ters sayılır (ör. “İlk yarı sonucu X” ile “İlk yarı 0.5 Üst”: ilk yarı beraberliklerinin
    çoğu 0-0 biter)."""
    if a == b:
        return False
    k_ = (mac_no(m), m.get("Date"), a, b)
    if k_ not in _CELISKI:
        d, ka, kb = mac_dagilimi(detay, m), bahis_kosulu(a), bahis_kosulu(b)
        sonuc = False
        if d and ka and kb:
            pa = pb = pab = 0.0
            try:
                for (h, a_, x, y), w in d[1].items():
                    ta, tb = bool(ka(h, a_, x, y)), bool(kb(h, a_, x, y))
                    pa, pb, pab = pa + w * ta, pb + w * tb, pab + w * (ta and tb)
                sonuc = pa > 0 and pb > 0 and pab < 0.5 * pa * pb
            except Exception:
                sonuc = False
        _CELISKI[k_] = _CELISKI[(mac_no(m), m.get("Date"), b, a)] = sonuc
    return _CELISKI[k_]


SECILEN = {}  # (maç, tarih) -> bu maç için kuponlarda seçilen bahisler: diğer bölümler de bunlara ters düşmemeli


def ters_dusmez(detay, m, ad):
    return not any(celisir(detay, m, ad, b) for b in SECILEN.get((mac_no(m), m.get("Date")), ()))


def senaryo_yazisi(detay, m):
    """Maçın tek cümlelik senaryosu: kim daha güçlü, kaç gol beklenir, en olası skorlar. Kuponlardaki bütün bahisler
    bu senaryoya uymak zorunda (aynı maç için birbirine ters bahis seçilmez)."""
    d = mac_dagilimi(detay, m)
    if not d:
        return ""
    (l1, l2), dag, kaynak = d
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    guclu = (f"{ev} açık ara daha güçlü" if l1 - l2 >= 0.9 else f"{ev} daha güçlü" if l1 - l2 >= 0.35
             else f"{dep} açık ara daha güçlü" if l2 - l1 >= 0.9 else f"{dep} daha güçlü" if l2 - l1 >= 0.35
             else "iki takım denk")
    tempo = "az gollü" if l1 + l2 < 2.2 else "bol gollü" if l1 + l2 > 3.0 else "orta tempolu"
    skor = Counter()
    for (h, a, _, _), w in dag.items():
        skor[(h, a)] += w
    en = ", ".join(f"{h}-{a}" for (h, a), _ in skor.most_common(3))
    mot = (detay.baglam.get(mac_no(m), ([], {}))[1] or {}).get("motivasyon") or {}
    ek = (" " + "; ".join(x[1] for x in mot.values()) + ".") if mot else ""
    if m["Div"] in AVRUPA and ev in ELO and dep in ELO:
        ek += f" Güç puanı (Elo): {ev} {ELO[ev]:.0f}, {dep} {ELO[dep]:.0f}."
        oran_yon = 0 if l1 - l2 >= 0.35 else 1 if l2 - l1 >= 0.35 else None
        elo_yon = 0 if ELO[ev] - ELO[dep] >= 100 else 1 if ELO[dep] - ELO[ev] >= 100 else None
        if elo_yon is not None and elo_yon != oran_yon:  # okuyan “Elo'su yüksek olan neden favori değil?” demesin
            if oran_yon is None:
                ek += (f" {dep} kağıt üstünde daha güçlü ama deplasmanda oynuyor; oranlar ev sahibi avantajını da "
                       "katınca maçı dengeli görüyor." if elo_yon == 1 else
                       f" {ev} kağıt üstünde daha güçlü ama oranlar maçı dengeli görüyor: piyasa güncel formu ve "
                       "eksikleri de hesaba katar.")
            else:
                ek += (f" Elo'da {(ev, dep)[elo_yon]} önde ama oranlar {(ev, dep)[oran_yon]} takımını öne çıkarıyor"
                       + (": ev sahibi avantajı ve güncel durum belirleyici." if oran_yon == 0
                          else ": piyasa güncel formu ve eksikleri de hesaba katar."))
    if m["Div"] not in AVRUPA and not any(sayi(r.get("HS")) is not None for r in detay.tum.get(m["Div"], [])[:30]):
        ek += (" Bu ligde şut ve korner verisi yok; yorum skorlara ve oranlara dayanıyor (sınamada isabeti öbür "
               "liglerle aynı çıktı).")
    return (f"Senaryo: {guclu}; {tempo} bir maç bekleniyor ({kaynak} beklenen skor {l1:.1f}-{l2:.1f}, en olası "
            f"skorlar {en})." + ek)


def en_iyi_yapi(havuz, alt=5, ust=10, kart_sinir=1):
    """5-10 oranlı en sık tutan kupon: İddaa her bahiste pay keser ve pay maç sayısıyla katlanır; aynı toplam oranda
    tutma ihtimali = beklenen dönüş / oran. Bu yüzden maç sayısı (2-5) sabit değil, günün seçeneklerine göre en sık
    tutanı seçilir (19.12.2026 ölçümü: 3 maç %30-34, 4 maç %22-25, 5 maç %19-21). Kârlı kart bacağı kuponu güçlendirir:
    bu kuponda 3 kart bahsi olabilir (seçilen kart bahisleri gerçekte zarar ettirirse emniyet kart bahislerini kapatır)."""
    en = None
    for n in (2, 3, 4, 5):
        k = kupon_kur(havuz, alt, ust, 1.15, 6.0, n, n, kart_sinir=kart_sinir)
        if k and len(k[2]) == n and (not en or k[0] > en[0] + 1e-9):
            en = k
    return en


SISTEM_SONUC = {}  # id(havuz) -> sistem kuponu (kupon_listesi kurar, kuponlar gösterir)


def kupon_listesi(havuz, detay=None):
    """Kuponlar sırayla kurulur (önce ana kupon). Kullanıcı kararı: bir maç yalnız bir kuponda yer alır; aynı bahis iki
    kuponda olursa o bahis yatınca iki kupon birden yatar (kuponlar birbirinden bağımsız olmalı)."""
    secilen, kullanilan = {}, set()

    def bos(h):
        return [(m, sec) for m, sec in h if mac_no(m) not in kullanilan]

    def uyumlu(h):
        if detay is None or not secilen:
            return h
        v = []
        for m, sec in h:
            once = secilen.get(mac_no(m), ())
            kalan = [s for s in sec if not any(celisir(detay, m, s[0], b) for b in once)]
            if kalan:
                v.append((m, kalan))
        return v

    def kaydet(k):
        for m, s in (k[2] if k else []):
            kullanilan.add(mac_no(m))
            secilen.setdefault(mac_no(m), []).append(s[0])
            if detay is not None:
                SECILEN.setdefault((mac_no(m), m.get("Date")), []).append(s[0])
        return k

    # kullanıcı isteği (20.12): çizginin dibindeki (beklenen 3.9 kartta 4.5 Alt) ve yazı-tura (%55 altı) bahis
    # hiçbir kupona girmez; yalnız 100+ sürpriz kupon bilerek uzun oran oynar
    if detay is not None:
        try:
            havuz, n_sd = piyasa_skor_duzelt(havuz, detay)
            if n_sd and not ARG_KLASOR_TEST():
                print(f"Skor kör noktası piyasa ihtimaline uygulandı: {n_sd} bahis")
        except Exception as h:
            print(f"Piyasa skor düzeltmesi yapılamadı: {type(h).__name__}: {h}")
    tablo_ = piyasa_kalibrasyonu()
    if tablo_:  # piyasa ihtimalinin gerçek isabetine göre dilim düzeltmesi (21.12); modelli türlere dokunulmaz
        def _k(s):
            if s[7] or s[3] in ("korner", "oyuncu", "kart", "takım"):
                return s
            p2 = kalibre_p(s[2], tablo_)
            return s[:2] + (p2,) + s[3:6] + (min(0.99, max(0.01, s[6] + p2 - s[2])),) + s[7:]
        havuz = [(m, [_k(s) for s in sec]) for m, sec in havuz]
        if IDDAA_AD_DUZ:  # bahis adına göre (sınamada işe yaradıysa dolu): İddaa'nın sistemli az/çok fiyatladığı bahis
            def _a(s):
                c_ = IDDAA_AD_DUZ.get(s[0])
                if not c_ or s[7] or s[3] in ("korner", "oyuncu", "kart", "takım"):
                    return s
                p2 = min(0.97, s[2] * c_)
                return s[:2] + (p2,) + s[3:6] + (min(0.99, max(0.01, s[6] + p2 - s[2])),) + s[7:]
            havuz = [(m, [_a(s) for s in sec]) for m, sec in havuz]
        if detay is not None and not ARG_KLASOR_TEST():
            print("Piyasa dilim düzeltmesi: " + ", ".join(f"%{100 * a:.0f} civarı x{c:.3f}" for a, c in tablo_))
    if AILE_DUZELTME:  # kendi geçmiş isabetinden öğrenilen tür düzeltmesi (21.12)
        havuz = [(m, [duzeltilmis(s) for s in sec]) for m, sec in havuz]
    if detay is not None:
        # kullanıcı isteği (21.12): "1 saat düşün, bir şey bul". Yorumcuların desteklediği bahis, yorumcuların oranları
        # geçtiği ölçüde daha olası sayılır (OLBG çoğunluğu 3 kişi; tam destek 3 kişi ağırlığında)
        arti, n_y, t_y, e_y = yorumcu_ustunlugu()
        if arti > 0:
            say_ = 0

            def _y(m, s):
                nonlocal say_
                yd, yk = yorumcu_uyumu(detay, m, s)
                if not yd or yk:
                    return s
                g = min(1.0, sum(3 if "olbg" in str(site).lower() else 1 for _, _, site in yd) / 3)
                # 22.12 denetimi: gerekçe türüne göre ek prim kaldırıldı (12 tahminlik türlerden en iyisini seçmek tesadüfü
                # ödüllendiriyordu); yalnız bütün tahminlerin genel üstünlüğü kullanılır
                p2 = min(0.97, s[2] + arti * g)
                say_ += 1
                return s[:2] + (p2,) + s[3:6] + (min(0.97, s[6] + p2 - s[2]),) + s[7:]
            havuz = [(m, [_y(m, s) for s in sec]) for m, sec in havuz]
            if not ARG_KLASOR_TEST():
                print("Yorumcu karnesi türe göre: " + ", ".join(f"{k[4:]} {v[1]}/{v[0]} (oranlar {v[2]:.1f})"
                                                              for k, v in YORUMCU_KARNE.items() if k.startswith("tur:")))
                print(f"Yorumcu üstünlüğü: {n_y:.0f} sonuçlanan tahminde {t_y:.0f} tuttu, oranlar {e_y:.1f} bekliyordu; "
                      f"yorumcuların desteklediği {say_} bahsin ihtimali en çok +{100 * arti:.1f} puan artırıldı")
    if detay is not None:
        # sonucunu doğrulayamadığımız bahis kupona girmez (21.12: Konferans Ligi, İngiltere 2-4. lig gibi devre skoru
        # verisi olmayan liglerde ilk yarı/ikinci yarı bacakları "sonuç bilinmiyor" kaldı; ne tuttuğunu bilemediğimiz
        # türden sistem ders de çıkaramaz)
        devre_var = {}
        for m, _ in havuz:
            if m["Div"] not in devre_var:
                r_ = (detay.tum.get(m["Div"]) or [])[-60:]
                devre_var[m["Div"]] = bool(r_) and sum(sayi(r.get("HTHG")) is not None for r in r_) >= 0.7 * len(r_)
        yari_once = sum(1 for m, sec in havuz for s in sec if s[5] == KATEGORI_YARI)
        havuz = [(m, [s for s in sec if s[5] != KATEGORI_YARI or devre_var.get(m["Div"])]) for m, sec in havuz]
        if not ARG_KLASOR_TEST() and yari_once:
            print(f"Devre verisi süzgeci: {yari_once} yarı bahsinden "
                  f"{yari_once - sum(1 for m, sec in havuz for s in sec if s[5] == KATEGORI_YARI)} tanesi devre skoru "
                  f"verisi olmayan ligde (sonucu doğrulanamaz); kupona alınmadı. Devre verisi olmayan ligler: "
                  + (", ".join(sorted(LIGLER.get(l, l) for l, v in devre_var.items() if not v)) or "yok"))
    tam = havuz
    if detay is not None:
        havuz = [(m, v) for m, sec in tam if (v := [s for s in sec if esikten_uzak(detay, m, s)])]
        if not ARG_KLASOR_TEST():
            cizgi_ = sum(1 for m, sec in tam for s in sec if esik_payi(detay, m, s[0]) and not esikten_uzak(detay, m, s))
            yari_ = sum(1 for m, sec in tam for s in sec if not esik_payi(detay, m, s[0]) and s[2] < P_GENEL)
            print(f"Eşik süzgeci: {sum(len(s) for _, s in tam)} bahisten {cizgi_} çizgiye yakın, {yari_} yarıdan az tutan "
                  f"çıktı; {len(tam)} maçtan {len(havuz)} tanesi kaldı")
        f_once = sum(len(sec) for _, sec in havuz)
        havuz = [(m, [s for s in sec if not kotu_fiyat(m, s)]) for m, sec in havuz]
        if detay is not None and not ARG_KLASOR_TEST():
            print(f"Fiyat süzgeci: {f_once} bahisten {f_once - sum(len(sec) for _, sec in havuz)} tanesinin İddaa oranı "
                  f"İddaa'nın ortalama fiyatından da kötü (100 TL'den {100 * iddaa_tipik_deger():.0f} TL'nin altı); alınmadı")
        if LIG_KOTU:  # lig karnesi: bahislerimizin beklenenden anlamlı az tuttuğu ligler
            havuz = [(m, sec) for m, sec in havuz if m["Div"] not in LIG_KOTU]
        if DERS_KURAL:  # ders defterinden çıkan kurallar (aynı hataya düşmemek için)
            def _b(m):
                return detay.baglam.get(mac_no(m), ([], {}))[1] or {}
            havuz = [(m, [s for s in sec if not ("sakatlık" in DERS_KURAL and
                                                  (kilit_karari(detay, m, s) or ("",))[0] in ("kotu", "orta"))])
                     for m, sec in havuz
                     if not ("rotasyon" in DERS_KURAL and _b(m).get("rotasyon"))
                     and not ("motivasyon" in DERS_KURAL and _b(m).get("motivasyon"))]
            havuz = [(m, sec) for m, sec in havuz if sec]

    def haric(k):
        kullanilan = {m["HomeTeam"] for m, *_ in k[2]} if k else set()
        return [a for a in havuz if a[0]["HomeTeam"] not in kullanilan]

    # önce rahat kupon (kullanıcı isteği: "düşük oran olsun, gönül rahatlığıyla oynayayım"): en sağlam bahisler onun
    rahat = kaydet(rahat_kupon(havuz, detay))
    deger_ = kaydet(degerli_kupon(uyumlu(bos(havuz)), detay))
    # 5+ oranlı kuponlarda her bahis tek başına tutmaya daha yakın (%55+) ve en fazla 5 maç: 5 orana az maçla ulaşmak
    # için tutması zor bahis eklenmez, çok maçla da ulaşılmaz
    # 5-10 oranlı kuponlar: maç sayısı günün seçeneklerine göre en sık tutacak şekilde seçilir (genelde 3)
    # Kullanıcı itirazı (21.12, "ana kupon 16'da 1 tuttu"): aynı toplam oranda az bacaklı kupon daha sık tutar, çünkü
    # İddaa her bacaktan pay keser (5 oran: 2 bacak ~%14, 4 bacak ~%10). Yalnız %50+ bahisler alınınca 5 orana ancak
    # 3-4 düşük oranlı bacakla çıkılıyordu. Ana kupona %40-50 tutan ama fiyatı iyi (gerçekçi ihtimal × oran ≥ 0.92)
    # ve çizgiden uzak bahisler de aday olur; hangi yapının daha sık tuttuğuna yine ihtimallerin çarpımı karar verir.
    ana_havuz = havuz
    if detay is not None:
        var_ = {mac_no(m) for m, _ in havuz}
        ek_ = {}
        for m, sec in tam:
            if mac_no(m) not in var_:
                continue
            for s in sec:
                x = IDDAA.get((mac_no(m), s[0]))
                p_ = gercekci_p(s)
                if (x and 0.40 <= p_ < P_GENEL and p_ * x[0] >= 0.92 and esikten_uzak(detay, m, s, p_min=0.40)
                        and onayli(s) and not kotu_fiyat(m, s)):
                    ek_.setdefault(mac_no(m), []).append(s)
        if ek_:
            ana_havuz = [(m, list(sec) + [s for s in ek_.get(mac_no(m), []) if s[0] not in {x[0] for x in sec}])
                         for m, sec in havuz]
            if not ARG_KLASOR_TEST():
                print(f"Ana kupon adayları: {sum(len(v) for v in ek_.values())} bahis %40-50 tutan ama fiyatı iyi "
                      "(az bacakla 5 orana çıkmak için) eklendi")
    # Kullanıcı hedefi (21.12): "en azından 17'de 5-6 tutsun". İddaa'nın payıyla 5 oranlı kuponun tavanı ~%14-20;
    # 17'de 5-6 (%30-35) ancak 2.5-3.5 oranlı, 2-3 bacaklı kuponla gerçekçi: dengeli kupon bunun için
    ana = kaydet(en_iyi_yapi(bos(ana_havuz)))
    dengeli = kaydet(en_iyi_yapi(bos(ana_havuz), 2.5, 3.5))
    # Yorumcu kuponu (21.12): kayıtlarımızda oranları geçen tek bilgi kaynağı maç önü yorumcuları (216 tahminde 120
    # tuttu, oranlar 110 bekliyordu). Yalnız yorumcuların desteklediği, karşı yorumu olmayan bahislerden 2-3 bacak.
    yorumcu_k = None
    if detay is not None:
        yh = []
        for m, sec in tam:
            if mac_no(m) in kullanilan:
                continue
            v = [s for s in sec if gercekci_p(s) >= 0.40 and not kotu_fiyat(m, s)
                 and (lambda u: u[0] and not u[1])(yorumcu_uyumu(detay, m, s))]
            if v:
                yh.append((m, v))
        for n_ in (2, 3):
            k_ = kupon_kur(uyumlu(yh), 2.0, 4.5, 1.15, 3.0, n_, n_)
            if k_ and len(k_[2]) == n_ and (not yorumcu_k or k_[0] > yorumcu_k[0] + 1e-9):
                yorumcu_k = k_
        yorumcu_k = kaydet(yorumcu_k)
        if not ARG_KLASOR_TEST():
            print(f"Yorumcu kuponu: {sum(len(v) for _, v in yh)} yorumcu destekli bahis ({len(yh)} maç); "
                  + (f"{len(yorumcu_k[2])} bacak, oran {yorumcu_k[1]:.2f}, tutma %{100 * math.exp(yorumcu_k[0]):.0f}"
                     if yorumcu_k else "kurulamadı"))
    # Kupon karnesi (21.12): 5+ oranlı ek kuponlar 14'te 0 tuttu. Kalan maçlardan ikinci bir 2.5-3.5 oranlı kupon
    # (en az %25 tutma) daha çok tutan kupon demek; 5+ ek kuponlar ondan sonra kalan maçlarla kurulur
    dengeli2 = bos(ana_havuz) and en_iyi_yapi(uyumlu(bos(ana_havuz)), 2.5, 3.5)
    dengeli2 = kaydet(dengeli2 if dengeli2 and math.exp(dengeli2[0]) >= 0.25 else None)
    if not ana and detay is not None and not ARG_KLASOR_TEST():
        print(f"Ana kupon kurulamadı: süzgeçten sonra {len(bos(havuz))} maç; süzgeçsiz kurulabilir miydi: "
              f"{bool(en_iyi_yapi([(m, sec) for m, sec in tam if mac_no(m) not in kullanilan]))}")
    # sistem kuponu ana kuponun hemen ardından: ana kuponun bacaklarını kullanabilir (sayfada "ikisinden birini oyna"),
    # eklediği öteki maçlar sonraki kuponlara girmez
    try:
        ana_mac = {mac_no(m) for m, _ in ana[2]} if ana else set()
        sis = sistem_kuponu([(m, sec) for m, sec in havuz if mac_no(m) not in kullanilan or mac_no(m) in ana_mac]) \
            if IDDAA else None
    except Exception as h:
        sis = None
        print(f"Sistem kuponu kurulamadı: {type(h).__name__}: {h}")
    SISTEM_SONUC[id(havuz)] = sis
    if sis:
        kaydet((0.0, 1.0, sis[1]))
    # 21.12 karnesi: 5+ oranlı ek kuponlar (5 bacaklı "yüksek oranlı" 0/8, "İddaa kuponu" 0/6) kalan zayıf maçlardan
    # kuruluyordu ve yapıları gereği %5-8 tutuyordu. Tutma ihtimali %10'un altındaki 5+ oranlı ek kupon gösterilmez:
    # az ve iyi kupon, çok ve zayıf kupondan iyidir
    def _yeterli(k):
        if k and math.exp(k[0]) < 0.10:
            if detay is not None and not ARG_KLASOR_TEST():
                print(f"Zayıf ek kupon gösterilmedi: {len(k[2])} maç, oran {k[1]:.1f}, tutma %{100 * math.exp(k[0]):.0f}")
            return None
        return k
    ikinci = kaydet(_yeterli(en_iyi_yapi(uyumlu([(m, sec) for m, sec in ana_havuz if mac_no(m) not in kullanilan
                                         and mac_no(m) not in {mac_no(x) for x, _ in (ana[2] if ana else [])}]))))
    saglam = kaydet(_yeterli(saglam_kupon(uyumlu(bos(havuz)))))
    iddaa_ = [("İddaa kuponu: İddaa oranıyla en az 5, 3-5 maç", kaydet(_yeterli(iddaa_kuponu(uyumlu(bos(havuz))))))] if IDDAA else []
    az = az_kayip(uyumlu(bos(havuz)))
    for _, k in az:
        kaydet(k)
    surpriz = kaydet(surpriz_kupon(uyumlu([(m, sec) for m, sec in tam if mac_no(m) not in kullanilan]), detay))
    if detay is not None and not ARG_KLASOR_TEST():
        try:
            yon_tanisi(tam, havuz, [("rahat", rahat), ("dengeli", dengeli), ("dengeli2", dengeli2), ("yorumcu", yorumcu_k), ("değer", deger_), ("ana", ana), ("ikinci", ikinci),
                                    ("sağlam", saglam)] + [("az", k) for _, k in az] + [(b_, k) for b_, k in iddaa_])
        except Exception as h:
            print(f"Yön tanısı yapılamadı: {type(h).__name__}: {h}")
    return [(RAHAT_BASLIK, rahat), (DENGELI_BASLIK, dengeli), (DENGELI2_BASLIK, dengeli2), (YORUMCU_BASLIK, yorumcu_k), (DEGER_BASLIK, deger_)] + az + iddaa_ + [
            ("Ana kupon (5-10 oran, en sık tutan yapı)", ana),
            ("İkinci kupon, farklı maçlar (5-10 oran)", ikinci),
            ("Yüksek oranlı kupon: günün en güçlü 5 seçimi", saglam),
            ("Sürpriz karışık kupon (100+ oran)", surpriz)]


def _yon(ad):
    return "Alt" if ad.endswith(" Alt") or " Alt " in ad else "Üst" if ad.endswith(" Üst") or " Üst " in ad else "diğer"


def _tur_adi(s):
    return {0: "taraf", 1: "gol", 2: "yarı", 3: "kart", 4: "korner/şut"}.get(s[5], "?")


def yon_tanisi(tam, havuz, kuponlar):
    """Tanı (kullanıcı şikâyeti 21.12: "neredeyse ful Alt oynuyor"): havuzda ve kuponlarda bahis türü × yön dağılımı."""
    def say(h, iddaali=False):
        c = Counter()
        for m, sec in h:
            for s in sec:
                if iddaali and (mac_no(m), s[0]) not in IDDAA:
                    continue
                c[f"{_tur_adi(s)}-{_yon(s[0])}"] += 1
        return dict(sorted(c.items()))
    secilen = Counter()
    satir = []
    for ad, k in kuponlar:
        if not k:
            continue
        v = [s[0] for _, s in k[2]]
        secilen.update(_yon(x) for x in v)
        satir.append(f"{ad}: " + ", ".join(v))
    print(f"Yön tanısı: süzgeçten önce {say(tam, True)} | süzgeçten sonra {say(havuz, True)} | kuponlardaki bacaklar "
          f"{dict(secilen)} || " + " || ".join(satir))


RAHAT_BASLIK = "Rahat kupon: her bahis en az %70 ve çizgiden uzak, kupon en az %55 tutar, 1.5-2.3 oran"
DEGER_BASLIK = "Değer kuponu: oranından sık gelen bahislerle 3-8 oran"


def iddaa_tipik_deger():
    """İddaa'nın ortalama bir bahsinde 100 TL'nin ortalama dönüşü (payı yüzünden 1'in altında; ör. %17 pay → 0.85)."""
    ort = iddaa_pay_ortalamasi()
    return 1 / ort if ort and ort > 1 else 0.86


def kotu_fiyat(m, s):
    """İddaa'nın bu bahse verdiği oran, İddaa'nın ortalama fiyatından da kötü mü (ve bahis %70 altı)? Öyleyse sistem
    “bu fiyattan oynamam” der; böyle bahis kupona ve listelere de girmez (tutarlılık denetimi 21.12: kuponlardaki 4
    bacağın 4'ünde görüş kutusu “oynamam” diyordu)."""
    x = IDDAA.get((mac_no(m), s[0]))
    if not x:
        return False
    p = gercekci_p(s)
    return p < 0.70 and p * x[0] < iddaa_tipik_deger() - 0.02


def gercekci_p(s):
    """Bahsin gerçekçi ihtimali: piyasa + hesabımın farkının geçmişte gerçek çıkan kısmı (benim_gorusum ile aynı).
    Korner, kart, oyuncu ve takım bahislerinde s[9] bağımsız bir piyasa değil İddaa'nın kendi fiyatıdır; ihtimal
    modelimiz ile İddaa'nın öğrenilen ağırlıklı ortalaması (s[2]) olur (tutarlılık denetimi 21.12)."""
    if s[3] in ("korner", "oyuncu", "kart", "takım"):
        return s[2]
    if not s[7] and len(s) > 9 and s[9]:
        d_ = s[8] - s[9]
        if abs(d_) < 0.03:
            return s[9]
        p0, pm, pg = GORUS_SINAMA["karamsar" if d_ < 0 else "cok_iyimser" if d_ >= 0.08 else "iyimser"]
        return s[9] + max(0.0, (pg - p0) / (pm - p0)) * d_
    return s[2]


def degerli_kupon(havuz, detay, alt=3.0, ust=8.0):
    """Kullanıcı isteği (20.12): "küçük oranlar beni ileri taşımaz; sistem mantıklı düşünüp en iyisini desin".
    Az parayla oynayana orta-yüksek oran gerekir; en mantıklısı her bahsi oranından sık gelen (ya da fiyatı adil)
    bahislerden kurmak: İddaa oranıyla gerçekçi ihtimal × oran en az 0.98, ihtimal en az %40, oran 1.40-3.20,
    çizgiye yakın değil, yorumcular ters değil. 2-4 maç, toplam 3-8; 100 TL'den beklenen dönüşü en yüksek birleşim."""
    aday = []
    for m, sec in havuz:
        v = []
        for s in sec:
            o = IDDAA.get((mac_no(m), s[0]), (None,))[0]
            if not o or not 1.40 <= o <= 3.20 or (mac_no(m), s[0]) in UYARILI:
                continue
            p = gercekci_p(s)
            if p < 0.40 or p * o < 0.98:
                continue
            if detay is not None:
                if not esikten_uzak(detay, m, s, ESIK_GENEL, 0.40):
                    continue
                yd, yk = yorumcu_uyumu(detay, m, s)
                if yk and len(yk) >= len(yd):
                    continue
            v.append((m, s, p, o))
        for grup in (True, False):  # maç başına en iyi Alt yönlü ve en iyi öbür bahis (kuponda Alt sınırı için)
            g_ = [x for x in v if alt_benzeri(x[1][0]) == grup]
            if g_:
                aday.append(max(g_, key=lambda x: (x[2] * x[3], x[2])))
    aday = sorted(aday, key=lambda x: -(x[2] * x[3]))[:16]
    en = None
    for n in (2, 3, 4):
        for c in itertools.combinations(aday, n):
            if len({mac_no(x[0]) for x in c}) < n:
                continue
            oran = math.prod(x[3] for x in c)
            if not alt <= oran <= ust or any(iddaa_mbs(m, s) > n for m, s, _, _ in c):
                continue
            pp = math.prod(x[2] for x in c)
            k_ = (round(pp * oran, 3), pp)
            if en is None or k_ > en[0]:
                en = (k_, c)
    if not en:
        return None
    sec = [(m, s) for m, s, _, _ in en[1]]
    return (sum(math.log(s[2]) for _, s in sec), math.prod(s[1] for _, s in sec), sec)


def sistem_hesabi(bacaklar, k):
    """bacaklar: [(ihtimal, oran)]; k'li sistem: bütün k'li kombinasyonlar ayrı kupon, 100 TL toplam yatırım eşit
    bölünür. Dönüş: (kâr ihtimali [dönüş > 100], en az bir kombinasyonun tutma ihtimali, beklenen dönüş,
    {tutan maç sayısı: (en az, en çok dönüş)})."""
    n = len(bacaklar)
    kombs = list(itertools.combinations(range(n), k))
    pay = 100 / len(kombs)
    kar = bir = ev = 0.0
    tablo_ = {}
    for maske in range(1 << n):
        tut = [(maske >> i) & 1 for i in range(n)]
        pr = math.prod(p if t else 1 - p for (p, _), t in zip(bacaklar, tut))
        don = sum(pay * math.prod(bacaklar[i][1] for i in c) for c in kombs if all(tut[i] for i in c))
        ev += pr * don
        kar += pr if don > 100 else 0
        bir += pr if don > 0 else 0
        j = sum(tut)
        if j >= k:
            lo, hi = tablo_.get(j, (float("inf"), 0.0))
            tablo_[j] = (min(lo, don), max(hi, don))
    return kar, bir, ev, tablo_


def sistem_kuponu(havuz, n=4, k=3):
    """Sistem kuponu: günün beklenen dönüşü en yüksek bahislerinden (MBS'si k'ye uygun, farklı maçlar) n bacak; her
    k'li kombinasyonun oranı 5-10 bandına yakın. Önce beklenen dönüşü 100+ olanlar, sonra kâr ihtimali en yüksek olan."""
    aday = []
    for m, sec in havuz:
        iyi = None
        for s in sec:
            x_ = IDDAA.get((mac_no(m), s[0]))
            if not x_ or x_[1] > k or not 1.45 <= s[1] <= 2.6 or s[2] < 0.45 or not onayli(s):
                continue
            if iyi is None or s[2] * s[1] > iyi[1][2] * iyi[1][1]:
                iyi = (m, s)
        if iyi:
            aday.append(iyi)
    aday = sorted(aday, key=lambda x: -x[1][2] * x[1][1])[:10]
    en = None
    for grup in itertools.combinations(aday, n):
        kombi = [math.prod(c) for c in itertools.combinations([s[1] for _, s in grup], k)]
        if min(kombi) < 4.5 or max(kombi) > 12:
            continue
        kar, bir, ev, tablo_ = sistem_hesabi([(s[2], s[1]) for _, s in grup], k)
        skor = (ev >= 100, kar, ev)
        if en is None or skor > en[0]:
            duz = max(math.prod(s[2] for _, s in c) for c in itertools.combinations(grup, k))
            en = (skor, list(grup), kar, bir, ev, tablo_, n, k, duz)
    return en


def sistem_html(sonuc, detay, ana_ortak=False):
    if not sonuc:
        return ""
    e = html.escape
    _, grup, kar, bir, ev, tablo_, n, k, duz = sonuc
    satir = "".join(
        f"<tr class='bacak'><td>{e(m['Date'])} {e(m['Time'])}<br><small>{e(LIGLER[m['Div']])}</small></td>"
        f"<td><span class='mac-ac' data-mac='{mac_no(m)}' role='button' tabindex='0'>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</span></td><td class='ad'><b>{s[0]}</b>{kilit_rozeti(detay, m, s)}{esik_rozeti(detay, m, s)}{guven_rozeti(detay, m, s)}</td>"
        f"<td class='oran'>{s[1]:.2f}<br><small>MBS {IDDAA.get((mac_no(m), s[0]), (0, 1))[1]}</small></td>"
        f"<td class='risk'>{risk(s[2])}</td></tr>"
        f"<tr class='ayrinti'><td colspan='5'>{bacak_ayrinti(detay, m, s)}</td></tr>" for m, s in grup)
    odeme = " · ".join(f"{j} maç tutarsa <b>{lo:.0f}" + (f"–{hi:.0f}" if hi - lo >= 1 else "") + " TL</b>"
                       for j, (lo, hi) in sorted(tablo_.items()))
    oranlar = [math.prod(c) for c in itertools.combinations([s[1] for _, s in grup], k)]
    return (f"<section class='fis'><div class='fis-ust'><div><h2>Sistem kuponu ({n} maç, {k}'lü sistem)</h2>"
            f"<p class='fis-alt'>{math.comb(n, k)} kupon: her biri {k} maçlık, oranları {min(oranlar):.1f}–{max(oranlar):.1f}</p></div>"
            f"<div class='fis-oran'><span>Kâr ihtimali</span><b class='toplam'>%{100 * kar:.0f}</b></div></div>"
            f"<div class='fis-risk'><p>Kupon riski <b class='kriski'>{risk(kar)}</b></p>"
            f"<div class='cubuk'><i class='{risk_sinifi(kar)}' style='width:{100 * (1 - kar):.0f}%'></i></div></div>"
            + ("<p class='fis-not'><small><b>Ana kuponla ortak maçlar var: ikisinden yalnız birini oyna.</b> Aynı bahis iki "
               "kupondaysa o bahis yatınca ikisi birden yatar. Bu, ana kuponun bacaklarını sistemle oynamanın yolu: tutma "
               "ihtimali daha yüksek, kazancı daha az.</small></p>" if ana_ortak else "")
            + f"<p class='fis-not'><small>İddaa'da bu {n} maçı seçip kupon ekranında <b>Sistem {k}</b> işaretle: bütün {k}'lü "
            f"kombinasyonlar ayrı kupon olarak oynanır ve yatırım {math.comb(n, k)} kupona eşit bölünür. {n} maçtan biri "
            f"yatsa da kazanırsın. Toplam 100 TL için: {odeme}. Bizim ihtimallerimizle kâra geçme ihtimali "
            f"%{100 * kar:.0f}; aynı bacaklarla kurulan en iyi düz {k}'lü kupon %{100 * duz:.0f} tutardı. Beklenen dönüş "
            f"100 TL'den {ev:.0f} TL (düz kuponla aynı mantık: sistem ihtimali artırır, beklenen dönüşü değiştirmez). "
            f"Her kombinasyonun oranı ve MBS'si İddaa kurallarına uygun.</small></p>"
            f"<div class='delik'></div><table class='bacaklar'>"
            f"<tr class='baslik'><th>Tarih</th><th>Maç</th><th>Tahmin</th><th>Oran</th><th>Risk</th></tr>{satir}</table>"
            f"</section>")


ARG_KLASOR = []  # test klasörü (gerçek çalışmada boş)
ALT_UST_RE = re.compile(r"^(?:(İlk yarı|Ev sahibi|Deplasman) )?(\d+\.5) (Alt|Üst)$")


def alt_ust_tani(havuz, liste, bolum_adi, klasor):
    """Kullanıcının sorusu: sistem neden çok Alt seçiyor, hata mı? Gol alt/üst bahislerinde iki taraf karşılaştırılır:
    adaylardaki sayı, İddaa'nın 100 TL'de döndürdüğü (İddaa oranı × piyasa ihtimali), kontrollerden geçme oranı, model
    ve sezon geçmişinin piyasadan sapması, kupona girenler ve kaydedilmiş geçmiş bahislerin gerçek sonuçları."""
    taraf = {"Alt": [], "Üst": []}
    for m, sec in havuz:
        for x in sec:
            r_ = ALT_UST_RE.match(x[0])
            if not r_ or len(x) < 10:
                continue
            io = IDDAA.get((mac_no(m), x[0]))
            taraf[r_.group(3)].append((x, io[0] if io else None, r_.group(1) or "maç", r_.group(2)))
    satir = []
    for t_, v in taraf.items():
        if not v:
            continue
        ev = [x[2] * o for x, o, *_ in v if o]
        gec = sum(onayli(x) for x, *_ in v)
        satir.append(f"{t_}: {len(v)} aday, piyasa ihtimali ort. %{100 * statistics.mean(x[2] for x, *_ in v):.0f}, "
                     f"İddaa 100 TL'den ort. {100 * statistics.mean(ev):.1f} ({len(ev)} oranlı), kontrolden geçen %{100 * gec / len(v):.0f}, "
                     f"model − piyasa {100 * statistics.mean(x[8] - x[9] for x, *_ in v):+.1f} puan, sezon − piyasa "
                     f"{100 * statistics.mean(x[6] - x[9] for x, *_ in v):+.1f} puan")
    # çizgiye göre: hangi taraf daha az kaybettiriyor
    cizgi = {}
    for t_, v in taraf.items():
        for x, o, tur, c in v:
            if o:
                cizgi.setdefault(f"{tur} {c}", {}).setdefault(t_, []).append(x[2] * o)
    cz = "; ".join(f"{k}: Alt {100 * statistics.mean(d['Alt']):.0f} ({len(d['Alt'])}), Üst {100 * statistics.mean(d['Üst']):.0f} ({len(d['Üst'])})"
                   for k, d in sorted(cizgi.items()) if d.get("Alt") and d.get("Üst"))
    sec_ = Counter()
    for b, k in liste:
        for m, x in (k[2] if k else []):
            r_ = ALT_UST_RE.match(x[0])
            sec_[r_.group(3) if r_ else bahis_ailesi(x[0])] += 1
    print(f"Alt/Üst tanısı ({bolum_adi}): " + " | ".join(satir) + f" || çizgiye göre İddaa 100 TL'den: {cz} || "
          f"kuponlara giren bahisler: " + ", ".join(f"{a} {n}" for a, n in sec_.most_common()) + " || "
          + " | ".join(f"{b.split(':')[0][:22]}: " + ", ".join(x[0] for _, x in k[2]) for b, k in liste if k))
    # geçmiş: kaydedilmiş İddaa bahislerinin gerçek sonucu, tarafa göre
    try:
        kayit = json.loads(((Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "iddaa_kayit.json").read_text(encoding="utf-8"))
    except Exception:
        return
    sonuc = {"Alt": [0, 0, 0.0, 0.0], "Üst": [0, 0, 0.0, 0.0]}
    for a, v in kayit.items():
        r_ = ALT_UST_RE.match(a.split("|", 4)[-1])
        if r_ and len(v) > 3 and v[3] is not None:
            x = sonuc[r_.group(3)]
            x[0] += 1; x[1] += v[3]; x[2] += v[1]; x[3] += v[0] * v[3]
    print("Alt/Üst geçmişi (kaydedilmiş İddaa bahisleri): " + "; ".join(
        f"{t_} {n} bahis, tuttu %{100 * w / n:.1f} (piyasa %{100 * e / n:.1f} demişti), 100 TL'den {100 * r / n:.0f}"
        for t_, (n, w, e, r) in sonuc.items() if n))


def kuponlar(havuz, detay, bolum_adi, kayit):
    liste = kupon_listesi(havuz, detay)
    try:
        alt_ust_tani(havuz, liste, bolum_adi, None if not ARG_KLASOR else ARG_KLASOR[0])
    except Exception as h:
        print(f"Alt/Üst tanısı yapılamadı: {type(h).__name__}: {h}")
    kayit.extend((f"{bolum_adi} · {b}", k) for b, k in liste if k and "100+" not in b)
    parcalar = [tablo(b, k, detay) for b, k in liste]
    # sistem kuponu kupon_listesi içinde, ana kupondan hemen sonra kuruldu (ana kuponun bacaklarını kullanabilir)
    ana_mac = {mac_no(m) for b, k in liste if k and b.startswith("Ana kupon") for m, _ in k[2]}
    sis = SISTEM_SONUC.pop(id(havuz), None)
    if sis:
        print(f"Sistem kuponu ({bolum_adi}): {sis[6]} maç {sis[7]}'lü; kâr ihtimali %{100 * sis[2]:.0f}, en az bir kombinasyon "
              f"%{100 * sis[3]:.0f}, beklenen dönüş {sis[4]:.0f}; düz {sis[7]}'lü %{100 * sis[8]:.0f}; bacaklar: "
              + ", ".join(f"{m['HomeTeam']}-{m['AwayTeam']} {s[0]} {s[1]:.2f} %{100 * s[2]:.0f}" for m, s in sis[1]))
        i_ = next((i for i, (b, _) in enumerate(liste) if b.startswith("Ana kupon")), len(parcalar) - 1)
        parcalar.insert(i_ + 1, sistem_html(sis, detay, any(mac_no(m) in ana_mac for m, _ in sis[1])))
    return "".join(parcalar)


def skor_tahmini(beklenti, adet=3):
    pois = [[math.exp(-l) * l ** k / math.factorial(k) for k in range(8)] for l in beklenti]
    v = [((i, j), pois[0][i] * pois[1][j]) for i in range(8) for j in range(8)]
    return sorted(v, key=lambda x: -x[1])[:adet]


SERILER = (("maçtır kazanıyor", lambda f, a: f > a), ("maçtır yenilmiyor", lambda f, a: f >= a),
           ("maçtır kazanamıyor", lambda f, a: f <= a), ("maçtır gol atıyor", lambda f, a: f > 0),
           ("maçtır gol yiyor", lambda f, a: a > 0), ("maçtır karşılıklı gol var", lambda f, a: f > 0 and a > 0),
           ("maçtır 2.5 üst", lambda f, a: f + a > 2), ("maçtır 2.5 alt", lambda f, a: f + a < 3))


def takim_maclari(maclar, takim):
    """(tarih, attığı, yediği, iç sahada mı), eskiden yeniye."""
    v = []
    for r in maclar:
        h, a, t = sayi(r.get("FTHG")), sayi(r.get("FTAG")), tarih(r.get("Date"))
        if h is None or a is None or not t or takim not in (r["HomeTeam"], r["AwayTeam"]):
            continue
        ev = r["HomeTeam"] == takim
        v.append((t, h if ev else a, a if ev else h, ev))
    return sorted(v)


def seriler(maclar, takim, en_az=4):
    v, sonuc = takim_maclari(maclar, takim), []
    for ad, kosul in SERILER:
        n = 0
        for _, f, a, _ in reversed(v):
            if not kosul(f, a):
                break
            n += 1
        if n >= en_az:
            sonuc.append(f"{n} {ad}")
    return sonuc


def tahmin_sekmesi(havuz, stats, detay):
    """Tahmin sitelerindeki gibi tüm maçların yüzde tablosu ve öne çıkan seriler."""
    e, satirlar, seri_listesi, ligler_ = html.escape, "", [], {}
    for m, _ in sorted(havuz, key=lambda x: (tarih(x[0]["Date"]), x[0]["Time"])):
        ev, dep = m["HomeTeam"], m["AwayTeam"]
        beklenti = piyasa_beklentisi(m) or beklenen_goller(stats[m["Div"]], detay, m)
        if not beklenti:
            continue
        dagilim = skor_dagilimi(*beklenti, yari_payi(detay, m))
        olas = lambda f: sum(q for k, q in dagilim.items() if f(k[0], k[1]))
        yuzdeler = [olas(lambda h, a: h > a), olas(lambda h, a: h == a), olas(lambda h, a: h < a),
                    olas(lambda h, a: h + a > 2), olas(lambda h, a: h > 0 and a > 0)]
        taraf = [m["oran"].get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
        if all(taraf):
            yuzdeler[:3] = arindir(taraf)
        (i, j), _p = skor_tahmini(beklenti, 1)[0]
        en = max(range(3), key=lambda k: yuzdeler[k])
        hucre = "".join(f"<td data-v='{v:.4f}'>{'<b>' if k == en else ''}{100 * v:.0f}{'</b>' if k == en else ''}</td>"
                        for k, v in enumerate(yuzdeler))
        cubuk = "".join(f"<i style='width:{100 * v:.0f}%'></i>" for v in yuzdeler[:3])
        satirlar += (f"<tr data-gun='{e(m['Date'])}' data-lig='{e(LIGLER[m['Div']])}' data-bas='{baslama_ms(m)}'><td data-v='{tarih(m['Date']):%Y%m%d}{e(m['Time'])}'>"
                     f"{e(m['Date'][:5])}<br>{e(m['Time'])}<span class='durum'></span></td><td><span class='mac-ac' data-mac='{mac_no(m)}' role='button' tabindex='0'>{e(ev)} - {e(dep)}</span><br><small>{e(LIGLER[m['Div']])}"
                     f"</small><br><small class='hakem-kisa'>{e(hakem_kisa(m, detay))}</small>"
                     f"<div class='olas' title='1 / X / 2 ihtimali'>{cubuk}</div></td>{hucre}<td>{i}-{j}</td>"
                     f"<td data-v='{sum(beklenti):.3f}'>{sum(beklenti):.1f}</td></tr>")
        ligler_.setdefault(LIGLER[m["Div"]], 0)
        ligler_[LIGLER[m["Div"]]] += 1
        for t in (ev, dep):
            for yazi in seriler(detay.tum.get(m["Div"], []), t, 5):
                seri_listesi.append((int(yazi.split()[0]), t, yazi, f"{ev} - {dep}"))
    seri = "".join(f"<li><b>{e(t)}</b>: {e(y)} <small>({e(mac)})</small></li>"
                   for _, t, y, mac in sorted(seri_listesi, key=lambda x: (-x[0], x[1]))[:25])
    basliklar = ("Zaman", "Maç", "1 %", "X %", "2 %", "2.5Ü %", "KG %", "Skor", "Gol")
    return ("<section><h2>Öne çıkan seriler (en az 5 maç)</h2><p><small>Seri, sıradaki maçta devam edeceğini "
            "göstermez; oranlar bunu zaten hesaba katar. 1393 örnekte oranların dediği %74, serinin sürme oranı "
            "%75 oldu: seri tek başına ek bilgi vermiyor.</small></p>"
            + (f"<ul>{seri}</ul>" if seri else "<p>Uzun seri yok.</p>") + "</section>"
            "<section><h2>Tüm maç tahminleri</h2><p><small>Yüzdeler bahis oranlarından hesaplandı (oran yoksa "
            "modelden). Sütun başlığına basınca sıralanır. Skor, en olası tek skordur ve çoğu zaman tutmaz. 769 maçlık sınamada yüzdeler gerçeğe yakın çıktı; "
            "skor yaklaşık 9 maçta 1 tuttu."
            "</small></p><div class='cipler'><button class='secili' onclick=\"ligSec(this,'')\">Hepsi</button>"
            + "".join(f"<button onclick=\"ligSec(this,'{e(l)}')\">{e(l)} ({n})</button>" for l, n in ligler_.items())
            + "</div><div class='ara-satir'><input id='tara' type='search' placeholder='Takım ara' oninput='tabloAra()'>"
            "<label class='bitti-sec'><input type='checkbox' id='bitenler' onchange='tabloAra()'> Biten maçları da göster</label></div>"
            "<div style='overflow-x:auto'><table id='ttablo'><tr>"
            + "".join(f"<th onclick='sirala({k})' style='cursor:pointer'>{b}</th>" for k, b in enumerate(basliklar))
            + f"</tr>{satirlar}</table></div></section>")


def lig_ozeti(maclar):
    v = [(sayi(r.get("FTHG")), sayi(r.get("FTAG"))) for r in maclar]
    v = [(h, a) for h, a in v if h is not None and a is not None]
    if not v:
        return ""
    y = lambda f: f"%{100 * sum(f(h, a) for h, a in v) / len(v):.0f}"
    return (f"{len(v)} maç · maç başına {sum(h + a for h, a in v) / len(v):.2f} gol · ev {y(lambda h, a: h > a)}, "
            f"beraberlik {y(lambda h, a: h == a)}, deplasman {y(lambda h, a: h < a)} · 2.5 üst "
            f"{y(lambda h, a: h + a > 2)} · karşılıklı gol {y(lambda h, a: h > 0 and a > 0)}")


def istatistik_tablosu(lig, maclar):
    """Ligdeki tüm takımlar için gol, karşılıklı gol, korner, kart yüzdeleri; başlığa basınca sıralanır."""
    e = html.escape
    sutun = (("Maçta gol", None), ("2.5 üst biten", "%"), ("Karşılıklı gol olan", "%"), ("Gol yemediği maç", "%"),
             ("Gol atamadığı maç", "%"), ("Korner", None), ("Sarı kart", None), ("İlk yarıda attığı", None))
    kisa = ("Maçta gol", "2.5Ü", "KG", "Gol yemedi", "Gol atamadı", "Korner", "Sarı", "İY gol")
    satir = ""
    takimlar = sorted({r[k] for r in maclar for k in ("HomeTeam", "AwayTeam")})
    for t in takimlar:
        d = takim_dosyasi(maclar, t, None)
        if not d:
            continue
        try:
            d["Maçta gol"] = f"{float(d['Attığı gol']) + float(d['Yediği gol']):.1f}"
        except ValueError:
            d["Maçta gol"] = "-"
        hucre = ""
        for ad, _ in sutun:
            x = d.get(ad, "-")
            v = x.replace("%", "") if x != "-" else "-1"
            hucre += f"<td data-v='{v}'>{e(x)}</td>"
        satir += f"<tr data-t='1'><td>{e(t)}</td><td data-v='{d['Maç sayısı']}'>{d['Maç sayısı']}</td>{hucre}</tr>"
    if not satir:
        return ""
    return ("<details><summary>" + e(LIGLER[lig]) + ": takım istatistikleri</summary><p><small>Başlığa basınca "
            "sıralanır. Korner ve sarı kart takımın kendi ortalaması; İY gol ilk yarıda attığı gol ortalaması.</small></p>"
            "<div class='kaydir'><table><tr><th data-sirala onclick='siralaT(this)'>Takım</th>"
            "<th data-sirala onclick='siralaT(this)'>O</th>"
            + "".join(f"<th data-sirala onclick='siralaT(this)'>{k}</th>" for k in kisa)
            + "</tr>" + satir + "</table></div></details>")


def puan_sekmesi(ham):
    e, govde = html.escape, ""
    for lig, maclar in ham.items():
        if lig in AVRUPA:
            continue
        takimlar = {r[k] for r in maclar for k in ("HomeTeam", "AwayTeam")}
        satirlar = []
        for t in takimlar:
            v = takim_maclari(maclar, t)
            if not v:
                continue
            puan = lambda w: sum(3 if f > a else 1 if f == a else 0 for _, f, a, _ in w)
            g, b = sum(f > a for _, f, a, _ in v), sum(f == a for _, f, a, _ in v)
            at, ye = sum(x[1] for x in v), sum(x[2] for x in v)
            son = form_seridi(v)  # bütün sezon; son 5 görünür, sola kaydırınca eskiler
            satirlar.append((puan(v), at - ye, at, t, len(v), g, b, len(v) - g - b, ye, son,
                             puan([x for x in v if x[3]]), puan([x for x in v if not x[3]])))
        satirlar.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
        govde += (f"<details><summary>{e(LIGLER[lig])}</summary><p><small>{lig_ozeti(maclar)}</small></p>"
                  "<div style='overflow-x:auto'><table><tr>"
                  "<th>#</th><th>Takım</th><th>O</th><th>G</th><th>B</th><th>M</th><th>Gol</th><th>P</th>"
                  "<th>İç</th><th>Dep</th><th>Form</th></tr>"
                  + "".join(f"<tr><td>{i}</td><td>{e(x[3])}</td><td>{x[4]}</td><td>{x[5]}</td><td>{x[6]}</td>"
                            f"<td>{x[7]}</td><td>{x[2]:.0f}-{x[8]:.0f}</td><td><b>{x[0]}</b></td><td>{x[10]}</td>"
                            f"<td>{x[11]}</td><td>{x[9]}</td></tr>" for i, x in enumerate(satirlar, 1))
                  + "</table></div></details>" + istatistik_tablosu(lig, maclar))
    return ("<section><h2>Puan durumu</h2><p><small>Bu sezonun sonuçlarından hesaplandı; puan silme cezaları "
            "ve averaj kuralları resmi tabloda farklı olabilir. Form: son 5 maç görünür (sağdaki en yeni); şeridi sola kaydırınca "
            "sezonun eski maçları gelir.</small></p>"
            + (govde or "<p>Gösterilecek lig yok.</p>") + "</section>")


# ---- İddaa oyuncu pazarları (maç ayrıntısı): "gol atar" (2_12) ve "ilk golü atar" (2_3) ile oyuncu modelimiz ----
OYUNCU_IDDAA = {}   # (maç no, FPL oyuncu kimliği) -> {"o12": İddaa gol atar oranı, "p": model ihtimali, "o3", "p3"}
OYUNCU_KARNE = {}   # "n", "isabet", "p", "don", "deg_n", "deg_don"
FPL_FIKSTUR = "https://fantasy.premierleague.com/api/fixtures/"


def _kisi_ad(s):
    s = unicodedata.normalize("NFKD", str(s).lower().translate(str.maketrans({"ı": "i", "ø": "o", "ß": "ss", "ł": "l", "đ": "d", "æ": "ae"})))
    return [w for w in re.sub(r"[^a-z ]", " ", "".join(c for c in s if not unicodedata.combining(c))).split() if len(w) > 1]


def _oyuncu_bul(ad_i, adaylar):
    """İddaa'daki oyuncu adı -> modeldeki aday (iki takımın oyuncuları arasından tek ve kesin eşleşme)."""
    t = set(_kisi_ad(ad_i))
    if not t:
        return None
    puan = []
    for x in adaylar:
        o = x[0]
        web, tam = _kisi_ad(o["ad"]), _kisi_ad(o.get("tam", ""))
        soy = web[-1] if web else None
        if not soy or soy not in t:
            continue
        ortak = len(t & set(tam + web))
        puan.append((ortak + (2 if tam and tam[0] in t else 0), x))
    puan.sort(key=lambda z: -z[0])
    if not puan or (len(puan) > 1 and puan[1][0] == puan[0][0]):
        return None
    return puan[0][1]


def oyuncu_gol_p(m, o, lam, takim):
    """Oyuncunun gol atma ihtimali. Tanı (21.12): João Pedro 15 maçın yalnız 6'sında ilk 11'deydi ama model 87 dakika
    oynayacakmış gibi %41 diyordu. İlk 11 açıklanmadıysa ilk 11'e çıkma sıklığı hesaba katılır (yedekten girerse ~25
    dakika); açıklandıysa ilk 11'de mi yedekte mi olduğuna göre hesaplanır."""
    tam = min(0.8, 1 - math.exp(-lam * o["pay"] * o["sure"] / 90))
    yedek = 1 - math.exp(-lam * o["pay"] * 25 / 90)
    ilk11 = None
    ik_ = (IDDAA_ILK11.get(mac_no(m)) or {}).get("ilk11")
    if ik_:
        yan = 0 if takim == m["HomeTeam"] else 1
        adlar_ = {ad_anahtari(str(x)) for x in (ik_[yan] if yan < len(ik_) else [])}
        if adlar_:
            ilk11 = any(ad_anahtari(o.get("tam") or "") == a or ad_anahtari(o["ad"]) == a
                        or ad_anahtari(o["ad"]) in a.split() for a in adlar_)
    if ilk11 is None:
        r = min(1.0, o["ilk"] / max(1, o["mac"]))
        return r * tam + (1 - r) * yedek
    return tam if ilk11 else yedek


def oyuncu_iddaa(havuz, detay, simdi, klasor):
    """Premier Lig maçlarında İddaa'nın oyuncu gol oranlarını modelimizle karşılaştırır, kaydeder, sonuçlananları
    karneye işler. Model: oyuncunun bu sezonki xG payı × takımın bu maçtaki piyasa gol beklentisi × süresi
    (2026/27 sınaması: ilk 11'de başlayan 648 tahminde %11 dedi, %10'u gol attı)."""
    OYUNCU_IDDAA.clear()
    satir, ilk_satir, eslesmeyen = [], [], 0
    for m, _ in havuz:
        if m["Div"] != "E0":
            continue
        ayr = IDDAA_AYR.get(mac_no(m)) or {}
        g12 = {k.split("|", 2)[2]: v for k, v in ayr.items() if k.startswith("2_12|") and v and v > 1.01}
        g3 = {k.split("|", 2)[2]: v for k, v in ayr.items() if k.startswith("2_3|") and v and v > 1.01}
        bek = piyasa_beklentisi(m)
        if not g12 or not bek:
            continue
        adaylar = [(o, lam, takim) for takim, lam in zip((m["HomeTeam"], m["AwayTeam"]), bek)
                   for o in detay.oyuncu_aday.get(takim, [])]
        for ad_i, oran in g12.items():
            x = _oyuncu_bul(ad_i, adaylar)
            if not x:
                eslesmeyen += 1
                continue
            o, lam, takim = x
            hiz = lam * o["pay"] * o["sure"] / 90
            p = oyuncu_gol_p(m, o, lam, takim)
            p3 = hiz / sum(bek) * (1 - math.exp(-sum(bek)))
            o3 = g3.get(ad_i)
            OYUNCU_IDDAA[(mac_no(m), o.get("id"))] = {"o12": oran, "p": p, "o3": o3, "p3": p3}
            if oran <= 3.2 and not klasor:  # tanı: İddaa'nın favori gördüğü golcüler
                print(f"Oyuncu gol tanısı: {o['ad']} ({takim}) İddaa {oran:.2f} (≈%{100 * 0.85 / oran:.0f}), model %{100 * p:.0f}; "
                      f"takımın beklenen golü {lam:.2f}, oyuncunun xG payı {o['pay']:.2f}, maç başı süre {o['sure']:.0f} dk, "
                      f"bu sezon {o['xg']:.1f} xG, {o['gol']} gol, {o['mac']} maçın {o['ilk']}'{_bulunma(o['ilk'])} ilk 11")
            satir.append((p * oran, m, o, oran, p))
            if o3:
                ilk_satir.append((p3 * o3, m, o, o3, p3))
    # kayıt ve karne (FPL'in maç istatistiğindeki gol atan oyuncu listesiyle sonuçlanır)
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "oyuncu_kayit.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for (no_, oid), v in OYUNCU_IDDAA.items():
        m = next((mm for mm, _ in havuz if mac_no(mm) == no_), None)
        if m is None or oid is None:
            continue
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if simdi < bas:  # maç başladıktan sonraki oran sayılmaz
            kayit[f"{m['Date']}|{m['HomeTeam']}|{m['AwayTeam']}|{oid}"] = [round(v["o12"], 2), round(v["p"], 4), None]
    if not klasor and any(v[2] is None for v in kayit.values()):
        try:
            fik = json.loads(indir(FPL_FIKSTUR, klasor, 2))
            fpl = json.loads(indir(FPL, klasor, 2))
            tad = {t["id"]: FPL_AD.get(t["name"], t["name"]) for t in fpl["teams"]}
            biten = {}
            for f in fik:
                if not f.get("finished") or not f.get("kickoff_time"):
                    continue
                gun = datetime.fromisoformat(f["kickoff_time"].replace("Z", "+00:00")).astimezone(TR).strftime("%d/%m/%Y")
                golcu = {e_["element"] for st in f.get("stats") or [] if st.get("identifier") == "goals_scored"
                         for yan in ("h", "a") for e_ in st.get(yan) or []}
                biten[(gun, tad.get(f["team_h"]), tad.get(f["team_a"]))] = golcu
            for a_, v in kayit.items():
                if v[2] is None:
                    gun, ev, dep, oid = a_.split("|")
                    if (gun, ev, dep) in biten:
                        v[2] = int(int(oid) in biten[(gun, ev, dep)])
        except Exception as h:
            print(f"Oyuncu karnesi sonuçları alınamadı: {type(h).__name__}")
    sinir = (simdi - timedelta(days=200)).date()
    kayit = {a_: v for a_, v in kayit.items() if (tarih(a_.split("|")[0]) or simdi.date()) >= sinir}
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    sonuc_ = [v for v in kayit.values() if v[2] is not None]
    OYUNCU_KARNE.clear()
    if sonuc_:
        deg = [v for v in sonuc_ if v[0] * v[1] >= 1.05]
        OYUNCU_KARNE.update(n=len(sonuc_), isabet=sum(v[2] for v in sonuc_) / len(sonuc_),
                            p=statistics.mean(v[1] for v in sonuc_), don=sum(v[0] * v[2] for v in sonuc_) / len(sonuc_),
                            deg_n=len(deg), deg_don=sum(v[0] * v[2] for v in deg) / len(deg) if deg else 0)
    if not klasor:
        ad12 = IDDAA_PAZAR_ADLARI.get("2_12", "?").split(" | ")[0]
        ad3 = IDDAA_PAZAR_ADLARI.get("2_3", "?").split(" | ")[0]
        kodlar = Counter(k.split("|")[0] for v in IDDAA_AYR.values() for k in v)
        print("İddaa ayrıntı pazar adları (kod, maç-seçenek sayısı): " + "; ".join(
            f"{k} {IDDAA_PAZAR_ADLARI.get(k, '?').split(' | ')[0]} ({n})" for k, n in kodlar.most_common(80)))
        for ad_, liste in ((f"2_12 '{ad12}'", satir), (f"2_3 '{ad3}'", ilk_satir)):
            if not liste:
                print(f"Oyuncu pazarı {ad_}: Premier Lig maçında oran yok")
                continue
            ip_ = [1 / x[3] for x in liste]
            mp_ = [x[4] for x in liste]
            iliski = statistics.correlation(ip_, mp_) if len(liste) > 2 and len(set(mp_)) > 1 else float("nan")
            print(f"Oyuncu pazarı {ad_} (Premier Lig): {len(liste)} oyuncu eşleşti, {eslesmeyen} eşleşmedi; İddaa ham "
                  f"ihtimali ort. %{100 * statistics.mean(ip_):.1f}, model %{100 * statistics.mean(mp_):.1f}, ilişki {iliski:.2f}; "
                  f"model × İddaa oranı ort. {statistics.mean(x[0] for x in liste):.3f}, 1.05 üstü "
                  f"{sum(x[0] >= 1.05 for x in liste)}; en iyiler: " + " | ".join(
                      f"{m_['HomeTeam']}-{m_['AwayTeam']} {o_['ad']} ({o_['mevki']}): İddaa {od:.2f}, model %{100 * p_:.0f} → {g:.2f}"
                      for g, m_, o_, od, p_ in sorted(liste, key=lambda z: -z[0])[:6]))
        if OYUNCU_KARNE:
            k_ = OYUNCU_KARNE
            print(f"Oyuncu gol karnesi: {k_['n']} sonuçlanan, model %{100 * k_['p']:.1f} dedi, %{100 * k_['isabet']:.1f} attı; "
                  f"İddaa oranıyla 100 TL'den {100 * k_['don']:.0f}; modelin değerli dediği {k_['deg_n']} bahiste {100 * k_['deg_don']:.0f}")


def oyuncu_sekmesi(havuz, stats, detay):
    e, govde = html.escape, ""
    for m, _ in havuz:
        if m["Div"] != "E0":
            continue
        beklenti = piyasa_beklentisi(m) or beklenen_goller(stats["E0"], detay, m)
        if not beklenti:
            continue
        adaylar_ = []
        for takim, lam in zip((m["HomeTeam"], m["AwayTeam"]), beklenti):
            for o in detay.oyuncu_aday.get(takim, []):
                gol = oyuncu_gol_p(m, o, lam, takim)
                temel = f"{takim}, {o['mevki']}; {o['mac']} maçın {o['ilk']} tanesinde ilk 11."
                if o["supheli"]:
                    temel += " Oynaması şüpheli."
                io_ = OYUNCU_IDDAA.get((mac_no(m), o.get("id")), {}).get("o12")
                adaylar_.append(("gol", gol, f"{o['ad']} gol atar", io_, temel
                                 + f" Bu sezon {o['gol']} gol, {o['xg']:.1f} xG. Takımın bu maçta beklenen golü "
                                 f"{lam:.1f}." + (" Takımın ilk penaltıcısı." if o["penalti"] else "")
                                 + (f" İddaa {io_:.2f} veriyor: 100 TL'den {100 * gol * io_:.0f}"
                                    + (" (değerli)." if gol * io_ >= 1.05 else ".") if io_ else "")))
        if not adaylar_:
            continue
        no = mac_no(m)
        satirlar = ""
        for tur, baslik in (("gol", "Gol atar"),):
            satirlar += f"<p><b>{baslik}</b></p>"
            for _, p, ad, io_, neden in sorted((x for x in adaylar_ if x[0] == tur), key=lambda x: -x[1])[:6]:
                # kullanıcı sorusu (21.12): "Jackson'ın gol atar oranı İddaa'da 2.33, sitemde 3.38, ne alaka" — 3.38
                # İddaa oranı değil, bizim hesabımızın adil oranıydı; artık ikisi yan yana ve kararıyla yazılır
                karar_ = ("" if not io_ else f" · İddaa <b>{io_:.2f}</b>: " + (
                    "<span class='cip iyi'>adil oranımızdan yüksek, değerli</span>" if p * io_ >= 1.05 else
                    "<span class='cip kotu'>adil oranımızdan düşük, oynanmaz</span>" if p * io_ < 0.95 else
                    "<span class='cip orta'>adil oranımıza yakın</span>"))
                satirlar += (f"<div class='secenek' data-mac='{e(no)}' data-ad='{e(ad, quote=True)}' data-p='{p:.4f}'>"
                             f"<b>{e(ad)}</b> · tutma %{100 * p:.0f} · bizim adil oranımız {1 / p:.2f}{karar_}<br>"
                             f"<small>{e(neden)}</small><br><button onclick='oyuncuEkle(this)'>Kuponuma ekle</button></div>")
        govde += (f"<details><summary>{e(m['Date'])} {e(m['Time'])} · {e(m['HomeTeam'])} - {e(m['AwayTeam'])}"
                  f"</summary>{satirlar}</details>")
    return ("<section><h2>Premier Lig oyuncu bahisleri</h2><p><small><b>Sınama (2026/27, 6-10. haftalar, "
            "ilk 11 başlayan 648 tahmin):</b> uygulama ortalama %11 dedi, %10'u gol attı; listede gösterilen ilk "
            "sıradakilerde %23 dedi, %24'ü attı. Sarı kart tahmini sınamayı geçemediği için kaldırıldı. Bu "
            "bahisler sistemin kuponlarına girmez. İlk 11 açıklanmadıysa oyuncunun bu sezon ilk 11'e çıkma sıklığı "
            "hesaba katılır, açıklandıysa ilk 11'de mi yedekte mi olduğu. İddaa oranı bizim adil oranımızın "
            "altındaysa oynama.</small></p>"
            + (f"<p><small><b>İddaa oranıyla karne:</b> {OYUNCU_KARNE['n']} sonuçlanan oyuncu; model %"
               f"{100 * OYUNCU_KARNE['p']:.0f} dedi, %{100 * OYUNCU_KARNE['isabet']:.0f}'i gol attı; İddaa oranıyla 100 TL'den "
               f"{100 * OYUNCU_KARNE['don']:.0f}. Modelin değerli dediği {OYUNCU_KARNE['deg_n']} bahiste "
               f"{100 * OYUNCU_KARNE['deg_don']:.0f}.</small></p>" if OYUNCU_KARNE else "")
            + (govde or "<p>Şu an oyuncu verisi olan Premier Lig maçı yok.</p>") + "</section>")


# ---- Hakemlerin çok sezonluk kart eğilimi: 5 büyük lig + Süper Lig ----
TM_OYUNLAR = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/games.csv.gz"  # açık veri seti (CC0), haftalık
TM_LIG = {"E0": "GB1", "SP1": "ES1", "I1": "IT1", "D1": "L1", "F1": "FR1", "T1": "TR1"}
HAKEM_GECMIS = {"hata": [], "lig": {}, "sinama": {}}
HAKEM_TUM = {}  # lig -> {hakem anahtarı: {"ad", "n", "n_bu", "kart", "R"}}
HAKEM_ESLE = {}  # lig -> {yazım: hakem anahtarı}


def _saklanan_indir(url, ad, sure, zaman_asimi=60):
    """Veri klasöründe saklanan indirme: 'sure' saniyeden yeniyse yeniden indirilmez; indirilemezse eskisi kullanılır."""
    dosya = veri_klasoru() / ad
    if dosya.exists() and time.time() - dosya.stat().st_mtime < sure:
        return dosya.read_bytes()
    try:
        istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
            v = r.read()
        try:
            dosya.write_bytes(v)
        except Exception:
            pass
        return v
    except Exception:
        if dosya.exists():
            return dosya.read_bytes()
        raise


def _iddaa_karti(r):
    """Maç satırından İddaa kuralıyla toplam kart (sarı 1, kırmızı 2); veri yoksa None."""
    v = [sayi(r.get(c)) for c in ("HY", "AY", "HR", "AR")] if r else [None]
    return None if None in v else v[0] + v[1] + 2 * (v[2] + v[3])


def hakem_gecmisi_kur(kod, klasor):
    """Son 4 sezonda 6 ligin maç-hakem kayıtları; kart bizim maç verimizden (football-data.co.uk, İddaa sayımı).
    İngiltere'de hakem adı bu verinin içinde; öteki 5 lig için açık veri setindeki maç-hakem listesi tarih ve takım
    adlarıyla eşlenir. lig -> [(tarih, ev, dep, hakem, kart, kaç sezon önce)]."""
    if klasor:
        return {}
    yil = 2000 + int(kod[:2])
    on = veri_klasoru() / "hakem_gecmis_v1.json"
    try:
        s_ = json.loads(on.read_text(encoding="utf-8"))
        if s_.get("yil") == yil and time.time() - s_.get("zaman", 0) < 6 * 86400:
            HAKEM_GECMIS["lig"] = s_.get("tani") or {}
            return {l: [(date.fromisoformat(g), e, d, h, k_, i) for g, e, d, h, k_, i in v] for l, v in s_["lig"].items()}
    except Exception:
        pass
    tm, tm_tamam = {}, False
    try:
        metin = gzip.decompress(_saklanan_indir(TM_OYUNLAR, "tm_games.csv.gz", 6 * 86400, 120)).decode("utf-8", "replace")
        ters = {v: l for l, v in TM_LIG.items()}
        for x in csv.DictReader(io.StringIO(metin)):
            l, ad = ters.get(x.get("competition_id")), (x.get("referee") or "").strip()
            if not l or l == "E0" or not ad:
                continue
            try:
                s, g = int(x.get("season") or 0), date.fromisoformat((x.get("date") or "")[:10])
            except ValueError:
                continue
            if yil - 4 <= s < yil:
                tm.setdefault((l, s), []).append((g, x.get("home_club_name") or "", x.get("away_club_name") or "", ad))
        tm_tamam = bool(tm)
    except Exception as h:
        HAKEM_GECMIS["hata"].append(f"açık veri seti: {str(h)[:100]}")
    cikti, tani = {}, {}
    for l in TM_LIG:
        for i in range(1, 5):
            s = yil - i
            s_kod = f"{s % 100:02d}{(s + 1) % 100:02d}"
            try:
                rs = _csv_coz(_saklanan_indir(f"{FDCO}/mmz4281/{s_kod}/{l}.csv", f"fdco_{l}_{s_kod}.csv", 300 * 86400))
            except Exception as h:
                HAKEM_GECMIS["hata"].append(f"{l} {s_kod}: {str(h)[:60]}")
                continue
            if l == "E0":
                n_ = 0
                for r in rs:
                    g, k_, ad = tarih(r.get("Date")), _iddaa_karti(r), (r.get("Referee") or "").strip()
                    if g and k_ is not None and ad:
                        cikti.setdefault(l, []).append((g, r["HomeTeam"], r["AwayTeam"], ad, k_, i))
                        n_ += 1
                tani.setdefault(l, {})[s_kod] = [n_, len(rs)]
                continue
            gun = {}
            for r in rs:
                if tarih(r.get("Date")):
                    gun.setdefault(tarih(r["Date"]), []).append(r)
            al = lambda r: (tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"])
            n_tm = n_es = 0
            for g, ev, dep, ad in tm.get((l, s), []):
                n_tm += 1
                r = _mac_bul([r for d in (-1, 0, 1) for r in gun.get(g + timedelta(days=d), [])], ev, dep, g, al)
                k_ = _iddaa_karti(r)
                if k_ is not None:
                    n_es += 1
                    cikti.setdefault(l, []).append((tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"], ad, k_, i))
            tani.setdefault(l, {})[s_kod] = [n_es, n_tm]
    HAKEM_GECMIS["lig"] = tani
    if tm_tamam:
        try:
            on.write_text(json.dumps({"yil": yil, "zaman": time.time(), "tani": tani, "lig": {
                l: [(g.isoformat(), e, d, h, k_, i) for g, e, d, h, k_, i in v] for l, v in cikti.items()}},
                ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    return cikti


def _hakem_sozcuk(ad):
    s = unicodedata.normalize("NFKD", str(ad).translate(_ELO_HARF).replace("ı", "i").replace("İ", "I"))
    return re.findall(r"[a-z]+", s.encode("ascii", "ignore").decode().lower())


def _hakem_birlestir(adlar):
    """Aynı hakemin farklı kaynaklardaki yazımları (“M Oliver” / “Michael Oliver”, “Jesús Gil Manzano” / “Jesús Gil”)
    tek anahtara: önce baş harf + soyadı; tutmazsa adı aynı ve soyadlarından biri ortak tek aday."""
    anahtar = {a: hakem_anahtari(a) for a in adlar}
    kume = {}
    for a, k_ in anahtar.items():
        kume.setdefault(k_, []).append(a)
    tam = {k_: _hakem_sozcuk(v[0]) for k_, v in kume.items()}
    birles = {}
    for k_, w in tam.items():
        if len(w) < 2:
            continue
        # yalnız daha uzun (daha tam) yazıma bağlanır: kısa yazımın bütün sözcükleri uzun yazımda olmalı
        aday = [k2 for k2, w2 in tam.items() if k2 != k_ and len(w2) > len(w) and w2[0] == w[0] and set(w) <= set(w2)]
        if len(aday) == 1:
            birles[k_] = aday[0]
    return {a: birles.get(k_, k_) for a, k_ in anahtar.items()}


def _hakem_uydur(v, agirlik):
    """v: [(maç kartı, sezon farkı, ev, dep, hakem anahtarı)]. Kart = lig-sezon ortalaması x ev takımı x deplasman
    takımı x hakem (Poisson). Takım çarpanı sezona özgü; hakem çarpanı bütün sezonlardan, yakın sezon daha ağır.
    Az maçta 1'e çekilir (hakemde 15, takımda 6 maçlık ön değer). (hakem çarpanları, takım çarpanları, sezon ortalaması)"""
    mu = {}
    for k_, s, _, _, _ in v:
        mu.setdefault(s, []).append(k_)
    mu = {s: sum(x) / len(x) for s, x in mu.items()}
    mo = statistics.mean(mu.values())
    T, R = {}, {}
    for _ in range(15):
        pay, payda = {}, {}
        for k_, s, e, d, h in v:
            w = agirlik(s)
            pay[h] = pay.get(h, 0.0) + w * k_
            payda[h] = payda.get(h, 0.0) + w * mu[s] * T.get((s, e), 1.0) * T.get((s, d), 1.0)
        R = {h: (pay[h] + HAKEM_ON * mo) / (payda[h] + HAKEM_ON * mo) for h in pay}
        ort = sum(R[h] for _, _, _, _, h in v) / len(v)  # maç ağırlıklı ortalama hakem = 1
        R = {h: r / ort for h, r in R.items()}
        pay, payda = {}, {}
        for k_, s, e, d, h in v:
            for t, o in ((e, d), (d, e)):
                pay[(s, t)] = pay.get((s, t), 0.0) + k_
                payda[(s, t)] = payda.get((s, t), 0.0) + mu[s] * T.get((s, o), 1.0) * R[h]
        T = {a: (pay[a] + 6 * mo) / (payda[a] + 6 * mo) for a in pay}
        for s in mu:  # her sezonda takım çarpanlarının ortalaması 1; seviye sezon ortalamasında kalır
            ts = [x for a, x in T.items() if a[0] == s]
            if ts:
                o_ = sum(ts) / len(ts)
                T.update({a: x / o_ for a, x in T.items() if a[0] == s})
        yeni = {}
        for k_, s, e, d, h in v:
            q = yeni.setdefault(s, [0.0, 0.0])
            q[0] += k_
            q[1] += T.get((s, e), 1.0) * T.get((s, d), 1.0) * R[h]
        mu = {s: q[0] / q[1] for s, q in yeni.items()}
    return R, T, mu


def hakem_gecmisi_uygula(gelecek, ham, kod, klasor):
    """6 ligde her hakemin takımlara göre düzeltilmiş kart çarpanı (son 4 sezon + bu sezon). Sınama: geçmiş sezonlardan
    çıkan çarpan bu sezonun maçlarında kartı lig + takım ortalamasından iyi tahmin ediyor mu (Poisson log-olabilirlik).
    İyileştiren ligde (ya da az maçta genel toplam iyileştiriyorsa) çarpan kart tahminine katılır."""
    HAKEM_TUM.clear()
    HAKEM_ESLE.clear()
    HAKEM_GECMIS.update(hata=[], sinama={})
    gecmis = hakem_gecmisi_kur(kod, klasor)
    if not gecmis:
        return 0
    kayit = HAKEM_BILGI.get("kayit") or {}
    bu = {}
    for l in TM_LIG:
        v_ = []
        rs = ham.get(l) or []
        gun = {}
        for r in rs:
            if tarih(r.get("Date")):
                gun.setdefault(tarih(r["Date"]), []).append(r)
        al = lambda r: (tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"])
        for x in kayit.get(l) or []:
            if not x.get("oynandi") or not x.get("tarih"):
                continue
            r = _mac_bul([r for d in (-1, 0, 1) for r in gun.get(x["tarih"] + timedelta(days=d), [])], x["ev"], x["dep"],
                         x["tarih"], al)
            k_ = _iddaa_karti(r)
            if k_ is not None:
                v_.append((tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"], x["hakem"], k_, 0))
        if v_:
            bu[l] = v_
    agirlik = lambda s: {0: 1.0, 1: 0.85, 2: 0.7, 3: 0.55, 4: 0.4}.get(s, 0.3)
    toplam = [0.0, 0]
    for l in TM_LIG:
        v = list(gecmis.get(l, [])) + list(bu.get(l, []))
        if len(v) < 150:
            continue
        es = _hakem_birlestir({x[3] for x in v} | {m["hakem"] for m in gelecek if m["Div"] == l and m.get("hakem")})
        HAKEM_ESLE[l] = es
        sat = [(x[4], x[5], x[1], x[2], es[x[3]]) for x in v]
        # sınama: geçmiş sezonların hakem çarpanı bu sezonun maçlarında
        gec_ = [z for z in sat if z[1] >= 1]
        bu_ = [z for z in sat if z[1] == 0]
        if len(gec_) >= 150 and len(bu_) >= 20:
            R0, _, _ = _hakem_uydur(gec_, agirlik)
            _, T1, mu1 = _hakem_uydur([(k_, s, e, d, "-") for k_, s, e, d, h in bu_], agirlik)
            f_ = 0.0
            for k_, s, e, d, h in bu_:
                b0 = mu1[0] * T1.get((0, e), 1.0) * T1.get((0, d), 1.0)
                b1 = b0 * R0.get(h, 1.0)
                f_ += k_ * math.log(b1 / b0) - (b1 - b0)
            HAKEM_GECMIS["sinama"][l] = (f_, len(bu_))
            toplam[0] += f_
            toplam[1] += len(bu_)
        R, _, mu = _hakem_uydur(sat, agirlik)
        ad_ = {}
        for x in sorted(v, key=lambda x: x[0]):  # en tam (en çok sözcüklü) yazım, eşitse en yeni
            if len(_hakem_sozcuk(x[3])) >= len(_hakem_sozcuk(ad_.get(es[x[3]], ""))):
                ad_[es[x[3]]] = x[3]
        say, kart_, say_bu = Counter(), Counter(), Counter()
        for k_, s, e, d, h in sat:
            say[h] += 1
            kart_[h] += k_
            say_bu[h] += s == 0
        HAKEM_TUM[l] = {h: {"ad": ad_.get(h, h), "n": say[h], "n_bu": say_bu[h], "kart": kart_[h] / say[h], "R": R[h],
                            "lig": statistics.mean(mu.values())} for h in say}
    genel_iyi = toplam[1] < 30 or toplam[0] >= 0
    n_ = 0
    for m in gelecek:
        l, ad = m["Div"], m.get("hakem")
        if l not in HAKEM_TUM or not ad:
            continue
        x = HAKEM_TUM[l].get(HAKEM_ESLE.get(l, {}).get(ad) or hakem_anahtari(ad))
        if not x:
            continue
        n_ += 1
        f_, nn = HAKEM_GECMIS["sinama"].get(l, (0.0, 0))
        uygun = (f_ >= 0) if nn >= 30 else genel_iyi
        m["hakem_egilim"] = x["R"]
        yazi = (f"Son 4 sezon ve bu sezon {x['n']} maçında maç başı {x['kart']:.1f} kart (İddaa sayımı, ligde "
                f"{x['lig']:.1f}); takımlara göre düzeltilmiş eğilimi %{(x['R'] - 1) * 100:+.0f}.")
        if uygun:
            m["hakem_carpan"] = x["R"]
            yazi += " Kart tahminine katıldı."
        else:
            m.pop("hakem_carpan", None)
            yazi += " Bu ligde geçmiş sezonların hakem eğilimi bu sezon tahmini iyileştirmediği için yüzdeye katılmadı."
        m.setdefault("hakem_not", []).append(yazi)
    return n_


def hakem_tablolari_html():
    """6 ligin hakemleri: maç sayısı, maç başı kart, takımlara göre düzeltilmiş eğilim (son 4 sezon + bu sezon)."""
    e = html.escape
    if not HAKEM_TUM:
        return ""
    parca = []
    for l in ("T1", "E0", "SP1", "I1", "D1", "F1"):
        v = HAKEM_TUM.get(l)
        if not v:
            continue
        sat = sorted((x for x in v.values() if x["n"] >= 10 or x["n_bu"] >= 3), key=lambda x: -x["R"])
        if not sat:
            continue
        f_, nn = HAKEM_GECMIS["sinama"].get(l, (0.0, 0))
        sin_ = (f" Sınama: geçmiş sezonların hakem eğilimi bu sezonun {nn} maçında kart tahminini "
                f"{'iyileştirdi' if f_ >= 0 else 'iyileştirmedi'}." if nn >= 30 else "")
        parca.append(f"<details{' open' if l == 'T1' else ''}><summary>{e(LIGLER.get(l, l))} ({len(sat)} hakem)</summary>"
                     f"<p><small>Ligde maç başı {statistics.mean(x['lig'] for x in v.values()):.1f} kart (sarı 1, kırmızı 2).{sin_}</small></p>"
                     "<div style='overflow-x:auto'><table><tr><th>Hakem</th><th>Maç</th><th>Bu sezon</th><th>Maç başı kart</th>"
                     "<th>Eğilim (takımlara göre)</th></tr>"
                     + "".join(f"<tr><td>{e(x['ad'])}</td><td>{x['n']}</td><td>{x['n_bu']}</td><td>{x['kart']:.1f}</td>"
                               f"<td>{hakem_yonu(x['R'])}</td></tr>" for x in sat) + "</table></div></details>")
    if not parca:
        return ""
    return ("<section><h2>Hakemlerin kart eğilimi (6 lig)</h2><p><small>Son 4 sezon ve bu sezon, hakemin yönettiği maçlardaki "
            "kartlardan. <b>Eğilim</b>, maçtaki takımların kart alışkanlığı ayıklandıktan sonra kalan hakem etkisidir; az maç "
            "yöneten hakemde küçük tutulur, yakın sezonlar daha ağır sayılır.</small></p>" + "".join(parca) + "</section>")


# ---- Eksik oyuncunun mevkiye göre etkisi (sınama): stoper → yenen gol, orta saha → isabetli şut, santrafor → atılan gol ----
TM_VERI = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/"
EKSIK_LIG = {"E0": "GB1", "SP1": "ES1", "I1": "IT1", "D1": "L1", "F1": "FR1", "T1": "TR1", "N1": "NL1", "P1": "PO1",
             "B1": "BE1", "SC0": "SC1", "G1": "GR1"}
EKSIK_GRUP = {"Goalkeeper": "kaleci", "Centre-Back": "stoper", "Left-Back": "bek", "Right-Back": "bek",
              "Defensive Midfield": "ön libero", "Central Midfield": "merkez orta saha", "Attacking Midfield": "10 numara",
              "Left Midfield": "kanat", "Right Midfield": "kanat", "Left Winger": "kanat", "Right Winger": "kanat",
              "Centre-Forward": "santrafor", "Second Striker": "santrafor"}
EKSIK_SIRA = ("kaleci", "stoper", "bek", "ön libero", "merkez orta saha", "10 numara", "kanat", "santrafor")
EKSIK_KABA = {"kaleci": "G", "stoper": "D", "bek": "D", "ön libero": "M", "merkez orta saha": "M", "10 numara": "M",
              "kanat": "F", "santrafor": "F"}
EKSIK_ETKI = {}  # sınama sonucu (eksik_sinama_v1.json)


def _poisson_bag(X, y, ofset, ceza=1e-4):
    """Ofsetli Poisson bağlanımı (Newton). Dönüş: (katsayılar, standart hatalar; aşırı yayılıma göre düzeltilmiş)."""
    d = len(X[0])
    w = [0.0] * d
    H = None
    for _ in range(30):
        g = [0.0] * d
        H = [[0.0] * d for _ in range(d)]
        for x, t, o in zip(X, y, ofset):
            mu = math.exp(max(-30, min(30, o + sum(a * b for a, b in zip(w, x)))))
            e = mu - t
            for i in range(d):
                if x[i]:
                    g[i] += e * x[i]
                    xi = mu * x[i]
                    Hi = H[i]
                    for j in range(i, d):
                        if x[j]:
                            Hi[j] += xi * x[j]
        for i in range(d):
            g[i] += ceza * w[i]
            for j in range(i, d):
                H[j][i] = H[i][j]
            H[i][i] += ceza
        A = [H[i][:] + [g[i]] for i in range(d)]
        for i in range(d):
            piv = max(range(i, d), key=lambda r: abs(A[r][i]))
            A[i], A[piv] = A[piv], A[i]
            if abs(A[i][i]) < 1e-12:
                return w, [float("nan")] * d
            for r in range(d):
                if r != i:
                    f = A[r][i] / A[i][i]
                    for c in range(i, d + 1):
                        A[r][c] -= f * A[i][c]
        adim = [A[i][d] / A[i][i] for i in range(d)]
        w = [a - b for a, b in zip(w, adim)]
        if sum(abs(a) for a in adim) < 1e-9:
            break
    # aşırı yayılım (Pearson) ve ters bilgi matrisi
    pear, n = 0.0, len(y)
    for x, t, o in zip(X, y, ofset):
        mu = math.exp(max(-30, min(30, o + sum(a * b for a, b in zip(w, x)))))
        pear += (t - mu) ** 2 / mu
    phi = max(1.0, pear / max(1, n - d))
    B = [H[i][:] + [1.0 if j == i else 0.0 for j in range(d)] for i in range(d)]
    for i in range(d):
        piv = max(range(i, d), key=lambda r: abs(B[r][i]))
        B[i], B[piv] = B[piv], B[i]
        p = B[i][i]
        B[i] = [v / p for v in B[i]]
        for r in range(d):
            if r != i:
                f = B[r][i]
                B[r] = [a - f * b for a, b in zip(B[r], B[i])]
    se = [math.sqrt(max(0.0, B[i][d + i]) * phi) for i in range(d)]
    return w, se


def _guc_uydur(maclar, on=2.0):
    """Sezonun takım gücü: ev ve deplasman ortalaması x hücum x rakip savunma (Poisson, az maçta 1'e çekilir)."""
    mh = statistics.mean(m[2] for m in maclar) or 1e-6
    ma = statistics.mean(m[3] for m in maclar) or 1e-6
    A, D = {}, {}
    for _ in range(25):
        pay, payda = {}, {}
        for e, d, h, a in maclar:
            pay[e] = pay.get(e, 0) + h
            payda[e] = payda.get(e, 0) + mh * D.get(d, 1)
            pay[d] = pay.get(d, 0) + a
            payda[d] = payda.get(d, 0) + ma * D.get(e, 1)
        o_ = (mh + ma) / 2
        A = {t: (pay[t] + on * o_) / (payda[t] + on * o_) for t in pay}
        ort = statistics.mean(A.values())
        A = {t: v / ort for t, v in A.items()}
        pay, payda = {}, {}
        for e, d, h, a in maclar:
            pay[d] = pay.get(d, 0) + h
            payda[d] = payda.get(d, 0) + mh * A.get(e, 1)
            pay[e] = pay.get(e, 0) + a
            payda[e] = payda.get(e, 0) + ma * A.get(d, 1)
        D = {t: (pay[t] + on * o_) / (payda[t] + on * o_) for t in pay}
        ort = statistics.mean(D.values())
        D = {t: v / ort for t, v in D.items()}
    return A, D, mh, ma


def _piyasa_lambda(ph, pa, pu):
    """Kapanış oranlarından iki takımın gol beklentisi: toplam, 2.5 üst ihtimaline; pay, ev kazanır ihtimaline uydurulur."""
    def p_ust(t):
        q = math.exp(-t)
        return 1 - q * (1 + t + t * t / 2)
    a, b = 0.3, 7.0
    for _ in range(40):
        c = (a + b) / 2
        if p_ust(c) < pu:
            a = c
        else:
            b = c
    tau = (a + b) / 2

    def p_ev(s):
        l1, l2 = s * tau, (1 - s) * tau
        f1 = [math.exp(-l1)]
        f2 = [math.exp(-l2)]
        for i in range(1, 11):
            f1.append(f1[-1] * l1 / i)
            f2.append(f2[-1] * l2 / i)
        return sum(f1[i] * f2[j] for i in range(11) for j in range(i))
    a, b = 0.03, 0.97
    for _ in range(30):
        c = (a + b) / 2
        if p_ev(c) < ph:
            a = c
        else:
            b = c
    s = (a + b) / 2
    return s * tau, (1 - s) * tau


def eksik_sinama(kod, klasor=None):
    """Kullanıcının sorusu: stoper eksikse takım daha çok gol yer mi, orta saha eksikse isabetli şut azalır mı, santrafor
    eksikse gol azalır mı? 11 lig, 5 sezon. Açık veri setindeki (CC0) ilk 11'ler ve maç kadrolarıyla her takımın düzenli
    oyuncuları (o güne kadarki lig maçlarının %60'ında ilk 11, en az 6 maç sonra) ve mevkileri çıkarılır; maçta ilk 11'de
    olmayan düzenli oyuncu mevkisine göre sayılır (ayrıca: maç kadrosunda hiç yok = sakat/cezalı benzeri). Sonuçlar bizim
    maç verimizden (gol, isabetli şut, kapanış oranları). Taban: takımların sezon gücü (ev/deplasman, hücum/savunma) ve
    ayrıca kapanış oranları (piyasa eksikleri zaten fiyatlıyor mu). Ofsetli Poisson bağlanımı: her mevkide bir eksik
    oyuncunun çarpanı ve z değeri."""
    if klasor:
        return {}
    yol = veri_klasoru() / "eksik_sinama_v1.json"
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except Exception:
        pass
    t0 = time.time()
    yil = 2000 + int(kod[:2])
    sezonlar = set(range(yil - 5, yil))
    tm_lig = {v: l for l, v in EKSIK_LIG.items()}
    oyun = {}
    metin = gzip.decompress(_saklanan_indir(TM_OYUNLAR, "tm_games.csv.gz", 6 * 86400, 120)).decode("utf-8", "replace")
    for x in csv.DictReader(io.StringIO(metin)):
        l = tm_lig.get(x.get("competition_id"))
        if not l:
            continue
        try:
            s, g = int(x.get("season") or 0), date.fromisoformat((x.get("date") or "")[:10])
        except ValueError:
            continue
        if s in sezonlar:
            oyun[x["game_id"]] = (l, s, g, x.get("home_club_id"), x.get("away_club_id"), x.get("home_club_name") or "",
                                  x.get("away_club_name") or "")
    del metin

    def akis(ad):
        istek = urllib.request.Request(TM_VERI + ad, headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
        with urllib.request.urlopen(istek, timeout=300) as r:
            veri = r.read()
        return csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(veri)), encoding="utf-8", errors="replace"))
    kadro = {}
    for x in akis("game_lineups.csv.gz"):
        gid = x.get("game_id")
        if gid in oyun:
            d_ = kadro.setdefault((gid, x.get("club_id")), {"ilk": [], "yedek": set()})
            if (x.get("type") or "").startswith("starting"):
                d_["ilk"].append((x.get("player_id"), EKSIK_GRUP.get((x.get("position") or "").strip(), "")))
            else:
                d_["yedek"].add(x.get("player_id"))
    katki = {}
    for x in akis("appearances.csv.gz"):
        gid = x.get("game_id")
        if gid in oyun:
            try:
                c = int(float(x.get("goals") or 0)) + int(float(x.get("assists") or 0))
            except ValueError:
                c = 0
            if c:
                katki[(gid, x.get("player_id"))] = c
    t1 = time.time()
    # sonuçlar: bizim maç verimiz (football-data.co.uk) ile tarih ve takım adlarından eşleme
    sonuc = {}
    lig_sezon = {}
    for gid, (l, s, g, *_r) in oyun.items():
        lig_sezon.setdefault((l, s), []).append(gid)
    for (l, s), gl in lig_sezon.items():
        s_kod = f"{s % 100:02d}{(s + 1) % 100:02d}"
        try:
            rs = _csv_coz(_saklanan_indir(f"{FDCO}/mmz4281/{s_kod}/{l}.csv", f"fdco_{l}_{s_kod}.csv", 300 * 86400))
        except Exception:
            continue
        gun = {}
        for r in rs:
            if tarih(r.get("Date")):
                gun.setdefault(tarih(r["Date"]), []).append(r)
        al = lambda r: (tarih(r["Date"]), r["HomeTeam"], r["AwayTeam"])
        for gid in gl:
            _, _, g, _, _, ev_ad, dep_ad = oyun[gid]
            r = _mac_bul([r for d in (-1, 0, 1) for r in gun.get(g + timedelta(days=d), [])], ev_ad, dep_ad, g, al)
            if not r:
                continue
            v = [sayi(r.get(c)) for c in ("FTHG", "FTAG", "HST", "AST")]
            if None in v[:2]:
                continue
            oran = [sayi(r.get(c)) for c in ("PSCH", "PSCD", "PSCA")]
            if not all(oran):
                oran = [sayi(r.get(c)) for c in ("AvgCH", "AvgCD", "AvgCA")]
            ou = [sayi(r.get(c)) for c in ("PC>2.5", "PC<2.5")]
            if not all(ou):
                ou = [sayi(r.get(c)) for c in ("AvgC>2.5", "AvgC<2.5")]
            pl = None
            if all(oran) and all(ou) and min(oran + ou) > 1:
                p_ = arindir(oran)
                pu = arindir(ou)[0]
                try:
                    pl = _piyasa_lambda(p_[0], p_[2], pu)
                except (ValueError, OverflowError):
                    pl = None
            sonuc[gid] = (v, pl)
    # takım gücü tabanı (gol ve isabetli şut), lig-sezon başına
    taban = {}
    for (l, s), gl in lig_sezon.items():
        mg = [(oyun[g][3], oyun[g][4], sonuc[g][0][0], sonuc[g][0][1]) for g in gl if g in sonuc]
        ms = [(oyun[g][3], oyun[g][4], sonuc[g][0][2], sonuc[g][0][3]) for g in gl if g in sonuc and None not in sonuc[g][0][2:]]
        if len(mg) >= 100:
            taban[(l, s, "gol")] = _guc_uydur(mg)
        if len(ms) >= 100:
            taban[(l, s, "sut")] = _guc_uydur(ms)
    # zaman sırasıyla düzenli oyuncular ve o maçtaki eksikleri
    satir = []
    for (l, s), gl in lig_sezon.items():
        gl.sort(key=lambda g: (oyun[g][2], g))
        durum = {}
        for gid in gl:
            _, _, g, ev, dep, _, _ = oyun[gid]
            for kulup, rakip, ev_mi in ((ev, dep, True), (dep, ev, False)):
                k_ = kadro.get((gid, kulup))
                if not k_ or len(k_["ilk"]) < 10:
                    continue
                st = durum.setdefault(kulup, {"n": 0, "bas": Counter(), "poz": {}, "katki": Counter(), "ga": 0})
                if st["n"] >= 6 and gid in sonuc and (l, s, "gol") in taban:
                    ilk = {pid for pid, _ in k_["ilk"]}
                    xi, yok, hp = Counter(), Counter(), 0.0
                    for pid, b in st["bas"].items():
                        if b / st["n"] < 0.6 or pid in ilk:
                            continue
                        grup = st["poz"][pid].most_common(1)[0][0]
                        if not grup:
                            continue
                        xi[grup] += 1
                        if pid not in k_["yedek"]:
                            yok[grup] += 1
                        if st["ga"] > 0:
                            hp += st["katki"][pid] / st["ga"]
                    (hg, ag, hs, as_), pl = sonuc[gid]
                    A, D, mh, ma = taban[(l, s, "gol")]
                    gf, ga = (hg, ag) if ev_mi else (ag, hg)
                    b_gf = (mh if ev_mi else ma) * A.get(kulup, 1) * D.get(rakip, 1)
                    b_ga = (ma if ev_mi else mh) * A.get(rakip, 1) * D.get(kulup, 1)
                    sut = None
                    if (l, s, "sut") in taban and hs is not None and as_ is not None:
                        A2, D2, mh2, ma2 = taban[(l, s, "sut")]
                        sut = ((hs, as_) if ev_mi else (as_, hs),
                               (mh2 if ev_mi else ma2) * A2.get(kulup, 1) * D2.get(rakip, 1),
                               (ma2 if ev_mi else mh2) * A2.get(rakip, 1) * D2.get(kulup, 1))
                    p_gf = p_ga = None
                    if pl:
                        p_gf, p_ga = (pl[0], pl[1]) if ev_mi else (pl[1], pl[0])
                    satir.append(([xi[a] for a in EKSIK_SIRA], [yok[a] for a in EKSIK_SIRA], hp, gf, ga, b_gf, b_ga,
                                  sut, p_gf, p_ga, l))
                st["n"] += 1
                for pid, grup in k_["ilk"]:
                    st["bas"][pid] += 1
                    st["poz"].setdefault(pid, Counter())[grup] += 1
                for pid in {p for p, _ in k_["ilk"]} | k_["yedek"]:
                    c = katki.get((gid, pid))
                    if c:
                        st["katki"][pid] += c
                        st["ga"] += c
    sonuc_ = {"mac": len(sonuc), "oyun": len(oyun), "satir": len(satir), "sure": round(time.time() - t0),
              "indirme": round(t1 - t0), "sik": {}}
    for i, a in enumerate(EKSIK_SIRA):
        sonuc_["sik"][a] = [sum(1 for z in satir if z[0][i]), sum(1 for z in satir if z[1][i])]

    def bag(ad, secim, X_, y_, o_):
        if len(X_) < 500:
            return
        w, se = _poisson_bag(X_, y_, o_)
        sonuc_[ad] = {secim[i]: [round(math.exp(w[i + 1]), 3), round(w[i + 1] / se[i + 1], 1) if se[i + 1] else None]
                      for i in range(len(secim))}
        sonuc_[ad]["_n"] = len(X_)
        sonuc_[ad]["_sabit"] = round(math.exp(w[0]), 3)
    for tur, alan in (("ilk11", 0), ("kadroda_yok", 1)):
        X_ = [[1.0] + [float(v) for v in z[alan]] for z in satir]
        bag(f"{tur}|atılan gol|güç", EKSIK_SIRA, X_, [z[3] for z in satir], [math.log(max(1e-6, z[5])) for z in satir])
        bag(f"{tur}|yenen gol|güç", EKSIK_SIRA, X_, [z[4] for z in satir], [math.log(max(1e-6, z[6])) for z in satir])
        ss = [(x, z) for x, z in zip(X_, satir) if z[7]]
        bag(f"{tur}|isabetli şut|güç", EKSIK_SIRA, [x for x, _ in ss], [z[7][0][0] for _, z in ss],
            [math.log(max(1e-6, z[7][1])) for _, z in ss])
        bag(f"{tur}|rakibin isabetli şutu|güç", EKSIK_SIRA, [x for x, _ in ss], [z[7][0][1] for _, z in ss],
            [math.log(max(1e-6, z[7][2])) for _, z in ss])
        pp = [(x, z) for x, z in zip(X_, satir) if z[8]]
        bag(f"{tur}|atılan gol|piyasa", EKSIK_SIRA, [x for x, _ in pp], [z[3] for _, z in pp],
            [math.log(max(1e-6, z[8])) for _, z in pp])
        bag(f"{tur}|yenen gol|piyasa", EKSIK_SIRA, [x for x, _ in pp], [z[4] for _, z in pp],
            [math.log(max(1e-6, z[9])) for _, z in pp])
        # ESPN'in kaba mevkileriyle (canlıda kullanılacak): kaleci, defans, orta saha, forvet
        kaba = ("G", "D", "M", "F")
        Xk = [[1.0] + [float(sum(v for a, v in zip(EKSIK_SIRA, z[alan]) if EKSIK_KABA[a] == kb)) for kb in kaba] for z in satir]
        bag(f"{tur}|kaba|atılan gol|güç", kaba, Xk, [z[3] for z in satir], [math.log(max(1e-6, z[5])) for z in satir])
        bag(f"{tur}|kaba|yenen gol|güç", kaba, Xk, [z[4] for z in satir], [math.log(max(1e-6, z[6])) for z in satir])
        bag(f"{tur}|kaba|isabetli şut|güç", kaba, [x for x, z in zip(Xk, satir) if z[7]], [z[7][0][0] for z in satir if z[7]],
            [math.log(max(1e-6, z[7][1])) for z in satir if z[7]])
    # gol katkısı payı: eksik oyuncuların takımın gol+asistindeki payı (100% pay başına çarpan)
    X_ = [[1.0, z[2]] for z in satir]
    bag("katki|atılan gol|güç", ("gol+asist payı",), X_, [z[3] for z in satir], [math.log(max(1e-6, z[5])) for z in satir])
    pp = [z for z in satir if z[8]]
    bag("katki|atılan gol|piyasa", ("gol+asist payı",), [[1.0, z[2]] for z in pp], [z[3] for z in pp],
        [math.log(max(1e-6, z[8])) for z in pp])
    try:
        yol.write_text(json.dumps(sonuc_, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return sonuc_


PENALTI_DONUSUM = 0.78  # verilen penaltının gole dönme oranı (büyük liglerde yaklaşık)
PENALTI_MODEL = {}  # penalti_sinama'nın sakladığı güncel lig oranları, takım ve hakem çarpanları


def penalti_sinama(kod, klasor=None):
    """İddaa'nın "penaltı olur mu" pazarı (2_802) maçtan maça neredeyse aynı fiyatlı (ima edilen ihtimal ~%27, yayılım
    1.5 puan). Penaltı ihtimali lige, takımlara ve hakeme göre değişiyorsa açık olabilir. 11 lig, 5 sezon: açık veri
    setinde (CC0) penaltıdan gelen goller, maçın hakemi ve takımlar. Kaçan penaltılar veride yok: bu yüzden sınamada
    "penaltı oldu" sonucu temkinli sayılır (kaçanlar kaybedilmiş sayılır). Her maç yalnız o güne kadarki veriyle
    tahmin edilir: lig oranı (ev/deplasman) x penaltı kazanan takım x penaltı veren rakip x hakem (az veride 1'e
    çekilir, sezon geçişinde eski veri azaltılır)."""
    if klasor:
        return {}
    yol = veri_klasoru() / "penalti_sinama_v1.json"
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except Exception:
        pass
    t0 = time.time()
    yil = 2000 + int(kod[:2])
    tm_lig = {v: l for l, v in EKSIK_LIG.items()}
    oyun = {}
    metin = gzip.decompress(_saklanan_indir(TM_OYUNLAR, "tm_games.csv.gz", 6 * 86400, 120)).decode("utf-8", "replace")
    for x in csv.DictReader(io.StringIO(metin)):
        l = tm_lig.get(x.get("competition_id"))
        if not l:
            continue
        try:
            s, g = int(x.get("season") or 0), date.fromisoformat((x.get("date") or "")[:10])
        except ValueError:
            continue
        if yil - 5 <= s < yil and x.get("home_club_goals") not in (None, ""):
            oyun[x["game_id"]] = (l, s, g, x.get("home_club_id"), x.get("away_club_id"), x.get("home_club_name") or "",
                                  x.get("away_club_name") or "", (x.get("referee") or "").strip())
    del metin
    istek = urllib.request.Request(TM_VERI + "game_events.csv.gz", headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
    with urllib.request.urlopen(istek, timeout=300) as r:
        veri = r.read()
    pen, olayli = Counter(), set()
    for x in csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(veri)), encoding="utf-8", errors="replace")):
        gid = x.get("game_id")
        if gid not in oyun:
            continue
        olayli.add(gid)
        if x.get("type") == "Goals" and "penalty" in (x.get("description") or "").lower():
            pen[(gid, x.get("club_id"))] += 1
    del veri
    sira = sorted((g for g in oyun if g in olayli), key=lambda g: (oyun[g][2], g))
    # durum: lig oranı [ev pen, dep pen, maç], takım kazanma/verme [gözlenen, beklenen], hakem [gözlenen, beklenen]
    lig_d, kaz, ver, hak = {}, {}, {}, {}
    sezon_son = {}
    satir = []
    KT, KH = 4.0, 6.0  # ön değer (beklenen penaltı cinsinden)

    def carp(d, a, kk):
        x = d.get(a)
        return (x[0] + kk) / (x[1] + kk) if x else 1.0
    for gid in sira:
        l, s, g, ev, dep, ev_ad, dep_ad, hk = oyun[gid]
        if sezon_son.get(l) != s:  # sezon geçişi: eski veri azaltılır
            for d, f in ((kaz, 0.6), (ver, 0.6), (hak, 0.8)):
                for a in [a for a in d if a[0] == l]:
                    d[a] = [d[a][0] * f, d[a][1] * f]
            if l in lig_d:
                lig_d[l] = [v * 0.5 for v in lig_d[l]]
            sezon_son[l] = s
        ld = lig_d.setdefault(l, [0.0, 0.0, 0.0])
        rh = (ld[0] + 0.13 * 30) / (ld[2] + 30)
        ra = (ld[1] + 0.10 * 30) / (ld[2] + 30)
        fr = carp(hak, (l, hk), KH) if hk else 1.0
        lh = rh * carp(kaz, (l, ev), KT) * carp(ver, (l, dep), KT) * fr
        la = ra * carp(kaz, (l, dep), KT) * carp(ver, (l, ev), KT) * fr
        ph, pa = pen.get((gid, ev), 0), pen.get((gid, dep), 0)
        if s > yil - 5:  # ilk sezon ısınma
            satir.append((l, s, lh, la, rh, ra, ph, pa, hk))
        # güncelle
        ld[0] += ph
        ld[1] += pa
        ld[2] += 1
        for d, a, o_, e_ in ((kaz, (l, ev), ph, rh), (kaz, (l, dep), pa, ra), (ver, (l, dep), ph, rh), (ver, (l, ev), pa, ra)):
            x = d.setdefault(a, [0.0, 0.0])
            x[0] += o_
            x[1] += e_
        if hk:
            x = hak.setdefault((l, hk), [0.0, 0.0])
            x[0] += ph + pa
            x[1] += rh + ra
    sonuc = {"mac": len(satir), "olayli_mac": len(olayli), "oyun": len(oyun), "sure": round(time.time() - t0)}
    # lig oranları (gözlenen)
    lo = {}
    for l, s, lh, la, rh, ra, ph, pa, hk in satir:
        x = lo.setdefault(l, [0, 0, 0])
        x[0] += 1
        x[1] += ph + pa
        x[2] += (ph + pa) > 0
    sonuc["lig"] = {l: [x[0], round(x[1] / x[0], 3), round(x[2] / x[0], 3)] for l, x in sorted(lo.items())}
    # kalibrasyon ve log-kayıp (penaltı golü >= 1): tam model / yalnız lig
    def lk(p, y):
        p = min(max(p, 1e-6), 1 - 1e-6)
        return -(y * math.log(p) + (1 - y) * math.log(1 - p))
    kay_tam = kay_lig = 0.0
    kutu = {}
    for l, s, lh, la, rh, ra, ph, pa, hk in satir:
        y = int(ph + pa > 0)
        p_t, p_l = 1 - math.exp(-(lh + la)), 1 - math.exp(-(rh + ra))
        kay_tam += lk(p_t, y)
        kay_lig += lk(p_l, y)
        pv = 1 - math.exp(-(lh + la) / PENALTI_DONUSUM)  # verilen penaltı ihtimali
        b = min(int(pv * 20), 9)  # %5'lik kutular
        x = kutu.setdefault(b, [0, 0.0, 0.0, 0])
        x[0] += 1
        x[1] += pv
        x[2] += p_t
        x[3] += y
    n = len(satir) or 1
    sonuc["logkayip"] = [round(kay_tam / n, 5), round(kay_lig / n, 5)]
    sonuc["kutu"] = {f"%{5 * b}-{5 * b + 5}": [x[0], round(x[1] / x[0], 3), round(x[2] / x[0], 3), round(x[3] / x[0], 3)]
                     for b, x in sorted(kutu.items())}
    # "Evet" bahsi: tahmini verilen-penaltı ihtimali eşiği geçen maçlar; kazanma = penaltı golü (temkinli)
    bahis = {}
    for esik in (0.28, 0.30, 0.33, 0.36, 0.40):
        sec = [(z, 1 - math.exp(-(z[2] + z[3]) / PENALTI_DONUSUM)) for z in satir
               if 1 - math.exp(-(z[2] + z[3]) / PENALTI_DONUSUM) >= esik]
        if len(sec) >= 30:
            kazan = [int(z[6] + z[7] > 0) for z, _ in sec]
            # kaçan penaltının yaratacağı ek kazanç (beklenen): verilen-penaltı ihtimali - gol ihtimali
            ek = [max(0.0, pv - (1 - math.exp(-(z[2] + z[3])))) * (1 - k_) for (z, pv), k_ in zip(sec, kazan)]
            bahis[f"evet>={esik}"] = [len(sec), round(statistics.mean(pv for _, pv in sec), 3), round(statistics.mean(kazan), 3),
                                      {o: [round(o * statistics.mean(kazan), 3), round(o * (statistics.mean(kazan) + statistics.mean(ek)), 3)]
                                       for o in (3.0, 3.3, 3.6)},
                                      {l: [sum(1 for (z, _) in sec if z[0] == l), round(statistics.mean(k_ for (z, _), k_ in zip(sec, kazan) if z[0] == l), 3)]
                                       for l in sorted({z[0] for z, _ in sec}) if sum(1 for (z, _) in sec if z[0] == l) >= 15}]
    for esik in (0.22, 0.20, 0.18):
        sec = [z for z in satir if 1 - math.exp(-(z[2] + z[3]) / PENALTI_DONUSUM) <= esik]
        if len(sec) >= 30:
            yok = statistics.mean(int(z[6] + z[7] == 0) for z in sec)
            kacan = statistics.mean((1 - math.exp(-(z[2] + z[3]) / PENALTI_DONUSUM)) - (1 - math.exp(-(z[2] + z[3]))) for z in sec)
            bahis[f"hayir<={esik}"] = [len(sec), round(yok, 3), round(yok - kacan, 3),
                                       {o: round(o * (yok - kacan), 3) for o in (1.20, 1.24, 1.28)}]
    sonuc["bahis"] = bahis
    # güncel çarpanlar (canlı kullanım): son durumdaki lig oranları, takım ve hakem çarpanları
    sonuc["model"] = {
        "lig": {l: [round((v[0] + 0.13 * 30) / (v[2] + 30), 4), round((v[1] + 0.10 * 30) / (v[2] + 30), 4)] for l, v in lig_d.items()},
        "kazanan": {f"{l}|{t}": round(carp(kaz, (l, t), KT), 3) for (l, t) in kaz},
        "veren": {f"{l}|{t}": round(carp(ver, (l, t), KT), 3) for (l, t) in ver},
        "hakem": {f"{l}|{h}": round(carp(hak, (l, h), KH), 3) for (l, h) in hak if hak[(l, h)][1] >= 2},
        "ad": {}}
    for gid in sira:  # kulüp kimliği -> ad (en yeni)
        o = oyun[gid]
        sonuc["model"]["ad"][f"{o[0]}|{o[3]}"] = o[5]
        sonuc["model"]["ad"][f"{o[0]}|{o[4]}"] = o[6]
    try:
        yol.write_text(json.dumps(sonuc, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return sonuc


def penalti_ihtimali(m):
    """Maçta en az bir penaltı verilme ihtimali ya da None. 5 sezon sınaması (20.12.2026): takım ve hakem çarpanları
    tahmini kötüleştirdi (log-kayıp 0.5424, yalnız lig 0.5350); bu yüzden yalnız ligin penaltı oranı kullanılır."""
    md = PENALTI_MODEL.get("model")
    if not md or m["Div"] not in md["lig"]:
        return None
    rh, ra = md["lig"][m["Div"]]
    return 1 - math.exp(-(rh + ra) / PENALTI_DONUSUM), False, False


def penalti_tani(havuz):
    """İddaa penaltı pazarında (2_802) bizim ihtimalimizle 100 TL'den dönüş."""
    v = []
    for m, _ in havuz:
        ay_ = IDDAA_AYR.get(mac_no(m)) or {}
        e_, h_ = ay_.get("2_802||Evet"), ay_.get("2_802||Hayır")
        if not e_ or not h_:
            continue
        p = penalti_ihtimali(m)
        if not p:
            continue
        v.append((p[0] * e_, (1 - p[0]) * h_, m, p, e_, h_))
    if not v:
        print("Penaltı tanısı: bültende penaltı pazarı ya da model yok")
        return
    v.sort(key=lambda z: -max(z[0], z[1]))
    print(f"Penaltı tanısı ({len(v)} maç): Evet dönüşü ort. {statistics.mean(z[0] for z in v):.3f}, Hayır ort. "
          f"{statistics.mean(z[1] for z in v):.3f}; 1.05+ Evet {sum(z[0] >= 1.05 for z in v)}, Hayır {sum(z[1] >= 1.05 for z in v)}; "
          + ", ".join(f"{z[2]['HomeTeam']}-{z[2]['AwayTeam']} ({z[2]['Div']}) %{100 * z[3][0]:.0f}"
                      f"{' takım' if z[3][1] else ''}{' hakem' if z[3][2] else ''} Evet {z[4]:.2f}→{z[0]:.2f} Hayır {z[5]:.2f}→{z[1]:.2f}"
                      for z in v[:12]))


def hakem_yonu(c):
    """Hakemin genel kart eğilimi, düz dille."""
    if not c:
        return ""
    if c >= 1.05:
        return f"<b class='kotu-yazi'>daha çok kart verir</b> (lig ortalamasının %{(c - 1) * 100:.0f} üstü)"
    if c <= 0.95:
        return f"<b class='iyi-yazi'>daha az kart verir</b> (lig ortalamasının %{(1 - c) * 100:.0f} altı)"
    return "lig ortalamasında kart verir"


def baslama_ms(m):
    """Maçın başlama anı (epoch ms): sayfada saat, "oynanıyor" ve "bitti" işaretleri için."""
    try:
        return int(datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR).timestamp() * 1000)
    except (KeyError, ValueError):
        return 0


def hakem_karti(m, detay=None):
    """Maçın hakemi ve kart sıklığı: (ad, maç başı kart ya da None, ligin ortalaması ya da None, maç sayısı,
    eğilim katsayısı ya da None); hakem açıklanmadıysa None."""
    ad = m.get("hakem")
    if not ad:
        return None
    l = m["Div"]
    x = (HAKEM_TUM.get(l) or {}).get((HAKEM_ESLE.get(l) or {}).get(ad) or hakem_anahtari(ad))
    if x:
        return ad, x["kart"], x["lig"], x["n"], x["R"]
    if l == "T1" and detay is not None and getattr(detay, "hakemler", None):
        r = next((h for h in detay.hakemler if h[0] == ad), None)
        if r:
            return ad, r[2], getattr(detay, "lig_sari", None), r[1], r[5]
    return ad, None, None, 0, m.get("hakem_carpan") or m.get("hakem_egilim")


def hakem_kisa(m, detay=None):
    """Tek satır: "Hakem: Ad · maç başı 4.6 kart (lig 4.1)" ya da "Hakem açıklanmadı"."""
    h = hakem_karti(m, detay)
    if not h:
        return "Hakem açıklanmadı"
    ad, kart, lig, n, c = h
    yazi = f"Hakem: {ad}"
    if kart is not None:
        yazi += f" · maç başı {kart:.1f} kart" + (f" (lig {lig:.1f})" if lig else "") + f", {n} maç"
    elif c:
        yazi += " · " + ("çok kart verir" if c >= 1.05 else "az kart verir" if c <= 0.95 else "lig ortalamasında")
    return yazi


def mac_sayfasi(m, sec, detay):
    """Kullanıcı isteği (20.12): maça basınca her şey tek yerde: yüzdeler, en güçlü bahisler (İddaa oranıyla),
    hakem, eksikler, yorumcuların görüşü, form ve sezon sayıları. Kısa tutulur; uzun açıklama kuponların altında."""
    e = html.escape
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    mn = mac_no(m)
    parca = [f"<h2>{e(ev)} - {e(dep)}</h2><p class='ms-ust'>{e(LIGLER.get(m['Div'], m['Div']))} · {e(m['Date'][:5])} "
             f"{e(m['Time'])}<br><small>{e(hakem_kisa(m, detay))}</small></p>"]
    taraf = [m.get("oran", {}).get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
    d = mac_dagilimi(detay, m)
    if all(taraf):
        p1, px, p2 = arindir(taraf)
        ek_ = ""
        if d:
            top = sum(d[1].values()) or 1.0
            u25 = sum(w for (h, a, x, y), w in d[1].items() if h + a > 2) / top
            kg = sum(w for (h, a, x, y), w in d[1].items() if h > 0 and a > 0) / top
            ek_ = (f"<div><b>%{100 * u25:.0f}</b><small>2.5 Üst</small></div><div><b>%{100 * kg:.0f}</b>"
                   f"<small>KG Var</small></div><div><b>{d[0][0]:.1f}-{d[0][1]:.1f}</b><small>beklenen skor</small></div>")
        parca.append(f"<div class='ms-sayilar'><div><b>%{100 * p1:.0f}</b><small>1</small></div><div><b>%{100 * px:.0f}</b>"
                     f"<small>X</small></div><div><b>%{100 * p2:.0f}</b><small>2</small></div>{ek_}</div>")
    form_ = "".join(f"<p class='ms-form'><span>{e(tk)}</span> {form_rozeti(detay, m['Div'], tk)}</p>" for tk in (ev, dep))
    parca.append(form_)
    secili = set(SECILEN.get((mn, m.get("Date")), ()))
    iyi = sorted((s for s in sec if (mn, s[0]) in IDDAA and s[2] >= 0.5), key=lambda s: -s[2])[:6]
    if iyi:
        satir = []
        for s in iyi:
            z = esik_payi(detay, m, s[0])
            not_ = (f" · çizgiden {abs(z[3] - z[1]):.1f} uzak" if z and z[0] > 0 else " · çizgiye yakın" if z else "")
            satir.append(f"<li><b>{e(s[0])}</b> <span class='ms-o'>{IDDAA[(mn, s[0])][0]:.2f}</span> <small>%{100 * s[2]:.0f}"
                         f"{not_}{' · kuponda' if s[0] in secili else ''}</small></li>")
        parca.append("<h3 class='ms-h'>En güçlü bahisler (İddaa oranıyla)</h3><ul class='ms-liste'>" + "".join(satir) + "</ul>")
    yor = YORUMCU.get(mn) or []
    if yor:
        parca.append("<h3 class='ms-h'>Yorumcular ne diyor?</h3><ul class='ms-liste'>" + "".join(
            f"<li><b>{e(y['bahis'])}</b> <small>{e(y.get('site') or (_site(y['kaynak'][0][1]) if y.get('kaynak') else 'yorumcu'))}"
            f" · {e(y.get('tur', ''))}</small><br><small>{e((y.get('neden') or '')[:180])}</small></li>" for y in yor[:6]) + "</ul>")
    haber_ = onemli_istihbarat(m, 6)
    basliklar_ = [x for x in ISTIHBARAT.get(mn, []) if x.get("yon")][:4]
    if haber_ or basliklar_:
        parca.append("<h3 class='ms-h'>Maç istihbaratı</h3><ul class='ms-liste'>"
                     + "".join(f"<li><span class='cip orta'>{e(tr_)}</span> {e(oz_)}"
                               + (f" <small>({e(et_)})</small>" if et_ else "") + "</li>" for tr_, oz_, et_ in haber_)
                     + "".join(f"<li><span class='cip'>{e(x['tur'])}</span> <a target='_blank' rel='noopener' "
                               f"href='{e(x['adres'])}'>{e(x['baslik'])}</a> <small>{x['gun']:%d.%m %H:%M}</small></li>"
                               for x in basliklar_) + "</ul>")
    eks = [(tk, x) for tk in (ev, dep) for x in (KILIT.get((m["Div"], tk)) or {}).get("eksik", [])]
    if eks:
        parca.append("<h3 class='ms-h'>Eksikler</h3><ul class='ms-liste'>" + "".join(
            f"<li>{e(tk)}: <b>{e(x[0])}</b> <small>{e(x[1])}, {e(_kisa_neden(x[2]))}</small></li>" for tk, x in eks[:8]) + "</ul>")
    elif (ik_ := IDDAA_ILK11.get(mn)) and ik_["eksik"]:
        parca.append("<h3 class='ms-h'>Eksikler (İddaa kadro servisi)</h3><ul class='ms-liste'>" + "".join(
            f"<li>{e(tk)}: <b>{e(str(ad_))}</b> <small>{e(nd_)}</small></li>" for tk, ad_, nd_ in ik_["eksik"][:10]) + "</ul>")
    if (ik_ := IDDAA_ILK11.get(mn)):
        parca.append("<h3 class='ms-h'>İlk 11 (açıklandı)</h3><p><small><b>" + e(ev) + ":</b> " + e(", ".join(map(str, ik_["ilk11"][0])))
                     + "<br><b>" + e(dep) + ":</b> " + e(", ".join(map(str, ik_["ilk11"][1]))) + "</small></p>")
    maclar = detay.tum.get(m["Div"], [])
    e_, d_ = takim_dosyasi(maclar, ev, True), takim_dosyasi(maclar, dep, False)
    if e_ and d_:
        alan = [a for a in ("Maçta gol", "2.5 üst biten", "Karşılıklı gol olan", "Korner", "Sarı kart") if a in e_]
        parca.append("<h3 class='ms-h'>Bu sezon</h3><table class='ms-tablo'><tr><th></th>"
                     f"<th>{e(ev)} evinde</th><th>{e(dep)} deplasmanda</th></tr>"
                     + "".join(f"<tr><td>{e(a)}</td><td>{e(str(e_.get(a, '-')))}</td><td>{e(str(d_.get(a, '-')))}</td></tr>"
                               for a in alan) + "</table>")
    return "".join(parca)


def mac_sayfalari(havuz, detay):
    """Bütün maçların sayfası gizli şablon olarak; JS'deki MACSAYFA maç anahtarından şablon numarasını verir."""
    sablon, harita = [], {}
    for i, (m, sec) in enumerate(havuz):
        try:
            icerik = mac_sayfasi(m, sec, detay)
        except Exception as h:
            print(f"Maç sayfası kurulamadı ({m['HomeTeam']} - {m['AwayTeam']}): {type(h).__name__}: {h}")
            continue
        harita[mac_no(m)] = i
        sablon.append(f"<template id='ms-{i}'>{icerik}</template>")
    return "".join(sablon), harita


def canli_html(simdi):
    """Canlı nöbetin (canli.py, GitHub'da maç saatlerinde dakikada bir) bugünkü önerileri ve canlı karne."""
    e = html.escape
    try:
        d = json.loads((Path.home() / "KuponCanli" / "canli.json").read_text(encoding="utf-8"))
    except Exception:
        d = {}
    gun = f"{simdi:%Y-%m-%d}"
    bugun = sorted((o for o in d.get("oneriler", []) if o.get("gun") == gun), key=lambda o: -o["t"])
    isaret = {True: "✅", False: "❌", None: "⏳"}
    satir = "".join(
        f"<li class='canli-oneri'><span class='cip {'iyi' if o.get('sonuc') else 'kotu' if o.get('sonuc') is False else ''}'>"
        f"{isaret[o.get('sonuc')]}</span> <b>{e(o['mac'])}</b> <small>{datetime.fromtimestamp(o['t'], TR):%H:%M} · dk {o['dk']}, "
        f"skor {o['skor'][0]}-{o['skor'][1]}</small><br>{e(o['ad'][0].upper() + o['ad'][1:])} · İddaa <b>{o['oran']:.2f}</b> "
        f"<small>(hesap %{100 * o['p']:.0f}, İddaa'nın oranı %{100 * o.get('iddaa_p', 0):.0f})</small></li>" for o in bugun[:40])
    k_ = d.get("karne") or {}
    karne_ = "".join(f"<li>{e(a)}: {n} öneri, <b>{t_}</b> tuttu (hesap {x:.1f} bekliyordu), 100 TL'den {100 * dn / n:.0f} TL</li>"
                     for a, (n, t_, x, dn) in k_.items() if n)
    son_ = (f"Son kontrol: {datetime.fromtimestamp(d['son_tur'], TR):%d.%m %H:%M}." if d.get("son_tur") else
            "Canlı nöbet henüz çalışmadı.")
    return ("<section><h2>Canlı öneriler</h2><p><small>Canlı nöbet maç saatlerinde dakikada bir İddaa'nın canlı oranlarına "
            "bakar. Her maç için maç öncesi güç, skor, dakika ve kırmızı kartlarla kalan sürenin skor ihtimallerini hesaplar. "
            "İddaa'nın oranı bu hesaptan belirgin yüksekse telefona gerekçeli bildirim gönderir. 3.00 ve üstü oranlar "
            "“yüksek oran” sayılır, daha sıkı eşikle önerilir. Deneme aşamasında: karne doldukça işe yarayıp yaramadığı "
            f"görülecek. {son_}</small></p>"
            + (f"<ul class='ms-liste'>{satir}</ul>" if satir else "<p>Bugün henüz canlı öneri yok.</p>")
            + (f"<div class='karne'><p><b>Canlı karne</b> (son 3 gün)</p><ul>{karne_}</ul></div>" if karne_ else "")
            + mac_defteri_html()
            + "</section>")


def mac_defteri_html():
    """Canlı nöbetin maç defterinden takım dakika profilleri (kullanıcı isteği 21.12: "takımların hangi dakikadan
    dakikaya performansı değişiyor öğrensin"). Yalnız başından sonuna izlenen ve 5+ maçı olan takımlar."""
    e = html.escape
    try:
        pr = json.loads((Path.home() / "KuponCanli" / "profil.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    takim = {a: x for a, x in (pr.get("takim") or {}).items() if x.get("mac", 0) >= 5}
    bas = (f"<p><small>Maç defteri: canlı nöbet her maçın gol, korner ve kart dakikalarını ve dakika dakika baskısını "
           f"kaydediyor. Başından sonuna izlenen {pr.get('mac', 0)} maç var. Gollerin maç içine yayılımı (0-15, 15-30, "
           f"30-45+, 45-60, 60-75, 75-90+): " + ", ".join(f"%{100 * x:.0f}" for x in pr.get("pay") or []) + ". "
           "Bir takımın 5+ maçı birikince canlı hesapta o takımın dakika profili kullanılır.</small></p>")
    if not takim:
        return "<div class='karne'><p><b>Maç defteri</b></p>" + bas + "</div>"

    def oran(x, a, b, i0):
        g, bk = sum(x[a][i0:]), sum(x[b][i0:])
        return (g + 4) / (bk + 4), g, bk
    v = []
    for a, x in takim.items():
        gec, g1, b1 = oran(x, "at", "bek_at", 4)
        yeme, g2, b2 = oran(x, "ye", "bek_ye", 4)
        v.append((max(abs(gec - 1), abs(yeme - 1)), a, x["mac"], gec, g1, b1, yeme, g2, b2))
    v.sort(key=lambda z: -z[0])
    satir = "".join(f"<tr><td>{e(a)}</td><td>{n}</td><td>{g1} / {b1:.1f}</td><td>{g2} / {b2:.1f}</td></tr>"
                    for _, a, n, _, g1, b1, _, g2, b2 in v[:12])
    return ("<div class='karne'><p><b>Maç defteri: son yarım saatte en farklı takımlar</b></p>" + bas
            + "<table><tr><th>Takım</th><th>Maç</th><th>60. dk sonrası attığı / beklenen</th>"
              "<th>60. dk sonrası yediği / beklenen</th></tr>" + satir + "</table></div>")


def gunun_maclari(havuz, detay, simdi):
    """Kullanıcı isteği (20.12): "günün maçları" sayfası: bugün ve yarın, her ligde saat sırasıyla hangi maçlar
    oynanacak. Her maçta oranlardan 1/X/2 ihtimali ve hakem; başlayan "oynanıyor", biten "bitti" diye işaretlenir."""
    e = html.escape
    bugun = simdi.date()
    gunler = {}
    for m, _ in havuz:
        g = tarih(m["Date"])
        if g and bugun <= g <= bugun + timedelta(days=1):
            gunler.setdefault(g, {}).setdefault(m["Div"], []).append(m)
    if not gunler:
        return "<section><h2>Günün maçları</h2><p>Bugün ve yarın için maç bulunamadı.</p></section>"
    sira = list(BUYUK) + list(AVRUPA)
    parca = []
    for g in sorted(gunler):
        ad_ = "Bugün" if g == bugun else "Yarın"
        ligler = sorted(gunler[g], key=lambda l: (sira.index(l) if l in sira else 99, LIGLER.get(l, l)))
        toplam = sum(len(v) for v in gunler[g].values())
        ic = []
        for l in ligler:
            satir = []
            for m in sorted(gunler[g][l], key=baslama_ms):
                taraf = [m.get("oran", {}).get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
                ih = ""
                if all(taraf):
                    pp = arindir(taraf)
                    en_ = max(range(3), key=lambda i_: pp[i_])
                    ih = ("<span class='ihtimal'>" + "".join(
                        f"<b class='kutu{' en' if i_ == en_ else ''}'><small>{ad_}</small>%{100 * pp[i_]:.0f}</b>"
                        for i_, ad_ in enumerate(("1", "X", "2"))) + "</span>")
                hk_ = hakem_karti(m, detay)
                if hk_ and hk_[1] is not None and hk_[2]:
                    sn_ = "kotu" if hk_[1] >= 1.1 * hk_[2] else "iyi" if hk_[1] <= 0.9 * hk_[2] else ""
                    hcip = (f"<span class='cip {sn_}'>Hakem {e(hk_[0])} · {hk_[1]:.1f} kart</span>")
                elif hk_:
                    hcip = f"<span class='cip'>Hakem {e(hk_[0])}</span>"
                else:
                    hcip = "<span class='cip soluk'>Hakem açıklanmadı</span>"
                haber_ = onemli_istihbarat(m, 2)
                hb = ("<ul class='haber-kisa'>" + "".join(
                    f"<li><span class='cip orta'>{e(tr_)}</span> {e(oz_)}" + (f" <small>({e(et_)})</small>" if et_ else "")
                    + "</li>" for tr_, oz_, et_ in haber_) + "</ul>") if haber_ else ""
                satir.append(f"<li class='gun-mac' data-bas='{baslama_ms(m)}'><span class='saat'>{e(m['Time'])}"
                             f"<span class='durum'></span></span><span class='takimlar'><span class='mac-ac' data-mac='{mac_no(m)}' role='button' tabindex='0'>{e(m['HomeTeam'])} - "
                             f"{e(m['AwayTeam'])}</span><span class='cipler-s'>{hcip}</span>{hb}</span>{ih}</li>")
            ic.append(f"<div class='lig-blok'><h4>{e(LIGLER.get(l, l))} <small>{len(satir)} maç</small></h4>"
                      f"<ul class='gun-liste'>{''.join(satir)}</ul></div>")
        parca.append(f"<section><h2>{ad_} <small>{g:%d.%m.%Y}, {toplam} maç</small></h2>{''.join(ic)}</section>")
    return ("<p class='gun-not'><small>Ligler önce Süper Lig ve 5 büyük lig, sonra Avrupa kupaları, sonra öbürleri; her "
            "ligde saat sırasıyla. Yüzdeler oranlardan (pay ayıklanmış). Başlayan maçta “oynanıyor”, bitende “bitti” "
            "yazar.</small></p>" + "".join(parca))


def hakem_sekmesi(havuz, detay):
    e = html.escape
    sirali = sorted(havuz, key=lambda x: baslama_ms(x[0]))
    gorunen = [m for m, _ in sirali if m["Div"] in BUYUK + AVRUPA or m.get("hakem")]
    acik = sum(1 for m in gorunen if m.get("hakem"))
    satir_ = []
    for m in gorunen:
        h = hakem_karti(m, detay)
        if h:
            ad, kart, lig, n, c = h
            kart_ = (f"<b>{kart:.1f}</b> <small>(lig {lig:.1f}, {n} maç)</small>" if kart is not None and lig
                     else f"<b>{kart:.1f}</b> <small>({n} maç)</small>" if kart is not None else "<small>veri az</small>")
            hk = f"<td><b>{e(ad)}</b></td><td>{kart_}</td><td>{hakem_yonu(c) if c else ''}</td>"
        else:
            hk = "<td colspan='3'><small>henüz açıklanmadı (genelde maçtan 1-3 gün önce)</small></td>"
        satir_.append(f"<tr class='mac-satir' data-bas='{baslama_ms(m)}'><td>{e(m['Date'][:5])}<br><small>{e(m['Time'])}</small></td>"
                      f"<td>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}<br><small>{e(LIGLER.get(m['Div'], m['Div']))}</small></td>{hk}</tr>")
    ust_ = ("<section><h2>Maçların hakemleri</h2><p><small>Kart sıklığı: hakemin son 4 sezon ve bu sezon yönettiği "
            "maçlarda maç başına gösterilen kart (sarı 1, kırmızı 2), parantez içinde ligin ortalaması. Açıklanan hakem: "
            f"{acik}/{len(gorunen)} maç.</small></p><div style='overflow-x:auto'><table class='hakem-tablo'><tr><th>Gün</th>"
            "<th>Maç</th><th>Hakem</th><th>Maç başı kart</th><th>Eğilim</th></tr>" + "".join(satir_) + "</table></div></section>"
            if gorunen else "")
    return ust_ + hakem_sekmesi_eski(havuz, detay)


def hakem_sekmesi_eski(havuz, detay):
    e = html.escape
    maclar = "".join(
        f"<li>{e(m['Date'])} {e(m['HomeTeam'])} - {e(m['AwayTeam'])}: <b>{e(m.get('hakem') or 'henüz açıklanmadı')}</b>"
        + (f" · {hakem_yonu(m['hakem_carpan'])}" if m.get("hakem_carpan") else "") + "</li>"
        for m, _ in havuz if m["Div"] == "T1")
    tablo_ = "".join(
        f"<tr><td>{e(h)}</td><td>{n}</td><td>{sari:.1f}</td><td>{kirmizi:.2f}</td><td>{gol:.1f}</td>"
        f"<td>{hakem_yonu(c)}</td></tr>" for h, n, sari, kirmizi, gol, c in detay.hakemler)
    diger = "".join(
        f"<li>{e(m['Date'])} {e(LIGLER.get(m['Div'], m['Div']))}: {e(m['HomeTeam'])} - {e(m['AwayTeam'])}: "
        f"<b>{e(m['hakem'])}</b>"
        + (f" · {hakem_yonu(m.get('hakem_carpan') or m.get('hakem_egilim'))}" if (m.get("hakem_carpan") or m.get("hakem_egilim")) else
           " · bu sezon yeterli maçı yok") + "</li>"
        for m, _ in sorted(havuz, key=lambda x: (tarih(x[0]["Date"]) or date.max, x[0]["Div"]))
        if m["Div"] != "T1" and m.get("hakem"))
    sinama = HAKEM_BILGI.get("sinama") or {}
    sin_ = ", ".join(f"{e(LIGLER.get(l, l))} {'iyileştirdi' if f >= 0 else 'iyileştirmedi'} ({n} maç)"
                     for l, (f, n) in sorted(sinama.items()) if n >= 10)
    anahtar_notu = ("" if HAKEM_BILGI.get("anahtar") is not False else
                    " İspanya, İtalya, Almanya ve Fransa hakemleri için ücretsiz football-data.org anahtarı gerekiyor "
                    "(NASIL.txt).")
    return ("<section><h2>Süper Lig hakemleri</h2>"
            "<p><small>Kaynak: TFF. <b>Etki</b>, o hakemin maçında sarı kart beklentisinin ne kadar değiştirildiğidir; "
            "az maç yöneten hakemde etki küçük tutulur. 85 maçlık sınamada tahmini biraz iyileştirdi, ama örnek az."
            "</small></p>" + (f"<ul>{maclar}</ul>" if maclar else "<p>Yaklaşan Süper Lig maçı yok.</p>")
            + (f"<p><small>Lig ortalaması maç başına {detay.lig_sari:.1f} sarı.</small></p><div style='overflow-x:auto'>"
               "<table><tr><th>Hakem</th><th>Maç</th><th>Sarı</th><th>Kırmızı</th><th>Gol</th><th>Genel eğilim</th></tr>"
               f"{tablo_}</table></div>" if tablo_ else "<p>Hakem verisi alınamadı.</p>") + "</section>"
            + "<section><h2>Diğer liglerin hakemleri</h2>"
            "<p><small>Kaynaklar: İngiltere ve İskoçya için football-data.co.uk, İspanya, İtalya, Almanya, Fransa, Hollanda "
            "ve Portekiz için football-data.org, Avrupa kupaları için UEFA'nın resmi sitesi. Kart eğilimi bu sezonun "
            "maçlarından hesaplanır; Süper Lig'deki gibi az maçta küçültülür. Bir ligde katsayı, ancak bu sezon sırayla "
            "yapılan sınamada kart tahminini iyileştirdiyse yüzdeye katılır."
            + (f" Sınama: {sin_}." if sin_ else "") + anahtar_notu + "</small></p>"
            + (f"<ul>{diger}</ul>" if diger else "<p>Yaklaşan maçların hakemi henüz açıklanmadı ya da alınamadı.</p>")
            + "</section>" + hakem_tablolari_html())


def sonuc_verisi(ham, bugun):
    """Takipteki bahisleri tarayıcıda sonuçlandırmak için son 45 günün sonuçları.
    Her maç için A listesindeki her bahsin sonucu: 1 tuttu, 0 yattı, ? veri yok."""
    adlar = [f"{isim} {c} {yon}" for isim, _, _, cizgiler in ISTATISTIKLER for c in cizgiler for yon in ("Alt", "Üst")]
    adlar += [KIRMIZI, IKI_YARI] + [i for i, _ in TUREV] + [i for _, _, liste in BAHISLER for i, _, _ in liste]
    adlar = list(dict.fromkeys(adlar))
    maclar = {}
    for lig_maclari in ham.values():
        for r in lig_maclari:
            t = tarih(r.get("Date"))
            if not t or not bugun - timedelta(days=45) <= t <= bugun or sayi(r.get("FTHG")) is None:
                continue
            kod = "".join({True: "1", False: "0", None: "?"}[bahis_sonucu(a, r)] for a in adlar)
            maclar[f"{r['Date']}|{r['HomeTeam']}|{r['AwayTeam']}".replace("'", "’")] = kod
    return {"A": adlar, "M": maclar}


STIL = """
:root{color-scheme:only light;
 --zemin:#EFE6D4;--yuzey:#FBF7EF;--yuzey2:#F3EBDC;--cizgi:rgba(70,52,30,.12);--yazi:#2A2219;--metin2:#4A3F33;--soluk:#6F6253;
 --vurgu:#24675C;--vurgu-z:#DCEBE5;--iyi:#1F7A4D;--iyi-z:#E0EFDF;--orta:#94590C;--orta-z:#F6E6C8;--kotu:#B83A32;--kotu-z:#F6DED8;
 --golge:0 1px 2px rgba(60,40,20,.05),0 10px 30px rgba(60,40,20,.07);--ust:rgba(239,230,212,.86);
 --c1:#24675C;--cX:#CFC3AE;--c2:#D9A441;--ana-yazi:#fff;
 --govde:'Onest','Segoe UI',system-ui,-apple-system,sans-serif}
*{box-sizing:border-box}
.lig-sec{display:flex;gap:6px;margin:10px 0 8px}
.lig-sec button{flex:1;padding:9px 10px;border-radius:11px;border:1px solid var(--cizgi);background:var(--yuzey);color:var(--metin2);font:600 13.5px var(--govde);cursor:pointer}
.lig-sec button.secili{background:var(--vurgu);border-color:var(--vurgu);color:var(--ana-yazi)}
.lig-sec button:focus-visible{outline:2px solid var(--vurgu);outline-offset:2px}
.kart-neden{display:block;color:var(--soluk);font-size:12.5px;line-height:1.4;margin-top:4px;max-width:46ch}
ul.karar{margin:6px 0 0;padding-left:18px;font-size:14px;line-height:1.45}
.kilit{display:block;font-size:12.5px;line-height:1.4;margin-top:4px;max-width:44ch;font-weight:500}
ul.kilit-liste{padding-left:18px}ul.kilit-liste li{margin:0 0 10px;line-height:1.45}
ul.karar li{margin:2px 0}
.orta-yazi{color:var(--orta);font-weight:600}
html{-webkit-text-size-adjust:100%}
body{margin:0;font-family:var(--govde);font-size:16px;line-height:1.55;color:var(--yazi);background:var(--zemin);min-height:100vh;
 font-feature-settings:"tnum" 1;-webkit-font-smoothing:antialiased}
main,.ust-ic,nav .nav-dis,footer{max-width:none;margin:0;padding:0 clamp(8px,2.2vw,36px)}
a{color:var(--vurgu)}
:focus-visible{outline:2px solid var(--vurgu);outline-offset:2px;border-radius:6px}
/* başlık ve sekmeler */
.ust{position:sticky;top:0;z-index:5;background:var(--ust);backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px)}
.ust-ic{display:flex;align-items:center;justify-content:space-between;gap:12px;padding-top:12px;padding-bottom:8px}
h1{margin:0;font-weight:700;font-size:24px;line-height:1.1;letter-spacing:-.02em}
h1 small{display:block;font-size:12px;font-weight:500;color:var(--soluk);margin-top:3px;letter-spacing:0}
.imza{font-family:'Dancing Script','Segoe Script',cursive;font-weight:700;font-size:25px;color:var(--vurgu);white-space:nowrap}
nav .nav-dis{padding-bottom:10px}
nav .nav-ic{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;background:var(--yuzey2);border-radius:14px;padding:4px}
nav .nav-ic::-webkit-scrollbar{display:none}
nav button{flex:1 0 auto;font:500 14px var(--govde);color:var(--soluk);background:none;border:0;border-radius:10px;padding:8px 14px;cursor:pointer;white-space:nowrap}
nav button:hover{color:var(--yazi)}
nav button.secili{background:var(--yuzey);color:var(--yazi);box-shadow:0 1px 3px rgba(20,22,40,.12)}
.duyuru,.hata-notu{margin:14px 0 0;padding:12px 16px;border-radius:14px;font-size:14px;line-height:1.5}
.duyuru{background:var(--orta-z);color:var(--metin2)}
.duyuru b{color:var(--orta)}
.hata-notu{margin-top:8px;background:var(--kotu-z);color:var(--metin2)}
/* genel bölümler */
section{margin:16px 0;padding:20px;border-radius:20px;background:var(--yuzey);box-shadow:var(--golge)}
h2{margin:0 0 8px;font-weight:650;font-size:19px;line-height:1.25;letter-spacing:-.01em}
h3{margin:40px 0 2px;font-weight:700;font-size:26px;line-height:1.15;letter-spacing:-.02em}
h3+p{margin-top:2px}
section p{margin:6px 0}
small{color:var(--soluk);font-size:13px}
table{width:100%;border-collapse:collapse;margin-top:10px}
th{font-weight:500;font-size:12px;color:var(--soluk);text-align:left}
td,th{padding:10px 6px;border-bottom:1px solid var(--cizgi);text-align:left;vertical-align:top}
select,input{font:inherit;font-size:16px;padding:10px 14px;border-radius:12px;border:1px solid var(--cizgi);background:var(--yuzey2);color:inherit;margin:4px 8px 4px 0;max-width:100%}
button{font:500 14px var(--govde);cursor:pointer;background:var(--yuzey2);color:var(--yazi);border:0;border-radius:999px;padding:7px 15px}
button:hover{background:var(--vurgu-z);color:var(--vurgu)}
button.ana{background:var(--vurgu);color:var(--ana-yazi);padding:10px 20px;font-weight:600}
button.ana:hover{filter:brightness(1.08);color:var(--ana-yazi);background:var(--vurgu)}
summary{cursor:pointer;margin-top:10px;font-weight:550;font-size:15px;color:var(--yazi);list-style:none;display:flex;align-items:center;gap:8px}
summary::-webkit-details-marker{display:none}
summary::before{content:"";flex:none;width:7px;height:7px;border-right:2px solid var(--vurgu);border-bottom:2px solid var(--vurgu);transform:rotate(-45deg);transition:transform .15s;margin:0 3px}
details[open]>summary::before{transform:rotate(45deg)}
details[open]>summary{margin-bottom:6px}
.neden,.yorum{font-size:14px;line-height:1.6;color:var(--metin2)}
.liste{max-height:420px;overflow:auto}
.secenek{padding:12px 14px;margin-top:8px;border-radius:14px;background:var(--yuzey2)}
[hidden]{display:none!important}
.r{display:inline-block;font-weight:600;border-radius:999px;padding:1px 9px}
.r1{color:var(--iyi);background:var(--iyi-z)}.r2{color:var(--orta);background:var(--orta-z)}.r3{color:var(--kotu);background:var(--kotu-z)}
/* Günün yorumu */
.tabela h2{margin-bottom:12px}
.tabela-sayi{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.tabela-sayi div{padding:14px;border-radius:16px;background:var(--yuzey2)}
.tabela-sayi div:first-child{background:var(--vurgu-z)}
.tabela-sayi b{display:block;font-weight:700;font-size:28px;line-height:1;letter-spacing:-.02em}
.tabela-sayi div:first-child b{color:var(--vurgu)}
.tabela-sayi span{display:block;margin-top:6px;font-size:12px;line-height:1.35;color:var(--soluk)}
.tabela ul{margin:14px 0 0;padding:0 0 0 18px}
.tabela li{margin:6px 0;font-size:15px;color:var(--metin2)}
.tabela li::marker{color:var(--vurgu)}
/* Kupon fişi */
.fis{padding:0;overflow:hidden}
.fis-ust{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;padding:18px 20px 12px}
.fis h2{margin:0}
.fis-alt{font-size:13px;color:var(--soluk);margin:2px 0 0}
.fis-oran{text-align:right;flex:none}
.fis-oran span{display:block;font-size:12px;color:var(--soluk)}
.fis-oran b{font-weight:700;font-size:34px;line-height:1.05;letter-spacing:-.03em}
.fis-risk{padding:0 20px 14px}
.fis-risk p{margin:0 0 8px;font-size:14px;color:var(--soluk)}
.fis-risk .kriski .r{font-size:15px}
.cubuk{height:6px;border-radius:99px;background:var(--yuzey2);overflow:hidden}
.cubuk i{display:block;height:100%;border-radius:99px;background:currentColor}
.cubuk i.r1,.cubuk i.r2,.cubuk i.r3{background-color:currentColor;padding:0}
.delik{position:relative;height:0;border-top:1.5px dashed var(--cizgi);margin:0 18px}
.delik::before,.delik::after{content:"";position:absolute;top:-10px;width:18px;height:18px;border-radius:50%;background:var(--zemin)}
.delik::before{left:-27px}.delik::after{right:-27px}
.bacaklar,.bacaklar tbody{display:block}
.bacaklar{margin:0}
.fis .bacaklar{padding:0 20px}
.bacaklar tr.baslik{display:none}
.bacaklar tr.bacak{display:grid;grid-template-columns:1fr auto auto;column-gap:14px;align-items:center;padding:16px 0 6px}
.bacaklar tr.bacak td{border:0;padding:0}
.bacaklar tr.bacak td:nth-child(1){grid-column:1/4;font-size:12px;color:var(--soluk)}
.bacaklar tr.bacak td:nth-child(1) br{display:none}
.bacaklar tr.bacak td:nth-child(1) small::before{content:" · "}
.bacaklar tr.bacak td:nth-child(2){grid-column:1/4;font-weight:650;font-size:17px;line-height:1.3;margin:2px 0 8px;letter-spacing:-.01em}
.bacaklar tr.bacak td.ad{font-size:14px}
.bacaklar tr.bacak td.ad b{display:inline-block;background:var(--vurgu-z);color:var(--vurgu);border-radius:10px;padding:5px 11px;font-weight:600}
.bacaklar tr.bacak td.oran{text-align:right;font-weight:700;font-size:20px;line-height:1.1}
.bacaklar tr.bacak td.oran small{display:block;font-weight:400;font-size:11px;margin-top:2px}
.bacaklar tr.bacak td.oran br{display:none}
.bacaklar tr.bacak td.risk{text-align:right;min-width:64px}
.bacaklar tr.ayrinti td{display:block;border-bottom:1px solid var(--cizgi);padding:0 0 16px}
.bacaklar tr.ayrinti:last-child td{border-bottom:0}
.fis-alt-kisim{padding:14px 20px 18px;background:var(--yuzey2)}
.fis-alt-kisim summary{font-size:14px}
.fis-bos{padding:0 20px 18px;color:var(--soluk)}
.fis-not{margin:0;padding:0 20px 8px;color:var(--soluk)}
.rozetler{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;margin:6px 0;font-size:13px;color:var(--metin2)}
.form{display:inline-flex;align-items:center;gap:3px;vertical-align:middle;max-width:111px;overflow-x:auto;direction:rtl;
 scroll-snap-type:x mandatory;scrollbar-width:none;-webkit-overflow-scrolling:touch;
 -webkit-mask-image:linear-gradient(90deg,transparent,#000 10px);mask-image:linear-gradient(90deg,transparent,#000 10px)}
.form::-webkit-scrollbar{display:none}
.form i{flex:0 0 auto;scroll-snap-align:end;direction:ltr}
.form i{width:19px;height:19px;border-radius:6px;display:inline-grid;place-items:center;font:600 11px var(--govde);font-style:normal}
.form .G{background:var(--iyi-z);color:var(--iyi)}.form .B{background:var(--yuzey2);color:var(--soluk)}.form .M{background:var(--kotu-z);color:var(--kotu)}
.etiket{display:inline-block;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:550}
.e-iyi{color:var(--iyi);background:var(--iyi-z)}.e-orta{color:var(--orta);background:var(--orta-z)}
.e-kotu{color:var(--kotu);background:var(--kotu-z)}.e-soluk{color:var(--soluk);background:var(--yuzey2)}
.neden ul{margin:4px 0 6px;padding-left:18px}
.neden li{margin:3px 0}
.neden li::marker{color:var(--vurgu)}
.neden-yatti{color:var(--metin2)}
.uyari-kutu{border:2px solid var(--vurgu);border-radius:16px;padding:6px 16px;background:var(--vurgu-z)}
.butce{background:var(--yuzey2);border-radius:12px;padding:8px 12px;font-size:14px}
.karne{font-size:14px;line-height:1.55;background:var(--yuzey2);border-radius:14px;padding:10px 14px;margin:10px 0}
.karne p{margin:4px 0}.karne ul{display:flex;flex-wrap:wrap;gap:6px 14px;list-style:none;padding:0;margin:6px 0}
.karne summary{cursor:pointer;color:var(--vurgu)}
.senaryo{margin:8px 0 2px;padding:8px 12px;border-radius:12px;background:var(--vurgu-z);color:var(--metin2);font-size:14px;line-height:1.5}
.uzman{margin:6px 0 2px;padding:2px 12px;border-left:3px solid var(--vurgu);color:var(--metin2);font-size:14px;line-height:1.55}
.uzman b{color:var(--yazi)}
.uyari-satir{margin:6px 0;padding:8px 12px;border-radius:12px;background:var(--orta-z);color:var(--metin2);font-size:14px}
.gorus{margin:10px 0;padding:12px 14px;border-radius:14px;font-size:14px;line-height:1.55;color:var(--metin2);background:var(--yuzey2)}
.gorus.g1{background:var(--iyi-z)}.gorus.g-1{background:var(--kotu-z)}
.gorus b{color:var(--yazi)}
/* karşılaştırma çubukları */
.kars{margin:12px 0;display:grid;gap:9px}
.kars-s{display:grid;grid-template-columns:46px 1fr 46px;gap:10px;align-items:center;font-size:13px}
.kars-s b{font-weight:650;font-size:14px}
.kars-s b:last-child{text-align:right}
.kars-s span{display:block;text-align:center;color:var(--soluk);font-size:12px;margin-bottom:3px}
.kars-c{display:flex;gap:3px;height:6px}
.kars-c i{border-radius:99px}
.kars-c i:first-child{background:var(--c1)}.kars-c i:last-child{background:var(--c2)}
/* olasılık çubuğu */
.olas{display:flex;gap:2px;height:5px;margin-top:6px;max-width:220px}
.olas i{border-radius:99px}
.olas i:nth-child(1){background:var(--c1)}.olas i:nth-child(2){background:var(--cX)}.olas i:nth-child(3){background:var(--c2)}
.cipler{display:flex;gap:6px;overflow-x:auto;padding:4px 0 6px;scrollbar-width:none}
.cipler::-webkit-scrollbar{display:none}
.cipler button{flex:none;font-size:13px;padding:6px 13px}
.cipler button.secili{background:var(--yazi);color:var(--yuzey)}
.kaydir{overflow-x:auto}
th[data-sirala]{cursor:pointer}
footer{margin-top:36px;padding-bottom:48px;color:var(--soluk);font-size:12px;line-height:1.6}
td details{max-width:calc(100vw - 76px)}
.iyi-yazi{color:var(--iyi);font-weight:600}.kotu-yazi{color:var(--kotu);font-weight:600}
.hareket table td,.hareket table th{text-align:center}.hareket table td:first-child,.hareket table th:first-child{text-align:left}
/* geniş ekran: boşluk kalmasın; kuponlar yan yana dizilir, yazı biraz büyür */
@media(min-width:900px){
 body{font-size:17px}
 h2{font-size:21px}
 #s-kupon{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:0 18px;align-items:start}
 #s-kupon>*{grid-column:1/-1}
 #s-kupon>section.fis{grid-column:auto}
 #s-hareket{display:grid;grid-template-columns:repeat(auto-fill,minmax(520px,1fr));gap:0 18px;align-items:start}
 #s-hareket>*{grid-column:1/-1}
 #s-hareket>section.hareket{grid-column:auto}
}
@media(min-width:1600px){body{font-size:18px}}
@media(max-width:560px){
 body{font-size:15px}
 h3{font-size:23px}
 .imza{font-size:21px}
 section{padding:14px;border-radius:16px;margin:12px 0}
 .fis{padding:0}
 .fis-ust{padding:16px 16px 10px}.fis-risk{padding:0 16px 12px}.fis .bacaklar{padding:0 16px}.fis-alt-kisim{padding:12px 16px 16px}
 .fis-bos{padding:0 16px 16px} .fis-not{padding:0 16px 8px}
 .delik{margin:0 14px}.delik::before{left:-23px}.delik::after{right:-23px}
 .tabela-sayi{gap:6px}.tabela-sayi div{padding:12px 10px}.tabela-sayi b{font-size:24px}
 td,th{padding:9px 4px;font-size:14px}
 nav button{padding:8px 12px;font-size:13px}
}
/* 20.12 revizyon: okunaklı ayraçlar, saat, maç durumu, sekme geçişi, maç kartları */
:root{--cizgi-guclu:rgba(70,52,30,.22)}
td,th{border-bottom-color:var(--cizgi-guclu)}
#ttablo tr[data-gun]:nth-child(even) td,.hakem-tablo tr:nth-child(even) td{background:rgba(120,95,60,.045)}
section ul:not(.cipler):not(.kilit-liste):not(.gun-liste)>li+li{border-top:1px solid var(--cizgi-guclu);padding-top:7px;margin-top:7px}
.saat-kutu{display:flex;flex-direction:column;align-items:center;line-height:1;margin-left:auto;margin-right:14px}
#saat{font:700 23px var(--govde);letter-spacing:.01em;color:var(--yazi);font-variant-numeric:tabular-nums}
.saat-kutu small{font-size:10.5px;margin-top:3px}
.durum:not(:empty){display:inline-block;margin-left:6px;font-size:11px;font-weight:600;padding:1px 8px;border-radius:999px;background:var(--orta-z);color:var(--orta);vertical-align:1px}
tr.bitti .durum{background:var(--yuzey2);color:var(--soluk)}
tr.bitti td{opacity:.55}
tr.canli td:first-child{box-shadow:inset 3px 0 0 var(--orta)}
nav button{transition:background .2s,color .2s,box-shadow .2s}
.sekme.giris{animation:sekme-gir .26s cubic-bezier(.2,.7,.2,1)}
@keyframes sekme-gir{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.gizli-secim{position:absolute!important;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;margin:0;padding:0;border:0}
.mac-kartlar{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:8px;margin:8px 0 12px;max-height:440px;overflow:auto;padding:2px}
.mac-kartlar .gun-baslik{grid-column:1/-1;font-weight:650;font-size:13px;color:var(--soluk);margin:10px 2px 0;padding-bottom:5px;border-bottom:1px solid var(--cizgi-guclu)}
.mac-kartlar .gun-baslik:first-child{margin-top:0}
.mac-kartlar .bos{grid-column:1/-1;color:var(--soluk)}
.mac-kart{display:grid;grid-template-columns:auto 1fr;column-gap:12px;row-gap:2px;text-align:left;border-radius:14px;padding:10px 12px;background:var(--yuzey2);border:1px solid var(--cizgi);color:var(--yazi)}
.mac-kart .saat{grid-row:1/3;align-self:center;font-weight:700;font-size:15px;color:var(--vurgu);font-variant-numeric:tabular-nums}
.mac-kart .ad{font-weight:600;line-height:1.3}
.mac-kart small{font-size:12px;line-height:1.35}
.mac-kart.secili{background:var(--vurgu-z);border-color:var(--vurgu);box-shadow:inset 0 0 0 1px var(--vurgu)}
.ara-satir{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px}
.bitti-sec{font-size:14px;color:var(--metin2);display:flex;align-items:center;gap:6px;cursor:pointer}
.bitti-sec input{margin:0;width:18px;height:18px;accent-color:var(--vurgu)}
.esik{color:var(--metin2)}
section.oneri{border:2px solid var(--vurgu);background:linear-gradient(180deg,var(--vurgu-z),var(--yuzey) 70%)}
section.oneri h2{color:var(--vurgu)}
.gorus-kutu{margin:8px 0;padding:10px 12px;border-radius:12px;font-size:14px;line-height:1.5;background:var(--yuzey2);border-left:4px solid var(--soluk)}
.gorus-kutu.iyi{background:var(--iyi-z);border-left-color:var(--iyi)}
.gorus-kutu.orta{background:var(--orta-z);border-left-color:var(--orta)}
.gorus-kutu.kotu{background:var(--kotu-z);border-left-color:var(--kotu)}
.gorus-kutu .risk-not{color:var(--kotu);font-weight:500}
.kisa-neden{color:var(--metin2);font-weight:400}
/* kutucuklar (kullanıcı isteği, 20.12: puan durumundaki G/B/M kutuları gibi) */
.cipler-s{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}
.cip{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:7px;font:600 12px/1.5 var(--govde);
 background:var(--yuzey2);color:var(--metin2);border:1px solid var(--cizgi)}
.cip.iyi{background:var(--iyi-z);color:var(--iyi);border-color:transparent}
.cip.kotu{background:var(--kotu-z);color:var(--kotu);border-color:transparent}
.cip.orta{background:var(--orta-z);color:var(--orta);border-color:transparent}
.cip.soluk{font-weight:500;color:var(--soluk)}
ul.haber-kisa{list-style:none;padding:0;margin:6px 0 0}
ul.haber-kisa li{font-size:13px;font-weight:400;line-height:1.45;margin:3px 0;color:var(--metin2)}
div.haber-kisa{margin:8px 0}
.ihtimal{display:inline-flex;gap:4px}
.ihtimal .kutu{display:inline-flex;flex-direction:column;align-items:center;min-width:46px;padding:3px 6px;border-radius:8px;
 background:var(--yuzey2);font-size:13.5px;line-height:1.2;color:var(--metin2)}
.ihtimal .kutu small{font-size:10.5px;font-weight:600}
.ihtimal .kutu.en{background:var(--vurgu);color:var(--ana-yazi)}
.ihtimal .kutu.en small{color:var(--ana-yazi);opacity:.85}
.gun-not{margin:14px 2px 0}
.lig-blok h4{margin:18px 0 4px;font-size:15.5px;font-weight:650}.lig-blok:first-of-type h4{margin-top:6px}
.lig-blok h4 small{font-weight:500;margin-left:4px}
h2 small{font-weight:500;font-size:13px;margin-left:6px}
.gun-liste{list-style:none;padding:0;margin:0}
.gun-mac{display:grid;grid-template-columns:72px 1fr auto;column-gap:12px;align-items:center;padding:10px 4px;border-top:1px solid var(--cizgi-guclu)}
.gun-mac .saat{font-weight:700;color:var(--vurgu);font-variant-numeric:tabular-nums;line-height:1.2}
.gun-mac .saat .durum:not(:empty){display:block;margin:3px 0 0;width:max-content}
.gun-mac .takimlar{font-weight:600;line-height:1.35}
.gun-mac .takimlar small{display:block;font-weight:400;font-size:12px}
.gun-mac .ihtimal{font-size:13px;color:var(--metin2);white-space:nowrap;font-variant-numeric:tabular-nums}
.gun-mac.bitti{opacity:.5}
.gun-mac.canli{background:linear-gradient(90deg,var(--orta-z),transparent 60%);border-radius:10px}
@media(max-width:560px){.gun-mac{grid-template-columns:56px 1fr}.gun-mac .ihtimal{grid-column:2;margin-top:3px}}
.neden.sade .tercih{font-weight:600;color:var(--vurgu)}
.neden.sade ul{margin:6px 0 0;padding-left:18px}.neden.sade li{margin:3px 0;line-height:1.45}
.hakem-kisa{color:var(--metin2)}
.son-hali{background:var(--iyi-z);color:var(--iyi);padding:9px 14px!important;margin:0 16px 10px;border-radius:12px}
@media(max-width:560px){.saat-kutu{margin-right:8px}#saat{font-size:19px}.imza{font-size:21px}}
/* gece modu ve yazı boyutu */
html[data-tema='koyu']{color-scheme:dark;--zemin:#17130F;--yuzey:#221C16;--yuzey2:#2C251D;--cizgi:rgba(240,225,200,.10);
 --cizgi-guclu:rgba(240,225,200,.18);--yazi:#F2E9DC;--metin2:#D8CBB8;--soluk:#A6988A;--vurgu:#62B5A5;--vurgu-z:#1E3833;
 --iyi:#6CC592;--iyi-z:#1C3226;--orta:#E2AC5A;--orta-z:#3A2C17;--kotu:#E57D72;--kotu-z:#3E211D;--cX:#5A5046;
 --golge:0 1px 2px rgba(0,0,0,.35),0 10px 30px rgba(0,0,0,.3);--ust:rgba(23,19,15,.88);--ana-yazi:#0F1F1B}
html[data-tema='koyu'] #ttablo tr[data-gun]:nth-child(even) td,html[data-tema='koyu'] .hakem-tablo tr:nth-child(even) td{background:rgba(255,240,220,.03)}
html[data-yazi='1'] main,html[data-yazi='1'] .panel-ic{zoom:1.12}
html[data-yazi='2'] main,html[data-yazi='2'] .panel-ic{zoom:1.25}
.ayar{display:flex;gap:4px;margin-right:12px}
.ayar button{width:38px;height:38px;padding:0;border-radius:12px;font:700 15px var(--govde);color:var(--metin2);background:var(--yuzey2);display:inline-flex;align-items:center;justify-content:center}
.ayar .gunes{display:none}html[data-tema='koyu'] .ayar .gunes{display:block}html[data-tema='koyu'] .ayar .ay{display:none}
/* paylaş */
.fis-dugmeler{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
button.paylas{padding:10px 18px;font-weight:600}
/* maç adı tıklanır */
.mac-ac{cursor:pointer;text-decoration:underline;text-decoration-color:var(--cizgi-guclu);text-underline-offset:3px}
.mac-ac:hover{color:var(--vurgu);text-decoration-color:var(--vurgu)}
/* maç sayfası */
.panel:not([hidden]){position:fixed;inset:0;z-index:30;background:rgba(20,14,8,.45);display:flex;justify-content:center;align-items:flex-end}
@media(min-width:701px){.panel:not([hidden]){align-items:center}}
.panel-ic{position:relative;background:var(--yuzey);color:var(--yazi);width:min(720px,100%);max-height:88vh;overflow:auto;border-radius:22px 22px 0 0;
 padding:22px 20px calc(22px + env(safe-area-inset-bottom));box-shadow:var(--golge);animation:panel-gir .24s cubic-bezier(.2,.7,.2,1)}
@media(min-width:701px){.panel-ic{border-radius:22px}}
@keyframes panel-gir{from{transform:translateY(24px);opacity:0}to{transform:none;opacity:1}}
.panel-ic .kapat{position:sticky;float:right;top:0;width:40px;height:40px;padding:0;border-radius:50%;font-size:24px;line-height:1;margin:-6px -6px 0 8px}
body.panel-acik{overflow:hidden}
.ms-ust{margin:2px 0 10px;color:var(--metin2)}
.ms-sayilar{display:grid;grid-template-columns:repeat(auto-fit,minmax(78px,1fr));gap:6px;margin:10px 0}
.ms-sayilar div{background:var(--yuzey2);border-radius:12px;padding:8px 6px;text-align:center}
.ms-sayilar b{display:block;font-size:18px}.ms-sayilar small{font-size:11.5px}
.ms-form{margin:4px 0;display:flex;align-items:center;gap:8px}.ms-form span:first-child{min-width:9em;font-weight:600}
.ms-h{font-size:15px;margin:16px 0 4px;font-weight:650}
.ms-liste{list-style:none;padding:0;margin:0}
.ms-liste li{padding:8px 0;border-top:1px solid var(--cizgi-guclu);line-height:1.4}
.ms-o{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:999px;background:var(--vurgu-z);color:var(--vurgu);font-weight:700;font-size:13px}
.ms-tablo td,.ms-tablo th{padding:7px 4px;font-size:13.5px}
/* telefonda alt menü */
.alt-menu,.diger-menu{display:none}
@media(max-width:700px){
 nav[aria-label='Sekmeler']{display:none}
 .alt-menu{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:20;gap:4px;background:var(--ust);
  backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);border-top:1px solid var(--cizgi-guclu);
  padding:6px 6px calc(6px + env(safe-area-inset-bottom))}
 .alt-menu button{flex:1;border-radius:12px;padding:10px 2px;font:600 12.5px var(--govde);color:var(--soluk);background:none;line-height:1.2}
 .alt-menu button.secili{color:var(--vurgu);background:var(--vurgu-z)}
 body{padding-bottom:calc(68px + env(safe-area-inset-bottom))}
 .diger-menu:not([hidden]){display:block;position:fixed;inset:0;z-index:19;background:rgba(20,14,8,.3)}
 .diger-ic{position:absolute;left:8px;right:8px;bottom:calc(70px + env(safe-area-inset-bottom));background:var(--yuzey);border-radius:18px;
  padding:8px;box-shadow:var(--golge);display:grid;gap:2px;animation:panel-gir .2s cubic-bezier(.2,.7,.2,1)}
 .diger-ic button{text-align:left;padding:13px 14px;border-radius:12px;font:600 15px var(--govde);background:none;color:var(--yazi)}
 .diger-ic button.secili{background:var(--vurgu-z);color:var(--vurgu)}
 .ayar button{width:34px;height:34px;font-size:14px}.ayar{margin-right:6px}
 .gnc{display:none} .imza{font-size:19px}
}
@media(prefers-reduced-motion:reduce){*{transition:none!important}.sekme.giris,.panel-ic,.diger-ic{animation:none}}
"""


def kurulum_betigi(python, betik):
    q = lambda x: str(x).replace("'", "''")
    komut = f'"{q(python)}" "{q(betik)}" --oto'
    return ("$ErrorActionPreference='Stop';"
            f"$a=New-ScheduledTaskAction -Execute '{q(python)}' -Argument '\"{q(betik)}\" --oto';"
            "$t=@((New-ScheduledTaskTrigger -Daily -At '12:00'),"
            "(New-ScheduledTaskTrigger -Daily -At '21:30'));"
            "$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries;"
            f"Register-ScheduledTask -TaskName '{AD}' -Action $a -Trigger $t -Settings $s -Force | Out-Null;"
            "Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' "
            f"-Name '{AD}' -Value '{komut}'")


def powershell(komut):
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", komut],
                   check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def kur():
    dizin = Path(os.environ["LOCALAPPDATA"]) / AD
    hedef = dizin / f"{AD}.pyw"
    kaynak = Path(__file__).resolve()
    if kaynak != hedef.resolve():
        dizin.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(kaynak, hedef)
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    powershell(kurulum_betigi(pythonw if pythonw.exists() else sys.executable, hedef))
    return dizin


def kaydet_ve_ac(yol, icerik, ac):
    yol.write_text(icerik, encoding="utf-8")
    if ac:
        webbrowser.open(yol.as_uri())


def sakat_anahtari(sor):
    dosya = veri_klasoru() / "anahtar.txt"
    if dosya.exists():
        return dosya.read_text(encoding="utf-8").strip()
    if not sor:
        return ""
    try:
        import tkinter
        from tkinter import simpledialog
        pencere = tkinter.Tk()
        pencere.withdraw()
        webbrowser.open("https://bigballsdata.com/injuries-api")
        x = simpledialog.askstring(
            "Sakat listesi anahtarı",
            "La Liga, Serie A, Bundesliga ve Ligue 1 sakatlıkları için ücretsiz anahtar gerekiyor.\n"
            "Açılan sitede 'Get API key, free' düğmesiyle anahtar al ve buraya yapıştır.\n"
            "Bu pencere bir kez sorulur.\n\nİstemiyorsan İptal'e bas.", parent=pencere)
        pencere.destroy()
    except Exception as h:
        UYARILAR.append(f"Anahtar penceresi açılamadı: {h}")
        return ""
    x = (x or "").strip()
    if x:
        dosya.write_text(x, encoding="utf-8")
    return x


def api_anahtari(sor):
    dosya = veri_klasoru() / "apisports.txt"
    if dosya.exists():
        return dosya.read_text(encoding="utf-8").strip()
    if not sor:
        return ""
    try:
        import tkinter
        from tkinter import simpledialog
        pencere = tkinter.Tk()
        pencere.withdraw()
        x = simpledialog.askstring(
            "Güncel sakat listesi (isteğe bağlı, ÜCRETLİ)",
            "API-Football'un ücretli planı (aylık 16 dolar + KDV) güncel sakat ve cezalı listesi verir.\n"
            "Aldıysan anahtarı yapıştır: dashboard.api-football.com\n\n"
            "Ödemek istemiyorsan İptal'e bas; uygulama ücretsiz kaynaklarla çalışır.", parent=pencere)
        pencere.destroy()
    except Exception as h:
        UYARILAR.append(f"Anahtar penceresi açılamadı: {h}")
        return ""
    x = (x or "").strip()
    dosya.write_text(x, encoding="utf-8")  # boş dosya: bir daha sorma
    return x


def yz_anahtari(sor):
    dosya = veri_klasoru() / "yz.txt"
    if dosya.exists():
        return dosya.read_text(encoding="utf-8").strip()
    if not sor:
        return ""
    try:
        import tkinter
        from tkinter import simpledialog
        pencere = tkinter.Tk()
        pencere.withdraw()
        x = simpledialog.askstring(
            "Yapay zeka kadro kontrolü (isteğe bağlı, ÜCRETLİ)",
            "Claude, kupondaki maçların haberlerini okuyup her seçime 'kalsın' veya 'çıkar' der.\n"
            "Kullandıkça ücretlidir: en fazla 8 maç için günde yaklaşık 30 sent (tahmin).\n"
            "Anahtar: platform.claude.com (harcama sınırı koy)\n\nÖdemek istemiyorsan İptal'e bas.",
            parent=pencere)
        pencere.destroy()
    except Exception as h:
        UYARILAR.append(f"Anahtar penceresi açılamadı: {h}")
        return ""
    x = (x or "").strip()
    dosya.write_text(x, encoding="utf-8")  # boş dosya: bir daha sorma
    return x


def gemini_anahtari():
    """Ücretsiz yapay zeka (Google Gemini, ücretsiz katman): aistudio.google.com/apikey adresinden alınan anahtar."""
    dosya = veri_klasoru() / "gemini.txt"
    try:
        return dosya.read_text(encoding="utf-8").strip() if dosya.exists() else ""
    except Exception:
        return ""


_GEMINI = {"model": None, "son": 0.0, "kota": False, "hata": "", "adaylar": []}
HABER_SAYAC = Counter()  # yapay zekaya giden haberler: tamamı okunan / yalnız başlığı olan


def gemini_modeli(anahtar):
    """Ücretsiz katmanda en çok istek hakkı olan güncel “flash-lite” modeli (listeden seçilir, adı değişse de bulunur)."""
    if _GEMINI["model"]:
        return _GEMINI["model"]
    adlar = []
    try:
        istek = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                                       headers={"x-goog-api-key": anahtar})
        with urllib.request.urlopen(istek, timeout=30) as r:
            for x in json.loads(r.read()).get("models", []):
                if "generateContent" in x.get("supportedGenerationMethods", []):
                    adlar.append(x["name"].split("/", 1)[-1])
    except Exception as h:
        ayrinti = ""
        if isinstance(h, urllib.error.HTTPError):
            try:
                ayrinti = json.loads(h.read()).get("error", {}).get("message", "")[:160]
            except Exception:
                pass
        _GEMINI["hata"] = f"{h} {ayrinti}".strip()

    def surum(ad):
        g = re.search(r"gemini-(\d+(?:\.\d+)?)", ad)
        return float(g[1]) if g else 0

    lite = [a for a in adlar if "flash-lite" in a and "preview" not in a and "exp" not in a and "tts" not in a
            and "image" not in a and "live" not in a]
    _GEMINI["model"] = max(lite, key=surum) if lite else "gemini-2.5-flash-lite"
    flash = [a for a in adlar if re.fullmatch(r"gemini-\d+(?:\.\d+)?-flash(?:-lite)?(?:-\d+)?", a)]
    _GEMINI["adaylar"] = [a for a in sorted(lite, key=surum, reverse=True) + sorted(
        (a for a in flash if "lite" not in a), key=surum, reverse=True) if a != _GEMINI["model"]]
    return _GEMINI["model"]


def gemini_sor(anahtar, soru):
    """(cevap metni, []) — ücretsiz katmanın dakikada 15 isteğine uymak için istekler arasında en az 4.5 sn."""
    if _GEMINI["kota"]:
        raise RuntimeError("Gemini'nin bugünkü ücretsiz hakkı doldu")
    bekle = 4.5 - (time.time() - _GEMINI["son"])
    if bekle > 0:
        time.sleep(bekle)
    govde = {"contents": [{"role": "user", "parts": [{"text": soru}]}],
             "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1500, "responseMimeType": "application/json"}}
    for deneme in range(4):  # yoğunlukta (500/503) bekleyip yeniden dene; ikinci denemeden sonra yedek modele geç
        istek = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_modeli(anahtar)}:generateContent",
            data=json.dumps(govde).encode(), headers={"x-goog-api-key": anahtar, "content-type": "application/json"})
        try:
            with urllib.request.urlopen(istek, timeout=60) as r:
                v = json.loads(r.read())
            break
        except urllib.error.HTTPError as h:
            if h.code == 429:
                _GEMINI["kota"] = True
                raise
            if h.code not in (500, 502, 503, 504) or deneme == 3:
                raise
            if deneme >= 1 and _GEMINI["adaylar"]:
                _GEMINI["model"] = _GEMINI["adaylar"].pop(0)
            time.sleep(6 * (deneme + 1))
        finally:
            _GEMINI["son"] = time.time()
    metin = "".join(p_.get("text", "") for c in v.get("candidates", [])[:1]
                    for p_ in (c.get("content") or {}).get("parts", []))
    return metin.strip(), []


def yz_sor(anahtar, soru, ucretsiz=False):
    """(cevap metni, [(başlık, adres)])"""
    if ucretsiz:  # Google Gemini (ücretsiz katman)
        return gemini_sor(anahtar, soru)
    mesajlar = [{"role": "user", "content": soru}]
    metin, kaynaklar = "", {}
    for _ in range(3):  # arama uzarsa (pause_turn) devam et
        govde = {"model": "claude-haiku-5-5", "max_tokens": 1500, "messages": mesajlar,
                 "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]}
        istek = urllib.request.Request(
            "https://api.anthropic.com/v1/messages", data=json.dumps(govde).encode(),
            headers={"x-api-key": anahtar, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(istek, timeout=120) as r:
            v = json.loads(r.read())
        for blok in v.get("content", []):
            if blok.get("type") == "text":
                metin += blok.get("text", "")
                for c in blok.get("citations") or []:
                    if str(c.get("url", "")).startswith("https://"):
                        kaynaklar[c["url"]] = c.get("title") or c["url"]
        if v.get("stop_reason") != "pause_turn":
            break
        mesajlar.append({"role": "assistant", "content": v["content"]})
    return metin.strip(), [(b, u) for u, b in kaynaklar.items()][:5]


def yz_bolumu(kayit, anahtar, simdi):
    """Kupondaki maçları haberlere göre denetler; aynı gün aynı soru tekrar ücretlenmez."""
    maclar = {}
    for _, k in kayit:
        for m, x in k[2]:
            maclar.setdefault((m["HomeTeam"], m["AwayTeam"], m["Date"]), []).append(x[0])
    if not maclar:
        return ""
    dosya = veri_klasoru() / "yz_onbellek.json"
    try:
        onbellek = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        onbellek = {}
    e, kartlar = html.escape, ""
    for (ev, dep, gun), secimler in list(maclar.items())[:8]:
        secimler = sorted(set(secimler))
        anahtar_ = f"{simdi:%Y-%m-%d}|{ev}|{dep}|{';'.join(secimler)}"
        if anahtar_ not in onbellek:
            soru = (f"{gun} tarihli {ev} - {dep} futbol maçının güncel sakat, cezalı ve muhtemel ilk 11 "
                    f"haberlerini ara. Şu bahis seçimlerini değerlendir: {', '.join(secimler)}. "
                    "Her seçim için tek satır yaz: seçim, KALSIN / ÇIKAR / EMİN DEĞİLİM, kısa gerekçe. "
                    "Gerekçede yalnızca bulduğun haberlerde yazanı kullan; haber bulamazsan EMİN DEĞİLİM de. "
                    "Sade Türkçe, giriş cümlesi yok.")
            try:
                onbellek[anahtar_] = yz_sor(anahtar, soru)
            except Exception as h:
                UYARILAR.append(f"Yapay zeka kontrolü yapılamadı: {h}")
                break
        metin, kaynaklar = onbellek[anahtar_]
        bag = " · ".join(f"<a style='color:var(--vurgu)' target='_blank' rel='noopener' href='{e(u)}'>{e(b)}</a>"
                         for b, u in kaynaklar)
        kartlar += (f"<p><b>{e(gun)} {e(ev)} - {e(dep)}</b><br>{e(metin).replace(chr(10), '<br>')}<br>"
                    f"<small>Kaynaklar: {bag or 'yok'}</small></p>")
    try:
        dosya.write_text(json.dumps(onbellek, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    if not kartlar:
        return ""
    return ("<section><h2>Yapay zeka kadro kontrolü</h2><p><small>Yapay zeka haberleri yanlış okuyabilir; "
            "oynamadan önce kaynağa bak. Bu değerlendirme kazanç garantisi değildir.</small></p>"
            + kartlar + "</section>")


# ---------- Takvim ve durum yorumu: istatistiğin göremediği bağlam ----------
KUPALAR = {"ENG_CUP_efl-cup": "İngiltere Lig Kupası", "ENG_CUP_fa-cup": "FA Cup", "ESP_CUP_copa-del-rey": "İspanya Kral Kupası",
           "ITA_CUP_coppa-italia": "İtalya Kupası", "GER_CUP_dfb-pokal": "Almanya Kupası",
           "FRA_CUP_coupe-de-france": "Fransa Kupası", "NED_CUP_knvb-beker": "Hollanda Kupası",
           "POR_CUP_taca-de-portugal": "Portekiz Kupası", "SCO_CUP_league-cup": "İskoçya Lig Kupası",
           "SCO_CUP_scottish-cup": "İskoçya Kupası", "SUI_CUP_swiss-cup": "İsviçre Kupası"}
LIG_KUPALARI = {"E0": ("ENG_CUP_efl-cup", "ENG_CUP_fa-cup"), "E1": ("ENG_CUP_efl-cup", "ENG_CUP_fa-cup"),
                "E2": ("ENG_CUP_efl-cup", "ENG_CUP_fa-cup"), "E3": ("ENG_CUP_efl-cup", "ENG_CUP_fa-cup"),
                "SP1": ("ESP_CUP_copa-del-rey",), "I1": ("ITA_CUP_coppa-italia",), "D1": ("GER_CUP_dfb-pokal",),
                "F1": ("FRA_CUP_coupe-de-france",), "N1": ("NED_CUP_knvb-beker",), "N2": ("NED_CUP_knvb-beker",),
                "P1": ("POR_CUP_taca-de-portugal",), "SC0": ("SCO_CUP_league-cup", "SCO_CUP_scottish-cup"),
                "CH": ("SUI_CUP_swiss-cup",), "D2": ("GER_CUP_dfb-pokal",), "D3": ("GER_CUP_dfb-pokal",),
                "I2": ("ITA_CUP_coppa-italia",), "P2": ("POR_CUP_taca-de-portugal",),
                "SC1": ("SCO_CUP_league-cup", "SCO_CUP_scottish-cup"), "E4": ("ENG_CUP_fa-cup",)}
_DUR = set("fc cf sc ac as afc rc rcd sv vfb vfl losc rb cd ud sd ss us de del la club calcio bk fk sk ogc stade tsg clube "
           "ca sl nk gnk hnk kv krc kaa rsc cp bv bsc fsv ssc acf aj hsc cfc sad jk if ik aik bc sp sco 29 04 05 07 1899 "
           "1909 1846 1860 1907 1913 1900 1".split())
_GENEL = set("united city town athletic atletico rovers wanderers county real sporting olympique dynamo dinamo deportivo "
             "vitoria racing union inter borussia eintracht hamburger red star saint st new royal sparta slavia".split())
_EK = set("city united town rotterdam vigo viseu athletic albion rovers county hotspur wanderers".split())
_TAKMA = {"atleti": "atletico madrid", "psg": "paris saint germain", "paris sg": "paris saint germain",
          "inter": "internazionale",
          "bayern munchen": "bayern munich", "b dortmund": "borussia dortmund", "olympique lyonnais": "lyon",
          "olympique marseille": "marseille", "crvena zvezda": "red star belgrade", "man utd": "manchester united",
          "man city": "manchester city", "man united": "manchester united", "sheffield weds": "sheffield wednesday",
          "leverkusen": "bayer leverkusen", "m gladbach": "borussia monchengladbach",
          "nott m forest": "nottingham forest", "spurs": "tottenham", "tottenham hotspur": "tottenham",
          "wolves": "wolverhampton", "copenhagen": "kobenhavn", "f c kobenhavn": "kobenhavn", "az alkmaar": "az",
          "union sg": "union st gilloise", "s bratislava": "slovan bratislava", "sheff utd": "sheffield united",
          "sheff wed": "sheffield wednesday", "qpr": "queens park rangers"}


def ad_anahtari(ad, avrupa=False):
    """Aynı takımın farklı turnuvalardaki yazımlarını eşlemek için sade anahtar."""
    s = unicodedata.normalize("NFKD", ad.replace("ı", "i").replace("İ", "I")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()
    if avrupa and s == "paris":
        s = "paris saint germain"
    s = _TAKMA.get(s, s)
    s = " ".join(w for w in s.split() if w not in _DUR) or s
    return _TAKMA.get(s, s)


def ad_esle(lig_adlari, diger_adlar, avrupa=False):
    """Lig takımı -> diğer turnuvadaki adları. Önce birebir; yoksa tek ve belirgin bir eşleşme."""
    kl = {t: ad_anahtari(t) for t in lig_adlari}
    kd = {}
    for n in diger_adlar:
        kd.setdefault(ad_anahtari(n, avrupa), []).append(n)
    lig_k, cikti = set(kl.values()), {}
    for t, k in kl.items():
        if k in kd:
            cikti[t] = kd[k]
            continue
        a, aday = set(k.split()), []
        for k2, adlar in kd.items():
            if k2 in lig_k:
                continue
            b = set(k2.split())
            kucuk, buyuk = (a, b) if len(a) <= len(b) else (b, a)
            ek = buyuk - kucuk
            if (kucuk <= buyuk and len(ek) <= 1 and all(len(w) >= 4 and w not in _GENEL for w in kucuk)
                    and (kucuk is b or ek <= _EK)):
                aday.append(adlar)
        if len(aday) == 1:
            cikti[t] = aday[0]
    return cikti


YURTICI_ADAY = ("T1", "E0", "SP1", "I1", "D1", "F1", "N1", "P1", "B1", "SC0", "G1", "HR", "PL", "CH")


def takvim_kur(gelecek, ham, kod, klasor):
    """Dönüş: (takvim, yurtici, ham_ek).
    takvim: (lig, takım) -> [(tarih, turnuva, rakip, attığı, yediği)] lig, kupa ve Avrupa birlikte; oynanmamışta skor None.
    yurtici: (Avrupa kupası, takım) -> (lig, ligdeki adı). ham_ek: Avrupa takımlarının lig sonuçları için ek yüklenenler."""
    def oku_(klasor_adi, dosya):
        try:
            v = indir(f"{SITE}/{klasor_adi}/{dosya}_{kod}.csv", klasor)
            return list(csv.DictReader(io.StringIO(v.decode("utf-8-sig"))))
        except Exception:
            return []

    def maclar_(klasor_adi):
        v = []
        for dosya in ("results", "fixtures"):
            for x in oku_(klasor_adi, dosya):
                try:
                    v.append((date.fromisoformat(x["date"][:10]), x["home"], x["away"],
                              sayi(x.get("ft_home")), sayi(x.get("ft_away"))))
                except (KeyError, ValueError):
                    pass
        return v

    ligler = {m["Div"] for m in gelecek if m["Div"] not in AVRUPA}
    avrupa_takim = {(m["Div"], m[k]) for m in gelecek if m["Div"] in AVRUPA for k in ("HomeTeam", "AwayTeam")}
    ham_ek, yurtici = {}, {}
    if avrupa_takim:
        eksik = [l for l in YURTICI_ADAY if l not in ham]
        def yukle(l):
            try:
                return l, sonuclar(l, kod, klasor, 2)
            except Exception:
                return l, []
        with ThreadPoolExecutor(6) as h:
            ham_ek = {l: v for l, v in h.map(yukle, eksik) if v}
        for l in YURTICI_ADAY:
            v = ham.get(l) or ham_ek.get(l) or []
            adlar = {r[k] for r in v for k in ("HomeTeam", "AwayTeam")}
            es = ad_esle(adlar, {t for _, t in avrupa_takim}, True)
            for t, karsilik in es.items():
                for lig_a, ta in avrupa_takim:
                    if ta in karsilik and (lig_a, ta) not in yurtici:
                        yurtici[(lig_a, ta)] = (l, t)
                        ligler.add(l)
    if not ligler:
        return {}, yurtici, ham_ek
    isler = [(KLASORLER[k], LIGLER[k]) for k in AVRUPA]
    isler += [(c, KUPALAR[c]) for c in dict.fromkeys(c for l in ligler for c in LIG_KUPALARI.get(l, ()))]
    with ThreadPoolExecutor(6) as h:
        turnuvalar = list(zip(isler, h.map(lambda x: maclar_(x[0]), isler)))
    takvim = {}
    for lig in ligler:
        lig_mac = ham.get(lig) or ham_ek.get(lig) or []
        adlar = {m[k] for m in gelecek if m["Div"] == lig for k in ("HomeTeam", "AwayTeam")}
        adlar |= {r[k] for r in lig_mac for k in ("HomeTeam", "AwayTeam")}
        for r in lig_mac:
            g, h_, a_ = tarih(r["Date"]), sayi(r.get("FTHG")), sayi(r.get("FTAG"))
            if g:
                takvim.setdefault((lig, r["HomeTeam"]), []).append((g, "lig", r["AwayTeam"], h_, a_))
                takvim.setdefault((lig, r["AwayTeam"]), []).append((g, "lig", r["HomeTeam"], a_, h_))
        for (klasor_adi, ad), maclar in turnuvalar:
            if klasor_adi in KUPALAR and klasor_adi not in LIG_KUPALARI.get(lig, ()):
                continue
            es = ad_esle(adlar, {x for _, a, b, _, _ in maclar for x in (a, b)}, klasor_adi not in KUPALAR)
            for t, karsilik in es.items():
                for g, a, b, fh, fa in maclar:
                    if a in karsilik:
                        takvim.setdefault((lig, t), []).append((g, ad, b, fh, fa))
                    elif b in karsilik:
                        takvim.setdefault((lig, t), []).append((g, ad, a, fa, fh))
    temiz = {}
    for k, v in takvim.items():
        lig_gunleri = {x[0] for x in v if x[1] == "lig"}
        supheli = {x[1] for x in v if x[1] != "lig" and x[0] in lig_gunleri}
        if supheli:
            DENETIM["şüpheli takvim eşleşmesi"] += len(supheli)
        temiz[k] = sorted({x for x in v if x[1] not in supheli}, key=lambda x: (x[0], x[1]))
    return temiz, yurtici, ham_ek


def bahis_tarafi(ad):
    """Taraf bahsi hangi takımı destekliyor: 0 ev sahibi, 1 deplasman, None ikisi de değil."""
    if ad.startswith("Ev sahibi") or ad.endswith((" 1", "1X")) or "sonucu 1" in ad:
        return 0
    if ad.startswith("Deplasman") or ad.endswith((" 2", "X2")) or "sonucu 2" in ad:
        return 1
    return None


def puan_tablosu(maclar):
    tablo_ = {}
    for r in maclar:
        h, a = sayi(r.get("FTHG")), sayi(r.get("FTAG"))
        if h is None or a is None:
            continue
        for t, f, y in ((r["HomeTeam"], h, a), (r["AwayTeam"], a, h)):
            x = tablo_.setdefault(t, [0, 0, 0])
            x[0] += 3 if f > y else 1 if f == y else 0
            x[1] += f - y
            x[2] += 1
    sira = sorted(tablo_, key=lambda t: (-tablo_[t][0], -tablo_[t][1]))
    return tablo_, sira


def _puan(f, a):
    return 3 if f > a else 1 if f == a else 0


def _sayi_eki(n):
    """3'ü, 2'si gibi: sayının iyelik eki."""
    return {0: "ı", 1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u", 10: "u"}.get(int(n), "i")


def form_ozeti(lig, takim, maclar, olaylar, detay, gun, yer):
    """Bir takımın formunu sadece puanla değil, NASIL aldığıyla yorumlar: rakiplerin gücü, farklar, isabetli şut
    üstünlüğü, geri dönüşler. Dönüş: (cümle, son 5 puan, son 5 maçta maç başına gol, rakip zorluğuna göre fark) ya da None."""
    once = [r for r in maclar if tarih(r.get("Date")) and tarih(r["Date"]) < gun
            and sayi(r.get("FTHG")) is not None and sayi(r.get("FTAG")) is not None]
    v = []
    for r in once:
        if takim not in (r["HomeTeam"], r["AwayTeam"]):
            continue
        ev = r["HomeTeam"] == takim
        k, o = ("H", "A") if ev else ("A", "H")
        v.append({"t": tarih(r["Date"]), "f": sayi(r[f"FT{k}G"]), "a": sayi(r[f"FT{o}G"]), "ev": ev,
                  "rakip": r["AwayTeam"] if ev else r["HomeTeam"], "sf": sayi(r.get(f"{k}ST")), "sa": sayi(r.get(f"{o}ST")),
                  "if": sayi(r.get(f"HT{k}G")), "ia": sayi(r.get(f"HT{o}G"))})
    v.sort(key=lambda x: x["t"])
    if len(v) < 5:
        return None
    son5 = v[-5:]
    p5 = sum(_puan(x["f"], x["a"]) for x in son5)
    g = sum(x["f"] > x["a"] for x in son5)
    b = sum(x["f"] == x["a"] for x in son5)
    at, ye = sum(x["f"] for x in son5), sum(x["a"] for x in son5)
    sezon = sum(_puan(x["f"], x["a"]) for x in v) / len(v)
    # rakip zorluğu: ortalama bir takımın bu rakiplerden (bu sahalarda) alması beklenen puan
    tablo_, sira = puan_tablosu(once)
    n = len(sira)
    lig_puan = sum(x[0] for x in tablo_.values()) / max(1, sum(x[2] for x in tablo_.values()) / 2)  # maç başına toplam puan
    ev_p = [_puan(sayi(r["FTHG"]), sayi(r["FTAG"])) for r in once]
    dep_p = [_puan(sayi(r["FTAG"]), sayi(r["FTHG"])) for r in once]
    ev_avantaj = (sum(ev_p) / len(ev_p) - sum(dep_p) / len(dep_p)) / 2 if once else 0.3
    beklenen = 0.0
    for x in son5:
        r_ppg = tablo_[x["rakip"]][0] / tablo_[x["rakip"]][2] if x["rakip"] in tablo_ else lig_puan / 2
        beklenen += min(2.7, max(0.3, lig_puan - r_ppg + (ev_avantaj if x["ev"] else -ev_avantaj)))
    fark = p5 - beklenen
    duzeltilmis = ("gerçekten formda" if fark >= 4 else "iyi gidiyor" if fark >= 1.5 else "kötü gidiyor" if fark <= -1.5
                   else "rakiplerine göre normal")
    if fark <= -4:
        duzeltilmis = "çok kötü gidiyor"
    etiket = ("çok formda" if p5 >= 12 else "formda" if p5 >= 9 else "formsuz" if p5 <= 3
              else "zor bir dönemde" if p5 <= 5 else "orta formda")
    yazi = [f"{takim}: son 5 lig maçında {g} galibiyet, {b} beraberlik, {5 - g - b} mağlubiyet ({p5} puan, "
            f"{at:.0f}-{ye:.0f} gol)."]
    # nasıl aldı
    rahat = sum(x["f"] - x["a"] >= 2 for x in son5)
    kil = sum(x["f"] - x["a"] == 1 for x in son5)
    nasil = []
    if g:
        nasil.append(f"{g} galibiyetin {rahat}'{_sayi_eki(rahat)} 2+ farkla, {kil}'{_sayi_eki(kil)} tek farkla"
                     if rahat or kil else "")
    sut = [(x["sf"], x["sa"]) for x in son5 if x["sf"] is not None and x["sa"] is not None]
    if len(sut) >= 3:
        sf = sum(a for a, _ in sut) / len(sut)
        sa = sum(b_ for _, b_ in sut) / len(sut)
        if sf - sa >= 1.5:
            nasil.append(f"maçlara hakim: maç başına {sf:.1f} isabetli şut çekip rakibine {sa:.1f} çektirdi")
        elif sa - sf >= 1.5:
            nasil.append(f"rakiplerine daha çok pozisyon verdi: maç başına {sf:.1f} isabetli şut çekip rakibine {sa:.1f} çektirdi")
        sansli = [x for x in son5 if x["sf"] is not None and x["sa"] is not None and x["f"] > x["a"] and x["sf"] < x["sa"]]
        if len(sansli) >= 2:
            nasil.append(f"{len(sansli)} galibiyetinde rakibinden az isabetli şut çekti, sonuçlar biraz şanslı")
    donus = sum(1 for x in son5 if x["if"] is not None and x["if"] < x["ia"] and x["f"] >= x["a"])
    kayip = sum(1 for x in son5 if x["if"] is not None and x["if"] > x["ia"] and x["f"] <= x["a"])
    if donus:
        nasil.append(f"{donus} maçta geriye düştüğü halde kaybetmedi (karakterli)")
    if kayip:
        nasil.append(f"{kayip} maçta devreyi önde kapatıp kazanamadı (sonunu getiremiyor)")
    if at + ye >= 18:
        nasil.append("maçları bol gollü geçiyor")
    elif at + ye <= 8:
        nasil.append("maçları az gollü geçiyor")
    nasil = [x for x in nasil if x]
    if nasil:
        yazi.append("Nasıl: " + "; ".join(nasil) + ".")
    if n >= 10:
        sira_ = sorted(((sira.index(x["rakip"]) + 1, x) for x in son5 if x["rakip"] in tablo_), key=lambda a: a[0])
        zor = [x for s_, x in sira_ if s_ <= n * 0.35]
        kolay = [x for s_, x in sira_ if s_ > n * 0.65]
        parca = (f"Rakip zorluğu: son 5 rakibin {len(zor)}'{_sayi_eki(len(zor))} üst, {len(kolay)}'{_sayi_eki(len(kolay))} "
                 "alt sıralardan. ")
        if zor:
            parca += "Üst sıradakilere karşı: " + ", ".join(
                f"{x['rakip']} ({sira.index(x['rakip']) + 1}.) {x['f']:.0f}-{x['a']:.0f}" for x in zor) + ". "
        yazi.append(parca + f"Ortalama bir takım bu rakiplerden yaklaşık {beklenen:.1f} puan alırdı; {takim} {p5} aldı "
                    f"({fark:+.1f}). Rakipleri hesaba katınca: {duzeltilmis}.")
        if etiket in ("çok formda", "formda") and fark < 1.5:
            yazi.append("Yani puanları iyi görünse de çoğunu kolay rakiplerden aldı; form göründüğü kadar güçlü değil.")
        elif etiket in ("formsuz", "zor bir dönemde") and fark > -1.5:
            yazi.append("Puanı düşük ama rakipleri zordu; form göründüğü kadar kötü değil.")
    if p5 / 5 - sezon >= 0.5:
        yazi.append("Son maçlarda sezon ortalamasının belirgin üstünde.")
    elif p5 / 5 - sezon <= -0.5:
        yazi.append("Son maçlarda sezon ortalamasının belirgin altında.")
    yer_v = [x for x in v if x["ev"] == yer][-5:]
    if len(yer_v) >= 4:
        gy = sum(x["f"] > x["a"] for x in yer_v)
        my = sum(x["f"] < x["a"] for x in yer_v)
        yazi.append(f"{'Evinde' if yer else 'Deplasmanda'} son {len(yer_v)} maçta {gy} galibiyet, "
                    f"{len(yer_v) - gy - my} beraberlik, {my} mağlubiyet.")
    diger = [x for x in olaylar if x[1] != "lig" and x[0] < gun and (gun - x[0]).days <= 21 and x[3] is not None]
    for t, ad, rakip, f, a in diger[-2:]:
        sonuc_ = "kazandı" if f > a else "berabere kaldı" if f == a else "kaybetti"
        yazi.append(f"Arada {ad}'nde {rakip} karşısında {f:.0f}-{a:.0f} {sonuc_}."
                    .replace("Kupası'nde", "Kupası'nda").replace("Cup'nde", "Cup'ta"))
    x = detay.xg.get((lig, takim))
    gec = detay.gecmis.get((lig, takim), [])
    if x and len(gec) >= 6:
        gol, yenen, nn = sum(e_[1] for e_ in gec), sum(e_[2] for e_ in gec), len(gec)
        if (gol - x[0]) / nn >= 0.25:
            yazi.append(f"Attığı gol xG'sinin üstünde ({gol:.0f} gol, xG {x[0]:.1f}): bitiricilik çok iyi ya da "
                        "biraz şans var; bu sürmeyebilir.")
        elif (gol - x[0]) / nn <= -0.25:
            yazi.append(f"Attığı gol xG'sinin altında ({gol:.0f} gol, xG {x[0]:.1f}): pozisyon buluyor ama "
                        "değerlendiremiyor; gol gelmeye başlayabilir.")
        if (yenen - x[1]) / nn >= 0.25:
            yazi.append(f"Yediği gol, verdiği pozisyonlara göre fazla ({yenen:.0f} gol, xGA {x[1]:.1f}); "
                        "savunması göründüğü kadar kötü olmayabilir.")
        elif (yenen - x[1]) / nn <= -0.25:
            yazi.append(f"Yediği gol, verdiği pozisyonlara göre az ({yenen:.0f} gol, xGA {x[1]:.1f}); "
                        "kalecisi ya da şansı iyi gidiyor, bu sürmeyebilir.")
    s_ = seriler(once, takim)
    if s_:
        yazi.append("Seri: " + ", ".join(s_) + ".")
    return " ".join(yazi), p5, (at + ye) / 5, (fark if n >= 10 else None)


_UEFA_DURUM = {}


def uefa_durumu(maclar, lig):
    """Avrupa kupası lig aşamasının son iki haftasında her takımın matematiksel durumu:
    {takım: (seviye, metin)}. seviye -1: ilk 8'i garantiledi, play-off'u garantiledi ama ilk 8 şansı yok ya da elendi
    (rotasyon, düşük motivasyon); +1: hedefi hâlâ açık, maç kritik. Puan eşitliğinde averaj bilinmediği için ihtiyatlı:
    ancak kesinleşen durum yazılır."""
    k_ = (lig, len(maclar))
    if k_ in _UEFA_DURUM:
        return _UEFA_DURUM[k_]
    say = Counter()
    for r in maclar:
        if sayi(r.get("FTHG")) is not None:
            say[r["HomeTeam"]] += 1
            say[r["AwayTeam"]] += 1
    lp = [r for r in maclar if say[r["HomeTeam"]] >= 3 and say[r["AwayTeam"]] >= 3]  # eleme turları dışarıda
    tablo_, sira = puan_tablosu(lp)
    v = {}
    toplam = 6 if lig == "UECL" else 8
    kalan = {t: max(0, toplam - tablo_[t][2]) for t in sira}
    if len(sira) >= 30 and 0 < max(kalan.values()) <= 2:
        for i, t in enumerate(sira):
            p, r = tablo_[t][0], kalan[t]
            if not r:
                continue
            kesin_ust = sum(1 for u in sira if u != t and tablo_[u][0] > p + 3 * r)  # kazansa bile önünde kalacaklar
            belki_ust = sum(1 for u in sira if u != t and tablo_[u][0] + 3 * kalan[u] >= p)  # kaybederse geçebilecekler
            ilk8_kesin, ilk8_olasi = belki_ust <= 7, kesin_ust < 8
            ilk24_kesin, ilk24_olasi = belki_ust <= 23, kesin_ust < 24
            if ilk8_kesin:
                v[t] = (-1, f"{t} ilk 8'i garantiledi (doğrudan son 16), rotasyon yapabilir")
            elif not ilk24_olasi:
                v[t] = (-1, f"{t} elendi, motivasyonu düşük olabilir")
            elif ilk24_kesin and not ilk8_olasi:
                v[t] = (-1, f"{t} play-off'u garantiledi ama ilk 8 şansı yok, motivasyonu düşük olabilir")
            elif ilk24_kesin:
                v[t] = (1, f"{t} play-off'u garantiledi, ilk 8 için oynuyor")
            elif ilk8_olasi and i < 12:
                v[t] = (1, f"{t} ilk 8 için oynuyor, maç kritik")
            else:
                v[t] = (1, f"{t} ilk 24'te kalmak için oynuyor, maç kritik")
    _UEFA_DURUM[k_] = v
    return v


TARZ = {}  # maç -> (açıklık, maçlarındaki şut, lig ortalaması, 2.5 Üst düzeltmesi, ölü maç mı)
_SUT_ONBELLEK = {}
BASIT_LIGLER = {"T1": 3, "T2": 3, "E0": 3, "E1": 3, "E2": 4, "E3": 2, "SP1": 3, "I1": 3, "D1": 2, "F1": 2, "N1": 1,
                "N2": 0, "P1": 2, "PL": 3, "JP": 3, "D2": 2, "I2": 3, "D3": 4, "P2": 2, "E4": 4}  # tek devreli çift maç düzeni olan ligler: düşen takım sayısı


def lig_durumu(maclar, lig):
    """Ligin son 6 haftasında takımların matematiksel durumu: {takım: (-1, metin)} yalnız hedefi kalmayanlar için
    (şampiyonluğu garantiledi, küme düştü, ya da ligde kaldı ve üst sıralara çıkamaz). Puan eşitliğinde averaj
    bilinmediği için ihtiyatlı. 21 sezonluk sınama: oranlar motivasyonu zaten fiyatlıyor; tek istisna iki takımın da
    hedefi kalmadığı maçlar, bunlar oranların beklediğinden gollü."""
    if lig not in BASIT_LIGLER:
        return {}
    tablo_, sira = _tablo(maclar)
    n = len(sira)
    if n < 10:
        return {}
    toplam, dus = 2 * (n - 1), BASIT_LIGLER[lig]
    if max(x[2] for x in tablo_.values()) > toplam:
        return {}
    kalan = {t: max(0, toplam - tablo_[t][2]) for t in sira}
    v = {}
    for t in sira:
        p, r = tablo_[t][0], kalan[t]
        if r > 6:
            continue
        kesin_ust = sum(1 for u in sira if u != t and tablo_[u][0] > p + 3 * r)
        belki_ust = sum(1 for u in sira if u != t and tablo_[u][0] + 3 * kalan[u] >= p)
        kesin_alt = sum(1 for u in sira if u != t and tablo_[u][0] + 3 * kalan[u] < p)
        if belki_ust == 0:
            v[t] = (-1, f"{t} şampiyonluğu garantiledi")
        elif dus and kesin_ust >= n - dus:
            v[t] = (-1, f"{t} küme düştü")
        elif kesin_alt >= dus and kesin_ust >= 6:
            v[t] = (-1, f"{t} ligde kaldı ve üst sıralara çıkamaz, hedefi kalmadı")
    return v


def aciklik(detay, m):
    """Oyun tarzı: iki takımın bu sezonki maçlarında atılan toplam şut, lig ortalamasına oranla.
    Dönüş: (oran, iki takımın maçlarında maç başına şut, lig ortalaması) ya da None."""
    lig = m["Div"]
    maclar = detay.tum.get(lig, [])
    k_ = (lig, len(maclar))
    if k_ not in _SUT_ONBELLEK:
        takim, top = {}, []
        for r in maclar:
            a, b = sayi(r.get("HS")), sayi(r.get("AS"))
            if a is None or b is None:
                continue
            top.append(a + b)
            for t in (r["HomeTeam"], r["AwayTeam"]):
                takim.setdefault(t, []).append(a + b)
        _SUT_ONBELLEK[k_] = (sum(top) / len(top) if len(top) >= 60 else None, takim)
    ort, takim = _SUT_ONBELLEK[k_]
    e, d = takim.get(m["HomeTeam"], []), takim.get(m["AwayTeam"], [])
    if not ort or len(e) < 6 or len(d) < 6:
        return None
    mac = (sum(e) / len(e) + sum(d) / len(d)) / 2
    return mac / ort, mac, ort


def tarz_duzelt(havuz, detay):
    """Oranların tam fiyatlamadığı, 21 sezonda (214 bin maç) sınanmış iki bilgiyle toplam gol bahislerinin ihtimalini
    düzeltir: (1) maçlarında çok şut olan takımlar oranların beklediğinden sık 2.5 Üst getiriyor, az şutlular seyrek
    (eğim 0.22 ±0.03; ihtiyatla 0.165 kullanılır); (2) iki takımın da hedefi kalmadığı sezon sonu maçlarında 2.5 Üst
    oranların beklediğinden 3.4 ±1.2 puan sık (ihtiyatla 2 puan). Düzeltme 2.5 çizgisinde en fazla 3 puan; öbür
    çizgilere Poisson eğimiyle taşınır."""
    TARZ.clear()
    v = []
    for m, sec in havuz:
        a = aciklik(detay, m)
        mot = (detay.baglam.get(mac_no(m), ([], {}))[1] or {}).get("motivasyon") or {}
        olu = len(mot) == 2 and all(x[0] < 0 for x in mot.values())
        d25 = (sinirla(0.165 * (a[0] - 1), -0.03, 0.03) if a else 0.0) + (0.02 if olu else 0.0)
        pb = piyasa_beklentisi(m) if m.get("oran") else None
        bek = detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
        lam = sum(pb) if pb else sum(bek[1]) if bek else None
        if abs(d25) < 0.004 or not lam:
            v.append((m, sec))
            continue
        TARZ[mac_no(m)] = (a[0] if a else None, a[1] if a else None, a[2] if a else None, d25, olu)
        dlam = d25 / max(_poisson(2, lam), 0.05)
        yeni = []
        for s in sec:
            g = re.fullmatch(r"(\d)\.5 (Alt|Üst)", s[0])
            if g and int(g[1]) <= 4:
                d = _poisson(int(g[1]), lam) * dlam * (1 if g[2] == "Üst" else -1)
                s = s[:2] + (sinirla(s[2] + d, 0.02, 0.98),) + s[3:]
            yeni.append(s)
        v.append((m, yeni))
    return v


def tarz_gerekcesi(m, ad):
    """Toplam gol bahsinde tarz düzeltmesinin kısa açıklaması."""
    t = TARZ.get(mac_no(m))
    g = re.fullmatch(r"(\d)\.5 (Alt|Üst)", ad)
    if not t or not g:
        return None
    a, mac, ort, d25, olu = t
    yon = (d25 > 0) == (g[2] == "Üst")
    parca = []
    if a is not None and abs(a - 1) >= 0.03:
        parca.append(f"bu iki takımın maçlarında maç başına {mac:.0f} şut atılıyor (lig ortalaması {ort:.0f}); "
                     f"böyle {'açık' if a > 1 else 'kapalı'} maçlarda gol, oranların beklediğinden "
                     f"{'sık' if a > 1 else 'seyrek'} çıkıyor")
    if olu:
        parca.append("iki takımın da ligde hedefi kalmadı; böyle maçlar oranların beklediğinden gollü geçiyor")
    if not parca:
        return None
    return ("Oyun tarzı: " + "; ".join(parca) + f" (21 sezonluk sınama). Bu, bahsin ihtimalini "
            + ("artırdı." if yon else "azalttı."))


def baglam_kur(havuz, detay, ham, takvim, yurtici=None, ham_ek=None):
    """Her maç için düz cümlelerle durum yorumu ve mantık işaretleri."""
    yurtici, ham_ek = yurtici or {}, ham_ek or {}
    for m, _ in havuz:
        ev, dep, lig = m["HomeTeam"], m["AwayTeam"], m["Div"]
        gun = tarih(m["Date"])
        yorum, b = [], {"rotasyon": {}, "form": None, "derbi": False, "kayma": {}, "gol5": None}
        maclar = ham.get(lig, [])
        if lig in AVRUPA and maclar:  # lig aşaması tek tablo: 1-8 son 16, 9-24 play-off, 25+ elenir
            tablo_, sira = puan_tablosu(maclar)
            if ev in tablo_ and dep in tablo_ and len(sira) >= 30:
                parca = []
                for t in (ev, dep):
                    p, s_ = tablo_[t][0], sira.index(t) + 1
                    bolge = ("ilk 8'de (doğrudan son 16)" if s_ <= 8 else "play-off bölgesinde" if s_ <= 24
                             else "elenme bölgesinde")
                    sinir_ = " ve sınırda, bu maçın puanı çok önemli" if s_ in (7, 8, 9, 10, 23, 24, 25, 26) else ""
                    parca.append(f"{t} {s_}. sırada ({p} puan, {tablo_[t][2]} maç), {bolge}{sinir_}")
                yorum.append(f"{LIGLER[lig]} tablosunda " + "; ".join(parca) + ".")
                toplam_mac = 6 if lig == "UECL" else 8
                durum = uefa_durumu(maclar, lig)
                b["motivasyon"] = {i: durum[t] for i, t in enumerate((ev, dep)) if t in durum}
                if b["motivasyon"]:
                    yorum.append("Motivasyon: " + "; ".join(x[1] for x in b["motivasyon"].values()) + ".")
                elif max(tablo_[ev][2], tablo_[dep][2]) == toplam_mac - 1:
                    yorum.append("Bu, lig aşamasının son maçı: tur durumu belli olan takım rotasyon yapabilir, "
                                 "sınırdaki takım ise kazanmak için risk alır.")
            for t in (ev, dep):
                v = takim_maclari(maclar, t)[-3:]
                if v:
                    yorum.append(f"{t} {LIGLER[lig]}'nde son {len(v)} maç: "
                                 + ", ".join(f"{f:.0f}-{a:.0f}" for _, f, a, _ in v) + ".")
        if lig not in AVRUPA and maclar:
            tablo_, sira = puan_tablosu(maclar)
            if ev in tablo_ and dep in tablo_:
                n = len(sira)
                lider, ucuncu_son = tablo_[sira[0]][0], tablo_[sira[-3]][0] if n >= 6 else None
                parca = []
                for t in (ev, dep):
                    p, s = tablo_[t][0], sira.index(t) + 1
                    durum = ""
                    if s <= 2 or lider - p <= 3:
                        durum = ", zirve yarışında"
                    elif ucuncu_son is not None and (s > n - 3 or p - ucuncu_son <= 3):
                        durum = ", alt sıralarda; puana çok ihtiyacı var"
                    parca.append(f"{t} {s}. sırada ({p} puan{durum})")
                yorum.append("Ligde " + ", ".join(parca) + ".")
        # form: ligdeki maçlar; Avrupa maçında takımın kendi ligindeki form
        formlar = []
        for t, yer in ((ev, True), (dep, False)):
            if lig in AVRUPA:
                l_, t_ = yurtici.get((lig, t), (None, None))
                lig_mac = (ham.get(l_) or ham_ek.get(l_) or []) if l_ else []
            else:
                l_, t_, lig_mac = lig, t, maclar
            if not lig_mac:
                continue
            f = form_ozeti(l_, t_, lig_mac, takvim.get((l_, t_), []), detay, gun, yer)
            if f:
                metin = f[0] if t_ == t else f"Ligde ({LIGLER[l_]}): " + f[0]
                yorum.append(metin)
                formlar.append((t, f[1], f[2], f[3]))
        if len(formlar) == 2:
            (t1, p1, g1, f1), (t2, p2, g2, f2) = formlar
            if f1 is not None and f2 is not None:  # rakip zorluğu hesaba katılmış karşılaştırma
                if abs(f1 - f2) >= 3:
                    ust, alt = ((t1, f1), (t2, f2)) if f1 > f2 else ((t2, f2), (t1, f1))
                    yorum.append(f"Rakiplerin gücü hesaba katılınca formda üstün taraf: {ust[0]} (beklentinin "
                                 f"{ust[1]:+.1f} puan farkında; {alt[0]} {alt[1]:+.1f}).")
                else:
                    yorum.append("Rakiplerin gücü hesaba katılınca iki takımın formu birbirine yakın.")
                b["perf"] = (f1, f2)
            elif abs(p1 - p2) >= 5:
                ust = (t1, p1, p2) if p1 > p2 else (t2, p2, p1)
                yorum.append(f"Formda üstün taraf: {ust[0]} (son 5 maçta {ust[1]} puana karşı {ust[2]}).")
            else:
                yorum.append("İki takımın formu birbirine yakın.")
            b["form"] = (p1, p2)
            b["gol5"] = (g1 + g2) / 2
        if lig not in AVRUPA:
            for i, t in enumerate((ev, dep)):
                olaylar = takvim.get((lig, t), [])
                once = [x for x in olaylar if x[0] < gun]
                sonra = [x for x in olaylar if x[0] > gun]
                if once and once[-1][1] != "lig" and (gun - once[-1][0]).days <= 3:
                    g, ad = once[-1][:2]
                    yorum.append(f"{t} {(gun - g).days} gün önce {ad} maçı oynadı; yorgunluk olabilir.")
                    if ad in (LIGLER[k] for k in AVRUPA):
                        b["rotasyon"][i] = f"{(gun - g).days} gün önce {ad} maçı oynadı"
                if sonra and (sonra[0][0] - gun).days <= 3 and sonra[0][1] != "lig":
                    g, ad = sonra[0][:2]
                    yorum.append(f"{t} {(g - gun).days} gün sonra {ad} maçına çıkacak; bu maçta bazı "
                                 "oyuncularını dinlendirebilir.")
                    if ad in (LIGLER[k] for k in AVRUPA):
                        b["rotasyon"][i] = f"{(g - gun).days} gün sonra {ad} maçı var"
            durum_ = lig_durumu(detay.tum.get(lig, []), lig)
            mot_ = {i: durum_[t] for i, t in enumerate((ev, dep)) if t in durum_}
            if mot_:
                b["motivasyon"] = mot_
                yorum.append("Motivasyon: " + "; ".join(x[1] for x in mot_.values()) + ". Oranlar bunu genelde "
                             "zaten hesaba katar" + ("; ama iki takımın da hedefi kalmadığı maçlar oranların "
                                                     "beklediğinden gollü geçer." if len(mot_) == 2 else "."))
            if SEHIRLER.get(ev) and SEHIRLER.get(ev) == SEHIRLER.get(dep):
                b["derbi"] = True
                yorum.append(f"Bu bir {SEHIRLER[ev]} derbisi: bu maçlarda gerginlik ve kart artar, "
                             "favorinin üstünlüğü kağıt üstündeki kadar olmayabilir.")
        else:
            for i, t in enumerate((ev, dep)):
                l_, t_ = yurtici.get((lig, t), (None, None))
                sonra = [x for x in takvim.get((l_, t_), []) if x[0] > gun]
                if sonra and (sonra[0][0] - gun).days <= 3:
                    yorum.append(f"{t} {(sonra[0][0] - gun).days} gün sonra ligde {sonra[0][2]} ile oynayacak.")
            for i, n_ in (m.get("uefa_eksik") or {}).items():
                b["rotasyon"][i] = (f"resmi ilk 11'inde son Avrupa maçlarının düzenli {n_} oyuncusu yok")
                yorum.append(f"{(ev, dep)[i]} resmi ilk 11'inde son Avrupa maçlarının düzenli {n_} oyuncusu yok: "
                             "rotasyon var.")
            # Avrupa kupasında veri az: takımların ligdeki ve Avrupa'daki son 10 maçı birlikte oyun tarzını gösterir
            son_ = {}
            b["lig_ppg"], b["lig_adi"] = {}, {}
            for i, t in enumerate((ev, dep)):
                l_, t_ = yurtici.get((lig, t), (None, None))
                kaynaklar = [((ham.get(l_) or ham_ek.get(l_) or []) if l_ else [], t_), (maclar, t)]
                if l_ and t_:
                    tablo_l, _ = puan_tablosu(ham.get(l_) or ham_ek.get(l_) or [])
                    b["lig_ppg"][i] = {x: y[0] / y[2] for x, y in tablo_l.items() if y[2] >= 4}
                    b["lig_adi"][i] = t_
                v = []
                for kaynak, ad_ in kaynaklar:
                    for r in kaynak:
                        g_ = tarih(r["Date"])
                        h_, a_ = sayi(r.get("FTHG")), sayi(r.get("FTAG"))
                        if ad_ not in (r["HomeTeam"], r["AwayTeam"]) or not g_ or not gun or g_ >= gun or h_ is None \
                                or a_ is None:
                            continue
                        ic = r["HomeTeam"] == ad_
                        v.append((g_, r, ic))
                son_[i] = sorted(v, key=lambda z: z[0])[-10:]
            b["son_maclar"] = son_
            if not b.get("perf"):  # ligdeki form iki takım için yoksa: son 5 resmi maç, rakiplerin güç puanıyla
                pf = []
                for i, t in enumerate((ev, dep)):
                    et, top_, n_ = _elo(t), 0.0, 0
                    for _, r, ic in (son_.get(i) or [])[-5:]:
                        eo = rakip_elo(b, i, t, r["AwayTeam"] if ic else r["HomeTeam"])
                        if et is None or eo is None:
                            continue
                        f_, a_ = (sayi(r["FTHG"]), sayi(r["FTAG"])) if ic else (sayi(r["FTAG"]), sayi(r["FTHG"]))
                        top_ += _puan(f_, a_) - elo_beklenen_puan(et, eo, ic)
                        n_ += 1
                    pf.append(top_ * 5 / n_ if n_ >= 4 else None)
                if None not in pf:
                    b["perf"], b["perf_kaynak"] = tuple(pf), "son5"
                    ust_ = (0 if pf[0] > pf[1] else 1) if abs(pf[0] - pf[1]) >= 3 else None
                    yorum.append(f"Rakiplerin gücü (güç puanı) hesaba katılınca son 5 maçta {ev} beklentinin "
                                 f"{pf[0]:+.1f}, {dep} {pf[1]:+.1f} puan farkında: "
                                 + (f"formda üstün taraf {(ev, dep)[ust_]}." if ust_ is not None else "formları yakın."))
            tarz = []
            for i, t in enumerate((ev, dep)):
                v = son_.get(i) or []
                if len(v) < 6:
                    continue
                at = sum(sayi(r["FTHG"] if ic else r["FTAG"]) for _, r, ic in v) / len(v)
                ye = sum(sayi(r["FTAG"] if ic else r["FTHG"]) for _, r, ic in v) / len(v)
                ust = sum(sayi(r["FTHG"]) + sayi(r["FTAG"]) > 2.5 for _, r, _ in v)
                kg = sum(sayi(r["FTHG"]) > 0 and sayi(r["FTAG"]) > 0 for _, r, _ in v)
                parca = [f"maç başına {at:.1f} attı, {ye:.1f} yedi", f"{len(v)} maçın {ust}'{_bulunma(ust)} 2.5 üst",
                         f"{kg}'{_bulunma(kg)} karşılıklı gol"]
                for alan, ad__, k1, k2 in (("şut", "şut", "HS", "AS"), ("korner", "korner", "HC", "AC"),
                                            ("kart", "sarı kart", "HY", "AY")):
                    w = [sayi(r[k1] if ic else r[k2]) for _, r, ic in v if sayi(r.get(k1)) is not None
                         and sayi(r.get(k2)) is not None]
                    if len(w) >= 5:
                        parca.append(f"maç başına {sum(w) / len(w):.1f} {ad__}")
                tarz.append(f"{t}: " + ", ".join(parca))
            if tarz:
                yorum.append("Oyun tarzı (ligdeki ve Avrupa'daki son 10 maç): " + "; ".join(tarz) + ".")
        for i, (t, secim) in enumerate(((ev, "home"), (dep, "away"))):
            k = ("home_draw_away", "full_time", None, secim)
            ilk, simdi_ = m.get("acilis", {}).get(k), m.get("oran", {}).get(k)
            if ilk and simdi_ and abs(math.log(simdi_ / ilk)) >= math.log(1.05):
                b["kayma"][i] = simdi_ / ilk
                yon = ("daha çok kazanır görüyor" if simdi_ < ilk else "daha az kazanır görüyor")
                yorum.append(f"{t} kazanır oranı açılıştan beri {ilk:.2f} → {simdi_:.2f}: piyasa {t} takımını {yon}.")
        detay.baglam[mac_no(m)] = (yorum, b)


# Geçmiş sınama (20.11-15.12.2026, büyük ligler + Avrupa, gerçek oranlı 2500+ bahis): hesabım oranlardan
# iyimser/karamsar olduğunda gerçekte ne oldu. Görüşün dürüst notu bu sayılardan yazılır.
GORUS_SINAMA = {"iyimser": (0.381, 0.432, 0.399), "cok_iyimser": (0.390, 0.483, 0.403), "karamsar": (0.565, 0.469, 0.556)}
GORUSLER = []


def gorus(detay, m, s):
    """Sistemin kendi görüşü: oranların dediğinden farklı düşünüyorsa söyler. (yön, metin) ya da None."""
    if m["Div"] not in BUYUK + AVRUPA or s[7] or len(s) <= 9:
        return None
    model, piyasa = s[8], s[9]
    d = model - piyasa
    _, b = detay.baglam.get(mac_no(m), ([], {}))
    neden = []
    taraf = bahis_tarafi(s[0]) if s[5] == 0 else None
    takim = (m["HomeTeam"], m["AwayTeam"])
    if taraf is not None and b.get("perf"):
        kendi, rakip = b["perf"][taraf], b["perf"][1 - taraf]
        if d > 0 and kendi >= rakip + 3:
            neden.append(f"rakiplerin gücü hesaba katılınca form {takim[taraf]} tarafında ({kendi:+.1f} ve rakibi {rakip:+.1f})")
        if d < 0 and rakip >= kendi + 3:
            neden.append(f"rakiplerin gücü hesaba katılınca form rakipte ({rakip:+.1f} ve {takim[taraf]} {kendi:+.1f})")
    cizgi = re.fullmatch(r"(\d+\.5) (Üst|Alt)", s[0])
    if cizgi and b.get("gol5") is not None:
        c, yon_ = float(cizgi.group(1)), cizgi.group(2)
        g5 = b["gol5"]
        if (d > 0) == (yon_ == "Üst") and abs(g5 - c) >= 0.5 and (g5 > c) == (yon_ == "Üst"):
            neden.append(f"iki takımın son 5 maçında maç başına ortalama {g5:.1f} gol çıktı")
    l = detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
    if l:
        neden.append(f"takımların bu sezonki hücum ve savunma güçlerine göre beklenen skor yaklaşık "
                     f"{l[1][0]:.1f}-{l[1][1]:.1f}")
    risk_ = (1 - piyasa) * 100
    if abs(d) < 0.03:
        return 0, f"Görüşüm oranlarla aynı: kendi hesabım da %{100 * model:.0f} civarında."
    tur_ = "karamsar" if d < 0 else "cok_iyimser" if d >= 0.08 else "iyimser"
    p0, pm, pg = GORUS_SINAMA[tur_]
    pay_ = max(0.0, (pg - p0) / (pm - p0))  # geçmişte farkımın ne kadarı gerçek çıktı
    gercekci = piyasa + pay_ * d
    if d > 0:
        bas = (f"Oranlara göre risk %{risk_:.0f} görünüyor ama bence olma ihtimali daha yüksek: kendi hesabım "
               f"%{100 * model:.0f}, oranlar %{100 * piyasa:.0f} diyor.")
        yon = 1
    else:
        bas = (f"Oranlara göre risk %{risk_:.0f} ama bence bu bahis göründüğünden zor: kendi hesabım "
               f"%{100 * model:.0f}, oranlar %{100 * piyasa:.0f} diyor.")
        yon = -1
    not_ = (f"Dürüst not: geçmiş sınamada hesabım oranlardan bu kadar ayrıldığında, aradaki farkın yalnızca yüzde "
            f"{100 * pay_:.0f} kadarı gerçek çıktı. Buna göre gerçekçi tahminim %{100 * gercekci:.0f}; kupondaki risk "
            "yüzdesi oranlardan hesaplanmaya devam ediyor. Ayrıca oranlar maça kadar genelde hesabımın yönüne kayıyor "
            "(334 maçlık sınamada ortalama 1 puan): erken oynamak biraz daha iyi oran getirebilir ama son dakika kadro "
            "haberi riskini alırsın.")
    if neden:
        bas += " Sebep: " + "; ".join(neden) + "."
    # veriler birbirini desteklemiyorsa görüş istatistiğe kapılmamalı
    cikar, uyari_ = mantik_kontrolu(detay, m, s)
    _, karsi = kaynak_uyumu(detay, m, s)
    haber_karsi = [x for x in karsi if x.startswith(("haber", "yapay zeka", "takvim"))]
    if yon == 1 and (cikar or haber_karsi):
        bas = (f"Sayılara göre bu bahis oranların gösterdiğinden olası görünüyor (hesabım %{100 * model:.0f}, oranlar "
               f"%{100 * piyasa:.0f}) ama " + (", ".join(haber_karsi) if haber_karsi else "mantık kontrolü")
               + " bunu zayıflatıyor. Veriler birbirini desteklemediği için bu bahsi önermiyorum.")
        not_ = ""
        yon = -1
    GORUSLER.append({"lig": m["Div"], "ev": m["HomeTeam"], "dep": m["AwayTeam"], "tarih": m["Date"], "ad": s[0],
                     "piyasa": round(piyasa, 4), "kendi": round(model, 4), "yon": yon})
    return yon, bas + " " + not_


def gorus_karnesi(ham, sezon, klasor, simdi):
    """Sistemin 'bence' dediği bahislerin sonucunu saklar; tuttu mu, oranlara göre iyi mi çıktı."""
    dosya = veri_klasoru() / "gorusler.json" if not klasor else Path("gorusler.json")
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for g in GORUSLER:
        kayit.setdefault(f"{g['tarih']}|{g['ev']}|{g['dep']}|{g['ad']}", dict(g, sonuc=None))
    onbellek = dict(ham)
    for g in kayit.values():
        gun = tarih(g["tarih"])
        if g["sonuc"] is not None or not gun or gun > simdi.date():
            continue
        if g["lig"] not in onbellek:
            try:
                onbellek[g["lig"]] = sonuclar(g["lig"], sezon, klasor, 2)
            except Exception:
                onbellek[g["lig"]] = []
        for r in onbellek[g["lig"]]:
            if (r["HomeTeam"], r["AwayTeam"]) == (g["ev"], g["dep"]) and abs((tarih(r["Date"]) - gun).days) <= 1:
                g["sonuc"] = bahis_sonucu(g["ad"], r)
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    satir = ""
    for yon, ad in ((1, "“Bence olma ihtimali daha yüksek” dediklerim"), (-1, "“Bence göründüğünden zor” dediklerim")):
        v = [g for g in kayit.values() if g["yon"] == yon and g["sonuc"] in (True, False)]
        if v:
            satir += (f"<tr><td>{ad}</td><td>{len(v)}</td><td><b>{sum(g['sonuc'] for g in v)}</b></td>"
                      f"<td>{sum(g['piyasa'] for g in v):.1f}</td><td>{sum(g['kendi'] for g in v):.1f}</td></tr>")
    if not satir:
        return ("<section><h2>Görüşlerimin karnesi</h2><p>Henüz sonuçlanan görüş yok. Sistem oranlardan farklı "
                "düşündüğü bahisleri kaydediyor; maçlar oynandıkça burada kaçının tuttuğu görünecek.</p></section>")
    return ("<section><h2>Görüşlerimin karnesi</h2><table><tr><th>Görüş</th><th>Sayı</th><th>Tutan</th>"
            "<th>Oranların beklediği</th><th>Benim beklediğim</th></tr>" + satir + "</table><p><small>Tutan sayısı "
            "“benim beklediğim”e oranlarınkinden daha yakınsa görüşlerim işe yarıyor demektir.</small></p></section>")


def kaynak_uyumu(detay, m, s):
    """Birbirinden bağımsız kaynaklar bu bahsi destekliyor mu? Dönüş: (destekleyenler, karşı olanlar)."""
    _, b = detay.baglam.get(mac_no(m), ([], {}))
    b = b or {}
    destek, karsi = [], []
    takim = (m["HomeTeam"], m["AwayTeam"])
    if len(s) > 9 and not s[7]:
        model, piyasa = s[8], s[9]
        (destek if model >= piyasa - 0.02 else karsi if model <= piyasa - 0.05 else []).append(
            f"istatistik modeli %{100 * model:.0f} (oranlar %{100 * piyasa:.0f})")
        (destek if s[6] >= piyasa - 0.02 else karsi if s[6] <= piyasa - 0.05 else []).append(
            f"bu sezonki maçlar %{100 * s[6]:.0f}")
    elif s[7]:
        destek.append(f"istatistik modeli %{100 * s[2]:.0f} (bu bahsin oranı kaynakta yok)")
    yt = yari_tahmini(detay, m, s[0])
    if yt:
        (destek if yt[0] >= s[2] + 0.03 else karsi if yt[0] <= s[2] - 0.03 else []).append(
            f"takımların gol ortalamalarından hesap %{100 * yt[0]:.0f}")
    taraf = bahis_tarafi(s[0]) if s[5] == 0 else None
    gol_takimi = 0 if s[0].startswith("Ev sahibi ") and s[0].endswith("Üst") else \
        1 if s[0].startswith("Deplasman ") and s[0].endswith("Üst") else None
    yan = taraf if taraf is not None else gol_takimi
    if yan is not None:
        diger = 1 - yan
        if b.get("perf"):
            fark = b["perf"][yan] - b["perf"][diger]
            if fark >= 3:
                destek.append(f"rakip gücüne göre form ({takim[yan]} {b['perf'][yan]:+.1f}, {takim[diger]} {b['perf'][diger]:+.1f})")
            elif fark <= -3:
                karsi.append(f"rakip gücüne göre form ({takim[yan]} {b['perf'][yan]:+.1f}, {takim[diger]} {b['perf'][diger]:+.1f})")
        k = b.get("kayma", {})
        if k.get(yan, 1) <= 1 / 1.05 or k.get(diger, 1) >= 1.05:
            destek.append("oran hareketi (piyasa bu tarafa kaydı)")
        elif k.get(yan, 1) >= 1.05 or k.get(diger, 1) <= 1 / 1.05:
            karsi.append("oran hareketi (piyasa bu taraftan uzaklaştı)")
        r = b.get("rotasyon", {})
        if yan in r:
            karsi.append(f"takvim ({takim[yan]} {r[yan]})")
        if diger in r:
            destek.append(f"takvim ({takim[diger]} {r[diger]})")
        for x in ISTIHBARAT.get(mac_no(m), []):
            if x["yon"] < 0 and x["takim"] == yan:
                karsi.append(f"haber ({x['tur']}, {takim[yan]})")
            elif x["yon"] < 0 and x["takim"] == diger:
                destek.append(f"haber ({x['tur']}, {takim[diger]})")
        for bulgu in (YZ_BULGU.get(mac_no(m)) or ([], []))[0]:
            z = {"ev_zayif": 0, "dep_zayif": 1}.get(str(bulgu.get("etki")))
            if z == yan:
                karsi.append("yapay zeka araştırması")
            elif z == diger:
                destek.append("yapay zeka araştırması")
    cizgi = re.fullmatch(r"(\d+\.5) (Üst|Alt)", s[0])
    if cizgi:
        c, yon_ = float(cizgi.group(1)), cizgi.group(2)
        if b.get("gol5") is not None and abs(b["gol5"] - c) >= 0.5:
            uyar = (b["gol5"] > c) == (yon_ == "Üst")
            (destek if uyar else karsi).append(f"son 5 maçın gol ortalaması ({b['gol5']:.1f})")
        l = detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"]))
        lt_ = sum(l[1]) - GOL_SAPMA[0] if l else None  # bugünkü genel eğilim ayıklanmış
        if l and abs(lt_ - c) >= 0.4:
            uyar = (lt_ > c) == (yon_ == "Üst")
            (destek if uyar else karsi).append(f"rakip güçlerine göre beklenen gol ({lt_:.1f})")
    if YZ_KARAR.get((mac_no(m), s[0]), ("",))[0].startswith("KALSIN"):
        destek.append("yapay zeka haber kontrolü")
    kp = KESKIN_P.get((mac_no(m), s[0]))
    if kp is not None:
        p0_ = TAZE.get((mac_no(m), s[0]), (s[2],))[0]
        (destek if kp >= p0_ - 0.01 else karsi).append(f"maça yakın keskin oran ({keskin_adi(m, s[0])} %{100 * kp:.0f})")
    ip = IDDAA_P.get((mac_no(m), s[0]))
    if ip is not None:
        if ip >= s[2] + 0.03:
            destek.append(f"İddaa'nın güncel oranı (%{100 * ip:.0f})")
        elif ip <= s[2] - 0.03:
            karsi.append(f"İddaa'nın güncel oranı (%{100 * ip:.0f})")
    return destek, karsi


_GECMIS_ONBELLEK = {}


def gecmis_tutma(detay, m, ad):
    """Bu bahis ev sahibinin iç saha ve deplasman takımının dış saha maçlarında kaç kez tuttu:
    (tutan, toplam, ev tutan, ev toplam, dep tutan, dep toplam)."""
    maclar = detay.tum.get(m["Div"], [])
    k_ = (m["Div"], m["HomeTeam"], m["AwayTeam"], ad, len(maclar))
    if k_ not in _GECMIS_ONBELLEK:
        k1, n1 = _gecmiste_tuttu(maclar, m["HomeTeam"], True, ad)
        k2, n2 = _gecmiste_tuttu(maclar, m["AwayTeam"], False, ad)
        _GECMIS_ONBELLEK[k_] = (k1 + k2, n1 + n2, k1, n1, k2, n2)
    return _GECMIS_ONBELLEK[k_]


def bilesenler(ad):
    """Bileşik bahsin parçaları: “Maç sonucu 1 ve 2.5 Üst” -> [“Maç sonucu 1”, “2.5 Üst”]."""
    kurallar = ((r"Maç sonucu (1|X|2) ve (\d+\.5) (Alt|Üst)", lambda g: [f"Maç sonucu {g[0]}", f"{g[1]} {g[2]}"]),
                (r"Çifte şans (1X|X2|12) ve (\d+\.5) (Alt|Üst)", lambda g: [f"Çifte şans {g[0]}", f"{g[1]} {g[2]}"]),
                (r"Maç sonucu (1|X|2) ve Karşılıklı gol (Var|Yok)", lambda g: [f"Maç sonucu {g[0]}", f"Karşılıklı gol {g[1]}"]),
                (r"Karşılıklı gol (Var|Yok) ve (\d+\.5) (Alt|Üst)", lambda g: [f"Karşılıklı gol {g[0]}", f"{g[1]} {g[2]}"]))
    for desen, f in kurallar:
        x = re.fullmatch(desen, ad)
        if x:
            return f(x.groups())
    return []


# Maçın senaryosundaki güçlü beklentiler (skor dağılımına göre ihtimali %65+ olanlar). Senaryo bir takımı “açık ara
# daha güçlü” sayıyorsa o takımın kazanması / yarıları önde bitirmesi %50+, “daha güçlü” sayıyorsa maçı kazanması %45+
# olunca da beklentidir. Üçüncü öğe: olay hangi takımın üstünlüğü (0 ev, 1 deplasman; None: gol olayları)
_SENARYO_OLAYLARI = (
    ("{ev} kazanır", lambda h, a, x, y: h > a, 0), ("{dep} kazanır", lambda h, a, x, y: a > h, 1),
    ("ilk yarıyı {ev} önde bitirir", lambda h, a, x, y: x > y, 0),
    ("ilk yarıyı {dep} önde bitirir", lambda h, a, x, y: y > x, 1),
    ("ikinci yarıyı {ev} kazanır", lambda h, a, x, y: h - x > a - y, 0),
    ("ikinci yarıyı {dep} kazanır", lambda h, a, x, y: a - y > h - x, 1),
    ("{ev} gol atar", lambda h, a, x, y: h > 0, None), ("{dep} gol atar", lambda h, a, x, y: a > 0, None),
    ("{ev} gol yemez", lambda h, a, x, y: a == 0, None), ("{dep} gol yemez", lambda h, a, x, y: h == 0, None),
    ("{ev} en fazla 1 gol atar", lambda h, a, x, y: h <= 1, None),
    ("{dep} en fazla 1 gol atar", lambda h, a, x, y: a <= 1, None),
    ("{ev} en az 2 gol atar", lambda h, a, x, y: h >= 2, None), ("{dep} en az 2 gol atar", lambda h, a, x, y: a >= 2, None),
    ("maçta en az 2 gol olur", lambda h, a, x, y: h + a >= 2, None), ("maçta en az 3 gol olur", lambda h, a, x, y: h + a >= 3, None),
    ("maçta en fazla 2 gol olur", lambda h, a, x, y: h + a <= 2, None), ("maçta en fazla 1 gol olur", lambda h, a, x, y: h + a <= 1, None),
    ("ilk yarıda gol olur", lambda h, a, x, y: x + y >= 1, None), ("ilk yarıda en fazla 1 gol olur", lambda h, a, x, y: x + y <= 1, None),
    ("iki takım da gol atar", lambda h, a, x, y: h > 0 and a > 0, None),
    ("takımlardan biri gol atamaz", lambda h, a, x, y: h == 0 or a == 0, None),
)


def senaryo_karsiti(detay, m, s):
    """Bahis, sistemin kendi senaryosuna ters mi: tutma ihtimali yarıdan azken, ancak senaryodaki güçlü bir beklenti
    (ihtimali %65+) büyük ölçüde boşa çıkarsa tutuyor (ör. Nordsjælland açık ara güçlüyken “İlk yarı çifte şans X2”:
    tutması için ev sahibinin ilk yarıyı önde bitirmemesi gerekir). Böyle bahis yalnız oranı yükseltmek için seçilir;
    gerekçesi maçın okunuşuyla çelişir."""
    if s[2] >= 0.5:
        return None
    d = mac_dagilimi(detay, m)
    kosul = bahis_kosulu(s[0]) or ((lambda h, a, x, y: x > 0 and y > 0 and h > x and a > y) if s[0] == IKI_YARI else None)
    if not d or not kosul:
        return None
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    try:
        pb = sum(w for (h, a, x, y), w in d[1].items() if kosul(h, a, x, y))
        if pb <= 0:
            return None
        l1, l2 = d[0]
        guclu = 0 if l1 - l2 >= 0.35 else 1 if l2 - l1 >= 0.35 else None  # senaryodaki “daha güçlü” takım
        acik = guclu is not None and abs(l1 - l2) >= 0.9  # “açık ara daha güçlü”
        for i, (ad, olay, yan) in enumerate(_SENARYO_OLAYLARI):
            pe = sum(w for (h, a, x, y), w in d[1].items() if olay(h, a, x, y))
            esik = (0.5 if acik else 0.45 if i < 2 else 0.65) if yan is not None and yan == guclu else 0.65
            if pe < esik:
                continue
            birlikte = sum(w for (h, a, x, y), w in d[1].items() if olay(h, a, x, y) and kosul(h, a, x, y))
            if birlikte / pb < 0.5 * pe:
                ad = ad.format(ev=ev, dep=dep)
                return (f"Senaryoya ters: maçın beklenen akışında {ad} (%{100 * pe:.0f}); bu bahis ise tutması için bunun "
                        f"büyük ölçüde olmamasını istiyor (bahis tutarsa bu yalnız %{100 * birlikte / pb:.0f} ihtimalle "
                        f"olur) ve kendi ihtimali %{100 * s[2]:.0f}. Yalnız oranı yükseltmek için seçilecekti; "
                        "gerekçesi maçın okunuşuyla çeliştiği için kuponlara alınmadı.")
    except Exception:
        return None
    return None


_YAZI_TURA = re.compile(r"(?:İlk yarı |İkinci yarı )?Toplam gol (Tek|Çift)")
_KANIT = {}


def yuksek_oran_kaniti(detay, m, s):
    """Tutma ihtimali %50'nin altındaki (yüksek oranlı) bahis ancak takımlara dayanan kanıtla seçilebilir:
    rakip güçlerine göre hesabımız ve bu takımların bu sezonki maçları (ikisi de ayrı ayrı), varsa benzer güçteki
    rakiplere karşı maçları, bu sonucu oranın gösterdiğinden olası göstermeli; kanıta göre ihtimal en az %40 ve
    ihtimal × oran en az 1.05 olmalı (100 TL'den kanıta göre ortalama 105 TL+). Çok düşük ihtimalli (oranların %25'in
    altında gösterdiği) ve hesabımızın piyasadan 15 puandan fazla ayrıldığı bahisler alınmaz. Oranı tahmini (piyasada fiyatı olmayan) bahiste
    “oran yüksek ama olası” denemez. Dönüş: (geçer mi, açıklama)."""
    k_ = (mac_no(m), m.get("Date"), s[0])
    if k_ in _KANIT:
        return _KANIT[k_]
    ev, dep, ad = m["HomeTeam"], m["AwayTeam"], s[0]
    iddaa_ = IDDAA.get((mac_no(m), ad))
    o = iddaa_[0] if iddaa_ else s[1]
    q = IDDAA_P.get((mac_no(m), ad)) if iddaa_ else None
    if q is None and not s[7] and len(s) > 9:
        q = s[9]
    sonuc = (False, "oranı tahmini (piyasada fiyatı yok); oranın gösterdiğinden olası olduğu söylenemez")
    if q:
        model = s[8] if len(s) > 9 and not s[7] else None
        _, _, k1, n1, k2, n2 = gecmis_tutma(detay, m, ad)
        benzer = [x for *_, k__ in benzer_kayitlar(detay.tum.get(m["Div"], []), ev, dep, ad, m["Div"] in AVRUPA)
                  for *_, x in k__ if x is not None]
        b_oran = sum(benzer) / len(benzer) if len(benzer) >= 4 else None
        if n1 < 3 or n2 < 3:
            sonuc = (False, f"{ev} evinde ya da {dep} deplasmanda bu sezon yeterli maç yok")
        else:
            gec = (k1 + k2 + 6 * q) / (n1 + n2 + 6)  # az maç oranlara doğru küçültülür
            kanit = [x for x in (model, gec, b_oran) if x is not None]
            kp = sum(kanit) / len(kanit)
            neden = (f"oranlar %{100 * q:.0f} gösteriyor; "
                     + (f"rakip güçlerine göre hesabımız %{100 * model:.0f}, " if model is not None else "")
                     + f"bu sezon {ev} evindeki {n1} maçın {k1}'{_bulunma(k1)}, {dep} deplasmandaki {n2} maçın "
                       f"{k2}'{_bulunma(k2)} oldu"
                     + (f", benzer güçteki rakiplere karşı {len(benzer)} maçın {sum(benzer)}'{_bulunma(sum(benzer))}"
                        if b_oran is not None else ""))
            # “oran yüksek ama olma ihtimali yüksek”: oranlar en az %25 göstermeli, kanıt en az %40 demeli; hesabımız
            # oranlardan 15 puandan fazla ayrılıyorsa piyasa bizim bilmediğimiz bir şeyi (sakatlık, kadro) biliyordur
            gecer = (q >= 0.25 and kp >= 0.40 and (model is None or q + 0.03 <= model <= q + 0.15)
                     and gec >= q + 0.03 and min(k1 / n1, k2 / n2) >= q - 0.05
                     and (b_oran is None or b_oran >= q) and kp * o >= 1.05)
            sonuc = (gecer, neden + (f"; kanıta göre ihtimal %{100 * kp:.0f}" if gecer else ""))
    _KANIT[k_] = sonuc
    return sonuc


_GOL_YONU = re.compile(r"(?:^|ve |İlk yarı |İkinci yarı |İki yarıda da )(\d+\.5) (Alt|Üst)$")
_SONUC_TURU = re.compile(r"(Maç sonucu|Çifte şans|Handikap|İlk yarı sonucu|İkinci yarı sonucu|İlk yarı Çifte şans|"
                         r"İkinci yarı Çifte şans|İlk yarı/Maç sonucu|iki yarıdan birini kazanır|Beraberlikte iade)")


def senaryo_ozeti(detay, m):
    """Senaryo cümlesindeki yargılar: (daha güçlü taraf 0/1/None, açık ara mı, tempo “az”/“orta”/“bol”)."""
    d = mac_dagilimi(detay, m)
    if not d:
        return None
    l1, l2 = d[0]
    guclu = 0 if l1 - l2 >= 0.35 else 1 if l2 - l1 >= 0.35 else None
    return guclu, guclu is not None and abs(l1 - l2) >= 0.9, ("az" if l1 + l2 < 2.2 else "bol" if l1 + l2 > 3.0
                                                             else "orta")


def senaryo_uyumsuz(detay, m, s):
    """Bahis, senaryo cümlesiyle aynı yönde mi? Okuyan kişi için çelişki olmasın: “bol gollü” denen maçta Alt,
    “az gollü” denen maçta Üst seçilmez; bir taraf “daha güçlü” deniyorsa öbür tarafı tutan sonuç bahsi, “açık ara
    güçlü” deniyorsa beraberlik de seçilmez. İhtimali yüksek olsa da: gerekçe ile seçim çelişmemeli."""
    oz = senaryo_ozeti(detay, m)
    if not oz or s[5] in (3, 4):  # kart, korner, şut bahisleri gol senaryosuna bağlı değil
        return None
    guclu, acik, tempo = oz
    ad, takim = s[0], (m["HomeTeam"], m["AwayTeam"])
    x = _GOL_YONU.search(ad)
    # çizgiye göre (21.12): “az gollü” maç ~2 gol demek; 1.5 Üst (2+ gol) ve ilk yarı 0.5 Üst bununla çelişmez.
    # “bol gollü” maç ~3 gol; 3.5 Alt (en çok 3) çelişmez. Yalnız senaryonun tersini isteyen çizgiler elenir.
    if x:
        c_ = float(x.group(1))
        sinir_ = (0.5, 0.5) if ad.startswith("İlk yarı") else (1.5, 2.5)  # (az maçta izinli en yüksek Üst çizgisi, bol maçta Alt bunun üstünde izinli)
        if (x.group(2) == "Üst" and c_ <= sinir_[0]) or (x.group(2) == "Alt" and c_ > sinir_[1]):
            x = None
    if x and not ad.startswith(("Ev sahibi", "Deplasman")):
        if tempo == "bol" and x.group(2) == "Alt":
            return (f"Senaryoyla çelişiyor: maç için “bol gollü” bekleniyor, bu bahis ise az gol ({ad}) istiyor. "
                    "İhtimali yüksek olsa da gerekçesiyle çeliştiği için kuponlara alınmadı.")
        if tempo == "az" and x.group(2) == "Üst":
            return (f"Senaryoyla çelişiyor: maç için “az gollü” bekleniyor, bu bahis ise gol ({ad}) istiyor. "
                    "Gerekçesiyle çeliştiği için kuponlara alınmadı.")
    kg_yok = re.fullmatch(r"(?:(İlk yarı|İkinci yarı) )?Karşılıklı gol Yok", ad)
    if kg_yok and tempo == "bol" and not acik:
        return ("Senaryoyla çelişiyor: açık ara favorisi olmayan “bol gollü” bir maç bekleniyor, bu bahis ise bir takımın "
                + {"İlk yarı": "ilk yarıda ", "İkinci yarı": "ikinci yarıda ", None: ""}[kg_yok.group(1)]
                + "gol atamamasını istiyor. Kuponlara alınmadı.")
    tg = re.fullmatch(r"(Ev sahibi|Deplasman) (\d+)\.5 (Alt|Üst)", ad)
    if tg and tempo == "bol" and not acik and tg.group(2) == "0" and tg.group(3) == "Alt":
        return (f"Senaryoyla çelişiyor: açık ara favorisi olmayan “bol gollü” bir maç bekleniyor, bu bahis ise "
                f"{takim[0 if tg.group(1) == 'Ev sahibi' else 1]} takımının hiç gol atamamasını istiyor. Kuponlara alınmadı.")
    if tg and tempo == "az" and tg.group(3) == "Üst" and int(tg.group(2)) >= 1:
        return (f"Senaryoyla çelişiyor: “az gollü” bir maç bekleniyor, bu bahis ise "
                f"{takim[0 if tg.group(1) == 'Ev sahibi' else 1]} takımının en az {int(tg.group(2)) + 1} gol atmasını "
                "istiyor. Kuponlara alınmadı.")
    ta = re.fullmatch(r"Toplam gol (\d+)(?:-(\d+)| ve üzeri)", ad)
    if ta and ((tempo == "bol" and ta.group(2) and int(ta.group(2)) <= 2)
               or (tempo == "az" and int(ta.group(1)) >= 4)):
        return (f"Senaryoyla çelişiyor: maç için “{'bol gollü' if tempo == 'bol' else 'az gollü'}” bekleniyor, bu bahis "
                f"({ad}) bunun tersini istiyor. Kuponlara alınmadı.")
    if ad == "Karşılıklı gol Var" and tempo == "az":
        return ("Senaryoyla çelişiyor: “az gollü” bir maç bekleniyor, bu bahis ise iki takımın da gol atmasını istiyor. "
                "Kuponlara alınmadı.")
    if ad.startswith(("Ev sahibi", "Deplasman")) and re.search(r"\d+\.5 Alt$", ad) and tempo == "bol":
        kim = 0 if ad.startswith("Ev sahibi") else 1
        if guclu == kim:
            return (f"Senaryoyla çelişiyor: “bol gollü” beklenen maçta daha güçlü taraf {takim[kim]} için az gol "
                    f"({ad}) istiyor. Kuponlara alınmadı.")
    if guclu is not None:
        yon = _sonuc_yonleri(ad)
        if 1 - guclu in yon:
            return (f"Senaryoyla çelişiyor: senaryo {takim[guclu]} takımını daha güçlü görüyor, bu bahis ise "
                    f"{takim[1 - guclu]} tarafını tutuyor ({ad}). Kuponlara alınmadı.")
        if acik and "X" in yon:
            return (f"Senaryoyla çelişiyor: senaryo {takim[guclu]} takımını açık ara güçlü görüyor, bu bahis ise "
                    f"beraberlik istiyor ({ad}). Kuponlara alınmadı.")
    return None


def tablo_celiskisi(detay, m, s):
    """Sonuç bahsi, gerekçesinde yazdığımız puan tablosuna ters mi: tuttuğu takım ligde en az 5 sıra aşağıda ve bu
    sahada maç başına en az 0.5 puan daha az alıyorsa (gerekçe satırı onu zayıf gösterir)."""
    if m["Div"] in AVRUPA:
        return None
    yanlar = {y for y in _sonuc_yonleri(s[0]) if y in (0, 1)}
    if not yanlar:
        return None
    maclar = detay.tum.get(m["Div"], [])
    tablo_, sira = puan_tablosu(maclar)
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    if ev not in sira or dep not in sira:
        return None
    ppg = lambda v: sum(_puan(f, a) for f, a in v) / len(v) if v else 0
    yer = {ev: sira.index(ev) + 1, dep: sira.index(dep) + 1}
    puan_ = {ev: ppg(_mac_sayilari(maclar, ev, True)), dep: ppg(_mac_sayilari(maclar, dep, False))}
    for y in yanlar:
        t, r = (ev, dep) if y == 0 else (dep, ev)
        if yer[t] >= yer[r] + 5 and puan_[t] + 0.5 <= puan_[r]:
            return (f"Çelişki: puan tablosu {r} lehine ({r} ligde {yer[r]}., bu sahada maç başına {puan_[r]:.1f} puan; "
                    f"{t} {yer[t]}., {puan_[t]:.1f} puan); bu bahis {t} tarafını tutuyor. Kuponlara alınmadı.")
    return None


def _sonuc_yonleri(ad):
    """Sonuç bahsinin tuttuğu taraflar: 0 ev sahibi, 1 deplasman, “X” beraberlik (çifte şansta 1X ev sahibi, X2
    deplasman sayılır; handikapta başlangıç avansına göre)."""
    yon = set()
    for parca in ad.split(" ve "):
        x = re.fullmatch(r"İlk yarı/Maç sonucu (1|X|2)/(1|X|2)", parca)
        if x:
            yon |= {{"1": 0, "2": 1, "X": "X"}[g] for g in x.groups()}
            continue
        x = re.fullmatch(r"(?:İlk yarı |İkinci yarı )?Çifte şans (1X|X2|12)", parca)
        if x:
            yon |= {"1X": {0}, "X2": {1}, "12": set()}[x.group(1)]
            continue
        x = re.fullmatch(r"(?:İlk yarı |İkinci yarı )?(?:Maç sonucu|sonucu|İlk yarı sonucu|İkinci yarı sonucu) (1|X|2)",
                         parca)
        if x:
            yon.add({"1": 0, "2": 1, "X": "X"}[x.group(1)])
            continue
        x = re.fullmatch(r"(?:İlk yarı |İkinci yarı )?Handikap \((\d+):(\d+)\) (1|X|2)", parca)
        if x:
            a, b, r = int(x.group(1)), int(x.group(2)), x.group(3)
            yon.add(0 if r == "1" else 1 if r == "2" else (0 if b > a else 1 if a > b else "X"))
            continue
        x = re.fullmatch(r"(Ev sahibi|Deplasman) iki yarıdan birini kazanır", parca)
        if x:
            yon.add(0 if x.group(1) == "Ev sahibi" else 1)
            continue
        x = re.fullmatch(r"Beraberlikte iade (1|2)", parca)
        if x:
            yon.add(0 if x.group(1) == "1" else 1)
    return yon


def gerekcesiz_bahis(detay, m, s):
    """Kupona alınmaması gereken bahis için açıklama, yoksa None: yazı-tura bahsi (tek/çift gol), maçın senaryosuna
    ters bahis ya da yarıdan az tutup takımların verisiyle desteklenmeyen (yalnız oranı yükseltecek) bahis."""
    if _YAZI_TURA.fullmatch(s[0]):
        return ("Gerekçesiz bahis: tek/çift gol yazı-tura gibidir, takımların durumuyla açıklanamaz; kuponlara "
                "alınmadı.")
    uyumsuz = (senaryo_uyumsuz(detay, m, s) or tablo_celiskisi(detay, m, s) or veri_celiskisi(detay, m, s)
               or yakin_rakip_celiskisi(detay, m, s))
    if uyumsuz:
        return uyumsuz
    if not s[7] and len(s) > 9 and s[8] < s[9] - 0.03:
        return (f"Çelişki: kendi hesabımız bu bahsi oranların gösterdiğinden zor buluyor (hesabımız %{100 * s[8]:.0f}, "
                f"oranlar %{100 * s[9]:.0f}). Sistemin görüşüyle çeliştiği için kuponlara alınmadı.")
    kart_ = re.fullmatch(r"Sarı kart (\d+\.5) (Alt|Üst)", s[0])
    hc = m.get("hakem_carpan")
    if kart_ and hc and ((hc <= 0.9 and kart_.group(2) == "Üst") or (hc >= 1.1 and kart_.group(2) == "Alt")):
        return (f"Çelişki: hakem kart beklentisini %{(hc - 1) * 100:+.0f} değiştiriyor, bu bahis ters yönde "
                f"({s[0]}). Kuponlara alınmadı.")
    if s[2] >= 0.5:
        return None
    ters = senaryo_karsiti(detay, m, s)
    if ters:
        return ters
    gecer, neden = yuksek_oran_kaniti(detay, m, s)
    if gecer:
        return None
    return (f"Gerekçesiz yüksek oran: tutma ihtimali %{100 * s[2]:.0f} (yarıdan az) ve takımların verisi bunu oranın "
            f"gösterdiğinden olası göstermiyor ({neden}). Yalnız oranı yükseltirdi; kuponlara alınmadı.")


def mantik_sarti(detay, m, s):
    """Mantık şartı: bahsin kendisi (bileşikse her parçası) bu takımların maçlarında gösterdiği ihtimale yakın
    sıklıkta olmuş olmalı. 61 bin bahislik sınamada geçmişi ihtimalinin 10 puandan fazla altında kalan bahisler
    oranların dediğinden daha az tuttu; geçmişi destekleyenler tam oranların dediği kadar tuttu."""
    secenek_p = {x[0]: x[2] for x in detay.secenekler.get((m["Div"], m["HomeTeam"], m["AwayTeam"]), [])}
    for parca in [s[0]] + bilesenler(s[0]):
        p_ = s[2] if parca == s[0] else secenek_p.get(parca)
        if p_ is None:
            continue
        k, n, *_ = gecmis_tutma(detay, m, parca)
        if n >= 5 and k / n < p_ - 0.10:
            kim = "bu bahis" if parca == s[0] else f"bahsin “{parca}” kısmı"
            return (f"Mantık: {kim} %{100 * p_:.0f} ihtimal gösteriyor ama bu iki takımın bu sahalardaki {n} maçında "
                    f"{k} kez oldu (%{100 * k / n:.0f}). Geçmiş desteklemediği için kuponlara alınmadı.")
    # bugünkü rakibe benzer güçteki rakiplere karşı (sayfada ✔/✘ ile gösterilen maçlar) çok az olduysa
    kayit = [x for *_, k_ in benzer_kayitlar(detay.tum.get(m["Div"], []), m["HomeTeam"], m["AwayTeam"], s[0],
                                             m["Div"] in AVRUPA)
             for *_, x in k_ if x is not None]
    if len(kayit) >= 4 and sum(kayit) / len(kayit) < s[2] - 0.25:
        return (f"Mantık: bu bahis %{100 * s[2]:.0f} ihtimal gösteriyor ama bu takımların bugünkü rakibe benzer güçteki "
                f"takımlarla son {len(kayit)} maçında {sum(kayit)} kez oldu. Rakip gücü hesaba katılınca desteklenmediği "
                "için kuponlara alınmadı.")
    # devre skoru olmayan liglerde: maçın tamamındaki gollerden hesaplanan ihtimal çok düşükse
    yt = yari_tahmini(detay, m, s[0])
    if yt and yt[0] < s[2] - 0.05:
        return (f"Mantık: bu bahis %{100 * s[2]:.0f} ihtimal gösteriyor ama takımların bu sezonki gol ortalamalarından "
                f"hesaplanan ihtimal %{100 * yt[0]:.0f}. Geçmiş desteklemediği için kuponlara alınmadı.")
    return None


def mantik_kontrolu(detay, m, s):
    """(kupondan çıkar mı, uyarılar). Çıkarma yalnızca geçmiş maçlarla sınanıp ters çıkmayan kurallarda."""
    yorum, b = detay.baglam.get(mac_no(m), ([], {}))
    if not b:
        b = {"rotasyon": {}, "form": None, "derbi": False, "kayma": {}}
    taraf = bahis_tarafi(s[0]) if s[5] == 0 else None
    takim = (m["HomeTeam"], m["AwayTeam"])
    cikar, uyari = False, []
    yanlar = {y for y in _sonuc_yonleri(s[0]) if y in (0, 1)}  # bu bahsin tuttuğu taraf(lar)
    if taraf is not None:
        yanlar.add(taraf)
    celiski = []  # sayfada yazdığımız bir olumsuzluğa ters düşüyor: okuyan sorgular, kupona girmez
    for y in sorted(yanlar):
        if b["rotasyon"].get(y, "").startswith("resmi ilk 11"):
            celiski.append(f"{takim[y]} {b['rotasyon'][y]}; bu bahis {takim[y]} tarafını tutuyor")
        if b["kayma"].get(y, 1) >= 1.10:
            celiski.append(f"piyasa {takim[y]} takımından uzaklaşıyor (oranı %{100 * (b['kayma'][y] - 1):.0f} "
                           f"yükseldi); bu bahis {takim[y]} tarafını tutuyor")
        mot_ = (b.get("motivasyon") or {}).get(y)
        if mot_ and mot_[0] < 0 and re.search(r"motivasyonu düşük|elendi|hedefi kalmadı|rotasyon yapabilir", mot_[1]):
            celiski.append(f"maç yorumunda “{mot_[1]}” yazıyor; bu bahis {takim[y]} tarafını tutuyor")
    fu = form_ustun(b)
    if fu is not None and 1 - fu in yanlar:
        celiski.append(f"formda üstün taraf {takim[fu]}; bu bahis {takim[1 - fu]} tarafını tutuyor")
    if bahis_ailesi(s[0]) in OGRENILEN:
        celiski.append(OGRENILEN[bahis_ailesi(s[0])][1].rstrip("."))
    hk_ = HAREKET_KOTU.get((mac_no(m), s[0]))
    if hk_:
        celiski.append(f"oran hareketlerinde oynanmaz: keskin piyasa bu bahsin ihtimalini %{100 * hk_[1]:.0f} → "
                       f"%{100 * hk_[2]:.0f} düşürdü")
    if celiski:
        cikar = True
        uyari.insert(0, "Çelişki: " + "; ".join(celiski) + ". Kuponlara alınmadı.")
    if taraf is not None and taraf in b["rotasyon"] and not b["rotasyon"][taraf].startswith("resmi ilk 11"):
        uyari.append(f"{takim[taraf]} {b['rotasyon'][taraf]}; rotasyon riski. Oranlar yorgunluğu genelde "
                     "fazlasıyla hesaba katıyor (21 sezonluk sınama), bu yüzden bahis çıkarılmadı, geri sıraya alındı.")
    iddaa_fiyati = (mac_no(m), s[0]) in IDDAA and abs(s[1] - IDDAA[(mac_no(m), s[0])][0]) < 1e-9
    if not s[7] and s[1] * s[2] < 0.93 and not iddaa_fiyati:  # İddaa kuponu bilerek İddaa oranıyla kurulur
        cikar = True
        uyari.append("Bu bahiste bahis şirketinin payı yüksek (%7'den fazla); kuponlara alınmadı.")
    if taraf is not None and b["derbi"]:
        uyari.append("Derbide taraf bahsi: sürpriz ihtimali normalden yüksek olabilir.")
    mot = b.get("motivasyon") or {}
    gol_bahsi = re.fullmatch(r"(Ev sahibi|Deplasman) (\d+\.5 Üst|.*gol atar.*)", s[0])
    yan_ = taraf if taraf is not None else (0 if gol_bahsi.group(1) == "Ev sahibi" else 1) if gol_bahsi else None
    # motivasyon farkı bilgi olarak senaryoda gösterilir; 21 sezonluk sınamada oranlar bunu zaten fiyatladığı için
    # bahis seçimini etkilemez (yan_ yalnız açıklama için hesaplanır)
    haber_ = istihbarat_uyarilari(m, s)
    karar_ = YZ_KARAR.get((mac_no(m), s[0]))
    if haber_ and not (karar_ and not karar_[0].startswith(("ÇIKAR", "EMİN"))):
        cikar = True
        uyari.insert(0, "Çelişki: " + haber_[0].rstrip(".") + "; yapay zeka bu haberi bu bahis için temize "
                        "çıkarmadı. Kuponlara alınmadı.")
    else:
        uyari += haber_
    ip = IDDAA_P.get((mac_no(m), s[0]))
    kp = KESKIN_P.get((mac_no(m), s[0]))
    p0_ = TAZE.get((mac_no(m), s[0]), (s[2],))[0]  # sabahki ihtimal: büyük düşüş son dakika haberi olabilir
    if kp is not None and kp <= p0_ - 0.05:
        cikar = True
        uyari.insert(0, f"Maça yakın keskin oran ({keskin_adi(m, s[0])}) bu bahse sabahkinden düşük ihtimal veriyor "
                        f"(%{100 * kp:.0f}, sabah %{100 * p0_:.0f}); kuponlara alınmadı.")
    elif s[3] in ("korner", "oyuncu", "kart", "takım") and len(s) > 9 and s[9] and abs(s[8] - s[9]) > 0.15:
        # ihtimali modelimiz + İddaa oranının ortalaması olan bahis: ikisi çok ayrıysa biri bir şey biliyordur
        cikar = True
        uyari.insert(0, f"İddaa'nın güncel oranları bu bahse daha düşük ihtimal veriyor (İddaa %{100 * s[9]:.0f}, "
                        f"modelimiz %{100 * s[8]:.0f}): fark çok büyük, biri bir şey biliyor olabilir; kuponlara alınmadı."
                        if s[9] < s[8] else f"Modelimiz bu bahsi İddaa'dan çok daha zor buluyor (%{100 * s[8]:.0f}, İddaa "
                        f"%{100 * s[9]:.0f}); kuponlara alınmadı.")
    elif s[3] in ("korner", "oyuncu", "kart", "takım") and len(s) > 9 and s[9]:
        pass  # İddaa oranı bu bahsin ihtimalinin yarısı zaten: “İddaa daha düşük diyor” kuralı burada anlamsız
    elif ip is not None and ip <= s[2] - (0.08 if s[7] else 0.04) and not (kp is not None and abs(kp - s[2]) <= 0.02):
        # İddaa piyasayı ±2 puan içinde izler; 4+ puan düşükse oranlarımız eskimiş ya da yeni bir haber gelmiştir
        cikar = True
        uyari.insert(0, f"İddaa'nın güncel oranları bu bahse daha düşük ihtimal veriyor (%{100 * ip:.0f}, bizde "
                        f"%{100 * s[2]:.0f}). Oranlarımız eskimiş ya da yeni bir haber gelmiş olabilir; kuponlara alınmadı.")
    destek, karsi = kaynak_uyumu(detay, m, s)
    if len(karsi) > len(destek):  # sınamada bu bahisler oranların dediğinden 2-3 puan az tuttu
        cikar = True
        uyari.insert(0, "Veriler birbirini desteklemiyor: " + ", ".join(karsi) + " bu bahse karşı"
                     + (", destekleyen yalnızca " + ", ".join(destek) if destek else "") + ". Kuponlara alınmadı.")
    ms = mantik_sarti(detay, m, s) or gerekcesiz_bahis(detay, m, s)
    if ms:
        cikar = True
        uyari.insert(0, ms)
    yz_cikar, yz_uyari = yz_uyarilari(m, s)
    if yz_cikar:
        cikar = True
        uyari.insert(0, yz_uyari.pop(0))
    if yz_uyari:  # yapay zekanın (yüksek güvenli olmayan) olumsuz bulgusu da bahsin dayandığı takımı zayıflatıyor
        cikar = True
        uyari.insert(0, "Çelişki: " + yz_uyari[0].rstrip(".") + ". Kuponlara alınmadı.")
        uyari += yz_uyari[1:]
    tarz_ = avrupa_tarz_kontrolu(m, s, b)
    if tarz_:
        cikar = True
        uyari.insert(0, "Çelişki: " + tarz_.rstrip(".") + ". Kuponlara alınmadı.")
    yd, yk = yorumcu_uyumu(detay, m, s)
    # tutarlılık denetimi (21.12): tek bir yazarın ters tahmini bahsi kupondan atıyordu (en çok bahsi eleyen kural buydu).
    # Tek kişinin görüşü zayıf kanıttır; OLBG'nin çoğunluk tahmini (çok sayıda yorumcunun ortak görüşü) 3 kişi sayılır.
    # Ters görüş en az 2 kişi ağırlığında ve destekleyenlerden fazlaysa kupona girmez; değilse yalnız risk olarak yazılır.
    agirlik = lambda v: sum(3 if "olbg" in str(site).lower() else 1 for _, _, site in v)
    if yk and agirlik(yk) >= 2 and agirlik(yk) > agirlik(yd):
        cikar = True
        uyari.insert(0, "Çelişki: maç önü yorumlarında " + "; ".join(
            f"{site} “{bahis}” diyor" + (f" ({neden.rstrip('.')})" if neden else "") for bahis, neden, site in yk[:2])
            + "; bu bahis bunun tersi. Kuponlara alınmadı.")
    return cikar, uyari


def form_ustun(b):
    """Maç yorumunda “formda üstün taraf” olarak yazılan takım (0/1) ya da None; yorumla aynı eşikler. Avrupa
    maçında takımın ligi verisi yoksa son 5 resmi maçı (ligdeki ve Avrupa'daki) kullanılır."""
    if b.get("perf"):
        f1, f2 = b["perf"]
        return (0 if f1 > f2 else 1) if abs(f1 - f2) >= 3 else None
    p_ = b.get("form") or son5_puan(b)
    if p_:
        p1, p2 = p_
        return (0 if p1 > p2 else 1) if abs(p1 - p2) >= 5 else None
    return None


def son5_puan(b):
    """Avrupa maçı: iki takımın son 5 resmi maçında (ligdeki ve Avrupa'daki) topladığı puan (ev, dep) ya da None."""
    son_ = (b or {}).get("son_maclar") or {}
    if len(son_.get(0) or []) < 5 or len(son_.get(1) or []) < 5:
        return None
    p = []
    for i in (0, 1):
        t = 0
        for _, r, ic in son_[i][-5:]:
            f, a = (sayi(r["FTHG"]), sayi(r["FTAG"])) if ic else (sayi(r["FTAG"]), sayi(r["FTHG"]))
            t += _puan(f, a)
        p.append(t)
    return tuple(p)


def avrupa_tarz_yuzdesi(m, s, b):
    """Avrupa maçında bu gol/yarı bahsi iki takımın ligdeki ve Avrupa'daki son 10 maçında (her takım bugünkü rolüyle:
    ev sahibi kendi golleriyle ev tarafında) ne sıklıkla oldu: (olan, toplam) ya da None."""
    if m["Div"] not in AVRUPA or s[5] not in (1, KATEGORI_YARI) or bahis_tarafi(s[0]) is not None \
            or re.search(r"sonucu|Çifte şans|Handikap|Maç sonucu|/", s[0]):
        return None
    kosul = bahis_kosulu(s[0])
    son_ = (b or {}).get("son_maclar") or {}
    if not kosul or len(son_.get(0) or []) < 6 or len(son_.get(1) or []) < 6:
        return None
    olan = toplam = 0
    for i in (0, 1):
        for _, r, ic in son_[i]:
            f, k = (sayi(r["FTHG"]), sayi(r["FTAG"])) if ic else (sayi(r["FTAG"]), sayi(r["FTHG"]))
            x, y = sayi(r.get("HTHG")), sayi(r.get("HTAG"))
            xf, xk = ((x, y) if ic else (y, x)) if x is not None and y is not None else (None, None)
            h, a, hx, ay = (f, k, xf, xk) if i == 0 else (k, f, xk, xf)
            try:
                sonuc = kosul(h, a, hx, ay)
            except TypeError:
                sonuc = None
            if sonuc is None:
                continue
            olan, toplam = olan + bool(sonuc), toplam + 1
    return (olan, toplam) if toplam >= 12 else None


def avrupa_tarz_kontrolu(m, s, b):
    """Avrupa kupalarında takım başına 5-6 maç var; ama takımlar bilinir: ligdeki ve Avrupa'daki son maçlarının oyun
    tarzı bu bahse uymuyorsa (oranların ihtimalinin 12 puandan fazla altında) uyarı verilir. Uyarı bahsi kupon
    sırasında geriye iter ve 100+ kupona sokmaz; oranlar takımları bildiği için bahis tümden çıkarılmaz."""
    t = avrupa_tarz_yuzdesi(m, s, b)
    if not t or t[0] / t[1] >= s[2] - 0.12:
        return None
    return (f"Oyun tarzı bu bahse uymuyor: iki takımın ligdeki ve Avrupa'daki son maçlarında bu sonuç {t[1]} maçın "
            f"{t[0]}'{_bulunma(t[0])} oldu (%{100 * t[0] / t[1]:.0f}); bahsin ihtimali %{100 * s[2]:.0f}.")


KATEGORI_YARI = 2
_YARI_VERISI = {}


def yari_verisi_var(detay, lig):
    if lig not in _YARI_VERISI:
        _YARI_VERISI[lig] = sum(_ilk_yari_toplam(r) is not None for r in detay.tum.get(lig, [])) >= 20
    return _YARI_VERISI[lig]


def mantik_suzgeci(havuz, detay):
    """Kupon kurmadan önce: mantık kuralına takılan bahisler çıkar, uyarılı olanlar geri sıraya düşer."""
    cikti, sayac = [], Counter()
    for m, sec in havuz:
        kalan = []
        for s in sec:
            cikar, uyari = mantik_kontrolu(detay, m, s)
            if cikar:
                MANTIK_YON[(uyari[0][:28], f"{_tur_adi(s)}-{_yon(s[0])}")] += 1
                sayac["yz" if uyari[0].startswith("Yapay zeka") else "uyum" if uyari[0].startswith("Veriler")
                      else "mantik" if uyari[0].startswith("Mantık:")
                      else "senaryo" if uyari[0].startswith(("Senaryoya ters", "Senaryoyla çelişiyor", "Çelişki"))
                      else "gerekcesiz" if uyari[0].startswith("Gerekçesiz")
                      else "iddaa" if uyari[0].startswith("İddaa'nın güncel")
                      else "keskin" if uyari[0].startswith("Maça yakın keskin")
                      else "rotasyon" if "rotasyon" in uyari[0]
                      else "pay"] += 1
                continue
            if uyari:
                CEZA[(mac_no(m), s[0])] = 0.05 * len(uyari)
                UYARILI.add((mac_no(m), s[0]))
            pf = iddaa_pay_farki(s[0]) if (mac_no(m), s[0]) in IDDAA else None
            if pf is not None and pf >= 0.03:  # İddaa'nın bu türden fazla kestiği bahis: oyuncu daha az alır
                CEZA[(mac_no(m), s[0])] = CEZA.get((mac_no(m), s[0]), 0) + 0.03
            if (s[5] == KATEGORI_YARI or s[0].startswith("Toplam gol: ")) and not yari_verisi_var(detay, m["Div"]):
                # bu ligde devre verisi yok: gerekçesi gösterilemeyen yarı bahisleri geri sıraya
                CEZA[(mac_no(m), s[0])] = CEZA.get((mac_no(m), s[0]), 0) + 0.04
            kalan.append(s)
        if kalan:
            cikti.append((m, kalan))
    return cikti, sayac


CEZA = {}  # (maç, bahis) -> kupon seçiminde küçük öncelik cezası; gösterilen ihtimali değiştirmez
MANTIK_YON = Counter()  # tanı: (çıkarma nedeninin başı, tür-yön) -> sayı
UYARILI = set()  # (maç, bahis): mantık kontrolünde uyarı alanlar (100+ kupona hiç girmez)


def degisenler(havuz, klasor, simdi):
    """Günün ilk kuponları kaydedildikten sonra gelen bilgi (kadro, sakatlık, oran) bir bahsi zayıflattıysa söyler."""
    dosya = veri_klasoru() / "gecmis.json" if not klasor else Path("gecmis.json")
    try:
        gecmis = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        return ""
    simdiki = {(m["HomeTeam"], m["AwayTeam"], x[0]): x for m, sec in havuz for x in sec}
    e, gordum, kotu, iyi = html.escape, set(), [], []
    for anahtar, k in gecmis.items():
        if not anahtar.startswith(f"{simdi:%Y-%m-%d} |"):
            continue
        for b in k["maclar"]:
            x = simdiki.get((b["ev"], b["dep"], b["ad"]))
            anah = (b["ev"], b["dep"], b["ad"])
            if not x or "p" not in b or anah in gordum:
                continue
            gordum.add(anah)
            fark = x[2] - b["p"]
            satir = (f"{b['ev']} - {b['dep']}, {b['ad']}: tutma ihtimali %{100 * b['p']:.0f} → %{100 * x[2]:.0f}, "
                     f"oran {b['oran']:.2f} → {x[1]:.2f}")
            if fark <= -0.03:
                kotu.append(satir)
            elif fark >= 0.03:
                iyi.append(satir)
    if not kotu and not iyi:
        return ""
    return ("<section><h2>Sabahki kuponlardan bu yana değişenler</h2><p><small>Günün ilk kuponları kaydedildikten sonra "
            "oranlar, kadro ve sakatlık bilgisi güncellendi. Maça yakın oranlar daha isabetlidir (geçmiş sınamada maçtan "
            "~9 saat önceki oranlar, ~6 gün önceki oranlardan belirgin şekilde daha iyi tahmin etti).</small></p>"
            + ("<p><b>Zayıflayanlar</b>: oynamadıysan bu bahisleri değiştirmeyi düşün.</p><ul>"
               + "".join(f"<li>{e(x)}</li>" for x in kotu) + "</ul>" if kotu else "")
            + ("<p><b>Güçlenenler</b></p><ul>" + "".join(f"<li>{e(x)}</li>" for x in iyi) + "</ul>" if iyi else "")
            + "</section>")


GEC_KALAN = []  # [(getiri, maç, bahis, İddaa oranı, adil oran, kayma, keskin mi)]: bildirim için de kullanılır


def gec_kalan_oranlar(havuz, klasor, simdi, detay=None):
    """İddaa'da geride kalan oranlar: piyasanın (varsa maça yakın keskin oranın) gösterdiği gerçek ihtimal × İddaa
    oranı 1.03'ü geçiyorsa İddaa oranı piyasanın gerisinde kalmıştır. Yanlış alarmı azaltmak için ya keskin oranla
    doğrulanmış olmalı ya da piyasa sabahtan bu yana bu bahsin yönüne en az 2 puan kaymış olmalı (İddaa oranları
    piyasayı geç izlediği için tam bu durumda geride kalır). Bizim verimiz eskiyse yanlış alarm olmasın diye İddaa ile
    piyasa arasında 6 puandan fazla fark olan bahisler alınmaz."""
    GEC_KALAN.clear()
    dosya = veri_klasoru() / "piyasa_gunluk.json" if not klasor else Path("piyasa_gunluk.json")
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    if kayit.get("tarih") != f"{simdi:%Y-%m-%d}":
        kayit = {"tarih": f"{simdi:%Y-%m-%d}", "p": {}}
    sabah = kayit["p"]
    for m, sec in havuz:
        for x in sec:
            if x[7] or len(x) <= 9 or not x[9]:
                continue
            k = f"{mac_no(m)}|{m['Date']}|{x[0]}"
            sabah.setdefault(k, round(x[9], 4))
            if (mac_no(m), x[0]) not in IDDAA:
                continue
            o_i = IDDAA[(mac_no(m), x[0])][0]
            kp = KESKIN_P.get((mac_no(m), x[0]))
            p_ = kp or x[9]
            kayma = x[9] - sabah[k]
            ip = IDDAA_P.get((mac_no(m), x[0]))
            if (p_ * o_i >= 1.03 and (kp or kayma >= 0.0199) and (ip is None or abs(ip - x[9]) <= 0.0601)
                    and not (detay is not None and gerekcesiz_bahis(detay, m, x))):
                GEC_KALAN.append((p_ * o_i, m, x[0], o_i, 1 / p_, kayma, bool(kp)))
    GEC_KALAN.sort(key=lambda z: -z[0])
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    if not GEC_KALAN:
        return ""
    e = html.escape
    return ("<section class='uyari-kutu'><h2>İddaa'da geride kalan oranlar</h2><p><small>Bu bahislerde İddaa oranı, "
            "piyasanın şu anki adil oranından yüksek: İddaa oranları piyasayı geç izlediği için bazen birkaç saat böyle "
            "kalır. Oynamadan önce İddaa'daki oranın hâlâ aynı olduğuna bak.</small></p><ul>"
            + "".join(f"<li><b>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</b> ({e(m['Date'])} {e(m['Time'])}): {e(ad)}, "
                      f"İddaa {o_i:.2f}, adil oran {adil:.2f}"
                      + (" (maça yakın keskin oranla doğrulandı)" if kes else
                         f" (piyasa sabahtan bu yana bu yöne {100 * ky:.0f} puan kaydı)")
                      + f". 100 TL'den ortalama {100 * g:.0f} TL.</li>"
                      for g, m, ad, o_i, adil, ky, kes in GEC_KALAN[:5])
            + "</ul></section>")


def ntfy_konu():
    """Telefona bildirim (ntfy, ücretsiz, hesap gerekmez): ntfy uygulamasında abone olunan konu adı."""
    dosya = veri_klasoru() / "ntfy.txt"
    try:
        return dosya.read_text(encoding="utf-8").strip() if dosya.exists() else ""
    except Exception:
        return ""


def site_adresi():
    depo = os.environ.get("GITHUB_REPOSITORY", "")
    return f"https://{depo.split('/')[0]}.github.io/{depo.split('/')[1]}/" if "/" in depo else None


def bildirim_gonder(konu, baslik, metin, oncelik=3, etiket="soccer"):
    govde = {"topic": konu, "title": baslik, "message": metin, "priority": oncelik, "tags": [etiket]}
    if site_adresi():
        govde["click"] = site_adresi()
    istek = urllib.request.Request("https://ntfy.sh/", data=json.dumps(govde).encode(),
                                   headers={"Content-Type": "application/json", "User-Agent": "kupon-uygulamasi/1.0"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        r.read()


def bildirimler(kayit, havuz, simdi, klasor):
    """Günde bir kez “kuponlar hazır”; gün içinde kupondaki bir bahis haberle ya da oran hareketiyle zayıflarsa ve
    İddaa'da geride kalan oran çıkarsa haber verir. Aynı şey aynı gün iki kez gönderilmez."""
    konu = ntfy_konu()
    if not konu or klasor:
        return 0
    dosya = veri_klasoru() / "bildirim.json"
    try:
        durum = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        durum = {}
    gun = f"{simdi:%Y-%m-%d}"
    if durum.get("tarih") != gun:
        durum = {"tarih": gun, "gonderilen": []}
    gonderilen = set(durum["gonderilen"])
    mesajlar = []  # (kimlikler, başlık, metin, öncelik)
    if "kuponlar" not in gonderilen and kayit:
        satir = []
        for baslik, k in kayit:
            if "Rahat kupon" in baslik or "Ana kupon" in baslik or "Az kayıplı: tek maç" in baslik:
                p_ = math.prod(x[2] for _, x in k[2])
                satir.append(f"{baslik.split(' · ')[-1].split(' (')[0]} ({baslik.split(' · ')[0]}): oran {k[1]:.2f}, "
                             f"tutma ihtimali %{100 * p_:.0f}")
        mesajlar.append((["kuponlar"], "Günün kuponları hazır", "\n".join(satir[:4]) or "Kuponlar sayfada.", 3))
    # sabah kaydedilen kupon bahisleri: haberle çıkarıldıysa ya da ihtimali belirgin düştüyse
    try:
        gecmis = json.loads((veri_klasoru() / "gecmis.json").read_text(encoding="utf-8"))
    except Exception:
        gecmis = {}
    simdiki = {(m["HomeTeam"], m["AwayTeam"], x[0]): (m, x) for m, sec in havuz for x in sec}
    degisen, gordum = [], set()
    for anahtar, k in gecmis.items():
        if not anahtar.startswith(gun + " |"):
            continue
        for b in k["maclar"]:
            a_ = (b["ev"], b["dep"], b["ad"])
            if a_ in gordum or a_ not in simdiki:
                continue
            m, x = simdiki[a_]
            karar = YZ_KARAR.get((mac_no(m), b["ad"]))
            if karar and karar[0].startswith("ÇIKAR"):
                gordum.add(a_)
                degisen.append(("yz§" + "§".join(a_), f"{b['ev']} - {b['dep']}, {b['ad']}: haber nedeniyle önerilmiyor "
                                                      f"({karar[1][:120]})"))
            elif b.get("p") is not None:  # 16.12 13.50'den önceki kayıtlarda ihtimal yazılı değil
                gordum.add(a_)
                if x[2] - b["p"] <= -0.05:
                    degisen.append(("dus§" + "§".join(a_), f"{b['ev']} - {b['dep']}, {b['ad']}: tutma ihtimali "
                                                           f"%{100 * b['p']:.0f} → %{100 * x[2]:.0f}"))
    yeni_ = [(i, t) for i, t in degisen if i not in gonderilen][:4]
    if yeni_:
        mesajlar.append(([i for i, _ in yeni_], "Kupondaki bir bahis zayıfladı",
                         "\n".join(t for _, t in yeni_) + "\nOynamadıysan bu bahsi değiştirmeyi düşün.", 4))
    gk = [] if nobet_aktif(simdi) else [(f"gec§{mac_no(m)}§{ad}", f"{m['HomeTeam']} - {m['AwayTeam']}: {ad}, İddaa {o_i:.2f}, adil oran {adil:.2f}, "
                                    f"100 TL'den ortalama {100 * g:.0f} TL")
          for g, m, ad, o_i, adil, ky, kes in GEC_KALAN[:3]]
    gk = [(i, t) for i, t in gk if i not in gonderilen]
    if gk:
        mesajlar.append(([i for i, _ in gk], "İddaa'da geride kalan oran",
                         "\n".join(t for _, t in gk) + "\nOynamadan önce İddaa'daki oranın değişmediğine bak.", 4))
    # kullanıcı isteği (20.12): Rahat kuponun bütün ilk 11'leri açıklanınca "son hali" bildirimi (aynı kupon bir kez)
    for baslik, k in kayit or []:
        if "Rahat kupon" not in baslik or not k:
            continue
        sec_ = k[2]
        if not all(ilk11_durumu(m) for m, _ in sec_):
            continue
        if any(baslama_ms(m) <= simdi.timestamp() * 1000 for m, _ in sec_):
            continue  # maçı başlamış bacak varsa artık oynanamaz
        kim_ = "son§" + "§".join(f"{mac_no(m)}§{s[0]}" for m, s in sec_)
        if kim_ in gonderilen:
            continue
        p_ = math.prod(s[2] for _, s in sec_)
        metin_ = "\n".join(f"{m['Time']} {m['HomeTeam']} - {m['AwayTeam']}: {s[0]} "
                            f"({IDDAA.get((mac_no(m), s[0]), (s[1],))[0]:.2f})" for m, s in sec_)
        mesajlar.append(([kim_], "Rahat kupon: son hali",
                         metin_ + f"\nToplam oran {k[1]:.2f}, 10 denemede yaklaşık {10 * p_:.0f} tutar. İlk 11'ler "
                         "açıklandı ve kupon onlara göre kontrol edildi.", 4))
    kf = [(f"kart§{mac_no(m)}§{taraf}", f"{m['HomeTeam']} - {m['AwayTeam']} ({m['Time']}): Toplam kart 4.5 {taraf}, "
                                         f"İddaa {o_:.2f}, tahminlerle 100 TL'den ortalama {100 * ev:.0f} TL")
          for ev, m, taraf, o_, ps, _ in KART_FIRSAT if ev >= 1.10]
    kf = [(i, t) for i, t in kf if i not in gonderilen][:5]
    if kf:
        mesajlar.append(([i for i, _ in kf], "Kârlı kart bahsi",
                         "\n".join(t for _, t in kf) + "\nOynamadan önce İddaa'daki oranın aynı olduğuna bak. "
                         "Kart bulgusu gerçek sonuçlarla henüz doğrulanmadı.", 3))
    gonderildi = 0
    for kimlikler, baslik, metin, oncelik in mesajlar:
        try:
            bildirim_gonder(konu, baslik, metin, oncelik)
        except Exception as h:
            UYARILAR.append(f"Telefona bildirim gönderilemedi: {h}")
            print(UYARILAR[-1])
            break
        gonderilen.update(kimlikler)
        gonderildi += 1
    durum["gonderilen"] = sorted(gonderilen)
    try:
        dosya.write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return gonderildi


def gunun_onerisi(kayit):
    """Kullanıcı isteği (20.12): "sistem mantıklı düşünüp en iyisini desin; az parayla oynuyorum, küçük oranlar
    ileri taşımaz". Günün kuponları İddaa oranı ve gerçekçi ihtimalle karşılaştırılır: 3 ve üstü oranlı kuponlar
    arasında 100 TL'den en çok geri dönmesi beklenen önerilir; yanında en sağlam düşük oranlı seçenek."""
    v = []
    for b_, k in kayit or []:
        if not k or not k[2] or "100+" in b_:
            continue
        io = [IDDAA.get((mac_no(m), s[0]), (None,))[0] for m, s in k[2]]
        if not all(io):
            continue
        O = math.prod(io)
        P = math.prod(gercekci_p(s) for _, s in k[2])
        deger_n = sum(1 for (m, s), o in zip(k[2], io) if gercekci_p(s) * o >= 1.02)
        v.append((P * O, P, O, b_, len(k[2]), deger_n))
    if not v:
        return ""
    # kullanıcı hedefi (21.12): "en azından 17'de 5-6 tutsun". Dengeli kupon (2.5-3.5) varsa önerim odur (sınamada %33);
    # yüksek oran isteyene en iyi 5+ kupon, daha sağlam isteyene rahat kupon ayrıca yazılır
    dengeli_ = max((x for x in v if x[3].split(" · ")[-1].startswith("Dengeli")), key=lambda x: x[1], default=None)
    yuksek = [x for x in v if x[2] >= 3.0 and x is not dengeli_]
    en = dengeli_ or max(yuksek or v, key=lambda x: (round(x[0], 3), x[1]))
    buyuk_ = max((x for x in v if x[2] >= 5.0 and x is not en), key=lambda x: (round(x[0], 3), x[1]), default=None) \
        if dengeli_ else None
    rahat_ = max((x for x in v if x[2] < 2.5 and x is not en), key=lambda x: x[1], default=None)
    e = html.escape
    ad = lambda b_: b_.split(" · ")[-1].split(":")[0].split(" (")[0]
    bolum = lambda b_: b_.split(" · ")[0]
    return ("<section class='oneri'><h2>Bugün önerim</h2><p><b>" + e(ad(en[3])) + "</b> <small>(" + e(bolum(en[3])) + ")</small>: "
            f"toplam oran <b>{en[2]:.2f}</b>, {en[4]} maç; tutma ihtimali %{100 * en[1]:.0f}, hesabıma göre 100 TL'den "
            f"ortalama {100 * en[0]:.0f} TL döner." + (f" Bacaklarının {en[5]} tanesi oranından sık gelir." if en[5] else "")
            + "</p>" + (f"<p><small>Yüksek oran istersen: <b>{e(ad(buyuk_[3]))}</b>, oran {buyuk_[2]:.2f}, tutma "
                        f"%{100 * buyuk_[1]:.0f}.</small></p>" if buyuk_ else "")
            + (f"<p><small>Daha sağlam istersen: <b>{e(ad(rahat_[3]))}</b>, oran {rahat_[2]:.2f}, 10 denemede "
               f"{10 * rahat_[1]:.0f} tutar.</small></p>" if rahat_ else "") + SINAMA_KUTUSU + "</section>")


# Kullanıcı isteği (21.12): "elle tutulur bir şey ver". 4 sezon, 20 lig, 24.939 maçın gerçek oranları ve sonuçlarıyla
# her maç günü kuponlar yeniden kuruldu (Pinnacle ihtimali, İddaa fiyatı ≈ piyasa ortalaması × 0.93, günde 2 kupon).
# Tahmin edilen ve gerçekleşen tutma neredeyse aynı çıktı; oran bandı tutma sıklığını belirliyor.
SINAMA_KUTUSU = ("<details><summary><small>Hangi kupon ne sıklıkla tutar? (4 sezon, 20 lig, 24.939 maçla sınandı)"
                 "</small></summary><p><small>Her maç günü kuponlar gerçek oranlar ve sonuçlarla yeniden kuruldu:"
                 "</small></p><ul><li><small><b>1.5-2.3 oranlı 2 maç</b> (Rahat): 1.388 kuponun %60'ı tuttu, "
                 "17'de 10.</small></li><li><small><b>2.5-3.5 oranlı 2-3 maç</b> (Dengeli): 1.198 kuponun %33'ü tuttu, "
                 "17'de 5-6.</small></li><li><small><b>5-10 oranlı 2-3 maç</b> (Ana): 691 kuponun %16'sı tuttu, "
                 "17'de 3.</small></li></ul><p><small>Aynı toplam oranda az maçlı kupon daha sık tutar; maç sonucu "
                 "bacaklı 2'li kupon 5-10 bandında en iyisiydi (%16.6). Sistemin ihtimalleri sınamada gerçekleşenle "
                 "örtüştü (ör. 5-10'da hesap %15.3, gerçek %15.8).</small></p></details>")


def gunun_yorumu(havuz, ozet, kayit, detay):
    """Sayfanın başında: bugün nasıl bir gün, ne kadar güvenilir, mantık kuralları ne yaptı."""
    if not havuz:
        return "<section><h2>Günün yorumu</h2><p>Bugün kupon kurulacak maç yok.</p></section>"
    e = html.escape
    gunler = sorted({tarih(m["Date"]) for m, _ in havuz})
    buyuk, avrupa, diger = (ozet["Süper Lig + 5 Büyük Lig"], ozet["Avrupa Kupaları"], ozet["Diğer Ligler"])
    yazi = [f"{' ve '.join(f'{g:%d.%m}' for g in gunler)} için {len(havuz)} maç incelendi: büyük liglerde {buyuk}, "
            f"Avrupa kupalarında {avrupa}, diğer liglerde {diger}."]
    paylar = {}
    for m, _ in havuz:
        o = [m["oran"].get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
        if all(o):
            paylar.setdefault(m["Div"] in BUYUK, []).append(sum(1 / x for x in o) - 1)
    tum = [x for v in paylar.values() for x in v]
    if paylar:
        yazi.append(f"Bu maçlarda bahis şirketlerinin ortalama payı %{100 * sum(tum) / len(tum):.1f}"
                    + (f" (büyük liglerde %{100 * sum(paylar[True]) / len(paylar[True]):.1f})" if paylar.get(True) else "")
                    + ". Pay ne kadar yüksekse uzun vadede kayıp o kadar büyük olur.")
    iz = iddaa_ozeti(havuz)
    if iz:
        yazi.append(f"İddaa'da bu maçların {iz[2]} bahsine bakıldı: 100 TL'lik tek bahiste ortalama {100 * iz[0]:.0f} TL geri "
                    f"döner (yabancı sitelerde yaklaşık 93-95 TL). 5 maçlık kuponda bu {100 * iz[0] ** 5:.0f} TL'ye iner. "
                    f"Bugün İddaa oranı gerçek ihtimalin üstünde olan (değerli) bahis: {iz[1]}.")
    if not buyuk:
        yazi.append("Bugün büyük liglerde maç yok. "
                    + ("Avrupa kupalarında korner, kart ve şut verisi yok; takımlar 5-6 maç oynadığı için istatistik "
                       "zayıf. " if avrupa else "")
                    + ("Diğer liglerde veri daha az, bahis şirketi payı daha yüksek ve sürpriz daha sık. " if diger else "")
                    + "Bugün az oynamak ya da hiç oynamamak mantıklı.")
    olumsuz = [x for v in ISTIHBARAT.values() for x in v if x["yon"] < 0]
    if olumsuz:
        yeni = sum(x["yeni"] for x in olumsuz)
        yazi.append(f"Haberlerde {len({id(v) for v in ISTIHBARAT.values() if any(x['yon'] < 0 for x in v)})} maçta "
                    f"sakatlık, ceza, kriz ya da rotasyon haberi bulundu ({len(olumsuz)} başlık"
                    f"{f', {yeni} tanesi oranlar güncellendikten sonra çıktı' if yeni else ''}). Bu haberlere ters düşen "
                    "bahisler kuponlarda geri sıraya kondu; bahsin altındaki “Maç istihbaratı”ndan oku.")
    if YZ_BULGU:
        yazi.append(f"Yapay zeka {len(YZ_BULGU)} maçı web'de araştırdı; “çıkar” dediği bahisler kuponlara alınmadı "
                    f"({ozet['yz']} bahis).")
    if PINN_DURUM.get("mac"):
        yazi.append(f"Pinnacle oranları (en isabetli bahis şirketi, maç öncesi güncel) {PINN_DURUM['mac']} maçta "
                    "bahislerin ihtimaline işlendi; sabahki İngiliz bahis şirketleri ortalamasının yerine geçti.")
    elif PINN_DURUM and not PINN_DURUM.get("anahtar"):
        yazi.append("Pinnacle tahtası için ücretsiz kişisel anahtar yok (PINN_ANAHTAR); eklenirse bütün maçlarda "
                    "Pinnacle oranı her çalışmada kullanılır.")
    if KESKIN_DURUM and KESKIN_DURUM[0]:
        yazi.append(f"Maça yakın keskin oran (Pinnacle, yoksa bahis borsası) kontrolü açık: maç gününde (büyük liglerde ve Avrupa kupalarında 10, diğerlerinde 3 saat kala) İddaa ile "
                    f"karşılaştırılıyor. Bu ay kalan ücretsiz kredi: {KESKIN_DURUM[1]}."
                    + (f" Şu an {len({k[0] for k in KESKIN_P})} maçın keskin oranı alındı." if KESKIN_P else
                       " Şu an keskin oranı alınacak yakın maç yok."))
    if ozet["keskin"]:
        yazi.append(f"Maça yakın keskin oranlar (Pinnacle ya da bahis borsası) {ozet['keskin']} bahiste bizim oranlardan düşük ihtimal verdi; "
                    "son dakika bilgisi olabileceği için bu bahisler kuponlara alınmadı.")
    degerli = sorted(((kp * IDDAA[k][0], k, kp) for k, kp in KESKIN_P.items() if k in IDDAA and kp * IDDAA[k][0] >= 1.02),
                     reverse=True)
    for d_, (mn, ad_), kp in degerli[:3]:
        yazi.append(f"Keskin oranla doğrulanmış DEĞERLİ İddaa bahsi: {mn.split('|')[1]} - {mn.split('|')[2]}, {ad_} "
                    f"(İddaa {IDDAA[(mn, ad_)][0]:.2f}, maça yakın gerçek ihtimal %{100 * kp:.0f}: 100 TL'den ortalama "
                    f"{100 * d_:.0f} TL). İddaa oranı piyasadan geride kalmış olabilir; oynamadan önce oranın hâlâ aynı olduğuna bak.")
    if ozet["iddaa"]:
        yazi.append(f"İddaa'nın güncel oranları {ozet['iddaa']} bahiste bizim oranlardan belirgin düşük ihtimal verdi "
                    "(normalde en fazla 2 puan fark olur); oranlarımız eskimiş ya da yeni haber gelmiş olabileceği için "
                    "bu bahisler kuponlara alınmadı.")
    if ozet["gerekcesiz"]:
        yazi.append(f"{ozet['gerekcesiz']} bahis seçeneği gerekçesiz olduğu için kuponlara alınmadı: ya tek/çift gol "
                    "gibi yazı-tura bahsiydi ya da yarıdan az tutup takımların verisi (rakip gücüne göre hesap, bu sezonki "
                    "maçlar) onu oranın gösterdiğinden olası göstermiyordu. Yüksek oranlı bir bahis ancak bu kanıt "
                    "varsa seçilir ve gerekçesi yazılır.")
    if ozet["senaryo"]:
        yazi.append(f"{ozet['senaryo']} bahis seçeneği maçın senaryosuna ters olduğu için kuponlara alınmadı: tutma "
                    "ihtimali yarıdan azken ancak sistemin güçlü beklentisi (ör. favorinin kazanması, bol gol) boşa "
                    "çıkarsa tutuyorlardı; yalnız oranı yükseltmek için seçilirlerdi.")
    if ozet["mantik"] or ozet["uyum"]:
        yazi.append(f"Mantık kontrolü {ozet['mantik'] + ozet['uyum']} bahis seçeneğini kuponların dışında tuttu: bu "
                    "takımların maçlarında yeterince olmamış (bileşik bahislerde parçalarından biri bile) ya da verilerin "
                    "çoğu karşı çıkan bahisler. Sınamada bu tür bahisler oranların dediğinden daha az tuttu.")
    if DENETIM:
        yazi.append("Veri denetimi: " + ", ".join(f"{v} {k}" for k, v in DENETIM.items())
                    + " ayıklandı; bunlar hesaplara katılmadı.")
    rot = sum(1 for _, b in detay.baglam.values() if b.get("rotasyon"))
    derbi = sum(1 for _, b in detay.baglam.values() if b.get("derbi"))
    if rot:
        yazi.append(f"{rot} maçta takımlardan biri Avrupa maçı arasında (3 gün içinde); kadro değişikliği olabilir. "
                    "Oranlar bunu genelde hesaba kattığı için bu takımların taraf bahisleri çıkarılmadı, geri sıraya alındı.")
    if TARZ:
        acik_ = sum(1 for t in TARZ.values() if t[0] and t[0] > 1.03)
        kapali_ = sum(1 for t in TARZ.values() if t[0] and t[0] < 0.97)
        yazi.append(f"Oyun tarzı: {acik_} maçta iki takımın maçları bol şutlu (açık), {kapali_} maçta az şutlu (kapalı). "
                    "21 sezonluk sınamada böyle maçlarda gol, oranların beklediğinden sırasıyla sık ve seyrek çıktığı "
                    "için bu maçların alt/üst ihtimalleri biraz düzeltildi.")
    if derbi:
        yazi.append(f"{derbi} derbi var; derbilerde taraf bahisleri geri sıraya kondu.")
    if ozet["pay"]:
        toplam = sum(len(sec) for _, sec in havuz)
        yazi.append(f"Bahis şirketi payı %7'den yüksek olan seçenekler kuponlara alınmadı (bugün her 100 seçenekten "
                    f"yaklaşık {100 * ozet['pay'] / max(1, toplam):.0f} tanesi).")
    if ozet["rotasyon"]:
        yazi.append(f"Avrupa maçı arasındaki takımların lehine {ozet['rotasyon']} taraf bahsi kuponlara alınmadı.")
    if ozet["eski oran"]:
        yazi.append(f"{ozet['eski oran']} maçın oranı 36 saattir güncellenmediği için kupona alınmadı.")
    if ozet["iddaa dışı bahis"]:
        yazi.append("Kuponlara yalnız İddaa'da oynanabilen bahisler alındı: İddaa bülteninde olmayan "
                    f"{ozet['iddaa dışı bahis']} bahis (ikinci yarı golü, sarı kart gibi)"
                    + (f" ve bültende bulunamayan {ozet['iddaa dışı maç']} maç" if ozet["iddaa dışı maç"] else "")
                    + " kuponlara girmedi.")
    yazi.append("Kuponlarda oranı tahmini (≈) olan en fazla 1 bahis var; o bahsi İddaa'da bulamazsan ya da oranı "
                "değer sınırının altındaysa kuponu oynama.")
    tek = next((k for b, k in kayit if b.endswith("Az kayıplı: tek maç") and k), None)
    en_az = "-"
    if tek:
        m, s = tek[2][0]
        en_az = f"%{100 * (1 - s[2]):.0f}"
        oran_ = (f"İddaa oranı {IDDAA[(mac_no(m), s[0])][0]:.2f}" if (mac_no(m), s[0]) in IDDAA else f"oran ≈{s[1]:.2f}")
        yazi.append(f"Bugünün en az riskli tek seçimi: {m['HomeTeam']} - {m['AwayTeam']}, {s[0]} "
                    f"({oran_}, tutma ihtimali %{100 * s[2]:.0f}).")
    pay_ = f"%{100 * sum(tum) / len(tum):.1f}" if paylar else "-"
    sayilar = ((str(len(havuz)), "maç incelendi"), (pay_, "bahis şirketinin ortalama payı"),
               (en_az, "en az riskli seçimin riski"))
    return ("<section class='tabela'><h2>Günün yorumu</h2><div class='tabela-sayi'>"
            + "".join(f"<div><b>{e(a)}</b><span>{e(b)}</span></div>" for a, b in sayilar)
            + "</div><ul>" + "".join(f"<li>{e(x)}</li>" for x in yazi) + "</ul></section>")


# ---------- İddaa oranları: iddaa.com'un herkese açık bülteni ----------
IDDAA_SITE = "https://sportsbookv2.iddaa.com/sportsbook"
IDDAA = {}        # (maç no, bahis adı) -> (İddaa oranı, MBS)
IDDAA_MAC = {}    # maç no -> İddaa'daki maç adı
IDDAA_P = {}      # (maç no, bahis adı) -> İddaa'nın payı ayıklanmış güncel ihtimali
IDDAA_KAPSAM = []  # [İddaa'yla eşleşen maç, havuzdaki maç]
IDDAA_HAM = {}     # maç no -> {"kod|çizgi|seçenek": oran}: eşlemediğimiz pazarlar dahil bütün İddaa oranları
IDDAA_PAY = {}    # İddaa pazar kodu -> o gün eşleşen maçlardaki payların listesi (1.17 = %17 pay)
IDDAA_OLAY = {}   # maç no -> (İddaa olay no, İddaa ev adı, İddaa deplasman adı)
IDDAA_AYR = {}    # maç no -> {"kod|çizgi|seçenek": oran}: maç ayrıntısındaki bütün pazarlar (büyük maçlarda 70+ tür)
IDDAA_PAZAR_AD = {"1_1": "Maç sonucu", "2_92": "Çifte şans", "2_101": "Alt/Üst", "2_60": "İlk yarı alt/üst",
                  "2_88": "İlk yarı sonucu", "2_36": "İkinci yarı sonucu", "2_89": "Karşılıklı gol",
                  "2_720": "İlk yarı karşılıklı gol", "2_91": "Tek/çift", "2_603": "Ev sahibi gol alt/üst",
                  "2_604": "Deplasman gol alt/üst", "2_722": "İlk yarı ev sahibi gol", "2_723": "İlk yarı deplasman gol",
                  "2_77": "İlk yarı çifte şans", "2_100": "Handikaplı maç sonucu", "2_7": "Maç sonucu ve alt/üst",
                  "2_698": "Maç sonucu ve karşılıklı gol", "2_90": "İlk yarı/maç sonucu", "2_6": "En çok gol olan yarı",
                  "2_4": "Toplam gol aralığı", "2_700": "Karşılıklı gol ve alt/üst", "2_48": "Korner alt/üst"}
_IDDAA_TAKMA = {"avs futebol": "afs", "kopenhag": "kobenhavn", "kizil yildiz": "red star belgrade", "cska sofya": "cska sofia",
                "banja luka": "borac", "sporting lizbon": "sporting", "benfika": "benfica", "porto": "porto",
                "bayern munih": "bayern munich", "atletico madrid": "atletico madrid", "inter": "internazionale",
                "manchester united": "manchester united", "manchester city": "manchester city",
                "tottenham": "tottenham", "wolverhampton": "wolverhampton", "nottingham forest": "nottingham forest",
                "kuopion": "kups kuopio", "k almaty": "kairat almaty", "st truidense": "sint truidense"}


def iddaa_bulteni(klasor):
    """iddaa.com bülteni: futbol maçları, pazarlar ve oranlar. Türkiye dışından erişim engellenebilir."""
    def al(yol, dosya):
        if klasor:
            return json.loads((Path(klasor) / dosya).read_text(encoding="utf-8"))
        istek = urllib.request.Request(f"{IDDAA_SITE}/{yol}", headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
        with urllib.request.urlopen(istek, timeout=20) as r:
            return json.loads(r.read())
    if klasor not in _BULTEN:  # aynı çalıştırmada bülten bir kez indirilir (kart/korner verisi ve oran eşleme ortak)
        _BULTEN[klasor] = al("events?st=1&type=0&version=0", "iddaa_events.json")["data"]["events"]
    return _BULTEN[klasor]


_BULTEN = {}


def _benzerlik(a, b):
    import difflib
    a = _IDDAA_TAKMA.get(ad_anahtari(a), ad_anahtari(a))
    b = ad_anahtari(b, True)
    if a == b:
        return 1.0
    x, y = set(a.split()), set(b.split())
    if x and y and (x <= y or y <= x) and any(len(w) >= 4 for w in x & y):
        return 0.95
    return difflib.SequenceMatcher(None, a, b).ratio()


def _iddaa_secenek(ad):
    """Bizim bahis adı -> (İddaa pazarı, çizgi, İddaa seçenek adı) ya da None."""
    X = {"1": "1", "X": "0", "2": "2"}
    kurallar = (
        (r"Maç sonucu (1|X|2)", lambda g: ("1_1", "", X[g[0]])),
        (r"Çifte şans (1X|X2|12)", lambda g: ("2_92", "", {"1X": "1 ve 0", "X2": "0 ve 2", "12": "1 ve 2"}[g[0]])),
        (r"(\d+\.5) (Alt|Üst)", lambda g: ("2_101", g[0], g[1])),
        (r"İlk yarı (\d+\.5) (Alt|Üst)", lambda g: ("2_60", g[0], g[1])),
        (r"İlk yarı sonucu (1|X|2)", lambda g: ("2_88", "", X[g[0]])),
        (r"İkinci yarı sonucu (1|X|2)", lambda g: ("2_36", "", X[g[0]])),
        (r"Karşılıklı gol (Var|Yok)", lambda g: ("2_89", "", g[0])),
        (r"İlk yarı Karşılıklı gol (Var|Yok)", lambda g: ("2_720", "", g[0])),
        (r"Toplam gol (Tek|Çift)", lambda g: ("2_91", "", g[0])),
        (r"Ev sahibi (\d+\.5) (Alt|Üst)", lambda g: ("2_603", g[0], g[1])),
        (r"Deplasman (\d+\.5) (Alt|Üst)", lambda g: ("2_604", g[0], g[1])),
        (r"İlk yarı Ev sahibi (\d+\.5) (Alt|Üst)", lambda g: ("2_722", g[0], g[1])),
        (r"İlk yarı Deplasman (\d+\.5) (Alt|Üst)", lambda g: ("2_723", g[0], g[1])),
        (r"İlk yarı Çifte şans (1X|X2|12)", lambda g: ("2_77", "", {"1X": "1 ve 0", "X2": "0 ve 2", "12": "1 ve 2"}[g[0]])),
        (r"Handikap \((\d+):(\d+)\) (1|X|2)", lambda g: ("2_100", str(int(g[0]) - int(g[1])), X[g[2]])),
        (r"Maç sonucu (1|X|2) ve (\d+\.5) (Alt|Üst)", lambda g: ("2_7", g[1], f"{X[g[0]]} ve {g[2]}")),
        (r"Maç sonucu (1|X|2) ve Karşılıklı gol (Var|Yok)", lambda g: ("2_698", "", f"{X[g[0]]} ve {g[1]}")),
        (r"İlk yarı/Maç sonucu (1|X|2)/(1|X|2)", lambda g: ("2_90", "", f"{X[g[0]]}/{X[g[1]]}")),
        (r"Toplam gol: daha çok gol (ilk|ikinci) yarıda", lambda g: ("2_6", "", "1." if g[0] == "ilk" else "2.")),
        (r"Toplam gol: iki yarıda eşit", lambda g: ("2_6", "", "Eşit")),
        (r"Toplam gol (0-1|2-3|4-5)", lambda g: ("2_4", "", f"{g[0]} gol")),
        (r"Toplam gol 6 ve üzeri", lambda g: ("2_4", "", "6+ gol")),
        (r"Karşılıklı gol (Var|Yok) ve (\d+\.5) (Alt|Üst)", lambda g: ("2_700", g[1], f"{g[2]} ve {g[0]}")),
        (r"Korner (\d+\.5) (Alt|Üst)", lambda g: ("2_48", g[0], g[1])),
        # İddaa'nın kendi pazar tablosu (get_market_config, 20.12.2026): 2_658 = "Toplam Kart Sayısı Alt/Üst";
        # 2_49 = "1. Yarı Toplam Korner Sayısı" (önceden yanlışlıkla kart sanılmıştı)
        (r"Toplam kart (\d+\.5) (Alt|Üst)", lambda g: ("2_658", g[0], g[1])),
        (r"Ev sahibi korner (\d+\.5) (Alt|Üst)", lambda g: ("2_822", g[0], g[1])),
        (r"Deplasman korner (\d+\.5) (Alt|Üst)", lambda g: ("2_823", g[0], g[1])),
    )
    for desen, f in kurallar:
        x = re.fullmatch(desen, ad)
        if x:
            return f(x.groups())
    return None


def _sov(x):
    try:
        return f"{float(x):g}"
    except (TypeError, ValueError):
        return str(x or "")


def iddaa_ayrinti(kim):
    """Bir maçın İddaa ayrıntısı: bültende görünmeyen ek pazarlar dahil (büyük maçlarda 70+ pazar türü)."""
    istek = urllib.request.Request(f"{IDDAA_SITE}/event/{kim}", headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        d_ = json.loads(r.read())
    v_ = d_.get("data") if isinstance(d_, dict) else None
    return v_ if isinstance(v_, dict) else None


def iddaa_ayrinti_topla(klasor):
    """Eşleşen maçların İddaa ayrıntısı (ek pazarlar). 3 saat önbellekte tutulur; İddaa'ya gereksiz yük binmez."""
    if klasor or not IDDAA_OLAY:
        return
    dosya = veri_klasoru() / "iddaa_ayrinti.json"
    try:
        onb = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        onb = {}
    simdi_ = time.time()
    gerek = [v[0] for v in IDDAA_OLAY.values() if v[0] and simdi_ - onb.get(str(v[0]), [0])[0] > 3 * 3600]

    def al(kim):
        try:
            d_ = iddaa_ayrinti(kim)
            v_ = {f"{p_.get('t')}_{p_.get('st')}|{_sov(p_.get('sov'))}|{o.get('n')}": o.get("odd")
                  for p_ in (d_ or {}).get("m") or [] for o in p_.get("o") or [] if (o.get("odd") or 0) > 1.01}
            v_.update({f"{p_.get('t')}_{p_.get('st')}|{_sov(p_.get('sov'))}|MBS": p_.get("mbc") or (d_ or {}).get("mbc") or 1
                       for p_ in (d_ or {}).get("m") or []})
            return kim, v_
        except Exception:
            return kim, None
    with ThreadPoolExecutor(4) as ex:
        for kim, v_ in ex.map(al, gerek):
            if v_ is not None:
                onb[str(kim)] = [simdi_, v_]
    onb = {a_: v_ for a_, v_ in onb.items() if simdi_ - v_[0] < 3 * 86400}
    try:
        dosya.write_text(json.dumps(onb), encoding="utf-8")
    except Exception:
        pass
    for mn, (kim, _, _) in IDDAA_OLAY.items():
        if str(kim) in onb:
            IDDAA_AYR[mn] = onb[str(kim)][1]
    print(f"İddaa ayrıntısı: {len(IDDAA_AYR)} maç ({len(gerek)} yeni çekildi); maç başına ortalama "
          f"{sum(len(v) for v in IDDAA_AYR.values()) / max(1, len(IDDAA_AYR)):.0f} seçenek")


def _poisson_ters(p_alt, c):
    """P(X <= c) = p_alt olan Poisson ortalaması (ikiye bölme)."""
    a, b = 0.01, 40.0
    for _ in range(50):
        o = (a + b) / 2
        q, t, cdf = math.exp(-o), math.exp(-o), math.exp(-o)
        for i in range(1, int(c) + 1):
            t *= o / i
            cdf += t
        if cdf > p_alt:
            a = o
        else:
            b = o
    return (a + b) / 2


IDDAA_PAZAR_ADLARI = {}  # İddaa'nın kendi pazar tablosu: "2_49" -> ad (get_market_config)


def iddaa_pazar_adlari():
    """İddaa'nın pazar tablosu (get_market_config): kod -> ad. Bulunamayan kodlar için yapı tanısı yazar."""
    istek = urllib.request.Request("https://sportsbookv2.iddaa.com/sportsbook/get_market_config",
                                   headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
    with urllib.request.urlopen(istek, timeout=20) as r:
        v = json.loads(r.read())
    bul = {}

    def gez(x, yol, ust_ad):
        if isinstance(x, dict):
            ad = x.get("n") if isinstance(x.get("n"), str) else ust_ad
            for a, y in x.items():
                if isinstance(a, str) and re.fullmatch(r"\d+_\d+", a):
                    if isinstance(y, str):
                        bul.setdefault(a, []).append(y)
                    elif isinstance(y, dict) and isinstance(y.get("n"), str):
                        bul.setdefault(a, []).append(y["n"])
                    else:
                        bul.setdefault(a, []).append(f"[{ad}]")
                gez(y, yol + "/" + str(a), ad)
        elif isinstance(x, list):
            for i, y in enumerate(x):
                if isinstance(y, str) and re.fullmatch(r"\d+_\d+", y):
                    bul.setdefault(y, []).append(f"[{ust_ad}]")
                else:
                    gez(y, yol + f"[{i}]", ust_ad)
    gez(v, "", "")
    IDDAA_PAZAR_ADLARI.clear()
    IDDAA_PAZAR_ADLARI.update({a: " | ".join(dict.fromkeys(b)) for a, b in bul.items()})
    print(f"İddaa pazar tablosu: {len(IDDAA_PAZAR_ADLARI)} kod. Bizim eşlemelerimiz İddaa'da: " + "; ".join(
        f"{a} {b} = {IDDAA_PAZAR_ADLARI.get(a, '?').split(' | ')[0]}" for a, b in
        list(IDDAA_PAZAR_AD.items()) + [("2_658", "Toplam kart"), ("2_822", "Ev sahibi korner"), ("2_823", "Deplasman korner"),
                                        ("2_17", "Kırmızı kart"), ("2_802", "Penaltı")]))


def ayrinti_kimlik(havuz, ham):
    """İddaa'nın ayrıntı pazarlarında kodun ne olduğunu veriyle bulma: her kod ve çizgide ima edilen ortalama (Poisson
    tersinden) ile Pinnacle'ın korner beklentisi (toplam, ev, deplasman) ve kart modelimizin beklentisi (toplam, ev,
    deplasman, ilk yarı) arasındaki ilişki. Ayrıca penaltı pazarının (2_802) maç maç ima ettiği ihtimal."""
    # takımların maç başı kendi kartı (İddaa sayımı) bu sezon
    kart_t = {}
    for lig, rs in ham.items():
        for r in rs:
            v = [sayi(r.get(c)) for c in ("HY", "AY", "HR", "AR")]
            if None in v:
                continue
            for t, k_ in ((r["HomeTeam"], v[0] + 2 * v[2]), (r["AwayTeam"], v[1] + 2 * v[3])):
                x = kart_t.setdefault((lig, t), [0, 0.0])
                x[0] += 1
                x[1] += k_

    def pinn_ort(mn, on):
        en = None
        for c in (8.5, 9.5, 10.5, 11.5) if not on.endswith("korner") else (3.5, 4.5, 5.5, 6.5):
            p = KESKIN_P.get((mn, f"{on} {c:g} Alt"))
            if p and 0.15 < p < 0.85:
                en = _poisson_ters(p, int(c))
                break
        return en
    ref = {}  # mn -> {ad: değer}
    for m, _ in havuz:
        mn = mac_no(m)
        if mn not in IDDAA_AYR:
            continue
        r_ = {}
        try:
            pk = kart_modeli(m, ham)
        except Exception:
            pk = None
        if pk:
            mu = _poisson_ters(pk, 4)
            a_ = kart_t.get((m["Div"], m["HomeTeam"]))
            b_ = kart_t.get((m["Div"], m["AwayTeam"]))
            if a_ and b_ and a_[0] >= 4 and b_[0] >= 4:
                ka, kb = a_[1] / a_[0], b_[1] / b_[0]
                r_.update({"kart toplam": mu, "kart ev": mu * ka / (ka + kb), "kart dep": mu * kb / (ka + kb),
                           "kart ilk yarı": 0.4 * mu})
            else:
                r_["kart toplam"] = mu
        for ad, on in (("korner toplam", "Korner"), ("korner ev", "Ev sahibi korner"), ("korner dep", "Deplasman korner")):
            v = pinn_ort(mn, on)
            if v:
                r_[ad] = v
        if r_:
            ref[mn] = r_
    # her kod|çizgi için ima edilen ortalama
    ima = {}
    for mn, ay_ in IDDAA_AYR.items():
        grup = {}
        for a_, o in ay_.items():
            kod, cizgi, sec = a_.split("|", 2)
            if sec == "MBS" or o <= 1.0:
                continue
            grup.setdefault((kod, cizgi), {})[sec] = o
        for (kod, cizgi), d in grup.items():
            if set(d) == {"Alt", "Üst"}:
                try:
                    c = float(cizgi)
                except ValueError:
                    continue
                p_alt = (1 / d["Alt"]) / (1 / d["Alt"] + 1 / d["Üst"])
                ima.setdefault(f"{kod}|{cizgi}", {})[mn] = _poisson_ters(p_alt, int(c))
            elif kod in ("2_824", "2_52", "2_53") and set(d) >= {"1", "0", "2"}:
                t_ = sum(1 / v for v in d.values())
                ima.setdefault(f"{kod}|ev-dep", {})[mn] = (1 / d["1"] - 1 / d["2"]) / t_
            elif kod == "2_802" and set(d) == {"Evet", "Hayır"}:
                ima.setdefault("2_802|evet", {})[mn] = (1 / d["Evet"]) / (1 / d["Evet"] + 1 / d["Hayır"])
            elif kod in ("2_915", "2_913", "2_67", "2_68"):
                for sec, o in d.items():
                    ima.setdefault(f"{kod}|{sec}", {})[mn] = 1 / o

    def iliski(x, y):
        if len(x) < 6:
            return None
        mx, my = statistics.mean(x), statistics.mean(y)
        sx = math.sqrt(sum((a - mx) ** 2 for a in x))
        sy = math.sqrt(sum((b - my) ** 2 for b in y))
        return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else None
    satir = []
    adlar = ("kart toplam", "kart ev", "kart dep", "kart ilk yarı", "korner toplam", "korner ev", "korner dep")
    for kc, d in sorted(ima.items(), key=lambda z: -len(z[1])):
        if len(d) < 6:
            continue
        v = list(d.values())
        parca = [f"{kc}: {len(d)} maç, ort {statistics.mean(v):.2f} yayılım {statistics.pstdev(v):.2f}"]
        for a_ in adlar:
            ortak = [mn for mn in d if a_ in ref.get(mn, {})]
            r = iliski([d[mn] for mn in ortak], [ref[mn][a_] for mn in ortak])
            if r is not None:
                oran_ = statistics.mean(d[mn] for mn in ortak) / statistics.mean(ref[mn][a_] for mn in ortak)
                parca.append(f"{a_} r{r:+.2f} x{oran_:.2f} ({len(ortak)})")
        satir.append(", ".join(parca))
    print("Ayrıntı pazarı kimlik tanısı (kod|çizgi: ima edilen ortalama; r = ilişki, x = ortalama oranı): " + " || ".join(satir[:40]))
    if ima.get("2_802|evet"):
        d = ima["2_802|evet"]
        print("Penaltı pazarı (2_802) maç maç ima edilen ihtimal (pay ayıklanmış): " + ", ".join(
            f"{m['HomeTeam']}-{m['AwayTeam']} ({m['Div']}) %{100 * d[mac_no(m)]:.0f}" for m, _ in havuz if mac_no(m) in d))


def tam_skor_tani(havuz, ps_):
    """Az oynanan pazarlar: İddaa maç sonu skoru (2_86), ilk yarı skoru (2_717), İY/MS skoru (2_718). İhtimal, oranlara
    uydurulmuş gol modelinden; 5 sezonluk kör nokta sınamasında modelin bu seçenekte gerçekte ne kadar yanıldığıyla
    (gerçek/model; iki dönemden temkinli olanı) düzeltilir. Düzeltilmiş ihtimal x İddaa oranı = 100 TL'den dönüş."""
    duz = {}
    for r in ps_.get("kor_nokta") or []:
        try:
            ad, n, p, kat, z, k1, k2 = r[:7]
        except (TypeError, ValueError):
            continue
        if n * p >= 25 and k1 and k2:
            duz[ad] = min(k1, k2) if kat >= 1 else max(k1, k2)  # iki dönemden kötü olanı
    kodlar = {"2_86": "Skor", "2_717": "İY skor", "2_718": "İY/MS skor"}
    sonuc, n_ = {a: [] for a in kodlar}, 0
    for m, _ in havuz:
        ay_ = IDDAA_AYR.get(mac_no(m))
        if not ay_ or not m.get("oran"):
            continue
        try:
            l_ = piyasa_beklentisi(m)
        except Exception:
            l_ = None
        if not l_:
            continue
        D = skor_dagilimi(l_[0], l_[1], 0.445, duz=False)  # kör nokta çarpanları (duz) düzeltmesiz modele göre ölçüldü
        top = sum(D.values()) or 1
        n_ += 1
        for a_, o in ay_.items():
            kod, _, sec = a_.split("|", 2)
            if kod not in kodlar or sec == "MBS" or o <= 1.01:
                continue
            say = [int(x) for x in re.findall(r"\d+", sec)]
            if kod == "2_718" and len(say) == 4:
                x, y, h, a = say
                kosul, ad = (lambda H, A, X, Y, x=x, y=y, h=h, a=a: (X, Y, H, A) == (x, y, h, a)), f"İY/MS skor {x}-{y} {h}-{a}"
            elif kod == "2_86" and len(say) == 2:
                h, a = say
                kosul, ad = (lambda H, A, X, Y, h=h, a=a: (H, A) == (h, a)), f"Skor {h}-{a}"
            elif kod == "2_717" and len(say) == 2:
                x, y = say
                kosul, ad = (lambda H, A, X, Y, x=x, y=y: (X, Y) == (x, y)), f"İY skor {x}-{y}"
            else:
                continue
            p = sum(q for sk, q in D.items() if kosul(*sk)) / top
            if p <= 0:
                continue
            kd = duz.get(ad, 1.0)
            sonuc[kod].append((p * kd * o, p * o, ad, m["HomeTeam"], m["AwayTeam"], o, p * kd))
    parca = []
    for kod, v in sonuc.items():
        if not v:
            parca.append(f"{kodlar[kod]}: bültende yok")
            continue
        v.sort(key=lambda z: -z[0])
        parca.append(f"{kodlar[kod]} {len(v)} seçenek, düzeltilmiş dönüş ort. {statistics.mean(z[0] for z in v):.3f} "
                     f"(düzeltmesiz {statistics.mean(z[1] for z in v):.3f}), 1.05+ olan {sum(z[0] >= 1.05 for z in v)}; en iyiler: "
                     + ", ".join(f"{z[3]}-{z[4]} {z[2]} {z[5]:.2f} (%{100 * z[6]:.1f}, {z[0]:.2f})" for z in v[:4]))
    print(f"Tam skor pazarları ({n_} maç; İddaa oranı x kör nokta düzeltmeli ihtimal): " + " | ".join(parca))
    TAM_SKOR_FIRSAT[:] = sorted((z + (kod,) for kod, v in sonuc.items() for z in v if z[0] >= 1.05), key=lambda z: -z[0])


TAM_SKOR_FIRSAT = []


def ayrinti_tani(havuz, ham):
    try:
        ayrinti_kimlik(havuz, ham)
    except Exception as h:
        print(f"Ayrıntı kimlik tanısı yapılamadı: {type(h).__name__}: {h}")
    return _ayrinti_tani(havuz, ham)


def _ayrinti_tani(havuz, ham):
    """Açık arama: ayrıntı pazarlarının kimliği (veriden) ve ilk değer bakışı.
    (1) "Takım N+" eşik aileleri: ima edilen ortalama, bizim takım beklentileriyle (şut, isabetli şut, faul, korner,
    sarı kart) maç maç karşılaştırılır. (2) Evet/Hayır pazarları: gol modelindeki aday olaylarla ve ligin kırmızı kart
    sıklığıyla karşılaştırılır; maçtan maça neredeyse aynı fiyat kaba fiyatlama izidir."""
    if not IDDAA_AYR:
        return
    adaylar_ist = {"şut": ("HS", "AS"), "isabetli şut": ("HST", "AST"), "faul": ("HF", "AF"), "korner": ("HC", "AC"),
                   "sarı kart": ("HY", "AY")}
    ort_ = {}

    def takim_ort(lig, t, c_kendi, c_rakip):
        a_ = (lig, t, c_kendi)
        if a_ not in ort_:
            f_, g_ = [], []
            for r in ham.get(lig, []):
                if t not in (r["HomeTeam"], r["AwayTeam"]):
                    continue
                ev = r["HomeTeam"] == t
                x, y = sayi(r.get(c_kendi if ev else c_rakip)), sayi(r.get(c_rakip if ev else c_kendi))
                if x is not None and y is not None:
                    f_.append(x); g_.append(y)
            ort_[a_] = (statistics.mean(f_), statistics.mean(g_)) if len(f_) >= 5 else None
        return ort_[a_]

    def poisson_ust(l, n):
        return 1 - sum(math.exp(-l) * l ** i / math.factorial(i) for i in range(int(n)))

    aile = {}   # (kod, taraf) -> [(ima ortalama, {aday: beklenti}, [(eşik, oran)], m)]
    evet = {}   # kod -> [(ima P(evet), m)]
    for m, _ in havuz:
        ay_ = IDDAA_AYR.get(mac_no(m))
        if not ay_:
            continue
        _, hn, an = IDDAA_OLAY.get(mac_no(m), (0, "", ""))
        gruplar = {}
        for a_, o in ay_.items():
            kod, cz, sec = a_.split("|", 2)
            x = re.fullmatch(r"(.+) (\d+)\+", sec)
            if x and o > 1.01:
                taraf = "ev" if x.group(1) == hn else "dep" if x.group(1) == an else "toplam" if x.group(1) == "Toplam" else None
                if taraf:
                    gruplar.setdefault((kod, taraf), []).append((int(x.group(2)), o))
            if sec in ("Evet", "Var"):
                o2 = ay_.get(f"{kod}|{cz}|{'Hayır' if sec == 'Evet' else 'Yok'}")
                if o2 and o2 > 1.01:
                    evet.setdefault(f"{kod}|{cz}", []).append(((1 / o) / (1 / o + 1 / o2), m))
        for (kod, taraf), esik in gruplar.items():
            if len(esik) < 2:
                continue
            q = {n: min(0.97, 0.92 / o) for n, o in esik}
            lam = min((l / 10 for l in range(5, 800)), key=lambda l: sum((poisson_ust(l, n) - qq) ** 2 for n, qq in q.items()))
            bek = {}
            for ad_, (c1, c2) in adaylar_ist.items():
                e_, d_ = takim_ort(m["Div"], m["HomeTeam"], c1, c2), takim_ort(m["Div"], m["AwayTeam"], c1, c2)
                if e_ and d_:
                    ev_b, dep_b = (e_[0] + d_[1]) / 2, (d_[0] + e_[1]) / 2
                    bek[ad_] = ev_b if taraf == "ev" else dep_b if taraf == "dep" else ev_b + dep_b
            aile.setdefault((kod, taraf), []).append((lam, bek, esik, m))
    satir_ = []
    for (kod, taraf), v_ in sorted(aile.items()):
        if len(v_) < 4:
            continue
        en_ = None
        for ad_ in adaylar_ist:
            xs = [(l, b[ad_]) for l, b, _, _ in v_ if ad_ in b]
            if len(xs) < 4:
                continue
            try:
                r_ = statistics.correlation([a for a, _ in xs], [b for _, b in xs])
            except Exception:
                continue
            oran_ = statistics.mean(a for a, _ in xs) / max(0.1, statistics.mean(b for _, b in xs))
            puan_ = r_ - abs(math.log(oran_))
            if en_ is None or puan_ > en_[0]:
                en_ = (puan_, ad_, r_, oran_)
        if en_:
            satir_.append(f"{kod} {taraf}: {len(v_)} maç, ima ort. {statistics.mean(l for l, *_ in v_):.1f} -> {en_[1]} "
                          f"(ilişki {en_[2]:.2f}, ima/bizim {en_[3]:.2f})")
    if satir_:
        print("Ayrıntı tanısı - eşik aileleri: " + " | ".join(satir_))
    # Evet/Hayır: gol modelinin aday olayları ve kırmızı kart
    aday_olay = {"iki yarıda da gol": lambda h, a, x, y: x + y > 0 and h + a - x - y > 0,
                 "ev iki yarıda gol atar": lambda h, a, x, y: x > 0 and h - x > 0,
                 "dep iki yarıda gol atar": lambda h, a, x, y: y > 0 and a - y > 0,
                 "ev gol yemeden kazanır": lambda h, a, x, y: h > a and a == 0,
                 "dep gol yemeden kazanır": lambda h, a, x, y: a > h and h == 0,
                 "ev bir yarıyı kazanır": lambda h, a, x, y: x > y or h - x > a - y,
                 "dep bir yarıyı kazanır": lambda h, a, x, y: y > x or a - y > h - x,
                 "iki yarıda da KG": lambda h, a, x, y: x and y and h - x and a - y,
                 "ev geriden gelip kazanır": lambda h, a, x, y: y > x and h > a,
                 "dep geriden gelip kazanır": lambda h, a, x, y: x > y and a > h}
    kir = {}
    for lig, v_ in ham.items():
        k_ = [sayi(r.get("HR")) + sayi(r.get("AR")) > 0 for r in v_ if sayi(r.get("HR")) is not None and sayi(r.get("AR")) is not None]
        if len(k_) >= 40:
            kir[lig] = sum(k_) / len(k_)
    satir_ = []
    for kod, v_ in sorted(evet.items(), key=lambda z: -len(z[1])):
        if len(v_) < 5:
            continue
        ps = [p for p, _ in v_]
        sonuc_ = []
        for ad_, f in aday_olay.items():
            xs = []
            for p, m in v_:
                l_ = piyasa_beklentisi(m) if m.get("oran") else None
                if l_:
                    D = skor_dagilimi(l_[0], l_[1], detay_yari_payi_varsayilan(m))
                    xs.append((p, sum(q for sk, q in D.items() if f(*sk)) / (sum(D.values()) or 1)))
            if len(xs) >= 5:
                try:
                    sonuc_.append((statistics.correlation([a for a, _ in xs], [b for _, b in xs]),
                                   statistics.mean(abs(a - b) for a, b in xs), ad_))
                except Exception:
                    pass
        kx = [(p, kir[m["Div"]]) for p, m in v_ if m["Div"] in kir]
        kir_ = ""
        if len(kx) >= 5:
            try:
                kir_ = (f"; kırmızı kart: ligin sıklığı ort. %{100 * statistics.mean(b for _, b in kx):.0f}, "
                        f"ilişki {statistics.correlation([a for a, _ in kx], [b for _, b in kx]):.2f}")
            except Exception:
                kir_ = f"; kırmızı kart: ligin sıklığı ort. %{100 * statistics.mean(b for _, b in kx):.0f}"
        en_ = max(sonuc_) if sonuc_ else None
        satir_.append(f"{kod}: {len(v_)} maç, ima P(evet) ort. %{100 * statistics.mean(ps):.0f} yayılım "
                      f"{100 * statistics.pstdev(ps):.1f}" + (f"; en yakın gol olayı '{en_[2]}' ilişki {en_[0]:.2f}, fark "
                                                             f"{100 * en_[1]:.1f} puan" if en_ else "") + kir_)
    if satir_:
        print("Ayrıntı tanısı - evet/hayır: " + " | ".join(satir_))
    for kod in ("2_17", "2_802"):
        sat_ = []
        for m, _ in havuz:
            ay_ = IDDAA_AYR.get(mac_no(m)) or {}
            o1, o2 = ay_.get(f"{kod}||Evet"), ay_.get(f"{kod}||Hayır")
            if o1:
                sat_.append(f"{m['HomeTeam']}-{m['AwayTeam']} ({LIGLER.get(m['Div'], m['Div'])}): Evet {o1}"
                            + (f"/Hayır {o2}" if o2 and o2 > 1.01 else "")
                            + (f", ligin kırmızı sıklığı %{100 * kir[m['Div']]:.0f}" if m["Div"] in kir else ""))
        if sat_:
            print(f"Ayrıntı tanısı - {kod} maç maç ({len(sat_)}): " + " | ".join(sat_))


def iddaa_pazar_sayimi(olaylar):
    """Açık arama: bütün bültende hangi pazar türleri var, hangisi maçtan maça neredeyse aynı fiyatlanıyor (kart
    gibi kaba fiyatlama izi: payı ayıklanmış ihtimalin maçlar arası yayılımı küçük). Büyük maçların ek pazarları için
    ayrıntı adresleri de yoklanır."""
    say, ornek, p0, pay_ = Counter(), {}, {}, {}
    for e in olaylar:
        for p_ in e.get("m") or []:
            kod = f"{p_.get('t')}_{p_.get('st')}|{_sov(p_.get('sov'))}"
            o_ = [(o.get("n"), o.get("odd") or 0) for o in p_.get("o") or []]
            if len(o_) < 2 or any(x <= 1.01 for _, x in o_):
                continue
            say[kod] += 1
            ornek.setdefault(kod, [n for n, _ in o_][:6])
            ters = [1 / x for _, x in o_]
            p0.setdefault(kod, []).append(ters[0] / sum(ters))
            pay_.setdefault(kod, []).append(sum(ters))
    print(f"Pazar sayımı: {len(olaylar)} maç; maç başına pazar ort. {sum(len(e.get('m') or []) for e in olaylar) / max(1, len(olaylar)):.1f}, "
          f"en çok {max((len(e.get('m') or []) for e in olaylar), default=0)}; olay alanları: {sorted((olaylar[0] if olaylar else {}).keys())}")
    print("Pazar sayımı (kod|çizgi: maç, seçenekler, pay, ilk seçeneğin ihtimal ort./yayılım): " + " | ".join(
        f"{kod}: {n}, {ornek[kod]}, %{100 * (statistics.median(pay_[kod]) - 1):.0f}, "
        f"%{100 * statistics.mean(p0[kod]):.0f}/{100 * (statistics.pstdev(p0[kod]) if len(p0[kod]) > 1 else 0):.1f}"
        for kod, n in say.most_common() if n >= 3))
    if olaylar:  # büyük maçların ayrıntısındaki (bültende görünmeyen) pazarlar: seçenek adları ve oranlarıyla
        bilinen = {f"{p_.get('t')}_{p_.get('st')}" for e in olaylar for p_ in e.get("m") or []}
        for en in sorted(olaylar, key=lambda e: -len(e.get("m") or []))[:3]:
            try:
                d_ = iddaa_ayrinti(en.get("i"))
                if not d_:
                    continue
                print(f"Ayrıntı pazarları {en.get('hn')}-{en.get('an')}: olay alanları {sorted(d_.keys())}; pazar alanları "
                      f"{sorted((d_.get('m') or [{}])[0].keys())}")
                print(f"Ayrıntı pazarları {en.get('hn')}-{en.get('an')}: " + " | ".join(
                    f"{p_.get('t')}_{p_.get('st')}|{_sov(p_.get('sov'))}"
                    + (f" [{p_.get('mn') or p_.get('n') or ''}]" if (p_.get('mn') or p_.get('n')) else "") + ": "
                    + ", ".join(f"{o.get('n')}={o.get('odd')}" for o in (p_.get("o") or [])[:8])
                    for p_ in d_.get("m") or [] if f"{p_.get('t')}_{p_.get('st')}" not in bilinen))
            except Exception as h:
                print(f"Ayrıntı pazarları alınamadı: {type(h).__name__} {str(h)[:80]}")


AYRINTI_KODLARI = {"2_658", "2_822", "2_823", "2_865", "2_824", "2_802", "2_17"}


def iddaa_ayrinti_esle(havuz):
    """Bültende olmayan, yalnız maç ayrıntısında bulunan pazarlardaki bahislere İddaa oranı (ve payı ayıklanmış ihtimal)."""
    say = Counter()
    for m, sec in havuz:
        mn = mac_no(m)
        ay_ = IDDAA_AYR.get(mn)
        if not ay_:
            continue
        for s in sec:
            if (mn, s[0]) in IDDAA:
                continue
            k_ = _iddaa_secenek(s[0])
            if not k_ or k_[0] not in AYRINTI_KODLARI:
                continue
            sov = _sov(k_[1]) if k_[1] else ""
            o = ay_.get(f"{k_[0]}|{sov}|{k_[2]}")
            if not o or o <= 1.01:
                continue
            IDDAA[(mn, s[0])] = (o, ay_.get(f"{k_[0]}|{sov}|MBS", 1) or 1)
            grup = [v for a, v in ay_.items() if a.startswith(f"{k_[0]}|{sov}|") and not a.endswith("|MBS") and v > 1.01]
            t_ = sum(1 / v for v in grup)
            if len(grup) >= 2 and 1.0 < t_ < 1.6:
                IDDAA_P[(mn, s[0])] = (1 / o) / t_
            say[k_[0]] += 1
    if say:
        print("İddaa ayrıntı pazarı eşlemesi: " + ", ".join(f"{IDDAA_PAZAR_ADLARI.get(a, a)} {n}" for a, n in say.most_common()))
    return say


def iddaa_olayi_bul(m, olaylar, say=True):
    """Bizim maçın İddaa bültenindeki karşılığı (ya da None): saat ±3 saat, takım adları benzer, maç sonucu oranları
    bizimkilerle uyuşuyor (uyuşmuyorsa yanlış maç eşleşmiştir)."""
    bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
    en, puan = None, 0.0
    for e in olaylar:
        if abs(e.get("d", 0) - bas.timestamp()) > 3 * 3600:
            continue
        a, b = _benzerlik(e.get("hn", ""), m["HomeTeam"]), _benzerlik(e.get("an", ""), m["AwayTeam"])
        p = (a + b) / 2
        if (p >= 0.78 or (max(a, b) >= 0.95 and min(a, b) >= 0.3)) and p > puan:
            en, puan = e, p
    if not en:
        return None
    bizim = [(m.get("oran") or {}).get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
    onun = next(([o.get("odd") for o in p_.get("o") or []] for p_ in en.get("m") or []
                 if f"{p_.get('t')}_{p_.get('st')}" == "1_1"), None)
    if all(bizim) and onun and len(onun) == 3 and all(x and x > 1.01 for x in onun):
        if max(abs(a_ - b_) for a_, b_ in zip(arindir(bizim), arindir(onun))) > 0.15:
            if say:
                DENETIM["oranları tutmayan İddaa eşleşmesi"] += 1
            return None
    return en


IDDAA_KK_BILGI = {}


def iddaa_kart_korner(gelecek, ham, simdi):
    """Kullanıcı isteği (21.12): "başka maçlarda daha isabetli bahisler". 11 ligimizin (TFF 1. Lig, Serie B, Hırvatistan,
    Polonya, İsviçre, Japonya, Mısır, Hollanda 2, Almanya 3, Portekiz 2, Belçika 2) veri kaynağında korner ve kart yok;
    bu liglerde korner/kart bahsi hiç kurulamıyordu. İddaa'nın kendi istatistik servisi bültendeki her maç için iki
    takımın son 6 maçını korner ve kartıyla verir. Bunlar maç kayıtlarımıza işlenir, birikir (120 gün) ve korner/kart
    modeli bu liglerde de çalışır. Sınama (4 sezon, 22 lig, 21-23 bin maç): son 6 maçın ligin ortalamasına yarı yarıya
    çekilmesi bütün sezon verisi kadar isabetli çıktı (kart: çizgiden 1+ uzak bahislerde %72.8'e %73.5; korner %58.8'e
    %59.2); modelimiz zaten az maçta lig ortalamasına çekiyor. Ligin ortalaması için en az 40 maç gerekir."""
    def veri_var(lig):
        return sum(1 for r in ham.get(lig, []) if sayi(r.get("HC")) is not None and sayi(r.get("HY")) is not None) >= 40
    hedef = [m for m in gelecek if m["Div"] in ham and m["Div"] not in AVRUPA and not veri_var(m["Div"])
             and -3600 < baslama_ms(m) / 1000 - simdi.timestamp() < 36 * 3600]
    if not hedef:
        return
    dosya = veri_klasoru() / "iddaa_kk.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    kayit.setdefault("mac", {})
    kayit.setdefault("ad", {})
    kayit.setdefault("olay", {})
    olaylar = iddaa_bulteni(None)
    istenen = []
    for m in hedef:
        en = iddaa_olayi_bul(m, olaylar, False)
        if en and en.get("i") and simdi.timestamp() - kayit["olay"].get(str(en["i"]), 0) > 12 * 3600:
            istenen.append((m, en["i"]))
    bilgi = Counter(sorulan=len(istenen))

    def al(i):
        istek = urllib.request.Request(f"https://statisticsv2.iddaa.com/statistics/soccer/card-corners/{i}",
                                       headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
        with urllib.request.urlopen(istek, timeout=15) as r_:
            return json.loads(r_.read()).get("data") or {}

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as hav:
        cevaplar = list(hav.map(lambda x: (x[0], x[1], _guvenli(al, x[1])), istenen[:80]))
    for m, i, d in cevaplar:
        if not isinstance(d, dict) or not d.get("h"):
            bilgi["gelmeyen"] += 1
            continue
        lig = m["Div"]
        adlar = kayit["ad"].setdefault(lig, {})
        for yan, bizim in (("h", m["HomeTeam"]), ("a", m["AwayTeam"])):
            if (d.get(yan) or {}).get("n"):
                adlar[d[yan]["n"]] = bizim
        kayitlar = [x for yan in ("h", "a") for x in (d.get(yan) or {}).get("m") or []
                    if "c" in (x.get("h") or {}) and "c" in (x.get("a") or {})]
        lig_adi = Counter(x.get("ln") for x in kayitlar).most_common(1)
        maclar_ = kayit["mac"].setdefault(lig, {})
        for x in kayitlar:
            if lig_adi and x.get("ln") != lig_adi[0][0]:
                continue  # kupa ve Avrupa maçları ligin ortalamasını bozmasın
            h_, a_ = x["h"], x["a"]
            maclar_[str(x.get("mid"))] = [x.get("t"), h_.get("n"), a_.get("n"), h_.get("c"), a_.get("c"),
                                          h_.get("yc"), a_.get("yc")]
        kayit["olay"][str(i)] = simdi.timestamp()
        bilgi["gelen"] += 1
    sinir = simdi.timestamp() - 120 * 86400
    for lig in list(kayit["mac"]):
        kayit["mac"][lig] = {k: v for k, v in kayit["mac"][lig].items() if (v[0] or 0) >= sinir}
    kayit["olay"] = {k: v for k, v in kayit["olay"].items() if v >= simdi.timestamp() - 3 * 86400}
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    islenen = iddaa_kk_isle(ham, kayit, {m["Div"] for m in hedef})
    IDDAA_KK_BILGI.update(bilgi=dict(bilgi), islenen=islenen)
    print(f"İddaa istatistik servisi (korner/kart verisi olmayan liglerimiz): {dict(bilgi)}; maç kayıtlarına işlenen "
          f"korner/kart: " + (", ".join(f"{LIGLER.get(l, l)} {n}" for l, n in islenen.items()) or "yok")
          + "; modelin kurulabildiği ligler (en az 40 maç): "
          + (", ".join(LIGLER.get(l, l) for l, n in islenen.items() if n >= 40) or "henüz yok, veri birikiyor"))


def _guvenli(f, *x):
    try:
        return f(*x)
    except Exception as h:
        return h


def iddaa_kk_isle(ham, kayit, ligler):
    """Biriken İddaa korner/kart kayıtlarını aynı günün maç kaydımıza işler (maç eklenmez; gol verisi bozulmasın).
    Takımlardan biri adıyla eşlenmişse yeterli: bir takım aynı gün iki maç oynamaz."""
    islenen = {}
    for lig in ligler:
        rows = ham.get(lig) or []
        adlar = (kayit.get("ad") or {}).get(lig) or {}
        dizin = {}
        for r in rows:
            dizin[(r["Date"], r["HomeTeam"], "h")] = r
            dizin[(r["Date"], r["AwayTeam"], "a")] = r
        n = 0
        for t_, hn, an, hc, ac, hy, ay in ((kayit.get("mac") or {}).get(lig) or {}).values():
            if None in (t_, hc, ac, hy, ay):
                continue
            r = None
            for kay in (0, -86400, 86400):
                gun = datetime.fromtimestamp(t_ + kay, TR).strftime("%d/%m/%Y")
                r = dizin.get((gun, adlar.get(hn, hn), "h")) or dizin.get((gun, adlar.get(an, an), "a"))
                if r:
                    break
            if not r or (sayi(r.get("HC")) is not None and not r.get("_kk")):
                continue
            r.update(HC=str(hc), AC=str(ac), HY=str(hy), AY=str(ay), _kk=1)
            n += 1
        islenen[lig] = n
    return islenen


def iddaa_esle(havuz, klasor):
    """Maçlarımızı İddaa bültenindeki maçlarla eşler ve her bahsin İddaa oranını bulur."""
    IDDAA.clear()
    IDDAA_MAC.clear()
    IDDAA_HAM.clear()
    IDDAA_OLAY.clear()
    IDDAA_AYR.clear()
    IDDAA_P.clear()
    IDDAA_PAY.clear()
    try:
        olaylar = iddaa_bulteni(klasor)
        if not klasor:
            try:
                iddaa_pazar_sayimi(olaylar)
            except Exception as h_:
                print(f"Pazar sayımı yapılamadı: {type(h_).__name__}: {h_}")
    except Exception as h:
        if not klasor or (Path(klasor) / "iddaa_events.json").exists():
            UYARILAR.append("İddaa oranları alınamadı; iddaa.com yalnızca Türkiye'den erişime açık olabilir. "
                            "Bilgisayardaki uygulamada İddaa oranları görünür.")
        return
    for m, sec in havuz:
        en = iddaa_olayi_bul(m, olaylar)
        if not en:
            continue
        IDDAA_MAC[mac_no(m)] = f"{en.get('hn')} - {en.get('an')}"
        IDDAA_OLAY[mac_no(m)] = (en.get("i"), en.get("hn", ""), en.get("an", ""))
        IDDAA_HAM[mac_no(m)] = {f"{p_.get('t')}_{p_.get('st')}|{_sov(p_.get('sov'))}|{o.get('n')}": o.get("odd")
                                for p_ in en.get("m") or [] for o in p_.get("o") or [] if (o.get("odd") or 0) > 1.01}
        IDDAA_HAM[mac_no(m)].update({f"{p_.get('t')}_{p_.get('st')}|{_sov(p_.get('sov'))}|MBS": p_.get("mbc") or en.get("mbc") or 1
                                     for p_ in en.get("m") or []})
        pazar, iddaa_p = {}, {}
        for p_ in en.get("m") or []:
            kod_, sov_ = f"{p_.get('t')}_{p_.get('st')}", _sov(p_.get("sov"))
            oranlar = [(o.get("n"), o.get("odd") or 0) for o in p_.get("o") or []]
            for n_, o_ in oranlar:
                if o_ > 1.01:
                    pazar[(kod_, sov_, n_)] = (o_, p_.get("mbc") or en.get("mbc") or 1)
            # İddaa'nın bu pazardaki payı ayıklanmış ihtimalleri (pazarın tüm seçenekleri açıksa)
            if len(oranlar) >= 2 and all(o_ > 1.01 for _, o_ in oranlar):
                toplam = sum(1 / o_ for _, o_ in oranlar) / (2 if kod_ in ("2_92", "2_77") else 1)
                if 1.0 < toplam < 1.6:
                    IDDAA_PAY.setdefault(kod_, []).append(toplam)
                for n_, o_ in oranlar:
                    iddaa_p[(kod_, sov_, n_)] = (1 / o_) / toplam
        for s in sec:
            k = _iddaa_secenek(s[0])
            anahtar_ = (k[0], _sov(k[1]) if k[1] else "", k[2]) if k else None
            if anahtar_ in pazar:
                IDDAA[(mac_no(m), s[0])] = pazar[anahtar_]
            if anahtar_ in iddaa_p:
                IDDAA_P[(mac_no(m), s[0])] = iddaa_p[anahtar_]
    IDDAA_KAPSAM[:] = [len(IDDAA_MAC), len(havuz), len(olaylar)]
    eslesmeyen = [m for m, _ in havuz if mac_no(m) not in IDDAA_MAC]
    if eslesmeyen:  # tanı: eşleşmeyen maçlar ve İddaa'daki en yakın aday
        ornek = []
        for m in eslesmeyen[:8]:
            bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
            yakin_ = sorted(((_benzerlik(e.get("hn", ""), m["HomeTeam"]) + _benzerlik(e.get("an", ""), m["AwayTeam"])) / 2,
                             e.get("hn"), e.get("an"), round((e.get("d", 0) - bas.timestamp()) / 3600, 1)) for e in olaylar)[-1:]
            ornek.append(f"{m['Div']} {m['Date']} {m['Time']} {m['HomeTeam']} - {m['AwayTeam']} (en yakın: "
                         + (f"{yakin_[0][1]} - {yakin_[0][2]}, benzerlik {yakin_[0][0]:.2f}, saat farkı {yakin_[0][3]}" if yakin_ else "yok") + ")")
        print("İddaa'da eşleşmeyen maçlar: " + " | ".join(ornek))
    print(f"İddaa: havuzdaki {len(havuz)} maçtan {len(IDDAA_MAC)} tanesi, {len(IDDAA)} bahis eşleşti")
    try:  # tanı: bizim adlarla eşlenmeyen İddaa pazarları (yeni pazar eşlemesi için örnek: maç, çizgi, seçenek ve oran)
        bilinmeyen = {}
        for e in olaylar:
            for p_ in e.get("m") or []:
                kod_ = f"{p_.get('t')}_{p_.get('st')}"
                if kod_ not in IDDAA_PAZAR_AD:
                    b_ = bilinmeyen.setdefault(kod_, [0, set(), None])
                    b_[0] += 1
                    b_[1].add(_sov(p_.get("sov")))
                    if b_[2] is None:
                        b_[2] = (f"{e.get('hn')}-{e.get('an')}", _sov(p_.get("sov")),
                                 [(o.get("n"), o.get("odd")) for o in p_.get("o") or []][:6])
        # yeni bakış: İddaa bir pazarı her maçta aynı fiyatlıyorsa (maça özgü bilgi kullanmıyorsa) orada fırsat olabilir
        dagilim_ = {}
        for e in olaylar:
            for p_ in e.get("m") or []:
                kod_ = f"{p_.get('t')}_{p_.get('st')}"
                if kod_ in ("2_69", "2_72", "2_49", "2_48", "2_89", "1_1", "2_91"):
                    for o in p_.get("o") or []:
                        if o.get("odd") and o.get("odd") > 1.01:
                            dagilim_.setdefault((kod_, _sov(p_.get("sov")), o.get("n")), []).append(o.get("odd"))
        if dagilim_:
            print("İddaa pazar oran dağılımı (en düşük / ortanca / en yüksek, maç sayısı): " + " | ".join(
                f"{a_[0]} {a_[1]} {a_[2]}: {min(v_):.2f}/{statistics.median(v_):.2f}/{max(v_):.2f} ({len(v_)})"
                for a_, v_ in sorted(dagilim_.items()) if len(v_) >= 15)[:3000])
        if bilinmeyen:
            print("İddaa'da eşlemediğimiz pazarlar: " + " | ".join(
                f"{k_} x{v[0]} çizgi {sorted(v[1])[:6]} örnek {v[2]}" for k_, v in sorted(bilinmeyen.items(), key=lambda z: -z[1][0])[:25]))
    except Exception as h:
        print(f"İddaa pazar tanısı yapılamadı: {h}")
    if IDDAA_PAY:
        print("İddaa payı (pazar, medyan): " + ", ".join(
            f"{IDDAA_PAZAR_AD.get(k, k)} %{100 * (statistics.median(v) - 1):.1f}"
            for k, v in sorted(IDDAA_PAY.items(), key=lambda z: statistics.median(z[1])) if len(v) >= 5))


# ---------- Keskin oranlar (isteğe bağlı): maça yakın Pinnacle oranları ----------
# Profesyonel bahisçilerin yolu: kendi ihtimalini keskin (en isabetli) bahis şirketinin MAÇA YAKIN oranıyla doğrula,
# sonra yavaş güncellenen bir şirkette (İddaa) bu ihtimalin üstünde oran ara. Ücretsiz anahtar: the-odds-api.com
KESKIN_P = {}      # (maç no, bahis adı) -> Pinnacle'ın (yoksa bahis borsasının) payı ayıklanmış maça yakın ihtimali
KESKIN_KAYNAK = {}  # (maç no, bahis adı) -> "Pinnacle" / "Betfair borsası" / "Matchbook borsası"
# Pinnacle 23 Temmuz 2025'te kendi API'sini kapattı; the-odds-api onu sitesinden (gecikmeli) alıyor ve bazı maçlarda
# hiç vermiyor. Aynı istekte (aynı krediyle) bahis borsaları da istenir: borsada oranı alıcı ve satıcılar belirler,
# kesinti çok düşüktür; Pinnacle yoksa borsa oranı kullanılır.
KESKIN_KITAP = (("pinnacle", "Pinnacle", 1.08), ("betfair_ex_eu", "Betfair borsası", 1.05),
                ("matchbook", "Matchbook borsası", 1.05))


TAZE = {}  # (maç no, bahis adı) -> (sabahki ihtimal, maça yakın ihtimal)
# maç sonucundan bağımsız gol pazarları: sabah/akşam gol oranı farkı bu sezon sonuca bir şey katmadı (sınama), bunlara
# yalnız kendi keskin oranı varsa dokunulur
_YONSUZ = re.compile(r"^(İlk yarı |İkinci yarı )?(\d+\.5 (Alt|Üst)|Karşılıklı gol (Var|Yok)|Toplam gol.*)$|^İki yarıda|^Toplam gol")


def taze_oranlar(havuz, detay):
    """Maça 3 saatten az kalan maçlarda keskin oran (Pinnacle, yoksa bahis borsası) bahislerin ihtimaline işlenir.
    Oranımız sabah bir kez alınan İngiliz bahis şirketleri ortalaması; bu sezonun 609 maçında maça 12 saatten az
    kalan oranlar 24+ saat önceki oranlardan maç sonucunda %0.7-1.3 daha isabetli çıktı (sakatlık, ilk 11 haberleri).
    Keskin oranı olan bahis doğrudan o ihtimali alır; çifte şans, handikap, sonuç+gol gibi bahislere skor modelinden
    gelen fark eklenir (sabahki piyasa ihtimali + taze maç sonucunun getirdiği değişim)."""
    TAZE.clear()
    if not KESKIN_P:
        return havuz
    keskin_mac = {no for no, _ in KESKIN_P}
    yeni = []
    for m, sec in havuz:
        mn = mac_no(m)
        if mn not in keskin_mac:
            yeni.append((m, sec))
            continue
        eski_l, taze_l = piyasa_beklentisi(m, taze=False), piyasa_beklentisi(m)
        pay = yari_payi(detay, m)
        De = skor_dagilimi(*eski_l, pay) if eski_l and taze_l and taze_l != eski_l else None
        Dt = skor_dagilimi(*taze_l, pay) if De else None
        v = []
        for s in sec:
            p0, p1 = s[2], None
            kp = KESKIN_P.get((mn, s[0]))
            if kp is not None:
                p1 = kp
            elif De and s[5] in (0, 1, 2) and not _YONSUZ.match(s[0]):
                kosul = bahis_kosulu(s[0])
                if kosul:
                    fark = sum(q for sk, q in Dt.items() if kosul(*sk)) - sum(q for sk, q in De.items() if kosul(*sk))
                    p1 = min(max(p0 + fark, 0.02), 0.98)
            if p1 is None or abs(p1 - p0) < 0.003:
                v.append(s)
                continue
            TAZE[(mn, s[0])] = (p0, p1)
            s = list(s)
            s[2] = p1
            kay_ = KESKIN_KAYNAK.get((mn, s[0])) if kp is not None else "maç sonucu ve gol oranları"
            s[4] = s[4] + (f" Güncel keskin orana ({kay_ or 'Pinnacle'}) göre güncellendi: sabahki oranlarla "
                           f"%{100 * p0:.0f}, şimdi %{100 * p1:.0f}." if abs(p1 - p0) >= 0.005 else "")
            s[6] = min(max(s[6] + (p1 - p0), 0.01), 0.99)
            if s[7]:
                s[1] = round(0.92 / p1, 2)
            if len(s) > 9:
                s[9] = p1
            v.append(tuple(s))
        yeni.append((m, v))
        detay.secenekler[(m["Div"], m["HomeTeam"], m["AwayTeam"])] = v
        _DAGILIM.pop((mn, m.get("Date")), None)
    if TAZE:
        kay = [abs(b - a) for a, b in TAZE.values()]
        aile_ = {}
        for (no_, ad_), (a_, b_) in TAZE.items():
            aile_.setdefault(bahis_ailesi(ad_), []).append(abs(b_ - a_))
        print(f"Taze oran: {len({x[0] for x in TAZE})} maçta {len(TAZE)} bahsin ihtimali güncel keskin orana göre "
              f"güncellendi (ortalama kayma {100 * sum(kay) / len(kay):.1f}, en büyük {100 * max(kay):.1f} puan); türe göre "
              + ", ".join(f"{a_} {100 * sum(v) / len(v):.1f} ({len(v)})" for a_, v in sorted(aile_.items(), key=lambda z: -sum(z[1]) / len(z[1]))))
    return yeni


KESKIN_KARNE = {}  # "genel" / "aile:..." -> [bahis, sabah log-kayıp, keskin log-kayıp, sabah Brier, keskin Brier]


def keskin_kaydet(havuz, ham, simdi, klasor):
    """Keskin oranı alınan her bahsin sabahki (İngiliz bahis şirketleri ortalaması) ve maça yakın keskin ihtimali
    sonuçla birlikte saklanır: taze oran katmanının gerçekten daha isabetli olup olmadığı burada ölçülür; yeterli veri
    birikince sabah oranlarının keskin orana göre sistematik sapması (ör. beraberlik) da buradan öğrenilebilir."""
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "keskin_kayit.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for m, sec in havuz:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if simdi >= bas:
            continue
        for s in sec:
            kp = KESKIN_P.get((mac_no(m), s[0]))
            if kp is None:
                continue
            a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}|{s[0]}"
            eski_ = kayit.get(a_)
            p0 = eski_[0] if eski_ else TAZE.get((mac_no(m), s[0]), (s[2],))[0]
            kayit[a_] = [round(p0, 4), round(kp, 4), round((bas - simdi).total_seconds() / 3600, 1), None]
    sinir = simdi.date() - timedelta(days=150)
    kayit = {a: v for a, v in kayit.items() if (tarih(a.split("|")[0]) or simdi.date()) >= sinir}
    gunluk = {}
    for a, v in kayit.items():
        if v[3] is not None:
            continue
        gun, lig, ev_, dep_, bahis = a.split("|", 4)
        if lig not in gunluk:
            gunluk[lig] = {(r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date"))): r for r in ham.get(lig, [])
                           if sayi(r.get("FTHG")) is not None}
        r = gunluk[lig].get((ev_, dep_, tarih(gun)))
        if r:
            sonuc = bahis_sonucu(bahis, r)
            v[3] = None if sonuc is None else int(bool(sonuc))
    KESKIN_KARNE.clear()
    for a, (p0, kp, _, t) in kayit.items():
        if t is None:
            continue
        bahis = a.split("|", 4)[4]
        p0, kp = min(max(p0, 0.01), 0.99), min(max(kp, 0.01), 0.99)
        for an in ("genel", "aile:" + bahis_ailesi(bahis)):
            z = KESKIN_KARNE.setdefault(an, [0, 0.0, 0.0, 0.0, 0.0])
            z[0] += 1
            z[1] += -math.log(p0 if t else 1 - p0)
            z[2] += -math.log(kp if t else 1 - kp)
            z[3] += (p0 - t) ** 2
            z[4] += (kp - t) ** 2
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass
    g = KESKIN_KARNE.get("genel")
    print(f"Keskin oran kaydı: {len(kayit)} bahis, sonuçlanan {g[0] if g else 0}"
          + (f"; log-kayıp sabah {g[1] / g[0]:.4f}, keskin {g[2] / g[0]:.4f}" if g else ""))


def keskin_karnesi_html():
    g = KESKIN_KARNE.get("genel")
    if not g or g[0] < 60:
        return ""
    iyi = g[2] < g[1]
    satir = "".join(f"<li>{html.escape(a[5:])}: {z[0]} bahis, keskin oran {'daha isabetli' if z[2] < z[1] else 'daha isabetsiz'} "
                    f"(hata payı farkı %{100 * abs(z[1] - z[2]) / z[1]:.1f})</li>"
                    for a, z in sorted(KESKIN_KARNE.items()) if a.startswith("aile:") and z[0] >= 30)
    return (f"<div class='karne'><p><b>Maça yakın keskin oran karnesi</b> ({g[0]} sonuçlanan bahis)</p><ul>"
            f"<li>Maça yakın keskin oran (Pinnacle / borsa) sabahki oranlarımızdan "
            f"<b>{'daha isabetli' if iyi else 'daha isabetsiz'}</b>: hata payı %{100 * abs(g[1] - g[2]) / g[1]:.1f} "
            f"{'az' if iyi else 'fazla'}.</li>{satir}</ul><p>Keskin oran geldiğinde bahislerin ihtimali ona göre "
            "güncelleniyor; bu karne o güncellemenin gerçekte işe yarayıp yaramadığını gösterir.</p></div>")


# ---------- Pinnacle tahtası (PinnWire): her çalışmada bütün maçlar için Pinnacle oranı ----------
# Pinnacle'ın kendi API'si 2025'te kapandı; PinnWire tek istekte maç öncesi bütün futbol maçlarının Pinnacle oranlarını
# (maç sonucu, alt/üst çizgileri, takım golleri, ilk yarı) verir. Ücretsiz kişisel anahtar günde 100 istek: her çalışmada
# 1 istek yeter. Anahtar yoksa herkese açık deneme anahtarıyla günde en fazla bir kez denenir.
PINN_SITE = "https://pinnwire.com/kit/v1/prematch/fixtures?sport_id=1&include_alt_units=1"
PINN_MAC = set()   # Pinnacle tahtasıyla eşleşen maçlar
PINN_KART = {}     # (maç no, çizgi) -> Pinnacle kart (bookings) üst ihtimali
PINN_DURUM = {}


def pinn_anahtari():
    k_ = os.environ.get("PINN_ANAHTAR", "").strip()
    if not k_:
        d_ = veri_klasoru() / "pinn.txt"
        k_ = d_.read_text(encoding="utf-8").strip() if d_.exists() else ""
    return k_


def _pinn_zaman(x):
    try:
        if isinstance(x, (int, float)) or (isinstance(x, str) and x.strip().isdigit()):
            v = float(x)
            return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, timezone.utc)
        t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _pinn_fiyat(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v > 1.0 else None


def _pinn_isle(m, e):
    """Bir Pinnacle maçının oranlarını bizim bahis adlarımızla KESKIN_P'ye yazar; yazılan bahis sayısı."""
    mn, say = mac_no(m), 0

    def koy(ad, p):
        nonlocal say
        if 0 < p < 1:
            KESKIN_P[(mn, ad)] = p
            KESKIN_KAYNAK[(mn, ad)] = "Pinnacle"
            say += 1

    def iki(ust, alt):
        o = [_pinn_fiyat(ust), _pinn_fiyat(alt)]
        if all(o) and 1.0 <= sum(1 / x for x in o) <= 1.12:
            return arindir(o)
        return None
    donem = e.get("periods") or {}
    for per, on, sonuc_on in (("num_0", "", "Maç sonucu "), ("num_1", "İlk yarı ", "İlk yarı sonucu "),
                              ("num_2", "İkinci yarı ", "İkinci yarı sonucu ")):
        pz = donem.get(per) or {}
        if not isinstance(pz, dict):
            continue
        ml = pz.get("money_line") or {}
        o = [_pinn_fiyat(ml.get(x)) for x in ("home", "draw", "away")] if isinstance(ml, dict) else [None]
        if all(o) and 1.0 <= sum(1 / x for x in o) <= 1.12:
            q = arindir(o)
            for ad, p in zip("1X2", q):
                koy(sonuc_on + ad, p)
            for ad, p in (("1X", q[0] + q[1]), ("X2", q[1] + q[2]), ("12", q[0] + q[2])):
                koy(on + "Çifte şans " + ad, p)
        for anahtar_, v in (pz.get("totals") or {}).items() if isinstance(pz.get("totals"), dict) else ():
            try:
                c = float(v.get("points", anahtar_)) if isinstance(v, dict) else None
            except (TypeError, ValueError):
                c = None
            if c is None or c % 1 != 0.5:
                continue
            q = iki(v.get("over"), v.get("under"))
            if q:
                koy(f"{on}{c:g} Üst", q[0])
                koy(f"{on}{c:g} Alt", q[1])
        if per == "num_0":
            adaylar_ = []
            tt = pz.get("team_total")
            if isinstance(tt, dict):
                adaylar_ += [(t_, tt.get(t_)) for t_ in ("home", "away")]
            tts = pz.get("team_totals")
            if isinstance(tts, dict):
                for t_ in ("home", "away"):
                    v_ = tts.get(t_)
                    if isinstance(v_, dict):
                        adaylar_ += [(t_, x) for x in v_.values()]
                    elif isinstance(v_, list):
                        adaylar_ += [(t_, x) for x in v_]
            for t_, v in adaylar_:
                if not isinstance(v, dict):
                    continue
                try:
                    c = float(v.get("points"))
                except (TypeError, ValueError):
                    continue
                q = iki(v.get("over"), v.get("under")) if c % 1 == 0.5 else None
                if q:
                    takim = "Ev sahibi" if t_ == "home" else "Deplasman"
                    koy(f"{takim} {c:g} Üst", q[0])
                    koy(f"{takim} {c:g} Alt", q[1])
    return say


def _pinn_korner(m, e):
    """Pinnacle'ın korner olayı (ana maça parent_id ile bağlı): toplam ve takım korner çizgileri."""
    mn, say = mac_no(m), 0
    n0 = (e.get("periods") or {}).get("num_0") or {}

    def iki(ust, alt):
        o = [_pinn_fiyat(ust), _pinn_fiyat(alt)]
        return arindir(o) if all(o) and 1.0 <= sum(1 / x for x in o) <= 1.12 else None
    for anahtar_, v in (n0.get("totals") or {}).items() if isinstance(n0.get("totals"), dict) else ():
        try:
            c = float(v.get("points", anahtar_))
        except (TypeError, ValueError, AttributeError):
            continue
        q = iki(v.get("over"), v.get("under")) if c % 1 == 0.5 else None
        if q:
            for ad, p in ((f"Korner {c:g} Üst", q[0]), (f"Korner {c:g} Alt", q[1])):
                KESKIN_P[(mn, ad)] = p
                KESKIN_KAYNAK[(mn, ad)] = "Pinnacle"
                say += 1
    tts = n0.get("team_totals") if isinstance(n0.get("team_totals"), dict) else {}
    for t_, takim in (("home", "Ev sahibi korner"), ("away", "Deplasman korner")):
        v_ = tts.get(t_) or {}
        for v in (v_.values() if isinstance(v_, dict) else v_ if isinstance(v_, list) else []):
            try:
                c = float(v.get("points"))
            except (TypeError, ValueError, AttributeError):
                continue
            q = iki(v.get("over"), v.get("under")) if c % 1 == 0.5 else None
            if q:
                for ad, p in ((f"{takim} {c:g} Üst", q[0]), (f"{takim} {c:g} Alt", q[1])):
                    KESKIN_P[(mn, ad)] = p
                    KESKIN_KAYNAK[(mn, ad)] = "Pinnacle"
                    say += 1
    return say


PINN_ILK = {}  # "maç no|tarih" -> {"1", "X", "2", "Ü2.5": Pinnacle'da ilk görülen ihtimal, "an": zaman}
_HAREKET_ADLARI = (("Maç sonucu 1", "1"), ("Maç sonucu X", "X"), ("Maç sonucu 2", "2"), ("2.5 Üst", "Ü2.5"))


def pinn_ilk_guncelle(havuz, simdi, klasor=None):
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "pinn_ilk.json"
    try:
        v = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        v = {}
    for m, _ in havuz:
        a_ = f"{mac_no(m)}|{m['Date']}"
        if a_ in v:
            continue
        d_ = {k_: KESKIN_P.get((mac_no(m), ad)) for ad, k_ in _HAREKET_ADLARI}
        if all(d_.get(x) is not None for x in "1X2"):
            d_["an"] = simdi.timestamp()
            v[a_] = d_
    sinir = simdi.timestamp() - 4 * 86400
    v = {a_: d_ for a_, d_ in v.items() if d_.get("an", 0) >= sinir}
    PINN_ILK.clear()
    PINN_ILK.update(v)
    try:
        dosya.write_text(json.dumps(v), encoding="utf-8")
    except Exception:
        pass


def pinnacle_tahtasi(havuz, simdi, klasor=None):
    PINN_MAC.clear()
    PINN_DURUM.clear()
    PINN_KART.clear()
    anahtar = pinn_anahtari()
    veri, nereden = None, ""
    if klasor:
        p_ = Path(klasor) / "pinn_tahta.json"
        if p_.exists():
            veri, nereden = json.loads(p_.read_text(encoding="utf-8")), "test dosyası"
    else:
        onb = veri_klasoru() / "pinn_onbellek.json"
        tahta = veri_klasoru() / "pinn_tahta.json"
        try:
            o = json.loads(onb.read_text(encoding="utf-8"))
        except Exception:
            o = {}
        if o.get("gun") != simdi.date().isoformat():
            o = {"gun": simdi.date().isoformat(), "istek": 0, "demo": 0, "an": o.get("an", 0)}
        yas = simdi.timestamp() - o.get("an", 0) if o.get("url") == PINN_SITE else 1e9
        demo = not anahtar and o.get("demo", 0) < 1
        if (anahtar or demo) and yas > 25 * 60 and o["istek"] < 90:
            try:
                istek = urllib.request.Request(PINN_SITE, headers={
                    "x-api-key": anahtar or "demo", "User-Agent": "kupon-uygulamasi/1.0", "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(istek, timeout=90) as r:
                    ham_ = r.read()
                    if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                        ham_ = gzip.decompress(ham_)
                veri = json.loads(ham_)
                o["istek"] += 1
                o["an"] = simdi.timestamp()
                o["url"] = PINN_SITE
                nereden = "istek" + ("" if anahtar else " (herkese açık deneme anahtarı)")
                try:
                    tahta.write_text(json.dumps(veri), encoding="utf-8")
                except Exception:
                    pass
            except urllib.error.HTTPError as h:
                nereden = f"HTTP {h.code}"
            except Exception as h:
                nereden = type(h).__name__
            if not anahtar:
                o["demo"] = o.get("demo", 0) + 1
        if veri is None and tahta.exists() and simdi.timestamp() - o.get("an", 0) < 3 * 3600 and o.get("url") == PINN_SITE:
            try:
                veri = json.loads(tahta.read_text(encoding="utf-8"))
                nereden = (nereden + ", " if nereden else "") + "önbellek"
            except Exception:
                pass
        try:
            onb.write_text(json.dumps(o), encoding="utf-8")
        except Exception:
            pass
    PINN_DURUM.update(anahtar=bool(anahtar), nereden=nereden)
    if not veri:
        print(f"Pinnacle tahtası: alınmadı ({nereden or ('anahtar yok' if not anahtar else 'yeni istek zamanı gelmedi')})")
        return
    olaylar = veri.get("events") if isinstance(veri, dict) else veri
    olaylar = [e for e in (olaylar or []) if isinstance(e, dict) and e.get("event_type", "prematch") == "prematch"]
    kornerler, kartlar = {}, {}
    for e in olaylar:
        if str(e.get("units")) == "Corners" and e.get("parent_id") is not None:
            kornerler[e.get("parent_id")] = e
        if str(e.get("units")) == "Bookings" and e.get("parent_id") is not None:
            kartlar[e.get("parent_id")] = e
    olaylar_tum = olaylar
    olaylar = [e for e in olaylar if str(e.get("units")) in ("None", "", "Regular")]
    zamanli = [(t, e) for e in olaylar if (t := _pinn_zaman(e.get("starts", e.get("start_ts"))))]
    korner_say = 0
    eslesen, bahis, red = 0, 0, 0
    for m, _ in havuz:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if bas <= simdi:
            continue
        en, puan = None, 0.0
        for t, e in zamanli:
            if abs((t - bas).total_seconds()) > 3 * 3600:
                continue
            ev_, dep_ = str(e.get("home", "")), str(e.get("away", ""))
            if any(w in (ev_ + dep_).lower() for w in ("corner", "booking", "(cards)")):
                continue
            p = (_benzerlik(ev_, m["HomeTeam"]) + _benzerlik(dep_, m["AwayTeam"])) / 2
            if p >= 0.75 and p > puan:
                en, puan = e, p
        if not en:
            continue
        # doğrulama: maç sonucu ihtimalleri bizim oranlarla çok farklıysa yanlış maç eşleşmiştir
        bizim = [m["oran"].get(("home_draw_away", "full_time", None, x)) for x in ("home", "draw", "away")]
        ml = ((en.get("periods") or {}).get("num_0") or {}).get("money_line") or {}
        onun = [_pinn_fiyat(ml.get(x)) for x in ("home", "draw", "away")] if isinstance(ml, dict) else []
        if all(bizim) and len(onun) == 3 and all(onun):
            if max(abs(a_ - b_) for a_, b_ in zip(arindir(bizim), arindir(onun))) > 0.15:
                red += 1
                continue
        n_ = _pinn_isle(m, en)
        if en.get("event_id") in kartlar:  # Pinnacle kart (bookings) çizgileri: İddaa kart pazarıyla kıyas için
            n0_ = (kartlar[en["event_id"]].get("periods") or {}).get("num_0") or {}
            for a_, v_ in (n0_.get("totals") or {}).items() if isinstance(n0_.get("totals"), dict) else ():
                try:
                    c_ = float(v_.get("points", a_))
                    o_ = [_pinn_fiyat(v_.get("over")), _pinn_fiyat(v_.get("under"))]
                except (TypeError, ValueError, AttributeError):
                    continue
                if c_ % 1 == 0.5 and all(o_):
                    PINN_KART[(mac_no(m), c_)] = arindir(o_)[0]
        if en.get("event_id") in kornerler:
            k_ = _pinn_korner(m, kornerler[en["event_id"]])
            n_ += k_
            korner_say += bool(k_)
        if n_:
            PINN_MAC.add(mac_no(m))
            eslesen += 1
            bahis += n_
    PINN_DURUM.update(mac=eslesen, bahis=bahis)
    pinn_ilk_guncelle(havuz, simdi, klasor)
    ligler = len({e.get("league_id") or e.get("league_name") for e in olaylar})
    print(f"Pinnacle tahtası ({nereden}): {len(olaylar)} maç öncesi maç, {ligler} lig; bizim maçlardan {eslesen} tanesi "
          f"eşleşti ({red} tanesi oranları tutmadığı için reddedildi), {bahis} bahis ihtimali alındı; {korner_say} maçta korner çizgileri de"
          + ("" if anahtar else ". Kişisel ücretsiz anahtar yok: PINN_ANAHTAR eklenirse her çalışmada güncellenir"))
    birim = Counter(str(e.get("units")) for e in olaylar_tum)
    if len(birim) > 1:
        print("Pinnacle birim türleri: " + ", ".join(f"{a_} {n_}" for a_, n_ in birim.most_common()))
    if olaylar and not eslesen:
        print("Pinnacle tahtası örnek: " + json.dumps({a_: olaylar[0].get(a_) for a_ in ("league_name", "home", "away", "starts")},
                                                       ensure_ascii=False)[:300])


def keskin_adi(m, ad):
    return KESKIN_KAYNAK.get((mac_no(m), ad), "Pinnacle")
KESKIN_LIG = {"E0": "soccer_epl", "SP1": "soccer_spain_la_liga", "I1": "soccer_italy_serie_a",
              "D1": "soccer_germany_bundesliga", "F1": "soccer_france_ligue_one", "T1": "soccer_turkey_super_league",
              "UCL": "soccer_uefa_champs_league", "UEL": "soccer_uefa_europa_league",
              "UECL": "soccer_uefa_europa_conference_league", "N1": "soccer_netherlands_eredivisie",
              "P1": "soccer_portugal_primeira_liga", "E1": "soccer_efl_champ", "SC0": "soccer_spl",
              "B1": "soccer_belgium_first_div", "G1": "soccer_greece_super_league", "CH": "soccer_switzerland_superleague",
              "PL": "soccer_poland_ekstraklasa", "JP": "soccer_japan_j_league",
              "E2": "soccer_england_league1", "E3": "soccer_england_league2", "D2": "soccer_germany_bundesliga2",
              "I2": "soccer_italy_serie_b", "D3": "soccer_germany_liga3"}


def keskin_anahtari():
    dosya = veri_klasoru() / "keskin.txt"
    return dosya.read_text(encoding="utf-8").strip() if dosya.exists() else ""


KESKIN_DURUM = []


def keskin_dogrula(anahtar):
    """Anahtarı kota harcamadan dener (spor listesi isteği krediden düşmez). Dönüş: (çalışıyor mu, bilgi)."""
    try:
        istek = urllib.request.Request("https://api.the-odds-api.com/v4/sports?" + urllib.parse.urlencode({"apiKey": anahtar}),
                                       headers={"User-Agent": "kupon-uygulamasi/1.0"})
        with urllib.request.urlopen(istek, timeout=20) as r:
            kalan = r.headers.get("x-requests-remaining")
            json.loads(r.read())
        return True, kalan
    except urllib.error.HTTPError as h:
        return False, f"HTTP {h.code}"
    except Exception as h:
        return False, type(h).__name__


def keskin_oranlar(havuz, anahtar, simdi, klasor=None):
    """Maçı 3 saatten az kalan liglerde Pinnacle oranlarını alır (lig başına en fazla 100 dakikada bir;
    ücretsiz kota ayda 500 kredi, her istek 2 kredi)."""
    dosya = veri_klasoru() / "keskin_onbellek.json"
    try:
        onbellek = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        onbellek = {}
    yakin = {}
    for m, _ in havuz:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        pencere = timedelta(hours=10 if m["Div"] in BUYUK + AVRUPA else 3)
        if m["Div"] in KESKIN_LIG and timedelta(0) < bas - simdi <= pencere and mac_no(m) not in PINN_MAC:
            yakin.setdefault(m["Div"], []).append(m)
    if not yakin:
        print("Keskin oran: keskin oranı aranacak yakın maç yok")
    # günlük kredi bütçesi: ayda 500 ücretsiz kredi ay sonuna kadar yetsin (her istek 2 kredi)
    bugun_ = simdi.date().isoformat()
    butce = onbellek.get("_butce") if isinstance(onbellek.get("_butce"), dict) else {}
    if butce.get("gun") != bugun_:
        butce = {"gun": bugun_, "harcanan": 0}
    try:
        kalan_ay = float(KESKIN_DURUM[1]) if KESKIN_DURUM and KESKIN_DURUM[0] else 500.0
    except (TypeError, ValueError):
        kalan_ay = 500.0
    ay_sonu = (simdi.replace(day=28) + timedelta(days=4)).replace(day=1).date()
    gunluk_sinir = max(6.0, (kalan_ay + butce["harcanan"]) / max(1, (ay_sonu - simdi.date()).days))
    atlanan = []

    def _ilk(x):
        return min(datetime.strptime(f"{y['Date']} {y['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR) for y in x[1])
    # önce Süper Lig + 5 büyük lig ve Avrupa kupaları, sonra en yakın maç
    for lig, maclar in sorted(yakin.items(), key=lambda x: (x[0] not in BUYUK + AVRUPA, _ilk(x))):
        k = onbellek.get(lig)
        nereden, kalan = "önbellek", "?"
        ilk_mac = _ilk((lig, maclar))
        yas_ = simdi.timestamp() - k["an"] if k else 1e9
        uzak = ilk_mac - simdi > timedelta(hours=3)
        if uzak:  # maç günü erken oran: sabahki İngiliz ortalamasından taze ve keskin; bütçenin en çok yarısı
            gerek = yas_ > 4 * 3600 and (klasor or butce["harcanan"] + 2 <= gunluk_sinir / 2)
            if not gerek and (not k or yas_ > 10 * 3600):
                continue
        else:
            gerek = yas_ > 100 * 60 or (ilk_mac - simdi <= timedelta(minutes=90) and yas_ > 45 * 60)
        if gerek and not klasor and butce["harcanan"] + 2 > gunluk_sinir:
            atlanan.append(lig)
            if not k or yas_ > 3 * 3600:
                continue
            gerek = False
        if gerek:
            try:
                if klasor:
                    veri_ = json.loads((Path(klasor) / f"keskin_{lig}.json").read_text(encoding="utf-8"))
                else:
                    url = (f"https://api.the-odds-api.com/v4/sports/{KESKIN_LIG[lig]}/odds?" + urllib.parse.urlencode(
                        {"apiKey": anahtar, "markets": "h2h,totals", "oddsFormat": "decimal",
                         "bookmakers": ",".join(x[0] for x in KESKIN_KITAP)}))
                    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "kupon"}), timeout=20) as r:
                        veri_ = json.loads(r.read())
                        kalan = r.headers.get("x-requests-remaining")
                        nereden = f"istek (harcanan kredi {r.headers.get('x-requests-last', '?')})"
                        try:
                            butce["harcanan"] += float(r.headers.get("x-requests-last") or 2)
                        except ValueError:
                            butce["harcanan"] += 2
                        if kalan and float(kalan) < 20:
                            UYARILAR.append(f"Keskin oran kotası bitmek üzere (kalan {kalan}).")
                onbellek[lig] = k = {"an": simdi.timestamp(), "veri": veri_}
            except Exception as h:
                UYARILAR.append(f"Keskin oranlar alınamadı ({LIGLER[lig]}): {h}")
                print(f"Keskin oran {lig}: alınamadı ({type(h).__name__}: {str(h)[:120]})")
                continue
        kitap_say, eslesen, once = {}, 0, len(KESKIN_P)
        for e in k["veri"]:
            for b in e.get("bookmakers") or []:
                kitap_say[b.get("key")] = kitap_say.get(b.get("key"), 0) + 1
        for m in maclar:
            bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
            en, puan = None, 0
            for e in k["veri"]:
                try:
                    t = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00"))
                except (KeyError, ValueError):
                    continue
                if abs((t - bas).total_seconds()) > 3 * 3600:
                    continue
                p = (_benzerlik(e.get("home_team", ""), m["HomeTeam"]) + _benzerlik(e.get("away_team", ""), m["AwayTeam"])) / 2
                if p >= 0.75 and p > puan:
                    en, puan = e, p
            if not en:
                continue
            eslesen += 1
            kitaplar = {b.get("key"): b for b in en.get("bookmakers") or []}

            def koy(ad, p, kaynak):  # öncelik sırası: ilk yazan (Pinnacle) kalır
                if (mac_no(m), ad) not in KESKIN_P and 0 < p < 1:
                    KESKIN_P[(mac_no(m), ad)] = p
                    KESKIN_KAYNAK[(mac_no(m), ad)] = kaynak
            for anahtar_, kaynak, ust_pay in KESKIN_KITAP:
                for pz in (kitaplar.get(anahtar_) or {}).get("markets") or []:
                    o = pz.get("outcomes") or []
                    try:
                        if pz.get("key") == "h2h" and len(o) == 3:
                            ad_ = {en["home_team"]: "Maç sonucu 1", en["away_team"]: "Maç sonucu 2", "Draw": "Maç sonucu X"}
                            top = sum(1 / x["price"] for x in o)
                            if 1 <= top <= ust_pay and all(x.get("name") in ad_ for x in o):
                                for x in o:
                                    koy(ad_[x["name"]], (1 / x["price"]) / top, kaynak)
                        elif pz.get("key") == "totals":
                            cizgiler = {}
                            for x in o:
                                cizgiler.setdefault(x.get("point"), {})[x.get("name")] = x.get("price")
                            for c, v in cizgiler.items():
                                if c is not None and float(c) % 1 == 0.5 and "Over" in v and "Under" in v:
                                    top = 1 / v["Over"] + 1 / v["Under"]
                                    if 1 <= top <= ust_pay:
                                        koy(f"{float(c):g} Üst", (1 / v["Over"]) / top, kaynak)
                                        koy(f"{float(c):g} Alt", (1 / v["Under"]) / top, kaynak)
                    except (TypeError, ValueError, ZeroDivisionError):
                        continue
        print(f"Keskin oran {lig}: {nereden}, kalan kredi {kalan}; gelen {len(k['veri'])} maç, kitaplar "
              + (", ".join(f"{a} {n}" for a, n in sorted(kitap_say.items())) or "yok")
              + f"; bizim {len(maclar)} maçtan {eslesen} eşleşti, {len(KESKIN_P) - once} bahis ihtimali alındı")
    onbellek["_butce"] = butce
    if yakin:
        print(f"Keskin oran bütçesi: bugün {butce['harcanan']:.0f} kredi harcandı, günlük sınır {gunluk_sinir:.0f}"
              + (f"; bütçe yüzünden yenilenmeyen: {', '.join(atlanan)}" if atlanan else ""))
    try:
        dosya.write_text(json.dumps(onbellek), encoding="utf-8")
    except Exception:
        pass


IDDAA_KARNE = {}  # "aile:…" / "p:…" / "genel" -> (sonuçlanan, tutan, beklenen tutan, dönen birim, beklenen dönüş)
IDDAA_DEGER = []  # bugünün en az kaybettiren İddaa bahisleri [(beklenen dönüş, maç, bahis, İddaa oranı, ihtimal)]
IDDAA_DILIM = {}  # ihtimal dilimi -> (bahis sayısı, ortalama beklenen dönüş): bugünkü İddaa bülteninden


def _p_dilimi(p):
    return "%80+" if p >= 0.8 else "%70-80" if p >= 0.7 else "%60-70" if p >= 0.6 else "%50-60" if p >= 0.5 \
        else "%35-50" if p >= 0.35 else "%35 altı"


def detay_yari_payi_varsayilan(m):
    return 0.445


KART_FIRSAT = []  # deneysel: İddaa kart 4.5'te Pinnacle'a göre 100 TL'den 105+ dönen taraf
KART_DURUM = {}


def kart_secenekleri_ekle(havuz):
    """Kullanıcının kararı: getirisi kârda olan İddaa kart bahisleri kuponlara normal bahis olarak girer. Şart: en az iki
    bağımsız tahmin (Pinnacle'ın kart çizgisi, ligin bu sezonki sıklığı, 5 sezonda sınanmış kart modelimiz), tahminlerin
    ortalamasıyla 100 TL'den 105+ dönüş ve hiçbir tahmin zarar demiyor. İhtimal olarak tahminlerin ortalaması kullanılır."""
    if not KART_FIRSAT:
        return havuz
    if (KART_DURUM.get("sn", 0) >= 60 and KART_DURUM.get("sdon", 1) < 0.97) or \
            (KART_DURUM.get("sn", 0) >= 30 and KART_DURUM.get("sdon", 1) < 0.85):
        # acil fren: ilk 30 maçta açıkça kötüyse (100 TL'den 85 altı) beklemeden kapanır
        # emniyet: sistemin seçtiği kart bahisleri 60+ maçta gerçekte zarar ettirdiyse açık kapanmış ya da yokmuş demektir
        print(f"Kart bahisleri kuponlara alınmadı: seçilen {KART_DURUM['sn']} bahis 100 TL'den {100 * KART_DURUM['sdon']:.0f} TL döndü")
        KART_FIRSAT.clear()
        return havuz
    if KART_DURUM.get("n", 0) >= 80 and KART_DURUM.get("alt", 1) < 0.97:
        # emniyet: gerçek sonuçlarda İddaa kart Alt'ı 100 TL'den 97'nin altında döndüyse bulgu tutmuyor demektir
        print(f"Kart bahisleri kuponlara alınmadı: {KART_DURUM['n']} maçta Alt gerçekte 100 TL'den {100 * KART_DURUM['alt']:.0f} TL döndü")
        KART_FIRSAT.clear()
        return havuz
    ek = {}
    for ev, m, taraf, o_, ps, p_id in KART_FIRSAT:
        ek.setdefault(mac_no(m), []).append((ev, taraf, o_, ps))
    yeni = []
    for m, sec in havuz:
        v = list(sec)
        for ev, taraf, o_, ps in ek.get(mac_no(m), []):
            ad = f"Toplam kart 4.5 {taraf}"
            p = sum(ps.values()) / len(ps)
            neden = ((f"Neden: {kart_nedeni(m, taraf)} " if kart_nedeni(m, taraf) else "")
                     + "İddaa toplam kart pazarı (sarı 1, kırmızı 2 sayılır): "
                     + ", ".join(f"{a_} %{100 * p_:.0f}" for a_, p_ in ps.items())
                     + f". İddaa'nın toplam kart pazarı {o_:.2f} veriyor; tahminlerin ortalamasıyla 100 TL'den "
                     f"{100 * ev:.0f} TL, hiçbiri zarar demiyor. Kart modeli takımların kart ve faul eğilimine, hakeme ve "
                     "maçın dengesine bakıyor.")
            v = [s for s in v if s[0] != ad]
            # kart kararı zaten "hiçbir tahmin zarar demiyor" şartıyla verildi: tutarlılık denetimine en temkinli tahmin gider
            v.append((ad, o_, p, "kart", neden, KART, p, False, min(ps.values()), min(ps.values())))
            IDDAA[(mac_no(m), ad)] = (o_, (IDDAA_AYR.get(mac_no(m)) or {}).get("2_658|4.5|MBS", 1) or 1)
        yeni.append((m, v))
    return yeni


def _nb_pmf(mu, phi, n=40):
    """Ortalaması mu, varyansı phi*mu olan sayımın 0..n olasılıkları (phi ~1 ise Poisson)."""
    mu = max(mu, 0.05)
    if phi <= 1.02:
        p = [math.exp(-mu)]
        for i in range(1, n + 1):
            p.append(p[-1] * mu / i)
        return p
    r, q = mu / (phi - 1), 1 / phi
    p = [q ** r]
    for i in range(1, n + 1):
        p.append(p[-1] * (i - 1 + r) / i * (1 - q))
    return p


def _ilk_yari_korner_payi(maclar):
    v = [(sayi(r.get("HC1")), sayi(r.get("AC1")), sayi(r.get("HC")), sayi(r.get("AC"))) for r in maclar]
    v = [x for x in v if None not in x and x[2] + x[3] > 0]
    if len(v) < 40:
        return 0.45
    return sum(a + b for a, b, _, _ in v) / sum(c + d for _, _, c, d in v)


KORNER_EK = Counter()
MODEL_AGIRLIK = {}  # bahis türü (korner, kart, oyuncu, takım) -> modelimizin ağırlığı (geri kalanı İddaa'nın fiyatı)
MODEL_KARNE = {}


MODEL_KANIT = set()  # en az 100 sonuçta İddaa'dan anlamlı isabetli (maç bazında z >= 1.64) model türleri
MODEL_KALIBRE = {}  # tür -> gerçekte tutan / söylenen ihtimal (model_pazar_karnesi; az veride 1'e çekilir)


def kumeli_z(farklar):
    """[(maç, fark)] -> ortalama farkın z değeri; aynı maçın bahisleri birbirine bağlı olduğundan maç başına toplanır."""
    k = {}
    for m, d in farklar:
        k[m] = k.get(m, 0.0) + d
    kare = math.sqrt(sum(v * v for v in k.values()))
    return sum(k.values()) / kare if kare else 0.0


def harman(tur, pm, pi):
    """Modelimiz ile İddaa'nın fiyatının ağırlıklı ortalaması. Ağırlık, bu türdeki geçmiş bahislerin gerçek sonuçlarından
    öğrenilir (model_pazar_karnesi): model İddaa'dan isabetliyse artar, değilse azalır; veri azken model %35."""
    # karnesi olmayan türde modele %35 güvenilir (21.12: kart verisine dayanan modelimiz iyimser çıkmıştı; İddaa'nın
    # kendi fiyatı kanıtlanmamış modelden daha sağlam başlangıçtır); karne 100 bahse ulaşınca ağırlığı sonuçlar belirler
    w = MODEL_AGIRLIK.get(tur, 0.35)
    # 22.12: oyuncu bahislerinin 95'inden %19'u tuttu; model %24, İddaa %33 diyordu. Ağırlık ayarı bunu düzeltemez
    # (ikisi de iyimser): türün gerçek tutma oranı / söylenen ihtimal çarpanı (MODEL_KALIBRE)
    p = min(0.97, (w * pm + (1 - w) * pi) * MODEL_KALIBRE.get(tur, 1.0))
    # 22.12: kart bacaklarına %67 dedik, %47'si tuttu; kart bacağı olan 18 yüksek oranlı kupondan 5'i yalnız kart
    # yüzünden yattı. Bu türlerde model İddaa'dan isabetli olduğunu kendi sonuçlarıyla göstermeden (MODEL_KANIT)
    # İddaa'nın verdiği ihtimalin üstüne çıkamaz: modelin "fırsat" dediği şey çoğunlukla kendi yanılgısı
    return p if tur in MODEL_KANIT else min(p, pi)


def _model_kayit_dosyasi():
    return veri_klasoru() / "model_pazar.json"


def model_pazar_karnesi(ham, simdi):
    """Korner, kart, oyuncu ve takım istatistik bahislerinin (modelimiz + İddaa) karnesi: kaydedilen her seçeneğin
    sonucu işlenir; türe göre modelin ve İddaa'nın isabeti (Brier) karşılaştırılır ve modelin ağırlığı buna göre
    ayarlanır. Kullanıcı isteği (21.12): "mantıklı olanı seç", "ders alsın"."""
    MODEL_AGIRLIK.clear()
    MODEL_KARNE.clear()
    MODEL_KALIBRE.clear()
    MODEL_KANIT.clear()
    try:
        kayit = json.loads(_model_kayit_dosyasi().read_text(encoding="utf-8"))
    except Exception:
        return
    gunluk, espn_say = {}, 0
    for a_, v in kayit.items():
        if v[4] is not None:
            continue
        gun, lig, ev_, dep_, ad = a_.split("|", 4)
        g_ = tarih(gun)
        if not g_ or g_ >= simdi.date():
            continue
        if v[5] == "oyuncu":
            if v[6] and espn_say < 40:
                espn_say += 1
                x = oyuncu_sonucu({"espn": v[6]})
                v[4] = None if x is None else int(x)
            continue
        if lig not in gunluk:
            gunluk[lig] = {(r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date"))): r for r in ham.get(lig, [])
                           if sayi(r.get("FTHG")) is not None}
        r = gunluk[lig].get((ev_, dep_, g_))
        if r:
            x = bahis_sonucu(ad, r)
            v[4] = None if x is None else int(x)
    try:
        _model_kayit_dosyasi().write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass
    farklar, kume_ = {}, {}
    for a_, v in kayit.items():
        if v[4] is None:
            continue
        farklar.setdefault(v[5], []).append((v[3] - v[4]) ** 2 - (v[2] - v[4]) ** 2)
        kume_.setdefault(v[5], []).append((a_.rsplit("|", 1)[0], farklar[v[5]][-1]))
        n, t_, bm, bi, don, pm_, pi_ = MODEL_KARNE.get(v[5], (0, 0, 0.0, 0.0, 0.0, 0.0, 0.0))
        MODEL_KARNE[v[5]] = (n + 1, t_ + v[4], bm + (v[2] - v[4]) ** 2, bi + (v[3] - v[4]) ** 2, don + v[0] * v[4],
                             pm_ + v[2], pi_ + v[3])
    for tur, f_ in farklar.items():
        if len(f_) >= 100 and kumeli_z(kume_[tur]) >= 1.64:
            MODEL_KANIT.add(tur)
        if len(f_) >= 100:
            # Brier farkı anlamlıysa: model İddaa'dan isabetliyse ağırlık 0.5'in üstüne, değilse altına (0.2-0.8);
            # z = ortalama fark / standart hata (tesadüfi farkla ağırlık oynamasın)
            ort = statistics.mean(f_)
            se = statistics.pstdev(f_) / math.sqrt(len(f_)) or 1e-9
            MODEL_AGIRLIK[tur] = 0.35 + 0.1 * max(-1.5, min(4.5, ort / se))
    for tur, (n, t_, bm, bi, don, pm_, pi_) in MODEL_KARNE.items():
        if n >= 30:
            w = MODEL_AGIRLIK.get(tur, 0.35)
            bek = w * pm_ + (1 - w) * pi_
            on = 20 * bek / n  # 20 bahislik ön bilgi: az veride çarpan 1'e yakın kalır
            MODEL_KALIBRE[tur] = max(0.5, min(1.05, (t_ + on) / (bek + on)))
    if MODEL_KALIBRE:
        print("Model pazarları ihtimal düzeltmesi (gerçek tutma / söylenen): "
              + ", ".join(f"{k_} x{c_:.2f}" for k_, c_ in MODEL_KALIBRE.items()))
    if MODEL_KARNE:
        print("Model pazarları karnesi (sonuçlanan; tuttu, model ort., İddaa ort., 100 TL'den, model ağırlığı): " + "; ".join(
            f"{tur} {n}: %{100 * t_ / n:.0f}, model %{100 * pm_ / n:.0f}, İddaa %{100 * pi_ / n:.0f}, {100 * don / n:.0f} TL, "
            f"ağırlık {MODEL_AGIRLIK.get(tur, 0.35):.2f}" for tur, (n, t_, bm, bi, don, pm_, pi_) in MODEL_KARNE.items()))


def model_pazar_kaydet(havuz, simdi):
    """Model + İddaa bahislerini (ilk görüldükleri oranla) kaydeder; sonuçları model_pazar_karnesi işler."""
    dosya = _model_kayit_dosyasi()
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for m, sec in havuz:
        if baslama_ms(m) / 1000 <= simdi.timestamp():
            continue
        for s in sec:
            if s[3] not in ("korner", "kart", "oyuncu", "takım") or len(s) <= 9 or not s[9] or not 1.2 <= s[1] <= 4.0:
                continue
            a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}|{s[0]}"
            if a_ not in kayit:
                kayit[a_] = [round(s[1], 2), round(s[2], 4), round(s[8], 4), round(s[9], 4), None, s[3],
                             OYUNCU_REF.get((mac_no(m), s[0]))]
    sinir = simdi.date() - timedelta(days=45)
    kayit = {a: v for a, v in kayit.items() if (tarih(a.split("|")[0]) or simdi.date()) >= sinir}
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass


def korner_pazarlari_ekle(havuz, ham):
    """Kullanıcı isteği (21.12): "sadece bir bahse kısıtlamasın; aynı oranda daha garanti bahis olabilir: kart, korner,
    devre…". İddaa'nın maç ayrıntısındaki korner pazarları seçenek olur: ilk yarı korner alt/üst (2_49), kim daha çok
    korner kullanır (2_52; ilk yarı 2_53), korner handikabı (2_863), toplam korner aralığı (2_67). İhtimal iki kaynaktan:
    korner modelimiz (iki takımın rakip gücüne göre korner beklentisi) ve İddaa'nın payı ayıklanmış oranı; kupona
    ortalaması girer (kart çizgilerindeki gibi). Model İddaa'dan karamsarsa onay kuralı zaten almaz."""
    KORNER_EK.clear()
    yeni = []
    for m, sec in havuz:
        mn, v = mac_no(m), list(sec)
        ay_ = IDDAA_AYR.get(mn) or {}
        e_ = STAT_MU.get((m["HomeTeam"], m["AwayTeam"], "HC", None))
        d_ = STAT_MU.get((m["HomeTeam"], m["AwayTeam"], "AC", None))
        if not ay_ or not e_ or not d_:
            yeni.append((m, v))
            continue
        pay = _ilk_yari_korner_payi(ham.get(m["Div"], []))
        STAT_MU[(m["HomeTeam"], m["AwayTeam"], "HC1", "AC1")] = ((e_[0] + d_[0]) * pay, (e_[1] + d_[1]) / 2)
        tam = (_nb_pmf(e_[0], e_[1]), _nb_pmf(d_[0], d_[1]))
        ilk = (_nb_pmf(e_[0] * pay, e_[1]), _nb_pmf(d_[0] * pay, d_[1]))

        def olas(pm_, kosul):
            return sum(a * b for i, a in enumerate(pm_[0]) for j, b in enumerate(pm_[1]) if kosul(i, j))

        grup = {}
        for a_, o in ay_.items():
            kod, cz, s_ = a_.split("|", 2)
            if s_ != "MBS" and o > 1.01 and kod in ("2_49", "2_52", "2_53", "2_863", "2_67"):
                grup.setdefault((kod, cz), {})[s_] = o
        for (kod, cz), d in grup.items():
            if len(d) < 2:
                continue
            adil = dict(zip(d, arindir(list(d.values()))))
            for s_, o in d.items():
                try:
                    if kod == "2_49" and s_ in ("Alt", "Üst"):
                        c = float(cz)
                        pu = olas(ilk, lambda i, j: i + j > c)
                        pm, ad = (pu if s_ == "Üst" else 1 - pu), f"İlk yarı korner {cz} {s_}"
                        acik = f"ilk yarıda beklenen korner {(e_[0] + d_[0]) * pay:.1f}, çizgi {cz}"
                    elif kod in ("2_52", "2_53") and s_ in ("1", "0", "2"):
                        pm_ = tam if kod == "2_52" else ilk
                        pm = olas(pm_, {"1": lambda i, j: i > j, "0": lambda i, j: i == j, "2": lambda i, j: i < j}[s_])
                        x_ = {"1": "1", "0": "X", "2": "2"}[s_]
                        ad = f"{'İlk yarı k' if kod == '2_53' else 'K'}im daha çok korner kullanır {x_}"
                        acik = f"beklenen korner {m['HomeTeam']} {e_[0]:.1f}, {m['AwayTeam']} {d_[0]:.1f}"
                    elif kod == "2_863" and s_ in ("1", "2"):
                        h = float(cz)
                        pm = olas(tam, (lambda i, j: i + h > j) if s_ == "1" else (lambda i, j: i + h < j))
                        ad = f"Korner handikap ({h:+g}) {s_}"
                        acik = f"beklenen korner {m['HomeTeam']} {e_[0]:.1f}, {m['AwayTeam']} {d_[0]:.1f}; ev sahibine {h:+g}"
                    elif kod == "2_67":
                        x = re.fullmatch(r"(\d+)(?:-(\d+)|\+)", s_)
                        if not x:
                            continue
                        lo, hi = int(x.group(1)), int(x.group(2)) if x.group(2) else 99
                        pm = olas(tam, lambda i, j: lo <= i + j <= hi)
                        ad = f"Toplam korner {s_}"
                        acik = f"maçta beklenen korner {e_[0] + d_[0]:.1f}"
                    else:
                        continue
                except (ValueError, TypeError):
                    continue
                if any(x[0] == ad for x in v) or o < 1.05:
                    continue
                pi = adil[s_]
                p = harman("korner", pm, pi)
                neden = (f"Korner modeli (iki takımın rakip gücüne göre korner eğilimi): {acik}; modelin ihtimali "
                         f"%{100 * pm:.0f}, İddaa'nın oranının gösterdiği %{100 * pi:.0f}.")
                v.append((ad, o, p, "korner", neden, 4, p, False, pm, pi))
                IDDAA[(mn, ad)] = (o, ay_.get(f"{kod}|{cz}|MBS", 1) or 1)
                IDDAA_P[(mn, ad)] = pi
                KORNER_EK[kod] += 1
        yeni.append((m, v))
    if KORNER_EK:
        print("Korner pazarları (İddaa ayrıntısından, model + İddaa ortalaması): " + ", ".join(
            f"{IDDAA_PAZAR_ADLARI.get(k, k)} {n}" for k, n in KORNER_EK.most_common()))
    return yeni


OYUNCU_EK = Counter()
_OYUNCU_PAZAR = {"2_852": ("sut", "şut", 1.35), "2_799": ("isut", "isabetli şut", 1.15), "2_794": ("sari", "sarı kart", 1.0)}


def _oyuncu_esle(ad, oyuncular):
    """İddaa'daki oyuncu adını ESPN kadrosundaki oyuncuyla eşler: tam ad, yoksa tek eşleşen soyadı (+ adın baş harfi)."""
    k = ad_anahtari(ad)
    tam = [p for p in oyuncular if ad_anahtari(p[1]["ad"]) == k]
    if len(tam) == 1:
        return tam[0]
    son = k.split()[-1] if k.split() else ""
    v = [p for p in oyuncular if ad_anahtari(p[1]["ad"]).split()[-1:] == [son]]
    if len(v) > 1:
        v = [p for p in v if ad_anahtari(p[1]["ad"])[:1] == k[:1]]
    return v[0] if len(v) == 1 else None


def oyuncu_pazarlari_ekle(havuz, ham):
    """Kullanıcı isteği (21.12): "kart, korner, oyuncu, devre… aynı oranda daha garanti bahis olabilir". İddaa'nın oyuncu
    pazarları (şut çeker 2_852, kaleyi bulan şut 2_799, kart görür 2_794) seçenek olur; yalnız 5 büyük lig ve Süper
    Lig'de (ESPN sezon sayıları) ve yalnız ilk 11'i açıklanmış maçlarda, ilk 11'deki oyuncular için (yedek oyuncu az
    süre alır; bahis ilk 11 belli olmadan kurulmaz). İhtimal: oyuncunun bu sezon ilk 11'e çıktığı maç başına sayısı
    (az maçta mevki ortalamasına çekilir), takımın bu maçtaki isabetli şut beklentisiyle (rakip gücü) ölçeklenir; kartta
    hakemin eğilimi katılır. İddaa yalnız "olur" oranı verdiği için payı tam ayıklanamaz: oranın ~%12 pay içerdiği
    varsayılır ve modelle ortalaması alınır."""
    OYUNCU_EK.clear()
    OYUNCU_REF.clear()
    yeni, olusan = [], {}
    for m, sec in havuz:
        mn, v = mac_no(m), list(sec)
        ay_ = IDDAA_AYR.get(mn) or {}
        taraf = [OYUNCU_VERI.get((mn, m["HomeTeam"])), OYUNCU_VERI.get((mn, m["AwayTeam"]))]
        if not ay_ or not all(taraf):
            yeni.append((m, v))
            continue
        oyuncular, ilk = [], set()
        for i, tv in enumerate(taraf):
            oyuncular += [(i, p) for p in tv["kadro"] if p.get("mac")]
            if len(tv["ilk11"]) >= 11:
                ilk |= {(i, x) for x in tv["ilk11"]}
            else:
                adlar_ = (IDDAA_ILK11.get(mn) or {}).get("ilk11") or [[], []]
                for ad_ in adlar_[i] if i < len(adlar_) else []:
                    e_ = _oyuncu_esle(str(ad_), [p for p in oyuncular if p[0] == i])
                    if e_:
                        ilk.add((i, e_[1]["id"]))
        kesin = sum(1 for x in ilk if x[0] == 0) >= 11 and sum(1 for x in ilk if x[0] == 1) >= 11
        if not kesin:
            # ilk 11 açıklanmadı (kullanıcı isteği 21.12: şut bahisleri beklemeden görünsün): yalnız bu sezon maçların
            # %80'inde ilk 11'de olan, sakat/cezalı işareti olmayan oyuncular; ilk 11'e çıkmama payı ihtimalden düşülür
            ilk = set()
            for i, tv in enumerate(taraf):
                eks_ = {ad_anahtari(x[0]) for x in (KILIT.get((m["Div"], (m["HomeTeam"], m["AwayTeam"])[i])) or {}).get("eksik", [])}
                ilk |= {(i, p["id"]) for p in tv["kadro"] if p.get("ilk_pay", 0) >= 0.8 and p.get("ilk", 0) >= 6
                        and not p.get("sakat") and ad_anahtari(p["ad"]) not in eks_}
            OYUNCU_EK["ilk 11 açıklanmadan (düzenli oyuncu)"] += 1
        # takımın bu maçtaki isabetli şut beklentisi / sezon ortalaması (rakip gücü)
        olcek = []
        for i, (kol, kar) in enumerate((("HST", "AST"), ("AST", "HST"))):
            mu_ = (STAT_MU.get((m["HomeTeam"], m["AwayTeam"], kol, None)) or (None,))[0]
            takim = (m["HomeTeam"], m["AwayTeam"])[i]
            gec = [sayi(r.get("HST" if r["HomeTeam"] == takim else "AST")) for r in ham.get(m["Div"], [])
                   if takim in (r["HomeTeam"], r["AwayTeam"])]
            gec = [x for x in gec if x is not None]
            olcek.append(max(0.75, min(1.3, mu_ / (sum(gec) / len(gec)))) if mu_ and len(gec) >= 5 and sum(gec) else 1.0)
        mevki_ort = {}
        for alan in ("sut", "isut", "sari"):
            for i, p in oyuncular:
                if p.get(alan) is None:
                    continue
                es = max(0, p["mac"] - p["yedek"]) + 0.35 * p["yedek"]
                if es >= 3:
                    mevki_ort.setdefault((alan, p["mevki"]), []).append(p[alan] / es)
        for a_, o in ay_.items():
            kod, _, sec_ = a_.split("|", 2)
            if kod not in _OYUNCU_PAZAR or sec_ == "MBS" or not 1.15 <= o <= 4.0:
                continue
            x = re.fullmatch(r"(.+) (\d+)\+", sec_)
            if not x:
                continue
            alan, ad_tr, phi = _OYUNCU_PAZAR[kod]
            n = int(x.group(2))
            e_ = _oyuncu_esle(x.group(1), oyuncular)
            if not e_ or (e_[0], e_[1]["id"]) not in ilk or e_[1].get(alan) is None:
                continue
            i, p_ = e_
            ilk_mac = max(0, p_["mac"] - p_["yedek"])
            if ilk_mac < 4:
                continue
            es = ilk_mac + 0.35 * p_["yedek"]
            ort_ = mevki_ort.get((alan, p_["mevki"]))
            onsel = sum(ort_) / len(ort_) if ort_ and len(ort_) >= 3 else p_[alan] / es
            oran_ = (p_[alan] + 3 * onsel) / (es + 3)
            lam = oran_ * (olcek[i] if alan != "sari" else (m.get("hakem_carpan") or 1.0))
            if lam <= 0:
                continue
            pmf = _nb_pmf(lam, phi, n)
            pm = max(0.0, 1 - sum(pmf[:n]))
            if not kesin:
                pm *= min(0.95, p_.get("ilk_pay", 0.8))  # ilk 11'e çıkmayabilir
            pi = min(0.97, 0.88 / o)
            pr = harman("oyuncu", pm, pi)
            ad = (f"Oyuncu sarı kart: {x.group(1)} görür" if alan == "sari"
                  else f"Oyuncu {ad_tr}: {x.group(1)} {n}+")
            if any(s[0] == ad for s in v):
                continue
            takim = (m["HomeTeam"], m["AwayTeam"])[i]
            neden = (f"{x.group(1)} ({takim}) bu sezon ilk 11'de {ilk_mac} maçta, yedekten {p_['yedek']} maçta oynadı; "
                     f"toplam {p_[alan]} {ad_tr}; ilk 11'e göre maç başına {p_[alan] / es:.2f}"
                     + (f", bu maçta rakip gücüne göre {lam:.2f}" if abs(lam - p_[alan] / es) >= 0.05 else "")
                     + (". İlk 11'de." if kesin else f". İlk 11 henüz açıklanmadı; bu sezon maçların %{100 * p_.get('ilk_pay', 0):.0f}'"
                        f"{_bulunma(round(100 * p_.get('ilk_pay', 0)))} ilk 11'deydi (ilk 11 açıklanınca kesinleşir).")
                     + f" Modelin ihtimali %{100 * pm:.0f}, İddaa oranının gösterdiği yaklaşık %{100 * pi:.0f}.")
            v.append((ad, o, pr, "oyuncu", neden, KART if alan == "sari" else 4, pr, False, pm, pi))
            IDDAA[(mn, ad)] = (o, ay_.get(f"{kod}||MBS", 1) or 1)
            IDDAA_P[(mn, ad)] = pi
            tv = taraf[i]
            OYUNCU_REF[(mn, ad)] = [tv["kod"], tv["eid"], p_["id"], {"sut": "totalShots", "isut": "shotsOnTarget",
                                                                     "sari": "yellowCards"}[alan], n]
            OYUNCU_EK[kod] += 1
            olusan[(mn, ad)] = kod
        yeni.append((m, v))
    # İddaa oyuncu pazarında yalnız "olur" oranı var; payı bilinmiyor. %12 varsayımı yerine: bugünkü bütün oyuncu
    # seçeneklerinde modelin ortalaması ile oranların ortalaması eşitlenir (pay ölçülür; göreli fark kalır)
    grup = {}
    for m, v in yeni:
        for s in v:
            k_ = olusan.get((mac_no(m), s[0]))
            if k_:
                grup.setdefault(k_, []).append((s[8], s[9]))
    carpan = {k_: max(0.75, min(1.30, sum(a for a, _ in x) / sum(b for _, b in x))) if len(x) >= 15 else 1.0
              for k_, x in grup.items()}
    if any(c_ != 1.0 for c_ in carpan.values()):
        yeni2 = []
        for m, v in yeni:
            v2 = []
            for s in v:
                k_ = olusan.get((mac_no(m), s[0]))
                if k_ and carpan[k_] != 1.0:
                    pi2 = min(0.97, s[9] * carpan[k_])
                    pr2 = harman("oyuncu", s[8], pi2)
                    neden2 = re.sub(r"İddaa oranının gösterdiği yaklaşık %\d+", f"İddaa oranının gösterdiği yaklaşık "
                                    f"%{100 * pi2:.0f} (oyuncu pazarının bugünkü payı ölçülerek)", s[4])
                    s = (s[0], s[1], pr2, s[3], neden2, s[5], pr2, s[7], s[8], pi2)
                    IDDAA_P[(mac_no(m), s[0])] = pi2
                v2.append(s)
            yeni2.append((m, v2))
        yeni = yeni2
    if carpan:
        print("Oyuncu pazarı pay ölçümü (model ortalaması / %88 varsayımlı oran ortalaması): "
              + ", ".join(f"{k_} x{c_:.2f} ({len(grup[k_])})" for k_, c_ in carpan.items()))
    if OYUNCU_EK:
        print("Oyuncu pazarları (İddaa ayrıntısından; ilk 11 açıklandıysa ilk 11'dekiler, açıklanmadıysa düzenli oyuncular): " + ", ".join(
            f"{IDDAA_PAZAR_ADLARI.get(k, k)} {n}" for k, n in OYUNCU_EK.most_common()))
    return yeni


TAKIM_EK = Counter()
_TAKIM_PAZAR = {"2_912": ("S", "şut"), "2_913": ("T", "isabetli şut"), "2_914": ("F", "faul")}


def takim_istatistik_pazarlari_ekle(havuz, ham):
    """Kullanıcı isteği (21.12): "isabetli şut, kart, yarı… mantıklı olanı seç". İddaa'nın takım istatistik pazarları
    (takım/maç toplamı şut 2_912, isabetli şut 2_913, faul 2_914; “N+” basamakları) seçenek olur. İhtimal: istatistik
    modelimiz (iki takımın rakip gücüne göre şut, isabetli şut, faul eğilimi; az maçta lig ortalamasına çekilir) ve
    İddaa oranı. İddaa yalnız “olur” oranı verdiği için pay, bugünkü bütün seçeneklerde model ile oran ortalaması
    eşitlenerek ölçülür (oyuncu pazarlarındaki gibi); kupona ikisinin ortalaması girer."""
    TAKIM_EK.clear()
    olusan, yeni, model_ = {}, [], {}
    for m, sec in havuz:
        mn, v = mac_no(m), list(sec)
        ay_ = IDDAA_AYR.get(mn) or {}
        _, hn, an = IDDAA_OLAY.get(mn, (0, "", ""))
        if not ay_ or not hn:
            yeni.append((m, v))
            continue
        for a_, o in ay_.items():
            kod, _, sec_ = a_.split("|", 2)
            if kod not in _TAKIM_PAZAR or sec_ == "MBS" or not 1.15 <= o <= 4.0:
                continue
            x = re.fullmatch(r"(.+) (\d+)\+", sec_)
            if not x:
                continue
            kim = "ev" if x.group(1) == hn else "dep" if x.group(1) == an else "top" if x.group(1) == "Toplam" else None
            if not kim:
                continue
            tur, birim = _TAKIM_PAZAR[kod]
            if (mn, tur) not in model_:
                model_[(mn, tur)] = stat_modeli(ham.get(m["Div"], []), m["HomeTeam"], m["AwayTeam"], tur)
            md = model_[(mn, tur)]
            if not md:
                continue
            mu = md["ev"] if kim == "ev" else md["dep"] if kim == "dep" else md["ev"] + md["dep"]
            phi = md["phi_top"] if kim == "top" else md["phi_tek"]
            n = int(x.group(2))
            pm = max(0.0, 1 - sum(_nb_pmf(mu, phi, n)[:n]))
            pi = min(0.97, 0.88 / o)
            on = {"ev": "Ev sahibi", "dep": "Deplasman", "top": "Maçta toplam"}[kim]
            ad = f"{on} {birim} {n}+"
            if any(s[0] == ad for s in v):
                continue
            kimin = {"ev": m["HomeTeam"], "dep": m["AwayTeam"], "top": "maçın toplamı"}[kim]
            neden = (f"İstatistik modeli (iki takımın rakip gücüne göre {birim} eğilimi): {kimin} için beklenen "
                     f"{mu:.1f} {birim}, gereken en az {n}; modelin ihtimali %{100 * pm:.0f}, İddaa oranının gösterdiği "
                     f"yaklaşık %{100 * pi:.0f}.")
            v.append((ad, o, harman("takım", pm, pi), "takım", neden, 4, harman("takım", pm, pi), False, pm, pi))
            IDDAA[(mn, ad)] = (o, ay_.get(f"{kod}||MBS", 1) or 1)
            IDDAA_P[(mn, ad)] = pi
            olusan[(mn, ad)] = kod
            TAKIM_EK[kod] += 1
        yeni.append((m, v))
    grup = {}
    for m, v in yeni:
        for s in v:
            k_ = olusan.get((mac_no(m), s[0]))
            if k_:
                grup.setdefault(k_, []).append((s[8], s[9]))
    carpan = {k_: max(0.75, min(1.30, sum(a for a, _ in x) / sum(b for _, b in x))) if len(x) >= 15 else 1.0
              for k_, x in grup.items()}
    son = []
    for m, v in yeni:
        v2 = []
        for s in v:
            k_ = olusan.get((mac_no(m), s[0]))
            if k_ and carpan[k_] != 1.0:
                pi2 = min(0.97, s[9] * carpan[k_])
                neden2 = re.sub(r"yaklaşık %\d+\.", f"yaklaşık %{100 * pi2:.0f} (pazarın bugünkü payı ölçülerek).", s[4])
                s = (s[0], s[1], harman("takım", s[8], pi2), s[3], neden2, s[5], harman("takım", s[8], pi2), s[7], s[8], pi2)
                IDDAA_P[(mac_no(m), s[0])] = pi2
            v2.append(s)
        son.append((m, v2))
    if TAKIM_EK:
        print("Takım istatistik pazarları (İddaa ayrıntısından; model + İddaa): " + ", ".join(
            f"{IDDAA_PAZAR_ADLARI.get(k, k)} {n} (pay ölçümü x{carpan.get(k, 1):.2f})" for k, n in TAKIM_EK.most_common()))
    return son


def takim_istatistik_sonucu(ad, r):
    x = re.fullmatch(r"(Ev sahibi|Deplasman|Maçta toplam) (şut|isabetli şut|faul) (\d+)\+", ad)
    if not x:
        return None
    h_, a_ = {"şut": ("HS", "AS"), "isabetli şut": ("HST", "AST"), "faul": ("HF", "AF")}[x[2]]
    u, v = sayi(r.get(h_)), sayi(r.get(a_))
    if u is None or v is None:
        return None
    deger = u if x[1] == "Ev sahibi" else v if x[1] == "Deplasman" else u + v
    return deger >= int(x[3])


def oyuncu_sonucu(b, klasor=None):
    """Oyuncu bahsinin sonucu: maç bitince ESPN maç özetindeki oyuncu sayısından (önbellekli). Oyuncu oynamadıysa None."""
    if klasor:
        return None
    kod_, eid, aid, alan, n = b["espn"]
    dosya = veri_klasoru() / "espn_oyuncu_sonuc.json"
    try:
        depo = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        depo = {}
    a_ = f"{kod_}|{eid}"
    if a_ not in depo:
        try:
            j = _espn_al(kod_, f"summary?event={eid}")
        except Exception:
            return None
        durum = (((j.get("header") or {}).get("competitions") or [{}])[0].get("status") or {}).get("type") or {}
        if not durum.get("completed"):
            return None
        sayi_ = {}
        for ro in j.get("rosters") or []:
            for p in ro.get("roster") or []:
                if isinstance(p, dict) and (p.get("athlete") or {}).get("id"):
                    sayi_[str(p["athlete"]["id"])] = _espn_sayilar(p.get("stats") or [])
        depo[a_] = sayi_
        try:
            dosya.write_text(json.dumps(depo), encoding="utf-8")
        except Exception:
            pass
    st = depo[a_].get(str(aid))
    if not st or st.get(alan) is None:
        return None
    deger = st[alan] + ((st.get("redCards") or 0) if alan == "yellowCards" else 0)  # kart görür: kırmızı da sayılır
    return deger >= n


def kart_cizgileri_ekle(havuz):
    """İddaa'nın toplam kart pazarındaki (2_658) bütün çizgiler seçenek olur: kullanıcı isteği (20.12) "beklenen 3.9
    kartta 4.5 Alt olmaz"; 5.5 Alt gibi çizgiden uzak bahis ancak böyle aday olabilir. İhtimal iki kaynaktan: kart
    modelimiz (hakem etkili; İddaa kırmızıyı 2 saydığı için beklentiye 0.3 eklenir) ve İddaa'nın payı ayıklanmış
    oranı; kupona ortalaması girer, model İddaa'dan karamsar değilse (onay kuralı)."""
    if (KART_DURUM.get("sn", 0) >= 30 and KART_DURUM.get("sdon", 1) < 0.85) or \
            (KART_DURUM.get("sn", 0) >= 60 and KART_DURUM.get("sdon", 1) < 0.97) or \
            (KART_DURUM.get("n", 0) >= 80 and KART_DURUM.get("alt", 1) < 0.97):
        return havuz  # kart emniyeti (kart_secenekleri_ekle ile aynı): kart bahisleri gerçekte zarar ettirdiyse kapalı
    eklenen = 0
    yeni = []
    for m, sec in havuz:
        mn, v = mac_no(m), list(sec)
        ay_ = IDDAA_AYR.get(mn) or {}
        st_ = STAT_MU.get((m["HomeTeam"], m["AwayTeam"], "HY", "AY"))
        if ay_ and st_:
            mu, phi = st_[0] + 0.3, st_[1]
            for a_ in [a_ for a_ in ay_ if a_.startswith("2_658|") and a_.endswith("|Üst")]:
                c_ = a_.split("|")[1]
                o_u, o_a = ay_.get(a_), ay_.get(f"2_658|{c_}|Alt")
                try:
                    cz = float(c_)
                except ValueError:
                    continue
                if not o_u or not o_a or cz % 1 != 0.5:
                    continue
                adil = arindir([o_u, o_a])
                pu = sayim_ustu(cz, mu, phi)
                for taraf, o_, pm, pi in (("Üst", o_u, pu, adil[0]), ("Alt", o_a, 1 - pu, adil[1])):
                    ad = f"Toplam kart {c_} {taraf}"
                    if any(s[0] == ad for s in v) or o_ < 1.05:
                        continue
                    p = harman("kart", pm, pi)
                    neden = (f"Kart modeli (takımların kart ve faul eğilimi, hakem, maçın dengesi): bu maçta beklenen "
                             f"{mu:.1f} kart (kırmızı 2 sayılır), çizgi {c_}; modelin ihtimali %{100 * pm:.0f}, İddaa'nın "
                             f"oranının gösterdiği %{100 * pi:.0f}.")
                    v.append((ad, o_, p, "kart", neden, KART, p, False, pm, pi))
                    IDDAA[(mn, ad)] = (o_, ay_.get(f"2_658|{c_}|MBS", 1) or 1)
                    IDDAA_P[(mn, ad)] = pi
                    eklenen += 1
        yeni.append((m, v))
    if eklenen:
        print(f"Kart çizgileri: İddaa toplam kart pazarından {eklenen} seçenek eklendi")
    return yeni


def kart_kaydi(kart, ham, simdi, klasor, secim=None):
    """İddaa kart 4.5 (2_49) oranlarını kaydeder, maç bitince gerçek kart sayısıyla iki sayım kuralına göre (sarı+kırmızı;
    sarı + 2×kırmızı) 'Alt' ve 'Üst' bahislerinin gerçek dönüşünü ölçer. İddaa'nın oranı Pinnacle'dan ve bizim
    hakem etkili modelimizden sürekli 12-15 puan 'Üst' yönünde; ya İddaa kartı farklı sayıyor ya da Alt değerli."""
    # v2: 20.12.2026'dan önceki kayıtta oranlar yanlış pazardandı (2_49 = ilk yarı korner); yeni kayıt gerçek kart
    # pazarının (2_658) oranlarıyla başlar, emniyet de buna bakar
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "kart_kayit_v2.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for p_biz, p_id, ou, oa, m in kart:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if simdi < bas:
            a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}"
            eski_ = kayit.get(a_)
            ilk_ = eski_[5] if eski_ and len(eski_) > 5 else ([eski_[0], eski_[1], None] if eski_ else
                                                              [ou, oa, f"{simdi:%Y-%m-%dT%H:%M}"])
            sec_ = (eski_[7] if eski_ and len(eski_) > 7 and eski_[7] else None)
            if not sec_ and secim and mac_no(m) in secim:  # sistemin seçtiği (kupona giren) taraf, seçildiği andaki oranla
                t_, o_, p_ = secim[mac_no(m)]
                sec_ = [t_, o_, round(p_, 4), f"{simdi:%Y-%m-%dT%H:%M}"]
            kayit[a_] = [ou, oa, PINN_KART.get((mac_no(m), 4.5)), round(p_biz, 4) if p_biz is not None else None, None, ilk_,
                         f"{simdi:%Y-%m-%dT%H:%M}", sec_]
    sinir = simdi.date() - timedelta(days=200)
    kayit = {a: v for a, v in kayit.items() if (tarih(a.split("|")[0]) or simdi.date()) >= sinir}
    gun_ = {}
    for a, v in kayit.items():
        if v[4] is not None:
            continue
        gun, lig, ev_, dep_ = a.split("|", 3)
        if lig not in gun_:
            gun_[lig] = {(r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date"))): r for r in ham.get(lig, [])}
        r = gun_[lig].get((ev_, dep_, tarih(gun)))
        if r and None not in (sayi(r.get("HY")), sayi(r.get("AY")), sayi(r.get("HR")), sayi(r.get("AR"))):
            v[4] = [sayi(r["HY"]) + sayi(r["AY"]), sayi(r["HR"]) + sayi(r["AR"])]
    # zamanlama: İddaa kart oranı ilk görüldüğü andan maç başlayana kadar nasıl kaydı (dünden önceki maçlar)
    kay_ = [v for a, v in kayit.items() if len(v) > 5 and v[5] and (tarih(a.split("|")[0]) or simdi.date()) < simdi.date()]
    if kay_:
        ZAMANLAMA["kart"] = (len(kay_), statistics.mean(v[1] / v[5][1] for v in kay_),
                             sum(abs(v[1] - v[5][1]) >= 0.01 for v in kay_))
    son = [v for v in kayit.values() if v[4] is not None]

    def kazandi(taraf, s_, k_):  # İddaa kuralı, temkinli: ikinci sarı belirsizliği varsa kaybetmiş sayılır
        taban_ = s_ + 2 * k_
        if taban_ > 4.5:
            return taraf == "Üst"
        if _kart_ust(taban_, k_, 4.5, 1.0) == 0.0:
            return taraf == "Alt"
        return False
    secilen = [v for v in son if len(v) > 7 and v[7]]
    if secilen:
        KART_DURUM.update(sn=len(secilen), sdon=statistics.mean(v[7][1] * kazandi(v[7][0], *v[4]) for v in secilen),
                          sisabet=statistics.mean(kazandi(v[7][0], *v[4]) for v in secilen),
                          sp=statistics.mean(v[7][2] for v in secilen))
        print(f"Seçilen kart bahisleri: {len(secilen)} sonuçlandı; tuttu %{100 * KART_DURUM['sisabet']:.0f} (beklenen "
              f"%{100 * KART_DURUM['sp']:.0f}); 100 TL'den {100 * KART_DURUM['sdon']:.0f} TL döndü")
    if son:
        def don(kural, taraf):
            t_ = 0.0
            for v_ in son:
                ou, oa, (s_, k_) = v_[0], v_[1], v_[4]
                if kural == 1:
                    say = s_ + k_
                    t_ += (ou if say > 4.5 else 0) if taraf == "Üst" else (oa if say < 4.5 else 0)
                else:
                    t_ += (ou if taraf == "Üst" else oa) * kazandi(taraf, s_, k_)
            return t_ / len(son)
        KART_DURUM.update(n=len(son), alt=don(2, "Alt"), ust=don(2, "Üst"))
        print(f"İddaa kart kaydı: {len(kayit)} maç, sonuçlanan {len(son)}; 100 TL'den gerçek dönüş — sarı+kırmızı sayımıyla: "
              f"Alt {100 * don(1, 'Alt'):.0f}, Üst {100 * don(1, 'Üst'):.0f}; sarı + 2×kırmızı sayımıyla: Alt {100 * don(2, 'Alt'):.0f}, "
              f"Üst {100 * don(2, 'Üst'):.0f}" + (" (az veri, en az 100 maç beklenmeli)" if len(son) < 100 else ""))
    else:
        print(f"İddaa kart kaydı: {len(kayit)} maç, henüz sonuçlanan yok")
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass


def _kart_ust(taban, kirmizi, cizgi=4.5, q=0.5):
    """İddaa kuralıyla (sarı 1, kırmızı 2; ikinci sarıdan kırmızı = 3) toplam kartın çizgiyi aşma ihtimali. Verimizde
    ikinci sarıyla atılan oyuncunun ilk sarısı sayılmıyor (Everton-Ipswich 19.09.2026: Fatawu 35' sarı, 67' ikinci
    sarı; veri: 1 sarı 1 kırmızı), yani gerçek sayı taban + (ikinci sarı kırmızı sayısı). Kırmızıların yaklaşık yarısı
    ikinci sarı (q). q=1: en kötü durum."""
    if taban > cizgi:
        return 1.0
    eksik = int(round(math.floor(cizgi) + 1 - taban))  # çizgiyi aşmak için gereken ek (ikinci sarı) sayısı
    kirmizi = int(round(kirmizi or 0))
    if kirmizi < eksik:
        return 0.0
    return sum(math.comb(kirmizi, i) * q ** i * (1 - q) ** (kirmizi - i) for i in range(eksik, kirmizi + 1))


# Kart 4.5 Alt modeli (İddaa kuralı: sarı 1, kırmızı 2, ikinci sarıdan kırmızı 3). Geçmiş 5 sezonda (13 lig) yalnız o
# sezonun o güne kadarki verisiyle ilk 3 sezonda öğrenildi, son 2 sezonda (7569 maç) sınandı: log-kayıp lig sıklığına
# göre 0.6657 -> 0.6518, kalibrasyon her dilimde ±2 puan; İddaa Alt 1.65 verseydi seçilen 2297 Alt bahsi %69.6 tuttu
# (100 TL'den 115); her kırmızı ikinci sarıdan sayılsa (en kötü durum) yine 115.
# Özellikler: sabit, log(lig kart ort./4.5), iki takımın kart eğilimi, hakem, iki takımın faul eğilimi, |ev-dep ihtimali|,
# 2.5 üst ihtimali - 0.5
KART_NEDEN = {}  # maç no -> kart modelinin gerekçe bileşenleri
# Kırmızı kart (maçta sahadaki 22 oyuncudan en az biri kırmızı görür; İddaa 2_17 "Evet") modeli. 5 sezonda (13 lig) yalnız
# o sezonun o güne kadarki verisiyle ilk 3 sezonda öğrenildi, son 2 sezonda (7569 maç) sınandı: log-kayıp lig
# sıklığına göre 0.4275 -> 0.4252, kalibrasyon ±2 puan (%22 dediğinde %22). İddaa 4.5 verseydi seçilen 564 bahis %24.3
# tuttu (100 TL'den 109); 5.0 verseydi 1157 bahis %23.3 (117). Özellikler: sabit, logit(lig sıklığı), iki takımın
# kırmızı eğilimi, iki takımın kart eğilimi, hakem, faul eğilimi, |ev-dep ihtimali|, 2.5 üst ihtimali - 0.5
KIRMIZI_W = (-0.3036, 0.7839, -0.0473, 0.6947, 0.1249, 0.5341, -0.309, -0.2117)
_KIR_LIG = {}
KIRMIZI_FIRSAT = []   # (ortalama dönüş, maç, İddaa oranı, {tahmin: ihtimal})
KIRMIZI_SECILEN = set()
KIRMIZI_DURUM = {}
KART_W = (0.0977, -2.0315, -1.1799, -0.8932, -1.0118, 0.582, 0.438)
_KART_LIG = {}


def kart_modeli(m, ham):
    """Maçta toplam kartın (İddaa kuralıyla) 4.5 altında kalma ihtimali; ligde en az 60 oynanmış maç gerekir."""
    lig = m["Div"]
    if lig not in _KART_LIG:
        oyn = [r for r in ham.get(lig, []) if None not in (sayi(r.get("HY")), sayi(r.get("AY")), sayi(r.get("HR")), sayi(r.get("AR")))]
        oyn.sort(key=lambda r: tarih(r.get("Date") or "") or date.min)
        n_, top, fn, ftop, takim, tf = 0, 0.0, 0, 0.0, {}, {}
        for r in oyn:
            kart = sayi(r["HY"]) + sayi(r["AY"]) + 2 * (sayi(r["HR"]) + sayi(r["AR"]))
            o_ = kart / max((top + 4.2 * 20) / (n_ + 20), 0.5)
            for t in (r["HomeTeam"], r["AwayTeam"]):
                v = takim.setdefault(t, [0, 0.0]); v[0] += 1; v[1] += o_
            n_ += 1; top += kart
            hf, af = sayi(r.get("HF")), sayi(r.get("AF"))
            if hf is not None and af is not None:
                of = (hf + af) / ((ftop + 22.0 * 15) / (fn + 15))
                for t in (r["HomeTeam"], r["AwayTeam"]):
                    v = tf.setdefault(t, [0, 0.0]); v[0] += 1; v[1] += of
                fn += 1; ftop += hf + af
        _KART_LIG[lig] = (n_, (top + 4.2 * 20) / (n_ + 20), takim, tf, fn)
    n_, lam, takim, tf, fn = _KART_LIG[lig]
    if n_ < 60:
        return None
    eg = lambda d, t: (d.get(t, (0, 0.0))[1] + 6) / (d.get(t, (0, 0.0))[0] + 6)
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    lt = math.log(eg(takim, ev)) + math.log(eg(takim, dep))
    lf = math.log(eg(tf, ev)) + math.log(eg(tf, dep)) if fn >= 20 else 0.0
    lh = math.log(max(0.5, min(2.0, m.get("hakem_carpan", 1.0))))
    denge, pu = 0.25, 0.5
    l_ = piyasa_beklentisi(m) if m.get("oran") else None
    if l_:
        D = skor_dagilimi(l_[0], l_[1], detay_yari_payi_varsayilan(m))
        top_ = sum(D.values()) or 1
        denge = abs(sum(q for sk, q in D.items() if sk[0] > sk[1]) - sum(q for sk, q in D.items() if sk[1] > sk[0])) / top_
        pu = sum(q for sk, q in D.items() if sk[0] + sk[1] > 2.5) / top_
    x = (1.0, math.log(lam) - math.log(4.5), lt, lh, lf, denge, pu - 0.5)
    KART_NEDEN[mac_no(m)] = {"lig": lam, "ev": eg(takim, ev), "dep": eg(takim, dep),
                             "ev_faul": eg(tf, ev) if fn >= 20 else None, "dep_faul": eg(tf, dep) if fn >= 20 else None,
                             "hakem": m.get("hakem"), "hakem_c": m.get("hakem_carpan"), "denge": denge, "pu": pu}
    return 1 / (1 + math.exp(-max(-30, min(30, sum(a * b for a, b in zip(KART_W, x))))))


def kirmizi_modeli(m, ham):
    """(model ihtimali, lig sıklığı): maçta en az bir kırmızı kart; ligde en az 60 oynanmış maç gerekir."""
    lig = m["Div"]
    if lig not in _KART_LIG:
        kart_modeli(m, ham)
    n_, _, takim, tf, fn = _KART_LIG.get(lig, (0, 0, {}, {}, 0))
    if n_ < 60:
        return None
    if lig not in _KIR_LIG:
        n, ra, rt, tak = 0, 0, 0.0, {}
        for r in ham.get(lig, []):
            hr, ar = sayi(r.get("HR")), sayi(r.get("AR"))
            if hr is None or ar is None:
                continue
            n += 1; ra += (hr + ar) > 0; rt += hr + ar
            for t_, kr_ in ((r["HomeTeam"], hr), (r["AwayTeam"], ar)):
                v = tak.setdefault(t_, [0, 0.0]); v[0] += 1; v[1] += kr_
        _KIR_LIG[lig] = (n, ra, rt, tak)
    n, ra, rt, tak = _KIR_LIG[lig]
    if n < 60:
        return None
    lr = (ra + 0.15 * 20) / (n + 20)
    m0 = (rt + 0.08 * 2 * 20) / (2 * (n + 20))
    kt = lambda t_: (tak.get(t_, (0, 0.0))[1] + 15 * m0) / ((tak.get(t_, (0, 0.0))[0] + 15) * m0)
    eg = lambda d, t_: (d.get(t_, (0, 0.0))[1] + 6) / (d.get(t_, (0, 0.0))[0] + 6)
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    lf = math.log(eg(tf, ev)) + math.log(eg(tf, dep)) if fn >= 20 else 0.0
    d_ = KART_NEDEN.get(mac_no(m)) or {}
    x = (1.0, math.log(lr / (1 - lr)), math.log(kt(ev)) + math.log(kt(dep)), math.log(eg(takim, ev)) + math.log(eg(takim, dep)),
         math.log(max(0.5, min(2.0, m.get("hakem_carpan", 1.0)))), lf, d_.get("denge", 0.25), d_.get("pu", 0.5) - 0.5)
    return 1 / (1 + math.exp(-max(-30, min(30, sum(a * b for a, b in zip(KIRMIZI_W, x)))))), lr


def kirmizi_secenekleri_ekle(havuz, ham, simdi, klasor):
    """İddaa kırmızı kart (2_17 Evet) fırsatları: 5 sezonda sınanmış model x İddaa oranı 1.05+ ve ligin sıklığı da
    zarar demiyor (0.95+). Uzun oranlı (yaklaşık 4'te 1 tutar) ama beklenen dönüşü pozitif; asıl yeri sürpriz kupon."""
    KIRMIZI_FIRSAT.clear()
    KIRMIZI_SECILEN.clear()
    _KIR_LIG.clear()
    kayit_ = kirmizi_kaydi(havuz, ham, simdi, klasor)
    if (KIRMIZI_DURUM.get("n", 0) >= 150 and KIRMIZI_DURUM.get("don", 1) < 0.9) or \
            (KIRMIZI_DURUM.get("n", 0) >= 60 and KIRMIZI_DURUM.get("don", 1) < 0.6):
        print(f"Kırmızı kart bahisleri alınmadı: seçilen {KIRMIZI_DURUM['n']} bahis 100 TL'den {100 * KIRMIZI_DURUM['don']:.0f} döndü")
        return havuz
    yeni = []
    for m, sec in havuz:
        ay_ = IDDAA_AYR.get(mac_no(m)) or {}
        o_ = ay_.get("2_17||Evet")
        sec = [s for s in sec if s[0] != KIRMIZI]  # istatistiğe dayalı, oranı tahmini eski seçenek yerine
        if o_ and o_ > 1.01:
            try:
                r_ = kirmizi_modeli(m, ham)
            except Exception:
                r_ = None
            if r_:
                p_m, p_l = r_
                if p_m * o_ >= 1.05 and p_l * o_ >= 0.95:
                    d_ = KART_NEDEN.get(mac_no(m)) or {}
                    neden = (f"İddaa kırmızı kart pazarı (sahadaki 22 oyuncudan biri kırmızı görürse tutar): kırmızı kart "
                             f"modelimiz %{100 * p_m:.0f}, ligin bu sezonki sıklığı %{100 * p_l:.0f}; İddaa oranıyla 100 TL'den "
                             f"ortalama {100 * p_m * o_:.0f} TL. Kart ve faul eğilimi yüksek takımlarda ve dengeli maçta kırmızı "
                             f"artar (5 sezonda sınandı)." + (f" Ligde maç başı {d_['lig']:.1f} kart." if d_.get("lig") else "")
                             + " Yaklaşık 4 maçta 1 tutan uzun oranlı bir bahis.")
                    sec.append((KIRMIZI, o_, p_m, "kart", neden, KART, p_m, False, min(p_m, p_l), min(p_m, p_l)))
                    IDDAA[(mac_no(m), KIRMIZI)] = (o_, ay_.get("2_17||MBS", 1) or 1)
                    KIRMIZI_FIRSAT.append((p_m * o_, m, o_, {"model": p_m, "lig sıklığı": p_l}))
                    KIRMIZI_SECILEN.add(mac_no(m))
                    a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}"
                    if a_ in kayit_ and not kayit_[a_][2]:
                        kayit_[a_][2] = [o_, round(p_m, 4), f"{simdi:%Y-%m-%dT%H:%M}"]
        yeni.append((m, sec))
    KIRMIZI_FIRSAT.sort(key=lambda z: -z[0])
    try:
        (veri_klasoru() / "kirmizi_kayit.json").write_text(json.dumps(kayit_), encoding="utf-8")
    except Exception:
        pass
    print(f"Kırmızı kart: {len(KIRMIZI_FIRSAT)} kârlı İddaa kırmızı kart bahsi seçeneklere eklendi"
          + (": " + ", ".join(f"{m['HomeTeam']}-{m['AwayTeam']} {o_} (%{100 * ps['model']:.0f}, {100 * ev:.0f})"
                              for ev, m, o_, ps in KIRMIZI_FIRSAT[:8]) if KIRMIZI_FIRSAT else ""))
    return yeni


def kirmizi_kaydi(havuz, ham, simdi, klasor):
    """İddaa kırmızı kart oranları ve sistemin seçtikleri; sonuçlanınca seçilenlerin gerçek dönüşü (emniyet)."""
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "kirmizi_kayit.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for m, _ in havuz:
        o_ = (IDDAA_AYR.get(mac_no(m)) or {}).get("2_17||Evet")
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        if o_ and simdi < bas:
            a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}"
            eski_ = kayit.get(a_)
            kayit[a_] = [o_, None, eski_[2] if eski_ else None]  # [son oran, sonuç, seçim: [oran, ihtimal, zaman]]
    gunluk = {}
    for lig, v_ in ham.items():
        for r in v_:
            gunluk[(lig, r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date")))] = r
    for a_, v in kayit.items():
        if v[1] is None:
            g_, lig, ev, dep = a_.split("|")
            r = gunluk.get((lig, ev, dep, tarih(g_)))
            if r and sayi(r.get("HR")) is not None and sayi(r.get("AR")) is not None:
                v[1] = int(sayi(r["HR"]) + sayi(r["AR"]) > 0)
    sec_ = [v for v in kayit.values() if v[1] is not None and v[2]]
    KIRMIZI_DURUM.clear()
    if sec_:
        KIRMIZI_DURUM.update(n=len(sec_), don=statistics.mean(v[2][0] * v[1] for v in sec_),
                             isabet=statistics.mean(v[1] for v in sec_), p=statistics.mean(v[2][1] for v in sec_))
        print(f"Seçilen kırmızı kart bahisleri: {len(sec_)} sonuçlandı; tuttu %{100 * KIRMIZI_DURUM['isabet']:.0f} (beklenen "
              f"%{100 * KIRMIZI_DURUM['p']:.0f}); 100 TL'den {100 * KIRMIZI_DURUM['don']:.0f} TL döndü")
    return kayit


def kart_nedeni(m, taraf):
    """Kart bahsinin kısa gerekçesi: kart modelinin baktığı şeyler (lig, iki takım, faul, hakem, maçın dengesi)."""
    d = KART_NEDEN.get(mac_no(m))
    if not d:
        return ""
    alt_ = taraf == "Alt"
    yon = lambda r: f"%{abs(100 * (r - 1)):.0f} {'altında' if r < 1 else 'üstünde'}"
    v = [f"Ligde maç başı {d['lig']:.1f} kart"]
    for ad, an, fa in ((m["HomeTeam"], "ev", "ev_faul"), (m["AwayTeam"], "dep", "dep_faul")):
        r, f = d[an], d[fa]
        if abs(r - 1) >= 0.05:
            v.append(f"{ad} maçlarında kart lig ortalamasının {yon(r)}"
                     + (f", faul {yon(f)}" if f is not None and abs(f - 1) >= 0.05 else ""))
    if d["hakem"] and d["hakem_c"] and abs(d["hakem_c"] - 1) >= 0.05:
        v.append(f"hakem {d['hakem']} kart eğilimi lig ortalamasının {yon(d['hakem_c'])}")
    elif d["hakem"]:
        v.append(f"hakem {d['hakem']} lig ortalamasında")
    if d["denge"] >= 0.35:
        v.append("güç farkı büyük, tek taraflı maçta kart az çıkar")
    elif d["denge"] <= 0.12:
        v.append("güçler denk, çekişmeli maçta kart artar")
    if d["pu"] >= 0.6:
        v.append("gollü, açık maç bekleniyor (kartı azaltır)")
    elif d["pu"] <= 0.42:
        v.append("az gollü, sıkı maç bekleniyor (kartı artırır)")
    return "; ".join(v) + "."


# İddaa'nın gol modelinin kör noktaları: 5 sezonda (23.076 maç, Pinnacle kapanışına uydurulmuş model) gerçekleşme /
# model oranı; ilk 3 ve son 2 sezonda tutarlı. Geride kalan bastırıyor, önde olan çekiliyor: geri dönüş ve beraberlik
# modelin sandığından sık. (seçenek: İddaa anahtarı, koşul (maç sonu ev, dep, ilk yarı ev, dep), gerçek/model)
KOR_NOKTA = {
    "İY/MS 1/2": ("2_90||1/2", lambda h, a, x, y: x > y and h < a, 1.375),
    "İY/MS 2/1": ("2_90||2/1", lambda h, a, x, y: y > x and h > a, 1.262),
    "İY/MS 1/X": ("2_90||1/0", lambda h, a, x, y: x > y and h == a, 1.136),
    "İY/MS 2/X": ("2_90||2/0", lambda h, a, x, y: y > x and h == a, 1.141),
    "MS X ve 2.5 Üst": ("2_7|2.5|0 ve Üst", lambda h, a, x, y: h == a and h + a > 2, 1.184),
    "MS X ve KG Var": ("2_698||0 ve Var", lambda h, a, x, y: h == a and h > 0, 1.097),
    "Handikap (0:1) X": ("2_100|-1|0", lambda h, a, x, y: h - a == 1, 1.072),
    "Handikap (1:0) X": ("2_100|1|0", lambda h, a, x, y: a - h == 1, 1.048),
    "KG Var ve 2.5 Üst": ("2_700|2.5|Üst ve Var", lambda h, a, x, y: h > 0 and a > 0 and h + a > 2, 1.034),
}


def yeni_bakis_tani(havuz, ham, simdi=None, klasor=None):
    """İddaa'nın bizim kullanmadığımız iki pazarı: (1) 2_49 kart 4.5 alt/üst — bizim sarı kart modelimiz (hakem etkisiyle)
    ne diyor, İddaa ne diyor; sistematik fark (kırmızı kartı 2 sayıyor mu) ve maça özgü fark var mı; (2) 2_69 / 2_72 —
    ev sahibi / deplasman gol yemeden kazanır mı: Pinnacle'a uydurulmuş skor modeliyle eşleşiyor mu."""
    kart, temiz, t699, kor, korner = [], [], [], {}, []
    for m, sec in havuz:
        h_ = IDDAA_HAM.get(mac_no(m))
        if not h_:
            continue
        for an_ in h_:
            if an_.startswith("2_48|") and an_.endswith("|Üst"):
                cz_ = an_.split("|")[1]
                ku_, ka_ = h_.get(an_), h_.get(f"2_48|{cz_}|Alt")
                if ku_ and ka_:
                    try:
                        tk_ = istatistik_tahmini(ham.get(m["Div"], []), m["HomeTeam"], m["AwayTeam"], "HC", "AC", (float(cz_),))
                    except Exception:
                        tk_ = None
                    korner.append((float(cz_), ku_, ka_, arindir([ku_, ka_])[0],
                                   ((tk_[1] if tk_[0].endswith("Üst") else 1 - tk_[1]) if tk_ else None),
                                   KESKIN_P.get((mac_no(m), f"Korner {cz_} Üst")), m))
        ay_k = IDDAA_AYR.get(mac_no(m)) or {}
        o_u, o_a = ay_k.get("2_658|4.5|Üst"), ay_k.get("2_658|4.5|Alt")  # gerçek toplam kart pazarı (ayrıntı)
        if o_u and o_a:
            # eski sarı kart modeli yalnız tanı için; sonuç vermese de maç değerlendirilir (kart fırsatı lig sıklığı,
            # 5 sezonda sınanmış kart modeli ve Pinnacle'dan en az ikisiyle karar verir)
            try:
                t = istatistik_tahmini(ham.get(m["Div"], []), m["HomeTeam"], m["AwayTeam"], "HY", "AY", (4.5,),
                                       m.get("hakem_carpan", 1.0))
            except Exception:
                t = None
            p_biz = (t[1] if t[0].endswith("Üst") else 1 - t[1]) if t else None
            kart.append((p_biz, arindir([o_u, o_a])[0], o_u, o_a, m))
        l_ = piyasa_beklentisi(m) if m.get("oran") else None
        if l_:
            D = skor_dagilimi(l_[0], l_[1], detay_yari_payi_varsayilan(m))
            top_ = sum(D.values()) or 1
            for ad_, (an_, f_, oran_) in KOR_NOKTA.items():
                o_ = h_.get(an_)
                if o_:
                    p_ = sum(q for sk, q in D.items() if f_(*sk)) / top_
                    # D artık kör nokta çarpanlarıyla düzeltilmiş (SKOR_F1/F2): eski seçenek çarpanı ikinci kez uygulanmaz
                    kor.setdefault(ad_, []).append((p_, o_, 1.0, m))
            o699 = {ad_: h_.get(f"2_699||{ad_}") for ad_ in ("1 ve Var", "1 ve Yok", "0 ve Var", "0 ve Yok", "2 ve Var", "2 ve Yok")}
            if all(o699.values()):
                t699.append((D, o699, m))
            tanimlar = {  # aynı Evet/Hayır pazarı için olası tanımlar: hangisi İddaa'nın öbür pazarlarındaki gibi ~0.8 verirse o
                "gol yemeden kazanır": (lambda h, a, x, y: h > 0 and a == 0, lambda h, a, x, y: a > 0 and h == 0),
                "iki yarıyı da kazanır": (lambda h, a, x, y: x > y and h - x > a - y, lambda h, a, x, y: y > x and a - y > h - x),
                "iki yarıda da gol atar": (lambda h, a, x, y: x > 0 and h - x > 0, lambda h, a, x, y: y > 0 and a - y > 0)}
            for tn, (f_ev, f_dep) in tanimlar.items():
                p_ev = sum(q for sk, q in D.items() if f_ev(*sk))
                p_dep = sum(q for sk, q in D.items() if f_dep(*sk))
                for kod_, p_ in (("2_69", p_ev), ("2_72", p_dep)):
                    o_e = h_.get(f"{kod_}||Evet")
                    if o_e:
                        temiz.append((kod_ + " " + tn, p_, 1 / o_e, o_e, m))
    if korner:  # açık arama: İddaa korneri de kart gibi kaba mı fiyatlıyor (lig sıklığı ve takım modeline göre)
        ligk = {}
        for cz_, ku_, ka_, pid_, pm_, pk_, m in korner:
            oyn = [r for r in ham.get(m["Div"], []) if sayi(r.get("HC")) is not None and sayi(r.get("AC")) is not None]
            if len(oyn) < 60:
                continue
            ls_ = sum(sayi(r["HC"]) + sayi(r["AC"]) > cz_ for r in oyn) / len(oyn)
            ligk.setdefault(m["Div"], []).append((pid_, ls_, pm_, pk_, ku_, ka_))
        parca_, tum_ = [], []
        for lig, v_ in sorted(ligk.items(), key=lambda z: -len(z[1])):
            don_ = statistics.mean(max(ls * ku, (1 - ls) * ka) for pid, ls, pm, pk, ku, ka in v_)
            mod_ = [max(pm * ku, (1 - pm) * ka) for pid, ls, pm, pk, ku, ka in v_ if pm is not None]
            tum_ += [(pid, ls, pm, pk, ku, ka) for pid, ls, pm, pk, ku, ka in v_]
            parca_.append(f"{LIGLER.get(lig, lig)}: {len(v_)} çizgi, İddaa Üst %{100 * statistics.mean(x[0] for x in v_):.0f}, "
                          f"lig sıklığı %{100 * statistics.mean(x[1] for x in v_):.0f}; iyi tarafın dönüşü lig sıklığıyla "
                          f"{100 * don_:.0f}" + (f", takım modeliyle {100 * statistics.mean(mod_):.0f}" if mod_ else ""))
        if tum_:
            pm_l = [(pid, pm) for pid, ls, pm, pk, ku, ka in tum_ if pm is not None]
            pk_l = [(pid, pm, pk) for pid, ls, pm, pk, ku, ka in tum_ if pk is not None and pm is not None]
            try:
                r1 = statistics.correlation([a for a, _ in pm_l], [b for _, b in pm_l]) if len(pm_l) >= 10 else float("nan")
            except Exception:
                r1 = float("nan")
            print(f"Açık arama - korner: {len(tum_)} çizgi; İddaa ile takım modeli ilişkisi {r1:.2f}"
                  + (f"; Pinnacle olan {len(pk_l)} çizgide Pinnacle ile İddaa farkı ort. "
                     f"{100 * statistics.mean(abs(a - c) for a, b, c in pk_l):.1f} puan, takım modeli ile Pinnacle farkı "
                     f"{100 * statistics.mean(abs(b - c) for a, b, c in pk_l):.1f} puan" if pk_l else "")
                  + " | " + " | ".join(parca_))
    if kor:  # İddaa'nın gol modelinin kör noktaları: 5 sezonda gerçekleşme / model oranıyla düzeltilmiş dönüş
        print("Kör nokta - İddaa oranları (seçenek: maç, ort. oran, model × oran, düzeltilmiş dönüş ort./en iyi, 1.05 üstü): " + " | ".join(
            f"{ad_}: {len(v_)}, {statistics.mean(o for _, o, _, _ in v_):.2f}, {statistics.mean(p * o for p, o, _, _ in v_):.2f}, "
            f"{statistics.mean(p * o * r for p, o, r, _ in v_):.2f}/{max(p * o * r for p, o, r, _ in v_):.2f}, "
            f"{sum(p * o * r >= 1.05 for p, o, r, _ in v_)}" for ad_, v_ in kor.items()))
    if t699:  # 2_699: 6 seçenek "sonuç ve Var/Yok"; hangi tanım İddaa'nın oranlarıyla örtüşüyor
        snc = lambda p, q: "1" if p > q else "0" if p == q else "2"
        # 19 Ara 2026: 114 maçta ilişki 0.999, fark 0.3 puan -> 2_699 = İlk yarı sonucu ve ilk yarı karşılıklı gol; İddaa
        # bunu gol modeliyle tam fiyatlıyor (100 TL'den ort. 80, en iyi 88): fırsat yok, yalnız izleniyor
        tan = {"İlk yarı sonucu ve ilk yarı karşılıklı gol": lambda h, a, x, y: (snc(x, y), x > 0 and y > 0)}
        for tn, f in tan.items():
            mp, ip, ev_, sec_ev = [], [], [], {}
            for D, o699, m in t699:
                top_ = sum(D.values()) or 1
                pm = {}
                for sk, q in D.items():
                    s_, v_ = f(*sk)
                    a_ = f"{s_} ve {'Var' if v_ else 'Yok'}"
                    pm[a_] = pm.get(a_, 0) + q / top_
                ters = {a_: 1 / o for a_, o in o699.items()}
                tp = sum(ters.values())
                for a_, o in o699.items():
                    mp.append(pm.get(a_, 0)); ip.append(ters[a_] / tp)
                    ev_.append(pm.get(a_, 0) * o)
                    sec_ev.setdefault(a_, []).append(pm.get(a_, 0) * o)
            try:
                r_ = statistics.correlation(mp, ip)
            except Exception:
                r_ = float("nan")
            print(f"Yeni bakış - 2_699 '{tn}': {len(t699)} maç; ilişki {r_:.3f}, ortalama fark "
                  f"{100 * statistics.mean(abs(a - b) for a, b in zip(mp, ip)):.1f} puan; model × İddaa oranı ort. {statistics.mean(ev_):.2f}"
                  f" (seçeneğe göre: " + ", ".join(f"{a_} {statistics.mean(v_):.2f}/en iyi {max(v_):.2f}" for a_, v_ in sec_ev.items()) + ")")
    pk = [(PINN_KART[(mac_no(m), 4.5)], b, ou, oa, m) for a, b, ou, oa, m in kart if (mac_no(m), 4.5) in PINN_KART]
    if pk:
        print(f"Yeni bakış - İddaa kart 4.5 ile Pinnacle kart 4.5: {len(pk)} maç; İddaa 'Üst' ihtimali Pinnacle'dan ortalama "
              f"{100 * statistics.mean(b - a for a, b, *_ in pk):+.1f} puan farklı (sapma {100 * statistics.pstdev([b - a for a, b, *_ in pk]):.1f}); "
              f"Pinnacle'a göre en iyi tarafın beklenen dönüşü ort. {statistics.mean(max(a * ou, (1 - a) * oa) for a, b, ou, oa, m in pk):.2f}, "
              f"en iyi {max(max(a * ou, (1 - a) * oa) for a, b, ou, oa, m in pk):.2f}")
    if kart:  # lige göre: İddaa'nın ima ettiği 'Üst' ile bu sezonun gerçek sıklığı (İddaa kuralı: sarı 1, kırmızı 2)
        ligler_ = {}
        for p_biz, p_id, ou, oa, m in kart:
            ligler_.setdefault(m["Div"], []).append((p_id, PINN_KART.get((mac_no(m), 4.5)), ou, oa))
        parca_ = []
        for lig, v_ in sorted(ligler_.items(), key=lambda z: -len(z[1])):
            oyn = [r for r in ham.get(lig, []) if None not in (sayi(r.get("HY")), sayi(r.get("AY")), sayi(r.get("HR")), sayi(r.get("AR")))]
            if len(oyn) < 30:
                parca_.append(f"{lig}: İddaa ort. %{100 * statistics.mean(x[0] for x in v_):.0f} ({len(v_)} maç), sezon verisi yok")
                continue
            ust_ = sum(_kart_ust(sayi(r["HY"]) + sayi(r["AY"]) + 2 * (sayi(r["HR"]) + sayi(r["AR"])), sayi(r["HR"]) + sayi(r["AR"]))
                       for r in oyn) / len(oyn)
            ort_ = statistics.mean(sayi(r["HY"]) + sayi(r["AY"]) + 2 * (sayi(r["HR"]) + sayi(r["AR"])) for r in oyn)
            pin_ = [x[1] for x in v_ if x[1] is not None]
            alt_don = statistics.mean((1 - ust_) * x[3] for x in v_)
            parca_.append(f"{lig}: İddaa 'Üst' ort. %{100 * statistics.mean(x[0] for x in v_):.0f} ({len(v_)} maç)"
                          + (f", Pinnacle %{100 * statistics.mean(pin_):.0f}" if pin_ else "")
                          + f", bu sezon gerçekte %{100 * ust_:.0f} ({len(oyn)} maç, maç başı {ort_:.1f} kart);"
                          f" lig sıklığıyla Alt 100 TL'den {100 * alt_don:.0f} TL")
        print("Yeni bakış - kart 4.5 lige göre: " + " | ".join(parca_))
    KART_FIRSAT.clear()
    _KART_LIG.clear()
    KART_NEDEN.clear()
    lig_siklik = {}  # lig -> (İddaa kuralıyla 4.5 üstü sıklığı, yalnız sarıyla 4.5 üstü sıklığı, maç)
    for lig in {m["Div"] for *_, m in kart}:
        oyn = [r for r in ham.get(lig, []) if None not in (sayi(r.get("HY")), sayi(r.get("AY")), sayi(r.get("HR")), sayi(r.get("AR")))]
        if len(oyn) >= 60:
            # İddaa kuralıyla 4.5 üstü sıklığı; 5 sezonda doğrulanan biçimde 20 maçlık ön değerle küçültülür
            ust_say = sum(_kart_ust(sayi(r["HY"]) + sayi(r["AY"]) + 2 * (sayi(r["HR"]) + sayi(r["AR"])), sayi(r["HR"]) + sayi(r["AR"]))
                          for r in oyn)
            lig_siklik[lig] = ((ust_say + 0.42 * 20) / (len(oyn) + 20),
                               sum(sayi(r["HY"]) + sayi(r["AY"]) > 4.5 for r in oyn) / len(oyn), len(oyn))
    for p_biz, p_id, ou, oa, m in kart:
        tahmin = {}
        if (mac_no(m), 4.5) in PINN_KART:
            tahmin["Pinnacle"] = PINN_KART[(mac_no(m), 4.5)]
        if m["Div"] in lig_siklik:
            ls = lig_siklik[m["Div"]]
            tahmin["lig sıklığı"] = ls[0]
        try:
            p_alt_ = kart_modeli(m, ham)
        except Exception as e:
            p_alt_ = None
            print(f"Kart modeli hesaplanamadı ({m['HomeTeam']}-{m['AwayTeam']}): {type(e).__name__}: {e}")
        if p_alt_ is not None:
            tahmin["kart modeli"] = 1 - p_alt_  # takım, hakem, faul eğilimi ve maç dengesi; 5 sezonda sınandı
        if len(tahmin) < 2 or "Pinnacle" not in tahmin:
            # en az iki tahmin aynı yönü göstermeli ve biri Pinnacle olmalı. Kupon geçmişi (21.12): Pinnacle olmadan
            # yalnız bizim veriye dayanan “lig sıklığı” ve “kart modeli” Alt'ı %70 gösterdi, bacakların yarısı bile
            # tutmadı. Bizim kart verimiz İddaa'nın saydığı kartlardan azını içeriyor (İddaa'nın kart kaydında Alt
            # 100 TL'den 31 döndü); bağımsız ve keskin bir piyasa onaylamadan kart “fırsatı” sayılmaz.
            continue
        for taraf, o_ in (("Alt", oa), ("Üst", ou)):
            ps = {a_: (1 - v_ if taraf == "Alt" else v_) for a_, v_ in tahmin.items()}
            en_kotu = min(p_ * o_ for p_ in ps.values())
            ortalama = sum(p_ * o_ for p_ in ps.values()) / len(ps)
            # kullanıcının kuralı: genel olarak iyi getiri (tahminlerin ortalamasıyla 100 TL'den 105+) ve hiçbir tahmin
            # zarar demiyor (en kötüsü 100+)
            if ortalama >= 1.05 and en_kotu >= 1.0:
                KART_FIRSAT.append((ortalama, m, taraf, o_, ps, p_id))
    KART_FIRSAT.sort(key=lambda z: -z[0])
    if kart and simdi is not None:
        kart_kaydi(kart, ham, simdi, klasor,
                   {mac_no(m): (taraf, o_, sum(ps.values()) / len(ps)) for ev, m, taraf, o_, ps, _ in KART_FIRSAT})
    if lig_siklik:
        print("Yeni bakış - kart fırsatı (ortalama 105+, hiçbiri zarar demiyor): " + "; ".join(
            f"{m['HomeTeam']}-{m['AwayTeam']} {taraf} {o_:.2f} ortalama {100 * ev:.0f} TL ("
            + ", ".join(f"{a_} %{100 * p_:.0f}" for a_, p_ in ps.items()) + ")" for ev, m, taraf, o_, ps, _ in KART_FIRSAT[:12])
              + f" | toplam {len(KART_FIRSAT)}")
    kart_t = [z for z in kart if z[0] is not None]
    ligsiz = Counter(LIGLER.get(m["Div"], m["Div"]) for p_biz, p_id, ou, oa, m in kart if m["Div"] not in lig_siklik)
    if kart:
        print(f"Kart kapsamı: İddaa kart oranı olan {len(kart)} maç; ligin kart verisi olan {len(kart) - sum(ligsiz.values())}; "
              f"fırsat {len(KART_FIRSAT)}" + (f"; kart verisi olmayan ligler: {dict(ligsiz.most_common(8))}" if ligsiz else ""))
    if kart_t:
        kart = kart_t
        fark = [b - a for a, b, *_ in kart]
        ev_ = [max(a * ou, (1 - a) * oa) for a, b, ou, oa, m in kart]
        en = sorted(kart, key=lambda z: -max(z[0] * z[2], (1 - z[0]) * z[3]))[:4]
        print(f"Yeni bakış - İddaa kart 4.5 (2_49): {len(kart)} maç; İddaa'nın 'Üst' ihtimali bizim sarı kart modelimizden "
              f"ortalama {100 * statistics.mean(fark):+.1f} puan farklı (sapma {100 * statistics.pstdev(fark):.1f}); bizim "
              f"modele göre en iyi tarafın beklenen dönüşü ort. {statistics.mean(ev_):.2f}, 1 üstü {sum(e >= 1 for e in ev_)}; "
              "en iyiler: " + "; ".join(f"{m['HomeTeam']}-{m['AwayTeam']} biz %{100 * a:.0f} İddaa %{100 * b:.0f} "
                                         f"(Ü {ou:.2f} / A {oa:.2f}, hakem çarpanı {m.get('hakem_carpan', 1.0):.2f})"
                                         for a, b, ou, oa, m in en))
    if temiz:
        for kod_ in sorted({z[0] for z in temiz}):
            v_ = [(p, q, o) for k_, p, q, o, m in temiz if k_ == kod_]
            if len(v_) >= 10:
                print(f"Yeni bakış - {kod_}: {len(v_)} maç; model ihtimali ort. %{100 * statistics.mean(p for p, _, _ in v_):.1f}, "
                      f"İddaa ham ihtimali ort. %{100 * statistics.mean(q for _, q, _ in v_):.0f}, ilişki "
                      f"{statistics.correlation([p for p, _, _ in v_], [q for _, q, _ in v_]):.2f}; model × İddaa oranı ort. "
                      f"{statistics.mean(p * o for p, _, o in v_):.2f}, en iyi {max(p * o for p, _, o in v_):.2f}")


ZAMANLAMA = {}  # İddaa oranlarının ilk görülen → maç öncesi son kayması (ne zaman oynamalı)


def iddaa_deger(havuz, ham, klasor, simdi):
    """İddaa'nın her bahsinde beklenen dönüş: yabancı sitelerin payı ayıklanmış ihtimali × İddaa oranı (1 = başa baş,
    0.85 = 100 TL'de ortalama 15 TL kayıp). Günlük özet bahis türüne ve ihtimal dilimine göre yazılır; her bahis maç
    başlayana kadar güncellenerek kaydedilir, sonuçlandıkça gerçek dönüş ölçülür (İddaa karnesi). Böylece İddaa'nın
    hangi bahislerde en az kaybettirdiği tahminle değil gerçek sonuçla görülür."""
    IDDAA_DEGER.clear()
    ZAMANLAMA.clear()
    satir, turev, korner_ = [], [], []
    for m, sec in havuz:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        for s in sec:
            x = IDDAA.get((mac_no(m), s[0]))
            if not x or not 1.05 <= x[0] <= 15:
                continue
            if s[5] in (3, 4):  # korner / kart: yalnız Pinnacle'ın kendi oranı varsa ölçülür
                kp_ = KESKIN_P.get((mac_no(m), s[0]))
                if kp_ is not None:
                    korner_.append((m, s, x[0], x[1], kp_ * x[0], bas))
                continue
            if s[7]:  # İddaa'nın birleşik bahisleri: ihtimal bizim skor modelimizden (Pinnacle'a uydurulmuş)
                if s[5] in (0, 1, 2):
                    turev.append((m, s, x[0], x[1], s[2] * x[0], bas))
                continue
            if len(s) < 10 or not s[9]:
                continue
            satir.append((m, s, x[0], x[1], s[9] * x[0], bas))
    if korner_:
        kk_ = sorted(korner_, key=lambda z: -z[4])
        print(f"İddaa korner (Pinnacle korner ihtimaline göre): {len(korner_)} bahis, ortalama "
              f"{statistics.mean(z[4] for z in korner_):.3f}; en iyiler: " + "; ".join(
                  f"{m['HomeTeam']}-{m['AwayTeam']} {s[0]} İddaa {o:.2f} p%{100 * KESKIN_P[(mac_no(m), s[0])]:.0f} → {ev:.2f}"
                  for m, s, o, mbs, ev, _ in kk_[:5]))
    if turev:  # özgün sınama: İddaa birleşik bahisleri bağımsızlık varsayımıyla mı fiyatlıyor?
        ev_t = sorted(turev, key=lambda z: -z[4])
        g_ = {}
        for m, s, o, mbs, ev, _ in turev:
            g_.setdefault(re.sub(r"[\d.]+|\b(1|X|2)\b", "#", s[0]), []).append(ev)
        print(f"İddaa birleşik bahisleri (skor modeline göre): {len(turev)} bahis, ortalama {statistics.mean(z[4] for z in turev):.3f}; "
              f"en iyiler: " + "; ".join(f"{m['HomeTeam']}-{m['AwayTeam']} {s[0]} İddaa {o:.2f} p%{100 * s[2]:.0f} → {ev:.2f}"
                                         for m, s, o, mbs, ev, _ in ev_t[:5])
              + " | türe göre: " + ", ".join(f"{a} {statistics.mean(v):.2f} ({len(v)})" for a, v in
                                             sorted(g_.items(), key=lambda z: -statistics.mean(z[1]))[:8] if len(v) >= 10))
    try:
        yeni_bakis_tani(havuz, ham, simdi, klasor)
    except Exception as h:
        print(f"Yeni bakış tanısı yapılamadı: {type(h).__name__}: {h}")
    populer = ("galatasaray", "fenerbahce", "besiktas", "trabzonspor")
    pt = {"popüler takım lehine": [], "popülerin rakibi lehine": []}
    for m, s, o, mbs, ev, _ in satir:
        if s[5] != 0:
            continue
        p_ = [any(w in ad_anahtari(m[t_]) for w in populer) for t_ in ("HomeTeam", "AwayTeam")]
        y_ = bahis_tarafi(s[0])
        if sum(p_) == 1 and y_ is not None:
            pt["popüler takım lehine" if p_[y_] else "popülerin rakibi lehine"].append(ev)
    if any(pt.values()):
        print("İddaa popüler takım farkı (beklenen dönüş): " + ", ".join(
            f"{a} {statistics.mean(v):.3f} ({len(v)})" for a, v in pt.items() if v))
    if satir:
        def ozet(anahtar):
            g = {}
            for m, s, o, mbs, ev, _ in satir:
                g.setdefault(anahtar(m, s), []).append(ev)
            return ", ".join(f"{a} {statistics.mean(v):.2f} ({len(v)})" for a, v in
                             sorted(g.items(), key=lambda z: -statistics.mean(z[1])) if len(v) >= 15)
        evs = [z[4] for z in satir]
        print(f"İddaa beklenen dönüş (piyasa ihtimali × İddaa oranı; 1 başa baş): {len(evs)} bahis, ortalama "
              f"{statistics.mean(evs):.3f}, en iyi {max(evs):.3f}; 1'in üstünde {sum(e >= 1 for e in evs)}, 0.95 üstünde "
              f"{sum(e >= 0.95 for e in evs)}. İhtimal dilimine göre: {ozet(lambda m, s: _p_dilimi(s[9]))}. "
              f"Bahis türüne göre: {ozet(lambda m, s: bahis_ailesi(s[0]))}")
        lige_ = {}
        for m, s, o, mbs, ev, _ in satir:
            lige_.setdefault(m["Div"], []).append(ev)
        print("Açık arama - İddaa teklileri lige göre (piyasa ihtimali × İddaa oranı; bahis, ort., en iyi, 1 üstü): " + ", ".join(
            f"{LIGLER.get(l_, l_)} {len(v_)}/{statistics.mean(v_):.3f}/{max(v_):.3f}/{sum(x >= 1 for x in v_)}"
            for l_, v_ in sorted(lige_.items(), key=lambda z: -statistics.mean(z[1])) if len(v_) >= 20))
        IDDAA_DILIM.clear()
        for m, s, o, mbs, ev, _ in satir:
            IDDAA_DILIM.setdefault(_p_dilimi(s[9]), []).append(ev)
        for a_ in list(IDDAA_DILIM):
            IDDAA_DILIM[a_] = (len(IDDAA_DILIM[a_]), statistics.mean(IDDAA_DILIM[a_]))
        en_iyi = sorted((z for z in satir if z[1][9] >= 0.5 and z[2] >= 1.25), key=lambda z: -z[4])[:40]
        IDDAA_DEGER.extend((ev, m, s[0], o, s[9]) for m, s, o, mbs, ev, _ in en_iyi)
    dosya = (Path(tempfile.gettempdir()) if klasor else veri_klasoru()) / "iddaa_kayit.json"
    try:
        kayit = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        kayit = {}
    for m, s, o, mbs, ev, bas in satir + turev:  # birleşik bahisler de: hangi İddaa pazarının gerçekte az kaybettirdiği ölçülsün
        if simdi >= bas:
            continue  # maç başladıktan sonra yazılan oran sayılmaz
        a_ = f"{m['Date']}|{m['Div']}|{m['HomeTeam']}|{m['AwayTeam']}|{s[0]}"
        eski_ = kayit.get(a_)
        # 5. alan: İddaa'da ilk görülen oran (sonradan İddaa oranının kayması bir şey söylüyor mu, ölçmek için)
        ilk_ = (eski_[4] if len(eski_) > 4 else eski_[0]) if eski_ else round(o, 2)
        zaman_ = (eski_[5] if len(eski_) > 5 else None) if eski_ else f"{simdi:%Y-%m-%dT%H:%M}"
        kayit[a_] = [round(o, 2), round(s[9] if len(s) > 9 and s[9] and not s[7] else s[2], 4), mbs, None, ilk_, zaman_]
    sinir = simdi.date() - timedelta(days=120)
    kayit = {a: v for a, v in kayit.items() if (tarih(a.split("|")[0]) or simdi.date()) >= sinir}
    gunluk = {}
    for a, v in kayit.items():
        if v[3] is not None:
            continue
        gun, lig, ev_, dep_, bahis = a.split("|", 4)
        if lig not in gunluk:
            gunluk[lig] = {(r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date"))): r for r in ham.get(lig, [])
                           if sayi(r.get("FTHG")) is not None}
        r = gunluk[lig].get((ev_, dep_, tarih(gun)))
        if r:
            sonuc = bahis_sonucu(bahis, r)
            v[3] = None if sonuc is None else int(bool(sonuc))
    # zamanlama: İddaa oranı ilk görüldüğü andan maç başlayana kadar nasıl kaydı (dünden önceki maçlar, son oran kesin).
    # İddaa ilk anda cömert göründüğü bahislerin oranını sonradan düşürüyorsa erken oynamak kazandırır.
    kay_ = [(a, v) for a, v in kayit.items() if len(v) > 4 and v[4] and v[0] and (tarih(a.split("|")[0]) or simdi.date()) < simdi.date()]
    if kay_:
        deg_ = [(a, v) for a, v in kay_ if v[1] * v[4] >= 0.92]
        ZAMANLAMA.update(n=len(kay_), degisen=sum(abs(v[0] - v[4]) >= 0.01 for _, v in kay_) / len(kay_),
                         ort=statistics.mean(v[0] / v[4] for _, v in kay_),
                         degerli=(len(deg_), statistics.mean(v[1] * v[4] for _, v in deg_) if deg_ else 0,
                                  statistics.mean(v[1] * v[0] for _, v in deg_) if deg_ else 0))
        aile_ = {}
        for a, v in kay_:
            aile_.setdefault(bahis_ailesi(a.split("|", 4)[4]), []).append(v[0] / v[4])
        print(f"İddaa oran kayması (ilk görülen → maç öncesi son, {len(kay_)} bahis): %{100 * ZAMANLAMA['degisen']:.0f}'i değişti, "
              f"ortalama {100 * (ZAMANLAMA['ort'] - 1):+.1f}%; ilk anda değerli görünenler ({len(deg_)}): 100 TL'den ilk oranla "
              f"{100 * ZAMANLAMA['degerli'][1]:.1f}, son oranla {100 * ZAMANLAMA['degerli'][2]:.1f}; türe göre: "
              + ", ".join(f"{a_} {100 * (statistics.mean(v_) - 1):+.1f}% ({len(v_)})" for a_, v_ in aile_.items() if len(v_) >= 30)
              + (f"; kart Alt: {ZAMANLAMA['kart'][0]} maç, {ZAMANLAMA['kart'][2]} değişti, ortalama {100 * (ZAMANLAMA['kart'][1] - 1):+.1f}%"
                 if "kart" in ZAMANLAMA else ""))
    IDDAA_KARNE.clear()
    gunler_ = sorted({tarih(a.split("|")[0]) for a in kayit} - {None})
    print(f"İddaa kaydı: {len(kayit)} bahis, {len({a.rsplit('|', 1)[0] for a in kayit})} maç"
          + (f", {gunler_[0]:%d.%m}–{gunler_[-1]:%d.%m}" if gunler_ else "")
          + f"; sonuçlanan {sum(v[3] is not None for v in kayit.values())}")
    for a, v in kayit.items():
        o, p, mbs, sonuc = v[:4]
        if sonuc is None:
            continue
        lig_, bahis = a.split("|")[1], a.split("|", 4)[4]
        for an in ("genel", "aile:" + bahis_ailesi(bahis), "p:" + _p_dilimi(p), "lig:" + LIGLER.get(lig_, lig_),
                   "aile-lig:" + bahis_ailesi(bahis) + " / " + LIGLER.get(lig_, lig_)):
            n, t, e, don, edon = IDDAA_KARNE.get(an, (0, 0, 0.0, 0.0, 0.0))
            IDDAA_KARNE[an] = (n + 1, t + sonuc, e + p, don + o * sonuc, edon + o * p)
    try:
        dosya.write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass
    try:
        IDDAA_AD_DUZ.clear()
        c_, sin_ = iddaa_ad_kalibrasyonu(kayit)
        if sin_:
            n_e, n_t, kaz_, kap_, z_a = sin_
            if z_a >= 1.64:
                IDDAA_AD_DUZ.update(c_)
            dus_ = sorted(c_.items(), key=lambda z: z[1])
            print(f"İddaa bahis adı kalibrasyonu: eski {n_e} bahiste öğrenildi, sonraki {n_t} bahiste ({kap_} tanesi öğrenilen "
                  f"adlardan) sınandı: log-kayıp kazancı binde {kaz_:+.2f} → "
                  + ("uygulanıyor" if z_a >= 1.64 else f"uygulanmıyor (sınamada kanıtlanmadı, z {z_a:+.1f})")
                  + f"; {len(c_)} bahis adı; gerçekte oranından sık gelenler: "
                  + ", ".join(f"{a_} x{v_:.2f}" for a_, v_ in dus_[::-1][:8]) + "; seyrek gelenler: "
                  + ", ".join(f"{a_} x{v_:.2f}" for a_, v_ in dus_[:8]))
    except Exception as h:
        print(f"İddaa bahis adı kalibrasyonu yapılamadı: {type(h).__name__}: {h}")
    try:
        # İddaa'nın gol pazarı fiyatı da skor modelimizin eski kör noktalarını taşıyor mu: modelin fazla gördüğü (R < 1)
        # ve az gördüğü (R > 1) seçeneklerde İddaa'nın payı ayıklanmış ihtimali gerçeğe göre nasıl?
        kn_ = {"fazla": [0, 0, 0.0, 0.0], "az": [0, 0, 0.0, 0.0]}
        for a, v in kayit.items():
            r_ = SKOR_R.get(a.split("|", 4)[4])
            if r_ and v[3] is not None and v[1]:
                x_ = kn_["az" if r_ > 1 else "fazla"]
                x_[0] += 1; x_[1] += v[3]; x_[2] += v[1]; x_[3] += v[1] * r_
        # bağımsız sınama: çarpanlar yalnız arşivden (İddaa kaydını hiç görmedi); İddaa'nın fiyatına uygulanınca kayıtlı
        # bahislerde log-kayıp azalıyorsa piyasa ihtimaline de uygulanır (SKOR_R_PIYASA)
        l0_ = l1_ = 0.0
        n_r, frk_ = 0, []
        for a, v in kayit.items():
            r_ = SKOR_R.get(a.split("|", 4)[4])
            if r_ and v[3] is not None and v[1]:
                p0_ = min(0.97, max(0.03, v[1]))
                p1_ = min(0.97, max(0.03, v[1] * r_))
                l0_ -= math.log(p0_ if v[3] else 1 - p0_)
                l1_ -= math.log(p1_ if v[3] else 1 - p1_)
                frk_.append((a.rsplit("|", 1)[0], math.log((p1_ if v[3] else 1 - p1_) / (p0_ if v[3] else 1 - p0_))))
                n_r += 1
        # 22.12 denetimi: kazancın artı olması yetmez, tesadüf olmadığı da görülmeli (maç bazında z >= 1.64)
        z_r = kumeli_z(frk_)
        SKOR_R_PIYASA[0] = n_r >= 300 and z_r >= 1.64
        if n_r:
            print(f"Skor kör noktası İddaa fiyatında ({n_r} sonuçlanan bahis, çarpanlar yalnız arşivden): log-kayıp kazancı "
                  f"binde {1000 * (l0_ - l1_) / n_r:+.2f} (z {z_r:+.1f}, gereken +1.64) → piyasa ihtimaline "
                  + ("uygulanıyor" if SKOR_R_PIYASA[0] else "uygulanmıyor"))
        if kn_["az"][0] + kn_["fazla"][0]:
            print("İddaa'da skor modeli kör noktası (sonuçlanan bahis, tutan, İddaa ihtimaliyle beklenen, kör nokta "
                  "düzeltmesiyle beklenen): " + "; ".join(f"modelin {k_} gördüğü {x_[0]}: {x_[1]} / {x_[2]:.1f} / {x_[3]:.1f}"
                                                          for k_, x_ in kn_.items()))
    except Exception as h:
        print(f"İddaa kör nokta sınaması yapılamadı: {type(h).__name__}: {h}")
    try:
        kupon_geriye_sinama(kayit)
    except Exception as h:
        print(f"Geriye dönük kupon sınaması yapılamadı: {type(h).__name__}: {h}")
    n_ = IDDAA_KARNE.get("genel", (0,))[0]
    if n_:
        n, t, e, don, edon = IDDAA_KARNE["genel"]
        print(f"İddaa karnesi: {n} sonuçlanan bahis; tutan %{100 * t / n:.1f} (piyasa %{100 * e / n:.1f} bekliyordu); "
              f"100 TL'den dönen {100 * don / n:.0f} TL (beklenen {100 * edon / n:.0f} TL)")
        # tanı (21.12): piyasa ihtimali hangi dilimde, hangi türde, hangi ligde gerçeği tutturamıyor?
        def _z(n, t, e):
            return (t - e) / math.sqrt(max(1.0, e * (1 - e / n)))
        for on_ in ("p:", "aile:", "lig:"):
            v_ = [(k[len(on_):], x) for k, x in IDDAA_KARNE.items() if k.startswith(on_) and x[0] >= 60]
            print(f"Piyasa kalibrasyonu ({on_.rstrip(':')}): " + "; ".join(
                f"{a_} {n_}: tuttu %{100 * t_ / n_:.1f}, piyasa %{100 * e_ / n_:.1f} (z {_z(n_, t_, e_):+.1f})"
                for a_, (n_, t_, e_, _, _) in sorted(v_, key=lambda z: -z[1][0])[:14]))
        # pazar × lig: kart pazarındaki gibi İddaa'nın bir ligi yanlış fiyatladığı yer var mı (gerçek dönüş beklenenden
        # anlamlı ölçüde yüksekse yazılır; çok sayıda grup bakıldığı için eşik sıkı: en az 100 bahis ve z >= 3)
        bulgu = []
        for an, (n, t, e, don, edon) in IDDAA_KARNE.items():
            if an.startswith("aile-lig:") and n >= 100:
                ort = don / n
                kare = sum((v[0] * v[3]) ** 2 for a, v in kayit.items() if v[3] is not None
                           and "aile-lig:" + bahis_ailesi(a.split("|", 4)[4]) + " / " + LIGLER.get(a.split("|")[1], a.split("|")[1]) == an) / n
                sap = math.sqrt(max(1e-9, kare - ort ** 2) / n)
                if (ort - edon / n) / sap >= 3:
                    bulgu.append(f"{an[9:]}: {n} bahis, 100 TL'den {100 * ort:.0f} (beklenen {100 * edon / n:.0f})")
        print("İddaa pazar × lig taraması: " + ("; ".join(bulgu) if bulgu else "beklenenden anlamlı yüksek dönen grup yok"))


def iddaa_karnesi_html():
    """İddaa karnesi: kaydedilen İddaa bahislerinin gerçek dönüşü (bahis türüne ve ihtimal dilimine göre)."""
    if IDDAA_KARNE.get("genel", (0,))[0] < 100:
        return ""

    def satirlar(on):
        v = sorted(((a[len(on):], x) for a, x in IDDAA_KARNE.items() if a.startswith(on) and x[0] >= 30),
                   key=lambda z: -z[1][3] / z[1][0])
        return "".join(f"<li>{html.escape(a)}: {x[0]} bahis, %{100 * x[1] / x[0]:.0f} tuttu, 100 TL'den "
                       f"{100 * x[3] / x[0]:.0f} TL döndü</li>" for a, x in v)
    n, t, e, don, edon = IDDAA_KARNE["genel"]
    return (f"<div class='karne'><p><b>İddaa karnesi</b> (İddaa'daki bütün bahislerin gerçek sonucu, {n} bahis)</p>"
            f"<ul><li>100 TL'den ortalama <b>{100 * don / n:.0f} TL</b> döndü (beklenen {100 * edon / n:.0f})</li>"
            + satirlar("p:") + satirlar("aile:") + satirlar("lig:") + "</ul><p>Her bahis İddaa oranıyla ve maç başlamadan önceki son "
            "haliyle kaydedilir. Hangi bahis türünde ve ihtimal diliminde İddaa'nın en az kaybettirdiği burada "
            "gerçek sonuçla görülür.</p></div>")



def iddaa_kuponu(havuz):
    """Toplam İDDAA oranı en az 5, 3-5 maç; MBS kuralına uyar; her bahis %50+ tutar. İddaa'nın kestiği pay pazara
    göre değişiyor (ana pazarlarda ~%21, handikap ve birleşik bahislerde %27-31): günün tipik payından 2 puandan
    fazla pay kesilen pazarlar bu kupona alınmaz. Kalanlar arasında aynı toplam oranda en yüksek tutma ihtimali,
    İddaa'da en az beklenen kayıp demektir."""
    en = None
    for n in (3, 4, 5):
        h = []
        for m, sec in havuz:
            v = [(s[0], IDDAA[(mac_no(m), s[0])][0], s[2], s[3], s[4], s[5], s[6], False)
                 + (tuple(s[8:10]) if len(s) > 9 else (s[2], s[2]))
                 for s in sec if (mac_no(m), s[0]) in IDDAA and IDDAA[(mac_no(m), s[0])][1] <= n
                 and ((iddaa_pay_farki(s[0]) or 0) <= 0.02 or s[2] * IDDAA[(mac_no(m), s[0])][0] >= 1.02)]
            if v:
                h.append((m, v))
        if len(h) < n:
            continue
        k = kupon_kur(h, 5, 60, 1.2, 4.0, n, n, p_min=0.5, deger=True)
        if k and len(k[2]) == n and (not en or k[0] + math.log(k[1]) > en[0] + math.log(en[1])):
            en = k  # aynı kurallarla 100 TL'den en çok geri dönmesi beklenen
    return en


def iddaa_tekleri(havuz, detay, adet=8):
    """İddaa'da tek oynanabilen (MBS 1) bahisler arasında 100 TL'de en çok geri dönmesi beklenenler."""
    e, v = html.escape, []
    for m, sec in havuz:
        for s in sec:
            x = IDDAA.get((mac_no(m), s[0]))
            if (x and x[1] <= 1 and not s[7] and 1.2 <= x[0] <= 4 and not mantik_kontrolu(detay, m, s)[0]
                    and ters_dusmez(detay, m, s[0])):
                ip, kp = IDDAA_P.get((mac_no(m), s[0])), KESKIN_P.get((mac_no(m), s[0]))
                if kp is not None:  # maça yakın keskin oran varsa gerçek ihtimal odur
                    v.append((kp * x[0], m, s, x[0], "keskin"))
                elif ip is not None and abs(ip - s[2]) >= 0.04:
                    continue  # İddaa ile oranlarımız uyuşmuyor: biri eski, değerli sanmak tuzak olabilir
                else:
                    v.append((s[2] * x[0], m, s, x[0], ""))
    if not v and not IDDAA_DEGER:
        return ""
    v.sort(key=lambda a: -a[0])

    def kisa_(m, s):  # kullanıcı isteği (20.12): seçimin yanında kısaca nedeni
        try:
            x_ = sade_gerekce(detay, m, s)
        except Exception:
            x_ = []
        return f"<br><small class='kisa-neden'>{e(x_[0])}</small>" if x_ and not x_[0].startswith("Tutma ihtimali") else ""

    sec_ = {mac_no(m): sec for m, sec in havuz}

    def s_bul(m, ad_, o_, p_):
        return next((x for x in sec_.get(mac_no(m), []) if x[0] == ad_),
                    (ad_, o_, p_, "", "", kategori(ad_), p_, False, p_, p_))

    deger_listesi = en_az_kaybettirenler(havuz, detay, s_bul)
    satir = "".join(
        f"<tr class='bacak'><td>{e(m['Date'])} {e(m['Time'])}<br><small>{e(LIGLER[m['Div']])}</small></td>"
        f"<td>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</td><td class='ad'><b>{e(s[0])}</b>{kisa_(m, s)}</td>"
        f"<td class='oran'>{o:.2f}<br><small>100 TL'den {100 * d:.0f} TL{' · keskin oranla' if k_ else ''}</small></td>"
        f"<td class='risk'>{risk(s[2])}</td></tr>"
        for d, m, s, o, k_ in v[:adet])
    deger = sum(1 for d, *_ in v if d >= 1)
    dilim = [(a_, x) for a_, x in sorted(IDDAA_DILIM.items(), key=lambda z: -z[1][1]) if x[0] >= 15]
    kupon_ = "".join(
        f"<tr class='bacak'><td>{e(m['Date'])} {e(m['Time'])}<br><small>{e(LIGLER[m['Div']])}</small></td>"
        f"<td>{e(m['HomeTeam'])} - {e(m['AwayTeam'])}</td><td class='ad'><b>{e(ad_)}</b>{kisa_(m, s_bul(m, ad_, o_, p_))}</td>"
        f"<td class='oran'>{o_:.2f}<br><small>100 TL'den {100 * d_:.0f} TL</small></td><td class='risk'>{risk(p_)}</td></tr>"
        for d_, m, ad_, o_, p_ in deger_listesi)
    ek_ = ((f"<p><small>İddaa her ihtimalde aynı payı kesmiyor: bugünkü bültende 100 TL'den ortalama dönüş "
            + ", ".join(f"{a_} ihtimallilerde {100 * x[1]:.0f} TL" for a_, x in dilim)
            + ". Düşük ihtimalli (yüksek oranlı) bahisler İddaa'da en çok kaybettirenler; kupon yüksek ihtimalli "
            "bahislerle ve az maçla kurulursa daha az kaybettirir.</small></p>") if len(dilim) >= 3 else "") + (
        "<h3>Kupona en az kaybettiren İddaa bahisleri (en az %50 ihtimalli)</h3><table class='bacaklar'>" + kupon_
        + "</table>" if kupon_ else "")
    return ("<section><h2>İddaa'da tek oynanabilen en az kayıplı bahisler</h2><p><small>Oranın altındaki sayı: bu bahse "
            "100 TL yatırırsan, ihtimaller doğruysa uzun vadede ortalama ne kadar geri döner. 100 TL'nin üstü “değerli” "
            f"demektir. Bugün değerli bahis: {deger}. İddaa ile oranlarımızın uyuşmadığı bahisler listeye alınmadı (biri "
            "eski olabilir); maça yakın keskin oran (Pinnacle) varsa hesap onunla yapıldı.</small></p>"
            "<table class='bacaklar'>" + satir + "</table>" + ek_ + iddaa_pay_tablosu() + "</section>")


def en_az_kaybettirenler(havuz, detay, s_bul, adet=8):
    """“Kupona en az kaybettiren” listesi. Kullanıcı itirazları (21.12): (1) Athletic - Betis'te oran hareketleri “MS1
    oynanmaz” derken bu liste MS1 öneriyordu; (2) 8 bahsin 6'sı Alt; (3) şut, isabetli şut, korner gibi bahisler hiç
    yoktu. Artık: oran hareketinde oynanmaz denen, mantık kontrolüne takılan ya da çizgiye yakın bahis girmez; korner,
    kart ve oyuncu bahisleri de (ihtimal: modelimiz + İddaa oranı; ikisi 15 puandan çok ayrılmıyorsa) aday olur; en çok
    yarısı Alt yönlü, maç başına en çok 2, aynı türden en çok 3 bahis."""
    aday = []
    for ev, m, ad_, o_, p_ in IDDAA_DEGER:
        aday.append((ev, m, s_bul(m, ad_, o_, p_), o_, p_))
    for m, sec in havuz:
        for s in sec:
            x = IDDAA.get((mac_no(m), s[0]))
            if (x and s[3] in ("korner", "oyuncu", "kart", "takım") and len(s) > 9 and s[2] >= 0.5 and 1.25 <= x[0] <= 4
                    and abs(s[8] - s[9]) <= 0.15):
                aday.append((s[2] * x[0], m, s, x[0], s[2]))
    aday.sort(key=lambda z: -z[0])
    sec_, mac_say, tur_say, alt_ = [], Counter(), Counter(), 0
    gordum = set()
    for ev, m, s, o_, p_ in aday:
        a_ = (mac_no(m), s[0])
        if a_ in gordum or a_ in HAREKET_KOTU or kotu_fiyat(m, s):
            continue
        gordum.add(a_)
        try:
            if detay is not None and (mantik_kontrolu(detay, m, s)[0] or not esikten_uzak(detay, m, s)
                                      or not ters_dusmez(detay, m, s[0])):
                continue
        except Exception:
            continue
        if mac_say[mac_no(m)] >= 2:  # aynı maçın bahisleri birlikte tutar/yatar: listeyi tek maça yığmasın
            continue
        sec_.append((ev, m, s[0], o_, p_))
        mac_say[mac_no(m)] += 1
        if len(sec_) == adet:
            break
    if not ARG_KLASOR_TEST():
        print(f"En az kaybettiren listesi ({len(aday)} aday): " + ", ".join(f"{ad_} {o_:.2f}" for _, _, ad_, o_, _ in sec_))
    return sec_


def iddaa_pay_ortalamasi():
    v = [statistics.median(x) for x in IDDAA_PAY.values() if len(x) >= 5]
    return statistics.median(v) if v else None


def iddaa_pay_farki(ad):
    """Bu bahsin İddaa pazarında kesilen payın, günün tipik İddaa payından farkı (0.04 = 4 puan fazla) ya da None."""
    k, ort = _iddaa_secenek(ad), iddaa_pay_ortalamasi()
    if not k or ort is None or len(IDDAA_PAY.get(k[0], [])) < 5:
        return None
    return statistics.median(IDDAA_PAY[k[0]]) - ort


def iddaa_pay_tablosu():
    """İddaa'nın bahis türlerine göre kestiği pay (o gün eşleşen maçlardan): oyuncu payı düşük türü seçebilsin."""
    v = sorted(((statistics.median(x) - 1, IDDAA_PAZAR_AD[k], len(x)) for k, x in IDDAA_PAY.items()
                if len(x) >= 5 and k in IDDAA_PAZAR_AD))
    if not v:
        return ""
    e = html.escape
    return ("<details><summary>İddaa'nın bahis türlerine göre kestiği pay</summary><p><small>Pay ne kadar düşükse "
            "aynı ihtimal için o kadar yüksek oran alırsın. Payı günün tipik payından 3 puan ve daha fazla yüksek olan "
            "türler kuponlarda geri sıraya alınır.</small></p><ul>"
            + "".join(f"<li>{e(ad)}: %{100 * p_:.1f} <small>({n} pazar)</small></li>" for p_, ad, n in v)
            + "</ul></details>")


def iddaa_ozeti(havuz):
    v = [(s[2] * IDDAA[(mac_no(m), s[0])][0]) for m, sec in havuz for s in sec
         if (mac_no(m), s[0]) in IDDAA and not s[7]]
    if len(v) < 20:
        return None
    return sum(v) / len(v), sum(x >= 1 for x in v), len(v)


# ---------- Maç istihbaratı: haber başlıklarından küçük ama önemli bilgiler ----------
ISTIHBARAT = {}   # maç no -> [{"takim": 0/1/None, "tur", "baslik", "adres", "gun", "yeni"}]
YZ_KARAR = {}     # (maç no, bahis adı) -> (karar, gerekçe)
YZ_BULGU = {}     # maç no -> [bulgu sözlükleri], kaynaklar
HABER_TURLERI = (
    # (tür, anahtar kelimeler (aksansız, küçük harf), yön: -1 takım zayıflar, +1 güçlenir, 0 belirsizlik)
    ("sakatlık", ("sakat", "sakatlan", "sakatlig", "forma giyemeyecek", "oynayamayacak", "kadroda yok", "kadroya alinmadi",
                  "injur", "ruled out", "sidelined", "hamstring", "will miss", "set to miss", "out for", "fitness doubt",
                  "doubtful", "knock"), -1),
    ("ceza", ("cezali", "kart cezas", "ceza aldi", "men cezas", "suspend", "suspension", "banned", "ban for"), -1),
    ("dönüş", ("takima dondu", "geri dondu", "iyilesti", "kadroya dondu", "returns", "back in training", "fit again",
               "available again", "back from injury", "return to"), 1),
    ("hoca", ("teknik direktor", "istifa", "gorevden", "kovuldu", "yollari ayrildi", "sacked", "fired", "appointed",
              "new manager", "new head coach", "interim", "caretaker", "parted ways"), 0),
    ("kriz", ("kriz", "maas", "odenmedi", "tepki", "protesto", "huzursuz", "crisis", "unpaid", "protest", "boycott",
              "dressing room", "turmoil", "unrest"), -1),
    ("rotasyon", ("rotasyon", "dinlendir", "yedek agirlikli", "genc oyuncu", "rotation", "rested", "rest players",
                  "changes expected", "second string", "fringe players"), -1),
    ("erteleme", ("ertelen", "iptal edildi", "postpon", "called off", "frozen pitch", "kar yagisi", "waterlogged"), 0),
)


def _sade(x):
    return unicodedata.normalize("NFKD", x.replace("I", "ı").replace("İ", "i").casefold().replace("ı", "i")) \
        .encode("ascii", "ignore").decode()


def haber_indir(mac, klasor, dil="tr"):
    """Google Haberler RSS (ücretsiz, anahtarsız): son 5 günün kadro, sakatlık, ceza, hoca ve kriz başlıkları."""
    ev, dep = mac
    if dil == "tr":
        q = (f"({ev} OR {dep}) (sakat OR cezalı OR eksik OR kadro OR \"ilk 11\" OR \"teknik direktör\" OR kriz OR "
             f"rotasyon) when:5d")
        p = {"q": q, "hl": "tr", "gl": "TR", "ceid": "TR:tr"}
    else:
        q = (f"({ev} OR {dep}) (injury OR suspended OR \"team news\" OR lineup OR sacked OR returns OR rotation) when:5d")
        p = {"q": q, "hl": "en-GB", "gl": "GB", "ceid": "GB:en"}
    if klasor:
        dosya = Path(klasor) / ("haber.xml" if dil == "tr" else "haber_en.xml")
        if not dosya.exists():
            return []
        veri_ = dosya.read_bytes()
    else:
        istek = urllib.request.Request("https://news.google.com/rss/search?" + urllib.parse.urlencode(p),
                                       headers={"User-Agent": "kupon-uygulamasi/1.0"})
        with urllib.request.urlopen(istek, timeout=15) as r:
            veri_ = r.read()
    sonuc = []
    for x in ElementTree.fromstring(veri_).iter("item"):
        baslik, adres = x.findtext("title") or "", x.findtext("link") or ""
        try:
            gun = parsedate_to_datetime(x.findtext("pubDate") or "").astimezone(TR)
        except (TypeError, ValueError):
            continue
        if adres.startswith("https://"):
            sonuc.append((gun, baslik, adres))
    return sorted(sonuc, reverse=True)[:12]


def _takim_gecer(takim, metin):
    return _takim_yeri(takim, metin) is not None


def _takim_yeri(takim, metin):
    """Takım adının başlıktaki yeri (yoksa None)."""
    kelimeler = [w for w in ad_anahtari(takim).split() if len(w) >= 4] or ad_anahtari(takim).split()
    yerler = [x.start() for w in kelimeler for x in [re.search(r"\b" + re.escape(w), metin)] if x]
    return min(yerler) if yerler else None


def _haberin_takimi(m, s):
    """Haberin konusu olan takım: Türkçede “X'te/X'da”, İngilizcede genelde ilk geçen; “X maçı/X game” rakiptir."""
    yer = {i: _takim_yeri(t, s) for i, t in enumerate((m["HomeTeam"], m["AwayTeam"]))}
    yer = {i: y for i, y in yer.items() if y is not None}
    if len(yer) == 1:
        return next(iter(yer))
    if not yer:
        return None
    for i, y in yer.items():
        sonrasi = s[y:y + 40]
        if re.match(r"[\w.]+(\s[\w.]+)?'(da|de|ta|te)\b", sonrasi):
            return i
    for i, y in yer.items():
        sonrasi = s[y:y + 40]
        if re.match(r"[\w.']+(\s[\w.']+)?\s(maci|macinda|karsisinda|game|clash|trip|match|tie|fixture)", sonrasi):
            return 1 - i
    return min(yer, key=yer.get)


def istihbarat_cikar(m, haberler):
    """Başlıkları türlere ayırır, hangi takımla ilgili olduğunu ve oranlardan sonra çıkıp çıkmadığını bulur."""
    try:
        oran_ani = datetime.fromisoformat(m["guncelleme"].replace("Z", "+00:00")).astimezone(TR)
    except (KeyError, ValueError):
        oran_ani = None
    v, gordum = [], set()
    for gun, baslik, adres in haberler:
        s = _sade(baslik)
        if s in gordum:
            continue
        gordum.add(s)
        if not any(_takim_gecer(t, s) for t in (m["HomeTeam"], m["AwayTeam"])):
            continue
        for tur, kelimeler, yon in HABER_TURLERI:
            if any(k in s for k in kelimeler):
                v.append({"takim": _haberin_takimi(m, s), "tur": tur, "yon": yon,
                          "baslik": baslik, "adres": adres, "gun": gun,
                          "yeni": bool(oran_ani and gun > oran_ani)})
                break
    return v


def haberleri_topla(havuz, klasor):
    """Her maç için Türkçe, büyük lig ve Avrupa maçlarında ayrıca İngilizce haber tarar."""
    # önce Süper Lig, 5 büyük lig ve Avrupa kupaları, sonra başlama saati (her maçın istihbaratı için öncelik)
    maclar = list(dict.fromkeys((m["HomeTeam"], m["AwayTeam"]) for m, _ in
                                sorted(havuz, key=lambda x: (x[0]["Div"] not in BUYUK + AVRUPA, baslama_ms(x[0])))))[:40]
    onemli = {(m["HomeTeam"], m["AwayTeam"]) for m, _ in havuz if m["Div"] in BUYUK + AVRUPA}
    isler_ = [(mac, "tr") for mac in maclar] + [(mac, "en") for mac in maclar if mac in onemli]
    with ThreadPoolExecutor(6) as is_havuzu:
        isler = {k: is_havuzu.submit(haber_indir, k[0], klasor, k[1]) for k in isler_}
    hata = None
    for (mac, dil), is_ in isler.items():
        try:
            HABERLER.setdefault(mac, []).extend(is_.result())
        except Exception as h:
            hata = h
    if hata and not HABERLER and not klasor:
        UYARILAR.append(f"Haber başlıkları alınamadı: {hata}")
    for m, _ in havuz:
        ISTIHBARAT[mac_no(m)] = istihbarat_cikar(m, HABERLER.get((m["HomeTeam"], m["AwayTeam"]), []))


def istihbarat_uyarilari(m, s):
    """Bu bahse ters düşen haberler (anahtar kelimeyle bulunduğu için kesin değil: uyarı olarak kullanılır)."""
    taraf = bahis_tarafi(s[0]) if s[5] == 0 else None
    gol_takimi = 0 if s[0].startswith("Ev sahibi ") and s[0].endswith("Üst") else \
        1 if s[0].startswith("Deplasman ") and s[0].endswith("Üst") else None
    takim = (m["HomeTeam"], m["AwayTeam"])
    uyari = []
    for x in ISTIHBARAT.get(mac_no(m), []):
        yeni = " Bu haber oranlar güncellendikten sonra çıktı; oranlara yansımamış olabilir." if x["yeni"] else ""
        if x["tur"] == "erteleme":
            uyari.append(f"Haber: maçın ertelenmesi gündemde: “{x['baslik']}”.")
        elif x["yon"] < 0 and x["takim"] is not None and x["takim"] in (taraf, gol_takimi):
            uyari.append(f"Haber ({x['tur']}): {takim[x['takim']]} aleyhine: “{x['baslik']}”.{yeni}")
    return uyari[:2]


_ETKI_TR = {"ev_zayif": "ev sahibini zayıflatır", "dep_zayif": "deplasmanı zayıflatır", "ev_guclu": "ev sahibini güçlendirir",
            "dep_guclu": "deplasmanı güçlendirir", "gol_artar": "gol artabilir", "gol_azalir": "gol azalabilir"}


def onemli_istihbarat(m, en_fazla=3):
    """Kullanıcı isteği (20.12): her maç için haberlerdeki önemli bilgi, kısa: yapay zekanın haberlerden çıkardığı
    yüksek ve orta güvenli bulgular (eksik, ceza, rotasyon, hoca, kriz, motivasyon...). [(tür, cümle, etki)]"""
    yz = YZ_BULGU.get(mac_no(m))
    v = []
    for b in (yz[0] if yz else []):
        if str(b.get("guven", "")).startswith(("yüksek", "orta")) and b.get("ozet") and b.get("tur") != "diğer":
            v.append((str(b.get("tur", "")), str(b["ozet"]).strip(), _ETKI_TR.get(str(b.get("etki", "")), "")))
    v.sort(key=lambda x: 0 if x[0] in ("sakatlık", "ceza", "rotasyon", "kriz", "hoca") else 1)
    return v[:en_fazla]


def istihbarat_html(m):
    e = html.escape
    v = ISTIHBARAT.get(mac_no(m), [])
    yz = YZ_BULGU.get(mac_no(m))
    if not v and not yz:
        return ""
    takim = (m["HomeTeam"], m["AwayTeam"])
    sinif = {-1: "e-kotu", 1: "e-iyi", 0: "e-orta"}
    satir = "".join(
        f"<p class='yorum'><span class='etiket {sinif[x['yon']]}'>{e(x['tur'])}"
        f"{' · ' + e(takim[x['takim']]) if x['takim'] is not None else ''}</span> "
        f"{'<b>Yeni</b> ' if x['yeni'] else ''}<small>{x['gun']:%d.%m %H:%M}</small> "
        f"<a target='_blank' rel='noopener' href='{e(x['adres'])}'>{e(x['baslik'])}</a></p>" for x in v)
    if yz and not yz[0]:
        satir += "<p class='yorum'><b>Yapay zeka araştırması:</b> bu maç için önemli bir haber bulamadı.</p>"
    elif yz:
        bulgular, kaynaklar = yz
        satir += ("<p class='yorum'><b>Yapay zeka araştırması:</b></p>" + "".join(
            f"<p class='yorum'>• {e(b.get('ozet', ''))} <small>({e(str(b.get('tur', '')))}, güven: "
            f"{e(str(b.get('guven', '')))})</small></p>" for b in bulgular)
            + ("<p class='yorum'><small>Kaynaklar: " + " · ".join(
                f"<a target='_blank' rel='noopener' href='{e(u)}'>{e(b)}</a>" for b, u in kaynaklar) + "</small></p>"
               if kaynaklar else ""))
    yeni = sum(x["yeni"] for x in v)
    return (f"<details><summary>Maç istihbaratı: {len(v)} haber{f', {yeni} yeni' if yeni else ''}"
            f"{' + yapay zeka' if yz else ''}</summary><p class='yorum'><small>Başlıklar anahtar kelimeyle "
            "sınıflandırıldı; “Yeni”, oranlar güncellendikten sonra çıkan haberdir. Okumadan karar verme.</small></p>"
            + satir + "</details>")


def bing_haberleri(sorgu, dil="tr"):
    """Bing Haberler RSS (ücretsiz, anahtarsız): haberin yayıncıdaki asıl adresiyle (Google Haberler bağlantıları
    yönlendirme olduğu için haberin tamamını okumak için bu kullanılır). [(zaman, başlık, adres, özet)]"""
    p = {"q": sorgu, "format": "rss", "setlang": "tr-TR" if dil == "tr" else "en-GB",
         "cc": "TR" if dil == "tr" else "GB"}
    istek = urllib.request.Request("https://www.bing.com/news/search?" + urllib.parse.urlencode(p),
                                   headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi)"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        veri_ = r.read()
    v = []
    for x in ElementTree.fromstring(veri_).iter("item"):
        baslik, adres = x.findtext("title") or "", x.findtext("link") or ""
        gercek = urllib.parse.parse_qs(urllib.parse.urlsplit(adres).query).get("url", [""])[0]
        try:
            gun = parsedate_to_datetime(x.findtext("pubDate") or "").astimezone(TR)
        except (TypeError, ValueError):
            continue
        if gercek.startswith(("https://", "http://")):
            v.append((gun, baslik, gercek, html.unescape(x.findtext("description") or "")))
    return v


_METIN_ONBELLEK = {}
_HABER_KELIME = ("sakat", "ceza", "kadro", "ilk 11", "11'", "forma", "dönüyor", "donuyor", "teknik direktör", "hoca",
                 "antrenman", "eksik", "yok", "kriz", "rotasyon", "dinlen", "injur", "suspend", "doubt", "fitness",
                 "line-up", "lineup", "starting", "manager", "coach", "return", "absent", "miss", "available",
                 "tahmin", "prediction", "predict", "verdict", "tip", "skor", "score")


def haber_metni(adres, takimlar):
    """Haberin tamamı: sayfanın paragrafları (betik, menü, alt bilgi atılır); takımların ya da kadro, sakatlık,
    ceza, hoca kelimelerinin geçtiği paragraflar önce. En fazla 3000 karakter; okunamazsa boş."""
    if adres in _METIN_ONBELLEK:
        return _METIN_ONBELLEK[adres]
    metin = ""
    try:
        istek = urllib.request.Request(adres, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                                       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
                                                       "Accept-Language": "tr,en;q=0.8"})
        with urllib.request.urlopen(istek, timeout=12) as r:
            ham = r.read(1_500_000)
            kod = r.headers.get_content_charset() or ""
        if not kod:
            g = re.search(rb"charset=[\"']?([A-Za-z0-9_-]+)", ham[:4000])
            kod = g[1].decode() if g else "utf-8"
        sayfa = ham.decode(kod, errors="replace")
        metin = sayfa_metni(sayfa, takimlar)
    except Exception:
        metin = ""
    _METIN_ONBELLEK[adres] = metin
    return metin


def sayfa_metni(sayfa, takimlar):
    sayfa = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav|aside|form|figure)[^>]*>.*?</\1>", " ", sayfa)
    govde = max(re.findall(r"(?is)<article[^>]*>(.*?)</article>", sayfa), key=len, default="")
    if len(govde) < 500:
        govde = sayfa
    paragraflar = []
    for x in re.findall(r"(?is)<(?:p|h2|h3|li)[^>]*>(.*?)</(?:p|h2|h3|li)>", govde):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", x))).strip()
        if len(t) >= 40 and t not in paragraflar and not re.search(r"(?i)çerez|cookie|abone ol|subscribe|©", t):
            paragraflar.append(t)
    if sum(len(t) for t in paragraflar) < 200:
        return ""
    if sum(len(t) + 1 for t in paragraflar) <= 3000:
        return "\n".join(paragraflar)
    # uzun sayfada önce takımların ya da kadro/sakatlık/ceza/hoca kelimelerinin geçtiği paragraflar, sıra korunur
    sade_ = [_sade(t) for t in paragraflar]
    onemli = {i for i, d in enumerate(sade_) if any(_takim_gecer(k, d) for k in takimlar)
              or any(w in d for w in _HABER_KELIME)}
    tahmin_ = {i for i, t in enumerate(paragraflar) if _TAHMIN_SOZU.search(t) or _TAHMIN_CUMLE.search(t)}
    secilen, boy = set(), 0
    for i in sorted(range(len(paragraflar)), key=lambda i: (i not in tahmin_, i not in onemli, i)):
        if boy + len(paragraflar[i]) > 3000:
            continue
        secilen.add(i)
        boy += len(paragraflar[i]) + 1
    return "\n".join(paragraflar[i] for i in sorted(secilen))


_TAHMIN_SOZU = re.compile(
    r"(?i)\b(we say|our prediction|predicted score|score prediction|prediction|verdict|skor tahmin\w*|tahminimiz|"
    r"maç tahmini|maç sonucu tahmini)\s*[:\-–]\s*(.{0,60}?)(?<!\d)(\d)\s*[-–]\s*(\d)(?!\d)(.{0,60})")
_TAHMIN_CUMLE = re.compile(r"(?i)\bwe predict an? (\d)-(\d) (home win|away win|draw)")


def skor_tahminleri(m, okunan):
    """Yapay zekadan bağımsız yorumcu tahminleri: haber metnindeki açık skor tahmini (Sports Mole “We say: A 2-1 B”,
    “We predict a 2-1 home win”, “Skor tahmini: 2-1”…) maç sonucu tahminine çevrilir. Toplu tahmin yazılarında
    satırda iki takımın adı da geçmeli; tek maçlık yazıda başlıkta iki takım geçiyorsa adsız skor da alınır."""
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    sonuc, gorulen = [], set()
    for _, baslik, adres, metin in okunan:
        site = _site(adres)
        tek_mac = all(_takim_gecer(t, _sade(baslik)) for t in (ev, dep))
        for satir in [baslik] + (metin or "").split("\n"):
            x, h, a = _TAHMIN_SOZU.search(satir), None, None
            if x:
                once, sonra = _sade(x.group(2)), _sade(x.group(5))
                e_once, d_once = _takim_gecer(ev, once), _takim_gecer(dep, once)
                e_sonra, d_sonra = _takim_gecer(ev, sonra), _takim_gecer(dep, sonra)
                if (e_once or d_once) and (e_sonra or d_sonra):
                    h, a = (int(x.group(3)), int(x.group(4))) if e_once and d_sonra else \
                        (int(x.group(4)), int(x.group(3))) if d_once and e_sonra else (None, None)
                elif tek_mac and not (e_once or d_once or e_sonra or d_sonra):
                    h, a = int(x.group(3)), int(x.group(4))
            elif tek_mac and (y := _TAHMIN_CUMLE.search(satir)):
                b_, k_ = sorted((int(y.group(1)), int(y.group(2))), reverse=True)
                h, a = {"home win": (b_, k_), "away win": (k_, b_), "draw": (b_, b_)}[y.group(3).lower()]
            if h is None or site in gorulen:
                continue
            gorulen.add(site)
            sonuc.append({"bahis": "Maç sonucu 1" if h > a else "Maç sonucu 2" if a > h else "Maç sonucu X",
                          "neden": f"skor tahmini {h}-{a}", "tur": "diğer", "kaynak": [[baslik, adres]]})
            break
    return sonuc


def yorumcu_skorlari_ekle(havuz, tahmin_onb, simdi):
    """Haberlerden okunan skor tahminlerini yorumcu tahminlerine ekler (aynı site aynı bahsi bir kez)."""
    for m, _ in havuz:
        for y in tahmin_onb.get(f"{m['Date']}|{m['HomeTeam']}|{m['AwayTeam']}") or []:
            v = YORUMCU.setdefault(mac_no(m), [])
            site = _site(y["kaynak"][0][1])
            if not any(x["bahis"] == y["bahis"] and x.get("kaynak") and _site(x["kaynak"][0][1]) == site for x in v):
                v.append(dict(y, kaynak=[tuple(x) for x in y["kaynak"]]))


def mac_haberleri(m, en_fazla=6):
    """Bir maç için okunacak haberler: Bing'den yayıncı adresli son haberler (Türkçe; yabancı liglerde İngilizce de),
    başlığında takımlardan biri geçen, son 5 günün. [(zaman, başlık, adres, metin)] — metni okunamayanlar başlıkla."""
    ev, dep = m["HomeTeam"], m["AwayTeam"]
    sinir = datetime.now(TR) - timedelta(days=5)
    adaylar_, gordum = [], set()
    sorgular = [(f"{ev} {dep}", "tr"), (f"{ev} {dep} tahmin", "tr")]
    if m["Div"] not in ("T1", "T2"):
        sorgular += [(f"{ev} {dep} team news", "en"), (f"{ev} vs {dep} prediction", "en")]
    for q, dil in sorgular:
        try:
            for gun, baslik, adres, ozet in bing_haberleri(q, dil):
                if gun < sinir or adres in gordum:
                    continue
                if any(_takim_gecer(t, _sade(baslik + " " + ozet)) for t in (ev, dep)):
                    gordum.add(adres)
                    adaylar_.append((gun, baslik, adres, ozet))
        except Exception:
            continue
    # en yeni haberler; maç önü tahmin yazılarından en fazla 2'si ayrıca (yorumcu tahminleri için)
    tahmin_mi = lambda x: re.search(r"(?i)tahmin|prediction|predict|preview|betting tips|maç önü", x[1] + " " + x[3])
    tahmin = sorted((x for x in adaylar_ if tahmin_mi(x)), reverse=True)[:2]
    adaylar_ = sorted(tahmin + sorted((x for x in adaylar_ if x not in tahmin), reverse=True)[:en_fazla - len(tahmin)],
                      reverse=True)
    with ThreadPoolExecutor(max_workers=6) as ha:
        metinler = list(ha.map(lambda x: haber_metni(x[2], (ev, dep)), adaylar_))
    return [(g, b, a, mt or oz) for (g, b, a, oz), mt in zip(adaylar_, metinler)]


def yz_istihbarat(havuz, anahtar, simdi, sinir=12, ucretsiz=False):
    """Ücretli ve isteğe bağlı: önemli maçları yapay zekaya web aramasıyla araştırtır, bulguları ve bahis kararlarını
    kupon kurulmadan önce sisteme katar. Her maç bir kez, maça 10 saatten az kala sorulur (haberler daha güncel olur);
    günde en fazla `sinir` maç (masrafı sınırlamak için)."""
    dosya = veri_klasoru() / "yz_istihbarat.json"
    try:
        onbellek = json.loads(dosya.read_text(encoding="utf-8"))
    except Exception:
        onbellek = {}
    # önce büyük ligler ve Avrupa; içlerinde önce haberi olan, sonra kupona girmeye en yakın bahsi olan maç
    sira = sorted(havuz, key=lambda x: (x[0]["Div"] not in BUYUK, x[0]["Div"] not in AVRUPA,
                                        -len(ISTIHBARAT.get(mac_no(x[0]), [])),
                                        -max([s[2] for s in x[1] if 1.2 <= s[1] <= 3.5] or [0])))
    bugun_sorulan = sum(1 for k in onbellek if k.startswith(f"{simdi:%Y-%m-%d}|"))
    hata_sayisi, gemini_kapali = 0, False
    tdosya = veri_klasoru() / "skor_tahmin.json"
    try:
        tahmin_onb = json.loads(tdosya.read_text(encoding="utf-8"))
    except Exception:
        tahmin_onb = {}
    for m, sec in sira:
        bas = datetime.strptime(f"{m['Date']} {m['Time']}", "%d/%m/%Y %H:%M").replace(tzinfo=TR)
        eski = [k for k in onbellek if k.endswith(f"|{m['HomeTeam']}|{m['AwayTeam']}|{m['Date']}")]
        anahtar_ = eski[0] if eski else f"{simdi:%Y-%m-%d}|{m['HomeTeam']}|{m['AwayTeam']}|{m['Date']}"
        adaylar_ = sorted({s[0] for s in sec if 1.2 <= s[1] <= 3.5 and onayli(s)},
                          key=lambda a: -max(x[2] for x in sec if x[0] == a))[:8]
        if ucretsiz and anahtar_ not in onbellek:
            if bugun_sorulan >= sinir or bas - simdi > timedelta(hours=10):
                continue
            tk = f"{m['Date']}|{m['HomeTeam']}|{m['AwayTeam']}"
            if gemini_kapali and tk in tahmin_onb:
                continue
            # haberlerin tamamı (Bing'den yayıncı adresli); ayrıca Google Haberler başlıkları
            okunan = mac_haberleri(m)
            tahmin_onb[tk] = skor_tahminleri(m, okunan) or tahmin_onb.get(tk, [])
            if gemini_kapali:
                continue
            g_basliklar = sorted({(g, b, u) for g, b, u in HABERLER.get((m["HomeTeam"], m["AwayTeam"]), [])
                                  if any(_takim_gecer(t, _sade(b)) for t in (m["HomeTeam"], m["AwayTeam"]))},
                                 reverse=True)[:8]
            basliklar = [(g, b, u, mt) for g, b, u, mt in okunan] + [
                (g, b, u, "") for g, b, u in g_basliklar if not any(_sade(b)[:40] == _sade(x[1])[:40] for x in okunan)]
            HABER_SAYAC["metin"] += sum(1 for x in okunan if len(x[3]) >= 200)
            HABER_SAYAC["baslik"] += len(basliklar) - sum(1 for x in okunan if len(x[3]) >= 200)
            if not basliklar:
                continue
            bugun_sorulan += 1
            if True:
                liste = "\n\n".join(f"[{i}] {g:%d.%m %H:%M} {b}" + (f"\n{mt}" if mt else " (yalnız başlık)")
                                     for i, (g, b, _, mt) in enumerate(basliklar, 1))
                soru = (f"{m['Date']} {m['Time']} (Türkiye saati) {m['HomeTeam']} - {m['AwayTeam']} ({LIGLER[m['Div']]}) "
                        "futbol maçı için toplanan son haberler aşağıda: her birinin başlığı ve okunabildiyse metni. "
                        "YALNIZCA bu haberlerde yazanı kullan, tahmin yürütme, haberde olmayan bilgi ekleme; eski sezona "
                        "ya da başka maça ait bilgiyi alma. Sakat/cezalı oyuncu (kim, ne kadar önemli), sakatlıktan dönüş, "
                        "muhtemel 11, teknik direktör değişikliği ya da açıklaması, kulüpte kriz, rotasyon, motivasyon "
                        "bilgilerini çıkar; her bulguda hangi haber(ler)e dayandığını numarasıyla yaz. Sonra şu bahisleri "
                        "değerlendir: " + "; ".join(adaylar_)
                        + ". ÇIKAR kararını yalnızca bir haber bahsi açıkça zayıflatıyorsa ver ve o haberin numarasını "
                        "yaz. Ayrıca haberlerde bir yazarın ya da yorumcunun BU MAÇ için açıkça yazdığı tahminleri çıkar "
                        "(maç önü yorumu, “tahminimiz”, prediction, tip, skor tahmini). Her tahmini şu listedeki en "
                        "yakın bahis adıyla yaz: " + "; ".join(YORUMCU_BAHISLERI) + ". Yalnız skor tahmini verilmişse "
                        "maç sonucuna çevir (2-1 → Maç sonucu 1, 1-1 → Maç sonucu X). Listede karşılığı yoksa alma, "
                        "tahmin yoksa uydurma. Yorumcunun gerekçesini tek cümleyle yaz ve türünü seç: form, eksik, "
                        "motivasyon, tepki (kötü sonuçtan sonra toparlanma beklentisi), ev avantajı, istatistik, "
                        "kadro gücü, taktik, diğer."
                        "\nHaberler:\n" + liste + "\nCevabı YALNIZCA şu JSON biçiminde ver: "
                        '{"bulgular":[{"takim":"ev|dep|ikisi","tur":"sakatlık|ceza|dönüş|hoca|kriz|rotasyon|motivasyon|diğer",'
                        '"etki":"ev_zayif|dep_zayif|ev_guclu|dep_guclu|gol_artar|gol_azalir|belirsiz","guven":"yüksek|orta|düşük",'
                        '"ozet":"tek cümle Türkçe","kaynak":[başlık numaraları]}],"kararlar":[{"bahis":"bahis adı aynen",'
                        '"karar":"KALSIN|ÇIKAR|EMİN DEĞİLİM","neden":"kısa Türkçe gerekçe","kaynak":[başlık numaraları]}],'
                        '"yorumcular":[{"bahis":"listeden bahis adı aynen","neden":"tek cümle Türkçe",'
                        '"tur":"form|eksik|motivasyon|tepki|ev avantajı|istatistik|kadro gücü|taktik|diğer",'
                        '"kaynak":[haber numaraları]}]} . '
                        "İlgili bilgi yoksa bulgular ve yorumcular boş liste, kararlar EMİN DEĞİLİM olsun.")
                try:
                    onbellek[anahtar_] = list(yz_sor(anahtar, soru, True)) + [[[b, u] for _, b, u, _ in basliklar]]
                except Exception as h:
                    ayrinti = ""
                    if isinstance(h, urllib.error.HTTPError):
                        try:
                            ayrinti = json.loads(h.read()).get("error", {}).get("message", "")[:160]
                        except Exception:
                            pass
                    hata_sayisi += 1
                    if _GEMINI["kota"] or hata_sayisi >= 3:  # hak bitti ya da servis üst üste yanıt vermedi
                        UYARILAR.append(f"Ücretsiz yapay zeka (Gemini) haberleri okuyamadı: {h} {ayrinti}".strip())
                        print(UYARILAR[-1])
                        gemini_kapali = True
                    continue
                hata_sayisi = 0
        if ucretsiz:
            if anahtar_ not in onbellek:
                continue
            metin, _, liste_ = (list(onbellek[anahtar_]) + [[]])[:3]
            try:
                j = json.loads(metin[metin.index("{"):metin.rindex("}") + 1])
            except (ValueError, TypeError):
                continue
            gecerli = lambda x: [int(i) for i in (x.get("kaynak") or []) if str(i).isdigit() and 1 <= int(i) <= len(liste_)]
            bulgular = [dict(b, kaynak=gecerli(b)) for b in j.get("bulgular") or [] if isinstance(b, dict) and gecerli(b)]
            kaynaklar = [tuple(liste_[i - 1]) for i in sorted({i for b in bulgular for i in b["kaynak"]})][:5]
            YZ_BULGU[mac_no(m)] = (bulgular[:8], kaynaklar)
            YORUMCU[mac_no(m)] = [
                {"bahis": y["bahis"], "neden": str(y.get("neden") or "")[:160],
                 "tur": str(y.get("tur") or "diğer") if str(y.get("tur") or "diğer") in YORUMCU_TURLERI else "diğer",
                 "kaynak": [tuple(liste_[i - 1]) for i in gecerli(y)][:2]}
                for y in j.get("yorumcular") or [] if isinstance(y, dict) and y.get("bahis") in YORUMCU_BAHISLERI
                and gecerli(y)][:6]
            for k in j.get("kararlar") or []:
                if isinstance(k, dict) and k.get("bahis") in adaylar_:
                    karar = str(k.get("karar", "")).upper()
                    if karar.startswith("ÇIKAR") and not gecerli(k):  # dayanağı gösterilmeyen çıkarma kararı geçersiz
                        karar = "EMİN DEĞİLİM"
                    YZ_KARAR[(mac_no(m), k["bahis"])] = (karar, str(k.get("neden", "")))
            continue
        if anahtar_ not in onbellek:
            if bugun_sorulan >= sinir or bas - simdi > timedelta(hours=10):
                continue
            bugun_sorulan += 1
            soru = (f"{m['Date']} {m['Time']} (Türkiye saati) {m['HomeTeam']} - {m['AwayTeam']} ({LIGLER[m['Div']]}) futbol "
                    "maçını web'de araştır: sakat ve cezalı oyuncular, sakatlıktan dönenler, muhtemel ya da açıklanan ilk 11, "
                    "teknik direktör değişikliği ya da açıklamaları, kulüpte kriz, rotasyon ihtimali (önceki/sonraki maç "
                    "yoğunluğu), motivasyon (tur, düşme, derbi), hava ve saha durumu. Yalnızca bulduğun kaynaklarda yazanı kullan. "
                    "Sonra şu bahisleri değerlendir: " + "; ".join(adaylar_) + ". "
                    "Cevabı YALNIZCA şu JSON biçiminde ver, başka metin yazma: "
                    '{"bulgular":[{"takim":"ev|dep|ikisi","tur":"sakatlık|ceza|dönüş|hoca|kriz|rotasyon|motivasyon|hava|diğer",'
                    '"etki":"ev_zayif|dep_zayif|ev_guclu|dep_guclu|gol_artar|gol_azalir|belirsiz","guven":"yüksek|orta|düşük",'
                    '"ozet":"tek cümle Türkçe"}],"kararlar":[{"bahis":"bahis adı aynen","karar":"KALSIN|ÇIKAR|EMİN DEĞİLİM",'
                    '"neden":"kısa Türkçe gerekçe"}]} . Haber bulamazsan bulgular boş liste olsun ve kararlar EMİN DEĞİLİM olsun.')
            try:
                onbellek[anahtar_] = yz_sor(anahtar, soru)
            except Exception as h:
                UYARILAR.append(f"Yapay zeka araştırması yapılamadı: {h}")
                break
        metin, kaynaklar = onbellek[anahtar_]
        try:
            j = json.loads(metin[metin.index("{"):metin.rindex("}") + 1])
        except (ValueError, TypeError):
            continue
        YZ_BULGU[mac_no(m)] = ([b for b in j.get("bulgular") or [] if isinstance(b, dict)][:8], kaynaklar)
        onbellek[anahtar_] = [metin, kaynaklar]
        for k in j.get("kararlar") or []:
            if isinstance(k, dict) and k.get("bahis") in adaylar_:
                YZ_KARAR[(mac_no(m), k["bahis"])] = (str(k.get("karar", "")).upper(), str(k.get("neden", "")))
    if ucretsiz or tahmin_onb:
        yorumcu_skorlari_ekle(havuz, tahmin_onb, simdi)
        try:
            gun_ = f"{simdi - timedelta(days=3):%Y-%m-%d}"
            tdosya.write_text(json.dumps({a: v for a, v in tahmin_onb.items()
                                          if tarih(a.split('|')[0]) and f"{tarih(a.split('|')[0]):%Y-%m-%d}" >= gun_},
                                         ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    try:
        dosya.write_text(json.dumps(onbellek, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def yz_uyarilari(m, s):
    """(çıkar mı, uyarılar): yapay zekanın ÇIKAR kararı ve yüksek güvenli olumsuz bulgular."""
    uyari, cikar = [], False
    k = YZ_KARAR.get((mac_no(m), s[0]))
    if k and k[0].startswith("ÇIKAR"):
        cikar = True
        uyari.append(f"Yapay zeka haber kontrolü ÇIKAR dedi: {k[1]} Bu bahis kuponlara alınmadı.")
    taraf = bahis_tarafi(s[0]) if s[5] == 0 else None
    gol_takimi = 0 if s[0].startswith("Ev sahibi ") and s[0].endswith("Üst") else \
        1 if s[0].startswith("Deplasman ") and s[0].endswith("Üst") else None
    for b in (YZ_BULGU.get(mac_no(m)) or ([], []))[0]:
        etki, guven = str(b.get("etki", "")), str(b.get("guven", ""))
        zayif = {"ev_zayif": 0, "dep_zayif": 1}.get(etki)
        if zayif is not None and zayif in (taraf, gol_takimi):
            if guven.startswith("yüksek"):  # kaynaklı ve güvenli bir eksiklik, bahsin dayandığı takımı zayıflatıyor
                cikar = True
                uyari.insert(0, f"Yapay zeka bulgusu (yüksek güven): {b.get('ozet', '')} Bu bahis kuponlara alınmadı.")
            else:
                uyari.append(f"Yapay zeka bulgusu: {b.get('ozet', '')}")
    return cikar, uyari[:3]


def avrupa_istatistik(bolum, ham):
    """Avrupa kupalarında açık kaynakta yalnızca skor ve gol dakikaları var: takım başına gol istatistikleri."""
    satir = ""
    for m, _ in sorted(bolum, key=lambda a: (a[0]["Time"], a[0]["HomeTeam"])):
        hucre = []
        for takim in (m["HomeTeam"], m["AwayTeam"]):
            ler = [x for x in ham.get(m["Div"], []) if takim in (x["HomeTeam"], x["AwayTeam"])]
            n = len(ler)
            if not n:
                hucre.append(f"{html.escape(takim)}: veri yok")
                continue
            at = ye = u25 = kg = ge = top = 0
            for x in ler:
                h, a = sayi(x["FTHG"]) or 0, sayi(x["FTAG"]) or 0
                a_, y_ = (h, a) if x["HomeTeam"] == takim else (a, h)
                at += a_; ye += y_; u25 += h + a > 2.5; kg += h > 0 and a > 0
                for t in str(x.get("DK") or "").split(","):
                    t = t.split("+")[0].strip()
                    if t.isdigit():
                        top += 1; ge += int(t) > 60
            geç = f", gollerin %{ge * 100 // top}'i 60. dakikadan sonra" if top else ""
            hucre.append(f"{html.escape(takim)} ({n} maç): attığı {at / n:.1f}, yediği {ye / n:.1f}, "
                         f"2.5 üst %{u25 * 100 // n}, karşılıklı gol %{kg * 100 // n}{geç}")
        satir += f"<tr><td>{html.escape(m['Time'])} {html.escape(LIGLER[m['Div']])}</td><td>{hucre[0]}<br>{hucre[1]}</td></tr>"
    return ("<section><h2>Avrupa kupaları: takımların gol istatistikleri (bu sezon)</h2><table>" + satir +
            "</table><p><small>Korner, kart, şut ve ilk yarı verisi açık kaynakta Avrupa kupaları için yok; "
            "bu yüzden bu maçlarda yalnızca oranlardan ve gol verisinden bahis seçilir.</small></p></section>")


def gunluk_kaydet(havuz, kayit, simdi, klasor):
    """Kendi veri arşivimiz: her çalışmada maçların ihtimalleri, İddaa oranları ve seçilen bahisler saklanır.
    Zamanla İddaa'nın piyasadan ne kadar geride kaldığını ve seçimlerimizin kapanışta değer kazanıp kazanmadığını
    ölçmeye yarar (profesyonel bahisçilerin kendi verisini biriktirmesi gibi)."""
    if klasor:
        return
    ana = ("Maç sonucu 1", "Maç sonucu X", "Maç sonucu 2", "2.5 Alt", "2.5 Üst", "Karşılıklı gol Var", "Karşılıklı gol Yok")
    v = {"an": f"{simdi:%Y-%m-%d %H:%M}", "maclar": {}, "secimler": []}
    for m, sec in havuz:
        v["maclar"][mac_no(m)] = {"tarih": m["Date"], "saat": m["Time"], "oran_guncelleme": m.get("guncelleme"),
                                  "bahis": {s[0]: [round(s[2], 4), s[1], IDDAA.get((mac_no(m), s[0]), (None,))[0],
                                                   round(IDDAA_P[(mac_no(m), s[0])], 4) if (mac_no(m), s[0]) in IDDAA_P else None]
                                            for s in sec if s[0] in ana}}
    for baslik, k in kayit:
        v["secimler"].append([baslik, [[mac_no(m), x[0], round(x[2], 4), x[1]] for m, x in k[2]]])
    try:
        dizin = veri_klasoru() / "arsiv"
        dizin.mkdir(exist_ok=True)
        import gzip
        (dizin / f"{simdi:%Y-%m-%d_%H%M}.json.gz").write_bytes(gzip.compress(json.dumps(v, ensure_ascii=False).encode()))
        for eski in sorted(dizin.glob("*.json.gz"))[:-400]:  # yaklaşık 2 aylık
            eski.unlink()
    except Exception:
        pass


def _json_uygun(x, derin=0):
    """Arşive yazılabilir sade hale getirir (tuple -> liste, sayı yuvarlama, tanınmayan -> metin)."""
    if derin > 6:
        return str(x)[:200]
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, (int, str, bool)) or x is None:
        return x
    if isinstance(x, dict):
        return {str(k): _json_uygun(v, derin + 1) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_json_uygun(v, derin + 1) for v in x]
    return str(x)[:200]


MAC_ARSIVI_GUN = 365


def mac_arsivi_kaydet(havuz, detay, ham, kayit, simdi, klasor):
    """Kullanıcı isteği (21.12): "genel olarak maçlarla ilgili her şey kaydedilsin". Kendi maç arşivimiz: her maç için
    gün dosyasında (mac_arsivi/YYYY-MM-DD.json.gz) tek kayıt. Maçtan önce: İddaa'nın bütün oranları (bülten: ilk
    görülen ve son; maç ayrıntısı: son), yabancı sitelerin ve keskin piyasanın oranları, gol beklentileri (oranlardan
    ve modelden), korner/kart/şut beklentileri, hakem ve kart eğilimi, hava, güç puanı, kadro ve eksikler, ilk 11,
    haberler ve yapay zeka bulguları, yorumcuların tahminleri, maçın bağlamı (form, motivasyon, rotasyon), bütün bahis
    seçeneklerimiz (ihtimal, oran, model, piyasa) ve kuponlara giren bahisler. Maçtan sonra: skor, devre, şut, korner,
    kart, faul; canlı nöbetin maç defteri (gol/korner/kart dakikaları, dakika dakika baskı); her seçeneğin sonucu.
    Böylece sistem zamanla kendi verisinden öğrenir; 365 gün tutulur."""
    if klasor:
        return
    import gzip
    dizin = veri_klasoru() / "mac_arsivi"
    dizin.mkdir(exist_ok=True)
    gunler = {}

    def gun_dosyasi(g):
        if g not in gunler:
            try:
                gunler[g] = json.loads(gzip.decompress((dizin / f"{g}.json.gz").read_bytes()))
            except Exception:
                gunler[g] = {}
        return gunler[g]

    secilen = {}
    for baslik, k in kayit:
        for m, x in k[2]:
            secilen.setdefault(mac_no(m), []).append([baslik, x[0], round(x[2], 4), x[1]])
    for m, sec in havuz:
        mn = mac_no(m)
        g = tarih(m["Date"])
        if not g:
            continue
        rec = gun_dosyasi(f"{g:%Y-%m-%d}").setdefault(mn, {"lig": m["Div"], "ev": m["HomeTeam"], "dep": m["AwayTeam"],
                                                            "tarih": m["Date"], "saat": m["Time"],
                                                            "ilk_kayit": f"{simdi:%Y-%m-%d %H:%M}"})
        basladi = baslama_ms(m) / 1000 <= simdi.timestamp()
        if basladi and rec.get("mac_oncesi_son"):
            continue  # maç başladı: maç öncesi bilgisi en son haliyle kaldı
        try:
            ol = IDDAA_OLAY.get(mn)
            parca = {
                "zaman": f"{simdi:%Y-%m-%d %H:%M}",
                "iddaa_olay": ol[0] if ol else None,
                "iddaa_adlar": [ol[1], ol[2]] if ol else None,
                "iddaa_bulten": IDDAA_HAM.get(mn),
                "iddaa_ayrinti": IDDAA_AYR.get(mn),
                "yabanci_oranlar": {"|".join(map(str, k_)): v_ for k_, v_ in (m.get("oran") or {}).items()},
                "acilis_oranlari": {"|".join(map(str, k_)): v_ for k_, v_ in (m.get("acilis") or {}).items()},
                "keskin": {a_: v_ for (mm_, a_), v_ in KESKIN_P.items() if mm_ == mn},
                "gol_oranlardan": (mac_dagilimi(detay, m) or [None])[0],
                "gol_modelden": (detay.beklenti.get((m["Div"], m["HomeTeam"], m["AwayTeam"])) or [None, None])[1],
                "istatistik_beklenti": {f"{a_}|{b_}": [v_[0], v_[1]] for (e_, d_, a_, b_), v_ in STAT_MU.items()
                                        if e_ == m["HomeTeam"] and d_ == m["AwayTeam"]},
                "hakem": m.get("hakem"), "hakem_carpan": m.get("hakem_carpan"), "hava": m.get("hava"),
                "guc": [ELO.get(m["HomeTeam"]), ELO.get(m["AwayTeam"])],
                "kilit": [KILIT.get((m["Div"], m["HomeTeam"])), KILIT.get((m["Div"], m["AwayTeam"]))],
                "ilk11_iddaa": IDDAA_ILK11.get(mn),
                "haberler": ISTIHBARAT.get(mn), "yz_bulgu": YZ_BULGU.get(mn), "yorumcular": YORUMCU.get(mn),
                "baglam": (detay.baglam.get(mn) or (None, None))[1],
                "secenekler": [[s[0], round(s[1], 3), round(s[2], 4), s[3], s[5], bool(s[7]),
                                round(s[8], 4) if len(s) > 9 else None, round(s[9], 4) if len(s) > 9 and s[9] else None,
                                IDDAA.get((mn, s[0]), (None,))[0]] for s in sec],
                "kuponlarda": secilen.get(mn),
            }
            parca = _json_uygun(parca)
        except Exception as h:
            parca = {"zaman": f"{simdi:%Y-%m-%d %H:%M}", "hata": f"{type(h).__name__}: {str(h)[:150]}"}
        if "mac_oncesi_ilk" not in rec:
            rec["mac_oncesi_ilk"] = {"zaman": parca.get("zaman"), "iddaa_bulten": parca.get("iddaa_bulten"),
                                     "yabanci_oranlar": parca.get("yabanci_oranlar"), "keskin": parca.get("keskin")}
        rec["mac_oncesi_son"] = parca
    # maç sonrası: son 4 günün kayıtları (sonucu henüz yazılmamış olanlar)
    try:
        defter = json.loads((Path.home() / "KuponCanli" / "defter.json").read_text(encoding="utf-8"))
    except Exception:
        defter = {}
    defter_mpi = {str(v.get("mpi")): v for v in defter.values() if v.get("mpi")}
    satir_ = {}
    for lig, v_ in ham.items():
        for r in v_:
            satir_[(lig, r["HomeTeam"], r["AwayTeam"], tarih(r.get("Date")))] = r
    for i_ in range(4):
        g = simdi.date() - timedelta(days=i_)
        gd = gun_dosyasi(f"{g:%Y-%m-%d}")
        for mn, rec in gd.items():
            r = satir_.get((rec["lig"], rec["ev"], rec["dep"], tarih(rec["tarih"])))
            if r and sayi(r.get("FTHG")) is not None and not rec.get("mac_sonu"):
                rec["mac_sonu"] = _json_uygun({k: r.get(k) for k in r if k not in ("HomeTeam", "AwayTeam", "Div")})
                rec["sonuclar"] = {s[0]: bahis_sonucu(s[0], r) for s in ((rec.get("mac_oncesi_son") or {}).get("secenekler")
                                                                          or []) if s}
            ol_ = (rec.get("mac_oncesi_son") or {}).get("iddaa_olay")
            if ol_ and str(ol_) in defter_mpi and defter_mpi[str(ol_)].get("bitti") and not rec.get("canli_defter"):
                dv = defter_mpi[str(ol_)]
                rec["canli_defter"] = {"olaylar": dv.get("o"), "baski": dv.get("baski"), "bastan": dv.get("bas")}
    n_ = 0
    for g, gd in gunler.items():
        if not gd:
            continue
        try:
            (dizin / f"{g}.json.gz").write_bytes(gzip.compress(json.dumps(gd, ensure_ascii=False,
                                                                           separators=(",", ":")).encode()))
            n_ += 1
        except Exception as h:
            print(f"Maç arşivi yazılamadı ({g}): {h}")
    sinir = f"{simdi.date() - timedelta(days=MAC_ARSIVI_GUN):%Y-%m-%d}"
    for f in dizin.glob("*.json.gz"):
        if f.name[:10] < sinir:
            f.unlink()
    toplam = sum(f.stat().st_size for f in dizin.glob("*.json.gz"))
    bugun_ = gunler.get(f"{simdi.date():%Y-%m-%d}") or {}
    print(f"Maç arşivi: {len(havuz)} maç güncellendi ({n_} gün dosyası); arşivde {len(list(dizin.glob('*.json.gz')))} gün, "
          f"{toplam / 1e6:.1f} MB; bugünkü dosyada {len(bugun_)} maç, sonucu yazılan "
          f"{sum(1 for x in bugun_.values() if x.get('mac_sonu'))}, canlı defteri eklenen "
          f"{sum(1 for x in bugun_.values() if x.get('canli_defter'))}")


def tutarlilik_denetimi(kayit, detay):
    """Kullanıcı isteği (21.12): "sistemin içinde hata, eksik, anlam karmaşası var mı bak". Her çalışmada kuponlardaki
    her bacak sayfanın başka yerlerinde söylenenle karşılaştırılır: kendi görüşüm "oynamam" mı diyor, oran hareketleri
    "oynanmaz" mı diyor, mantık kontrolüne mi takılıyor, çizgiye mi yakın, aynı maçta başka kupondaki bahisle ters mi."""
    sorun = Counter()
    ornek = {}
    gorulen = {}
    for baslik, k in kayit:
        for m, s in (k[2] if k else []):
            a_ = (mac_no(m), s[0])
            neden = []
            try:
                if benim_gorusum(detay, m, s)[0] == "kotu":
                    neden.append(("görüşüm 'oynamam'", f"görüşüm 'oynamam' diyor"))
            except Exception:
                pass
            if a_ in HAREKET_KOTU:
                neden.append(("oran hareketi 'oynanmaz'", "oran hareketi 'oynanmaz'"))
            try:
                if mantik_kontrolu(detay, m, s)[0]:
                    neden.append(("mantık kontrolüne takılan", "mantık kontrolüne takılıyor"))
                if not esikten_uzak(detay, m, s):
                    neden.append(("çizgiye yakın", "çizgiye yakın"))
            except Exception:
                pass
            for b_, (bas2, ad2) in gorulen.items():
                if b_[0] == mac_no(m) and ad2 != s[0] and celisir(detay, m, s[0], ad2):
                    neden.append(("başka kupondaki bahisle ters", f"'{bas2}' kuponundaki {ad2} ile ters"))
            gorulen[(mac_no(m), baslik, s[0])] = (baslik.split(":")[0].split("(")[0].strip(), s[0])
            for k_, n_ in neden:
                sorun[k_] += 1
                ornek.setdefault(k_, f"{n_}: {baslik.split(':')[0].split('(')[0].strip()} · {m['HomeTeam']} - {m['AwayTeam']} · {s[0]}")
    toplam = sum(len(k[2]) for _, k in kayit if k)
    print(f"Tutarlılık denetimi: kuponlardaki {toplam} bacakta " + (", ".join(f"{k} {n}" for k, n in sorun.items())
                                                                     or "çelişki yok")
          + ("; örnekler: " + " | ".join(ornek.values()) if ornek else ""))
    return sorun


def calistir(a):
    kurulum = ""
    if not a.oto and not a.acma:
        # tıklanınca hemen bir şey görünsün
        kaydet_ve_ac(Path(tempfile.gettempdir()) / "kupon-bekle.html",
                     f"<meta charset='utf-8'><style>{STIL}</style><h1>Kupon</h1><p>Kuponlar hazırlanıyor...</p>"
                     "<p>İlk çalıştırma 1-2 dakika sürebilir. "
                     "Bitince kupon sayfası ayrıca açılacak; bir sorun olursa hata sayfası gelecek.</p>", True)
    if os.name == "nt" and not a.oto and not a.acma:
        try:
            kurulum = f"Otomatik yenileme açık. Klasör: {kur()}"
        except Exception as h:
            UYARILAR.append(f"Otomatik çalışma ayarlanamadı: {h}")
    simdi = datetime.now(TR)
    ARG_KLASOR[:] = [a.klasor] if a.klasor else []
    bugun = date.fromisoformat(a.tarih) if a.tarih else simdi.date()
    esik = datetime(bugun.year, bugun.month, bugun.day, tzinfo=TR) if a.tarih else simdi
    y = bugun.year if bugun.month >= 7 else bugun.year - 1
    kod = f"{y % 100:02d}{(y + 1) % 100:02d}"
    deneme = 10 if a.oto else 2
    gelecek, hatalar = [], []
    with ThreadPoolExecutor(6) as havuzcu:
        isler = {lig: havuzcu.submit(fikstur, lig, kod, a.klasor, esik, deneme) for lig in LIGLER}
    for lig, is_ in isler.items():
        try:
            gelecek += is_.result()
        except urllib.error.HTTPError as h:
            if h.code != 404:  # 404: bu lig için oran dosyası yok
                hatalar.append(f"{LIGLER[lig]} atlandı: {h}")
        except FileNotFoundError:
            pass
        except Exception as h:
            hatalar.append(f"{LIGLER[lig]} atlandı: {h}")
    if not gelecek and hatalar:
        raise RuntimeError(hatalar[0])
    UYARILAR.extend(hatalar)
    # Yalnızca tek bir günün maçları: ilk maç günü (bugün). O gün 4'ten az maç varsa ertesi gün de eklenir.
    gunler = sorted({tarih(m["Date"]) for m in gelecek})
    secili = gunler[:1]
    while len(gunler) > len(secili) and sum(1 for m in gelecek if tarih(m["Date"]) in secili) < 4:
        secili = gunler[:len(secili) + 1]
    if gelecek:
        gelecek = [m for m in gelecek if tarih(m["Date"]) in secili]
        gun_yazisi = " ve ".join(f"{g:%d.%m.%Y}" for g in secili)
        if bugun not in secili:
            UYARILAR.append(f"Bugün ({bugun:%d.%m.%Y}) kupon kurulacak maç yok; ilk maç günü olan {gun_yazisi} gösteriliyor.")
        elif len(secili) > 1:
            UYARILAR.append(f"Bugün çok az maç var; kuponlar {gun_yazisi} maçlarından kuruldu.")
    if gelecek:
        son = max(datetime.fromisoformat(m["guncelleme"].replace("Z", "+00:00")) for m in gelecek)
        if not a.tarih and simdi - son > timedelta(days=3):
            UYARILAR.append(f"Dikkat: oranlar {son.astimezone(TR):%d.%m.%Y} tarihinden beri güncellenmemiş.")
    stats, detay, ham = {}, Detay(), {}
    FIKSTUR_ADLARI.update(t for m in gelecek for t in (m["HomeTeam"], m["AwayTeam"]))
    for lig in dict.fromkeys(m["Div"] for m in gelecek):
        try:
            maclar = sonuclar(lig, kod, a.klasor, 3)
            if lig in UNDERSTAT_LIG:
                try:
                    XG[lig] = understat_ekle(lig, maclar, kod, a.klasor)
                except Exception as h:
                    XG["not"] = (XG["not"] + f" {lig}: {str(h)[:80]}").strip()
            if lig in AVRUPA:
                try:
                    maclar = uefa_verisi_ekle(lig, maclar, kod, a.klasor, simdi)
                except Exception as h:
                    UEFA_BILGI.setdefault(lig, {"hata": []})["hata"].append(str(h)[:120])
            stats[lig] = istatistik(maclar)
            detay.ekle(lig, maclar)
            detay.skor_ekle(lig, maclar)
            ham[lig] = maclar
            if lig in ("D1", "D2"):
                golcu_ekle(detay, lig, kod, a.klasor)
        except Exception as h:
            UYARILAR.append(f"{LIGLER[lig]} atlandı: {h}")
    takvim, yurtici, ham_ek = {}, {}, {}
    try:
        takvim, yurtici, ham_ek = takvim_kur(gelecek, ham, kod, a.klasor)
    except Exception as h:
        UYARILAR.append(f"Kupa ve Avrupa maç takvimi alınamadı, yorgunluk/rotasyon yorumu yapılmadı: {h}")
    for lig_, maclar_ in ham_ek.items():
        if lig_ in UNDERSTAT_LIG and lig_ not in XG:
            try:
                XG[lig_] = understat_ekle(lig_, maclar_, kod, a.klasor)
            except Exception as h:
                XG["not"] = (XG["not"] + f" {lig_}: {str(h)[:80]}").strip()
    try:
        xs = xg_sinamasi([m_ for l_, m_ in list(ham.items()) + list(ham_ek.items()) if l_ in UNDERSTAT_LIG])
        print("Gol beklentisi (xG, Understat): " + ", ".join(f"{LIGLER[l_]} {n_} maç" for l_, n_ in XG.items()
                                                             if l_ in LIGLER and isinstance(n_, int)) + (f"; {XG['not']}" if XG["not"] else "")
              + (f" ({XG['teshis']})" if XG.get("teshis") else "")
              + (f". Sınama ({xs[1]} maç, maçın golünü önceki maçlardan tahmin, ortalama kare hata): "
                 + ", ".join(f"{a_} {b_:.2f}" for a_, b_ in xs[0].items())
                 + (" → yorumda ve kontrollerde xG kullanılıyor" if XG["gecerli"] else " → xG kullanılmıyor")
                 if xs else ". Sınama için yeterli maç yok, xG kullanılmıyor"))
    except Exception as h:
        print(f"Gol beklentisi sınaması yapılamadı: {h}")
    if stats.get("E0"):
        try:
            detay.fpl(a.klasor)
        except Exception as h:
            UYARILAR.append(f"Premier League sakat listesi alınamadı, sakatlıklar hesaba katılmadı: {h}")
    diger = [m for m in gelecek if m["Div"] in ("SP1", "I1", "D1", "F1")]
    if diger:
        anahtar = "test" if a.klasor else sakat_anahtari(not a.oto and not a.acma)
        if anahtar:
            detay.bbs(diger, anahtar, a.klasor)
            if not a.klasor:
                n_ = sum(1 for k in detay.kadro if k[0] in ("SP1", "I1", "D1", "F1"))
                hata_ = [x for x in UYARILAR if "Sakat servis" in x]
                print(f"Sakat listesi (BBS): {n_} takımın listesi alındı" + (f"; {hata_[0][:150]}" if hata_ else ""))
    try:
        bul_, eks_ = avrupa_sakatlari(detay, gelecek, yurtici, a.klasor, not a.oto and not a.acma)
        if not a.klasor and any(m["Div"] in AVRUPA for m in gelecek):
            hata_ = [x for x in UYARILAR if "Sakat servis" in x]
            print(f"Avrupa takımlarının sakat listesi (İngiliz takımları resmi FPL'den, İspanya, İtalya, Almanya, Fransa "
                  f"takımları BBS'den; diğer ülkeler için ücretsiz kaynak yok): {len(bul_)} takım"
                  + (f" ({', '.join(bul_)})" if bul_ else "") + (f"; bulunamayan: {', '.join(eks_)}" if eks_ else "")
                  + (f"; {hata_[0][:150]}" if hata_ else ""))
    except Exception as h:
        UYARILAR.append(f"Avrupa takımlarının sakat listesi alınamadı: {h}")
    ucretli = "test" if a.klasor else api_anahtari(False)
    if ucretli and (not a.klasor or (Path(a.klasor) / "api_injuries.json").exists()):
        detay.apisports(gelecek, ucretli, a.klasor)
    try:  # kilit oyuncular (5 büyük lig + Süper Lig): son lig maçının kadrosu, kartlar, açıklanan ilk 11
        n_ = kilit_oyuncular(gelecek, detay, simdi, a.klasor)
        if not a.klasor:
            print(f"Kilit oyuncu (ESPN): {n_} takımda kilit eksik; " + ", ".join(
                f"{l} {b['eslesen']}/{b['mac']} maç eşlendi, {b['takim']} takım, {b['eksik']} eksik"
                for l, b in KILIT_BILGI["lig"].items())
                  + (f"; istek {KILIT_BILGI['istek'][0]}, hatalı {KILIT_BILGI['istek'][1]}" if KILIT_BILGI.get("istek") else "")
                  + (f"; eksikler: " + " | ".join(
                      f"{t}: " + ", ".join(f"{x[0]} ({x[1]}, {_kisa_neden(x[2])})" for x in v['eksik'][:4])
                      + f" → gol x{v['etki'][0]:.3f}, yenen x{v['etki'][1]:.3f}"
                      for (l, t), v in list(KILIT.items()) if v["eksik"])[:2500] if any(v["eksik"] for v in KILIT.values()) else "")
                  + (f"; sorun: {' | '.join(KILIT_BILGI['hata'][:4])}" if KILIT_BILGI["hata"] else ""))
    except Exception as h:
        print(f"Kilit oyuncu bilgisi alınamadı: {type(h).__name__}: {h}")
    if not a.klasor and any(m["Div"] in XG_LIGLER.values() for m in gelecek):
        xg_ekle(detay, kod)
    if not a.klasor:  # hakem, kart tahminine katıldığı için tahminlerden önce
        tff_ekle([(m, []) for m in gelecek], detay)
    try:
        n_ = hakem_ekle(gelecek, ham, kod, a.klasor)
        if not a.klasor:
            sin_ = ", ".join(f"{l} {f / n:+.3f}/maç ({n} maç)" for l, (f, n) in sorted(HAKEM_BILGI["sinama"].items()))
            fd_ = [l for l in FDORG_LIG if any(m["Div"] == l for m in gelecek)]
            print(f"Hakem (Süper Lig dışı): {n_} maçın hakemi bulundu; kaynaklar: "
                  + (", ".join(f"{k} {v} lig" for k, v in HAKEM_BILGI["kaynak"].items()) or "yok")
                  + (f"; football-data.org anahtarı {'var' if HAKEM_BILGI['anahtar'] else 'yok (İspanya, İtalya, Almanya, Fransa hakemleri alınmadı)'}"
                     if fd_ else "")
                  + (f"; sezon içi sınama (hakemli tahmin - lig ortalaması, + iyi): {sin_}" if sin_ else "")
                  + (f"; sorun: {' | '.join(HAKEM_BILGI['hata'][:3])}" if HAKEM_BILGI["hata"] else ""))
        if not a.klasor and fd_anahtari():
            print("football-data.org anahtarı (hakemler): " + fd_denetle(fd_anahtari(), kod, ham))
    except Exception as h:
        UYARILAR.append(f"Diğer liglerin hakem bilgisi alınamadı: {h}")
    try:  # 6 ligde hakemlerin çok sezonluk, takımlara göre düzeltilmiş kart eğilimi
        n_ = hakem_gecmisi_uygula(gelecek, ham, kod, a.klasor)
        if not a.klasor:
            print(f"Hakem geçmişi (6 lig, son 4 sezon + bu sezon): {sum(len(v) for v in HAKEM_TUM.values())} hakem; "
                  + ", ".join(f"{l} {len(v)} hakem" for l, v in HAKEM_TUM.items())
                  + "; eşleşen maç (lig: sezon eşleşen/veri setinde): "
                  + "; ".join(f"{l} " + " ".join(f"{s}:{a_}/{b_}" for s, (a_, b_) in sorted(v.items())) for l, v in HAKEM_GECMIS["lig"].items())
                  + "; sınama (bu sezon, + iyi): " + (", ".join(f"{l} {f / n:+.3f}/maç ({n} maç)" for l, (f, n) in HAKEM_GECMIS["sinama"].items()) or "yok")
                  + f"; yaklaşan maçlardan {n_} tanesinin hakemine eğilim uygulandı"
                  + (f"; sorun: {' | '.join(HAKEM_GECMIS['hata'][:3])}" if HAKEM_GECMIS["hata"] else ""))
    except Exception as h:
        print(f"Hakem geçmişi kurulamadı: {type(h).__name__}: {h}")
    if not a.klasor and any(m["Div"] in AVRUPA for m in gelecek):
        try:
            n_ = uefa_ilk11(gelecek, kod, simdi)
            print(f"UEFA resmi ilk 11: {n_} maçın kadrosu açıklanmış"
                  + (f"; rotasyon: {', '.join(m['HomeTeam'] + ' - ' + m['AwayTeam'] for m in gelecek if m.get('uefa_eksik'))}"
                     if any(m.get("uefa_eksik") for m in gelecek) else ""))
        except Exception as h:
            UYARILAR.append(f"UEFA ilk 11 bilgisi alınamadı: {h}")
    try:
        adlar_ = {t for m in gelecek for t in (m["HomeTeam"], m["AwayTeam"])}
        adlar_ |= {t for lg in AVRUPA for r in ham.get(lg, []) for t in (r["HomeTeam"], r["AwayTeam"])}
        elo_yukle(adlar_, a.klasor, ham, kod,
                  {t for rs in list(ham.values()) + list(ham_ek.values()) for r in rs for t in (r["HomeTeam"], r["AwayTeam"])})
        avr_ = {t for m in gelecek if m["Div"] in AVRUPA for t in (m["HomeTeam"], m["AwayTeam"])}
        if not a.klasor:
            print(f"Güç puanı (Elo, {ELO_BILGI['kaynak'] or 'alınamadı: ' + ELO_BILGI.get('hata', '')[:200]}"
                  f"{'' if not ELO_BILGI.get('hata') or 'kendi' not in ELO_BILGI['kaynak'] else ' [ClubElo kapalı]'} "
                  f"{ELO_BILGI['tarih']}): {len(ELO)} takım; "
                  f"Avrupa maçlarındaki {len(avr_)} takımın {sum(1 for t in avr_ if t in ELO)} tanesi eşlendi"
                  + (f" (eşlenemeyenler: {', '.join(sorted(t for t in avr_ if t not in ELO)[:8])})"
                     if any(t not in ELO for t in avr_) else ""))
    except Exception as h:
        UYARILAR.append(f"Güç puanı (Elo) alınamadı: {h}")
    if not a.klasor and not UEFA_BILGI:  # bugün Avrupa maçı yok: bir maçın alanlarına bak (stadyum konumu, istatistik)
        try:
            gun_ = simdi.date()
            j = json.loads(_hakem_indir(UEFA_LISTE.format(UEFA_KOD["UECL"], 2000 + int(kod[2:]), gun_ - timedelta(days=21),
                                                          gun_, 0).replace("limit=100", "limit=5"), None, ""))
            liste = j if isinstance(j, list) else (j.get("data") or j.get("matches") or [])
            st_ = (liste[0].get("stadium") or {}) if liste else {}
            print(f"UEFA teşhis: {len(liste)} maç; stadyum alanları: {sorted(st_)[:12]}; konum: "
                  f"{(st_.get('geolocation') or {})}; zemin: {[str((x.get('stadium') or {}).get('pitch'))[:60] for x in liste]}")
            bit = [x for x in liste if x.get("status") == "FINISHED"]
            if bit:
                js = json.loads(_hakem_indir(UEFA_ISTAT.format(bit[0]["id"]), None, ""))
                adl_ = sorted({str(s_.get("name")) for t in (js if isinstance(js, list) else [])
                               for s_ in (t.get("statistics") or [])})
                print(f"UEFA istatistik alanları: {len(adl_)} alan; gol beklentisi: "
                      + (", ".join(a_ for a_ in adl_ if re.search("expect|xg|_xg", a_.lower())) or "yok"))
        except Exception as h:
            print(f"UEFA teşhis yapılamadı: {str(h)[:120]}")
    if not a.klasor and UEFA_BILGI:
        print("UEFA resmi verisi: " + "; ".join(
            f"{LIGLER[l]} {v.get('mac', 0)} oynanmış maç, devre skoru {v.get('iy', 0)}, şut/korner/kart {v.get('ist', 0)} "
            f"maçta eklendi, stadyum konumu {v.get('konum', 0)} maçta" + (f" (sorun: {' | '.join(v['hata'][:2])})"
                                                                         if v.get("hata") else "")
            for l, v in UEFA_BILGI.items()))
        adlar_ = sorted({a_ for v in UEFA_BILGI.values() for a_ in v.get("adlar", [])})
        if adlar_:
            print("UEFA istatistik alanları: " + ", ".join(adlar_[:40]))
    try:  # gölge sınamanın sonucu: takımın kendi ilk yarı payı devrede mi (skor dağılımları ondan önce kurulmalı)
        yari_golge_kaydet([], detay, ham, simdi, a.klasor)
    except Exception as h:
        print(f"İlk yarı gölge sınaması okunamadı: {h}")
    if not a.klasor:
        try:
            iddaa_kart_korner(gelecek, ham, simdi)
        except Exception as h:
            print(f"İddaa istatistik servisi okunamadı: {type(h).__name__}: {h}")
    havuz = adaylar(gelecek, stats, detay, ham)
    iddaa_esle(havuz, a.klasor)
    try:
        iddaa_ayrinti_topla(a.klasor)
        if not a.klasor:
            try:
                iddaa_pazar_adlari()
            except Exception as h_:
                print(f"İddaa pazar tablosu alınamadı: {type(h_).__name__}: {h_}")
        iddaa_ayrinti_esle(havuz)
    except Exception as h:
        print(f"İddaa ayrıntısı alınamadı: {type(h).__name__}: {h}")
    try:
        oyuncu_iddaa(havuz, detay, simdi, a.klasor)
    except Exception as h:
        print(f"İddaa oyuncu pazarı karşılaştırılamadı: {type(h).__name__}: {h}")
    if not a.klasor:
        try:
            iddaa_kadrolar(havuz, simdi)
        except Exception as h:
            print(f"İddaa kadro servisi okunamadı: {type(h).__name__}: {h}")
    keskin_ = keskin_anahtari() if not a.klasor else ("test" if (Path(a.klasor) / "keskin_UECL.json").exists() else "")
    if keskin_ and not a.klasor:
        ok, bilgi = keskin_dogrula(keskin_)
        KESKIN_DURUM[:] = [ok, bilgi]
        print(f"Keskin oran anahtarı: {'çalışıyor, bu ay kalan kredi ' + str(bilgi) if ok else 'ÇALIŞMIYOR (' + str(bilgi) + ')'}")
        if not ok:
            UYARILAR.append(f"Keskin oran anahtarı çalışmıyor ({bilgi}); anahtarı kontrol et.")
            keskin_ = ""
    an_ = simdi if not a.tarih else datetime.strptime(f"{a.tarih} 20:30", "%Y-%m-%d %H:%M").replace(tzinfo=TR)
    KESKIN_P.clear()
    KESKIN_KAYNAK.clear()
    try:
        pinnacle_tahtasi(havuz, an_, a.klasor)
    except Exception as h:
        print(f"Pinnacle tahtası okunamadı: {type(h).__name__}: {h}")
    if keskin_:
        keskin_oranlar(havuz, keskin_, an_, a.klasor)
    if KESKIN_P:
        havuz = taze_oranlar(havuz, detay)
        try:
            keskin_kaydet(havuz, ham, simdi if not a.tarih else datetime.strptime(f"{a.tarih} 20:30", "%Y-%m-%d %H:%M").replace(tzinfo=TR), a.klasor)
        except Exception as h:
            print(f"Keskin oran kaydı yapılamadı: {h}")
        print(f"Keskin oran: {len(KESKIN_P)} bahis için maça yakın keskin ihtimal alındı ("
              + ", ".join(f"{a} {n}" for a, n in sorted(__import__('collections').Counter(KESKIN_KAYNAK.values()).items()))
              + ")")
    try:
        yari_golge_kaydet(havuz, detay, ham, an_, a.klasor)
    except Exception as h:
        print(f"İlk yarı gölge kaydı yapılamadı: {h}")
    try:  # İddaa değer ölçümü en güncel ihtimallerle (Pinnacle varsa onunla)
        iddaa_deger(havuz, ham, a.klasor, simdi)
    except Exception as h:
        UYARILAR.append(f"İddaa değer ölçümü yapılamadı: {h}")
    try:  # açık arama: maç ayrıntısındaki ek pazarların kimliği ve ilk değer bakışı
        ayrinti_tani(havuz, ham)
    except Exception as h:
        print(f"Ayrıntı tanısı yapılamadı: {type(h).__name__}: {h}")
    try:  # kârlı İddaa kırmızı kart bahisleri (uzun oranlı; asıl yeri sürpriz kupon)
        havuz = kirmizi_secenekleri_ekle(havuz, ham, simdi, a.klasor)
    except Exception as h:
        print(f"Kırmızı kart seçenekleri eklenemedi: {type(h).__name__}: {h}")
    try:  # düşen/yükselen oran kaydı: sayfadaki hareket sinyallerinin İddaa oranıyla gerçek dönüşü
        hareket_kaydi(havuz, ham, simdi, a.klasor)
    except Exception as h:
        print(f"Oran hareketi kaydı yapılamadı: {type(h).__name__}: {h}")
    try:  # kârlı İddaa kart bahisleri kuponlara girer (kullanıcı kararı)
        havuz = kart_secenekleri_ekle(havuz)
        if not a.klasor:
            try:
                model_pazar_karnesi(ham, simdi)
            except Exception as h_:
                print(f"Model pazarları karnesi yapılamadı: {type(h_).__name__}: {h_}")
        havuz = kart_cizgileri_ekle(havuz)
        try:
            havuz = korner_pazarlari_ekle(havuz, ham)
        except Exception as h_:
            print(f"Korner pazarları eklenemedi: {type(h_).__name__}: {h_}")
        try:
            havuz = takim_istatistik_pazarlari_ekle(havuz, ham)
        except Exception as h_:
            print(f"Takım istatistik pazarları eklenemedi: {type(h_).__name__}: {h_}")
        try:
            havuz = oyuncu_pazarlari_ekle(havuz, ham)
            if not a.klasor:
                adlar_ = sorted({k for v_ in OYUNCU_VERI.values() for p in v_["kadro"][:3] for k in p if p.get(k) is not None})
                print(f"Oyuncu verisi (ESPN): {len(OYUNCU_VERI)} takım; şut sayısı olan oyuncu "
                      f"{sum(1 for v_ in OYUNCU_VERI.values() for p in v_['kadro'] if p.get('sut') is not None)}; "
                      f"ilk 11'i belli takım {sum(1 for v_ in OYUNCU_VERI.values() if len(v_['ilk11']) >= 11)}; "
                      f"oyuncu alanları {adlar_}; {dict(OYUNCU_EK)}")
        except Exception as h_:
            print(f"Oyuncu pazarları eklenemedi: {type(h_).__name__}: {h_}")
        if not a.klasor:
            try:
                model_pazar_kaydet(havuz, simdi)
            except Exception as h_:
                print(f"Model pazarları kaydedilemedi: {type(h_).__name__}: {h_}")
        if KART_FIRSAT:
            print(f"Kart bahsi: {len(KART_FIRSAT)} kârlı İddaa kart bahsi seçeneklere eklendi")
    except Exception as h:
        print(f"Kart bahisleri eklenemedi: {type(h).__name__}: {h}")
    try:  # penaltı pazarı araştırması (bir kez hesaplanır, saklanır) ve bugünkü bülten
        pn_ = penalti_sinama(kod, a.klasor)
        if pn_:
            PENALTI_MODEL.clear()
            PENALTI_MODEL.update(pn_)
            print(f"Penaltı sınaması ({pn_.get('mac')} maç, {pn_.get('sure')} sn; lig: maç, maç başı penaltı golü, penaltı golü "
                  f"olan maç payı): {json.dumps(pn_.get('lig'), ensure_ascii=False)}; log-kayıp tam/yalnız lig "
                  f"{pn_.get('logkayip')}; kutular (verilen-penaltı ihtimali: maç, tahmin, gol ihtimali tahmini, gerçek gol payı): "
                  f"{json.dumps(pn_.get('kutu'), ensure_ascii=False)}; bahisler (Evet: maç, tahmin, penaltı golü payı, "
                  f"oran: [temkinli dönüş, kaçanlar eklenince]; Hayır: maç, penaltı golü olmayan pay, kaçanlar düşülünce, dönüş): "
                  f"{json.dumps(pn_.get('bahis'), ensure_ascii=False)}")
            penalti_tani(havuz)
    except Exception as h:
        print(f"Penaltı sınaması yapılamadı: {type(h).__name__}: {h}")
    try:  # eksik oyuncunun mevkiye göre etkisi (bir kez hesaplanır, saklanır)
        es_ = eksik_sinama(kod, a.klasor)
        if es_:
            EKSIK_ETKI.clear()
            EKSIK_ETKI.update(es_)
            print(f"Eksik oyuncu sınaması ({es_.get('satir')} takım-maç, {es_.get('mac')}/{es_.get('oyun')} maç eşlendi, "
                  f"{es_.get('sure')} sn; sıklık [ilk 11'de yok, kadroda yok]: {json.dumps(es_.get('sik'), ensure_ascii=False)}): "
                  + " | ".join(f"{a_}: " + ", ".join(f"{g_} x{v_[0]} (z {v_[1]})" for g_, v_ in d_.items() if not g_.startswith("_"))
                               + f" [n {d_.get('_n')}, sabit {d_.get('_sabit')}]"
                               for a_, d_ in es_.items() if isinstance(d_, dict) and "_n" in d_))
    except Exception as h:
        print(f"Eksik oyuncu sınaması yapılamadı: {type(h).__name__}: {h}")
    try:
        ps_ = profesyonel_sinama(a.klasor)
        if ps_:
            print(f"Profesyonel sinyal sınaması ({ps_['mac']} maç; ayar {ps_['egitim']}, sınama {ps_['sinama']}): " + "; ".join(
                f"{ad_}: katsayı {v_['b']:+.2f}, eğitimde kazanç {1000 * v_['egitim_kazanc']:+.2f}, sınamada "
                f"{1000 * v_['sinama_kazanc']:+.2f} (binde log-kayıp, t={v_.get('t', 0):+.1f})" for ad_, v_ in ps_["sinyaller"].items()))
            if ps_.get("kor_nokta") or ps_.get("kor_nokta_hata"):
                print(f"Kör nokta sınaması ({ps_.get('kor_nokta_mac')} maç, {ps_.get('kor_nokta_kutu')} kutu; seçenek, maç, model ort. ihtimal, "
                      f"gerçek/model, z, ilk 3 sezon gerçek/model, son 2 sezon gerçek/model): "
                      + json.dumps((ps_.get("kor_nokta") or [])[:45] or ps_.get("kor_nokta_hata"), ensure_ascii=False))
            if ps_.get("hareket") or ps_.get("hareket_hata"):
                print("Oran hareketi sınaması (grup: maç, isabet, ilk ihtimal, kapanış ihtimali, 100 TL'den dönüş Pinnacle ilk "
                      "oranla, Bet365 ilk oranla, kapanış oranıyla; Pinnacle ilk oranla ilk 3 / son 2 sezon): "
                      + json.dumps(ps_.get("hareket") or ps_.get("hareket_hata"), ensure_ascii=False))
                HAREKET_SINAMA.clear()
                HAREKET_SINAMA.update(ps_.get("hareket") or {})
            try:
                tam_skor_tani(havuz, ps_)
            except Exception as h:
                print(f"Tam skor tanısı yapılamadı: {type(h).__name__}: {h}")
            if ps_.get("kirmizi_test"):
                print("Kırmızı kart sınaması: " + json.dumps({a_: v_ for a_, v_ in ps_.items() if a_.startswith("kirmizi")}, ensure_ascii=False))
            if ps_.get("kart_siklik") or ps_.get("kart_hata"):
                print("Kart geçmiş sınaması: " + json.dumps({a_: v_ for a_, v_ in ps_.items() if a_.startswith("kart")}, ensure_ascii=False))
            if ps_.get("yari_lig"):
                print("Takım ilk yarı payı, lige göre sınama kazancı (binde): " + ", ".join(
                    f"{l_} {g_:+.1f} (n={n_}, t={t_:+.1f})" for l_, (n_, g_, t_) in sorted(ps_["yari_lig"].items()))
                      + f" | örnek: {ps_.get('yari_ornek')}")
    except Exception as h:
        print(f"Profesyonel sinyal sınaması yapılamadı: {type(h).__name__}: {h}")
    haberleri_topla(havuz, a.klasor)
    if not a.klasor:
        hava_durumu(havuz)
        if sakat_anahtari(False):
            bbs_kadrolar(havuz, sakat_anahtari(False))
    try:
        n_ = elo_tahmini_ekle(havuz, ham)
        if not a.klasor and n_:
            print(f"Güç puanı listesinde olmayan {n_} kulübe rakip gücü kıyaslaması için tahmini puan verildi "
                  "(Avrupa sonuçlarından ya da bugünkü maçın oranlarından)")
    except Exception as h:
        UYARILAR.append(f"Tahmini güç puanı hesaplanamadı: {h}")
    baglam_kur(havuz, detay, ham, takvim, yurtici, ham_ek)
    havuz = tarz_duzelt(havuz, detay)
    try:
        havuz = model_sapmasi_ayikla(havuz, detay)
    except Exception as h:
        print(f"Model eğilimi ayıklanamadı: {type(h).__name__}: {h}")
    try:
        skor_duzeltme_tani(havuz, detay)
    except Exception as h:
        print(f"Skor düzeltmesi tanısı yapılamadı: {type(h).__name__}: {h}")
    kapanis_guncelle(havuz, a.klasor, simdi)
    if not a.klasor or os.environ.get("KUPON_YZ_TEST"):
        # yalnız ücretsiz yapay zeka (Gemini); ücretli yol kullanıcının isteğiyle kullanılmıyor
        yz = gemini_anahtari()
        if yz:
            if not a.klasor:  # ücretsiz hakkı harcamadan anahtarı denetle (model listesi)
                model_ = gemini_modeli(yz)
                print(f"Gemini anahtarı: {'çalışmıyor: ' + _GEMINI['hata'] if _GEMINI['hata'] else 'çalışıyor, model ' + model_}")
            yz_istihbarat(havuz, yz, simdi, sinir=40, ucretsiz=True)
            try:
                kayitli, sonuclanan = yorumcu_kaydet(havuz, detay, ham, a.klasor, simdi)
                print(f"Yorumcu tahminleri: bu çalışmada {sum(len(x) for x in YORUMCU.values())} tahmin okundu "
                      f"({len(YORUMCU)} maç); kayıtta {kayitli}, sonuçlanan {sonuclanan}")
            except Exception as h:
                UYARILAR.append(f"Yorumcu tahminleri kaydedilemedi: {h}")
            print(f"Ücretsiz yapay zeka (Gemini {_GEMINI['model'] or 'sorulmadı'}): {len(YZ_BULGU)} maçın haberi "
                  f"okundu ({HABER_SAYAC['metin']} haberin tamamı, {HABER_SAYAC['baslik']} yalnız başlık), "
                  f"{sum(1 for v in YZ_KARAR.values() if v[0].startswith('ÇIKAR'))} bahis çıkarıldı"
                  + ("; bugünkü ücretsiz hak doldu" if _GEMINI["kota"] else ""))
            if not a.klasor and not HABER_SAYAC:  # bu çalışmada soru sorulmadıysa haber okumayı hak harcamadan dene
                try:
                    ilk = min((x[0] for x in havuz if x[0]["Div"] in BUYUK + AVRUPA),
                              key=lambda m: (tarih(m["Date"]), m["Time"]), default=None)
                    if ilk:
                        h_ = mac_haberleri(ilk)
                        tam = [x for x in h_ if len(x[3]) >= 200]
                        print(f"Haber okuma denemesi ({ilk['HomeTeam']} - {ilk['AwayTeam']}): {len(h_)} haber bulundu, "
                              f"{len(tam)} tanesinin tamamı okundu"
                              + (f" (ör. {urllib.parse.urlsplit(tam[0][2]).netloc}, {len(tam[0][3])} karakter)" if tam else ""))
                except Exception as h:
                    print(f"Haber okuma denemesi yapılamadı: {h}")
        elif not a.klasor:
            print("Ücretsiz yapay zeka (Gemini): anahtar yok")
        if not a.klasor:
            bbs_ = sakat_anahtari(False)
            print(f"Sakat listesi anahtarı (BBS): {'yok' if not bbs_ else 'var, ' + str(len(bbs_)) + ' karakter, ' + ('bbs_live_ ile başlıyor' if bbs_.startswith('bbs_live_') else 'bbs_live_ ile BAŞLAMIYOR (yanlış kopyalanmış olabilir)')}")
    if not a.klasor:  # İddaa'nın kendi yazarlarının ve dış sitelerdeki yorumcuların tahminleri (çoğunluk için)
        n_y = 0
        try:
            n_y += iddaa_yazarlari(havuz, simdi)
        except Exception as h:
            print(f"İddaa yazar yorumları alınamadı: {type(h).__name__}: {h}")
        try:
            n_y += dis_yorumcular(havuz, simdi)
        except Exception as h:
            print(f"Dış yorumcular alınamadı: {type(h).__name__}: {h}")
        if n_y:
            try:
                yorumcu_kaydet(havuz, detay, ham, a.klasor, simdi)
            except Exception as h:
                print(f"Yorumcu kaydı yapılamadı: {type(h).__name__}: {h}")
    CEZA.clear()
    UYARILI.clear()
    GORUSLER.clear()
    OGRENILEN.clear()
    try:
        gecmis_ = gecmisi_guncelle([], ham, kod, a.klasor, simdi)
        if gecmis_:
            OGRENILEN.update(ogren(gecmis_, simdi))
            aile_duzeltmesi_ogren(gecmis_, simdi)
    except Exception as h:
        UYARILAR.append(f"Geçmiş bahislerden öğrenme yapılamadı: {h}")
    try:
        hareket_kotulerini_bul(havuz, simdi)
    except Exception as h:
        print(f"Oran hareketi süzgeci kurulamadı: {type(h).__name__}: {h}")
    govde, kayit, ozet = "", [], Counter()
    for baslik, ligler in (("Süper Lig + 5 Büyük Lig", BUYUK), ("Avrupa Kupaları", AVRUPA), ("Diğer Ligler", None)):
        bolum = [x for x in havuz if (x[0]["Div"] in ligler if ligler else x[0]["Div"] not in BUYUK + AVRUPA)]
        ozet[baslik] = len(bolum)
        govde += f"<h3>{baslik}</h3>"
        if not bolum:
            govde += "<p>Şu an bu bölümde kupon kurulacak maç yok.</p>"
            continue
        bolum_k, sayac = mantik_suzgeci(bolum, detay)
        ozet.update(sayac)
        if not a.klasor:
            try:
                _say = lambda h: dict(sorted(Counter(f"{_tur_adi(s)}-{_yon(s[0])}" for _, sec in h for s in sec).items()))
                print("Çıkarma nedeni × yön: " + "; ".join(
                    f"{k[0]}… {k[1]}: {n}" for k, n in MANTIK_YON.most_common(40)))
                MANTIK_YON.clear()
                print(f"Süzgeç aşamaları ({baslik}): adaylar {_say(bolum)} → mantık süzgecinden sonra {_say(bolum_k)}; "
                      f"çıkarılan nedenler {dict(sayac)}; çıkarılanların yönü "
                      + str(dict(Counter(f"{_tur_adi(s)}-{_yon(s[0])}" for m_, sec in bolum for s in sec
                                         if not any(x[0] == s[0] for mm_, sk_ in bolum_k if mac_no(mm_) == mac_no(m_)
                                                    for x in sk_)))))
            except Exception as h:
                print(f"Süzgeç aşama tanısı yapılamadı: {h}")
        if not a.tarih:  # oranı uzun süredir güncellenmeyen maç kupona girmez: geç gelen haber fiyata yansımamış olabilir
            eski = [x for x in bolum_k if simdi - datetime.fromisoformat(x[0]["guncelleme"].replace("Z", "+00:00")) > timedelta(hours=36)]
            ozet["eski oran"] += len(eski)
            bolum_k = [x for x in bolum_k if x not in eski]
        bolum_k = iddaa_suzgeci(bolum_k, ozet)
        if not a.klasor:
            try:
                print(f"İddaa süzgecinden sonra ({baslik}): {_say(bolum_k)}")
            except Exception:
                pass
        if IDDAA and not a.klasor:
            try:
                yapi_ = []
                for n_ in (2, 3, 4, 5):
                    for ks_ in (2, 3, 4):
                        k_ = kupon_kur(bolum_k, 5, 10, 1.15, 6.0, n_, n_, kart_sinir=ks_)
                        if k_ and len(k_[2]) == n_:
                            P_ = math.exp(k_[0])
                            yapi_.append(f"{n_} maç/kart≤{ks_}: oran {k_[1]:.1f}, tutma %{100 * P_:.1f}, 100 TL'den {100 * P_ * k_[1]:.0f}, "
                                         f"kart {sum(s[0].startswith('Toplam kart') for _, s in k_[2])}")
                print(f"Kupon yapısı ({baslik}, İddaa oranıyla 5-10): " + " | ".join(yapi_))
            except Exception as h:
                print(f"Kupon yapısı tanısı yapılamadı: {type(h).__name__}: {h}")
        if ligler == AVRUPA:
            govde += ("<p><small>Avrupa kupalarında takım başına yalnızca 5-6 maçlık veri var; kart ve şut "
                      "verisi yok; bahisler oranlara ve gol verisine dayanır. Liglere göre daha az güvenilir.</small></p>")
        govde += ("<p><small><b>Az kayıplı</b> kuponlar en düşük kayıp beklenen seçimlerdir. Altındaki 5+ oranlı ve "
                  "sürpriz kuponlarda kayıp çok daha yüksektir. <b>Ana kupon</b> 5-10 oran arasında en sık tutacak maç "
                  "sayısını kendisi seçer (genelde 3): İddaa her bahiste pay keser, maç sayısı arttıkça aynı oranda kupon "
                  "daha zor tutar.</small></p>")
        govde += kuponlar(bolum_k, detay, baslik, kayit)
        if ligler == BUYUK:
            govde += tablo("Özel sürpriz (2-3 maç)", ozel_surpriz(bolum_k, stats, detay, ham), detay)
        if ligler == AVRUPA:
            govde += avrupa_istatistik(bolum, ham)
        govde += mantik_bolumu(bolum, ham, detay)
    gunluk_kaydet(havuz, kayit, simdi, a.klasor)
    try:
        mac_arsivi_kaydet(havuz, detay, ham, kayit, simdi, a.klasor)
    except Exception as h:
        print(f"Maç arşivi kaydedilemedi: {type(h).__name__}: {h}")
    gecmis_html = ("<details><summary><b>Geçmiş kuponlar: tuttu mu?</b></summary>" + takip(kayit, ham, kod, a.klasor, simdi)
                   + "</details>")
    govde = (gunun_onerisi(kayit) + nobet_kutusu(simdi) + gec_kalan_oranlar(havuz, a.klasor, simdi, detay) + gunun_yorumu(havuz, ozet, kayit, detay)
             + degisenler(havuz, a.klasor, simdi) + iddaa_tekleri(havuz, detay) + govde)
    # her çalışmada kendi kendini denetler: kuponlardaki hiçbir bahis senaryosuyla çelişmemeli, gerekçesiz olmamalı
    denetim_ = [(b_, m, s_) for b_, k_ in kayit for m, s_ in (k_[2] if k_ else [])
                if gerekcesiz_bahis(detay, m, s_) or senaryo_karsiti(detay, m, s_)]
    if denetim_:
        UYARILAR.append("Mantık denetimi: " + "; ".join(f"{m['HomeTeam']} - {m['AwayTeam']}, {s_[0]}" for _, m, s_
                                                       in denetim_[:3]) + " senaryosuyla çelişiyor (hata, bildir).")
    if not a.klasor:
        print(f"Mantık denetimi: kuponlardaki {sum(len(k_[2]) for _, k_ in kayit if k_)} bahsin {len(denetim_)} "
              "tanesi senaryosuyla çelişiyor ya da gerekçesiz")
        try:
            tutarlilik_denetimi(kayit, detay)
        except Exception as h:
            print(f"Tutarlılık denetimi yapılamadı: {type(h).__name__}: {h}")
        print(f"İddaa'da geride kalan oran: {len(GEC_KALAN)} bahis")
        kart_bacak = [(b_, m, s_) for b_, k_ in kayit for m, s_ in (k_[2] if k_ else []) if s_[0].startswith("Toplam kart")]
        # tanı: her kuponun İddaa oranlarıyla beklenen dönüşü (en iyi ihtimal: maça yakın keskin oran, yoksa piyasa)
        ev_satir, bacak_ev = [], {"kart": [], "diğer": []}
        for b_, k_ in kayit:
            if not k_ or not k_[2]:
                continue
            P, O, tam = 1.0, 1.0, True
            for m, s_ in k_[2]:
                x_ = IDDAA.get((mac_no(m), s_[0]))
                if not x_:
                    tam = False
                    break
                p_ = KESKIN_P.get((mac_no(m), s_[0]))
                if p_ is None:
                    p_ = s_[9] if len(s_) > 9 and s_[9] and not s_[7] else s_[2]
                P *= p_; O *= x_[0]
                bacak_ev["kart" if s_[0].startswith("Toplam kart") else "diğer"].append(p_ * x_[0])
            if tam:
                ev_satir.append(f"{b_.split(' · ')[-1][:28]}: {len(k_[2])} maç, oran {O:.1f}, tutma %{100 * P:.0f}, 100 TL'den {100 * P * O:.0f}")
        print("Kuponların beklenen dönüşü: " + " | ".join(ev_satir) + " || bacak başı ort.: "
              + ", ".join(f"{a_} {statistics.mean(v_):.3f} ({len(v_)})" for a_, v_ in bacak_ev.items() if v_))
        if KART_FIRSAT:
            print(f"Kuponlardaki kart bahsi: {len(kart_bacak)}" + (": " + "; ".join(
                f"{b_.split(' · ')[-1][:30]} → {m['HomeTeam']}-{m['AwayTeam']} {s_[0]}" for b_, m, s_ in kart_bacak[:8]) if kart_bacak else ""))
            for m, sec in havuz:  # tanı: kart seçeneği kuponlara neden girmedi
                for s_ in sec:
                    if s_[0].startswith("Toplam kart"):
                        neden_ = gerekcesiz_bahis(detay, m, s_) or senaryo_karsiti(detay, m, s_)
                        if neden_ or not onayli(s_):
                            print(f"  kart seçeneği elendi: {m['HomeTeam']}-{m['AwayTeam']} {s_[0]}: onaylı={onayli(s_)}; {str(neden_)[:150]}")
        if IDDAA_OYNANIR:
            print(f"İddaa'da oynanırlık: {len(IDDAA_OYNANIR)} kuponun {sum(1 for x in IDDAA_OYNANIR if not x[1] and not x[2])} "
                  f"tanesi bu haliyle oynanabilir; {sum(x[0] for x in IDDAA_OYNANIR)} bahsin {sum(x[1] for x in IDDAA_OYNANIR)} "
                  f"tanesi bültende yok, {sum(x[2] for x in IDDAA_OYNANIR)} tanesi MBS'ye uymuyor. Bültende olmayanlar: "
                  + ", ".join(f"{a_} {n_}" for a_, n_ in __import__('collections').Counter(
                      " ".join(w for w in ad_.split() if not w.replace('.', '').isdigit()) for x in IDDAA_OYNANIR for ad_ in x[3]).most_common(12)))
        try:
            n_ = bildirimler(kayit, havuz, simdi, a.klasor)
            print(f"Telefona bildirim: {'konu yok' if not ntfy_konu() else str(n_) + ' mesaj gönderildi'}")
        except Exception as h:
            print(f"Telefona bildirim yapılamadı: {h}")
    # sayfadaki her oran İddaa'nın oranı (kullanıcı İddaa'da oynuyor); İddaa'da yoksa yabancı oran "≈" ile kalır
    veri = {mac_no(m): [[s[0], IDDAA.get((mac_no(m), s[0]), (s[1],))[0], round(s[2], 4), s[4],
                         int(s[7] and (mac_no(m), s[0]) not in IDDAA), s[5], IDDAA.get((mac_no(m), s[0]), (0,))[0],
                         int(bool(gerekcesiz_bahis(detay, m, s)))]
                        for s in sec] for m, sec in havuz}
    adlar = {mac_no(m): f"{m['Date']} {m['Time']} · {m['HomeTeam']} - {m['AwayTeam']} ({LIGLER[m['Div']]})"
             for m, _ in sorted(havuz, key=lambda a: (tarih(a[0]["Date"]), a[0]["Time"]))}
    kimlik = {mac_no(m): f"{m['Date']}|{m['HomeTeam']}|{m['AwayTeam']}".replace("'", "’") for m, _ in havuz}
    js = lambda ad, v: f"var {ad}=" + json.dumps(v, ensure_ascii=False).replace("<", "\\u003c") + ";"
    gecmis_html += ("<details><summary><b>Görüşlerimin karnesi</b></summary>"
                    + gorus_karnesi(ham, kod, a.klasor, simdi) + "</details>")
    icerik = {"kupon": govde, "gun": gunun_maclari(havuz, detay, simdi), "canli": canli_html(simdi), "kuponum": KENDI + gecmis_html, "oyuncu": oyuncu_sekmesi(havuz, stats, detay),
              "hakem": hakem_sekmesi(havuz, detay), "puan": puan_sekmesi(ham),
              "tahmin": tahmin_sekmesi(havuz, stats, detay),
              "hareket": nobet_html(simdi) + kilit_html(havuz, detay) + hareket_sekmesi(havuz, simdi if not a.tarih else datetime.strptime(f"{a.tarih} 12:00", "%Y-%m-%d %H:%M").replace(tzinfo=TR))}
    menu = "".join(f"<button data-s='{k}' class='{'secili' if k == 'kupon' else ''}' onclick=\"sekme('{k}')\">{ad}</button>"
                   for k, ad in SEKMELER)
    sekmeler = "".join(f"<div class='sekme' id='s-{k}'{'' if k == 'kupon' else ' hidden'}>{icerik[k]}</div>"
                       for k, _ in SEKMELER)
    # telefonda alt menü: üç ana sekme + "Diğer" (kullanıcı isteği, 20.12)
    ana_s = ("kupon", "gun", "kuponum")
    alt_menu = ("<nav class='alt-menu' aria-label='Ana menü'>" + "".join(
        f"<button data-s='{k}' class='{'secili' if k == 'kupon' else ''}' onclick=\"sekme('{k}')\">{ad}</button>"
        for k, ad in SEKMELER if k in ana_s) + "<button data-s='diger' onclick='digerAc()'>Diğer</button></nav>"
        "<div class='diger-menu' id='diger' hidden onclick='if(event.target===this)digerAc(0)'><div class='diger-ic'>"
        + "".join(f"<button data-s='{k}' onclick=\"sekme('{k}')\">{ad}</button>" for k, ad in SEKMELER if k not in ana_s)
        + "</div></div>")
    try:
        ms_sablon, ms_harita = mac_sayfalari(havuz, detay)
    except Exception as h:
        print(f"Maç sayfaları kurulamadı: {type(h).__name__}: {h}")
        ms_sablon, ms_harita = "", {}
    panel = ("<div id='mac-panel' class='panel' hidden onclick='if(event.target===this)macKapat()'><div class='panel-ic' "
             "role='dialog' aria-modal='true' aria-label='Maç'><button class='kapat' onclick='macKapat()' "
             "aria-label='Kapat'>×</button><div id='mac-icerik'></div></div></div>" + ms_sablon)
    hakemler_ = {}
    for m, _ in havuz:
        h_ = hakem_karti(m, detay)
        if h_:
            hakemler_[mac_no(m)] = f"Hakem {h_[0]}" + (f", maç başı {h_[1]:.1f} kart" if h_[1] is not None else "")
    betik_ek = js("MACSAYFA", ms_harita) + js("HAKEMLER", hakemler_) + js("KIMLIK", kimlik) + js("MACGRUP", {mac_no(m): int(m["Div"] in BUYUK) for m, _ in havuz}) + js("SONUC", sonuc_verisi(ham, simdi.date() if not a.tarih else bugun)) + SEKME_BETIK
    betik = betik_ek + f"var IDDAA_VAR={'true' if IDDAA_MAC else 'false'};" + "var VERI=" + json.dumps(veri, ensure_ascii=False).replace("<", "\\u003c") + ";var MACLAR=" + json.dumps(adlar, ensure_ascii=False).replace("<", "\\u003c") + ";" + BETIK + KENDI_BETIK
    uyari = "".join(f"<p class='hata-notu'>{html.escape(u)}</p>" for u in UYARILAR)
    kur_notu = f"<p class='duyuru'>{html.escape(kurulum)}</p>" if kurulum else ""
    sayfa = f"""<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Kupon</title>
<meta name="theme-color" content="#EFE6D4"><meta name="color-scheme" content="only light"><meta name="darkreader-lock"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600;700&family=Dancing+Script:wght@700&display=swap" media="print" onload="this.media='all'"><link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="apple-touch-icon.png"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<style>{STIL}</style><script>try{{var T_=localStorage.getItem('tema'),Y_=localStorage.getItem('yazi');if(T_){{document.documentElement.dataset.tema=T_;var c_=document.querySelector("meta[name='color-scheme']");if(c_)c_.content='dark'}}if(Y_)document.documentElement.dataset.yazi=Y_}}catch(e){{}}</script>{TASARIM_YUKLEYICI}
<header class='ust'><div class='ust-ic'><h1>Kupon<small>{bugun:%d.%m.%Y} · <span class='gnc'>güncelleme </span>{simdi:%H:%M}</small></h1>
<div class='saat-kutu' aria-label='Şu anki saat'><span id='saat'>{simdi:%H:%M}</span><small>şimdi</small></div>
<div class='ayar'><button type='button' onclick='yaziBoyu()' aria-label='Yazı boyutu' title='Yazı boyutu'>Aa</button><button type='button' onclick='temaDegis()' aria-label='Gece ve gündüz modu' title='Gece / gündüz'><svg class='ay' viewBox='0 0 24 24' width='18' height='18' aria-hidden='true'><path d='M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z' fill='currentColor'/></svg><svg class='gunes' viewBox='0 0 24 24' width='18' height='18' aria-hidden='true'><circle cx='12' cy='12' r='4.5' fill='currentColor'/><path d='M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8' stroke='currentColor' stroke-width='2' stroke-linecap='round'/></svg></button></div>
<div class='imza'>M.TahaUludag</div></div><nav aria-label='Sekmeler'><div class='nav-dis'><div class='nav-ic'>{menu}</div></div></nav></header>
<main>{kur_notu}{uyari}{sekmeler}</main>{alt_menu}{panel}
<footer>Veri: github.com/oladeeayo/open-matchday, yalnızca {kod[:2]}/{kod[2:]} sezonu. Oranlar yabancı bahis şirketlerinin orta değeridir;
İddaa oranları farklı olur. Risk, tahminin tutmama ihtimalidir; model tahminidir, gerçekte daha yüksek olabilir.
Kazanç garantisi yoktur ve uzun vadede bahis kaybettirir. Kaybetmeyi göze alamayacağınız parayla oynamayın.</footer>
<script>{betik}</script></html>"""
    dizin = Path.cwd() if a.acma else Path.home()
    cikti = dizin / f"kupon-{bugun}.html"
    kaydet_ve_ac(cikti, sayfa, not a.acma)


GUNCEL_ADRES = "https://raw.githubusercontent.com/koltuklukibo-ui/kupon/main/KuponUygulamasi.pyw"
# Anlık tasarım: sayfa açılışta depodaki tasarim/ klasörünün en son sürümünü (GitHub'dan sorup, jsDelivr'den) yükler;
# tasarım değişikliği veri çalıştırmasını beklemeden görünür. Erişilemezse sayfaya gömülü tasarımla açılır.
TASARIM_YUKLEYICI = """<script>(function(){var K='tasarim_surum',D='https://cdn.jsdelivr.net/gh/koltuklukibo-ui/kupon@';
function yukle(s){var l=document.createElement('link');l.rel='stylesheet';l.href=D+s+'/tasarim/stil.css';document.head.appendChild(l);
var j=document.createElement('script');j.src=D+s+'/tasarim/ek.js';j.defer=true;document.head.appendChild(j)}
try{var x=JSON.parse(localStorage.getItem(K)||'null');if(x&&Date.now()-x.t<60000){yukle(x.s);return}}catch(e){}
if(!window.fetch)return;
fetch('https://api.github.com/repos/koltuklukibo-ui/kupon/commits?path=tasarim&per_page=1',{cache:'no-store'})
.then(function(r){return r.ok?r.json():null}).then(function(v){var s=v&&v[0]&&v[0].sha;if(!s)return;
try{localStorage.setItem(K,JSON.stringify({s:s,t:Date.now()}))}catch(e){}yukle(s)}).catch(function(){})})();</script>"""
SITE_ADRESI = "https://koltuklukibo-ui.github.io/kupon/"
SURUM = "202612220355"  # yayınlarken tarih-saatle (UTC, yyyymmddhhmm) güncellenir; yalnız daha yeni sürüme geçilir


def kendini_guncelle():
    """Bilgisayardaki uygulama her açılışta GitHub'daki son sürümle karşılaştırılır; farklıysa indirilir, derlenip
    geçerli olduğu doğrulanır, eski sürüm veri klasörüne yedeklenir ve yeni sürüm başlatılır. Böylece güncelleme için
    dosya indirmek gerekmez. GitHub'da (sayfa yayını) ve deneme çalıştırmalarında yapılmaz."""
    if os.environ.get("GITHUB_ACTIONS") or os.environ.get("KUPON_GUNCELLENDI"):
        return False
    try:
        ben = Path(__file__).resolve()
        istek = urllib.request.Request(GUNCEL_ADRES, headers={"User-Agent": "kupon-uygulamasi/1.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(istek, timeout=15) as r:
            yeni = r.read()
        eski = ben.read_bytes()
        s_ = re.search(rb'^SURUM = "(\d{12})"', yeni, re.M)
        if not s_ or s_.group(1).decode() <= SURUM or len(yeni) < 100_000 or b"def calistir(" not in yeni:
            return False  # GitHub'daki sürüm daha yeni değilse (önbellekten eski gelse bile) dokunulmaz
        compile(yeni.decode("utf-8"), str(ben), "exec")  # bozuk dosya asla yazılmaz
        (veri_klasoru() / "KuponUygulamasi.onceki.pyw").write_bytes(eski)
        gecici = ben.with_suffix(".yeni")
        gecici.write_bytes(yeni)
        os.replace(gecici, ben)
        ortam = dict(os.environ, KUPON_GUNCELLENDI="1")
        subprocess.Popen([sys.executable, str(ben)] + sys.argv[1:], env=ortam)
        return True
    except Exception:
        return False  # internet yoksa ya da yazılamıyorsa eski sürümle devam


def main():
    if "--klasor" not in sys.argv and kendini_guncelle():
        return
    if not os.environ.get("GITHUB_ACTIONS") and len(sys.argv) == 1:
        # bilgisayarda çift tıklayınca: site günde 6 kez GitHub'da hazırlanıyor, hazır olanı hemen aç (yerelde
        # sıfırdan hazırlamak birkaç dakika sürer; istenirse --yenile ile)
        webbrowser.open(SITE_ADRESI)
        return
    if "--yenile" in sys.argv:
        sys.argv.remove("--yenile")
    p = argparse.ArgumentParser()
    p.add_argument("--klasor")
    p.add_argument("--tarih")
    p.add_argument("--acma", action="store_true")
    p.add_argument("--oto", action="store_true")
    a = p.parse_args()
    try:
        calistir(a)
    except Exception as h:
        kaydet_ve_ac(Path(tempfile.gettempdir()) / "kupon-hata.html",
                     "<meta charset='utf-8'><h2>Kupon hazırlanamadı</h2><p>İnternet bağlantını kontrol et.</p>"
                     f"<p>{html.escape(repr(h))}</p>", not a.acma)
        sys.exit(1)


if __name__ == "__main__":
    main()
