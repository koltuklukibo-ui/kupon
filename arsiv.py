"""Kayıt defteri. 27.12 kullanıcı isteği: "ne olursa olsun bütün canlı verileri kaydetsin, canlı olmayanları da; sağdan soldan aramak zorunda kalmasın".

Eleme yok: İddaa'nın gösterdiği her futbol maçı yazılır. Yalnız değişen oran yazılır; dosya küçük kalır, hiçbir an kaybolmaz.
  canlı (canli.py)      dakikada bir: skor, korner, kart, değişen oranlar; 10 dakikada bir maçın bütün bahis türleri; maç bitince baskı ve kadro
  maç önü (nobet.py)    15 dakikada bir: bütün bülten; maç ilk göründüğünde ve başlamadan hemen önce bütün bahis türleri; bitince resmî sonuç
Sıcak kayıt: <klasör>/ham/YYYY-AA-GG_<ad>.jsonl (5 gün). Kalıcı kayıt: ~/KuponArsiv/YYYY-AA/GG.json.gz (arsiv.yml günde bir toplar, silinmez).

Satır: {"y": tür, "t": saniye, "i": İddaa maç no, ...}
  b  maçın kimliği (ev, dep, lig no, başlama, öbür numaraları)
  c  canlı an: "s" skor kutusu [dk, durum, gol ev, gol dep, korner ev, korner dep, sarı ev, sarı dep, kırmızı ev, kırmızı dep], "p" değişen oranlar
  a  canlı bütün bahis türleri (yalnız değişenler)      o  maç önü bülten (yalnız değişenler)
  k  maç önü bütün bahis türleri ("ilk" ya da "kapanis")  i  maç içi: "su" = şut, isabetli şut, korner, topa sahip olma yüzdesi (her biri ev, dep); korner ve kart "c" satırında da var
  v  o anki bütün istatistikler (28.12): {"sut": [ev, dep], "xg", "net", "ici", "temas", "faul", ...} (adlar canli.py SST_KOD)      f  aynısının maç sonu hali
  s  maç bitti: son skor kutusu, dakika dakika baskı, kadro
  r  resmî sonuç (servisin skor kutusu olduğu gibi)
  i  maç içi "su": [şut ev, dep, isabetli ev, dep, korner ev, dep, topa sahip olma ev, dep]; şut İddaa'da yok, ESPN'den (korner ve kart "c" satırında)
"p": {"tür_alttür|çizgi": [oranlar]}; oranların sırası adlar.json'da. Boş liste: bahis o an kapalı. null: listeden kalktı."""
import gzip
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

TR = timezone(timedelta(hours=3))
SITE = "https://sportsbookv2.iddaa.com/sportsbook"
SKOR = "https://statisticsv2.iddaa.com/live-results?sportId=1"
SICAK_GUN = 5
KALICI = Path.home() / "KuponArsiv"


def al(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        return json.loads(r.read())


def _yaz(yol, veri):
    gecici = yol.with_suffix(yol.suffix + ".yeni")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    gecici.replace(yol)


def _oku(yol):
    try:
        v = json.loads(yol.read_text(encoding="utf-8"))
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def skor_kutusu(sc):
    if not sc:
        return None
    h, a = sc.get("ht") or {}, sc.get("at") or {}
    return [sc.get("min"), sc.get("s")] + [x.get(k) for k in ("c", "co", "yc", "rc") for x in (h, a)]


class Defter:
    def __init__(self, klasor, ad):
        self.d = Path(klasor) / "ham"
        self.d.mkdir(parents=True, exist_ok=True)
        self.ad = ad
        self.son = _oku(self.d / f"son_{ad}.json")      # maç no -> son yazılan hali
        self.adlar = _oku(self.d / f"adlar_{ad}.json")  # tür -> seçenek adlarının sırası
        self.satir = []

    def pazarlar(self, liste):
        v = {}
        for m in liste or []:
            sec = [(str(o.get("n")), o.get("odd") or 0) for o in m.get("o") or []]
            if not sec:
                continue
            tur = f"{m.get('t')}_{m.get('st')}"
            k = tur + (f"|{m['sov']}" if m.get("sov") not in (None, "") else "")
            if k in v:  # aynı tür ve çizgi ikinci kez: İddaa'nın bahis numarasıyla ayrılır
                k += f"#{m.get('i')}"
            adlar = [n for n, _ in sec]
            if m.get("s") != 1:
                v[k] = []
            elif self.adlar.setdefault(tur, adlar) == adlar:
                v[k] = [o for _, o in sec]
            else:
                v[k] = dict(sec)
        return v

    def _mac(self, e, simdi):
        i = str(e.get("i"))
        x = self.son.get(i)
        if x is None:
            x = self.son[i] = {"p": {}, "w": [], "ilk": round(simdi)}
            self.satir.append({"y": "b", "t": round(simdi), "i": i, "ev": e.get("hn"), "dep": e.get("an"), "lig": e.get("ci"), "d": e.get("d"),
                               "mpi": e.get("mpi"), "bri": e.get("bri"), "mbs": e.get("mbc")})
        x["g"] = round(simdi)
        x.pop("bitti", None)  # listeden bir süre düşüp geri gelen maç
        return i, x

    def _fark(self, x, yeni, hepsi):
        """Değişen oranlar. hepsi: maçın bütün bahis türleri geldi (olmayan kalkmıştır); değilse yalnız dar listeden düşenler kalkmış sayılır."""
        once = x["p"]
        fark = {k: v for k, v in yeni.items() if k not in once or once[k] != v}
        for k in ([k for k in once if k not in x["w"]] if hepsi else x["w"]):  # dar listede görünen, ayrıntıda olmasa da kalkmış sayılmaz
            if k not in yeni and once.get(k) is not None:
                fark[k] = None
        once.update(fark)
        if not hepsi:
            x["w"] = list(yeni)
        return fark

    def oran(self, tur, e, simdi, hepsi=False, **ek):
        """Bir maçın o anki hali; skor kutusu ya da herhangi bir oran değiştiyse satır yazılır. Yazılan oran sayısını verir."""
        i, x = self._mac(e, simdi)
        sk = skor_kutusu(e.get("sc"))
        fark = self._fark(x, self.pazarlar(e.get("m")), hepsi)
        if not fark and not ek and (sk or [])[1:] == (x.get("s") or [])[1:]:
            return 0
        x["s"] = sk
        if ek.get("an") == "kapanis":  # kapanış satırı tek başına yeter: bütün oranlar yazılır
            fark = {k: v for k, v in x["p"].items() if v is not None}
        self.satir.append({"y": tur, "t": round(simdi), "i": i, **({"s": sk} if sk else {}), **({"p": fark} if fark else {}), **ek})
        return sum(len(v) for v in fark.values() if v)

    def bosalt(self, simdi):
        """Bekleyen satırları günün dosyasına ekler, eski sıcak günleri siler, son hali saklar."""
        if self.satir:
            with (self.d / f"{datetime.fromtimestamp(simdi, TR):%Y-%m-%d}_{self.ad}.jsonl").open("a", encoding="utf-8") as f:
                f.writelines(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in self.satir)
            self.satir = []
        sinir = f"{datetime.fromtimestamp(simdi, TR) - timedelta(days=SICAK_GUN):%Y-%m-%d}"
        for y in self.d.glob(f"2*_{self.ad}.jsonl"):
            if y.name[:10] < sinir:
                y.unlink()
        _yaz(self.d / f"son_{self.ad}.json", self.son)
        _yaz(self.d / f"adlar_{self.ad}.json", self.adlar)

    def sayim(self, simdi):
        """Bugünün dosyası: maç, satır ve oran sayısı (sayfada tek satır olarak görünür)."""
        maclar, satir, oran = set(), 0, 0
        try:
            with (self.d / f"{datetime.fromtimestamp(simdi, TR):%Y-%m-%d}_{self.ad}.jsonl").open(encoding="utf-8") as f:
                for x in f:
                    x = json.loads(x)
                    maclar.add(x["i"])
                    satir += 1
                    oran += sum(len(v) for v in (x.get("p") or {}).values() if v)
        except Exception:
            pass
        return {"mac": len(maclar), "satir": satir, "oran": oran}


AYRINTI_ARA = 600     # canlı maçın bütün bahis türleri bu kadar saniyede bir
AYRINTI_TUR = 12      # bir turda en çok bu kadar maç ayrıntısı istenir (sırayı en uzun süredir bakılmayan alır)


def canli_tur(df, canli, al, site, istat, simdi, dur=None):
    """Canlı nöbetin her turunda: bütün canlı futbol maçları. canli: İddaa'nın canlı listesi."""
    for e in canli:
        df.oran("c", e, simdi)
    sira = sorted((e for e in canli if simdi - df.son[str(e.get("i"))].get("ay", 0) >= AYRINTI_ARA), key=lambda e: df.son[str(e.get("i"))].get("ay", 0))
    for e in sira[:AYRINTI_TUR]:
        if dur and dur():
            break
        df.son[str(e.get("i"))]["ay"] = round(simdi)
        try:
            d = al(f"{site}/event/{e.get('i')}").get("data") or {}
        except Exception:
            continue
        if d.get("m"):
            df.oran("a", {**e, "sc": d.get("sc") or e.get("sc"), "m": d["m"]}, simdi, hepsi=True)
    acik = {str(e.get("i")) for e in canli}
    for i, x in list(df.son.items()):
        if i in acik:
            continue
        if not x.get("bitti") and simdi - x["g"] >= 300:  # 5 dakikadır listede yok: bitti
            if dur and dur():
                break
            x["bitti"] = 1
            satir = {"y": "s", "t": round(simdi), "i": i, "s": x.get("s")}
            for ad, uc in (("baski", "momentum"), ("kadro", "lineup")):
                try:
                    v = al(f"{istat}/{uc}/{i}").get("data")
                    v = v.get("mo") if ad == "baski" and isinstance(v, dict) else v
                    if v:
                        satir[ad] = v
                except Exception:
                    pass
            df.satir.append(satir)
            x["p"], x["w"] = {}, []
        elif simdi - x["g"] > 6 * 3600:
            del df.son[i]


def sut_yaz(df, sutlar, simdi):
    """Maç içi sayılar (ESPN): şut, isabetli şut, korner, topa sahip olma, sarı ve kırmızı kart (ev, dep). Yalnız değişince yazılır. Kullanıcı 27.12: "kaydet"."""
    for i, v in sutlar.items():
        x = df.son.get(i)
        if x is not None and x.get("su") != v[:6] + v[8:]:  # topa sahip olma her dakika oynar; tek başına satır açmaz
            x["su"] = v[:6] + v[8:]
            df.satir.append({"y": "i", "t": round(simdi), "i": i, "su": v})


def tam_yaz(df, tam, son, simdi):
    """28.12 (kullanıcı: "bütün verileri canlıdaki verilerle kaydet"): kaynağın o anda verdiği bütün istatistikler ("v"), oran satırlarıyla aynı maç no ve
    saatle; pas ve topa sahip olma dışında bir sayı değişince yazılır. son: biten maçların kesin sayıları ("f")."""
    for i, v in tam.items():
        x, oz = df.son.get(i), {k: y for k, y in v.items() if k not in ("top", "pas", "ipas")}
        if x is not None and x.get("tam") != oz:
            x["tam"] = oz
            df.satir.append({"y": "v", "t": round(simdi), "i": i, "v": v})
    for i, v in son.items():
        if v:
            df.satir.append({"y": "f", "t": round(simdi), "i": i, "v": v})


ONCE_TUR = 40         # bir turda en çok bu kadar maçın bütün bahis türleri istenir (kapanış önce gelir)
KAPANIS_SN = 1080     # nöbet 15 dakikada bir geliyor: başlamasına 18 dakikadan az kalan maçın kapanış oranları alınır


def once_tur(df, bulten, al, site, skor, simdi, dur=None):
    """Oran nöbetinin her turunda: bültendeki bütün futbol maçları, ilk ve kapanış ayrıntıları, resmî sonuçlar."""
    maclar = [e for e in bulten if (e.get("sid") or 1) == 1]
    for e in maclar:
        df.oran("o", e, simdi)
    kapanis = [e for e in maclar if 0 < (e.get("d") or 0) - simdi <= KAPANIS_SN and not df.son[str(e.get("i"))].get("k")]
    ilk = sorted((e for e in maclar if not df.son[str(e.get("i"))].get("a") and not df.son[str(e.get("i"))].get("k") and (e.get("d") or 0) - simdi > KAPANIS_SN),
                 key=lambda e: e.get("d") or 0)
    n = 0
    for an, e in [("kapanis", e) for e in sorted(kapanis, key=lambda e: e["d"])] + [("ilk", e) for e in ilk]:
        if n >= ONCE_TUR or (dur and dur()):
            break
        n += 1
        try:
            d = al(f"{site}/event/{e.get('i')}").get("data") or {}
        except Exception:
            continue
        if d.get("m"):
            df.oran("k", {**e, "m": d["m"]}, simdi, hepsi=True, an=an)
            df.son[str(e.get("i"))]["k" if an == "kapanis" else "a"] = 1
    # resmî sonuçlar saatte bir; biten maç bir kez, sonradan düzeltilirse yeniden yazılır
    ge = df.son.setdefault("_", {"t": 0, "r": {}, "g": 0})
    if simdi - ge["t"] >= 3600:
        yerel = datetime.fromtimestamp(simdi, TR)
        for g in range(2 if yerel.hour < 14 else 1):
            try:
                d = al(f"{skor}&date={yerel - timedelta(days=g):%Y-%m-%d}").get("data") or {}
            except Exception:
                continue
            olay = d.get("events") or []
            olay = {str(x.get("eventId")): x for x in (olay if isinstance(olay, list) else olay.values()) if isinstance(x, dict)}
            for i, sc in (d.get("sc") or {}).items():
                sk = skor_kutusu(sc)
                if not sk or (sk[1] or 0) < 6 or 0 < (sk[0] or 0) < 85 or (ge["r"].get(str(i)) or [0, None])[1] == sk[2:]:
                    continue
                ge["r"][str(i)] = [round(simdi), sk[2:]]
                x = olay.get(str(i)) or {}
                df.satir.append({"y": "r", "t": round(simdi), "i": str(i), "mpi": x.get("mapId"), "ev": x.get("homeTeam"), "dep": x.get("awayTeam"), "lig": x.get("ci"),
                                 "d": x.get("eventDate"), "sc": sc})
            ge["t"] = round(simdi)
        ge["r"] = {i: v for i, v in ge["r"].items() if v[0] > simdi - 4 * 86400}
    for i, x in list(df.son.items()):
        if i != "_" and simdi - x["g"] > 6 * 3600:
            del df.son[i]


def guvenli(ad, f, *a, **k):
    """Kayıt hiçbir zaman nöbeti durdurmaz."""
    try:
        return f(*a, **k)
    except Exception as h:
        print(f"Kayıt defteri ({ad}) yazılamadı: {type(h).__name__}: {str(h)[:120]}")


# --- kalıcı kayıt (arsiv.yml, günde bir) ---
def gun_topla(gun, klasorler):
    """Bir günün sıcak dosyaları tek kayıtta: {"adlar": ..., "satir": [...]}. Bozuk satır atlanır."""
    adlar, satir = {}, []
    for k in klasorler:
        for y in sorted((Path(k) / "ham").glob(f"{gun}_*.jsonl")):
            ad = y.stem.split("_", 1)[1]
            adlar[ad] = _oku(y.parent / f"adlar_{ad}.json")
            for x in y.read_text(encoding="utf-8").splitlines():
                try:
                    satir.append({"ad": ad, **json.loads(x)})
                except ValueError:
                    pass
    return {"adlar": adlar, "satir": sorted(satir, key=lambda x: x["t"])}


def oku(gun, kok=None):
    """Kalıcı kayıttan bir gün: maç no -> satırlar (zaman sırasıyla). Seçenek adları için ikinci değer."""
    v = json.loads(gzip.decompress(((kok or KALICI) / gun[:7] / f"{gun[8:]}.json.gz").read_bytes()))
    maclar = {}
    for x in v["satir"]:
        maclar.setdefault(x["i"], []).append(x)
    return maclar, v["adlar"]


def _birlestir(yol, yeni, alan="t"):
    """Eski kayıtla yenisinin birleşimi: maç bir kez girince hiç silinmez, dolu olan hali kalır."""
    try:
        eski = json.loads(gzip.decompress(yol.read_bytes()))
    except Exception:
        eski = {}
    for k, v in yeni.items():
        if k not in eski or len(json.dumps(v)) >= len(json.dumps(eski[k])):
            eski[k] = v
    yol.write_bytes(gzip.compress(json.dumps(eski, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
    return len(eski)


def topla(simdi=None):
    simdi = simdi or time.time()
    ev = Path.home()
    klasorler = [ev / "KuponCanli", ev / "KuponNobet"]
    KALICI.mkdir(exist_ok=True)
    bugun = f"{datetime.fromtimestamp(simdi, TR):%Y-%m-%d}"
    gunler = sorted({y.name[:10] for k in klasorler for y in (k / "ham").glob("2*.jsonl")})
    for g in gunler:
        if g >= bugun:
            continue
        v = gun_topla(g, klasorler)
        yol = KALICI / g[:7] / f"{g[8:]}.json.gz"
        yol.parent.mkdir(exist_ok=True)
        try:
            onceki = len(json.loads(gzip.decompress(yol.read_bytes()))["satir"])
        except Exception:
            onceki = 0
        if len(v["satir"]) <= onceki:
            continue  # kalıcı olan en az bu kadar dolu
        yol.write_bytes(gzip.compress(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
        print(f"Kalıcı kayıt {g}: {len({x['i'] for x in v['satir']})} maç, {len(v['satir'])} satır, {yol.stat().st_size / 1e6:.2f} MB")
    for dosya in ("olcum", "defter"):  # canlı ölçüm 60 günde, maç defteri 400 günde siliniyordu: burada hep kalır
        v = _oku(ev / "KuponCanli" / f"{dosya}.json")
        aylar = {}
        for k, x in v.items():
            aylar.setdefault(f"{datetime.fromtimestamp(x.get('t', 0), TR):%Y-%m}", {})[k] = x
        for ay, x in aylar.items():
            (KALICI / ay).mkdir(exist_ok=True)
            print(f"Kalıcı {dosya} {ay}: {_birlestir(KALICI / ay / f'{dosya}.json.gz', x)} maç")
    hepsi = list(KALICI.glob("*/[0-9][0-9].json.gz"))
    print(f"Kalıcı kayıt toplam: {len(hepsi)} gün, {sum(y.stat().st_size for y in KALICI.rglob('*.gz')) / 1e6:.1f} MB")


if __name__ == "__main__":
    topla()
