"""Canlı nöbet (kullanıcı isteği, 20.12.2026): maç sırasında İddaa'nın canlı oranlarını dakika dakika izler.

Her canlı maç için maç öncesi güç (İddaa'nın maç öncesi maç sonucu ve alt/üst oranlarından beklenen goller), skor,
dakika ve kırmızı kartlarla kalan sürenin skor dağılımı hesaplanır; İddaa'nın canlı oranı bu hesaptan belirgin
yüksekse telefona gerekçeli bildirim gider ("dakika 63, skor 0-0, kalan sürede 1.2 gol bekleniyor, 0.5 Üst %70,
İddaa 1.70 veriyor"). Yüksek oranlı fırsatlar ayrıca işaretlenir.

Bütün öneriler kaydedilir ve maç bitince sonuçlanır: canlı karne bu fikrin gerçekte işe yarayıp yaramadığını ölçer.
Veri yalnız İddaa'nın kendi herkese açık servislerinden: canlı bülten (oran ve skor) ve maç öncesi bülten."""
import csv
import difflib
import gzip
import io
import itertools
import json
import math
import os
import re
import socket
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))
import arsiv  # noqa: E402  kayıt defteri
import dunya  # noqa: E402  dünya defteri

_y = SourceFileLoader("kupon_uygulamasi", str(KOK / "KuponUygulamasi.pyw"))
u = module_from_spec(spec_from_loader("kupon_uygulamasi", _y))
_y.exec_module(u)

KLASOR = Path(os.environ.get("CANLI_KLASOR") or (Path.home() / "KuponCanli"))
DOSYA = KLASOR / "canli.json"
OLCUM = KLASOR / "olcum.json"      # her maçta 9 ana ait bütün canlı oranlar, hesabım ve sonuç (60 gün)
DEFTER = KLASOR / "defter.json"    # maç defteri: her canlı maçın gol/korner/kart dakikaları ve dakika dakika baskısı
DUNYA = KLASOR / "dunya.json"      # İddaa'da olmayanlar dahil bütün canlı maçlardan beş an (dunya.py)
PROFIL = KLASOR / "profil.json"    # defterden çıkan takım dakika profilleri (kupon uygulaması da okur)
DILIM = (15, 30, 46, 60, 75, 200)  # 0-15, 15-30, 30-45+, 45-60, 60-75, 75-90+
TABAN_PAY = [0.14, 0.15, 0.18, 0.16, 0.17, 0.20]  # gollerin dilimlere yayılımı (defter yeterince dolana dek)
SITE = "https://sportsbookv2.iddaa.com/sportsbook"
SKOR = "https://statisticsv2.iddaa.com/live-results?sportId=1"
TR = timezone(timedelta(hours=3))

# öneri eşikleri: hesabın ihtimali × İddaa oranı (100 TL'den beklenen dönüş / 100)
# 26.12: sabah "canlı hiç vermiyor" denince 3.00+ oranların eşiği 126 maçlık kayıtla 1.20'den 1.05'e indirildi; aynı gün 2 maçtan 5 öneri gitti,
# hiçbiri tutmadı ("baya hata yapmaya başlamış"). O kayıttaki 39 oranın 12'si iki maçtandı: maç başına tek öneri sayınca 13 maçta 5 tutuyor,
# yani kanıt zayıftı. Ortası: 1.15. İlk 20 dakikada da öneri yok (kayıtta ilk 30 dakika 100 TL'den 36).
ESIK = 1.05           # normal öneri (telefona gitmez, yalnız ölçüm)
# 27.12 (kullanıcı: "7 oranlı canlının 7'de 1 tutması normal; mesele 7'de 2-3 yapabilecek veri görüp bunları kendine yükleyebilmen,
# yükleyemiyorsan öğrenebilmen"): 3.00+ oranların eşiği artık sabit değil, ölçüm defterinden öğreniliyor (esik_ogren). İlk ölçüm, 224 maç, maç
# başına tek öneri: kırmızı kartı bilinen maçta, 20. dakikadan sonra, 5.00+ oranda hesap x oran >= 1.06 iken 14 maçta 6 tuttu (İddaa 1.7
# bekliyordu, 100 TL'den 291); 3-5 oranda 1.10'un üstünde 8 maçta 1; kart bilgisi olmayan maçta 24'te 3 (100 TL'den 43). Eski kural hem hesabı
# yarı yarıya İddaa'ya çekip hem 1.15 istediği için iyi olanları da eliyordu
# (alt, üst, denenecek eşikler, en az maç)
YUKSEK_DILIM = ((3.0, 5.0, (1.06, 1.10, 1.15, 1.20), 8), (5.0, 18.0, (1.06, 1.10, 1.15, 1.20), 8))
ILK_DAKIKA = 20
ORTA_DAKIKA = 20         # 1.60-2.99 oranlı öneri de bu dakikadan sonra. 28.12 (kullanıcı: "bildirimi çok erken vermedi mi, maçta çok bir şey yaşanmadan attı"):
# 2.687 maçta şutun maçın kalanına kattığı bilgi 8. dakikada sıfır (katsayı 0.010 ± 0.022), 12'de 0.047 ± 0.027, 16'da 0.075 ± 0.031, 20'de 0.115 ± 0.036.
# 20'den önceki öneri yalnız maç öncesi oranla fark demek. Beklemenin bedeli yok: kayıttaki 300 maçta öneri 88 -> 85, 100 TL'den 110 -> 108
FARK_UST = 0.15       # hesabım İddaa'nın kendi ihtimalinden 15 puandan fazla yüksekse bilmediğim bir şey vardır
FREN = 12  # aynı kuraldan bir saatte en çok öneri: 29.12'de bozuk bir kural 43 dakikada 12 öneri attı. Kota değil, arıza freni:
# sağlam günlerde bütün kuralların toplamı saatte en çok 9'du. Çok maçlı akşamda sınır canlı maç sayısının yüzde 40'ına çıkar (45 maçta 18)
GUNLUK_EN_COK = 120   # yalnız arıza freni; kullanıcı isteği (23.12): "3'le kısıtlama, avantajlı olunca göndermeye devam etsin"
TURDA_EN_COK = 99  # 24.12 kullanıcı isteği: aynı maçtan avantajlı farklı bahisler kısıtlanmasın (önceden 3)
#     # aynı anda aynı maçtan en çok öneri (yeni pazarlar aynı yöne bakabiliyor; en iyi fiyatlılar)
MAC_SAATTE = 99  # önceden 12
#      # bir maç için saatte en çok bildirim


def al(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kupon-uygulamasi"})
    with urllib.request.urlopen(istek, timeout=20) as r:
        return json.loads(r.read())


def pois(k, l):
    return math.exp(-l) * l ** k / math.factorial(k)


def adil(oranlar):
    t = sum(1 / o for o in oranlar)
    return [(1 / o) / t for o in oranlar]


def adil_guc(oranlar):
    """Payı güç yöntemiyle ayıklar: (1/oran)^k toplamı 1. 27.12 (kullanıcı: "sağlam favori maç sonunda ağır bastırır"): 15.500 maçta payı eşit
    bölmek favoriyi az, zayıfı çok gösteriyordu (%74.6 dediğimiz favori %79.0, %15.4 dediğimiz zayıf %12.6 kazandı). Güç yöntemiyle %76.9 ve %13.9."""
    r = [1 / o for o in oranlar]
    if min(oranlar) <= 1.0 or sum(r) <= 1.0:
        return adil(oranlar)
    lo, hi = 1.0, 4.0
    for _ in range(40):
        k = (lo + hi) / 2
        if sum(x ** k for x in r) > 1:
            lo = k
        else:
            hi = k
    return [x ** k for x in r]


PAY_GUC = 0.054


def pay_ayikla(oranlar):
    """Maç öncesi üçlü orandan (sonuç, handikap) payı ayıklar. İddaa (%20 pay) payını seçeneklere eşit bölüyor: 29.12'de 131 maçta eşit ayıklanan ihtimal 8 yabancı
    şirketinkiyle her favori aralığında 1 puan içinde (1.15-1.30 favori: %67.3 ve %66.4). O ortak ihtimal de favoriyi biraz az, zayıfı çok gösteriyor: 916 maçın
    sonucunda eşit payın üstüne %5.4 paylık güç ayarı en iyisi (0, 30 ve 60. dakikada; z 2.5, 2.2, 1.3), büyük farkta zayıfın golü 0.88 yerine 0.80 bekleniyor
    (gerçek 0.74). 27.12 10.02'de güç yöntemi %20 payın bütününe uygulanmıştı: favori %76.1 çıkıyordu, sonuçta eşit paydan da kötüydü. Payı düşük oranda (yabancı
    şirket, arşiv) güç yöntemi doğrudan uygulanır. Canlı oranda (ipi) ayar gerekmiyor: 1.750 pazarda kazanç yok."""
    if min(oranlar) <= 1.0 or sum(1 / o for o in oranlar) <= 1.12:
        return adil_guc(oranlar)
    p = adil(oranlar)
    return adil_guc([1 / (x * (1 + PAY_GUC)) for x in p]) if max(p) * (1 + PAY_GUC) < 0.99 else p


def beklenti(on):
    """Maç öncesi İddaa oranlarından (maç sonucu + alt/üst) beklenen goller (ev, dep)."""
    ms, au = on.get("ms"), on.get("au") or {}
    if not ms or len(ms) != 3:
        return None
    # 24.12 (Trabzonspor - Sebat, Beşiktaş - Eskişehir): çok dengesiz kupa maçında İddaa galibiyete 1.00 yazıyor, oran ihtimal taşımıyor.
    # Güç o zaman handikaptan çıkar: (h:0) handikapla kazanma - kaybetme ihtimali farkı
    kay = 0
    if min(ms) <= 1.02:
        hc = {k: v for k, v in (on.get("hc") or {}).items() if min(v) > 1.05}
        if not hc or not au:
            return None
        kay = min(hc, key=lambda k: abs(hc[k][0] - hc[k][2]))
        p1, _, p2 = pay_ayikla(hc[kay])
        kay = int(float(kay))
    else:
        p1, _, p2 = pay_ayikla(ms)
    toplam = 2.6
    if au:
        cz = min(au, key=lambda s: abs(float(s) - 2.5))
        alt, ust = au[cz]
        if alt > 1.0 and ust > 1.0:
            p_alt = adil([alt, ust])[0]
            sinir = math.floor(float(cz))
            lo, hi = 0.3, 9.0
            for _ in range(40):  # P(toplam ≤ sınır) = p_alt olacak toplam beklenti
                orta = (lo + hi) / 2
                if sum(pois(k, orta) for k in range(sinir + 1)) > p_alt:
                    lo = orta
                else:
                    hi = orta
            toplam = (lo + hi) / 2
    lo, hi = -toplam + 0.1, toplam - 0.1
    for _ in range(40):  # iki takımın kazanma ihtimali arasındaki fark oranlarınkiyle aynı olacak gol farkı
        d = (lo + hi) / 2
        lh, la = max(0.05, (toplam + d) / 2), max(0.05, (toplam - d) / 2)
        pk = sum(pois(i, lh) * pois(j, la) * ((i + kay > j) - (i + kay < j)) for i in range(16 if kay else 11) for j in range(16 if kay else 11))
        if pk < p1 - p2:
            lo = d
        else:
            hi = d
    d = (lo + hi) / 2
    return max(0.05, (toplam + d) / 2), max(0.05, (toplam - d) / 2)


# 22.12 (ikinci ölçüm): 15.631 maçın (11 lig, 5 sezon) gol, kırmızı kart ve değişiklik DAKİKALARINDAN öğrenildi. İlk 3 sezonda öğrenilip
# görmediği son 2 sezonda 15, 30, ..., 85. dakikalarda sınandı: maç sonucu log-kaybı her dakikada eskisinden düşük (70'te 0.6162 ->
# 0.6125, 85'te 0.4302 -> 0.4230); kırmızı kartlı maçlarda fark çok büyük (70'te 0.5365 -> 0.5127). Eski hesabın iki hatası:
# kırmızı kart gören takımın hızını x0.70, rakibini x1.20 sayıyordu (gerçek x0.53 ve x1.66); 90+ dakikaların golünü az sayıyordu
# (85. dakikadan sonra gollerin %13'ü geliyor, eski hesap %10 diyordu).
# Sıra: sabit, 2+ geride, 1 geride, 1 önde, 2+ önde, (dk-45)/45 x geride / önde / eşit, kırmızı kendi, kırmızı rakip, log(kendi/1.35), log(rakip/1.35)
HIZ = (-0.0211, 0.0225, 0.0632, -0.0771, -0.0882, 0.1488, -0.041, 0.0167, -0.6335, 0.5056, 0.0931, 0.0063)
# gollerin dakikalara payı: 1-44 doğrusal, 45 ve 90 uzatmalarıyla
DK_PAY = ([0.0] + [0.00879 + (0.00975 - 0.00879) * i / 43 for i in range(44)] + [0.0401]
          + [0.01101 + (0.01038 - 0.01101) * i / 43 for i in range(44)] + [0.08137])
# 22.12: 6 ligin son iki sezonunda (2.946 maç, 8.396 gol) goller eskiye göre geç geliyor: 76. dakikadan sonra %24.4 (eski pay %22.8),
# ilk 15 dakikada %12.5 (%13.4). Bir sezondan öğrenilip ötekinde sınandı: 60, 75 ve 85. dakikada sonuç, 0.5 ve 1.5 kalan gol hesaplarının
# 18'inde 16'sı iyileşti (küçük ama tutarlı). Gözlenen pay ile eski pay 3.000 gollük ağırlıkla ortalandı.
for _a, _b, _k in ((1, 15, 0.9472), (16, 30, 0.966), (31, 44, 0.9902), (45, 45, 1.075), (46, 60, 0.9974), (61, 75, 0.9923), (76, 89, 1.0464), (90, 90, 1.0612)):
    for _i in range(_a, _b + 1):
        DK_PAY[_i] *= _k
EN_GOL = 7
# 26.12 (Malut United 0-3 ve 0-4 gerideyken üç öneri, üçü de yattı): hesap 2+ geride olan takımı tek kalemde sayıyordu. 15.628 maçın
# dakikalarında 3 geride olan takım hesaptan %5, 4+ geride olan %21 az gol attı (ilk 3 sezonda 4+: x0.74, görmediği 2 sezonda x0.78);
# farkın neredeyse hepsi 75. dakikadan sonra (3 geride x0.87, 4+ geride x0.65): maç kopunca tempo ve uzatma düşüyor.
# (fark, 75'ten sonra mı) -> gol hızı çarpanı; az veride 1'e çekilmiş (50 gollük ön bilgi)
FARK_CARPAN = {(-3, False): 1.0, (-3, True): 0.88, (-4, False): 0.95, (-4, True): 0.73, (3, True): 0.97, (4, True): 0.885}


# 27.12: güçlü takım (S = log(kendi beklentisi / rakibinki), ±1.8) skora göre farklı davranıyor: eşitken sona doğru bastırıyor, öndeyken rahatlıyor.
# 15.628 maçın dakikalarından; ilk 3 sezonda öğrenilip görmediği 2 sezonda da aynı yönde (öndeyken gevşeme z -2.7 ve -3.7).
# Sıra: S x (eşit, geride, önde) maç başında; S x (eşit, geride, önde) 90'a doğru
GUC_SKOR = (-0.014, -0.060, -0.025, 0.050, -0.051, -0.085)


def guc_etkisi(S, f, g):
    """Gücü S olan takımın, skor farkı f iken (kendi açısından) gol hızına çarpanı; g: 45'ten sonra 0→1."""
    i = 0 if f == 0 else 1 if f < 0 else 2
    return math.exp(S * (GUC_SKOR[i] * (1 - g) + GUC_SKOR[3 + i] * g))


# 28.12: bir farkla geride olan takımın dönüp KAZANMA payı hesapta azdı: öğrenilen 15.631 maçın dışında kalan liglerde 7.516 devre arasında hesap %9.5,
# gerçek %10.8 (z 3.7); ortak liglerde %9.6 / %11.4 (z 4.5). Geridekinin kazandığı skorların ağırlığı x1.15 (öğrenilen 0.18'lik kaymanın kısılmışı);
# görmediği arşivlerde maç sonucu iyileşti (z 2.5, 2.3, bağımsız liglerde 1.5-2.0). Öndekinin payı 1 puan kadar iner
GERIDEN = math.exp(0.14)


def fark_carpani(f, s):
    return FARK_CARPAN.get((max(-4, min(4, f)), s >= 75), 1.0)


def tempo_carpani(lh, la, h, a, dk):
    """Kalan gol hızına çarpan: o ana dek beklenenden çok gol olduysa maç açıktır, az olduysa kapalıdır; dengesiz maç da hesaptan biraz golcü.
    28.12 (kullanıcı: "20'de 12 tutmuş, nerede hata yapmışsın bak"): 27.12'de yatan üç "Alt"ın üçü de ilk yarısında gol olan dengesiz maçtı. 15.631 maçın 25, 35,
    45, 60 ve 75. dakikasında öğrenildi (sezon dışarıda bırakılarak 5 sezonun 4'ünde kazandırdı, z 2.8); katsayılar 31.374 maçlık öteki arşivde hiç
    değiştirilmeden denendi, 5 sezonun 5'inde kazandırdı (alt/üst z 5.1, maç sonucu 4.0). Etki küçük: "Alt" ihtimali gol olmuş maçta 1-3 puan düşer."""
    if lh <= 0 or la <= 0:
        return 1.0
    bek = (lh + la) * sum(DK_PAY[:int(max(0, min(89, dk))) + 1])
    return math.exp(min(1.0, dk / 25) * (0.005 + 0.105 * math.log((h + a + 3) / (bek + 3)) + 0.031 * min(2.0, abs(math.log(lh / la)))))


KADIN_PAY = ((1, 15, 1.083), (16, 30, 1.049), (31, 44, 0.995), (45, 45, 0.919), (46, 60, 1.015), (61, 75, 1.02), (76, 89, 0.963), (90, 90, 0.839))


def kadin_carpani(dk):
    """Kadın maçında kalan gollerin genele oranı. 28.12: 19.465 golün %21.4'ü 75. dakikadan sonra (erkeklerde 207 bin golün %23.2'si), çünkü uzatma kısa."""
    kalan = [(DK_PAY[i], DK_PAY[i] * k) for a, b, k in KADIN_PAY for i in range(a, b + 1) if i > dk]
    return sum(y for _, y in kalan) / max(1e-9, sum(x for x, _ in kalan))


def dagilim(lh, la, dk, h, a, kh, ka, ek=(1.0, 1.0), bitis=90, geriden=None):
    """Kalan sürenin gol dağılımı, dakika dakika (hız her golden sonra yeni skora göre değişir). Döner: {"J": [ev golü][dep golü]
    ihtimalleri, "ilk": (sıradaki golü ev atar, dep atar), "rh", "ra": beklenen kalan goller}. ek: kadro çarpanları; bitis: 45 ise ilk yarının kalanı."""
    t0 = max(1, min(89, int(dk)))
    c = [k * e * math.exp(HIZ[0] + HIZ[8] * min(2, x) + HIZ[9] * min(2, y) + HIZ[10] * math.log(k / 1.35) + HIZ[11] * math.log(r / 1.35))
         for k, r, x, y, e in ((lh, la, kh, ka, ek[0]), (la, lh, ka, kh, ek[1]))]
    J = [[0.0] * EN_GOL for _ in range(EN_GOL)]
    J[0][0] = 1.0
    ilk = [0.0, 0.0]
    f0 = h - a
    S = max(-1.8, min(1.8, math.log(max(0.05, lh) / max(0.05, la))))
    for s in range(t0, bitis):
        g, w = max(0.0, (s - 45) / 45), DK_PAY[s + 1]
        et = {-2: HIZ[1] + g * HIZ[5], -1: HIZ[2] + g * HIZ[5], 0: g * HIZ[7], 1: HIZ[3] + g * HIZ[6], 2: HIZ[4] + g * HIZ[6]}
        pe = {f: 1 - math.exp(-c[0] * w * math.exp(et[max(-2, min(2, f))]) * fark_carpani(f, s) * guc_etkisi(S, f, g)) for f in range(-4, 5)}
        pd = {f: 1 - math.exp(-c[1] * w * math.exp(et[max(-2, min(2, f))]) * fark_carpani(f, s) * guc_etkisi(-S, f, g)) for f in range(-4, 5)}
        N = [[0.0] * EN_GOL for _ in range(EN_GOL)]
        for i in range(EN_GOL):
            for j in range(EN_GOL):
                q = J[i][j]
                if q < 1e-12:
                    continue
                f = max(-4, min(4, f0 + i - j))
                x, y = pe[f], pd[-f]
                i2, j2 = min(EN_GOL - 1, i + 1), min(EN_GOL - 1, j + 1)
                N[i][j] += q * (1 - x) * (1 - y)
                N[i2][j] += q * x * (1 - y)
                N[i][j2] += q * y * (1 - x)
                N[i2][j2] += q * x * y
                if i == j == 0:
                    ilk[0] += q * (x * (1 - y) + x * y / 2)
                    ilk[1] += q * (y * (1 - x) + x * y / 2)
        J = N
    if bitis == 90 and abs(f0) == 1:
        J = [[J[i][j] * ((GERIDEN if geriden is None else geriden) if (f0 + i - j) * f0 < 0 else 1.0) for j in range(EN_GOL)] for i in range(EN_GOL)]
        t_ = sum(map(sum, J))
        J = [[x_ / t_ for x_ in y_] for y_ in J]
    return {"J": J, "ilk": ilk, "rh": sum(i * J[i][j] for i in range(EN_GOL) for j in range(EN_GOL)),
            "ra": sum(j * J[i][j] for i in range(EN_GOL) for j in range(EN_GOL))}


def kosul(st, sov, n, h, a):
    """Seçeneğin tuttuğu son skorlar: f(H, A) -> bool. h, a: şu anki skor. Tanımadığım pazarda None. 22.12'de 15 canlı maçın
    oranlarıyla doğrulandı: handikap (12, 896) ve takım alt/üstü (203, 207) maçın bütününe göre; eksi handikap ev sahibine yazılır."""
    n = str(n)
    if st == 4:  # maç sonucu
        return {"1": lambda H, A: H > A, "0": lambda H, A: H == A, "2": lambda H, A: H < A}.get(n)
    if st == 23:  # maçın kalanını kim kazanır
        return {"1": lambda H, A: H - h > A - a, "0": lambda H, A: H - h == A - a, "2": lambda H, A: H - h < A - a}.get(n)
    if st in (12, 896) and sov not in (None, ""):  # handikaplı maç sonucu
        try:
            k = float(sov)
        except ValueError:
            return None
        return {"1": lambda H, A: H + k > A, "0": lambda H, A: H + k == A, "2": lambda H, A: H + k < A}.get(n)
    if st == 129:  # çifte şans
        return {"1 ve 0": lambda H, A: H >= A, "1 ve 2": lambda H, A: H != A, "0 ve 2": lambda H, A: H <= A}.get(n)
    if st in (14, 18, 203, 207) and sov:  # alt/üst: toplam, ev sahibi, deplasman
        L = float(sov)
        g = {203: lambda H, A: H, 207: lambda H, A: A}.get(st, lambda H, A: H + A)
        return {"Alt": lambda H, A: g(H, A) < L, "Üst": lambda H, A: g(H, A) > L}.get(n)
    if st == 131:  # karşılıklı gol
        return {"Var": lambda H, A: H > 0 and A > 0, "Evet": lambda H, A: H > 0 and A > 0,
                "Yok": lambda H, A: H == 0 or A == 0, "Hayır": lambda H, A: H == 0 or A == 0}.get(n)
    if st == 708:  # maç sonucu ve karşılıklı gol
        x = n.split(" ve ")
        if len(x) != 2 or x[0] not in ("1", "0", "2") or x[1] not in ("Var", "Yok"):
            return None
        s, k = kosul(4, None, x[0], h, a), kosul(131, None, x[1], h, a)
        return lambda H, A: s(H, A) and k(H, A)
    if st == 868:  # maç skoru
        x = n.split(":")
        if len(x) != 2 or not all(y.strip().isdigit() for y in x):
            return None
        u_, v_ = int(x[0]), int(x[1])
        return lambda H, A: (H, A) == (u_, v_)
    return None


def ihtimal(st, sov, n, h, a, D):
    """Canlı pazardaki seçeneğin hesaplanan ihtimali; tanımadığım pazarda None."""
    J = D["J"]
    if st == 34:  # sıradaki golü kim atar
        return {"1": D["ilk"][0], "2": D["ilk"][1], "Olmaz": J[0][0]}.get(str(n))
    f = kosul(st, sov, n, h, a)
    return sum(J[i][j] for i in range(EN_GOL) for j in range(EN_GOL) if f(h + i, a + j)) if f else None


def sonuc_kumesi(st, sov, n, h, a):
    """Seçeneğin tuttuğu skorların kümesi. Kümesi aynı olan iki seçenek aynı bahistir (adı ve oranı farklı olsa da)."""
    if st == 34 and str(n) == "Olmaz":
        return frozenset({(0, 0)})
    f = kosul(st, sov, n, h, a)
    return frozenset((i, j) for i in range(10) for j in range(10) if f(h + i, a + j)) if f else (st, str(sov), str(n))


def canli_ihtimaller(sec, p, kat=1.0):
    """Oranlardan İddaa'nın kendi ihtimali. 1.00 yazılan seçenek ya artık imkânsızdır (hesaba katılmaz) ya da neredeyse kesindir
    (oranı bilinmez): o zaman canlı pazarın tipik payı (%24) düşülür. kat: çifte şansta 2 (her sonuç iki seçenekte tutar)."""
    kalan = [i for i, (_, od) in enumerate(sec) if od > 1.0 or (p[i] is None or p[i] >= 0.01)]
    if len(kalan) >= 2 and all(sec[i][1] > 1.0 for i in kalan):
        q = dict(zip(kalan, adil([sec[i][1] for i in kalan])))
        return [min(0.99, kat * q[i]) if i in q else None for i in range(len(sec))]
    return [1 / (od * 1.24) if od > 1.0 else None for _, od in sec]


def fikir(st, n, h, a):
    """Bahsin dayandığı fikir: hangi takımın lehine (0/1) ya da "az gol" / "çok gol". 0-1'de "biri gol atamaz" da deplasman lehinedir."""
    y = lehine(st, n)
    if y is not None:
        return y
    n = str(n)
    if st == 4 and n == "0" and h != a:  # beraberlik gerideki takımın golünü ister, "az gol" değildir
        return 0 if h < a else 1
    if st == 131:
        if n in ("Yok", "Hayır"):
            return 1 if h == 0 and a > 0 else 0 if a == 0 and h > 0 else "az gol"
        return 0 if h == 0 and a > 0 else 1 if a == 0 and h > 0 else "çok gol"
    return "az gol" if n in ("Alt", "Olmaz", "0") else "çok gol" if n == "Üst" else n


def lehine(st, n):
    """Seçenek hangi takımın lehine (0 ev, 1 deplasman) ya da None."""
    n = str(n)
    if st in (4, 23, 34, 12, 896, 708):
        return {"1": 0, "2": 1}.get(n[:1])
    if st == 129:
        return {"1 ve 0": 0, "0 ve 2": 1}.get(n)
    return {203: 0, 207: 1}.get(st) if n == "Üst" else None


# --- kadro: ilk 11, oyuncu değerleri, değişiklikler (kullanıcı isteği 22.12) ---
OYUNCU = KLASOR / "oyuncular.json"
_DEPO, _KADRO = {}, {}


def ad_kodlari(ad):
    """"M.Icardi" ile "Mauro Icardi" aynı kodu alsın: baş harf + soyad (son sözcük) ve baş harf + kalan sözcükler."""
    s = str(ad or "").replace("ı", "i").replace("İ", "I").replace("ø", "o").replace("Ø", "O").replace("ł", "l").replace("Ł", "L") \
        .replace("đ", "d").replace("Đ", "D").replace("ß", "ss").replace("æ", "ae")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    v = [x for x in "".join(ch if ch.isalpha() else " " for ch in s).split() if x]
    if not v:
        return []
    if len(v) == 1:
        return [v[0]]
    return list(dict.fromkeys([f"{v[0][0]} {v[-1]}", f"{v[0][0]} {' '.join(v[1:])}"]))


def oyuncu_deposu():
    """Açık veri setinden (Transfermarkt, CC0) oyuncuların piyasa değeri: {"kulup": {no: [ad, en değerli 14 oyuncunun değerleri]},
    "oyuncu": {kod: [[kulüp no, değer (100 bin avro)]]}}. Veri seti Haziran 2026'dan beri yenilenmedi: yaz transferlerini kulüp eşlemesi
    (kadronun çoğunluğu) ve tek adaylı ad eşlemesi karşılar. İndirilemezse eskisiyle, o da yoksa boş devam eder."""
    if _DEPO:
        return _DEPO
    try:
        d = json.loads(OYUNCU.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    if not d.get("kulup") or time.time() - d.get("t", 0) > 7 * 86400:
        try:
            istek = urllib.request.Request(u.TM_VERI + "players.csv.gz", headers={"User-Agent": "Mozilla/5.0 (kupon-uygulamasi; kisisel)"})
            with urllib.request.urlopen(istek, timeout=180) as r:
                ham = r.read()
            kulup, oyuncu = {}, {}
            satir = list(csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(ham)), encoding="utf-8", errors="replace")))
            yil = max((int(x["last_season"]) for x in satir if (x.get("last_season") or "").isdigit()), default=0)
            for x in satir:
                try:
                    if int(x.get("last_season") or 0) < yil or not x.get("market_value_in_eur"):
                        continue
                    v = round(float(x["market_value_in_eur"]) / 1e5)
                except ValueError:
                    continue
                no = x.get("current_club_id")
                kulup.setdefault(no, [x.get("current_club_name") or "", []])[1].append(v)
                for k in ad_kodlari(x.get("name")):
                    oyuncu.setdefault(k, []).append([no, v])
            d = {"t": time.time(), "kulup": {a_: [ad, sorted(v, reverse=True)[:14]] for a_, (ad, v) in kulup.items() if len(v) >= 14}, "oyuncu": oyuncu}
            OYUNCU.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"Oyuncu değerleri: {len(d['kulup'])} kulüp, {len(oyuncu)} ad kodu")
        except Exception as h:
            print(f"Oyuncu değerleri indirilemedi: {type(h).__name__}")
    _DEPO.update(d or {"kulup": {}, "oyuncu": {}})
    return _DEPO


def kulup_degeri(ps):
    """Kadrodaki adların çoğunun oynadığı kulüp ve oyuncu değerleri: (kulüp adı, {oyuncu adı: değer}, en değerli 11 toplamı) ya da None."""
    depo = oyuncu_deposu()
    say = {}
    for x in ps:
        for no in {no for k in ad_kodlari(x.get("n")) for no, _ in depo["oyuncu"].get(k, [])}:
            say[no] = say.get(no, 0) + 1
    if not say:
        return None
    no = max(say, key=say.get)
    if say[no] < 6 or no not in depo["kulup"]:
        return None
    v, yeni = {}, []
    for x in ps:
        ad_ = {(n_, d) for k in ad_kodlari(x.get("n")) for n_, d in depo["oyuncu"].get(k, [])}
        d_ = [d for n_, d in ad_ if n_ == no]
        if d_:
            v[x.get("n")] = max(d_)
        elif len(ad_) == 1:  # yazın gelen oyuncu: veri setinde eski kulübünde
            v[x.get("n")] = next(iter(ad_))[1]
            yeni.append(v[x.get("n")])
    return depo["kulup"][no][0], v, sum(sorted(depo["kulup"][no][1] + yeni)[-11:])


def kadro_oku(kid, mpi):
    """İddaa'nın kadro servisi (4 dakikada bir): iki takımın açıklanan ilk 11'i, ilk 11'in değerinin takımın en değerli 11'ine oranı
    ("pay"), maçtaki değişiklikler. Kadro yoksa None."""
    x = _KADRO.get(kid)
    if x and time.time() - x[0] < 240:
        return x[1]
    d = {}
    for no in dict.fromkeys(k for k in (kid, mpi) if k and k != "None"):
        try:
            d = al(f"{ISTAT}/lineup/{no}").get("data") or {}
        except Exception:
            d = {}
        if (d.get("h") or {}).get("p"):
            break
    sonuc = []
    for yan in ("h", "a"):
        ps = [y for y in (d.get(yan) or {}).get("p") or [] if isinstance(y, dict) and y.get("n")]
        ilk = [y for y in ps if y.get("r") is False and not (y.get("i") or y.get("s") or y.get("m"))]
        if len(ilk) != 11:
            _KADRO[kid] = (time.time(), None)
            return None
        kd = kulup_degeri(ps)
        deg = kd[1] if kd else {}
        bilinen = [deg[y["n"]] for y in ilk if y["n"] in deg]
        pay = (sum(bilinen) * 11 / len(bilinen) / kd[2]) if kd and len(bilinen) >= 8 and kd[2] > 0 else None
        hucum = lambda y: y.get("p") == "Hücum" or any(k in str(y.get("lp") or "") for k in ("Santrafor", "Kanat", "Forvet", "Ofansif"))
        savunma = lambda y: y.get("p") == "Savunma"
        hu = de = kal = 0.0
        giren, tablo, deg_ = [], {y["n"]: y for y in ps}, []
        for y in ps:
            s = (y.get("act") or {}).get("sin")
            if not isinstance(s, dict):
                continue
            c = tablo.get(s.get("n")) or {}
            hu += hucum(y) - hucum(c)
            de += savunma(y) - savunma(c)
            if y["n"] in deg and s.get("n") in deg:
                kal += max(-2.5, min(2.5, math.log(max(1, deg[y["n"]])) - math.log(max(1, deg[s["n"]]))))
            giren.append((int(s.get("m") or 0), y["n"], y.get("p") or "", s.get("n") or ""))
            deg_.append((int(s.get("m") or 0), y["n"], y.get("p") or "", s.get("n") or "", c.get("p") or ""))
        sonuc.append({"ilk": [y["n"] for y in ilk], "no": {y["n"]: y.get("j") for y in ilk}, "kulup": kd[0] if kd else None, "pay": pay, "hu": max(-2, min(3, hu)), "de": max(-2, min(3, de)), "kal": kal,
                      "giren": sorted(giren), "deg": sorted(deg_),
                      # kadrodaki en değerli 3 oyuncudan şu an sahada olmayanlar (yalnız değerlerin çoğu biliniyorsa)
                      "disarida": [n_ for n_ in sorted(deg, key=lambda n_: -deg[n_])[:3]
                                   if n_ not in ({y["n"] for y in ilk} | {g_[1] for g_ in giren}) - {g_[3] for g_ in giren}]
                      if len(bilinen) >= 8 else []})
    _KADRO[kid] = (time.time(), sonuc)
    return sonuc


def kadro_carpani(kd, dk):
    """Değişikliklerin hıza etkisi: hücumcu fazlası x1.044, savunmacı fazlası x0.968, giren oyuncunun değeri (log) x1.009. Sınamada
    ancak 75. dakikadan sonra işe yaradı (önce uygulanınca isabeti düşürdü: rakip de karşılık veriyor)."""
    if not kd or dk < 75:
        return 1.0, 1.0
    return tuple(max(0.85, min(1.18, math.exp(0.0429 * k["hu"] - 0.0321 * k["de"] + 0.0093 * max(-4, min(4, k["kal"]))))) for k in kd)


def kadro_gecmisi(durum, kid, kd, adlar):
    """Her takımın gördüğümüz ilk 11'leri (son 15 maç). 4+ maçtan sonra "alışılmış 11'den kaç kişi sahada" (rotasyonun asıl ölçüsü)
    hesaplanır: k["bilinen"] = (sahadaki alışılmış oyuncu, görülen maç)."""
    g = durum.setdefault("kadro_g", {})
    for k, ad in zip(kd, adlar):
        v = g.setdefault(ad, [])
        once = [x for x in v if x[0] != kid]
        if len(once) >= 4:
            say = Counter(o for x in once for o in x[1])
            k["bilinen"] = (len(set(k["ilk"]) & {o for o, _ in say.most_common(11)}), len(once))
        if len(once) == len(v):
            v.append([kid, k["ilk"], round(time.time())])
            del v[:-15]


# 24.12 (kullanıcı: "Türkiye'nin kupa maçları da bildirimde olsun"): maçlar izleniyordu ama "kadro kalitesi bilinmiyor" diye hepsi
# eleniyordu. İddaa ilk 11'i veriyor; takımın as 11'i ise ESPN'de: her oyuncunun bu sezon ligde kaç maça ilk 11 başladığı.
KUPA_LIG = ((r"türkiye|turkiye|ziraat", "tur.1"), (r"ingiltere|\bfa cup|carabao|efl", "eng.1"), (r"ispanya|kral", "esp.1"),
            (r"italya|coppa", "ita.1"), (r"almanya|dfb|pokal", "ger.1"), (r"fransa", "fra.1"), (r"hollanda", "ned.1"), (r"portekiz", "por.1"))


def as_kadro(durum, ad, lig):
    """Takımın bu sezon ligde ilk 11 başlama sayıları: {"ilk": [(ad kodları, başlama)], "mac": n} ya da None (o ligde değil)."""
    kod = next((k for r_, k in KUPA_LIG if re.search(r_, lig or "", re.I)), None)
    if not kod:
        return None
    g = durum.setdefault("espn_as", {})
    x = g.get(f"{kod}|{ad}")
    if x and time.time() - x["t"] < (3 * 86400 if x["v"] else 6 * 3600):
        return x["v"]
    v = None
    t_ = g.get(f"_{kod}")
    if not t_ or time.time() - t_["t"] > 7 * 86400:
        j = u._espn_al(kod, "teams")
        tl = [y.get("team") or {} for s_ in j.get("sports") or [] for l_ in s_.get("leagues") or [] for y in l_.get("teams") or []]
        t_ = g[f"_{kod}"] = {"t": time.time(), "v": [[str(y.get("id") or ""), y.get("displayName") or "", y.get("shortDisplayName") or ""] for y in tl]}
    tid = next((y[0] for kesin in (True, False) for y in t_["v"] if any(n_ and u._ayni_takim(n_, ad, kesin) for n_ in y[1:])), None)
    if tid:
        ilk = []
        for a_ in u._espn_al(kod, f"teams/{tid}/roster").get("athletes") or []:
            for b_ in (a_.get("items") if isinstance(a_.get("items"), list) else [a_]):
                st_ = u._espn_sayilar(b_.get("statistics") or {})
                kodlar = ad_kodlari(b_.get("displayName") or b_.get("fullName"))
                if kodlar:
                    ilk.append([kodlar, int(st_.get("appearances") or 0) - int(st_.get("subIns") or 0), str(b_.get("jersey") or "")])
        ilk.sort(key=lambda p_: -p_[1])
        mac = round(sum(p_[1] for p_ in ilk) / 11)
        if mac >= 4 and len(ilk) >= 14:
            v = {"ilk": ilk, "mac": mac}
    g[f"{kod}|{ad}"] = {"t": time.time(), "v": v}
    return v


def turlar_yaz(durum, ad):
    """Aynı satır nöbette bir kez yazılsın."""
    if ad in _YAZILAN:
        return False
    _YAZILAN.add(ad)
    return True


_YAZILAN = set()


def as_kadro_isle(durum, kd, adlar, lig):
    """k["bilinen"] = (sahadaki as oyuncu, maç). As 11 = ligde en çok ilk 11 başlayan 11 oyuncu. İlk 11'in en az 7'si ESPN kadrosunda
    bulunamazsa (ad uyuşmazlığı) bilinmiyor sayılır: yanlış "yedek" damgası vurulmaz."""
    for k, ad in zip(kd, adlar):
        if k.get("bilinen"):
            continue
        try:
            a_ = as_kadro(durum, ad, lig)
        except Exception as h_:
            print(f"As kadro alınamadı ({ad}): {type(h_).__name__}: {str(h_)[:80]}")
            continue
        if not a_:
            continue
        yer, forma = {}, {}
        for i, (kodlar, _, no) in enumerate(a_["ilk"]):
            for c in kodlar:
                yer.setdefault(c, i)
            if no:
                forma.setdefault(no, i)
        i_ = [min((yer[c] for c in ad_kodlari(n_) if c in yer), default=None) for n_ in k["ilk"]]
        # adı farklı yazılan oyuncu (Rhaldney / R.N.Gomes): forma numarasıyla, başka bir oyuncuyla eşleşmemişse
        for q, n_ in enumerate(k["ilk"]):
            f_ = forma.get(str((k.get("no") or {}).get(n_) or ""))
            if i_[q] is None and f_ is not None and f_ not in i_:
                i_[q] = f_
        k["espn"] = sum(x is not None for x in i_)
        if k["espn"] >= 7:
            k["bilinen"] = (sum(x is not None and x < 11 for x in i_), a_["mac"])


def yedek_agirlikli(k):
    """İlk 11 takımın alışılmış 11'inden çok farklı mı: görülen maçlara göre en çok 5 kişi aynı, ya da değeri yarısının altında."""
    if k.get("bilinen"):
        return k["bilinen"][0] <= 5
    return k.get("pay") is not None and k["pay"] < 0.5


def kadro_yazisi(kd, ev, dep):
    if not kd:
        return ""
    v = []
    for k, ad in zip(kd, (ev, dep)):
        s = (f"{ad} ilk 11'inin değeri, takımın en değerli 11'ine göre %{100 * min(1, k['pay']):.0f}" + (" (yedek ağırlıklı)" if yedek_agirlikli(k) else "")
             if k["pay"] is not None else f"{ad} ilk 11'i açıklandı, oyuncu değeri verisi yok")
        if k.get("bilinen"):
            s += f"; alışılmış 11'inden {k['bilinen'][0]} kişi sahada"
        if k["giren"]:
            s += "; giren: " + ", ".join(f"{m_}' {g_} ({c_} çıktı)" for m_, g_, _, c_ in k["giren"][-3:])
        v.append(s)
    return "Kadro: " + ". ".join(v) + "."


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
    if st in (12, 896):
        k = int(float(sov))
        return f"Handikaplı maç sonucu ({ev} {k:+d}) {n}"
    if st == 129:
        return f"Çifte şans {n}"
    if st in (203, 207):
        return f"{ev if st == 203 else dep} {sov} {n} (maç boyu)"
    if st == 708:
        return f"Maç sonucu ve karşılıklı gol: {n}"
    if st == 868:
        return f"Maç skoru {n}"
    return n


ISTAT = "https://statisticsv2.iddaa.com/statistics/soccer"
_BASKI, _ICGORU = {}, {}  # canlı maç no -> (zaman, veri): 3 dakika (baskı) ve 5 dakika (içgörü) önbellek


def momentum(kid):
    """İddaa'nın dakika dakika baskı listesi (3 dakikada bir yenilenir)."""
    x = _BASKI.get(kid)
    if not x or time.time() - x[0] > 180:
        try:
            mo = (al(f"{ISTAT}/momentum/{kid}").get("data") or {}).get("mo") or []
        except Exception:
            mo = []
        x = _BASKI[kid] = (time.time(), mo)
    return x[1]


def baski(kid, dk):
    """İddaa'nın dakika dakika baskı (momentum) verisi: son 10 dakikada ev sahibinin baskı payı (0-1) ya da None."""
    son = [y for y in momentum(kid) if isinstance(y, dict) and dk - 10 <= (y.get("m") or 0) <= dk]
    h_, a_ = sum(y.get("h") or 0 for y in son), sum(y.get("a") or 0 for y in son)
    return h_ / (h_ + a_) if len(son) >= 5 and h_ + a_ > 0 else None


def baski_toplam(kid, dk):
    """Maçın başından bu yana ev sahibinin baskı payı (0-1); 15 dakikadan az veri varsa None. Önce baski() çağrılmış olmalı."""
    x = _BASKI.get(kid)
    v = [y for y in (x[1] if x else []) if isinstance(y, dict) and 0 < (y.get("m") or 0) <= dk]
    h_, a_ = sum(y.get("h") or 0 for y in v), sum(y.get("a") or 0 for y in v)
    return h_ / (h_ + a_) if len(v) >= 15 and h_ + a_ > 0 else None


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
    ligler = u.iddaa_ligleri()
    for e in olaylar:
        if not e.get("d") or not (simdi.timestamp() - 600 <= e["d"] <= simdi.timestamp() + 30 * 3600):
            continue
        x = {"ad": f"{e.get('hn')} - {e.get('an')}", "d": e["d"], "t": simdi.timestamp(), "au": {}, "lig": ligler.get(str(e.get("ci")), "")}
        for m in e.get("m") or []:
            kod = f"{m.get('t')}_{m.get('st')}"
            o = {str(y.get("n")): y.get("odd") for y in m.get("o") or []}
            if kod == "1_1" and all(o.get(k) for k in ("1", "0", "2")):
                x["ms"] = [o["1"], o["0"], o["2"]]
            elif kod == "2_101" and m.get("sov") and o.get("Alt") and o.get("Üst"):
                x["au"][str(m["sov"])] = [o["Alt"], o["Üst"]]
            elif kod == "2_100" and m.get("sov") and all(o.get(k) for k in ("1", "0", "2")):
                x.setdefault("hc", {})[str(m["sov"])] = [o["1"], o["0"], o["2"]]
        if x.get("ms") and min(x["ms"]) <= 1.02 and not x["au"] and e["d"] <= simdi.timestamp() + 4 * 3600:
            try:  # alt/üst çizgisi bu maçlarda listede yok, maç sayfasında var
                for m in (al(f"{SITE}/event/{e['i']}").get("data") or {}).get("m") or []:
                    o = {str(y.get("n")): y.get("odd") for y in m.get("o") or []}
                    if f"{m.get('t')}_{m.get('st')}" == "2_101" and m.get("sov") and o.get("Alt") and o.get("Üst"):
                        x["au"][str(m["sov"])] = [o["Alt"], o["Üst"]]
            except Exception as h_:
                print(f"Maç sayfası okunamadı ({x['ad']}): {type(h_).__name__}")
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


def oncelik(simdi):
    """Bildirim önceliği: 01.00-09.00 arası telefona sessiz düşer (ntfy 2: ses ve titreşim yok), öbür saatlerde sesli (4)."""
    return 2 if 1 <= simdi.hour < 9 else 4


def bitis_oku(sc):
    """Bitmiş maçın 90 dakikalık skoru. "r" normal sürenin, "c" ekrandaki skor. Uzatma golü varsa ve ikisi aynıysa hangisinin 90
    dakika olduğu bilinmez: None (bahis sonuçlandırılmaz). Penaltılar "pe"de, skora karışmıyor (22.12 Notts County - Blackpool)."""
    sk = skor_oku(sc)
    if not sk or (sk[5] or 0) < 6 or 0 < sk[2] < 85:  # 27.12: servis maç oynanırken arada "bitti" diyebiliyor (Kilmarnock 6. dk 0-0, gerçek 1-4)
        return None
    ht, at = sc.get("ht") or {}, sc.get("at") or {}
    r = (ht.get("r"), at.get("r"))
    if None in r:
        return None if int(ht.get("et") or 0) + int(at.get("et") or 0) else sk
    if int(ht.get("et") or 0) + int(at.get("et") or 0) and (int(r[0]), int(r[1])) == sk[:2]:
        return None
    return (int(r[0]), int(r[1]), *sk[2:])


def sayilar(sc):
    """Skor kutusundan iki takımın sayıları: {"g": gol, "s": sarı, "r": kırmızı, "k": korner} (olmayan None)."""
    v = []
    for yan in ("ht", "at"):
        x = (sc or {}).get(yan) or {}
        v.append({"g": x.get("c"), "s": x.get("yc"), "r": x.get("rc"), "k": x.get("co")})
    return sahte_sifir(v, int((sc or {}).get("min") or 0))


def sahte_sifir(v, dk):
    """İddaa bazı liglerde korneri (kimisinde sarı kartı da) saymıyor ama boş bırakmak yerine 0 yazıyor. 27.12 denetimi: sonuna dek izlenen 464 maçın
    29'unda korner 0-0 kalmış, ESPN aynı maçlarda 5-20 korner gösteriyor (Kilmarnock - Rangers 7-13). 30. dakikada hâlâ 0-0 ise "bilinmiyor" yazılır."""
    if dk >= 30 and not any(int(x.get("k") or 0) for x in v):
        for x in v:
            x["k"] = None
        if dk >= 60 and not any(int(x.get("s") or 0) for x in v):
            for x in v:
                x["s"] = None
    return v


def saat_duzelt(dk, onceki, simdi):
    """İddaa'nın saati ikinci yarıda bir an 45'e dönebiliyor (22-25.12: 553 maçın 7'si; Dodoma - Young Africans 0-3 iken 45 görünüyordu, gerçekte
    70. dakikaydı). Kalan süre yanlış hesaplanmasın: son görülen dakikaya geçen süre eklenir."""
    if onceki and len(onceki) > 7 and onceki[7] == 3 and onceki[2] >= 52 and dk <= 46:
        return max(onceki[2], min(90, onceki[2] + int((simdi.timestamp() - onceki[3]) / 60)))
    return dk


def dilim(dk):
    return next(i for i, s in enumerate(DILIM) if dk < s)


def defter_isle(defter, e, sc, dk, simdi, lb):
    """Kullanıcı isteği (21.12): "canlıda verileri kaydetsin, takımların hangi dakikadan dakikaya performansı değişiyor
    öğrensin; sağdan soldan toplamaya gerek kalmaz, daha güvenilir olur". Her turda (dakikada bir) skor kutusundaki
    sayılar öncekiyle karşılaştırılır; artan her gol, korner, sarı ve kırmızı kart dakikasıyla deftere yazılır."""
    kid = str(e.get("i"))
    mac = defter.setdefault(kid, {"ev": e.get("hn"), "dep": e.get("an"), "gun": f"{simdi:%Y-%m-%d}", "mpi": str(e.get("mpi") or ""),
                                  "t": simdi.timestamp(), "lb": None, "o": [], "son": None, "bitti": False})
    if lb and not mac["lb"]:
        mac["lb"] = [round(lb[0], 3), round(lb[1], 3)]
    yeni = sayilar(sc)
    once = mac["son"]
    for tur in ("k", "s", "r") if once else ():  # kaynak bir an boş dönerse son görülen sayı silinmesin
        if None in (yeni[0].get(tur), yeni[1].get(tur)) and sum(int(once[i].get(tur) or 0) for i in (0, 1)):
            yeni[0][tur], yeni[1][tur] = once[0].get(tur), once[1].get(tur)
    if once:
        # 22.12: İddaa'nın sayıları arada düşüp geri çıkıyor; her çıkış yeni olay sanılıyordu (33 maçta 4.155 olay). Artık olay
        # yalnız o maçta görülen en yüksek sayı aşılınca yazılır; iptal edilen gol iki tur üst üste görülünce silinir.
        en = mac.setdefault("en", [{k_: int(once[i].get(k_) or 0) for k_ in ("g", "k", "s", "r")} for i in (0, 1)])
        for i in (0, 1):
            for tur in ("g", "k", "s", "r"):
                b_ = yeni[i].get(tur)
                if b_ is None:
                    continue
                b_ = int(b_)
                if b_ > en[i][tur]:
                    for _ in range(min(3, b_ - en[i][tur])):
                        mac["o"].append([dk, tur, i])
                    en[i][tur] = b_
                elif tur == "g" and b_ == en[i][tur] - 1 and int(once[i].get(tur) or 0) == b_ and b_ + int(yeni[1 - i].get(tur) or 0) > 0:
                    x = next((o for o in reversed(mac["o"]) if o[1] == "g" and o[2] == i), None)
                    if x:
                        mac["o"].remove(x)
                    en[i][tur] = b_
        # tek golün iptali skoru 0-0'a döndürür; sayaç sıfırlanması da öyle görünür. Dört tur üst üste 0-0 ise ve öbür sayılar düşmediyse gol iptaldir
        # (27.12 denetimi: Standard Liege - Union 43. dakikadaki iptal gol defterde kalmış, 79. dakikadaki gerçek gol yazılmamıştı)
        if en[0]["g"] + en[1]["g"] == 1 and None not in (yeni[0].get("g"), yeni[1].get("g")) and not int(yeni[0]["g"]) + int(yeni[1]["g"]) and dk < 88 \
                and all(int(yeni[i].get(tur) or 0) >= en[i][tur] for i in (0, 1) for tur in ("k", "s")):
            mac["sifir"] = mac.get("sifir", 0) + 1
            if mac["sifir"] >= 4:
                mac["o"] = [o for o in mac["o"] if o[1] != "g"]
                en[0]["g"] = en[1]["g"] = 0
        else:
            mac.pop("sifir", None)
    elif dk <= 3:
        mac["bas"] = True  # maçı başından izledik: defterdeki dakikalar eksiksiz
        for i in (0, 1):  # ilk bakışta gol olmuşsa o da yazılır (27.12)
            mac["o"] += [[dk, "g", i]] * min(3, int(yeni[i].get("g") or 0))
    mac["son"] = yeni
    mac["dk"] = dk
    mac["st"] = simdi.timestamp()
    # dakika dakika baskı maç sırasında da saklanır (İddaa maç bitince vermeyebiliyor): 5 dakikada bir
    # gücü bilinmeyen maçın baskısı hesapta kullanılmıyor; onu kayıt defteri (arsiv.py) maç bitince bir kez alır
    if mac["lb"] and dk >= 5 and dk - mac.get("mo_dk", -99) >= 5:
        try:
            mo = momentum(kid)
            v = [[y.get("m"), y.get("h"), y.get("a")] for y in mo if isinstance(y, dict) and y.get("m") is not None]
            if len(v) >= len(mac.get("mo") or []):
                mac["mo"] = v
            mac["mo_dk"] = dk
        except Exception:
            mac["mo_dk"] = dk


def defter_bitir(defter, kid, simdi):
    """Biten maç: dakika dakika baskı (momentum) bir kez alınır, dilimlere göre ev sahibinin baskı payı yazılır."""
    mac = defter.get(kid)
    if not mac or mac.get("bitti"):
        return
    mac["bitti"] = True
    try:
        mo = (al(f"{ISTAT}/momentum/{kid}").get("data") or {}).get("mo") or []
    except Exception:
        mo = []
    if len(mo) < len(mac.get("mo") or []):  # maç sırasında saklanan daha dolu
        mo = [{"m": m_, "h": h_, "a": a_} for m_, h_, a_ in mac["mo"]]
    pay = []
    for i in range(len(DILIM)):
        alt_ = DILIM[i - 1] if i else 0
        x = [y for y in mo if isinstance(y, dict) and alt_ <= (y.get("m") or 0) < DILIM[i]]
        h_, a_ = sum(y.get("h") or 0 for y in x), sum(y.get("a") or 0 for y in x)
        pay.append(round(h_ / (h_ + a_), 3) if h_ + a_ > 0 else None)
    mac["baski"] = pay


def profil_kur(defter):
    """Takım dakika profilleri (yalnız başından sonuna izlenen, maç öncesi gücü bilinen maçlar): her takımın dilim
    dilim attığı ve yediği gol, beklenene göre (maç öncesi oranlardan beklenen gol × golün o dilime düşen payı); korner,
    kart ve baskı payı. Ligin (bütün defterin) dilim payları da defterden öğrenilir."""
    # olay sayısı son sayıyı tutmayan maç (22.12 öncesi tekrarlı kayıtlar) profile girmez
    tam = [m for m in defter.values() if m.get("bitti") and m.get("bas") and m.get("lb") and m.get("son") and all(
        sum(1 for o in m["o"] if o[1] == "g" and o[2] == i) == int(m["son"][i].get("g") or 0) for i in (0, 1))]
    say = [0] * len(DILIM)
    for m in tam:
        for dk, tur, i in m["o"]:
            if tur == "g":
                say[dilim(dk)] += 1
    toplam = sum(say)
    pay = [(say[i] + 50 * TABAN_PAY[i]) / (toplam + 50) for i in range(len(DILIM))]
    takim = {}
    for m in tam:
        for i, ad in ((0, m["ev"]), (1, m["dep"])):
            t_ = takim.setdefault(ad, {"mac": 0, "at": [0] * 6, "ye": [0] * 6, "bek_at": [0.0] * 6, "bek_ye": [0.0] * 6,
                                       "korner": [0] * 6, "kart": [0] * 6, "baski": [[0.0, 0] for _ in range(6)]})
            t_["mac"] += 1
            for d in range(6):
                t_["bek_at"][d] += m["lb"][i] * pay[d]
                t_["bek_ye"][d] += m["lb"][1 - i] * pay[d]
                b_ = (m.get("baski") or [None] * 6)[d]
                if b_ is not None:
                    t_["baski"][d][0] += b_ if i == 0 else 1 - b_
                    t_["baski"][d][1] += 1
            for dk, tur, kim in m["o"]:
                d = dilim(dk)
                if tur == "g":
                    t_["at" if kim == i else "ye"][d] += 1
                elif tur == "k" and kim == i:
                    t_["korner"][d] += 1
                elif tur in ("s", "r") and kim == i:
                    t_["kart"][d] += 1
    for t_ in takim.values():
        t_["baski"] = [round(a / n, 3) if n else None for a, n in t_["baski"]]
        t_["bek_at"] = [round(x, 3) for x in t_["bek_at"]]
        t_["bek_ye"] = [round(x, 3) for x in t_["bek_ye"]]
    return {"pay": [round(x, 4) for x in pay], "mac": len(tam), "takim": takim}


def zaman_carpani(profil, ad, dk, yan):
    """Takımın kalan dakikalardaki gol atma (yan="at") ya da yeme ("ye") hızının beklenene oranı; az maçta 1'e çekilir
    (4 gollük ön bilgi) ve 0.7-1.4 arasında tutulur. Dönüş: (çarpan, açıklama) ya da (1.0, None)."""
    t_ = (profil.get("takim") or {}).get(ad)
    if not t_ or t_["mac"] < 5:
        return 1.0, None
    d0 = dilim(dk)
    gozlenen = sum(t_[yan][d0:])
    beklenen = sum(t_["bek_" + yan][d0:])
    # 22.12: takımların dakika profili arşivde kalıcı çıkmadı (t=+0.5); 4 gollük ön bilgi gürültüyü x0.7-1.4 diye uyguluyordu
    c = max(0.85, min(1.2, (gozlenen + 25) / (beklenen + 25)))
    if abs(c - 1) < 0.08:
        return c, None
    bas_ = (0, 15, 30, 45, 60, 75)[d0]
    return c, (f"{ad} kayıtlı {t_['mac']} maçta {bas_}. dakikadan sonra {gozlenen} gol "
               f"{'attı' if yan == 'at' else 'yedi'} (beklenen {beklenen:.1f})")


def gercek_ilk(skor, son, gorulen):
    """Öneriden sonraki ilk golü atan. 23.12 hatası (kullanıcı buldu): Rasisalai 1-0'dan 2-0 kazandı, "sıradaki golü Rasisalai atar"
    yattı yazıldı; canlı skorda bir an görünen (iptal edilen) rakip gol ilk gol sayılmıştı. Bitiş skoru yalnız bir takımın attığını
    gösteriyorsa cevap kesindir; iki takım da attıysa görülen ilk gol kullanılır. "?": bilinmiyor, sonuçlandırılmaz."""
    ev, dep = son[0] - skor[0], son[1] - skor[1]
    if ev < 0 or dep < 0:
        return "?"
    if not ev and not dep:
        return None
    if not dep or not ev:
        return "1" if ev else "2"
    return gorulen if gorulen in ("1", "2") else "?"


def sonuclandir(o, h, a, ilk):
    """Önerinin sonucu: son skor (h, a) ve öneriden sonraki ilk golü atan (ilk: '1', '2' ya da None)."""
    st, sov, n = o["st"], o.get("sov"), str(o["n"])
    if st == 34 and n == "Olmaz" and h >= o["skor"][0] and a >= o["skor"][1]:
        return (h, a) == tuple(o["skor"])  # 29.12: ilk golü kimin attığı bilinmeyince bu bahis de sonuçsuz kalıyordu; gol olduysa yatmıştır
    if st == 34:
        ilk = gercek_ilk(o["skor"], (h, a), ilk)
        return None if ilk == "?" else {"Olmaz": ilk is None, "1": ilk == "1", "2": ilk == "2"}.get(n)
    f = kosul(st, sov, n, *o["skor"])
    return f(h, a) if f else None


def ms_oranlari(e):
    """Canlı maç sonucu oranlarının payı ayıklanmış ihtimali (ev, deplasman) ya da None."""
    for m in e.get("m") or []:
        if m.get("t") == 4 and m.get("st") == 4 and m.get("s") == 1:
            o = {str(y.get("n")): y.get("odd") or 0 for y in m.get("o") or []}
            if all(o.get(k) and o[k] > 1 for k in ("1", "0", "2")):
                t = sum(1 / o[k] for k in ("1", "0", "2"))
                return 1 / o["1"] / t, 1 / o["2"] / t
    return None


def oran_gidisi(durum, kid, e, bilgi, dk, skor, lb, simdi):
    """Kullanıcının okuması (23.12, Bandırma - Gençlerbirliği): 0-0 giderken zayıf takımın oranı 6.29'dan 3.00'e indi; "bariz daha
    baskın". Skor ve kırmızı kart değişmeden İddaa'nın ihtimali, geçen sürenin tek başına açıklayacağından ne kadar oynadı (puan/100).
    Döner: {"ev", "dep": fazladan değişim, "dk0", "p0": (ev, dep), "p": (ev, dep)} ya da None (karşılaştırılacak 8 dakika yoksa)."""
    p = ms_oranlari(e)
    g = durum.setdefault("gidis", {})
    v = g.setdefault(kid, {"t": 0, "x": []})
    v["t"] = simdi.timestamp()
    if not v["x"] and bilgi.get("ms"):
        t = sum(1 / float(x) for x in bilgi["ms"])
        v["x"].append([0, 0, 0, 0, 0, round(1 / float(bilgi["ms"][0]) / t, 4), round(1 / float(bilgi["ms"][2]) / t, 4)])
    if not p:
        return None
    son = v["x"][-1] if v["x"] else None
    if not son or son[1:5] != list(skor) or dk - son[0] >= 3:
        v["x"].append([dk, *skor, round(p[0], 4), round(p[1], 4)])
        del v["x"][:-40]
    ilk = next((x for x in v["x"] if x[1:5] == list(skor)), None)
    if not ilk or dk - ilk[0] < 8:
        return None
    m0, m1 = ([ihtimal(4, None, n, skor[0], skor[1], dagilim(*lb, d_, *skor)) for n in ("1", "2")] for d_ in (ilk[0], dk))
    return {"ev": (p[0] - ilk[5]) - (m1[0] - m0[0]), "dep": (p[1] - ilk[6]) - (m1[1] - m0[1]), "dk0": ilk[0],
            "p0": (ilk[5], ilk[6]), "p": p}


def yorum_kur(st, sov, n, ev, dep, b):
    """Kullanıcı isteği (23.12): "kadrolara bakıp yorum yapılsın, sadece oran farkıyla kupon tutmaz". Bahsin orandan bağımsız
    dayanakları. b: maçın bağlamı {"kd", "sh", "bt", "lb", "gidis", "kirmizi", "skor", "dk"}. Döner: {"arti": [...], "eksi": [...], "puan",
    "ters"}; puan >= 1 ve ters değilse bahsin dayanağı var sayılır. Hangi dayanağın gerçekten işe yaradığı karnede ayrıca sayılır."""
    n, ad = str(n), (ev, dep)
    yan, isaret = lehine(st, n), 1
    if yan is None and st in (203, 207) and n == "Alt":
        yan, isaret = st == 207, -1
    gol = 1 if n in ("Üst", "Var", "Evet") else -1 if n in ("Alt", "Yok", "Hayır", "Olmaz") else 0
    if n == "0" and st in (4, 23):  # beraberlik: skor eşitse oyunun kapanması, bir farklıysa gerideki takımın golü işine yarar
        f_ = b["skor"][0] - b["skor"][1] if st == 4 else 0
        gol, yan = (-1, None) if f_ == 0 else (0, 1 if f_ == 1 else 0 if f_ == -1 else None)
    v, ters = [], False
    kd, kisi = b.get("kd"), lambda x: f"{x[0]}' {x[1]} ({x[2].lower() or 'oyuncu'}) girdi, {x[3]} ({x[4].lower() or 'oyuncu'}) çıktı"

    def degisim(k, tur):
        return next((kisi(x) for x in reversed(k.get("deg") or []) if (x[2] == tur) != (x[4] == tur) and x[2] == tur), "")
    if yan is not None:
        yan = int(yan)
        fark = b["skor"][yan] - b["skor"][1 - yan]
        for t, y in ((yan, 1), (1 - yan, -1)):
            k = kd[t] if kd else None
            if not k:
                continue
            if yedek_agirlikli(k):
                v.append((-y, f"{ad[t]} yedek ağırlıklı: " + (f"alışılmış 11'inden {k['bilinen'][0]} kişi başladı" if k.get("bilinen")
                                                              else f"ilk 11'in değeri en güçlü 11'ine göre %{100 * k['pay']:.0f}")))
            elif (k.get("pay") or 0) >= 0.88 or (k.get("bilinen") or (0,))[0] >= 9:
                v.append((0.5 * y, f"{ad[t]} tam kadroya yakın"))
            if k.get("disarida") and not yedek_agirlikli(k):
                v.append((-0.5 * y, f"{ad[t]} sahasında eksik: {', '.join(k['disarida'][:2])} oyunda değil"))
            if k.get("hu", 0) >= 1 and degisim(k, "Hücum"):
                v.append((0.5 * y, f"{ad[t]} hücuma döndü: {degisim(k, 'Hücum')}"))
            elif k.get("de", 0) >= 1 and degisim(k, "Savunma") and not (y == 1 and fark > 0 and st == 4):
                v.append((-0.5 * y, f"{ad[t]} savunmaya çekildi: {degisim(k, 'Savunma')}"))
        kr = b.get("kirmizi") or (0, 0)
        if kr[1 - yan] != kr[yan]:
            v.append((1, f"{ad[1 - yan]} eksik oynuyor") if kr[1 - yan] > kr[yan] else (-1, f"{ad[yan]} eksik oynuyor"))
        if b.get("sh") is not None:
            p_ = b["sh"] if yan == 0 else 1 - b["sh"]
            if p_ >= 0.6 or p_ <= 0.4:
                v.append((1, f"son 10 dakikada baskı bu tarafta: {ad[yan]} %{100 * p_:.0f}") if p_ >= 0.6
                         else (-1, f"son 10 dakikada baskı karşı tarafta: {ad[1 - yan]} %{100 * (1 - p_):.0f}"))
        if b.get("bt") is not None and b.get("lb") and b["dk"] >= 20:
            s_ = (b["bt"] if yan == 0 else 1 - b["bt"]) - b["lb"][yan] / sum(b["lb"])
            if abs(s_) >= 0.12:
                v.append((1, f"{ad[yan]} maç başından beri gücüne göre beklenenden baskın") if s_ > 0
                         else (-1, f"{ad[yan]} maç başından beri gücüne göre beklenenin altında"))
        g = b.get("gidis")
        if g:
            r = g["dep" if yan else "ev"]
            if abs(r) >= 0.04:
                yazi = f"skor değişmeden İddaa'nın {ad[yan]} ihtimali %{100 * g['p0'][yan]:.0f} → %{100 * g['p'][yan]:.0f} ({str(g['dk0']) + '. dakikadan' if g['dk0'] else 'maç başından'} beri)"
                v.append((1, "oran da bu yöne gidiyor: " + yazi) if r > 0 else (-2, "oran ters yöne gidiyor: " + yazi))
                ters = (r > 0) != (isaret > 0)
        v = [(isaret * w, y_) for w, y_ in v]
    elif gol and kd:
        hu, de = sum(k.get("hu", 0) for k in kd), sum(k.get("de", 0) for k in kd)
        son = lambda tur: next((f"{ad[i]} {degisim(k, tur)}" for i, k in enumerate(kd) if degisim(k, tur)), "")
        if hu - de >= 1 and son("Hücum"):
            v.append((gol * (1 if hu - de >= 2 else 0.5), f"oyun hücuma döndü: {son('Hücum')}"))
        elif de - hu >= 1 and son("Savunma"):
            v.append((-gol * (1 if de - hu >= 2 else 0.5), f"oyun kapanıyor: {son('Savunma')}"))
        eksik = [x for k in kd for x in (k.get("disarida") or [])[:1]]
        if eksik:
            v.append((-0.5 * gol, f"oyunda olmayan önemli isimler: {', '.join(eksik)}"))
    ist = b.get("ist")
    sd = sut_destek(st, n, b["skor"], ist["sut"], b.get("lb"), b["dk"]) if ist else None
    if sd is not None and abs(sd) >= 0.05:
        s_, i_ = ist["sut"], ist["isabet"]
        y_ = lehine(st, n)
        if y_ is None and n == "0" and abs(b["skor"][0] - b["skor"][1]) == 1 and st == 4:
            y_ = 1 if b["skor"][0] > b["skor"][1] else 0
        if y_ is not None:
            y_ = int(y_)
            yazi = (f"şutlarda {ad[y_]} {s_[y_]}-{s_[1 - y_]} (isabetli {i_[y_]}-{i_[1 - y_]}): " + ("gücünün beklettiğinden baskın" if sd > 0 else "gücünün beklettiğinin altında"))
        else:
            yazi = (f"{b['dk']} dakikada toplam {sum(s_)} şut ({sum(i_)} isabetli): "
                    + ("maç açık, beklenenden çok pozisyon var" if (sd > 0) == (n in ("Üst", "Var", "Evet")) else "maç kapalı, beklenenden az pozisyon var"))
        v.append(((1 if abs(sd) >= 0.08 else 0.5) * (1 if sd > 0 else -1), yazi))
    v.sort(key=lambda x: -abs(x[0]))
    g_ = b.get("gidis")
    return {"isaret": isaretler(st, n, b["skor"], b.get("lb"), b["dk"], ist and ist["sut"], b.get("korner"), g_ and [g_["ev"], g_["dep"]], b.get("sh"), b.get("bt"), b.get("kirmizi"), b.get("atak")),
            "sut": sd, "arti": [y for w, y in v if w > 0], "eksi": [y for w, y in v if w < 0], "puan": sum(w for w, _ in v), "ters": ters}


def gercek_olcum(durum):
    """Bildirimin sonuna gerçek ölçüm: hesabın İddaa'dan 5-10 puan yüksek gördüğü canlı oranlar şimdiye dek ne döndürdü."""
    y = ((durum.get("olcum_karne") or {}).get("fark") or {}).get("+5/+10")
    return (f"Gerçek ölçüm: bu tür canlı oranlar şimdiye dek 100 TL'den {100 * y[4] / y[0]:.0f} TL döndürdü ({y[5]} maç). Kazandırdığı kanıtlı değil."
            if y and y[0] >= 50 else "Deneme aşamasında: kazandırdığı kanıtlı değil.")


def dayanakli(y):
    return bool(y) and y["puan"] >= 1 and not y["ters"]


def yorum_metni(y, en_cok=3):
    """Bildirimdeki yorum satırları: önce lehte, sonra aleyhte olanlar."""
    return "\n".join([f"✔ {bas_buyuk(x)}" for x in y["arti"][:en_cok]] + [f"✖ {bas_buyuk(x)}" for x in y["eksi"][:2]])


def bas_buyuk(x):
    return ({"i": "İ", "ı": "I"}.get(x[:1]) or x[:1].upper()) + x[1:]


def pazar_kimligi(st, sov, n, h, a):
    """Aynı sonuca oynanan canlı seçenekler aynı kimliği alır: skor eşitken "kazanır" = "maçın kalanını kazanır";
    "başka gol olmaz" = şu anki golün yarım üstü çizgisinin Altı (2 golde 2.5 Alt)."""
    if st in (4, 23) and h == a:
        return "mac"
    if st == 34 and str(n) == "Olmaz" or st in (14, 18) and str(n) == "Alt" and sov and float(sov) == h + a + 0.5:
        return "golyok"
    return f"{st}|{sov}"


def karne(durum):
    """Sonuçlanan öneriler. Skor eşitken aynı anda verilen "kazanır" ve "maçın kalanını kazanır" aynı bahistir: bir kez sayılır."""
    v, gorulen, maclar = {}, set(), set()
    for o in durum.get("oneriler", []):
        if o.get("sonuc") is None:
            continue
        a_ = (o["canli"], o["dk"], pazar_kimligi(o["st"], o.get("sov"), o["n"], *o["skor"]), str(o["n"]).replace("Olmaz", "Alt"))
        if a_ in gorulen:
            continue
        gorulen.add(a_)
        maclar.add(o["canli"])
        for k in ("düşük oran sekmesi",) if o.get("dusuk") else ("genel", "yüksek oran" if o["oran"] >= 3.0 else "orta oran (telefona giden)" if o.get("orta") and o.get("bildirildi") else "normal") + (
                ("maç yorumu destekliyor" if o["dayanak"] else "yalnız oran farkı",) if o.get("dayanak") is not None else ()):
            n, t, e, d = v.get(k, (0, 0, 0.0, 0.0))
            v[k] = (n + 1, t + bool(o["sonuc"]), e + o["p"], d + (o["oran"] if o["sonuc"] else 0.0))
    durum["karne"] = {k: list(x) for k, x in v.items()}
    durum["karne_mac"] = len(maclar)
    return v


# --- canlı ölçüm: yalnız önerileri değil, bütün canlı oranları maç sonucuna karşı sınar ---
OLCUM_DILIM = (1, 8, 20, 32, 44, 46, 58, 68, 78, 86)  # her maçta bu aralıkların her birinden bir kez bütün oranlar yazılır


OLCUM_SURUM = 2  # hesap değişince artar: karne yalnız şimdiki hesabın yazdığı ihtimallerden


def olcum_yaz(durum, kid, e, dk, h, a, kirmizi, D, simdi, etiket=None):
    i_ = sum(dk >= x for x in OLCUM_DILIM)
    m_ = durum.setdefault("_olcum", {}).setdefault(kid, {"t": simdi.timestamp(), "mpi": str(e.get("mpi") or ""),
                                                          "ad": f"{e.get('hn')} - {e.get('an')}", "s": []})
    if i_ == 0 or any(x["i"] == i_ for x in m_["s"]):
        return
    v = []
    for m in e.get("m") or []:
        if m.get("s") != 1 or m.get("t") != 4 or m.get("st") not in (4, 14, 18, 23, 34, 131):
            continue
        sec = [(str(y.get("n")), y.get("odd") or 0) for y in m.get("o") or []]
        if len(sec) < 2 or any(od <= 1.01 for _, od in sec):
            continue
        for (n, od), q in zip(sec, adil([od for _, od in sec])):
            p = ihtimal(m.get("st"), m.get("sov"), n, h, a, D)
            if p is not None:
                v.append([m.get("st"), m.get("sov"), n, od, round(q, 4), round(p, 4)])
    if v:
        m_["s"].append({"i": i_, "dk": dk, "h": h, "a": a, "k": kirmizi, "ilk": None, "o": v, "sr": OLCUM_SURUM, **(etiket or {})})


def eski_sut_carpani(sut, lb, dk):
    """28.12 öncesinin şut çarpanı; yalnız eski ölçümleri çevirirken gerekir."""
    if not sut or not lb or dk < ILK_DAKIKA:
        return 1.0, 1.0
    pay, us = min(dk, 45) / 45 + 1.12 * max(0, dk - 45) / 45, 0.15 + 0.05 * min(1.0, max(0, dk - 45) / 15)
    return tuple(((x + 5.9) / (5.9 * pay * (l_ / 1.35) ** 0.7 + 5.9)) ** us for x, l_ in zip(sut[:2], lb))


def hayalet_isaretle(durum):
    """Biten maçların eski ölçümlerinde, dört dakika içinde gol yazılan ve oranı o golden sonraki skora belirgin yakın anlar ("hy"): hesap orada sahte "iyi oran"
    görmüştü, kayıt ve öğrenilen sınırlar onlardan bozuluyordu (2.323 anın 16'sı). Maç başına bir kez ("hk")."""
    lo = lambda q: math.log(min(0.985, max(0.015, q)) / (1 - min(0.985, max(0.015, q))))
    n_ = 0
    for kid, m_ in durum.get("_olcum", {}).items():
        gol = [z for z in ((durum.get("_defter") or {}).get(kid) or {}).get("o") or [] if z[1] == "g"]
        if m_.get("hk") or not m_.get("son"):
            continue
        m_["hk"] = 1
        for x in m_.get("s") or []:
            sira = x["h"] + x["a"]
            if not x.get("lb") or x.get("cg") or len(gol) <= sira or not x["dk"] - 1 <= gol[sira][0] <= x["dk"] + 4:
                continue
            u_ = []
            for h, a in ((x["h"], x["a"]), (x["h"] + (gol[sira][2] == 0), x["a"] + (gol[sira][2] == 1))):
                tm = tempo_carpani(*x["lb"], h, a, x["dk"])
                D = dagilim(*x["lb"], x["dk"], h, a, 0, 0, (tm, tm))
                p_ = [(ihtimal(o[0], o[1], o[2], h, a, D), o[4]) for o in x["o"] if o[0] in (4, 14, 131) and o[4]]
                u_.append(sum(9.0 if p is None else (lo(p) - lo(q)) ** 2 for p, q in p_) / max(1, len(p_)))
            if u_[0] > 0.08 and u_[1] < 0.6 * u_[0]:
                x["hy"], n_ = 1, n_ + 1
    if n_:
        print(f"Eski ölçümlerde oranı az sonra yazılan gole ait {n_} an ayıklandı")
    return n_


def kart_geri(durum):
    """21-28.12'de kart bilgisi olmadan ölçülen maçlar: SportScore'da sonradan bakılan ilk kırmızı kart dakikasıyla (kart_gecmis.json: maç no -> dakika, 0 yok)
    kart bilinen sayılır; kırmızıdan 3 dakika öncesine kadar olan anlar. Hesap o anlarda kartsız kurulmuştu, yani doğru."""
    try:
        g = json.loads((Path(__file__).resolve().parent / "kart_gecmis.json").read_text(encoding="utf-8"))
    except Exception:
        return 0
    n = 0
    for kid, dk in g.items():
        for x in (durum.get("_olcum", {}).get(kid) or {}).get("s") or []:
            if x.get("rc") == 0 and (not dk or x["dk"] < dk - 3):
                x["rc"] = 1
                n += 1
    return n


PAY_BAS = 1798355000  # 27.12.2026 10.03 TR: güç yöntemine geçildiği an


def ayarli_guc(lb, guclu):
    """Eski yöntemle kurulmuş (ev, dep) beklenen golden, aynı maçın şimdiki yöntemle (pay_ayikla) kurulacak beklenen golü. guclu: 27-29.12'nin güç yöntemi; İddaa'nın payı
    1.209 sayılıp çözülür (102 maçta ortalama; gerçek oranı bilinen 121 maçta log oran hatası ortalama 0.008). Değilse güç eşit payla kurulmuştu."""
    J = [[pois(i, lb[0]) * pois(j, lb[1]) for j in range(11)] for i in range(11)]
    q = [sum(J[i][j] for i in range(11) for j in range(11) if (i > j, i == j, i < j)[k]) for k in range(3)]
    q = [x / sum(q) for x in q]
    if guclu:
        lo, hi = 1.0, 4.0
        for _ in range(40):
            k = (lo + hi) / 2
            if sum(x ** (1 / k) for x in q) < 1.209:
                lo = k
            else:
                hi = k
        r = [x ** (1 / k) for x in q]
        q = [x / sum(r) for x in r]
    p_alt = sum(pois(k_, sum(lb)) for k_ in range(3))
    return beklenti({"ms": [1 / (x * 1.13) for x in q], "au": {"2.5": [1 / p_alt, 1 / (1 - p_alt)]}})


def pay_cevir(durum):
    """29.12: eski ölçümlerin gücü şimdiki yönteme çevrilir ("pv" 2). İşareti olmayan PAY_BAS öncesi ve "pv" 1 (29.12 öğleden sonra) eşit payla, arası güç yöntemiyle
    kurulmuştu. Yeni türlerin kaydı ("ek") yalnız hesabın İddaa'dan yüksek gördüğü seçenekleri sakladığından çevrilemez: güç yöntemli günlerinki silinir, baştan birikir."""
    lo, n_ = lambda q: math.log(min(0.995, max(0.005, q)) / (1 - min(0.995, max(0.005, q)))), 0
    for m_ in durum.get("_olcum", {}).values():
        guclu_ = m_.get("t", 0) >= PAY_BAS
        if guclu_ and m_.get("ek"):
            m_["ek"] = [x for x in m_["ek"] if x.get("pv")]
        for x in m_.get("s") or []:
            if x.get("pv") == 2 or x.get("cg") or not x.get("lb"):
                continue
            yeni = ayarli_guc(x["lb"], guclu_ and not x.get("pv")) if min(x["lb"]) >= 0.06 else None
            x["pv"] = 2
            if not yeni:
                continue
            dk, h, a, D_ = int(x["dk"]), x["h"], x["a"], []
            for lb in (x["lb"], yeni):
                tm, s0 = tempo_carpani(*lb, h, a, dk), sut_carpani((x.get("su") or [])[:2] or atak_sut(x.get("at"), dk), lb, dk)
                D_.append(dagilim(*lb, dk, h, a, 0, 0, (tm * s0[0], tm * s0[1])))
            for o in x["o"]:
                p0, p1 = (ihtimal(o[0], o[1], o[2], h, a, z) for z in D_)
                if p0 is not None and p1 is not None and o[5] is not None:
                    o[5] = round(1 / (1 + math.exp(-(lo(o[5]) + lo(p1) - lo(p0)))), 4)
            x["lb"], n_ = [round(z, 3) for z in yeni], n_ + 1
    return n_


def olcum_cevir(durum):
    """28.12: hesap değişince (tempo_carpani) eski ölçümlerin ihtimali de yeni hesaba çevrilir; sınırlar tek hesabın kaydından öğrenilsin. Kayıtlı güç, dakika
    ve skorla iki hesabın farkı, yazılmış ihtimale (kadro, kart etkisi içinde) eklenir. Bir kez yapılır ("tv")."""
    lo = lambda q: math.log(min(0.995, max(0.005, q)) / (1 - min(0.995, max(0.005, q))))
    n_ = 0
    for m_ in durum.get("_olcum", {}).values():
        for x in m_.get("s") or []:
            if x.get("tv") or not x.get("lb") or x.get("cg"):
                continue
            (lh, la), dk, h, a = x["lb"], int(x["dk"]), x["h"], x["a"]
            tm = tempo_carpani(lh, la, h, a, dk)
            D0, D1 = dagilim(lh, la, dk, h, a, 0, 0), dagilim(lh, la, dk, h, a, 0, 0, (tm, tm))
            for o in x["o"]:
                p0, p1 = (ihtimal(o[0], o[1], o[2], h, a, D_) for D_ in (D0, D1))
                if p0 is not None and o[5] is not None:
                    o[5] = round(1 / (1 + math.exp(-(lo(o[5]) + lo(p1) - lo(p0)))), 4)
            x["tv"], n_ = 1, n_ + 1
        for x in m_.get("s") or []:  # 28.12: şut etkisi ölçüme de girdi; şutu kayıtlı eski anlar çevrilir
            if x.get("sv") or not x.get("lb") or x.get("cg"):
                continue
            x["sv"], (lh, la), dk, h, a = 1, x["lb"], int(x["dk"]), x["h"], x["a"]
            s0 = eski_sut_carpani((x.get("su") or [])[:2] or None, x["lb"], dk)
            if s0 == (1.0, 1.0):
                continue
            tm = tempo_carpani(lh, la, h, a, dk)
            D0, D1 = dagilim(lh, la, dk, h, a, 0, 0, (tm, tm)), dagilim(lh, la, dk, h, a, 0, 0, (tm * s0[0], tm * s0[1]))
            for o in x["o"]:
                p0, p1 = (ihtimal(o[0], o[1], o[2], h, a, D_) for D_ in (D0, D1))
                if p0 is not None and o[5] is not None:
                    o[5] = round(1 / (1 + math.exp(-(lo(o[5]) + lo(p1) - lo(p0)))), 4)
            n_ += 1
        for x in m_.get("s") or []:  # 28.12 akşamüstü: yeni şut etkisi ve geriden dönüş payı ("gv")
            if x.get("gv") or not x.get("lb") or x.get("cg"):
                continue
            x["gv"], (lh, la), dk, h, a = 1, x["lb"], int(x["dk"]), x["h"], x["a"]
            su = (x.get("su") or [])[:2] or None
            if su is None and abs(h - a) != 1:
                continue
            tm, e_, y_ = tempo_carpani(lh, la, h, a, dk), eski_sut_carpani(su, x["lb"], dk), sut_carpani(su, x["lb"], dk)
            D0, D1 = dagilim(lh, la, dk, h, a, 0, 0, (tm * e_[0], tm * e_[1]), geriden=1.0), dagilim(lh, la, dk, h, a, 0, 0, (tm * y_[0], tm * y_[1]))
            for o in x["o"]:
                p0, p1 = (ihtimal(o[0], o[1], o[2], h, a, D_) for D_ in (D0, D1))
                if p0 is not None and o[5] is not None:
                    o[5] = round(1 / (1 + math.exp(-(lo(o[5]) + lo(p1) - lo(p0)))), 4)
            n_ += 1
        for x in m_.get("s") or []:  # 28.12 akşam: şutu olmayan maçta tehlikeli atak ("kv")
            if x.get("kv") or not x.get("lb") or x.get("cg"):
                continue
            x["kv"], (lh, la), dk, h, a = 1, x["lb"], int(x["dk"]), x["h"], x["a"]
            if x.get("su") or dk < ILK_DAKIKA:
                continue
            as_ = atak_sut(x.get("at"), dk)
            if not as_:
                continue
            m1, x["av"] = sut_carpani(as_, x["lb"], dk), 1
            tm = tempo_carpani(lh, la, h, a, dk)
            D0, D1 = dagilim(lh, la, dk, h, a, 0, 0, (tm, tm)), dagilim(lh, la, dk, h, a, 0, 0, (tm * m1[0], tm * m1[1]))
            for o in x["o"]:
                p0, p1 = (ihtimal(o[0], o[1], o[2], h, a, D_) for D_ in (D0, D1))
                if p0 is not None and o[5] is not None:
                    o[5] = round(1 / (1 + math.exp(-(lo(o[5]) + lo(p1) - lo(p0)))), 4)
            n_ += 1
    if n_:
        print(f"Eski ölçümler yeni hesaba çevrildi: {n_} an")
    return n_


def olcum_gol(durum, kid, kim):
    for x in (durum.get("_olcum", {}).get(kid) or {}).get("s", []):
        if x["ilk"] is None:
            x["ilk"] = kim


def makul_sonuc(sk, mac):
    """Sonuç servisinin bitiş skoru, maçı canlı izlerken gördüğümüz skorla bağdaşıyor mu? 27.12 denetimi: 225 maçın 6'sında servis yanlıştı
    (Charlton U21 - Stoke U21 2-2 bitti, servis 0-0 yazdı; Al Nasr - Fanja 0-0 bitip penaltılara gitti, servis 7-6 yazdı) ve bu skorlar
    kuralları öğrendiğimiz kayda girmişti. Maçı 88. dakikadan sonra da gördüysek son sözü gördüğümüz skor söyler. None: bilinmiyor."""
    if not sk or not mac or len(mac.get("son") or []) != 2 or (mac.get("dk") or 0) < 88:
        return sk
    g = [int(x.get("g") or 0) for x in mac["son"]]
    if not sum(g) and sum(int(x.get("g") or 0) for x in mac.get("en") or []):  # son okumada sayaç sıfırlanmış
        return sk
    if mac["dk"] >= 104:  # uzatma oynandı: 90 dakikanın skoru gerekir
        if not any(o[1] == "g" and o[0] > 90 for o in mac.get("o") or []):
            return (g[0], g[1], *sk[2:])  # uzatmada gol yok: 90 dakika da böyle bitti (servis penaltıları gol saymış olabilir)
        return sk if sk[0] <= g[0] and sk[1] <= g[1] else None
    if sk[0] < g[0] or sk[1] < g[1]:  # gördüğümüz gol serviste yok
        return (g[0], g[1], *sk[2:])
    return sk if sk[0] + sk[1] - sum(g) <= 3 else None


def an_sonucu(x, o, sk):
    """Ölçüm anındaki bir seçeneğin sonucu (1/0/None). Bitiş skoru o anki skordan küçükse gol iptal edilmiştir: o an sayılmaz."""
    if x.get("iptal") or sk[0] < x["h"] or sk[1] < x["a"]:
        return None
    r = sonuclandir({"st": o[0], "sov": o[1], "n": o[2], "skor": [x["h"], x["a"]]}, sk[0], sk[1], x["ilk"])
    return None if r is None else int(bool(r))


def an_isaretle(m_):
    """Sonradan yanlış olduğu anlaşılan ölçüm anları: skor daha sonra geriye gittiyse (iptal edilen gol) ya da saat geriye gittiyse o anın hesabı
    gerçek maça ait değildir; hiçbir karneye girmez."""
    for i, x in enumerate(m_["s"]):
        if any(y_["h"] < x["h"] or y_["a"] < x["a"] for y_ in m_["s"][i + 1:]) or x["dk"] <= 46 and any(y_["dk"] >= 52 for y_ in m_["s"][:i]):
            x["iptal"] = 1


def olcum_sonuclandir(durum, biten, son, simdi):
    for kid, m_ in durum.get("_olcum", {}).items():
        an_isaretle(m_)
        ek_sonuclandir(m_)
        sk = biten.get(kid) or biten.get(m_.get("mpi") or "-")
        if m_.get("son"):  # sonuçlanmış maç: bitiş skoru sonradan değiştiyse ya da "sıradaki gol" yanlış yazıldıysa düzelt
            yeni = [sk[0], sk[1]] if sk else m_["son"]
            dv_ = makul_sonuc(tuple(yeni), durum.get("_defter", {}).get(kid))  # eski yanlış kayıtlar da düzelir
            if dv_ and list(dv_[:2]) != list(m_["son"]):
                print(f"Canlı kayıtta yanlış sonuç düzeltildi: {m_.get('ad')} {m_['son'][0]}-{m_['son'][1]} → {dv_[0]}-{dv_[1]}")
            yeni = list(dv_[:2]) if dv_ else m_["son"]
            for x in m_["s"]:
                for o in x["o"]:
                    if len(o) < 7:  # 27.12: erken "bitti" denen maçın sonraki anları sonuçsuz kalıyordu (54 maç, 192 an)
                        o.append(an_sonucu(x, o, yeni))
                    elif o[0] == 34 or yeni != m_["son"] or x.get("iptal"):
                        o[6] = an_sonucu(x, o, yeni)
            m_["son"] = yeni
            continue
        s_ = son.get(kid)
        if not sk and s_ and s_[2] >= 88 and simdi.timestamp() - s_[3] > 15 * 60:
            sk = (s_[0], s_[1])
        if not sk:
            continue
        m_["son"] = [sk[0], sk[1]]
        for x in m_["s"]:
            for o in x["o"]:
                o.append(an_sonucu(x, o, sk))


OLCUM_AD = {4: "maç sonucu", 14: "alt/üst", 18: "alt/üst", 23: "maçın kalanı", 34: "sıradaki gol", 131: "karşılıklı gol"}


def hala_ayni(e, y_, m, n, od):
    """Öneri gönderilmeden hemen önce okunan maçta (y_) skor, kırmızı kart ve oran aynı mı. 28.12 18.34 (kullanıcı, Dover: "bahis geldiği anda gol attı"):
    43 maçlık turda okuma ile bildirim arası bir dakikayı bulabiliyor; o arada gol olmuş, bahis kapanmış ya da oran düşmüş olabilir."""
    if not y_:
        return False  # maç listeden düşmüş
    a_, b_ = skor_oku(e.get("sc")), skor_oku(y_.get("sc"))
    if not a_ or not b_ or (*a_[:2], *a_[3:5]) != (*b_[:2], *b_[3:5]):
        return False
    p0, p1 = ms_oranlari(e), ms_oranlari(y_)
    if p0 and p1 and max(abs(u_ - v_) for u_, v_ in zip(p0, p1)) >= 0.06:
        return False  # skor yazılmadan oran sıçradı: gol ya da penaltı var
    if p0 and not p1:
        return False  # maç sonucu bahsi kapanmış: İddaa golde ve penaltıda oranları kapatır
    for z in y_.get("m") or []:
        if z.get("st") == m.get("st") and str(z.get("sov")) == str(m.get("sov")) and z.get("t") == m.get("t"):
            o_ = next((q.get("odd") or 0 for q in z.get("o") or [] if str(q.get("n")) == str(n)), 0)
            return z.get("s") == 1 and 0.97 * od <= o_ <= 1.15 * od
    # bahis kısa listede yok, yalnız maç sayfasında: oranı oradan yeniden okunur (29.12'ye dek bakılmadan gidiyordu)
    try:
        d_ = al(f"{SITE}/event/{e.get('i')}").get("data") or {}
    except Exception:
        return False
    return any(z.get("st") == m.get("st") and str(z.get("sov")) == str(m.get("sov")) and z.get("t") == m.get("t") and z.get("s") == 1
               and any(str(q.get("n")) == str(n) and 0.97 * od <= (q.get("odd") or 0) <= 1.15 * od for q in z.get("o") or []) for z in d_.get("m") or [])


SICRAMA = 1.25
SICRAMA_DUS = 1.4  # 28.12 21.30: 2-0'da 2-1 olurken yalnız düşen oranlar (beraberlik 15.55 -> 6.99) ve 1.00'dan açılan favori kalıyordu


def skor_eski(e, dk, h, a, kh, ka, lb):
    """Oranlar yazılan skora değil, bir gol sonrasına mı ait? 28.12 21.30 (kullanıcı: "bu hataları tamamen engellemiş misin bak"): sıçrama süzgeci önceki
    dakikayı ister; maç yeni görüldüyse ya da bahis uzun süre kapalı kaldıysa karşılaştıracak bir şey yok. Burada İddaa'nın oranı üç skora göre hesaplanan
    ihtimallerle karşılaştırılır (yazılan, ev +1, deplasman +1). 27-28.12'nin 9.425 anında gol yazılmadan önceki 17 bayat anın 17'sini de gördü (sıçrama
    süzgeci tek başına 8), bunun için fazladan yalnız binde 6 an bekletti."""
    lo = lambda q: math.log(min(0.985, max(0.015, q)) / (1 - min(0.985, max(0.015, q))))
    v = []
    for m in e.get("m") or []:
        o_ = [(str(y_.get("n")), max(1.004, y_.get("odd") or 0)) for y_ in m.get("o") or [] if y_.get("odd")]
        if m.get("t") == 4 and m.get("s") == 1 and m.get("st") in (4, 14, 131) and len(o_) == (3 if m["st"] == 4 else 2):
            v += [(m["st"], m.get("sov"), n, q) for (n, _), q in zip(o_, adil([z for _, z in o_]))]
    if len(v) < 3 or not lb:
        return False

    def uzak(x, y_):
        tm = tempo_carpani(lb[0], lb[1], x, y_, dk)
        D = dagilim(lb[0], lb[1], dk, x, y_, kh, ka, (tm, tm))
        p_ = [(ihtimal(st, sov, n, x, y_, D), q) for st, sov, n, q in v]
        return sum(9.0 if p is None else (lo(p) - lo(q)) ** 2 for p, q in p_) / len(p_)
    u0 = uzak(h, a)
    return u0 > 0.3 and min(uzak(h + 1, a), uzak(h, a + 1)) < 0.5 * u0
SICRAMA_BAK = (4, 14, 23, 34, 131)


def oran_sicradi(durum, kid, e, skor, simdi):
    """Skor değişmeden maç sonucu ihtimali bir turda 12+ puan oynadıysa gol atılmış ama skor kutusu geç kalmıştır (27.12 denetimi: Adelaide -
    Central Coast 69. dakikada 0-0 görünürken ev sahibi 9.28'di, gol bir dakika sonra yazıldı). 3 dakika o maça öneri de ölçüm de yazılmaz.
    28.12 18.47 (kullanıcı, Tamworth 1-2: "bu sefer de gol yedi, sisteme acilen bak"): 1-2'de beraberlik bir dakikada 4.89'dan 11.20'ye çıktı, çünkü 1-3 olmuştu;
    skor 1.3 dakika sonra yazıldı. Süzgeç çalışmadı: Kidderminster'ın oranı 1.00'dı, 1.00 "oran yok" sayılıyordu. 27-28.12'de giden 13 yüksek oranın 4'ü
    böyleydi, dördü de yattı. Artık her bahsin kendi oranına da bakılır: 9.000 anda 1.25 kat ve üstü sıçrayan 50 anın 20'sinde gol birkaç dakikada yazıldı
    (sıradan anda 100'de 9), eski süzgeç o 20 golün 7'sini görüyordu. Maç sonucu bahsi kapandıysa o tur beklenir."""
    p, o = ms_oranlari(e), {}
    for m in e.get("m") or []:
        if m.get("t") == 4 and m.get("s") == 1 and m.get("st") in SICRAMA_BAK:
            o.update({f"{m['st']}|{m.get('sov')}|{y.get('n')}": y["odd"] for y in m.get("o") or [] if y.get("odd")})
    g = durum.setdefault("_ms", {})
    x = g.get(kid) or {}
    ayni, simdi_ = x.get("skor") == list(skor), simdi.timestamp()
    bekle = x.get("bekle", 0) if ayni else 0
    if ayni and simdi_ - x["t"] <= 200:
        if p and x.get("p") and max(abs(a_ - b_) for a_, b_ in zip(p, x["p"])) >= 0.12 or any(
                e_ >= 1.15 and v_ >= SICRAMA * e_ or 1.6 <= e_ <= 17.4 and v_ <= e_ / SICRAMA_DUS or e_ < 1.03 and v_ >= 1.15
                for k_, v_ in o.items() for e_ in [(x.get("o") or {}).get(k_)] if e_):
            bekle = simdi_ + 180
    kapali = ayni and bool(x.get("ms")) and simdi_ - x["t"] <= 200 and not any(k_.startswith("4|") for k_ in o)
    if kapali:  # maç sonucu bahsi yeni kapanmış: golde, penaltıda ve hakem incelemesinde kapatılır; önceki oranlar karşılaştırma için kalır
        g[kid] = {**x, "bekle": bekle}
        return True
    g[kid] = {"skor": list(skor), "p": p or (x.get("p") if ayni else None), "o": o, "ms": any(k_.startswith("4|") for k_ in o), "t": simdi_, "bekle": bekle}
    return bekle > simdi_


def kayit_onar(durum):
    """27.12 denetiminin (kullanıcı: "eski canlı maç verilerini doğru kaydettin mi") bulduğu eski kayıt hatalarını bir kez düzeltir: korner saymayan
    liglerin sahte sıfırları, iptal edilip defterde kalan goller, saati geriye giden maçlar, önerinin yanında eski kalan bitiş skoru."""
    n = Counter()
    olcum, defter = durum.get("_olcum", {}), durum.get("_defter", {})
    for kid, mac in defter.items():
        if mac.get("onar") or not mac.get("bitti") or not mac.get("son"):
            continue
        mac["onar"] = 1
        if mac["son"][0].get("k") is not None and sahte_sifir(mac["son"], mac.get("dk") or 0)[0]["k"] is None:
            n["korner 0 değil, bilinmiyor"] += 1
        if any(q_[0] <= 46 and p_[0] >= 52 for p_, q_ in zip(mac["o"], mac["o"][1:])):
            mac["bas"] = False  # dakikaları güvenilir değil: takım profiline girmez
            n["saati geriye giden maç"] += 1
            continue
        for x in (olcum.get(kid) or {}).get("s", []):
            for i, y_ in ((0, "h"), (1, "a")):
                once = [o for o in mac["o"] if o[1] == "g" and o[2] == i and o[0] <= x["dk"] - 2]
                for o in once[x[y_]:]:
                    mac["o"].remove(o)
                    n["iptal edilen gol silindi"] += 1
    for kid, m_ in olcum.items():
        an_isaretle(m_)
        if m_.get("ks") and m_["ks"][2] >= 30 and not sum(m_["ks"][:2]):
            m_.pop("ks"), m_.pop("kor", None)
            n["korner oranı kaydı (sonucu bilinemez)"] += 1
    for o in durum.get("oneriler", []):
        g = (olcum.get(o["canli"]) or {}).get("son")
        d_ = defter.get(o["canli"]) or {}
        if not g and d_.get("bitti") and 88 <= (d_.get("dk") or 0) < 104:
            g = [int(x.get("g") or 0) for x in d_["son"]]
        e_ = o.get("son_skor")
        # yalnız önerinin yanındaki skorda olmayan gol görülmüşse (22.12 Sheffield Wednesday U21 - Peterborough U21: servis erken "bitti 1-0" dedi, maç 1-2
        # bitti; "başka gol olmaz" 17.45 ve "kalanı berabere" 2.96 tuttu yazılmıştı)
        if not g or o.get("sonuc") is None or not e_ or list(e_[:2]) == list(g) or g[0] < e_[0] or g[1] < e_[1]:
            continue
        r = sonuclandir(o, g[0], g[1], o.get("ilk_gol"))
        if r is None:
            continue
        if bool(r) != o["sonuc"]:
            n["önerinin sonucu düzeltildi"] += 1
            print(f"Eski öneri düzeltildi: {o['mac']}, {o['ad']} {o['oran']:.2f}, bitiş {g[0]}-{g[1]}: {'tuttu' if r else 'yattı'}")
        o["sonuc"], o["son_skor"] = bool(r), list(g)
        n["önerinin yanındaki skor"] += 1
    if n:
        print("Eski kayıt onarımı: " + ", ".join(f"{a_} {b_}" for a_, b_ in n.items()))


def temiz_an(x, mac):
    """Ölçüm anı güvenilir mi: eski kayıtlarda golün ya da kırmızı kartın yazıldığı dakikada da ölçülmüştü (1.452 anın 50'si; oran eski skora ait
    olabilir). Yeni kayıtlar ("ta") zaten yalnız skoru ve oranı oturmuş anlarda yazılır."""
    if x.get("cg") or x.get("hy"):  # gücü canlı orandan kurulan maçın karnesi ayrı (tur_ogren); "hy": oranı az sonra yazılan gole ait an
        return False
    return bool(x.get("ta")) or not mac or not any(o[1] in ("g", "r") and o[0] == x["dk"] for o in mac.get("o") or [])


TERS_ENGEL = False  # 28.12: "oran ters yöne gidiyorsa öneri yok" kuralının kaydı yoktu: elediği bahisler elemediklerinden kötü değil (0.96+: 8 maçta 5, 100 TL'den
# 140; elenmeyen 49 maçta 21, 95; 3.00 üstü 14 maçta 2, 139'a karşı 57 maçta 10, 87) ve hesap ikisinde de tutuyor. Yazıda görünür, öneriyi durdurmaz


def engel(yrm):
    return TERS_ENGEL and yrm["ters"]


# 28.12 18.50: Dover 1-0'da Ebbsfleet kazanır (2.62), Carlisle 0-1'de Carlisle kazanır (2.84), Tamworth 1-2'de beraberlik... Geride olanın lehine bahisler
# kayıtta 28 maçta 3 tuttu (hesap 7.6, İddaa 5.8 bekliyordu), kalan yüksek oranlar 23 maçta 6 (165). Geride kalan güçlü takım maç önü gücüyle hesaplanınca oranı
# "iyi" görünüyor, İddaa ise o gün neden geride olduğunu görüyor. Kural kendi kaydına bakar: 15 maçtan sonra 100 TL'den 90'ın altındaysa kapalı, düzelirse açılır
DONUS_AD = "geri dönüş bekleyen bahis (geride olan takım kazanır, sıradaki golü atar ya da maç berabere biter)"
DONUS = {"kapali": False}


VERI_SART = True  # 28.12 23.23: 3.00 altında şutu, atağı ya da baskısı bilinmeyen maçta hiçbir öneri yok


def taraf_bahsi(st, n):
    """Tutması iki takımdan hangisinin üstün olduğuna bağlı bahis mi (kazanır, beraberlik, handikap, sıradaki golü kim atar, takım golü)."""
    return lehine(st, n) is not None or st in (4, 23, 12, 896, 129, 708, 868, 47, 707, 625, 203, 207)


@lru_cache(maxsize=20000)
def toparlama(st, sov, n, h, a):
    """Tuttuğu her skorda geride olan takım farkı kapatmış mı. 29.12 denetimi: 0-1'de "0 ve Var" beraberlikle aynı bahis, ama adı başka olduğu için kapalı
    geri dönüş bahislerinin süzgecinden geçiyordu (27.12 oynatmasında Qatar SC - Umm-Salal, 5.90)."""
    k_ = sonuc_kumesi(st, sov, n, h, a) if st != 34 else None
    if not isinstance(k_, frozenset) or not k_:
        return False
    y = 1 if h > a else -1
    return all(y * ((h + i) - (a + j)) < abs(h - a) for i, j in k_)


def geri_donus(st, n, h, a, sov=None):
    """Tutması için geride olan takımın iyi oynaması gereken bahis mi."""
    if h == a:
        return False
    return st == 4 and str(n) == "0" or lehine(st, n) == (0 if h < a else 1) or toparlama(st, str(sov) if sov is not None else None, str(n), h, a)


def donus_ogren(durum):
    """Geri dönüş bahislerinin karnesi, maç başına bir kayıt: telefona giden ilk öneri, yoksa ölçümdeki ilk uygun an (3.00 altında hesap x oran 0.96, üstünde 1.00).

    28.12 21.45: yalnız ölçüme bakınca 23 maçta 2 isabetti, gerçekten gidenlerde 18'de 4; ikisi birlikte sayılmalı. Birlikte 41 maçta 8 tuttu: İddaa 7.7,
    hesap 10.3 bekliyordu, başa baş için 9.6 gerekiyordu. Yani bu bahislerde İddaa haklı çıkıyor; öbür bahislerde (104 maç) 42 tuttu, İddaa 33.5 bekliyordu."""
    r, gor = [], set()
    for o in sorted(durum.get("oneriler", []), key=lambda z: z["t"]):
        kid = str(o.get("canli"))
        if o.get("bildirildi") and o.get("sonuc") in (True, False) and not o.get("hy") and o.get("skor") and kid not in gor and geri_donus(o.get("st"), o.get("n"), *o["skor"], o.get("sov")):
            gor.add(kid)
            r.append([o["t"], int(o["sonuc"]), round(o.get("iddaa_p") or 0.8 / o["oran"], 3), o["oran"]])
    for kid, m_ in durum.get("_olcum", {}).items():
        if not m_.get("son") or str(kid) in gor:
            continue
        for x in sorted(m_["s"], key=lambda z: z["dk"]):
            if x["dk"] < ILK_DAKIKA or x.get("rc") == 0 or x.get("iptal") or not temiz_an(x, (durum.get("_defter") or {}).get(kid)):
                continue
            v = [o for o in x["o"] if len(o) > 6 and o[6] in (0, 1) and 1.4 <= o[3] < 18 and 0.02 <= o[5] - o[4] <= FARK_UST and o[5] >= 0.08
                 and o[5] * o[3] >= (0.96 if o[3] < 3 else 1.0) and geri_donus(o[0], o[2], x["h"], x["a"], o[1])]
            if v:
                o = max(v, key=lambda z: z[5] * z[3])
                r.append([m_.get("t") or 0, o[6], round(o[4], 3), o[3]])
                break
    k_ = durum["donus"] = {"mac": len(r), "tuttu": sum(z[1] for z in r), "iddaa": round(sum(z[2] for z in r), 1), "don": round(100 * sum(z[3] * z[1] for z in r) / max(1, len(r))),
                           "basabas": round(sum(1 / z[3] for z in r), 1), "acik": not donus_kapali(r), "v": r}
    DONUS["kapali"] = not k_["acik"]
    return k_


def donus_kapali(r):
    """15 maçtan sonra isabet, başa baş için gereken isabetin (oranların tersinin toplamı) yüzde 90'ının altındaysa kapalı. Ön bilgi: İddaa ortalaması, 15 maç.

    Dönen paraya bakılmaz: 41 maçın toplamını tek bir 16.65'lik isabet belirliyordu; isabet sayısı aynı kayıtta çok daha az oynar."""
    ort = sum(1 / z[3] for z in r) / max(1, len(r))
    return len(r) >= 15 and (sum(z[1] for z in r) + 15 * 0.85 * ort) / ((len(r) + 15) * ort) < 0.90


def ters_an(x, st, n):
    """Öğrenmede elenen an: kapalı geri dönüş bahsi, bir de (yalnız TERS_ENGEL açıkken) skor değişmeden oranı bahsin tersine 4+ puan giden."""
    if DONUS["kapali"] and geri_donus(st, n, x["h"], x["a"]):
        return True
    if not TERS_ENGEL:
        return False
    y, g = lehine(st, n), x.get("gd")
    return y is not None and bool(g) and g[y] <= -0.04


def olcum_karne(durum):
    """Hesabım İddaa'nın canlı oranından daha mı isabetli? ağırlık: İddaa'nın ihtimaline benim farkımın ne kadarı eklenince
    log-kayıp en düşük (0: İddaa her şeyi biliyor, 1: fark bütünüyle doğru); z maç bazında kümelenir."""
    kume, fark, tur, bask = {}, {}, {}, {}
    n_mac = 0
    for kid, m_ in durum.get("_olcum", {}).items():
        dv_ = (durum.get("_defter") or {}).get(kid)
        v = [(o, x) for x in m_["s"] if x.get("sr") == OLCUM_SURUM and temiz_an(x, dv_) for o in x["o"] if len(o) > 6 and o[6] is not None] if m_.get("son") else []
        n_mac += bool(v)
        for o, x in v:
            st, _, n, od, q, p, r = o
            kume.setdefault(kid, []).append((q, p, r))
            d_ = p - q
            ad = "-5'ten az" if d_ < -0.05 else "-5/-2" if d_ < -0.02 else "-2/+2" if d_ < 0.02 else "+2/+5" if d_ < 0.05 else "+5/+10" if d_ < 0.10 else "+10 üstü"
            grup_ = [(fark, ad), (tur, OLCUM_AD.get(st, str(st)))]
            # kullanıcının fikri (22.12): "favori çok atağa çıkamıyorsa veriye yansır". Favorinin maç başından beri baskı payı,
            # gücüne göre beklenenden az mı çok mu; favorinin kazanması ve sıradaki golü atması oranın dediği kadar mı oluyor
            lb_, bt_ = x.get("lb"), x.get("bt")
            if lb_ and bt_ is not None and x["dk"] >= 20 and abs(lb_[0] - lb_[1]) >= 0.4 and st in (4, 34):
                ev_fav = lb_[0] > lb_[1]
                if n == ("1" if ev_fav else "2"):
                    s_ = (bt_ if ev_fav else 1 - bt_) - max(lb_) / sum(lb_)
                    if (x["a"] - x["h"] if ev_fav else x["h"] - x["a"]) > 0 and st == 4:
                        grup_.append((bask, "favori geride"))  # 23.12, kullanıcının 27 oranlı Inter bahsi: "büyük takım döner" fiyatlı mı
                    grup_.append((bask, "favori az baskılı" if s_ <= -0.12 else "favori çok baskılı" if s_ >= 0.12 else "favori beklendiği gibi"))
            # kullanıcının okuması (23.12): gol yokken oranı eriyen takım gerçekten daha mı çok kazanıyor (o anki orana göre)
            if x.get("gd") and st == 4 and n in ("1", "2") and abs(x["gd"][n == "2"]) >= 0.04:
                grup_.append((bask, "gol yokken oranı eriyen" if x["gd"][n == "2"] > 0 else "gol yokken oranı açılan"))
            if x.get("kupa"):
                grup_.append((tur, "kupa maçları"))
            if x.get("k"):
                grup_.append((tur, "kırmızı kartlı"))
            for sozluk, k in grup_:
                y = sozluk.setdefault(k, [0, 0, 0.0, 0.0, 0.0, set()])
                y[0] += 1; y[1] += r; y[2] += q; y[3] += p; y[4] += od * r; y[5].add(kid)
            if p * od >= 1.0 and not ters_an(x, st, n):
                y = fark.setdefault("hesaba göre kârlı", [0, 0, 0.0, 0.0, 0.0, set()])
                y[0] += 1; y[1] += r; y[2] += q; y[3] += p; y[4] += od * r; y[5].add(kid)
    if not kume:
        durum["olcum_karne"] = {}
        return
    lg = lambda x: math.log(min(0.995, max(0.005, x)) / (1 - min(0.995, max(0.005, x))))

    def kayip(w):
        t_ = []
        for v in kume.values():
            t_.append(sum(-math.log(max(1e-6, z if r else 1 - z)) for q, p, r in v
                          for z in [1 / (1 + math.exp(-(lg(q) + w * (lg(p) - lg(q)))))]))
        return t_
    taban = kayip(0.0)
    en = min(((sum(kayip(w / 10)), w / 10) for w in range(0, 13)), key=lambda z: z[0])[1]
    kz = [b_ - y_ for b_, y_ in zip(taban, kayip(0.5))]  # sabit 0.5 ağırlıkla kazanç: ağırlığı veriye uydurmadan sınama
    ort = sum(kz) / len(kz)
    sd = math.sqrt(sum((x - ort) ** 2 for x in kz) / max(1, len(kz) - 1)) if len(kz) > 1 else 0.0
    z_ = ort / (sd / math.sqrt(len(kz))) if sd > 0 else 0.0
    durum["olcum_karne"] = {"mac": n_mac, "agirlik": en, "z": round(z_, 2),
                            "fark": {k: [y[0], y[1], round(y[2], 1), round(y[3], 1), round(y[4], 1), len(y[5])] for k, y in fark.items()},
                            "baski": {k: [y[0], y[1], round(y[2], 1), round(y[3], 1), round(y[4], 1), len(y[5])] for k, y in bask.items()},
                            "tur": {k: [y[0], y[1], round(y[2], 1), round(y[3], 1), round(y[4], 1), len(y[5])] for k, y in tur.items()}}


def esik_ogren(durum):
    """Yüksek oranlı önerinin eşiğini ölçüm defterinden öğrenir. Her maçtan yalnız ilk uygun an sayılır (aynı maçın oranları birlikte tutar).
    Bir dilim telefona ancak o eşikte ve daha sıkı eşiklerin hepsinde, 15 maçlık "İddaa ortalaması" (100 TL'den 85) ön bilgisiyle bile yatırılanı
    geri getiriyorsa açılır; kayıt kötüleşirse kendiliğinden sıkılaşır ya da kapanır."""
    hayalet_isaretle(durum)
    donus_ogren(durum)
    satir = []
    for kid, m_ in durum.get("_olcum", {}).items():
        if not m_.get("son"):
            continue
        for x in m_["s"]:
            if x.get("rc") == 0 or x["dk"] < ILK_DAKIKA or not temiz_an(x, (durum.get("_defter") or {}).get(kid)):
                continue
            for o in x["o"]:
                if len(o) > 6 and o[6] in (0, 1) and 3.0 <= o[3] < 18.0 and o[5] * o[3] >= 1.0 and 0.02 <= o[5] - o[4] <= FARK_UST and o[5] >= 0.08 and not ters_an(x, o[0], o[2]):
                    fark = (x["h"] - x["a"]) * {"1": 1, "2": -1}.get(str(o[2]), 0)
                    if fark > -3:  # kopmuş maçta geride olan takıma öneri verilmiyor
                        satir.append((kid, x["dk"], o[3], o[5] * o[3], o[4], o[6]))
    sonuc = {}
    for alt_, ust_, adaylar_, en_az in YUKSEK_DILIM:
        olc = []
        for e in adaylar_:
            ilk = {}
            for r in satir:
                if alt_ <= r[2] < ust_ and r[3] >= e and (r[0] not in ilk or (r[1], -r[3]) < (ilk[r[0]][1], -ilk[r[0]][3])):
                    ilk[r[0]] = r
            v = list(ilk.values())
            don = sum(r[2] * r[5] for r in v)
            olc.append((e, len(v), sum(r[5] for r in v), sum(r[4] for r in v), don, (don + 15 * 0.85) / (len(v) + 15)))
        esik = next((o[0] for i, o in enumerate(olc) if o[1] >= en_az and all(y[5] >= 1.0 for y in olc[i:] if y[1] >= 5)), None)
        y = next((o for o in olc if o[0] == esik), olc[0])
        sonuc[f"{alt_:g}-{ust_:g}"] = {"esik": esik, "mac": y[1], "tuttu": y[2], "iddaa": round(y[3], 1), "don": round(100 * y[4] / max(1, y[1]))}
    durum["esik_ogren"] = sonuc
    return sonuc


# 27.12 (kullanıcı: "1.40-1.60 oranlı ayrı bir bildirim sekmesi; tutacağını düşününce atsın", "maç önü 1.20 olan oran zaman geçince 1.50 olur"):
# düşük oranlı canlılar ntfy'de ayrı konuya (konu adı + "-dusuk") gider. Ölçümde bu oranların %52'si tuttu, başa baş için %67 gerekir. İki aile
# izlenir. "gollu" ancak en az 15 maçta, 15 maçlık İddaa ortalaması ön bilgisiyle bile yatırılanı geri getirince açılır. "hesap" 27.12'de
# kullanıcının üçüncü isteğiyle açıldı: hesap x oran >= 0.90 olan ilk anlar 41 maçta 27 tuttu (%66), 100 TL'den 101: başa baş, kâr değil.
DUSUK = (1.40, 1.65)
DUSUK_DEGER = 1.0
# 27.12 (kullanıcı: "maçlar artınca kâr azalmasın"): "hesap" ailesinin eşiği artık kayıttan öğreniliyor. En düşük eşik seçilir; yeter ki 20+ maçta,
# 15 maçlık İddaa ortalaması (85) ön bilgisiyle bile 100 TL'den en az 93 dönsün ve daha sıkı eşikler ortalamadan kötü olmasın. Gevşek dilim (0.86) ancak kendi
# kaydı bunu tutturunca açılır; 0.90 bozulursa eşik kendiliğinden sıkılaşır. Kart bilgisi olmayan maçlar hiç alınmaz: orada hesabın yüksek dediği
# oranlar da kaybettiriyor (hesap x oran 0.90+ iken 495 oranda 100 TL'den 72; kart bilgisi olanlarda 889 oranda 98)
# 28.12: denenen eşikler artık 1.00'dan başlar. Altı, kendi hesabımıza göre bile zararına; kayıt da öyle diyor (0.90: 53 maçta 100 TL'den 87, 0.93: 20 maçta 91;
# telefona giden 18 öneride 11 tuttu, 94). "Veri destekliyorsa 0.04 gevşer" de kalktı: şut artık hesabın içinde, iki kez sayılıyordu
DUSUK_ESIK = (1.0, 1.02, 1.04)
DUSUK_HEDEF = 0.93
DUSUK_AD = {"hesap": "hesabımızın tutmaya yakın gördüğü", "gollu": "bol gol beklenen maçta geciken gol (üst)"}


def on_ust(lh, la, sov):
    """Maçtan önce bu gol çizgisinin üstünün ihtimali."""
    try:
        return 1 - sum(pois(k, lh + la) for k in range(math.floor(float(sov)) + 1))
    except (TypeError, ValueError):
        return 0.0


def dusuk_esik_sec(olc):
    """olc: [(eşik, maç, toplam dönüş)] artan eşikle. Seçilen eşik ya da None (hepsi kapalı)."""
    iyi = lambda n, don: (don + 15 * 0.85) / (n + 15) >= DUSUK_HEDEF
    for i, (e, n, don) in enumerate(olc):
        if n >= 20 and iyi(n, don) and all(d_ / n_ >= 0.85 for _, n_, d_ in olc[i + 1:] if n_ >= 20):  # daha sıkısı ortalamadan kötüyse kayıt çelişkili
            return e
    return next((e for e, n, _ in olc if e >= DUSUK_DEGER and n < 20), None)  # hepsi zayıfsa henüz ölçülmemiş en düşük sıkı eşik


def dusuk_aile(st, sov, n, od, p, ipi, lb, kart_var, esik=DUSUK_DEGER):
    """1.40-1.65 oranlı bahsin girdiği izleme aileleri."""
    v = []
    if DUSUK[0] <= od <= DUSUK[1]:
        if kart_var and p * od >= esik and p - ipi <= FARK_UST:
            v.append("hesap")
        if kart_var and st in (14, 18) and str(n) == "Üst" and lb and on_ust(lb[0], lb[1], sov) >= 0.75:
            v.append("gollu")
    return v


def dusuk_ogren(durum):
    """Düşük oran ailelerinin karnesi (her maçtan ilk uygun an), "hesap" ailesinin öğrenilen eşiği ve sayfada gösterilecek son izlenenler."""
    donus_ogren(durum)
    def topla(esik):
        aile, liste = {a_: [] for a_ in DUSUK_AD}, []
        for kid, m_ in durum.get("_olcum", {}).items():
            gorulen = set()
            for x in sorted(m_["s"], key=lambda x: x["dk"]):
                if x["dk"] < ILK_DAKIKA or not temiz_an(x, (durum.get("_defter") or {}).get(kid)):
                    continue
                aday = {}
                for o in x["o"]:
                    for a_ in dusuk_aile(o[0], o[1], o[2], o[3], o[5], o[4], x.get("lb"), x.get("rc") != 0, esik):
                        if a_ not in gorulen and not ters_an(x, o[0], o[2]) and (a_ not in aday or o[5] * o[3] > aday[a_][5] * aday[a_][3]):
                            aday[a_] = o
                for a_, o in aday.items():
                    gorulen.add(a_)
                    y = o[6] if len(o) > 6 else None
                    if y in (0, 1):
                        aile[a_].append((o[3], y, o[4]))
                    ev, _, dep = m_["ad"].partition(" - ")
                    liste.append({"t": m_["t"], "mac": m_["ad"], "ad": bahis_adi(o[0], o[1], o[2], ev, dep, x["h"], x["a"]), "oran": o[3], "dk": x["dk"],
                                  "skor": [x["h"], x["a"]], "sonuc": None if y is None else bool(y), "aile": a_})
        return aile, liste
    # her işaretin kendi karnesi, maç başına ilk an; düşük: 1.40-1.65 ve hesap x oran >= 0.86, yüksek: 3-12 ve >= 1.00: [maç, tutan, dönüş, İddaa, varyans]
    is_ = {}
    for kid, m_ in durum.get("_olcum", {}).items():
        gor, ol_ = set(), ((durum.get("_defter") or {}).get(kid) or {}).get("o") or []
        for x in sorted(m_["s"], key=lambda x: x["dk"]):
            # 27.12 öncesi anlarda korner ölçüme yazılmıyordu: maç defterindeki dakikalardan sayılır
            say_ = lambda tur: [sum(1 for z_ in ol_ if z_[1] == tur and z_[2] == t_ and z_[0] <= x["dk"]) for t_ in (0, 1)]
            ko_ = x.get("ko") or (say_("k") if any(z_[1] == "k" for z_ in ol_) else None)
            for o in x["o"] if x["dk"] >= ILK_DAKIKA and not x.get("cg") else ():
                b_ = "düşük" if DUSUK[0] <= o[3] <= DUSUK[1] and o[5] * o[3] >= 0.86 else "yüksek" if 3 <= o[3] <= 12 and o[5] * o[3] >= 1.0 else None
                if not b_ or len(o) < 7 or o[6] not in (0, 1):
                    continue
                for k_, yon_ in isaretler(o[0], o[2], (x["h"], x["a"]), x.get("lb"), x["dk"], x.get("su"), ko_, x.get("gd"), x.get("b10"), x.get("bt"), say_("r"), x.get("at")).items():
                    if (k_, yon_) in gor:
                        continue
                    gor.add((k_, yon_))
                    y_ = is_.setdefault(k_, {}).setdefault("destek" if yon_ > 0 else "karşı", [0, 0, 0.0, 0.0, 0.0])
                    y_[0] += 1; y_[1] += o[6]; y_[2] += o[3] * o[6]; y_[3] += o[4]; y_[4] += o[4] * (1 - o[4])
    sayilan = []
    for k_, x in is_.items():
        d_, r_ = x.get("destek"), x.get("karşı")
        if k_ not in GUCLU_ISARET and d_ and r_ and min(d_[0], r_[0]) >= 40:
            f_ = (d_[1] - d_[3]) / d_[0] - (r_[1] - r_[3]) / r_[0]
            if f_ >= 2 * math.sqrt(d_[4] / d_[0] ** 2 + r_[4] / r_[0] ** 2):
                sayilan.append(k_)
    hepsi = {e: topla(e) for e in DUSUK_ESIK}
    olc = [(e, len(hepsi[e][0]["hesap"]), sum(o * y for o, y, _ in hepsi[e][0]["hesap"])) for e in DUSUK_ESIK]
    esik = dusuk_esik_sec(olc)
    aile, liste = hepsi[esik or DUSUK_DEGER]
    kay = {}
    for a_, v in aile.items():
        don = sum(o * y for o, y, _ in v)
        kay[a_] = {"mac": len(v), "tuttu": sum(y for _, y, _ in v), "iddaa": round(sum(q for _, _, q in v), 1), "don": round(100 * don / max(1, len(v))),
                   "acik": esik is not None if a_ == "hesap" else len(v) >= 15 and (don + 15 * 0.85) / (len(v) + 15) >= 1.0}
    durum["dusuk"] = {"aile": kay, "isaret": {k_: {y_: [z_[0], z_[1], round(100 * z_[2] / z_[0]), round(z_[3], 1)] for y_, z_ in x.items()} for k_, x in is_.items()}, "sayilan": sayilan,
                      "esik": esik, "dilim": [[e, n, round(100 * d_ / max(1, n))] for e, n, d_ in olc],
                      "liste": sorted(liste, key=lambda z: -z["t"])[:25]}
    return kay


def dusuk_konu(konu):
    return konu + "-dusuk" if konu else ""


def dusuk_mesaj(durum, simdi, konu, gun=None):
    """Düşük oran sekmesine: bir kez tanıtma, sonra her gece kısa karne (önce telefona gidenler, sonra ölçümde izlenenler)."""
    d_ = durum.get("dusuk") or {}
    if not konu or not d_.get("aile"):
        return
    kay = "\n".join(f"• {bas_harf(DUSUK_AD[a_])}: {x['mac']} maçta {x['tuttu']} tuttu, 100 TL'den {x['don']} TL. {'AÇIK' if x['acik'] else 'Henüz kapalı.'}"
                    for a_, x in d_["aile"].items() if x["mac"])
    if gun is None:
        if durum.get("dusuk_selam") == 2:
            return
        baslik = "Düşük oran sekmesi hazır"
        metin = ("3.00'ün altındaki canlı öneriler yalnız buraya gelir, gece de karnesi. Ölçümde başa baş çıktılar, kâr garantisi yok: "
                 "10 önerinin 3-4'ü yatar. Yüksek girme.\n" + kay)
    else:
        # 28.12 (kullanıcı: "düşük canlı bahislerin özeti de verilsin"): o gün bu sekmeye giden bütün öneriler tek tek, sonuçlarıyla
        giden = [x for x in durum.get("oneriler", []) if x.get("bildirildi") and x["oran"] < 3.0 and (x.get("dusuk") or x.get("orta"))]
        v = [x for x in giden if x.get("gun") == gun]
        bit = lambda w: [x for x in w if x.get("sonuc") in (True, False)]
        don = lambda w: f"{len(w)} öneride {sum(x['sonuc'] for x in w)} tuttu; her birine 100 TL konsa ortalama {100 * sum(x['oran'] * x['sonuc'] for x in w) / len(w):.0f} TL dönerdi"
        if v:
            b_ = bit(v)
            baslik = f"Düşük oran özeti: {len(v)} öneri, {sum(x['sonuc'] for x in b_)} tuttu"
            # 31.12 (kullanıcı: "başka gol olmaz dediği zaman skorun kaç kaç olduğu da yazsın ki doğrulayabileyim"): verildiği andaki skor ve bitiş skoru.
            # Eskiden 30'dan sonrası sessizce kesiliyordu (59 öneri yazıp 30'unu gösterdi); şimdi hepsi yazılır, sığmayan ikinci mesaja geçer
            metin = "\n".join(ozet_satiri(x) for x in sorted(v, key=lambda x: x["t"]))
            if b_:
                metin += "\n\nGün: " + don(b_) + "."
        else:
            v = [x for x in d_.get("liste", []) if f"{datetime.fromtimestamp(x['t'], TR):%Y-%m-%d}" == gun and x["sonuc"] is not None]
            if not v:
                return
            baslik = f"Düşük oran: dün telefona öneri gitmedi; izlenen {len(v)}, tutan {sum(x['sonuc'] for x in v)}"
            metin = "\n".join(ozet_satiri(x) for x in v[:8])
        if len({x.get("gun") for x in bit(giden)}) > 1:
            metin += "\nBaşından beri: " + don(bit(giden)) + "."
        metin += "\n100'ün altı zarar demek. Bu bir karne, oyna çağrısı değil."
    try:
        parca = mesaj_bol(metin)
        for i, p_ in enumerate(parca):
            u.bildirim_gonder(dusuk_konu(konu), baslik + (f" ({i + 1}/{len(parca)})" if len(parca) > 1 else ""), p_, 3, "seedling")
        durum["dusuk_selam"] = 2
    except Exception as h:
        print(f"Düşük oran mesajı gönderilemedi: {type(h).__name__}")


def ozet_satiri(x):
    """Özetteki bir öneri: verildiği dakika ve o andaki skor, bitince maçın skoru. "Başka gol olmaz" gibi bahis ancak ikisi yan yana görülünce doğrulanır."""
    sk, son = x.get("skor"), x.get("son_skor")
    return (f"{ {True: '✅', False: '❌'}.get(x.get('sonuc'), '⏳')} {x['mac']} ({x['dk']}'" + (f", {sk[0]}-{sk[1]} iken" if sk else "") + f") {x['ad']} · {x['oran']:.2f}"
            + (f" → {son[0]}-{son[1]} bitti" if son and x.get("sonuc") in (True, False) else ""))


def mesaj_bol(metin, sinir=3600):
    """ntfy bir mesajda 4.096 bayt gösterir, uzununu dosya eki yapar. Satır ortasından kesmeden parçalara ayırır."""
    parca, boy = [[]], 0
    for s_ in metin.split("\n"):
        b_ = len(s_.encode()) + 1
        if parca[-1] and boy + b_ > sinir:
            parca.append([])
            boy = 0
        parca[-1].append(s_)
        boy += b_
    return ["\n".join(p_).strip("\n") for p_ in parca]


def bas_harf(x):
    return x[:1].replace("i", "İ").upper() + x[1:]


KORNER_PZ = (210, 211, 217, 218, 727, 731, 732, 829, 830)
KART_PZ = (791, 792, 733, 734)


def korner_olc(durum, kid, e, dk, sc):
    """27.12 (kullanıcı: "gol, korner vs"; "kart ve korner verilerini de sistem kendi kaydetsin"): canlı korner ve kart oranları o anki sayılarla
    birlikte, ölçüm dilimi başına bir kez. ks/kr: son görülen korner ve [sarı, sarı, kırmızı, kırmızı]; bitiş sayıları "fin"de (bitis_sayilari)."""
    m_ = durum.get("_olcum", {}).get(kid)
    ht, at = (sc or {}).get("ht") or {}, (sc or {}).get("at") or {}
    if not m_:
        return
    ko = [int(ht["co"]), int(at["co"])] if ht.get("co") is not None and at.get("co") is not None and (dk < 30 or int(ht["co"]) + int(at["co"])) else None
    kr = [int(x.get(k) or 0) for k in ("yc", "rc") for x in (ht, at)] if ht.get("yc") is not None and at.get("yc") is not None else None
    if ko:
        m_["ks"] = [*ko, dk]
    if kr:
        m_["kr"] = [*kr, dk]
    i_ = m_["s"][-1]["i"] if m_["s"] else None
    if i_ is None or not (ko or kr) or m_.get("ki") == i_ or "_det" not in e and (m_.get("kyok", 0) >= 2 or durum.get("_korner_hak", 1) <= 0):
        return
    if "_det" not in e:
        durum["_korner_hak"] = durum.get("_korner_hak", 1) - 1
    v = {ad: [[m.get("st"), m.get("sov"), str(o.get("n")), o.get("odd")] for m in pz for o in m.get("o") or [] if m.get("st") in tur] for pz in [
        [m for m in (e["_det"] if "_det" in e else (al(f"{SITE}/event/{e.get('i')}").get("data") or {}).get("m") or []) if m.get("t") == 4 and m.get("s") == 1]]
        for ad, tur, var in (("kor", KORNER_PZ, ko), ("kar", KART_PZ, kr)) if var}
    m_["ki"] = i_
    if not any(v.values()):
        m_["kyok"] = m_.get("kyok", 0) + 1
        return
    for ad, o in v.items():
        if o:
            m_.setdefault(ad, []).append({"dk": dk, "k": ko if ad == "kor" else kr, "s": [m_["s"][-1]["h"], m_["s"][-1]["a"]], "o": o})


def bitis_sayilari(sc):
    """Biten maçın İddaa'daki kesin sayıları: {"k": korner, "hk": ilk yarı korneri, "s": sarı, "r": kırmızı} (ev, dep); vermediği yazılmaz."""
    ht, at = (sc or {}).get("ht") or {}, (sc or {}).get("at") or {}
    v = {ad: [int(ht[k]), int(at[k])] for ad, k in (("k", "co"), ("hk", "hco"), ("s", "yc"), ("r", "rc")) if ht.get(k) is not None and at.get(k) is not None}
    if not sum(v.get("k", [0])):  # korner sayılmayan lig
        v.pop("k", None), v.pop("hk", None)
        if not sum(v.get("s", [0])):
            v.pop("s", None)
    return v


def yuksek_esik(durum, od):
    """Bu oranın dilimi için öğrenilen eşik; dilim kapalıysa ya da henüz ölçülmediyse None."""
    for alt_, ust_, _, _ in YUKSEK_DILIM:
        if alt_ <= od < ust_:
            return ((durum.get("esik_ogren") or {}).get(f"{alt_:g}-{ust_:g}") or {}).get("esik")
    return None


# 28.12 21.35: "hesap x oran" 1.00'ı geçince "kârlı görünüyor" yazıyorduk; kayıt öyle demiyor. Hesap İddaa'dan ayrıldığında farkın ne kadarı doğru çıkıyor: 247 maçın
# sabit anlarında 0.23 ± 0.29 (3.00 altı 0.47 ± 0.33), 27-28.12'nin dakika dakika kaydında 98 maçta -0.25 ± 0.36. 1 olsaydı hesap tam haklı, 0 olsaydı İddaa haklıydı.
# Bildirimde artık bu payla çekilmiş ihtimal ve GERÇEKTEN giden önerilerin sonucu yazar
GUVEN_ILK, GUVEN_SAPMA = 0.4, 0.3


def bahis_turu(st, n):
    return {4: "maç sonucu", 23: "maçın kalanı", 131: "karşılıklı gol", 14: "alt/üst", 18: "alt/üst", 34: "başka gol olmaz" if str(n) == "Olmaz" else "sıradaki gol"}.get(st)


def favori_mi(st, n, lb):
    """Bahis maç öncesi güçlü takımdan yana mı: True (favori), False (zayıf takım); taraf tutmuyorsa (beraberlik, alt/üst, karşılıklı gol) None."""
    y = lehine(st, n)
    return None if y is None or not lb else (lb[y] >= lb[1 - y])


def yon_turu(st, n, lb):
    """Bahis türü, taraf bahsinde favori / zayıf / berabere ayrımıyla."""
    t = bahis_turu(st, n)
    if not t or st not in (4, 23, 34) or str(n) == "Olmaz":
        return t
    f = favori_mi(st, n, lb)
    return f"{t} {'berabere' if f is None else 'favori' if f else 'zayıf'}"


def pay_bul(v):
    """v: maç -> [(İddaa'nın ihtimali, hesabın farkı (log-oran), sonuç, ağırlık)]. Farkın doğru çıkan payı ve maç kümeli sapması.
    29.12: ağırlık bir maçtaki kayıt sayısına bölünüyordu; o sayı sonuca bağlı (erken gol olan maçta 0-0 anı az), pay yanlı çıkıyordu. Aynı 251 maçta
    alt/üst 0.82 -> 0.76, karşılıklı gol 0.41 -> -0.11, maç sonucu 0.44 -> -0.01. Şimdi her an eşit, bir andaki seçenekler o anın ağırlığını paylaşır; ağırlık yalnız o anda bilinene bağlı."""
    w, payda = 0.0, 0.0
    for _ in range(12):
        pay = payda = 0.0
        for r in v:
            for a, b, y, g in r:
                p = 1 / (1 + math.exp(-(a + w * b)))
                pay += g * (y - p) * b
                payda += g * p * (1 - p) * b * b
        if payda <= 0:
            return None, None
        w = min(6.0, max(-6.0, w + pay / payda))
    ka = sum(sum(g * (y - 1 / (1 + math.exp(-(a + w * b)))) * b for a, b, y, g in r) ** 2 for r in v)
    return w, math.sqrt(ka) / payda


def guven_ogren(durum):
    """Hesabın İddaa'dan ayrıldığı farkın doğru çıkan payı, ön bilgiyle: durum["guven"] = {"w", "ham", "sapma", "mac", "tur": {bahis türü: [kullanılan, ham, sapma,
    maç]} (hem tür hem favori/zayıf/berabere ayrımıyla: yon_turu), "grup": {"gol": gol bahisleri ve favori tarafı, "öbür": zayıf takım, beraberlik, karşılıklı
    gol: [ham, sapma, maç]}}. 29.12 akşamüstü, düzelmiş güçle 320 maç: gol sayısı ve favori 0.69 ± 0.27 (üç ayrı dönemde 1.22, 0.43, 0.37; dört oran aralığında da
    artı), zayıf + beraberlik + karşılıklı gol 0.01 ± 0.35. Önceki ölçüm (yanlış güçle): 29.12, kırmızı kart bilgisi olmayanlarla 347 maç: hepsi 0.02 ± 0.21; alt/üst 0.51 ± 0.24 (22-26.12: 0.59, 27-29.12: 0.44), gol olmaz 0.45 ± 0.51;
    maç sonucu -0.14, maçın kalanı -0.23, karşılıklı gol -0.30, sıradaki gol -0.23 (± 0.34-0.39). Gol bahisleri birlikte 0.55 ± 0.27, öbürleri -0.22 ± 0.28."""
    lo = lambda q: math.log(min(0.985, max(0.015, q)) / (1 - min(0.985, max(0.015, q))))
    v, tur, grup = [], {}, {}
    for kid, m_ in durum.get("_olcum", {}).items():
        r, rt, rg = [], {}, {}
        for x in m_.get("s") or [] if m_.get("son") else []:
            if x["dk"] < ILK_DAKIKA or x.get("rc") == 0 or x.get("iptal") or not temiz_an(x, (durum.get("_defter") or {}).get(kid)):
                continue
            an_, ant, ang = [], {}, {}
            for o in x["o"]:
                if len(o) > 6 and o[6] in (0, 1) and 1.4 <= o[3] < 18:
                    z = (lo(o[4]), lo(o[5]) - lo(o[4]), o[6])
                    an_.append(z)
                    for t_ in {bahis_turu(o[0], o[2]), yon_turu(o[0], o[2], x.get("lb"))} - {None}:
                        ant.setdefault(t_, []).append(z)
                    if o[3] < 3.0:
                        ang.setdefault("gol" if gol_bahsi(o[0], o[2]) or favori_mi(o[0], o[2], x.get("lb")) else "öbür", []).append(z)
            r += [(*z, 1 / len(an_)) for z in an_]
            for hedef, kaynak_ in ((rt, ant), (rg, ang)):
                for k, y_ in kaynak_.items():
                    hedef.setdefault(k, []).extend((*z, 1 / len(y_)) for z in y_)
        if r:
            v.append(r)
        for hedef, kaynak_ in ((tur, rt), (grup, rg)):
            for k, z in kaynak_.items():
                hedef.setdefault(k, []).append(z)
    w, sap = pay_bul(v) if len(v) >= 30 else (None, None)
    if w is None or not sap:
        durum["guven"] = {"w": GUVEN_ILK, "ham": None, "sapma": None, "mac": len(v), "tur": {}, "grup": {}}
        return durum["guven"]
    cek = lambda w_, s_, on, on_s: round(min(1.0, max(0.0, (w_ / s_ ** 2 + on / on_s ** 2) / (1 / s_ ** 2 + 1 / on_s ** 2))), 3)
    g = {"w": cek(w, sap, GUVEN_ILK, GUVEN_SAPMA), "ham": round(w, 2), "sapma": round(sap, 2), "mac": len(v), "tur": {}, "grup": {}}
    for k, z in tur.items():
        w_, s_ = pay_bul(z) if len(z) >= 30 else (None, None)
        if s_:
            g["tur"][k] = [cek(w_, s_, g["w"], 0.35), round(w_, 2), round(s_, 2), len(z)]
    for k, z in grup.items():
        w_, s_ = pay_bul(z) if len(z) >= 30 else (None, None)
        if s_:
            g["grup"][k] = [round(w_, 2), round(s_, 2), len(z)]
    durum["guven"] = g
    return g


def gol_bahsi(st, n):
    """Kaç gol olacağıyla ilgili bahis (alt/üst, başka gol olmaz); karşılıklı gol değil, o hangi takımın atacağına da bağlı."""
    return st in (14, 18) or st == 34 and str(n) == "Olmaz"


TEK_PAY = 0.25


def tek_basina(durum, st, n, lb=None):
    """3.00 altında bu tür bahiste bizim hesabın sözü tek başına yeter mi: kayıtta İddaa'dan ayrıldığı farkın en az dörtte biri doğru çıkmışsa. Kayıt birikince
    kendiliğinden değişir. Az kayıtta başlangıç: gol bahisleri ve favoriden yana olanlar evet, öbürleri hayır.
    29.12 denetimi: ölçümün sapması (0.25-0.43) sınırdan büyük; yalnız 28.12 çıkarılınca "öbür" 0.15'ten 0.57'ye fırlayıp açılıyordu. Başlangıç kararı artık
    ancak ölçüm bir sapma payıyla da sınırın öbür yanındaysa değişir."""
    gol = gol_bahsi(st, n) or bool(favori_mi(st, n, lb))
    x = ((durum.get("guven") or {}).get("grup") or {}).get("gol" if gol else "öbür")
    return gol if not x or x[2] < 100 else x[0] + x[1] >= TEK_PAY if gol else x[0] - x[1] >= TEK_PAY


def piyasa_karari(durum, q, st, n, od, ipi, p=None, lb=None):
    """Yabancı canlı orana göre öneri neden gitmesin (yazı) ya da None. q: yabancı şirketlerin ihtimali (piyasa_q), bilinmiyorsa None.
    29.12 17.05: hesabın tek başına yetmediği türlerde (zayıf takım, beraberlik, karşılıklı gol) 3.00 altında yabancı şirketlerin açık desteği aranır: İddaa'dan en az 2
    puan fazla. Her günü yalnız önceki günlerden öğrenerek oynatınca (24-29.12) bu türler 13 maçta 5 (100 TL'den 91), öbürleri 54 maçta 31 (122) tuttu; hepsi birlikte 63
    maçta 33 (114). Oran bilinmiyorsa da beklenir: 29.12'de SportScore'la eşleşen 17 canlı maçın 17'sinde yabancı oran vardı."""
    if od < 3.0 and not tek_basina(durum, st, n, lb) and (q is None or q < ipi + 0.02):
        return "bu bahis türünde hesabımız tek başına yeterli değil, " + ("yabancı şirketlerin oranı bekleniyor" if q is None else "yabancı şirketler de açıkça desteklemiyor")
    if q is None:
        return None
    if q < ipi * 0.97:
        return f"yabancı şirketlerin canlı oranı bu bahse %{100 * q:.0f} veriyor, İddaa'dan da az; hesabımız yalnız kaldı"
    if p is not None and p * od < 1.0 and q < ipi:
        # 29.12, Melbourne 4.5 Üst 2.22: hesabımız %44 (dönüş 97), İddaa %37.1, yabancı %36.5
        return "kendi hesabımıza göre de başa başın biraz altında, yabancı şirketler de desteklemiyor"
    return None


def guven_payi(durum, st=None, n=None, lb=None):
    g = durum.get("guven") or {}
    t = g.get("tur") or {}
    return ((lb and t.get(yon_turu(st, n, lb))) or t.get(bahis_turu(st, n)) or [g.get("w", GUVEN_ILK)])[0]


def gercekci(durum, p, q, st=None, n=None, lb=None):
    """İddaa'nın ihtimali ile hesabın arasında, bu bahis türünün kaydında doğru çıkan pay kadar hesaba yakın ihtimal."""
    lo = lambda z: math.log(min(0.985, max(0.015, z)) / (1 - min(0.985, max(0.015, z))))
    return 1 / (1 + math.exp(-(lo(q) + guven_payi(durum, st, n, lb) * (lo(p) - lo(q)))))


def giden_karne(durum, yuksek):
    """Telefona gerçekten gitmiş ve sonuçlanmış önerilerin karnesi, tek cümle."""
    v = [o for o in durum.get("oneriler", []) if o.get("bildirildi") and o.get("sonuc") in (True, False) and (o["oran"] >= 3.0) == yuksek]
    if len(v) < 10:
        return "Henüz yeterli kayıt yok, deneme aşamasında."
    don = 100 * sum(o["oran"] * o["sonuc"] for o in v) / len(v)
    en = max(o["oran"] * o["sonuc"] for o in v)
    y = f"Gerçek kayıt: {'3.00 ve üstü' if yuksek else '3.00 altı'} giden {len(v)} öneriden {sum(o['sonuc'] for o in v)} tuttu, 100 TL'den {don:.0f} TL döndü"
    if don >= 100 and yuksek and 100 * (don / 100 * len(v) - en) / len(v) < 115:
        y += f"; {en:.2f} oranlı tek isabet olmasa {100 * (don / 100 * len(v) - en) / len(v):.0f} TL"
    return y + ". Kâr kanıtlı değil."


def olcum_agirligi(durum):
    """Önerilerde hesabımın İddaa'dan farkının ne kadarına güvenilecek: 40 maçtan önce bütünüyle (öneriler parasız izlenir),
    sonra ölçülen ağırlık (kanıt yoksa 0'a iner ve öneriler kendiliğinden kesilir)."""
    k = durum.get("olcum_karne") or {}
    n = k.get("mac") or 0
    if n < 40:
        return 1.0
    return min(1.0, max(0.0, k.get("agirlik") or 0.0)) if (k.get("z") or 0) >= 1.0 else 0.0


_AD_KOD = {}


def ad_benzer(x, y_):
    """İki takım adının benzerliği (0-1). Yaş grubu, kadın ve ikinci takım işareti tutmuyorsa 0."""
    k = []
    for ad in (x, y_):
        if ad not in _AD_KOD:
            sade = unicodedata.normalize("NFKD", ad.lower().replace("ı", "i")).encode("ascii", "ignore").decode()  # 28.12: "Béja" içindeki "b" ikinci takım sanılıyordu
            _AD_KOD[ad] = (u.ad_anahtari(ad), frozenset({"w": "k", "women": "k", "ladies": "k"}.get(z, z.replace(" ", "")) for z in re.findall(r"\b(u ?\d\d|k|w|ii|b|rezerv|gencler|women|ladies)\b", re.sub(r"[^a-z0-9]+", " ", sade))))
        k.append(_AD_KOD[ad])
    (a, i1), (b, i2) = k
    if i1 != i2 or not a or not b:
        return 0.0
    if set(a.split()) <= set(b.split()) or set(b.split()) <= set(a.split()):
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def mac_esle(e, on, simdi):
    """Canlı maçın maç önü kaydı (numarası), adı farklı yazılmışsa benzerlikle. 27.12: İddaa maç önünde "AC Cesena - AC Pisa", canlıda "Cesena - Pisa"
    yazıyor; numara da yalnız vitrindeki 15 maçta geliyor, öbürleri "maç öncesi oranı yok" sayılıp atlanıyordu. Başlama saati de tutmalı."""
    sk = skor_oku(e.get("sc"))
    if not sk:
        return None
    bas = simdi - 60 * (sk[2] + (15 if sk[2] > 45 or sk[5] in (3, 4) else 0))
    v = sorted(((min(ad_benzer(str(e.get("hn")), x[0]), ad_benzer(str(e.get("an")), x[2])), k) for k, o in on.items()
                if abs(o.get("d", 0) - bas) <= 45 * 60 for x in [str(o["ad"]).partition(" - ")]), reverse=True)
    return v[0][1] if v and v[0][0] >= 0.7 and (len(v) < 2 or v[1][0] <= v[0][0] - 0.15) else None


def canli_liste(on):
    """O an oynanan bütün futbol maçları: oranlar ve skor kutusu. 27.12'ye dek "live-events-for-widget" okunuyordu; o liste İddaa'nın ana sayfa
    vitrini ve en çok 15 futbol maçı veriyor: 26.12 saat 18.00'de oranı bilinen 125 maçın 20'si görüldü. Tam liste canlı bültende (type=1);
    skorlar ayrı sözlükte ("sc"). Vitrin yine okunur: aynı maçta skoru daha yeni olan alınır, maç önü numarası (mpi) oradan gelir; vitrinde
    olmayan maçın numarası maç önü bülteninden adla bulunur."""
    tam, hata = {}, None
    try:
        d = al(f"{SITE}/events?st=1&type=1&version=0").get("data") or {}
        sc = d.get("sc") or {}
        tam = {str(e.get("i")): {**e, "sc": sc[str(e.get("i"))]} for e in d.get("events") or [] if sc.get(str(e.get("i")))}
    except Exception as h_:
        hata = h_
    try:
        vitrin = al(f"{SITE}/live-events-for-widget?sportId=1").get("data") or []
    except Exception:
        if hata:
            raise
        vitrin = []
    if hata:
        print(f"Canlı bülten okunamadı ({type(hata).__name__}); bu tur yalnız vitrindeki {len(vitrin)} maç")
    for e in vitrin:
        i = str(e.get("i"))
        t_ = tam.get(i)
        if t_ is None or ((e.get("sc") or {}).get("t") or 0) > ((t_.get("sc") or {}).get("t") or 0):
            tam[i] = e  # vitrinin oranı ve skoru birlikte alınır: ikisi aynı ana ait kalır
        elif e.get("mpi"):
            t_["mpi"] = e["mpi"]
    # 23.12: vitrin sportId=1 istense de basketbolu da veriyor; sayıya ve maç defterine karışıyordu
    canli = [e for e in tam.values() if (e.get("sid") or (e.get("sc") or {}).get("sid") or 1) == 1]
    adla = {v["ad"]: k for k, v in on.items()}
    try:
        ligler = u.iddaa_ligleri()
    except Exception:
        ligler = {}
    for e in canli:
        yas = re.search(r"\bU ?(\d\d)\b", str(ligler.get(str(e.get("ci"))) or ""))
        if yas:
            e["_yas"] = f"U{yas[1]}"
        if not e.get("mpi"):
            k = adla.get(f"{e.get('hn')} - {e.get('an')}") or mac_esle(e, on, time.time())
            if k and k != str(e.get("i")):
                e["mpi"] = int(k) if k.isdigit() else k
    return canli


ESPN_CANLI = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?limit=900"
_ESPN = {"t": 0.0, "v": []}


_ESPN_LIG = {}  # ESPN lig kısa adı ("aus.w.1") -> kadın ligi mi; durum["espn_lig"] ile çalışmalar arasında taşınır


def espn_kadin(e):
    """ESPN kadın takımlarını erkeklerle aynı adla yazıyor ("Canberra United"); ayıran tek şey lig. 28.12: Western Sydney - Canberra kadınlar maçının
    şutu (21-10) ESPN'de vardı, ad ayrımı yüzünden eşleşmedi; kullanıcı fark etti. Lig adı olayda ("A-League Women"), kısa adı bağlantılarda yazılı."""
    ad = str((e.get("competitions") or [{}])[0].get("altGameNote") or "")
    if re.search(r"\b(women|woman|ladies|femen\w*|f[eé]min\w*|femmin\w*|frauen|vrouwen|damen|nwsl|wsl)\b|women", ad, re.I):
        return True
    lig = next((m.group(1) for x in e.get("links") or [] for m in [re.search(r"/league/([\w.]+)", str(x.get("href") or ""))] if m), "")
    if not lig:
        return False
    if lig not in _ESPN_LIG:
        try:  # her lig bir kez sorulur
            _ESPN_LIG[lig] = str(al(f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/{lig}").get("gender") or "").upper().startswith("F")
        except Exception:
            return ".w." in lig or lig.endswith(".w") or "nwsl" in lig
    return _ESPN_LIG[lig]


def espn_canli(simdi):
    """O an oynanan maçların şut, isabetli şut, korner ve topa sahip olma sayıları (ESPN'in açık skor listesi, dakikada bir tek istek).
    27.12 (kullanıcı: "düşük oranlı canlılar sadece oran farkından seçiliyor, onu ben de yaparım; farklı bir şey görmen lazım")."""
    if time.time() - _ESPN["t"] < 45:
        return _ESPN["v"]
    _ESPN["t"] = time.time()
    v = []
    try:
        # ESPN'in günü Amerika saatine göre: gece yarısından sonra oynananlar bir önceki günde durur (iki günü tek sorguda kabul etmiyor)
        for e in [e for g_ in sorted({f"{simdi - timedelta(hours=9):%Y%m%d}", f"{simdi:%Y%m%d}"}) for e in al(f"{ESPN_CANLI}&dates={g_}").get("events") or []]:
            if ((e.get("status") or {}).get("type") or {}).get("state") != "in":
                continue
            t_ = {x.get("homeAway"): x for x in e["competitions"][0].get("competitors") or []}
            if set(t_) != {"home", "away"} or not all(x.get("statistics") for x in t_.values()):
                continue
            say_ = [{z.get("name"): z.get("displayValue") for z in t_[k]["statistics"]} for k in ("home", "away")]
            sayi_ = lambda ad: [int(float(z.get(ad) or 0)) for z in say_]
            try:
                bas = datetime.fromisoformat(str(e.get("date")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                bas = None
            ek_ad = " (K)" if espn_kadin(e) else ""
            v.append({"bas": bas, "ham": [str(t_[k]["team"].get("displayName") or "").strip() + ek_ad for k in ("home", "away")], "ad": [u.ad_anahtari(t_[k]["team"].get("displayName") or "") for k in ("home", "away")], "skor": [int(t_[k].get("score") or 0) for k in ("home", "away")],
                      # [ev sarı, dep sarı, ev kırmızı, dep kırmızı]: İddaa kart vermeyen maçta hesap ve kayıt bunu kullanır
                      "kart": [sum(1 for z in e["competitions"][0].get("details") or [] if z.get(tur) and str((z.get("team") or {}).get("id")) == str(t_[k]["team"].get("id")))
                               for tur in ("yellowCard", "redCard") for k in ("home", "away")],
                      "sut": sayi_("totalShots"), "isabet": sayi_("shotsOnTarget"), "korner": sayi_("wonCorners"), "top": sayi_("possessionPct")})
    except Exception as h_:
        print(f"ESPN canlı istatistiği okunamadı: {type(h_).__name__}: {str(h_)[:80]}")
    _ESPN["v"] = v
    return v


# 27.12 (kullanıcı: "şut verisini bulup bulamayacağına bak"): ikinci kaynak, BSD (sports.bzzoiro.com, futbolu ücretsiz, günde 7.500 istek). ESPN'de
# olmayan ligleri de veriyor: Fas, Tunus, Nijerya, Portekiz 3. Lig, İtalya Serie C, İngiltere Ulusal Lig... Anahtar BSD_ANAHTAR gizli değerinde; yoksa atlanır.
ESKI_SAYI = 480  # saniye: kaynak bu kadardır okunamıyorsa eldeki sayı şimdikiymiş gibi kullanılmaz (29.12 okumasında bulundu: BSD ve PitchAPI'de süresizdi)
BSD = "https://sports.bzzoiro.com/api/v2"
BSD_GUNLUK = 6500
_BSD = {"t": 0.0, "v": [], "ist": {}, "ok": {}, "gun": "", "n": 0, "hata": ""}


def bsd_al(yol):
    gun = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if _BSD["gun"] != gun:
        _BSD.update(gun=gun, n=0)
    if _BSD["n"] >= BSD_GUNLUK:
        raise RuntimeError("günlük BSD hakkı doldu")
    _BSD["n"] += 1
    istek = urllib.request.Request(BSD + yol, headers={"Authorization": "Token " + os.environ["BSD_ANAHTAR"].strip(), "Accept": "application/json", "User-Agent": "kupon-uygulamasi (kisisel kullanim)"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        return json.loads(r.read())


def bsd_canli():
    """BSD'de o an oynanan maçlar: [{"id", "ad": (ev, dep), "skor"}]; dakikada bir. Anahtar yoksa ya da hata varsa boş."""
    if not os.environ.get("BSD_ANAHTAR", "").strip() or time.time() - _BSD["t"] < 50:
        return _BSD["v"]
    _BSD["t"], v = time.time(), []
    ad = lambda x: str((x.get("name") or x.get("short_name")) if isinstance(x, dict) else x or "")
    try:
        d = bsd_al("/events/live/")
        for e in d if isinstance(d, list) else d.get("results") or d.get("events") or d.get("data") or []:
            ev, dep = (ad(e.get(f"{y_}_team") or e.get(f"{y_}_team_name") or e.get(y_)) for y_ in ("home", "away"))
            if ev and dep and e.get("id") is not None and e.get("home_score") is not None and e.get("away_score") is not None:
                v.append({"id": e["id"], "ham": [ev, dep], "ad": [u.ad_anahtari(ev), u.ad_anahtari(dep)], "skor": [int(e["home_score"]), int(e["away_score"])]})
        if not v and _BSD["hata"] != "bos":
            _BSD["hata"] = "bos"
            print(f"BSD canlı listesi boş ya da tanınmadı: {str(d)[:300]}")
    except Exception as h_:
        if _BSD["hata"] != type(h_).__name__:
            _BSD["hata"] = type(h_).__name__
            print(f"BSD canlı listesi okunamadı: {type(h_).__name__}: {str(h_)[:80]}")
    _BSD["v"] = v
    return v


def bsd_istatistik(x):
    """Eşleşen BSD maçının sayıları (3 dakikada bir okunur). Şut veren maçta espn_canli ile aynı biçimde. 28.12 denemesi: Fas ve Portekiz 2. Lig'de maç
    oynanırken şut, korner boş (null) geliyor, tehlikeli atak geliyor; o zaman "sut" None kalır. "atak": tehlikeli ataklar (ev, dep); "kart": [ev sarı,
    dep sarı, ev kırmızı, dep kırmızı], kaynağın kart verdiği belli değilse None (boş, sıfır sayılmaz)."""
    t_, v = _BSD["ist"].get(x["id"], (0, None))
    if time.time() - t_ >= 170:
        try:
            s_ = (bsd_al(f"/events/{x['id']}/stats/") or {}).get("stats") or {}

            def sayi_(k):
                z = [(s_.get(y_) or {}).get(k) for y_ in ("home", "away")]
                z = [q.get("value") if isinstance(q, dict) else q for q in z]
                return None if None in z else [int(float(q)) for q in z]
            sut, kart = sayi_("total_shots"), None
            if not sut and sayi_("shots_on_target") and sayi_("shots_off_target"):
                # 28.12: Nijerya'da toplam boş, isabetli ve isabetsiz dolu geliyor; şut sayılmıyordu. 29 maçta bitiş şutuyla fark aynı yöne gidiyor (r 0.92)
                sut = [sum(z) for z in zip(sayi_("shots_on_target"), sayi_("shots_off_target"), sayi_("blocked_shots") or [0, 0])]
            sari, kirmizi = sayi_("yellow_cards"), sayi_("red_cards")
            if sari and kirmizi:
                kart = sari + kirmizi
            elif s_:
                o_ = [z for z in (bsd_al(f"/events/{x['id']}/incidents/") or {}).get("incidents") or [] if z.get("type") == "card"]
                if o_:  # en az bir kart yazılmışsa bu ligde kart veriyor demektir
                    say_ = lambda ev, kir: sum(1 for z in o_ if bool(z.get("is_home")) == ev and (str(z.get("card_type")) != "yellow") == kir)
                    kart = [say_(True, False), say_(False, False), say_(True, True), say_(False, True)]
            _BSD["ok"][x["id"]] = time.time()
            v = {"sut": sut if sut and sum(sut) else None, "isabet": sayi_("shots_on_target"), "korner": sayi_("corner_kicks"),
                 "top": sayi_("ball_possession"), "kart": kart, "atak": sayi_("dangerous_attack"), "kaynak": "BSD"} if s_ else None
        except Exception:
            if time.time() - _BSD["ok"].get(x["id"], 0) > ESKI_SAYI:
                v = None
        _BSD["ist"][x["id"]] = (time.time(), v)
    return {**v, "ad": x["ad"], "skor": x["skor"]} if v and (v["sut"] or v["kart"] or v["atak"]) else None


# 28.12 (kullanıcı: "şut ve isabetli şut verilerini çekebileceğin nereler var bak"): üçüncü kaynak, PitchAPI'nin canlı özeti (14.11.2026'da eklenmiş; 77 lig,
# ücretsiz hak günde 15.000, geçmiş toplayan pitch.yml 13.800'ünü kullanabiliyor). Listesi varsayılan olarak yalnız biten maçları verir: status=all gerekir.
PITCH = "https://api.pitchapi.dev/v1"
PITCH_GUNLUK = 1100
_PITCH = {"t": 0.0, "v": [], "ist": {}, "ok": {}, "gun": "", "n": 0, "hata": "", "ucretli": False}
PITCH_AD = {"totalshots": "sut", "shotsontarget": "isabet", "corners": "korner", "cornerkicks": "korner", "ballpossession": "top", "ballpossesion": "top",
            "yellowcards": "sari", "redcards": "kirmizi", "expectedgoals": "xg", "expectedgoalsxg": "xg"}


def pitch_al(yol):
    gun = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if _PITCH["gun"] != gun:
        _PITCH.update(gun=gun, n=0)
    if _PITCH["n"] >= PITCH_GUNLUK:
        raise RuntimeError("günlük PitchAPI hakkı doldu")
    _PITCH["n"] += 1
    istek = urllib.request.Request(PITCH + yol, headers={"X-API-KEY": os.environ["PITCH_ANAHTAR"].strip(), "Accept": "application/json", "User-Agent": "kupon-uygulamasi (kisisel kullanim)"})
    with urllib.request.urlopen(istek, timeout=15) as r:
        return (json.loads(r.read()) or {}).get("data")


def pitch_liste(simdi):
    """PitchAPI'nin bugünkü bitmemiş maçları: [{"id", "ad": (ev, dep), "bas"}]; yarım saatte bir. Anahtar yoksa ya da hata varsa eldeki liste."""
    if not os.environ.get("PITCH_ANAHTAR", "").strip() or time.time() - _PITCH["t"] < 1800:
        return _PITCH["v"]
    _PITCH["t"], v = time.time() - 1500, []  # okunamazsa 5 dakika sonra yeniden
    try:
        su_an = datetime.fromtimestamp(simdi.timestamp(), timezone.utc)
        for g in sorted({f"{su_an - timedelta(hours=3):%Y-%m-%d}", f"{su_an + timedelta(minutes=40):%Y-%m-%d}"}):
            for m in (pitch_al(f"/date/{g}?status=all") or {}).get("matches") or []:
                ev, dep = ((m.get(k) or {}).get("name") or "" for k in ("home_team", "away_team"))
                if ev and dep and m.get("id") and m.get("time_utc") and m.get("status") != "finished" and all(z["id"] != m["id"] for z in v):
                    v.append({"id": m["id"], "ham": [ev, dep], "ad": [u.ad_anahtari(ev), u.ad_anahtari(dep)], "bas": datetime.fromisoformat(str(m["time_utc"]).replace("Z", "+00:00")).timestamp()})
        _PITCH.update(t=time.time(), v=v)
    except Exception as h_:
        if _PITCH["hata"] != type(h_).__name__:
            _PITCH["hata"] = type(h_).__name__
            print(f"PitchAPI listesi okunamadı: {type(h_).__name__}: {str(h_)[:80]}")
    return _PITCH["v"]


def pitch_sayilar(o):
    """Canlı özetin takım sayıları, bsd_istatistik ile aynı biçimde; şut yazmıyorsa None. Kart sayısı yoksa olaylardan; o da yoksa None (sıfır sayılmaz)."""
    if not o or not o.get("live") or o.get("score_home") is None or o.get("score_away") is None:
        return None
    ham = {}
    for z in o.get("stats") or []:
        for ad in (z.get("key"), z.get("title")):
            k = PITCH_AD.get(re.sub(r"[^a-z]", "", str(ad or "").lower()))
            sy = [re.match(r"\d+(?:\.\d+)?", str(z.get(y_) or "").strip()) for y_ in ("home", "away")]
            if k and k not in ham and all(sy):
                ham[k] = [float(q.group()) for q in sy]
    tam = {k: [int(q) for q in v] for k, v in ham.items() if k != "xg"}
    if not tam.get("sut") or not sum(tam["sut"]):
        return None
    kart, ev_id = None, (o.get("home_team") or {}).get("id")
    if "sari" in tam and "kirmizi" in tam:
        kart = tam["sari"] + tam["kirmizi"]
    elif o.get("events") and ev_id:
        say_ = lambda ev, tur: sum(1 for z in o["events"] if z.get("type") in tur and (z.get("team_id") == ev_id) == ev)
        kart = [say_(True, ("yellow_card",)), say_(False, ("yellow_card",)), say_(True, ("red_card", "second_yellow")), say_(False, ("red_card", "second_yellow"))]
    return {"sut": tam["sut"], "isabet": tam.get("isabet"), "korner": tam.get("korner"), "top": tam.get("top"), "kart": kart, "atak": None, "xg": ham.get("xg"),
            "skor": [int(o["score_home"]), int(o["score_away"])], "kaynak": "PitchAPI"}


def pitch_istatistik(e, h, a, dk, simdi):
    """İddaa'nın canlı maçının PitchAPI'deki şut, isabet, korner ve kart sayıları (3 dakikada bir okunur). Ad ve başlama saati tutmalı, özetin skoru da."""
    if _PITCH["ucretli"]:
        return None
    bas = simdi.timestamp() - 60 * (dk + (15 if dk > 45 else 0))
    x = mac_sutu(e, h, a, [{"id": z["id"], "ham": z["ham"], "ad": z["ad"], "skor": [h, a]} for z in pitch_liste(simdi) if abs(z["bas"] - bas) <= 30 * 60])
    if not x:
        return None
    t_, v = _PITCH["ist"].get(x["id"], (0, None))
    if time.time() - t_ >= 170:
        try:
            v = pitch_sayilar(pitch_al(f"/matches/{x['id']}/live"))
            _PITCH["ok"][x["id"]] = time.time()
        except Exception as h_:
            if getattr(h_, "code", 0) in (402, 403):
                # 29.12: "live snapshots are included in the Pro plan"; yalnız ücretsiz kaynak kullanılıyor, bu nöbette bir daha sorulmaz
                _PITCH["ucretli"] = True
                print("PitchAPI canlı özeti ücretli pakette; bu nöbette sorulmayacak (SportScore ve öbür kaynaklar sürüyor)")
                return None
            if time.time() - _PITCH["ok"].get(x["id"], 0) > ESKI_SAYI:
                v = None
            if _PITCH["hata"] != type(h_).__name__:
                _PITCH["hata"] = type(h_).__name__
                print(f"PitchAPI canlı özeti okunamadı: {type(h_).__name__}: {str(h_)[:80]}")
        _PITCH["ist"][x["id"]] = (time.time(), v)
    return v if v and v["skor"] == [h, a] else None


# 28.12 03.05 (kullanıcı: "tek bir lig için üyelik açmayacağım, araştırmaya devam et"): SStats.net. Üyelik ve anahtar istemiyor; şartında "API'nin bütün
# işlevleri ücretsiz" yazıyor, sınırı IP başına dakikada 30 istek. 26-27.12'nin biten maçlarında Tayland 2, Endonezya, Ruanda, Gana, Bahreyn, BAE 1, Ürdün,
# Irak, Umman, Galler, K. İrlanda, İngiltere 5. lig ve altı, Tunus, Cezayir, Arnavutluk ve Etiyopya'da şut vardı (189 maçın 161'i). Doğruluk: şutlar PitchAPI
# ile 65 maçın 58'inde birebir, hepsinde en çok 1 fark; kornerler İddaa ile 108 maçın 106'sında, kırmızı kart 87 maçın 87'sinde en çok 1 fark. Yalnız /Games kullanılır; aynı sunucudaki
# /Ls (Flashscore kopyası) ve /Pari (bahis sitesi) kullanılmaz.
SST = "https://api.sstats.net"
# 28.12 16.51 (kullanıcı: "tek yer bizi yarı yolda bırakır"): SStats'ın kendi API belgesindeki ikinci adres, "Avrupa aynası; ana adrese ulaşılamıyorsa ya da
# istekler zaman aşımına uğruyorsa; ana adres Avrupa ve ABD'nin bazı barındırıcılarından açılmayabilir". O gün 11 nöbetin 2'sinde ana adrese baştan sona ulaşılamamıştı.
# Yalnız bağlantı hatasında geçilir. Ayna anahtarsız herkesi TEK IP sayıyor (dakikada 30 isteği hepsi paylaşıyor): 429'da söylediği kadar beklenip yeniden sorulur.
# Ücretsiz kişisel anahtar (SSTATS_ANAHTAR) bu ortak sınırı kaldırıyor (dakikada 150)
SST_AYNA = "https://eu.api.sstats.net"
SST_DAKIKA, SST_DAKIKA_ANAHTARLI = 26, 100
_SST = {"t": 0.0, "v": [], "ok": 0.0, "ist": {}, "tam": {}, "son": [], "hata": "", "gun": {}, "bek": {}, "ariza": 0, "dur": 0.0, "kok": SST, "kok_t": 0.0, "uyku": []}
SST_AD = {"sut": "totalShots", "isabet": "shotsOnGoal", "korner": "cornerKicks", "top": "ballPossession", "sari": "yellowCards", "kirmizi": "redCards",
          "atak": "dangerousAttacks", "xg": "expectedGoals"}


def sst_al(yol):
    _SST["son"] = [x for x in _SST["son"] if time.time() - x < 60]
    anahtar = os.environ.get("SSTATS_ANAHTAR", "").strip()
    if len(_SST["son"]) >= (SST_DAKIKA_ANAHTARLI if anahtar else SST_DAKIKA):
        raise RuntimeError("SStats dakikalık sınırı")
    if time.time() < _SST["dur"]:
        raise RuntimeError("SStats dinlendiriliyor")
    if _SST["kok"] != SST and time.time() - _SST["kok_t"] > 1800:  # yarım saatte bir ana adres yeniden denenir
        _SST["kok"] = SST

    def oku():
        _SST["son"].append(time.time())
        istek = urllib.request.Request(_SST["kok"] + yol, headers={"Accept": "application/json", "User-Agent": "kupon-uygulamasi (kisisel kullanim)",
                                                                   **({"Authorization": "ApiKey " + anahtar} if anahtar else {})})
        for deneme in range(4):
            try:
                with urllib.request.urlopen(istek, timeout=12) as r:
                    return (json.loads(r.read()) or {}).get("data")
            except urllib.error.HTTPError as h_:  # sınır dolu: "Retry-After" kadar bekle (en çok 6 sn; dakikada toplam 20 sn'yi geçmez, tur gecikmesin)
                bek = float(h_.headers.get("Retry-After") or 99) if h_.code == 429 else 99
                _SST["uyku"] = [x for x in _SST["uyku"] if time.time() - x[0] < 60]
                if deneme == 3 or bek > 6 or sum(x[1] for x in _SST["uyku"]) + bek > 20:
                    raise
                _SST["uyku"].append((time.time(), bek + 0.3))
                time.sleep(bek + 0.3)
    try:
        try:
            v = oku()
        except urllib.error.HTTPError:
            raise
        except OSError as h_:  # bağlantı kurulamadı ya da zaman aşımı
            _SST.update(kok=SST_AYNA if _SST["kok"] == SST else SST, kok_t=time.time())
            print(f"SStats {'ana adresine' if _SST['kok'] == SST_AYNA else 'aynasına'} ulaşılamadı ({type(h_).__name__}: {str(h_)[:60]}); öbür adrese geçildi")
            _SST["ariza"] = 1  # iki adres de çöktüyse tek denemede dinlenmeye geçilir
            v = oku()
    except Exception:
        _SST["ariza"] += 1
        if _SST["ariza"] >= 2:  # kaynak yavaşken her maç için ayrı ayrı beklenmesin, tur dakikasını kaçırmasın
            _SST["dur"], _SST["ariza"] = time.time() + 150, 0
        raise
    _SST["ariza"] = 0
    return v


def sst_hata(h_, ne):
    if "dinlendiriliyor" in str(h_):  # asıl hata zaten yazıldı
        return
    if _SST["hata"] != type(h_).__name__:
        _SST["hata"] = type(h_).__name__
        if "unreachable" in str(h_):  # son denenen IPv6 adresinin hatası; asıl sebep IPv4'ünkü
            try:
                socket.create_connection((socket.gethostbyname(_SST["kok"].split("//")[1]), 443), timeout=8).close()
            except OSError as g_:
                h_ = f"IPv4 bağlantısı: {type(g_).__name__} {g_}"
        print(f"SStats {ne} okunamadı: {type(h_).__name__}: {str(h_)[:80]}")


def sst_liste():
    """SStats'ta o an oynanan maçlar; dakikada bir tek istek. Okunamazsa en çok 5 dakikalık eski liste."""
    if time.time() - _SST["t"] < 55:
        return _SST["v"]
    _SST["t"] = time.time()
    try:
        v = []
        for x in sst_al("/Games/list?Live=true&Limit=400") or []:
            ham = [str((x.get(f"{y_}Team") or {}).get("name") or "") for y_ in ("home", "away")]
            if all(ham) and x.get("id") and None not in (x.get("homeResult"), x.get("awayResult")):
                v.append({"id": x["id"], "ham": ham, "ad": [u.ad_anahtari(z) for z in ham], "skor": [int(x["homeResult"]), int(x["awayResult"])], "bas": x.get("dateUtc")})
        _SST.update(v=v, ok=time.time())
    except Exception as h_:
        sst_hata(h_, "listesi")
        if time.time() - _SST["ok"] > 300:
            _SST["v"] = []
    return _SST["v"]


def sst_sayilar(d):
    """/Games/{id} yanıtının sayıları, bsd_istatistik biçiminde; şut yoksa None. Boş (null) sayı sıfır sayılmaz."""
    i_, o_ = (d or {}).get("statistics") or {}, (d or {}).get("game") or {}
    say = {k: [i_.get(a_ + y_) for y_ in ("Home", "Away")] for k, a_ in SST_AD.items()}
    tam = {k: [int(float(q)) for q in v] for k, v in say.items() if None not in v and k != "xg"}
    if not tam.get("sut") or not sum(tam["sut"]) or None in (o_.get("homeResult"), o_.get("awayResult")):
        return None
    if "sari" in tam and "kirmizi" not in tam:
        # sarısı yazılı maçta kırmızının boş olması "yok" demek: 69 maçın hepsinde olaylarda da kırmızı yoktu, İddaa'nın kart verdiği 41'inde de sıfırdı
        ev_ = (o_.get("homeTeam") or {}).get("id")
        kr_ = [z.get("teamId") == ev_ for z in (d or {}).get("events") or [] if "red card" in str(z.get("name")).lower()]
        tam["kirmizi"] = [sum(kr_), len(kr_) - sum(kr_)]
    return {**{k: tam.get(k) for k in ("sut", "isabet", "korner", "top")}, "kart": tam["sari"] + tam["kirmizi"] if "sari" in tam else None,
            "atak": tam["atak"] if sum(tam.get("atak") or [0]) else None, "xg": [round(float(q), 2) for q in say["xg"]] if None not in say["xg"] else None,
            "skor": [int(o_["homeResult"]), int(o_["awayResult"])], "kaynak": "SStats"}


# 28.12 07.10 (kullanıcı: "bütün verileri canlıdaki verilerle kaydet"): kaynağın verdiği bütün sayılar kısa adla saklanır; listede olmayan kendi adıyla
SST_KOD = {"totalShots": "sut", "shotsOnGoal": "isabet", "shotsOffGoal": "disari", "blockedShots": "blok", "shotsInsideBox": "ici", "shotsOutsideBox": "disi", "fouls": "faul",
           "cornerKicks": "korner", "ballPossession": "top", "yellowCards": "sari", "redCards": "kirmizi", "goalkeeperSaves": "kurtaris", "totalPasses": "pas",
           "passesAccurate": "ipas", "offsides": "ofsayt", "expectedGoals": "xg", "expectedAssists": "xa", "bigChances": "net", "xgOnTarget": "xgot", "hitTheWoodwork": "direk",
           "touchesInOppositionBox": "temas", "passesInFinalThird": "son3", "crosses": "orta", "attacks": "atak", "dangerousAttacks": "tatak"}
TAM_OLCUM = ("xg", "xgot", "net", "ici", "temas", "disari", "blok", "faul", "kurtaris", "atak", "tatak")  # ölçüm anının yanına (oranlarla birlikte); gerisi arşivde


def sst_tam(d):
    """Yanıttaki bütün istatistikler: {"sut": [ev, dep], "xg": [..], ...}. İki takımda da yazılı olmayan alınmaz (boş, sıfır demek değil)."""
    i_ = (d or {}).get("statistics") or {}
    v = {}
    for k, ev in i_.items():
        dep = i_.get(k[:-4] + "Away") if k.endswith("Home") else None
        if dep is not None and ev is not None and not isinstance(ev, (dict, str, bool)) and not isinstance(dep, (dict, str, bool)):
            v[SST_KOD.get(k[:-4], k[:-4])] = [int(q) if float(q).is_integer() else round(float(q), 2) for q in (ev, dep)]
    return v if sum(v.get("sut") or [0]) or len(v) >= 3 and any(sum(x) for x in v.values()) else {}


def sst_istatistik(e, h, a, ara=None):
    """Şut özeti (sst_sayilar). Bütün sayılar yanında _SST["tam"]'a yazılır: maç no -> (sayılar, skor)."""
    ara = ara or (100 if os.environ.get("SSTATS_ANAHTAR", "").strip() else 170)  # kişisel anahtarla sayılar daha taze
    x = mac_sutu(e, h, a, sst_liste())
    if not x:
        return None
    t_, v = _SST["ist"].get(x["id"], (0, None))
    if v is None and x["id"] in _SST["tam"] and not _SST["tam"][x["id"]][0]:
        ara = max(ara, 300)  # kaynak bu maçta sayı yazmıyor (İngiltere 5-6. lig, Nijerya: bitince yazıyor)
    if time.time() - t_ >= ara:
        try:
            y_ = sst_al(f"/Games/{int(x['id'])}")
            v, o_ = sst_sayilar(y_), (y_ or {}).get("game") or {}
            _SST["tam"][x["id"]] = (sst_tam(y_), [o_.get("homeResult"), o_.get("awayResult")], time.time())
        except Exception as h_:
            sst_hata(h_, "istatistiği")
            if time.time() - _SST["tam"].get(x["id"], (0, 0, 0))[2] > 480:
                v = None  # 8 dakikadır okunamıyor: eski sayı şimdikiymiş gibi kullanılmaz
        _SST["ist"][x["id"]] = (time.time(), v)
    e["_sid"] = x["id"]
    return v if v and v["skor"] == [h, a] else None


def sst_kayit(e, h, a, sutlu):
    """Canlı maçın bütün sayıları, o anki skora aitse. Şutu başka kaynaktan gelen maç da kaydedilsin diye ayrıca sorulur; istek hakkı şutu olmayanlarındır:
    5 dakikada bir ve dakikanın yarısı boşsa."""
    if sutlu or "_sid" not in e:
        sst_istatistik(e, h, a, 300 if len([x for x in _SST["son"] if time.time() - x < 60]) < SST_DAKIKA // 2 else math.inf)
    v, sk, t_ = _SST["tam"].get(e.get("_sid"), ({}, None, 0))
    return v if v and sk == [h, a] and time.time() - t_ <= 480 else None


def sst_bitis(durum, simdi, en_cok=5):
    """Biten canlı maçların kesin istatistikleri defterine ("tam"; yoksa {}). Canlıda eşleşmeyen maç günün listesinden adı, saati ve bitiş skoruyla bulunur.
    Turda birkaç maç; canlı maçların isteklerine yer bırakır. Eski maçlar da (21.12'den beri) böyle tamamlanır."""
    an, n_, defter = simdi.timestamp(), 0, durum.get("_defter", {})
    for m in defter.values():  # 28.12 sabahı bir zaman aşımı yüzünden 545 maç "kaynakta yok" yazılmıştı; kesinleşmemiş boşlar yeniden sorulur
        if m.get("tam") == {} and not m.get("tamk"):
            del m["tam"]
    adaylar = [k for k, m in defter.items() if m.get("bitti") and m.get("son") and "tam" not in m and an - (m.get("st") or m.get("t") or an) > 1200 and _SST["bek"].get(k, 0) < time.time()]
    for k in sorted(adaylar, key=lambda k: -defter[k].get("t", 0)):
        if n_ >= en_cok or len([x for x in _SST["son"] if time.time() - x < 60]) >= SST_DAKIKA // 2:
            break
        m, sid = defter[k], defter[k].get("sid")
        try:
            if not sid:
                g_ = m.get("gun") or ""
                if time.time() - _SST["gun"].get(g_, (0,))[0] > 3 * 3600:
                    v = []
                    for x in sst_al(f"/Games/list?Date={g_}&TimeZone=3&Limit=1000") or []:
                        ham = [str((x.get(f"{y_}Team") or {}).get("name") or "") for y_ in ("home", "away")]
                        if all(ham) and x.get("status") == 8 and None not in (x.get("homeResult"), x.get("awayResult")):
                            v.append({"id": x["id"], "ham": ham, "ad": [u.ad_anahtari(z) for z in ham], "skor": [int(x["homeResult"]), int(x["awayResult"])], "t": x.get("dateUtc") or 0})
                    if len(v) < 10:
                        raise RuntimeError(f"{g_} listesi boş geldi")
                    _SST["gun"][g_] = (time.time(), v)
                    n_ += 1
                sk = [int(z.get("g") or 0) for z in m["son"]]  # uzatma dakikalarındaki son gol bizde eksik olabiliyor (189 maçın 16'sı): 2 gole dek fazlası da olur
                x = mac_sutu({"hn": m.get("ev"), "an": m.get("dep")}, *sk, [{**z, "skor": sk} for z in _SST["gun"][g_][1] if -4 * 3600 < z["t"] - m.get("t", 0) < 3600
                                                                            and z["skor"][0] >= sk[0] and z["skor"][1] >= sk[1] and sum(z["skor"]) - sum(sk) <= 2])
                sid = x and x["id"]
            if sid:
                n_ += 1
                y_ = sst_al(f"/Games/{int(sid)}")
                if ((y_ or {}).get("game") or {}).get("status") == 8:
                    m["tam"], m["tamk"] = sst_tam(y_), 1
                    durum.setdefault("_tam_son", {})[k] = m["tam"]
                    continue
        except Exception as h_:
            sst_hata(h_, "bitiş sayıları")
            _SST["bek"][k] = time.time() + 900
            break  # kaynak yanıt vermiyor: kalanlar sonraki tura
        if an - (m.get("st") or m.get("t") or an) > 12 * 3600:
            m["tam"], m["tamk"] = {}, 1  # liste okundu, yarım gündür bulunamadı: kaynakta yok
        else:
            _SST["bek"][k] = time.time() + 1800
    return n_


# 28.12 01.23 (kullanıcı: "verisi olmayan maçları vermem dersen çok maç kaybederiz, her ligde sıra sıra bu verileri veren siteler varsa al"): dördüncü kaynak,
# API-Football (1.200 lig; Tayland 2, Endonezya, Mısır 2, BAE, Fas, Ruanda, Gana, Umman, Bahreyn...). Ücretsiz hesap dün-bugün-yarın maçlarını veriyor ama günde
# 100, dakikada 10 istek: bu yüzden her maça değil, yalnız öneri adayı çıkan ve başka kaynakta verisi olmayan maça sorulur. Anahtar APIF_ANAHTAR; yoksa atlanır.
AF = "https://v3.football.api-sports.io"
AF_GUNLUK, AF_DUSUK = 95, 60  # 60'tan sonrası yalnız yüksek orana
_AF = {"t": 0.0, "v": [], "ist": {}, "gun": "", "n": 0, "hata": "", "iste": {}, "son": [], "tarih": False}
AF_AD = {"total shots": "sut", "shots on goal": "isabet", "corner kicks": "korner", "ball possession": "top", "yellow cards": "sari", "red cards": "kirmizi", "expected_goals": "xg"}


def af_hak():
    gun = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if _AF["gun"] != gun:
        _AF.update(gun=gun, n=0)
    return AF_GUNLUK - _AF["n"] if os.environ.get("APIF_ANAHTAR", "").strip() else 0


def af_al(yol):
    _AF["son"] = [x for x in _AF["son"] if time.time() - x < 60]
    if af_hak() <= 0 or len(_AF["son"]) >= 8:
        raise RuntimeError("API-Football hakkı doldu")
    _AF["n"] += 1
    _AF["son"].append(time.time())
    istek = urllib.request.Request(AF + yol, headers={"x-apisports-key": os.environ["APIF_ANAHTAR"].strip(), "Accept": "application/json"})
    with urllib.request.urlopen(istek, timeout=20) as r:
        d = json.loads(r.read())
    if d.get("errors"):
        if "suspend" in str(d["errors"]).lower():  # 28.12 18.58: hesap sağlayıcı tarafından askıya alındı; o gün bir daha sorulmaz
            _AF["n"] = AF_GUNLUK
        raise RuntimeError(str(d["errors"])[:120])
    return d.get("response") or []


def af_hata(h_, ne):
    if _AF["hata"] != str(h_)[:40]:
        _AF["hata"] = str(h_)[:40]
        print(f"API-Football {ne} okunamadı: {type(h_).__name__}: {str(h_)[:120]}")


def af_liste():
    """API-Football'da o an oynanan maçlar; en çok 7 dakikada bir okunur (tek istek)."""
    if time.time() - _AF["t"] < 420 or af_hak() <= 0:
        return _AF["v"]
    _AF["t"], r = time.time(), []
    try:
        if not _AF["tarih"]:
            try:
                r = af_al("/fixtures?live=all")
            except RuntimeError as h_:
                if "plan" not in str(h_).lower():
                    raise
                _AF["tarih"] = True  # ücretsiz hesap canlı listeyi vermezse günün listesi
        if _AF["tarih"]:
            r = af_al(f"/fixtures?date={datetime.now(timezone.utc):%Y-%m-%d}")
    except Exception as h_:
        af_hata(h_, "listesi")
        return _AF["v"]
    v = []
    for x in r:
        try:
            if x["fixture"]["status"]["short"] in ("1H", "HT", "2H", "ET", "LIVE") and None not in (x["goals"]["home"], x["goals"]["away"]):
                ham = [str(x["teams"][y_]["name"]) for y_ in ("home", "away")]
                v.append({"id": x["fixture"]["id"], "bas": x["fixture"].get("timestamp"), "ham": ham, "ad": [u.ad_anahtari(z) for z in ham], "skor": [int(x["goals"]["home"]), int(x["goals"]["away"])],
                          "ev": x["teams"]["home"]["id"], "lig": str(x["league"]["id"]), "ligad": f"{x['league'].get('country')} {x['league'].get('name')}"})
        except (KeyError, TypeError, ValueError):
            continue
    _AF["v"] = v
    return v


def af_kapsam(durum):
    """Şut istatistiği olan liglerin numaraları (1.246 ligin 133'ü, 28.12). Haftada bir tek istekle yenilenir; okunamazsa None (her lig denenir)."""
    k_ = durum.get("af_kap") or {}
    if time.time() - k_.get("t", 0) > 7 * 86400 and time.time() - _AF.get("kap_t", 0) > 3600 and af_hak() > 0:
        _AF["kap_t"] = time.time()
        try:
            v = []
            for x in af_al("/leagues?current=true"):
                s_ = [q for q in x.get("seasons") or [] if q.get("current")]
                if s_ and ((s_[-1].get("coverage") or {}).get("fixtures") or {}).get("statistics_fixtures"):
                    v.append(str(x["league"]["id"]))
            if len(v) >= 50:
                k_ = durum["af_kap"] = {"t": time.time(), "v": v}
                print(f"API-Football: şut istatistiği olan {len(v)} lig")
        except Exception as h_:
            af_hata(h_, "lig listesi")
    return set(k_.get("v") or ()) or None


def af_sayilar(r, ev_id):
    """/fixtures/statistics yanıtı -> bsd_istatistik biçimi; şut yoksa None. Boş (null) sayı sıfır sayılmaz."""
    y = {}
    for t_ in r or []:
        y[0 if (t_.get("team") or {}).get("id") == ev_id else 1] = {AF_AD.get(str(z.get("type")).lower()): z.get("value") for z in t_.get("statistics") or []}
    if set(y) != {0, 1}:
        return None

    def sayi_(k):
        z = [str(y[i].get(k)).rstrip("%") for i in (0, 1)]
        return [float(q) for q in z] if all(re.fullmatch(r"\d+(\.\d+)?", q) for q in z) else None
    tam = lambda k: (lambda z: z and [int(q) for q in z])(sayi_(k))
    if not tam("sut") or not sum(tam("sut")):
        return None
    return {"sut": tam("sut"), "isabet": tam("isabet"), "korner": tam("korner"), "top": tam("top"), "kart": tam("sari") + tam("kirmizi") if tam("sari") and tam("kirmizi") else None,
            "atak": None, "xg": sayi_("xg"), "kaynak": "API-Football"}


# 28.12 22.05 (kullanıcı: "bulmaya devam et, baktıkça buluyorsun"): SportScore, sportscore.com/developers. Sitenin kendi sunduğu ücretsiz API: anahtar, üyelik ve kart
# istemiyor; IP başına günde yaklaşık 10.000 istek, karşılığında verinin göründüğü yerde "Powered by SportScore" bağlantısı. 26-28.12'nin biten maçlarında 183 ligin
# çoğunda şut, tehlikeli atak, korner ve kart var (İngiltere 6. lig, Suudi 2. lig, Ruanda, Katar kupası, Tanzanya...). MAÇ OYNANIRKEN görülenler: Tanzanya Kupası,
# Mali, Mısır, Portekiz, İsrail B Ligi, dakika dakika değişiyor. Yanıt 30-60 saniye önbellekli. Skoru, golün İddaa'da yazılıp yazılmadığına da bakmaya yarar
SPK = "https://sportscore.com"
SPK_GUNLUK = 8000
_SPK = {"t": 0.0, "ok": 0.0, "v": [], "ist": {}, "gun": "", "n": 0, "hata": "", "dur": 0.0, "gor": set(), "pz": {}, "son": 0.0, "ceza": 0, "D": {}, "skor": {}, "pz_son": {}}
SPK_ARA = 0.5  # iki istek arası en az saniye
_SPK_KILIT = threading.Lock()
SPK_AD = {"shots on target": "isabet", "shots off target": "disari", "blocked shots": "blok", "corners": "korner", "corner kicks": "korner", "ball possession": "top",
          "yellow cards": "sari", "red cards": "kirmizi", "dangerous attacks": "atak"}


def spk_al(yol):
    gun = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if _SPK["gun"] != gun:
        _SPK.update(gun=gun, n=0)
    if _SPK["n"] >= SPK_GUNLUK or time.time() < _SPK["dur"]:
        raise RuntimeError("SportScore hakkı doldu ya da bekletiliyor")
    with _SPK_KILIT:
        # 29.12: üç koldan ardı ardına 60 istekte servis durdurdu; istekler artık en az yarım saniye arayla başlar
        time.sleep(max(0.0, min(SPK_ARA, _SPK["son"] + SPK_ARA - time.time())))
        _SPK["son"] = time.time()
        _SPK["n"] += 1
    if _SPK["son"] < _SPK["dur"]:
        raise RuntimeError("SportScore bekletiliyor")
    try:
        with urllib.request.urlopen(urllib.request.Request(SPK + yol, headers={"User-Agent": "kupon-uygulamasi (kisisel kullanim)", "Accept": "application/json"}), timeout=15) as r:
            y = json.loads(r.read())
        _SPK["ceza"] = 0
        return y
    except urllib.error.HTTPError as h_:
        if h_.code in (401, 403, 429) and time.time() >= _SPK["dur"]:
            # "yavaşla" dedi: söylediği süre, söylemediyse 3 dakika; üst üste gelirse katlanır, en çok yarım saat
            try:
                sure = int(h_.headers.get("Retry-After") or 0)
            except (AttributeError, TypeError, ValueError):
                sure = 0
            _SPK["dur"] = time.time() + min(1800, max(sure, (180 if h_.code == 429 else 900) * 2 ** _SPK["ceza"]))
            _SPK["ceza"] += 1
            print(f"SportScore yavaşlattı (HTTP {h_.code}, Retry-After {sure}); {_SPK['dur'] - time.time():.0f} sn sorulmayacak, bugünkü istek {_SPK['n']}")
        raise


def spk_hata(h_, ne):
    if _SPK["hata"] != type(h_).__name__:
        _SPK["hata"] = type(h_).__name__
        print(f"SportScore {ne} okunamadı: {type(h_).__name__}: {str(h_)[:80]}")


def spk_liste():
    """O an oynanan maçlar, dakikada bir tek istek (gece yarısından sonra bir önceki günün süren maçları da)."""
    if time.time() - _SPK["t"] < 55:
        return _SPK["v"]
    _SPK["t"], an = time.time(), datetime.now(timezone.utc)
    try:
        v = []
        for g_ in [an] + ([an - timedelta(days=1)] if an.hour < 3 else []):
            for x in spk_al(f"/api/v1/fixtures/?sport=football&status=live&limit=200&date={g_:%Y-%m-%d}").get("matches") or []:
                ek = " (K)" if re.search(r"\bwom[ae]n|\bw-league|f[eé]min|ladies|\bw\b", str(x.get("competition")), re.I) and not re.search(r"\bwomen\b|\(w\)|\bw$|ladies", f"{x.get('home')} {x.get('away')}", re.I) else ""
                ham = [str(x.get(y_) or "") + ek for y_ in ("home", "away")]
                try:
                    v.append({"id": str(x["url"]).strip("/").split("/")[-1], "ham": ham, "ad": [u.ad_anahtari(str(x.get(y_) or "")) for y_ in ("home", "away")],
                              "skor": [int(x["home_score"]), int(x["away_score"])], "bas": datetime.fromisoformat(str(x.get("time")).replace("Z", "+00:00")).timestamp(),
                              "lig": f"{x.get('country')} {x.get('competition')}", "slug": [x.get("home_slug"), x.get("away_slug")], "cs": x.get("competition_slug")})
                except (KeyError, TypeError, ValueError):
                    continue
        _SPK.update(v=v, ok=time.time())
    except Exception as h_:
        spk_hata(h_, "listesi")
        if time.time() - _SPK["ok"] > 180:
            _SPK["v"] = []
    return _SPK["v"]


def spk_sayilar(m):
    """Maç ayrıntısı -> bsd_istatistik biçimi. Kart yazmıyorsa sıfır: 21-28.12'nin 402 biten maçının 396'sında kart
    yazıyordu, yazmadığı 4 maçta İddaa da 0-0 diyordu; İddaa'nın kırmızı gördüğü 47 maçın hepsini gördü (29.12). Başka sayısı da olmayan maçta kart bilinmez."""
    y = {SPK_AD.get(str(z.get("label")).strip().lower()): [z.get("home"), z.get("away")] for z in (m or {}).get("stats") or []}
    y = {k: [int(float(q)) for q in v] for k, v in y.items() if k and None not in v}
    if not y:
        return None
    sut = [sum(z) for z in zip(*(y[k] for k in ("isabet", "disari", "blok") if k in y))] if "isabet" in y or "disari" in y else None
    olay = [(str(z.get("type")).lower(), z.get("side")) for z in m.get("incidents") or []]
    kir = [sum(1 for t_, y_ in olay if y_ == yan and ("red" in t_ or "second yellow" in t_)) for yan in ("home", "away")]
    kart = [0, 0, 0, 0] if len(y) >= 3 else None
    if "sari" in y or "kirmizi" in y or any("card" in t_ or "yellow" in t_ for t_, _ in olay):
        kart = y.get("sari", [0, 0]) + y.get("kirmizi", kir)  # kırmızı yalnız varsa yazılıyor; yazmıyorsa olaylara bakılır
    return {"sut": sut if sut and sum(sut) else None, "isabet": y.get("isabet") or ([0, 0] if sut else None), "korner": y.get("korner"), "top": y.get("top"), "kart": kart,
            "atak": y["atak"] if sum(y.get("atak") or [0]) else None, "xg": None, "kaynak": "SportScore"}


def spk_piyasa(m):
    """Maç ayrıntısındaki yabancı şirketlerin oranlarından, payı ayıklanmış ihtimaller: {"ms": [1, 0, 2], "ou": [çizgi, üst] ya da None, "n": şirket sayısı, "sk": skor}.
    Kalabalıktan ayrılan şirket (bayat oran) atılır; en az iki şirket anlaşmalı. Alt/üst oranları "kazanç" biçiminde (0.85 = 1.85)."""
    mk = {z.get("key"): z.get("rows") or [] for z in ((m or {}).get("odds") or {}).get("markets") or []}
    say_ = lambda r, k: float(r[k]) if isinstance(r.get(k), (int, float)) else 0.0
    ms = [adil([say_(r, k) for k in ("home", "draw", "away")]) for r in mk.get("1x2") or [] if min(say_(r, k) for k in ("home", "draw", "away")) > 1.0]
    if len(ms) < 2:
        return None
    orta = lambda v: sorted(v)[len(v) // 2] if len(v) % 2 else sum(sorted(v)[len(v) // 2 - 1:len(v) // 2 + 1]) / 2
    o_ = [orta([p[i] for p in ms]) for i in range(3)]
    ms = [p for p in ms if max(abs(x - y) for x, y in zip(p, o_)) <= 0.06]
    if len(ms) < 2:
        return None
    o_ = [orta([p[i] for p in ms]) for i in range(3)]
    ou = {}
    for r in mk.get("ou") or []:
        try:
            L = [float(z) for z in str(r.get("line")).split("/")]
        except ValueError:
            continue
        if min(say_(r, "over"), say_(r, "under")) > 0:
            ou.setdefault(sum(L) / len(L), []).append(adil([1 + say_(r, "over"), 1 + say_(r, "under")])[0])
    en = max(ou, key=lambda k: (len(ou[k]), -abs(orta(ou[k]) - 0.5))) if ou else None
    try:
        sk = [int(m["home_score"]), int(m["away_score"])]
    except (KeyError, TypeError, ValueError):
        return None
    return {"ms": [round(x / sum(o_), 4) for x in o_], "ou": [en, round(orta(ou[en]), 4)] if en is not None else None, "n": len(ms), "sk": sk}


def ust_ihtimali(D, cizgi, h, a):
    """Üst'ün, para iadesi ayıklanmış ihtimali. Tam sayı çizgide eşitlik iade; çeyrek çizgi iki komşu çizginin yarısı."""
    if abs(cizgi * 2 - round(cizgi * 2)) > 0.01:
        return (ust_ihtimali(D, cizgi - 0.25, h, a) + ust_ihtimali(D, cizgi + 0.25, h, a)) / 2
    J = D["J"]
    f = lambda k: sum(J[i][j] for i in range(EN_GOL) for j in range(EN_GOL) if k(h + a + i + j))
    ust, alt = f(lambda t: t > cizgi + 0.01), f(lambda t: t < cizgi - 0.01)
    return ust / max(1e-9, ust + alt)


def piyasa_guc(pz, dk, h, a):
    """Yabancı piyasanın 1-0-2 ve alt/üst ihtimallerini veren beklenen goller; tutmuyorsa (bayat, tutarsız) None. Her bahsin piyasa ihtimali bundan çıkar."""
    if not pz or pz["sk"] != [h, a] or not pz["ou"]:
        return None
    gol = lambda t, f: (math.exp(t) / (1 + math.exp(-f)), math.exp(t) / (1 + math.exp(f)))

    def hata(t, f):
        D = dagilim(*gol(t, f), dk, h, a, 0, 0)
        return sum((ihtimal(4, None, n, h, a, D) - q) ** 2 for n, q in zip("102", pz["ms"])) + (ust_ihtimali(D, pz["ou"][0], h, a) - pz["ou"][1]) ** 2
    x, ad = [math.log(2.6), 0.0], [0.4, 0.8]
    en = hata(*x)
    while max(ad) > 0.015:
        for i, yon in ((0, 1), (0, -1), (1, 1), (1, -1)):
            y_ = list(x)
            y_[i] += yon * ad[i]
            z = hata(*y_) if -2.0 < y_[0] < 2.6 and abs(y_[1]) < 4 else 9
            if z < en - 1e-9:
                x, en = y_, z
                break
        else:
            ad = [z / 2 for z in ad]
    return gol(*x) if en < 0.006 else None


def piyasa_ihtimali(pz, st, sov, n, dk, h, a):
    """Bu bahse yabancı piyasanın verdiği ihtimal ya da None. 28.12 23.51-00.08'de Porto - Nacional'da dakika dakika izlendi: 8 şirketin oranı canlı, yaklaşık
    80 saniyede bir değişiyor; İddaa'nın payı ayıklanmış ihtimali onlardan 1-2 puan ayrılıyor."""
    if not pz or pz["sk"] != [h, a]:
        return None
    if "guc" not in pz or pz["guc"][0] != (dk, h, a):
        g = piyasa_guc(pz, dk, h, a)
        pz["guc"] = ((dk, h, a), dagilim(*g, dk, h, a, 0, 0) if g else None)
    if not pz["guc"][1]:
        return None  # 29.12 00.08, Porto 1-1: skor yazılmış, şirketlerin oranı hâlâ 1-0'ınki; sonuç oranı da tek başına kullanılmaz
    return dict(zip("102", pz["ms"])).get(str(n)) if st == 4 else ihtimal(st, sov, n, h, a, pz["guc"][1])


def iddaa_pz(e, h, a):
    """İddaa'nın kendi ana pazarları (1-0-2 ve alt/üst) yabancı oranla aynı biçimde; yoksa None."""
    if e.get("_ipz", (None,))[0] != (h, a):
        ms = ou = None
        for m in e.get("m") or []:
            o = {str(y_.get("n")): y_.get("odd") or 0 for y_ in m.get("o") or []}
            if m.get("t") == 4 and m.get("s") == 1 and o and min(o.values()) > 1.0:
                if m.get("st") == 4 and len(o) == 3:
                    ms = adil([o[k] for k in "102"]) if all(k in o for k in "102") else None
                elif m.get("st") == 14 and ou is None and set(o) == {"Alt", "Üst"}:
                    try:
                        ou = [float(m["sov"]), adil([o["Üst"], o["Alt"]])[0]]
                    except (KeyError, TypeError, ValueError):
                        continue
        e["_ipz"] = ((h, a), {"ms": ms, "ou": ou, "sk": [h, a]} if ms and ou else None)
    return e["_ipz"][1]


def piyasa_q(e, pz, st, sov, n, dk, h, a, ipi):
    """Yabancı şirketlerin bu bahse verdiği ihtimal, İddaa'nınkiyle karşılaştırılabilir biçimde; bilinmiyorsa None. 1-0-2 doğrudan okunur. Öbür bahisler ana
    pazarlardan formülle türetiliyor ve formülün kendi payı var (KG'de ortalama 2.8 puan): aynı formül İddaa'nın kendi ana oranına da uygulanır, yalnız ikisinin farkı
    İddaa'nın bu bahisteki ihtimaline eklenir. 29.12: 316 maçta türetilen ihtimalin İddaa'nın o bahse verdiğine kattığı bilgi yok (-0.02 ± 0.39)."""
    q = piyasa_ihtimali(pz, st, sov, n, dk, h, a)
    if q is None or st == 4:
        return q
    q0 = piyasa_ihtimali(iddaa_pz(e, h, a), st, sov, n, dk, h, a)
    if q0 is None:
        return None
    lo = lambda z: math.log(min(0.99, max(0.01, z)) / (1 - min(0.99, max(0.01, z))))
    return 1 / (1 + math.exp(-(lo(ipi) + lo(q) - lo(q0))))


PIYASA_AD = "yabancı şirketlerin canlı oranına göre değerli"
PIYASA_ESIK = 1.0
PIYASA_HATA = 0.005  # sekiz şirketin ortancasının oynaması yaklaşık yarım puan; 1.70 oranda %1, 9 oranda %4.5 fazladan değer ister


def piyasa_acik(durum):
    """Yabancı orandan çıkan öneriler telefona gidebilir mi. 29.12: kural sınanmadan telefona açılmıştı, 43 dakikada 12 yanlış öneri gitti (2-0 ve 3-0 geridekiler).
    Artık önce sessiz ölçülür (durum["pz_sessiz"], maç başına ilk fırsat): 15 sonuçta isabet, başa baş için gerekenden az değilse açılır, düşerse kapanır."""
    v = [o for o in durum.get("pz_sessiz", []) if o.get("sonuc") in (True, False)]
    return len(v) >= 15 and sum(bool(o["sonuc"]) for o in v) >= sum(1 / o["oran"] for o in v)


TARAF_SINAV = 20  # 3.00 altı taraf bahsi telefona ancak bu kadar sessiz sonuçta başa baş tutarsa döner


def taraf_acik(durum):
    """3.00 altında bir takımın üstünlüğüne dayanan bahis (kazanır, maçın kalanını kazanır, sıradaki golü atar, handikap, takım golü) telefona gidebilir mi.
    29.12 22.10: telefona giden 27'sinden 8'i tutmuştu (gereken 13.1, 100 TL'den 57); aynı günlerde gol sayısı ve karşılıklı gol 37'de 21 (gereken 19.5, 115).
    Bağımsız ikinci ölçü de aynı yeri gösterdi: maç sonucunda İddaa'dan ayrıldığımız payın 5-20 dk sonra haklı çıkanı -.04 ±.13, alt/üstte .62 ±.18. Kullanıcı:
    "avantajıma ne varsa onu yap". Kapalıyken de sessiz ölçülür (durum["taraf_sessiz"]); isabet başa başı bulursa kendiliğinden açılır, düşerse kapanır."""
    v = [o for o in durum.get("taraf_sessiz", []) if o.get("sonuc") in (True, False)]
    return len(v) >= TARAF_SINAV and sum(bool(o["sonuc"]) for o in v) >= sum(1 / o["oran"] for o in v)


TABLO_AD = "maçın gidişine göre en sağlam bahis"
TABLO_ESIK, TABLO_EN_AZ, TABLO_SINAV = 0.83, 1.40, 30
TABLO_TELEFON = 0.55  # 30.12 (kullanıcı: "%61-63'e çıkacak"): telefona yalnız ihtimali en az bu olan gider. Kayıtta ≥.55: 180'de 120 (%67, oran 1.46, dönüş 97); eşik seçildikten sonraki, hiç görmediği 63 maçta 38 (%60, dönüş 88 ± 9). .50 altı: 53'te 21 (%40)
# 30.12 16.37 (kullanıcı: "hiç üst gelmiyor"): telefona gelen 180 önerinin 179'u "gol olmasın" bahsiydi, çünkü İddaa üstte hep biraz daha çok kesiyor ve .83 sınırını
# yalnız 1'i geçiyordu. Üst ve KG Var, ihtimali yine en az %55 ise .79'dan da gider (dk 20-70). 425 maçta oynatınca: karışık liste 185'te 126 (%68, dönüş 99), eskisi 180'de 120
# (%67, 97); üst olan 20'nin 15'i tuttu. .78'e inilirse toplam %63'e, dönüş 90'a düşüyor.
# 17.21 (kullanıcı: "77'ye kadar olan golleri veri söylemez mi"): 46. dakikaya kadar sınır .7875. Karışık liste 200'de 136 (%68, dönüş 98); gol isteyen 20 yerine 58, 38'i tuttu
# (%66, 93). Takım karşılaştırması ayrıca denendi: hesabımızın İddaa'dan 3+ puan fazla gol gördüğü 78 maçta %62 dedik, İddaa %57, gerçek %51; seçime katılmadı
GOL_ESIK, GOL_ERKEN, GOL_SON_DK = 0.79, 0.7875, 70
TABLO_TUR = (4, 14, 23, 34, 131)
TABLO_DILIM = (32, 46, 58, 66, 72, 78, 99)
TABLO0 = {  # 29.12 23.24'te dondurulan ilk tablo (377 maç); sonra sistem kendi kaydından yeniler
    "Alt|0": 0.0032, "Alt|1": -0.0075, "Alt|2": 0.0584, "Alt|3": 0.026, "Alt|4": 0.0333, "Alt|5": 0.0208, "Alt|6": 0.079, "KG Var|0": 0.0668,
    "KG Var|1": 0.0536, "KG Var|2": -0.0035, "KG Var|3": -0.0198, "KG Var|4": -0.0685, "KG Var|5": 0.017, "KG Var|6": -0.1196, "KG Yok|0": -0.0668,
    "KG Yok|1": -0.0536, "KG Yok|2": 0.0035, "KG Yok|3": 0.0198, "KG Yok|4": 0.0685, "KG Yok|5": -0.017, "KG Yok|6": 0.1196, "berabere eşit|0": 0.0301,
    "berabere eşit|1": 0.0408, "berabere eşit|2": 0.0625, "berabere eşit|3": 0.0496, "berabere eşit|4": 0.0502, "berabere eşit|5": 0.0055,
    "berabere eşit|6": 0.0995, "berabere fark|0": -0.0331, "berabere fark|1": -0.0397, "berabere fark|2": -0.0388, "berabere fark|3": -0.042,
    "berabere fark|4": -0.062, "berabere fark|5": 0.0064, "berabere fark|6": -0.0616, "gol olmaz|0": -0.1239, "gol olmaz|1": -0.096,
    "gol olmaz|2": -0.0125, "gol olmaz|3": -0.0068, "gol olmaz|4": 0.0287, "gol olmaz|5": 0.0168, "gol olmaz|6": 0.0914, "kalan berabere|0": 0.0252,
    "kalan berabere|1": 0.0324, "kalan berabere|2": 0.0628, "kalan berabere|3": 0.0627, "kalan berabere|4": 0.073, "kalan berabere|5": 0.0273,
    "kalan berabere|6": 0.1158, "kalan eşit|0": -0.0263, "kalan eşit|1": -0.0246, "kalan eşit|2": -0.0334, "kalan eşit|3": -0.02,
    "kalan eşit|4": -0.0323, "kalan eşit|5": -0.0045, "kalan eşit|6": -0.0899, "kalan geride|0": -0.0171, "kalan geride|1": 0.0146,
    "kalan geride|2": -0.0001, "kalan geride|3": -0.0092, "kalan geride|4": -0.0414, "kalan geride|5": 0.039, "kalan geride|6": -0.0512,
    "kalan önde|0": -0.021, "kalan önde|1": -0.0673, "kalan önde|2": -0.0844, "kalan önde|3": -0.0903, "kalan önde|4": -0.089, "kalan önde|5": -0.0838,
    "kalan önde|6": -0.1421, "kazanır eşit|0": -0.0259, "kazanır eşit|1": -0.0247, "kazanır eşit|2": -0.0336, "kazanır eşit|3": -0.0201,
    "kazanır eşit|4": -0.0322, "kazanır eşit|5": -0.0045, "kazanır eşit|6": -0.0955, "kazanır geride|0": -0.0401, "kazanır geride|1": -0.0646,
    "kazanır geride|2": -0.0965, "kazanır geride|3": -0.1039, "kazanır geride|4": -0.1497, "kazanır geride|5": 0.0169, "kazanır geride|6": -0.0533,
    "kazanır önde|0": 0.0366, "kazanır önde|1": 0.0628, "kazanır önde|2": 0.0764, "kazanır önde|3": 0.0909, "kazanır önde|4": 0.1146,
    "kazanır önde|5": -0.0046, "kazanır önde|6": 0.1227, "sıradaki eşit|0": 0.0264, "sıradaki eşit|1": 0.031, "sıradaki eşit|2": 0.0162,
    "sıradaki eşit|3": 0.0402, "sıradaki eşit|4": 0.0049, "sıradaki eşit|5": -0.0024, "sıradaki eşit|6": -0.0538, "sıradaki geride|0": -0,
    "sıradaki geride|1": 0.0287, "sıradaki geride|2": 0.0084, "sıradaki geride|3": 0.0103, "sıradaki geride|4": -0.0219, "sıradaki geride|5": 0.0385,
    "sıradaki geride|6": -0.0421, "sıradaki önde|0": 0.0212, "sıradaki önde|1": -0.0138, "sıradaki önde|2": -0.0483, "sıradaki önde|3": -0.0461,
    "sıradaki önde|4": -0.0584, "sıradaki önde|5": -0.0692, "sıradaki önde|6": -0.1175, "Üst|0": -0.0032, "Üst|1": 0.0075, "Üst|2": -0.0584,
    "Üst|3": -0.026, "Üst|4": -0.0333, "Üst|5": -0.0208, "Üst|6": -0.079}

TABLO_DUZELT = {  # hesabımızın kendi yanlılığı, İddaa'da olmayan maçlardan (büyük liglerin arşivi 12.289, küçük ligler 548 + 567 maç); yarı ağırlıkla tablodan düşülür.
    # En büyüğü: küçük ligde 20-32. dakikada "KG Var"a %53 diyoruz, %44 oluyor; düşülmezse seçici kendi hatamızı üstünlük sanıyordu
    "Alt|0": -0.028, "Alt|1": -0.021, "Alt|2": -0.004, "Alt|3": -0.014, "Alt|6": -0.015, "KG Var|0": 0.07, "KG Var|1": 0.071, "KG Var|2": 0.052,
    "KG Var|3": 0.047, "KG Var|4": 0.041, "KG Var|5": 0.047, "KG Var|6": 0.058, "KG Yok|0": -0.07, "KG Yok|1": -0.071, "KG Yok|2": -0.052,
    "KG Yok|3": -0.047, "KG Yok|4": -0.041, "KG Yok|5": -0.047, "KG Yok|6": -0.058, "berabere eşit|0": 0.022, "berabere eşit|1": 0.012,
    "berabere eşit|2": 0.002, "berabere eşit|3": -0.002, "berabere eşit|4": 0.002, "berabere eşit|5": -0.025, "berabere eşit|6": -0.024,
    "berabere fark|1": 0.02, "berabere fark|2": 0.03, "berabere fark|3": 0.017, "berabere fark|4": 0.01, "berabere fark|5": 0.036,
    "berabere fark|6": 0.028, "gol olmaz|0": -0.032, "gol olmaz|1": -0.023, "gol olmaz|2": 0.003, "gol olmaz|3": -0.007, "gol olmaz|6": -0.014,
    "kalan berabere|0": 0.032, "kalan berabere|1": 0.029, "kalan berabere|2": 0.03, "kalan berabere|3": 0.027, "kalan berabere|4": 0.031,
    "kalan berabere|5": 0.025, "kalan eşit|0": -0.014, "kalan eşit|1": -0.008, "kalan eşit|2": -0.003, "kalan eşit|3": 0.003, "kalan eşit|4": -0.004,
    "kalan eşit|5": 0.021, "kalan eşit|6": 0.021, "kalan geride|0": 0.007, "kalan geride|1": 0.012, "kalan geride|2": 0.024, "kalan geride|3": 0.024,
    "kalan geride|4": 0.006, "kalan geride|5": 0.016, "kalan geride|6": 0.031, "kalan önde|0": -0.038, "kalan önde|1": -0.047, "kalan önde|2": -0.069,
    "kalan önde|3": -0.071, "kalan önde|4": -0.062, "kalan önde|5": -0.081, "kalan önde|6": -0.053, "kazanır eşit|0": -0.014, "kazanır eşit|1": -0.008,
    "kazanır eşit|2": -0.003, "kazanır eşit|3": 0.003, "kazanır eşit|4": -0.004, "kazanır eşit|5": 0.021, "kazanır eşit|6": 0.021,
    "kazanır geride|0": -0.007, "kazanır geride|1": -0.02, "kazanır geride|2": -0.012, "kazanır geride|3": 0.002, "kazanır geride|4": 0.066,
    "kazanır geride|5": -0.01, "kazanır önde|0": -0.008, "kazanır önde|1": -0.01, "kazanır önde|2": -0.021, "kazanır önde|3": -0.017,
    "kazanır önde|5": -0.015, "kazanır önde|6": -0.017, "Üst|0": 0.028, "Üst|1": 0.021, "Üst|2": 0.004, "Üst|3": 0.014, "Üst|6": 0.015}


def bahis_durumu(st, n, h, a):
    """Bahsin o anki skora göre çeşidi: "kalan berabere", "kazanır önde", "KG Var", "Alt"..."""
    n, f = str(n), h - a
    y = {"1": f, "2": -f}.get(n, 0)
    s = "önde" if y > 0 else "geride" if y < 0 else "eşit"
    return {14: n, 131: "KG " + n, 34: "gol olmaz" if n == "Olmaz" else "sıradaki " + s, 23: "kalan berabere" if n == "0" else "kalan " + s,
            4: "berabere " + ("eşit" if f == 0 else "fark") if n == "0" else "kazanır " + s}.get(st)


def gol_ister(st, n):
    """Üst ya da "iki takım da gol atar"."""
    return st == 14 and str(n) == "Üst" or st == 131 and str(n) in ("Var", "Evet")


def tablo_ogren(durum):
    """29.12 gece (kullanıcı: "tutturma ihtimalini artıracak bir şey bulacaksın"): hesabımızın İddaa'dan ayrıldığı fark iki parçadır. TÜRSEL: aynı bahis çeşidinde, aynı
    dakikada hep aynı yöne çıkan fark. MAÇA ÖZEL: geri kalanı. 377 maçta türsel farkın tamamı doğru çıktı (sonraki fiyata göre 1.13 ± 0.36, sonuca göre 1.15 ± 0.60),
    maça özel farkın hiçbiri (0.06 ± 0.14; -0.29 ± 0.32); takım gücü ya da şut türsel kısma eklenince de bozuluyor: maçın içindeki gücü İddaa bizden iyi biliyor. Eski kural
    en büyük farkı, yani çoğunlukla maça özel olanı seçiyordu. Tablo: çeşit|dakika dilimi -> hesap ile İddaa'nın ihtimal farkı (logit), maç ağırlıklı, az maçta sıfıra çekilir."""
    lo = lambda q: math.log(min(0.97, max(0.03, q)) / (1 - min(0.97, max(0.03, q))))
    T, mac = {}, set()
    for kid, m_ in durum.get("_olcum", {}).items():
        onceki = None
        for x in m_.get("s") or []:
            sk, onceki = onceki, (x["h"], x["a"])
            if x["dk"] < ILK_DAKIKA or x.get("iptal") or sk is not None and sk != onceki or not temiz_an(x, (durum.get("_defter") or {}).get(kid)):
                continue  # golün yazıldığı ilk okuma sayılmaz
            for o in x["o"]:
                c_ = bahis_durumu(o[0], o[2], *onceki) if len(o) > 5 and o[0] in TABLO_TUR else None
                if c_ and o[4] and o[5] is not None and 0.1 <= o[4] <= 0.9 and abs(o[5] - o[4]) <= FARK_UST:
                    T.setdefault(f"{c_}|{next(i for i, b in enumerate(TABLO_DILIM) if x['dk'] < b)}", {}).setdefault(kid, []).append(lo(o[5]) - lo(o[4]))
                    mac.add(kid)
    durum["tablo"] = {"mac": len(mac), "T": {k: round(sum(sum(v) / len(v) for v in M.values()) / (len(M) + 12), 4) for k, M in T.items()} if len(mac) >= 200 else {}}
    return durum["tablo"]


def tablo_ihtimali(durum, st, n, h, a, dk, ipi):
    """İddaa'nın ihtimali + türsel fark. Tanımadığım bahiste ya da 20. dakikadan önce None."""
    c_ = bahis_durumu(st, n, h, a) if st in TABLO_TUR and dk >= ILK_DAKIKA else None
    if not c_:
        return None
    q = min(0.97, max(0.03, ipi))
    k = f"{c_}|{next(i for i, b in enumerate(TABLO_DILIM) if dk < b)}"
    z = ((durum.get("tablo") or {}).get("T") or TABLO0).get(k, 0.0) - TABLO_DUZELT.get(k, 0.0)
    return 1 / (1 + math.exp(-(math.log(q / (1 - q)) + z)))


def tablo_sec(durum, v, h, a, dk):
    """Aynı sonuca giden seçenekler (od, pazar, ad, hesap, İddaa ihtimali) içinden türsel seçiciyi geçen: (gerçek ihtimal, İddaa ihtimali) ya da None. Karar ana pazarın
    kendi oranıyla verilir; başka addaki daha yüksek oran üstüne kazançtır. 21-26.12'de 86 maçta 46, hiç görmediği 27-29.12'de dakika dakika oynatınca
    92 maçta 54: birlikte %56, ortalama oran 1.69, 100 TL'den 91. Eski kural aynı günlerde 110 maçta 37 (%34, ortalama oran 2.30, 76). İddaa'nın canlı payı %21-26 olduğundan
    uzun vadede beklenen 100 TL'den 85-95: isabeti artırır, tek başına kâr ettirmez."""
    if not ILK_DAKIKA <= dk <= 86:
        return None
    en = None
    for od, m, n, p, ipi in v:
        if m.get("st") in TABLO_TUR and TABLO_EN_AZ <= od < 3.0 and abs(p - ipi) <= FARK_UST:
            E = tablo_ihtimali(durum, m["st"], n, h, a, dk, ipi)
            sinir = (GOL_ERKEN if dk <= 46 else GOL_ESIK) if gol_ister(m["st"], n) and dk <= GOL_SON_DK and E is not None and E >= TABLO_TELEFON else TABLO_ESIK
            if E is not None and E * od >= sinir and (not en or E * od > en[0]):
                en = (E * od, E, ipi)
    return en and en[1:]


def tablo_karne(durum):
    """Yeni seçicinin sonuçlanan son 60 önerisi (telefona giden ve durdurulmuşken sessiz ölçülen): (kaç, tutan, başa baş için gereken)."""
    v = sorted((o for o in durum.get("oneriler", []) + durum.get("tablo_sessiz", []) if o.get("sonuc") in (True, False) and (
        o.get("kural") == TABLO_AD and o.get("bildirildi") and (o.get("p") or 1) >= TABLO_TELEFON or o.get("tablo"))), key=lambda o: o["t"])[-60:]
    return len(v), sum(bool(o["sonuc"]) for o in v), sum(1 / o["oran"] for o in v)


ORTA_ALT, ORTA_UST, ORTA_DEGER, ORTA_P = 1.60, 2.35, 0.83, 0.40
# 30.12 21.11 (kullanıcı: "hâlâ 1.40 geliyor"): 18.00-20.26 arası giden 3 önerinin üçü de 1.40-1.43 Üst'tü; .84 sınırını hiçbir 1.60-2.35 oran geçmemiş (en iyisi .825). Artık sınır .83 ve
# 1.60 altı bir öneri çıkınca aynı anda aynı maçta 1.60-2.35 oranlı, ihtimali en az %45, değeri ondan en çok .02 düşük (en az .80) bahis varsa O gider; sağlam olanı mesajda yazar.
# Oynatma (425 maç): 221'de 139 (%63, dönüş 99); 1.60+ olan 111'de 59 (%53, 93). Yükseltmeden önceki kural 207'de 135 (%65, 98), 1.60+ 39 maç
YUK_P, YUK_TABAN, YUK_FARK = 0.45, 0.80, 0.02
ORTA_BASLA = 1798642800  # 30.12 18.00 (TR): kendi karnesi buradan başlar


def orta_oran_mi(od, p):
    """31.12'de tek başına telefona gitmesi kapandı (orta_tek_acik). 30.12 17.41 (kullanıcı: "hep 1.40 geliyor, 1.90-2.30 gibi oranlar da gelir"): ihtimali %55'in altında ama payı az kesilen 1.60-2.35 oran da telefona gider.
    425 maçta oynatınca: tek başına 82 maçta 45 (%55, ort. oran 1.83, dönüş 99 ± 10; iki yarıda 12/25 ve 33/57); sağlamlarla karışık 207'de 135 (%65, dönüş 98), sağlamlar tek
    başına 200'de 136 (%68, 98). Değer sınırı .83'e inerse karışık %61'e, 93'e düşüyor"""
    return ORTA_ALT <= od < ORTA_UST and ORTA_P <= p < TABLO_TELEFON and p * od >= ORTA_DEGER


def orta_yedek(durum, v, h, a, dk):
    """v: aynı sonuca giden bahisler [(oran, m, n, hesap, İddaa ihtimali)]. Yükseltmeye aday 1.60-2.35 oran: (değer, oran, m, n, E, ipi) ya da None."""
    en = None
    for od, m, n, p, ipi in v:
        if ORTA_ALT <= od < ORTA_UST and m.get("st") in TABLO_TUR and ILK_DAKIKA <= dk <= 86 and abs(p - ipi) <= FARK_UST:
            E = tablo_ihtimali(durum, m.get("st"), n, h, a, dk, ipi)
            if E is not None and E >= YUK_P and E * od >= YUK_TABAN and (not en or E * od > en[0]):
                en = (E * od, od, m, n, E, ipi)
    return en


def yukselt(durum, yeni, tablolu, yorumlar):
    """1.60 altındaki seçici önerisini, aynı maçta hemen hemen aynı değerdeki 1.60-2.35 oranla değiştirir; sağlam olan yorumlar[("saglam_alt", maç)]'a yazılır."""
    if not orta_oran_acik(durum):
        return yeni
    son = []
    for x in yeni:
        kid, m = str(x[1].get("i")), x[2]
        if tablolu.get((kid, str(m.get("st")), str(m.get("sov")), str(x[3]))) == TABLO_AD and x[4] < ORTA_ALT:
            aday = [y for y in yorumlar.get(("yedek", kid), []) if y[0] >= max(YUK_TABAN, x[5] * x[4] - YUK_FARK) and tuple(y[7][:2]) == tuple(x[7][:2])]
            if aday:
                y = max(aday, key=lambda z: z[0])
                yorumlar[("saglam_alt", kid)] = {"st": m.get("st"), "sov": m.get("sov"), "n": x[3], "oran": x[4], "p": round(x[5], 4)}
                tablolu[(kid, str(y[2].get("st")), str(y[2].get("sov")), str(y[3]))] = TABLO_AD
                x = y
        son.append(x)
    return son


ORTA_SINAV = 40


def orta_tek_acik(durum):
    """İhtimali %55'in altındaki öneri TEK BAŞINA telefona gidebilir mi. 31.12 17.55 (kullanıcı: "son düşük canlılardan çok yatan olmuş, kötü tercihse daha iyisini yap"): 30.12'de
    82 maçla açılmıştı; üç ayrı dönemde (21-26, 27-30 ve hiç görmediği 30-31 Aralık) yeniden oynatınca 48'de 21, 88'de 41, 28'de 13: 164'te 75 (%46, dönüş 81). Aynı günlerde geri
    kalanlar 389'da 236 (%61, 92). 1.90 ve üstü 52'de 18 (%35, 70). Artık yalnız sessiz ölçülür (risk_sessiz); son 40 sonucu başa başı bulursa kendiliğinden açılır."""
    v = sorted((o for o in durum.get("oneriler", []) + durum.get("risk_sessiz", []) if o.get("sonuc") in (True, False) and o["t"] >= ORTA_BASLA and not o.get("alt")
                and orta_oran_mi(o["oran"], o.get("p") or 0) and (o.get("kural") == TABLO_AD or "kural" not in o)), key=lambda o: o["t"])[-ORTA_SINAV:]
    return len(v) >= ORTA_SINAV and sum(bool(o["sonuc"]) for o in v) >= sum(1 / o["oran"] for o in v)


def orta_oran_acik(durum):
    """Yükseltmenin (yukselt) freni: son 40 yükseltilmiş öneride, en az 20 iken, başa baş için gerekenin %70'inden azı tuttuysa durur."""
    v = sorted((o for o in durum.get("oneriler", []) if o.get("sonuc") in (True, False) and o["t"] >= ORTA_BASLA and o.get("alt")), key=lambda o: o["t"])[-40:]
    return len(v) < 20 or sum(bool(o["sonuc"]) for o in v) >= 0.7 * sum(1 / o["oran"] for o in v)


def mac_okuma(st, sov, n, h, a, dk, ev, dep, D, lam, sut=None, atak=None):
    """30.12 17.27/17.40 (kullanıcı: "oyunu okumak, iki takımı karşılaştırmak önemli; canlıda da bekliyorum"): maçı sözle okur: kim güçlü, kim bastırıyor, bahsi kimin golü
    bozar. Döner: (metin, puan). Puan > 0 maçın gidişi bahsi destekliyor, < 0 ters. Puan karara KATILMAZ, kayda yazılır; işe yaradığı görülürse katılır."""
    c = []
    g = lam[0] / max(0.05, lam[1])
    guc = 0 if g >= 1.25 else 1 if g <= 0.8 else None
    c.append(f"{(ev, dep)[guc]} maç öncesi daha güçlüydü" if guc is not None else "iki takım maç öncesi denkti")
    k = atak if atak and sum(atak) >= 20 else sut if sut and sum(sut) >= 6 else None
    baski = None
    if k:
        pay = k[0] / sum(k)
        baski = 0 if pay >= 0.62 else 1 if pay <= 0.38 else None
        ne = f"({'tehlikeli atak' if k is atak else 'şut'} {k[0]}-{k[1]})"
        c.append(f"oyunda {(ev, dep)[baski]} bastırıyor {ne}" if baski is not None else f"oyun dengede {ne}")
    hiz = sum(sut) / dk if sut and dk >= 20 else None
    tempo = 1 if hiz is not None and hiz >= 0.30 else -1 if hiz is not None and hiz <= 0.16 else 0
    if tempo:
        c.append("pozisyonu bol, açık bir maç" if tempo > 0 else "az pozisyonlu, kapalı bir maç")
    J = D["J"]
    pe, pd_, p0 = 1 - sum(J[0]), 1 - sum(r[0] for r in J), J[0][0]
    f = (lambda H, A: H + A == h + a) if st == 34 and str(n) == "Olmaz" else None if st == 34 else kosul(st, sov or None, n, h, a)
    if not f:
        return "", 0
    puan, y = 0, ""
    if f(h, a):
        be, bd = not f(h + 1, a), not f(h, a + 1)
        if be and bd:
            y = f"Kimden gelirse gelsin tek gol bozar; kalan sürede gol gelme ihtimali %{100 * (1 - p0):.0f}."
            puan = -tempo
        elif be or bd:
            i = 0 if be else 1
            y = f"Bahsi yalnız {(ev, dep)[i]} golü bozar; atma ihtimali %{100 * (pe, pd_)[i]:.0f}."
            puan = (-1 if guc == i else 1 if guc == 1 - i else 0) + (-1 if baski == i else 1 if baski == 1 - i else 0)
        else:
            y = f"Tek gol bozmaz, en az iki gol lazım; kalan sürede beklenen gol {f'{D["rh"] + D["ra"]:.1f}'.replace('.', ',')}."
            puan = -tempo
    else:
        be, bd = f(h + 1, a), f(h, a + 1)
        if be != bd:
            i = 0 if be else 1
            y = f"{(ev, dep)[i]} golü lazım; atma ihtimali %{100 * (pe, pd_)[i]:.0f}."
            puan = (1 if guc == i else -1 if guc == 1 - i else 0) + (1 if baski == i else -1 if baski == 1 - i else 0)
        else:
            y = (f"Bir gol yeter; kalan sürede gol gelme ihtimali %{100 * (1 - p0):.0f}." if be else
                 f"Birden çok gol lazım; kalan sürede beklenen gol {f'{D["rh"] + D["ra"]:.1f}'.replace('.', ',')}.")
            puan = tempo
    # Oynatmada okuma tutanı ayırmadı: sağlamlarda destek 20'de 14, ters 38'de 28. Bu yüzden "oynama" demez, tehlikeyi söyler
    son = "Maçın gidişi de bahisten yana." if puan > 0 else "Bahsin tehlikesi bu, oranın düşmemesi de bundan." if puan < 0 else ""
    m = ", ".join(c)
    return f"Maçı okuyunca: {m}. {y} {son}".strip(), puan


def tablo_acik(durum):
    """Seçici kendini durdurur: en az 30 sonuçta, başa baş için gerekenin %75'inden azı tuttuysa telefona gitmez, sessiz ölçülür; düzelince döner."""
    n, tut, gerek = tablo_karne(durum)
    return n < TABLO_SINAV or tut >= 0.75 * gerek


def tablo_nedeni(st, n, h, a, dk, ev, dep, od, E, ipi, karne_):
    """Bildirimdeki sade gerekçe. 30.12 00.55 (kullanıcı: "yatan bahisler şanssızlık mı"): 29.12 gecesi biten 16 önerinin 10'u tuttu, sistem 8.4 bekliyordu; yatanlarda gözden
    kaçan veri yoktu. Ama ihtimali yarının altında olanlara da "Sağlam" deniyordu: eski kayıtta 93'te 61 (%66) ve 53'te 21 (%40), o gece 10'da 7 ve 6'da 3."""
    c_ = bahis_durumu(st, n, h, a)
    y = {"kalan berabere": "kalan sürede kimse atmasa da, iki takım birer tane atsa da tutar. İddaa bu dakikada \"biri daha atar, öne geçer\" tarafını olduğundan olası gösteriyor",
         "berabere eşit": "skor eşit ve bahis şu an tutuyor. İddaa bu dakikada galibiyet taraflarını olduğundan olası gösteriyor",
         "kazanır önde": f"{ev if h > a else dep} önde ve bahis şu an tutuyor. İddaa geri dönüşü olduğundan olası gösteriyor",
         "KG Var": "İddaa bu dakikada iki takımın da gol bulmasına olduğundan az ihtimal veriyor",
         }.get(c_) or ("bahis şu an tutuyor. İddaa bu dakikadan sonra gol olmasını olduğundan olası gösteriyor" if c_ in ("KG Yok", "Alt", "gol olmaz")
                       else "aynı skor ve dakikada İddaa bu bahse hep olduğundan az ihtimal veriyor")
    k, tut, gerek = karne_
    if ORTA_ALT <= od < ORTA_UST and E < TABLO_TELEFON:
        return (f"Neden: {y}.\nİddaa'nın oranı %{100 * ipi:.0f} demek; bu skor ve dakikada gerçeği %{100 * E:.0f}. 100 TL'den beklenen ortalama {100 * E * od:.0f} TL.\n"
                f"Orta oran: sağlam bahis değil, 10'da {10 * E:.0f} tutar. Eski kayıtta bu türden 111 bahsin 59'u tuttu (ortalama oran 1.78). Kâr kanıtlı değil.")
    if gol_ister(st, n) and E * od < TABLO_ESIK:
        return (f"Neden: gol isteyen bahis. Tutma ihtimali öbür sağlam bahisler kadar, %{100 * E:.0f}; İddaa da %{100 * ipi:.0f} diyor. 100 TL'den beklenen ortalama {100 * E * od:.0f} TL.\n"
                "Eski kayıtta bu türden 58 bahsin 38'i tuttu (%66); uzun vadede 10'da 6 bekle. Kâr kanıtlı değil.")
    return (f"Neden: {y}.\nİddaa'nın oranı %{100 * ipi:.0f} demek; bu skor ve dakikada gerçeği %{100 * E:.0f}. 100 TL'den beklenen ortalama {100 * E * od:.0f} TL.\n"
            + "Bugüne dek bu kadar sağlam bulduğumuz 180 bahsin 120'si tuttu (%67)."
            + (f" Bu seçicinin gerçek kaydı: {k} öneride {tut} tuttu (başa baş için {gerek:.0f} gerekiyordu)." if k >= 10 else "") + " Kâr kanıtlı değil.")


def fark_acik(durum):
    """Eski 3.00 altı kuralı (hesap x oran) telefona gidebilir mi: sessiz ölçümde en az 20 sonuçta başa baş için gereken kadar tutarsa."""
    v = [o for o in durum.get("fark_sessiz", []) if o.get("sonuc") in (True, False)]
    return len(v) >= TARAF_SINAV and sum(bool(o["sonuc"]) for o in v) >= sum(1 / o["oran"] for o in v)


def sessiz_kayit(x, simdi, **ek_):
    g, e, m, n, od, p, ipi, (h, a, dk) = *x[:7], x[7][:3]
    return {"t": simdi.timestamp(), "canli": str(e.get("i")), "mpi": str(e.get("mpi") or ""), "mac": f"{e.get('hn')} - {e.get('an')}", "st": m.get("st"), "sov": m.get("sov"), "n": n,
            "oran": od, "p": round(p, 4), "iddaa_p": round(ipi, 4), "dk": dk, "skor": [h, a], "sonuc": None, **ek_}


def secici_ayir(durum, yeni, tablolu, simdi):
    """3.00 altında telefona yalnız yeni seçici gider. Eski kuralın seçtikleri durum["fark_sessiz"]e, seçici kendini durdurduysa onunkiler durum["tablo_sessiz"]e yazılır
    (maç ve fikir başına bir; en az 40 sn arayla iki okumada). İddaa geç kaldı kuralının (PIYASA_AD) kendi sınavı var, ona karışmaz."""
    bek, kalan, an, ta, fa, oa = durum.setdefault("fsbek", {}), [], simdi.timestamp(), tablo_acik(durum), fark_acik(durum), orta_tek_acik(durum)
    for x in yeni:
        g, e, m, n, od, p, ipi, (h, a, dk) = *x[:7], x[7][:3]
        kid, st, sov = str(e.get("i")), m.get("st"), m.get("sov")
        tb = tablolu.get((kid, str(st), str(sov), str(n)))
        if od >= 3.0 or tb == PIYASA_AD:
            kalan.append(x)
            continue
        if tb == TABLO_AD and p < TABLO_TELEFON and not (oa and orta_oran_mi(od, p)):  # ihtimali düşük olan telefona gitmez, yalnız ölçülür
            liste = durum.setdefault("risk_sessiz", [])
            if not any(o["canli"] == kid and fikir(o["st"], o["n"], *o["skor"]) == fikir(st, n, h, a) for o in liste):
                liste.append(sessiz_kayit(x, simdi))
            continue
        if tb == TABLO_AD and ta:
            kalan.append(x)
            continue
        ad_, k = ("tablo_sessiz" if tb == TABLO_AD else "fark_sessiz"), f"{tb == TABLO_AD}|{kid}|{st}|{sov}|{n}|{h}-{a}"
        ilk, liste = bek.setdefault(k, an), durum.setdefault(ad_, [])
        if an - ilk > 600:
            bek[k] = an
        elif an - ilk >= 40 and not any(o["canli"] == kid and o.get("sonuc") is not True and fikir(o["st"], o["n"], *o["skor"]) == fikir(st, n, h, a) for o in liste):
            liste.append(sessiz_kayit(x, simdi, **({"tablo": 1} if tb == TABLO_AD else {})))
        if tb != TABLO_AD and fa:
            kalan.append(x)
    for k in [k for k, t in bek.items() if an - t > 3 * 3600]:
        del bek[k]
    return kalan


def taraf_olc(durum, yeni, simdi, tablolu=None):
    """3.00 altındaki taraf bahislerini sessiz kayda geçirir (en az 40 sn arayla iki okumada, aynı skorda; maç ve fikir başına bir); kural kapalıysa listeden çıkarır."""
    acik, bek, sessiz, kalan = taraf_acik(durum), durum.setdefault("tsbek", {}), durum.setdefault("taraf_sessiz", []), []
    for x in yeni:
        g, e, m, n, od, p, ipi, (h, a, dk) = *x[:7], x[7][:3]
        st, sov, kid = m.get("st"), m.get("sov"), str(e.get("i"))
        if od >= 3.0 or lehine(st, n) is None or (tablolu or {}).get((kid, str(st), str(sov), str(n))) == TABLO_AD:
            kalan.append(x)
            continue
        k, an, fk = f"{kid}|{st}|{sov}|{n}|{h}-{a}", simdi.timestamp(), fikir(st, n, h, a)
        ilk = bek.setdefault(k, an)
        if 40 <= an - ilk <= 600 and not any(o["canli"] == kid and o.get("sonuc") is not True and fikir(o["st"], o["n"], *o["skor"]) == fk for o in sessiz):
            sessiz.append({"t": an, "canli": kid, "mpi": str(e.get("mpi") or ""), "mac": f"{e.get('hn')} - {e.get('an')}", "st": st, "sov": sov, "n": n, "oran": od,
                           "p": round(p, 4), "iddaa_p": round(ipi, 4), "dk": dk, "skor": [h, a], "sonuc": None})
            print(f"{simdi:%H:%M} taraf bahsi (3.00 altı, {'açık' if acik else 'sessiz ölçüm'}): {e.get('hn')} - {e.get('an')} dk {dk} {h}-{a}: "
                  f"{bahis_adi(st, sov, n, e.get('hn'), e.get('an'), h, a)} @ {od:.2f}")
        elif an - ilk > 600:
            bek[k] = an
        if acik:
            kalan.append(x)
    for k in [k for k, t in bek.items() if simdi.timestamp() - t > 3 * 3600]:
        del bek[k]
    return kalan


def piyasa_firsati(durum, e, anahtar, st, sov, n, od, ipi, dk, h, a, an):
    """29.12 00.33 (kullanıcı: "her yerden saldırmak"): öneri yalnız bizim hesaptan çıkmasın. İddaa'nın oranı, yabancı şirketlerin payı ayıklanmış canlı ihtimaline
    göre başa başın üstündeyse o ihtimali döner. İddaa'nın payı %20 olduğundan ancak oranını güncellemekte geciktiğinde olur; ama yabancı oran da bir dakika
    geriden gelebiliyor. O yüzden iki ayrı okumada (en az 60 sn arayla, aynı skorda, yenilenmiş yabancı oranla) sürmeli."""
    if st not in (4, 14, 18):
        return None  # 29.12 16.30 (JSM Tiaret, "maçın kalanını Hussein Dey kazanır" 4.20): kalan, sıradaki gol ve KG formülle türetiliyor, fark gerçek değil

    def bak(pz):
        q = piyasa_q(e, pz, st, sov, n, dk, h, a, ipi)
        return q if q is not None and (q - PIYASA_HATA) * od >= PIYASA_ESIK and 0.02 <= q - ipi <= FARK_UST else None
    bek = durum.setdefault("pzbek", {})
    pz = piyasa(e, h, a)
    if not pz:
        return None  # yabancı oran 3 dakikadan eski ya da skoru farklı: sayaç silinmez, yenisi beklenir
    if bak(pz) is None:
        bek.pop(anahtar, None)
        return None
    no = e["_spk"]
    ilk = bek.get(anahtar)
    if not ilk or ilk[1:] != [h, a, no] or an - ilk[0] > 900:
        bek[anahtar] = [an, h, a, no]
        return None
    if an - ilk[0] < 60:
        return None
    q = bak(piyasa(e, h, a, taze=True))
    return q if q is not None and _SPK["pz"][no][0] > ilk[0] + 45 else None


def spk_topla(canli):
    """Turun başında, sırası gelen maçların ayrıntısını (sayılar ve yabancı oranlar) yarım saniye arayla okur."""
    sira = []
    for e in canli:
        sk = skor_oku(e.get("sc"))
        if not sk or not 5 <= sk[2] <= 88:
            continue
        x = mac_sutu(e, sk[0], sk[1], spk_liste())
        if x:
            e["_spk"] = x["id"]
            t_, v = _SPK["ist"].get(x["id"], (0, None))
            if time.time() - t_ >= ((140 if _SPK["n"] < 5500 else 240) if v or not t_ or _SPK["pz"].get(x["id"]) else 480):
                sira.append((t_, x["id"]))
    if sira:
        h_ = ThreadPoolExecutor(max_workers=3)  # yanıt beklerken sıradaki sorulabilsin; hızı spk_al sınırlar
        wait([h_.submit(spk_ayrinti, i) for _, i in sorted(sira)[:40]], timeout=25)
        h_.shutdown(wait=False, cancel_futures=True)


def dunya_tur(kalan):
    """Öneri maçlarının okuması bitince, artan hakla: İddaa'da olmayan canlı maçlardan da sayı ve yabancı oran, biten maçların sonucu (dunya.py)."""
    if _SPK["n"] >= SPK_GUNLUK * 0.7 or time.time() < _SPK["dur"]:
        return 0
    D, an, n = _SPK["D"], time.time(), 0
    spk_liste()
    if an - _SPK["ok"] > 150:
        return 0  # liste okunamadı: listede olmayan maç bitmiş sayılmasın
    for no, lig in dunya.sira(D, spk_liste(), {k: v[0] for k, v in _SPK["ist"].items()}, an):
        if time.time() - an > kalan:
            break
        biten = no in D and all(z["id"] != no for z in spk_liste())
        if spk_ayrinti(no, lig):
            n += 1
        if biten and not D[no].get("son"):
            D[no]["d"], D[no]["b"] = D[no].get("d", 0) + 1, time.time()
    return n


def spk_ayrinti(no, lig=None):
    """Bir maçın ayrıntısı: _SPK["ist"][no] = (an, sayılar), _SPK["pz"][no] = (an, yabancı oranlar)."""
    try:
        m = (spk_al(f"/api/widget/match/?sport=football&id={no}") or {}).get("match")
        _SPK["ist"][no] = (time.time(), spk_sayilar(m))
        _SPK["skor"][no] = (time.time(), dunya.skor(m or {}))
        pz = spk_piyasa(m)
        try:
            lig = lig or next((z["lig"] for z in _SPK["v"] if z["id"] == no), None)
            dunya.bitir(_SPK["D"], no, m, _SPK["ist"][no][1], pz) or lig and dunya.an_yaz(_SPK["D"], no, lig, m, _SPK["ist"][no][1], pz)
        except Exception as h_:
            spk_hata(h_, "dünya defteri")
        if pz:
            _SPK["pz"][no] = (time.time(), pz)
            _SPK["pz_son"][no] = time.time()
        else:
            _SPK["pz"].pop(no, None)
        return True
    except Exception as h_:
        spk_hata(h_, "maçı")
        return False


def piyasa(e, h, a, taze=False):
    """Maçın yabancı piyasa oranları, en çok 3 dakikalık; taze: karardan hemen önce, 40 saniyeden eskiyse yeniden okunur. Skoru farklıysa None."""
    no = e.get("_spk")
    if not no:
        return None
    if taze and time.time() - _SPK["pz"].get(no, (0,))[0] > 40 and _SPK["pz"].get(no):
        spk_ayrinti(no)
    t_, v = _SPK["pz"].get(no, (0, None))
    return v if v and time.time() - t_ <= 180 and v["sk"] == [h, a] else None


IC_DEGER = 0.96   # İddaa'nın ana oranlarından türetilen ihtimal x oran, sessiz ölçüm bundan itibaren
IC_SURE = 40      # fırsat en az bu kadar saniye sürmeli: 27-29.12'de 1.30'un üstündeki "değer"lerin hepsi golden 22-115 sn önceki eski orandı


def celiski_olc(durum, canli, simdi):
    """29.12 19.30 (kullanıcı: "canlıda sonuna kadar bak"): İddaa'nın kendi pazarları bazen birbirini tutmuyor. Ana oranları (1-0-2 ve alt/üst) bir ihtimal söylüyor,
    aynı maçın başka bahsi geride kalıyor. Bizim hesabın gücü, şutu, kartı karışmaz; hepsi İddaa'nın kendi oranından çıkar. Yalnız SESSİZ ölçülür (durum["ic_sessiz"]):
    22-29.12'de 0.92 ve üstünde 3.00 altı 21 maçta 9 tuttu (gereken 9.5), 40 sn süren dakikalık fırsatlarda 52'de 15 (gereken 14.7); sapma geniş, kanıt değil."""
    an, bek, sessiz = time.time(), durum.setdefault("icbek", {}), durum.setdefault("ic_sessiz", [])
    n_ = 0
    for e in canli:
        sk, kid = skor_oku(e.get("sc")), str(e.get("i"))
        if not sk or not 18 <= sk[2] <= 85:
            continue
        h, a, dk = sk[0], sk[1], sk[2]
        b = bek.get(kid)
        if not b or b["sk"] != [h, a]:
            b = bek[kid] = {"sk": [h, a], "t": an, "s": {}, "g": an}
        b["g"] = an
        if an - b["t"] < 120 or dk < 20 or abs(h - a) >= 4 or any(o_["canli"] == kid for o_ in sessiz):
            continue
        pz = iddaa_pz(e, h, a)
        if not pz or spk_gol(e, h, a):
            b["s"] = {}
            continue
        yeni = {}
        for m in (e.get("m") or []) + ((e.get("_ek") or []) if an - _DETAY.get(kid, (0, None))[0] <= 30 else []):
            st, sov = m.get("st"), m.get("sov")
            if m.get("s") != 1 or m.get("t") != 4 or st == 4 or st == 14 and str(sov) == str(pz["ou"][0]):
                continue
            sec = [(str(y_.get("n")), y_.get("odd") or 0) for y_ in m.get("o") or []]
            if len(sec) < 2 or min(od for _, od in sec) <= 1.01 or st == 129:
                continue
            for (n, od), q in zip(sec, adil([od for _, od in sec])):
                if not 1.4 <= od < 12:
                    continue
                p = piyasa_ihtimali(pz, st, sov, n, dk, h, a)
                if p is None or p * od < IC_DEGER or not 0.02 <= p - q <= FARK_UST:
                    continue
                k = f"{st}|{sov}|{n}"
                yeni[k] = ilk = b["s"].get(k) or an
                if an - ilk >= IC_SURE and not any(o_["canli"] == kid for o_ in sessiz):
                    sessiz.append({"t": simdi.timestamp(), "canli": kid, "mpi": str(e.get("mpi") or ""), "mac": f"{e.get('hn')} - {e.get('an')}", "st": st, "sov": sov, "n": n,
                                   "oran": od, "p": round(p, 4), "iddaa_p": round(q, 4), "dk": dk, "skor": [h, a], "sonuc": None, "sn": round(an - ilk)})
                    n_ += 1
                    print(f"{simdi:%H:%M} çelişki (sessiz ölçüm): {e.get('hn')} - {e.get('an')} dk {dk} {h}-{a}: {bahis_adi(st, sov, n, e.get('hn'), e.get('an'), h, a)} @ {od:.2f}; "
                          f"İddaa'nın ana oranları %{100 * p:.0f}, bu bahsin oranı %{100 * q:.0f}")
        b["s"] = yeni
    for kid in [k for k, v in bek.items() if an - v["g"] > 3 * 3600]:
        del bek[kid]
    return n_


def spk_istatistik(durum, e, h, a, dk):
    """Maçın sayıları, 2 dakikada bir (sayı yazmayan maçta 8 dakikada bir). Listede skoru aynı olan maç. durum["spk_lig"]: lig -> [oynanırken bakılan maç, şutu
    gelen]; biten maçta görünen sayı oynanırken geldiği anlamına gelmiyor (28.12'de bunu karıştırmıştık), bu kayıt ikisini ayırır.
    Biten 278 maçta sınandı: şut farkı SStats ile r 0.92 (189 maç), korner İddaa ile 146'nın 121'inde birebir, kırmızı kart 147'nin 142'sinde."""
    x = mac_sutu(e, h, a, spk_liste())
    if not x:
        return None
    e["_spk"] = x["id"]
    if x.get("cs") and x["id"] not in _SPK.setdefault("sgor", set()):  # takım dosyaları (takim.py) en çok oynadığımız ligden başlasın, yeni ligi kendi öğrensin
        _SPK["sgor"].add(x["id"])
        y_ = durum.setdefault("spk_slug", {}).setdefault(x["cs"], [0, 0])
        y_[0], y_[1] = y_[0] + 1, round(time.time())
    t_, v = _SPK["ist"].get(x["id"], (0, None))
    if time.time() - t_ >= ((140 if _SPK["n"] < 5500 else 240) if v or not t_ else 480) + 20:  # olağan okuma spk_topla'da; burası onun yetişemediği maç
        if not spk_ayrinti(x["id"]):
            return v if time.time() - t_ <= 420 else None
        v = _SPK["ist"][x["id"]][1]
    spk_karne(durum, e, dk)
    return v


_TAKIM = {"t": 0.0, "D": None}


def takim_notu(e, h, a):
    """İki takımın dosyasını birbirine bağlayan kısa yorum (takim.py; geçen sezon ve bu sezon). Kararı etkilemez, bildirimde okunur. Dosya yoksa boş."""
    import takim
    if _TAKIM["D"] is None or time.time() - _TAKIM["t"] > 6 * 3600:
        _TAKIM.update(t=time.time(), D=takim.oku())
    x = mac_sutu(e, h, a, spk_liste()) if _TAKIM["D"] else None
    return takim.bildirim_satiri(_TAKIM["D"], *x["slug"]) if x and all(x.get("slug") or [None]) else ""


def kaynak(ad, f, *a):
    """Bir veri kaynağındaki beklenmedik yanıt o maçı verisiz bırakır, bütün turu düşürmez. Aynı hata bir kez yazılır."""
    try:
        return f(*a)
    except Exception as h_:
        if turlar_yaz(None, f"kaynak|{ad}|{type(h_).__name__}"):
            print(f"{ad} yanıtı işlenemedi: {type(h_).__name__}: {str(h_)[:120]}")
        return None


def spk_karne(durum, e, dk):
    """durum["spk_lig"]: lig -> [20. dakikadan sonra bakılan maç, şutu gelen, yabancı oranı gelen]; maç başına bir kez, her çalışmada."""
    no = e.get("_spk")
    if dk < 20 or not no or no in _SPK["gor"] or no not in _SPK["ist"]:
        return
    lig = next((z["lig"] for z in _SPK["v"] if z["id"] == no), None)
    if lig:
        _SPK["gor"].add(no)
        l_ = durum.setdefault("spk_lig", {}).setdefault(lig, [0, 0, 0])
        l_ += [0] * (3 - len(l_))
        l_[0] += 1
        l_[1] += bool((_SPK["ist"][no][1] or {}).get("sut"))
        l_[2] += no in _SPK["pz"]


def spk_son_bakis(e, h, a):
    """Göndermeden hemen önce SportScore'un maç sayfası yeniden okunur; öneri beklemeli mi (True). 29.12 16.36 (kullanıcı: "gene golden sonra bildirim atmış"): taze
    okumada skor farklıysa yabancı oran "bilinmiyor" sayılıyor, öneri yine gidiyordu; golü bilen tek kaynak susturulmuş oluyordu. Yabancı şirketler oranlarını yeni
    kapattıysa da beklenir: golde, penaltıda ve hakem incelemesinde kapatırlar. Bir dakika daha bekleyip ikinci kez doğrulamak ayrıca sınandı: 60 maç 22 yerine 45
    maç 15, faydası yok (27-28.12 dakika kaydı)."""
    no = e.get("_spk")
    if not no:
        return False  # maç SportScore'da yok: bakılacak ikinci göz yok
    if time.time() - _SPK["skor"].get(no, (0,))[0] > 12 and not spk_ayrinti(no):
        return False
    sk = _SPK["skor"].get(no, (0, None))[1]
    if sk and sk != [h, a]:
        return True
    return no not in _SPK["pz"] and time.time() - _SPK["pz_son"].get(no, 0) < 240


def spk_gol(e, h, a):
    """SportScore bu maçta İddaa'nın yazdığından fazla gol görüyorsa o skor; yoksa None. Gol İddaa'ya işlenmeden öneri çıkmasın diye ikinci bir göz."""
    x = mac_sutu(e, h, a, [{**z, "skor": [h, a], "asil": z["skor"]} for z in spk_liste()])
    return x["asil"] if x and sum(x.get("asil") or [0]) > h + a else None


# 28.12 20.23 (kullanıcı RapidAPI anahtarını ekledi): Highlightly, ücretsiz plan günde 100 istek. Öbür kaynakların şut vermediği yerlerden Katar QSL Kupası ve İsrail
# 3. liginde şutu maç oynanırken veriyor (denendi). Mali, Fildişi'nde yalnız toplam atak veriyor: o şut farkını zayıf söylüyor (231 maç, r 0.54; tehlikeli atak 0.75),
# hesaba girmez. İngiltere 6. ligi listesinde yok. Hak az olduğundan yalnız öneri adayı çıkan verisiz maç sorulur
HL = "https://football-highlights-api.p.rapidapi.com"
HL_GUNLUK, HL_DUSUK, HL_LISTE = 90, 60, 24  # 60'tan sonrası yalnız yüksek orana; listeye günde en çok 24 istek
_HL = {"t": 0.0, "v": [], "ist": {}, "gun": "", "n": 0, "liste": 0, "hata": "", "dur": 0.0}
HL_AD = {"shots on target": "isabet", "shots off target": "disari", "blocked shots": "blok", "corners": "korner", "possession": "top", "yellow cards": "sari", "red cards": "kirmizi", "attacks": "atak"}


def hl_hak():
    gun = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if _HL["gun"] != gun:
        _HL.update(gun=gun, n=0, liste=0)
    return HL_GUNLUK - _HL["n"] if os.environ.get("RAPIDAPI_ANAHTAR", "").strip() and time.time() >= _HL["dur"] else 0


def hl_al(yol):
    """RapidAPI'nin söylediği kalan hak bitince sıfırlanana dek sorulmaz (hakkı aşmak ücretli olabilir)."""
    if hl_hak() <= 0:
        raise RuntimeError("Highlightly hakkı doldu")
    _HL["n"] += 1
    istek = urllib.request.Request(HL + yol, headers={"x-rapidapi-key": os.environ["RAPIDAPI_ANAHTAR"].strip(), "x-rapidapi-host": HL.split("//")[1], "Accept": "application/json"})
    try:
        with urllib.request.urlopen(istek, timeout=25) as r:
            kalan, sure = r.headers.get("x-ratelimit-requests-remaining"), r.headers.get("x-ratelimit-requests-reset")
            if str(kalan).isdigit() and int(kalan) <= 5:
                _HL["dur"] = time.time() + (int(sure) if str(sure).isdigit() else 6 * 3600)
            return json.loads(r.read())
    except urllib.error.HTTPError as h_:
        if h_.code in (401, 403, 429):
            _HL["dur"] = time.time() + 6 * 3600
        raise


def hl_hata(h_, ne):
    if _HL["hata"] != type(h_).__name__:
        _HL["hata"] = type(h_).__name__
        print(f"Highlightly {ne} okunamadı: {type(h_).__name__}: {str(h_)[:80]}")


def hl_liste():
    """Günün maçları, 45 dakikada bir (sayfa başına 100 maç, tek istek)."""
    if time.time() - _HL["t"] < 2700 or hl_hak() <= 0 or _HL["liste"] >= HL_LISTE:
        return _HL["v"]
    _HL["t"], v, of = time.time(), [], 0
    try:
        while of < 500 and _HL["liste"] < HL_LISTE:
            _HL["liste"] += 1
            d = hl_al(f"/matches?date={datetime.now(timezone.utc):%Y-%m-%d}&limit=100&offset={of}")
            for x in d.get("data") or []:
                ham = [str((x.get(f"{y_}Team") or {}).get("name") or "") for y_ in ("home", "away")]
                try:
                    bas = datetime.fromisoformat(str(x.get("date")).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    continue
                if all(ham) and x.get("id"):
                    v.append({"id": x["id"], "ham": ham, "ad": [u.ad_anahtari(z) for z in ham], "bas": bas, "ev": (x.get("homeTeam") or {}).get("id"),
                              "ligad": f"{(x.get('country') or {}).get('name')} {(x.get('league') or {}).get('name')}"})
            of += 100
            if of >= ((d.get("pagination") or {}).get("totalCount") or 0):
                break
        _HL["v"] = v
    except Exception as h_:
        hl_hata(h_, "listesi")
        _HL["v"] = v or _HL["v"]
    return _HL["v"]


def hl_sayilar(r, ev_id):
    """/statistics yanıtı -> bsd_istatistik biçimi; isabetli ve isabetsiz şut yazılı değilse None."""
    y = {}
    for i, t_ in enumerate(r if isinstance(r, list) else (r or {}).get("data") or []):
        no = (t_.get("team") or {}).get("id")
        y[(0 if no == ev_id else 1) if no is not None and ev_id is not None else i] = {HL_AD.get(str(z.get("displayName") or z.get("name")).lower()): z.get("value") for z in t_.get("statistics") or []}
    if set(y) != {0, 1}:
        return None

    def sayi_(k):
        z = [y[i].get(k) for i in (0, 1)]
        return [float(q) for q in z] if all(isinstance(q, (int, float)) and not isinstance(q, bool) for q in z) else None
    tam = lambda k: (lambda z: z and [int(q) for q in z])(sayi_(k))
    if not tam("isabet") or not tam("disari"):
        return None
    sut = [sum(z) for z in zip(tam("isabet"), tam("disari"), tam("blok") or [0, 0])]
    if not sum(sut):
        return None
    top = sayi_("top")
    return {"sut": sut, "isabet": tam("isabet"), "korner": tam("korner"), "top": [round(100 * q) if q <= 1 else round(q) for q in top] if top else None,
            "kart": tam("sari") + tam("kirmizi") if tam("sari") and tam("kirmizi") else None, "atak": None, "xg": None, "kaynak": "Highlightly"}


def hl_istatistik(durum, e, h, a, dk, simdi):
    """Sorulması istenen maçın şutları (5 dakikada bir). Dört maçında hiç şut vermeyen lig bir daha sorulmaz (durum["hl_lig"]: lig, [sorulan, şutu gelen])."""
    bas = simdi.timestamp() - 60 * (dk + (15 if dk > 45 else 0))
    x = mac_sutu(e, h, a, [{**z, "skor": [h, a]} for z in hl_liste() if abs(z["bas"] - bas) <= 30 * 60])
    if not x:
        return None
    lig_ = durum.setdefault("hl_lig", {}).setdefault(x["ligad"], [0, 0])
    if lig_[0] >= 4 and not lig_[1]:
        return None
    ilk = x["id"] not in _HL["ist"]
    t_, v = _HL["ist"].get(x["id"], (0, None))
    if time.time() - t_ >= 300 and hl_hak() > 0:
        try:
            v = hl_sayilar(hl_al(f"/statistics/{int(x['id'])}"), x["ev"])
            if ilk:
                lig_[0] += 1
                lig_[1] += bool(v)
                print(f"Highlightly: {e.get('hn')} - {e.get('an')} ({x['ligad']}, dk {dk}): " + (f"şut {v['sut'][0]}-{v['sut'][1]}" if v else "şut verisi yok"))
        except Exception as h_:
            hl_hata(h_, "istatistiği")
            v = None
        _HL["ist"][x["id"]] = (time.time(), v)
    return v if time.time() - _HL["ist"].get(x["id"], (0,))[0] < 420 else None  # hak bittiyse ilk kez sorulan maçın kaydı yoktur (29.12: KeyError bütün turu düşürürdü)


def af_sor(kid, dusuk=False):
    """Öneri adayı çıkan verisiz maçı Highlightly'ye ve API-Football'a sordurur. True: bu tur ilk kez istendi, yanıt sonraki turda; öneri bir tur beklesin."""
    if af_hak() <= (AF_GUNLUK - AF_DUSUK if dusuk else 0) and hl_hak() <= (HL_GUNLUK - HL_DUSUK if dusuk else 0):
        return False
    t_, simdi_ = _AF["iste"].get(kid), time.time()
    if t_ and simdi_ - t_[0] < 1800:
        t_[1] = simdi_
        return False
    _AF["iste"][kid] = [simdi_, simdi_]
    return True


def af_istatistik(durum, e, h, a):
    """Sorulması istenen maçın şutları (7 dakikada bir). Dört maçında hiç şut vermeyen lig bir daha sorulmaz (durum["af_lig"]: ad, sorulan, şutu gelen)."""
    x = mac_sutu(e, h, a, af_liste())
    if not x:
        return None
    kap_ = af_kapsam(durum)
    if kap_ and x["lig"] not in kap_:
        return None  # bu ligin şutunu kaynak yayınlamıyor; istek harcanmaz
    lig_ = durum.setdefault("af_lig", {}).setdefault(x["lig"], [x["ligad"], 0, 0])
    if lig_[1] >= 4 and not lig_[2]:
        return None
    ilk = x["id"] not in _AF["ist"]
    t_, v = _AF["ist"].get(x["id"], (0, None))
    if time.time() - t_ >= 420:
        try:
            v = af_sayilar(af_al(f"/fixtures/statistics?fixture={x['id']}"), x["ev"])
            if ilk:
                lig_[1] += 1
                lig_[2] += bool(v)
                print(f"API-Football: {e.get('hn')} - {e.get('an')} ({x['ligad']}): " + (f"şut {v['sut'][0]}-{v['sut'][1]}" if v else "şut verisi yok"))
        except Exception as h_:
            af_hata(h_, "istatistiği")
        _AF["ist"][x["id"]] = (time.time(), v)
    return v


def veri_yazisi(ist, bt, atak, korner, tam=None):
    """Bildirimdeki tek satır: maçın eldeki ham sayıları (ev-dep)."""
    p = [f"şut {ist['sut'][0]}-{ist['sut'][1]}"] + ([f"isabetli {ist['isabet'][0]}-{ist['isabet'][1]}"] if sum(ist["isabet"]) else []) if ist else []
    for ad_, k_ in (("gol beklentisi", "xg"), ("net pozisyon", "net"), ("ceza sahasından şut", "ici")):  # yalnız bilgi: 2.687 maçta şutun üstüne bir şey katmadılar
        if tam and sum(tam.get(k_) or [0]):
            p.append(f"{ad_} {tam[k_][0]:g}-{tam[k_][1]:g}")
    p += [f"tehlikeli atak {atak[0]}-{atak[1]}"] if atak else []
    p += [f"korner {korner[0]}-{korner[1]}"] if korner else []
    p += [f"baskı %{100 * bt:.0f}-%{100 - 100 * bt:.0f}"] if bt is not None else []
    return "Maçın sayıları (ev-dep): " + ", ".join(p) + "." if p else ""


def tamamla_sc(sc, ist):
    """İddaa'nın boş (ya da sahte sıfır) bıraktığı korner ve kart sayıları ESPN'den doldurulmuş skor kutusu; maç defterine bu yazılır."""
    if not ist or not sc:
        return sc
    sc = {**sc, "ht": dict(sc.get("ht") or {}), "at": dict(sc.get("at") or {})}
    bos = lambda k: any(sc[y_].get(k) is None for y_ in ("ht", "at")) or not int(sc["ht"][k]) + int(sc["at"][k])
    for k, v in (("co", ist["korner"]), ("yc", ist["kart"] and ist["kart"][:2]), ("rc", ist["kart"] and ist["kart"][2:])):
        if v and bos(k) and (sum(v) or sc["ht"].get(k) is None):
            sc["ht"][k], sc["at"][k] = v
    return sc


# İddaa'nın kısalttığı, kaynaklarda bambaşka yazılan adlar (28.12: 336 canlı maçın kaynaklarla eşleşmesi tarandı)
AD_TAKMA = {"ts tabriz": "tractor s c", "hetten": "hottain ksa", "abo qair semads": "abou qir fertilizers", "western sydney w k": "western sydney wanderers", "ws wanderers women": "western sydney wanderers", "uts union touarga": "union touarga", "hearts": "heart midlothian", "mk dons": "milton keynes dons", "r casablanca": "raja", "c mariners": "mariners"}


def mac_sutu(e, h, a, liste):
    """İddaa'nın canlı maçının ESPN'deki sayıları; adları benzemeyen ya da skoru tutmayan maçta None."""
    adlar_ = [str(e.get(k) or "") for k in ("hn", "an")]
    if e.get("_yas"):  # 29.12: "AL Wasl U19 - AL Jazira (Uae)": yaş grubu bir takımın adında yazıyor, öbüründe yalnız ligin adında
        adlar_ = [x if re.search(r"\bu ?\d\d\b", x, re.I) else f"{x} {e['_yas']}" for x in adlar_]
    ev, dep = (AD_TAKMA.get(x, x).replace(" utd", " united") for x in map(u.ad_anahtari, adlar_))
    ad_benzer(*adlar_)
    isaret = tuple(_AD_KOD[x][1] for x in adlar_)

    sk = skor_oku(e.get("sc")) if e.get("sc") else None
    bas_ = time.time() - 60 * (sk[2] + (15 if sk[2] > 45 or sk[5] in (3, 4) else 0)) if sk else None

    def ayni_tur(x):  # kadın, genç ve ikinci takım maçı A takımınınkiyle karışmasın (28.12: Adelaide kadınlar maçı erkeklerinkiyle eşleşebiliyordu)
        if bas_ and x.get("bas") and abs(x["bas"] - bas_) > 35 * 60:
            return False  # başlama saati tutmuyor
        if "ham" not in x:
            return True
        ad_benzer(*x["ham"])
        return tuple(_AD_KOD[q][1] for q in x["ham"]) == isaret

    def benzer(x, y_):
        a_, b_ = (set(z.split()) - {"al", "el"} for z in (x, y_))  # "AL Ittihad" - "Ittihad Alexandria", "El Ahly (MISIR)" - "Al Ahly"
        if x and y_ and (set(x.split()) <= set(y_.split()) or set(y_.split()) <= set(x.split()) or a_ and b_ and (a_ <= b_ or b_ <= a_)):
            return 1.0
        return difflib.SequenceMatcher(None, x, y_).ratio()
    def puan(x):  # 28.12: "Malut United - Dewa United" ile "Buriram United - Bangkok United" 0.62 benziyor; iki ad da orta karar benziyorsa başka maçtır
        ad_ = [AD_TAKMA.get(z, z) for z in x["ad"]]
        p_ = sorted((benzer(ev, ad_[0]), benzer(dep, ad_[1])))
        # saati ve skoru tutan maçta bir takımın adı birebir aynıysa öbürü kötü yazılmıştır ("Hetten" - "Hutain"); bir takım aynı saatte iki maç oynamaz
        if x.get("bas") and p_[0] >= 0.3 and any(z == y_ and len(z) >= 6 and z[:3] not in ("al ", "el ") for z, y_ in ((ev, ad_[0]), (dep, ad_[1]))):
            return max(p_[0], 0.65)
        return p_[0] if p_[1] >= 0.85 or p_[0] >= 0.75 else 0.0
    v = sorted(((puan(x), i) for i, x in enumerate(liste) if x["skor"] == [h, a] and ayni_tur(x)), reverse=True)
    if not v or v[0][0] < 0.6 or len(v) > 1 and v[1][0] > v[0][0] - 0.1:
        return None
    x = liste[v[0][1]]
    return x if "sut" not in x or sum(x["sut"]) else None  # BSD listesinde sayılar ayrı istekle gelir


SUT_ORT = 5.9  # takım başına ilk yarı ortalama şutu (2.916 maç)


def sut_destek(st, n, skor, sut, lb, dk, ort=SUT_ORT):
    """Maçın içindeki şut üretimi bu bahsi ne kadar destekliyor (artı) ya da yalanlıyor (eksi); ilgisizse None. Takım bahsinde: takımın şut payı,
    gücünün beklettiğinden ne kadar fazla. Gol bahsinde: toplam şut, bu güçteki maçta bu dakikaya dek beklenenden ne kadar fazla.
    Sınama 27.12, devre arasında 2.916 maç, hesabımızın %55-78 dediği bahisler: destek 0.08+ %69.6 (hesap %67.5), arada %66.8 (%67.3), -0.08 ve altı
    %63.4 (%66.0). %10-35 dediği bahisler: destek %24.3 (%21.7), karşı %22.5 (%25.4), fark 5.5 ±3.5 puan; altı ligin altısında aynı yönde, şutlar
    maçlar arasında karıştırılınca kayboluyor (0.7). Dakika dakika (2.687 maç, %10-35): 60'ta fark 4.3 ±3.8, 65'te 6.8, 70'te 8.9 (z 4.7), 75'te 6.6;
    iki sezonda da aynı yönde. Ayrı ESPN verisinde (707 maç, 2026/27) fark daha küçük: düşük oranda 1.5 ve 0.1, yüksek oranda -2.1 ve 1.2 puan; yani
    işaret gerçek ama zayıf, tek başına kazandırmaz. Canlı karnesi ayrıca tutulur (dusuk_ogren "isaret")."""
    if not sut or not lb or dk < ILK_DAKIKA:
        return None
    n, (h_, a_), (lh, la) = str(n), sut[:2], lb
    ust = (h_ + ort) / (h_ + a_ + 2 * ort) - lh ** 0.7 / (lh ** 0.7 + la ** 0.7)
    yan = lehine(st, n)
    if yan is None and n == "0" and st in (4, 23):
        f_ = skor[0] - skor[1] if st == 4 else 0
        if abs(f_) == 1:
            yan = 1 if f_ == 1 else 0  # beraberlik geridekinin golünü ister
    if yan is not None and st not in (203, 207):
        return ust if int(yan) == 0 else -ust
    return None  # 28.12: toplam şut gol sayısını söylemiyor (12.289 maç, z 0.3-1.4); alt/üst, KG ve "gol olmaz"da şut işareti yok


KORNER_ORT = 2.2  # takım başına ilk yarı ortalama korneri
GUCLU_ISARET = ()  # 28.12: şut ve kırmızı kart artık hesabın İÇİNDE; ayrıca engel olarak sayılınca iki kez sayılıyordu. Baskı ve korner de kanıtsızdı. Hepsi
# izlenir; kaydı kendini kanıtlayan (iki yanda 40'ar maç, z 2) kendiliğinden sayılır


def isaretler(st, n, skor, lb, dk, sut=None, korner=None, gd=None, sh=None, bt=None, kirmizi=None, atak=None):
    """Maçın verileri bu bahis için ne diyor: {"şut": +1/-1, "korner": .., "oran yönü": .., "baskı": .., "kırmızı kart": ..}; kararsız olan yazılmaz.
    27.12 (kullanıcı: "tüm maçlardaki verileri incelesin, verileri uyuştuğunda atsın"). Korner ve kart İddaa'dan, küçük liglerde de var."""
    v, yan = {}, lehine(st, n)
    if yan is None and str(n) == "0" and st == 4 and abs(skor[0] - skor[1]) == 1:
        yan = 1 if skor[0] > skor[1] else 0  # beraberlik geridekinin golünü ister
    d = sut_destek(st, n, skor, sut, lb, dk)
    if d is not None and abs(d) >= 0.05:
        v["şut"] = 1 if d > 0 else -1
    if korner and None not in korner and sum(korner) >= 3:
        d = sut_destek(st, n, skor, korner, lb, dk, KORNER_ORT)
        if d is not None and abs(d) >= 0.05:
            v["korner"] = 1 if d > 0 else -1
    if yan is not None and st not in (203, 207):
        yan = int(yan)
        if gd and abs(gd[yan]) >= 0.02:
            v["oran yönü"] = 1 if gd[yan] > 0 else -1
        b_ = [1 if x >= 0.10 else -1 if x <= -0.10 else 0 for x in ([(sh if yan == 0 else 1 - sh) - 0.5] if sh is not None else [])
              + ([(bt if yan == 0 else 1 - bt) - lb[yan] / sum(lb)] if bt is not None and lb else [])]
        if sum(b_):
            v["baskı"] = 1 if sum(b_) > 0 else -1
        if atak and lb and sum(atak) >= 15:  # 28.12: BSD'nin tehlikeli atak sayısı; kaydı kendini kanıtlayana dek yalnız izlenir
            f_ = atak[yan] / sum(atak) - lb[yan] / sum(lb)
            if abs(f_) >= 0.10:
                v["tehlikeli atak"] = 1 if f_ > 0 else -1
        if kirmizi and kirmizi[0] != kirmizi[1]:
            v["kırmızı kart"] = 1 if kirmizi[1 - yan] > kirmizi[yan] else -1
    return v


def uyum(v, sayilan=GUCLU_ISARET):
    """(destek, karşı): yalnız kararda sayılan işaretler. Korner ve oran yönü baştan sayılmaz: 27.12'de telefona giden 32 yüksek oranlı öneriye bakıldı,
    tutan 8'in 4'ünde bu ikisi tersini söylüyordu (10 öneride 4, 100 TL'den 301), bahisten yana oldukları 5 önerinin hiçbiri tutmadı."""
    return sum(x > 0 for k, x in v.items() if k in sayilan), sum(x < 0 for k, x in v.items() if k in sayilan)


def sayilan_isaretler(durum):
    """Kararda sayılan işaretler: güçlüler ve kaydı kendini kanıtlayanlar (dusuk_ogren "isaret": iki yanda 40'ar maç ve aradaki fark z >= 2)."""
    return tuple(dict.fromkeys(GUCLU_ISARET + tuple((durum.get("dusuk") or {}).get("sayilan") or ())))


def neden_yazisi(lb, st, sov, n, od, p, ipi, dk, skor):
    """28.12 18.37 (kullanıcı: "bana mantıklı bir açıklama yapmak zorunda"): önerinin hangi sayılardan çıktığı, tek paragraf."""
    p0 = None
    if lb and st in (4, 14, 131):
        try:
            p0 = ihtimal(st, sov, n, 0, 0, dagilim(lb[0], lb[1], 0, 0, 0, 0, 0))
        except Exception:
            p0 = None
    return "Neden: " + (f"bu bahsin ihtimali maç başında %{100 * p0:.0f}, şimdi (dakika {dk}, skor {skor[0]}-{skor[1]}) %{100 * p:.0f}. " if p0 is not None
                     else f"bu bahsin ihtimali şimdi (dakika {dk}, skor {skor[0]}-{skor[1]}) hesaba göre %{100 * p:.0f}. ") + f"İddaa'nın {od:.2f} oranı %{100 * ipi:.0f} demek; öneri bu {100 * (p - ipi):.0f} puanlık farktan çıktı."


def uyum_yazisi(v, sut=False, gol=False, atak=False):
    """Bildirimde verilerin tek satırlık özeti; önce kararda sayılanlar. sut: bu maçın şut verisi var mı, gol: alt/üst, KG gibi gol sayısı bahsi mi."""
    if atak:
        return "Veriler: şut sayısı yok, yerine tehlikeli atak hesaba katıldı" + (" (atak gol sayısını değil, hangi tarafın baskın olduğunu söyler)." if gol else ".")
    if not v:
        # 28.12 (kullanıcı): "maçın verisi yok diyor". Şut verisi olan maçta da öyle yazıyordu (AL Tai, AL Jandal)
        if not sut:
            return "Veriler: bu maçın şut verisi hiçbir kaynağımızda yok; öneri skora, dakikaya ve takımların gücüne dayanıyor."
        return "Veriler: " + ("şut verisi var ama gol sayısını şut söylemiyor; öneri skora, dakikaya ve takımların gücüne dayanıyor." if gol else
                              "şut verisi hesaba katıldı; bir taraf belirgin baskın değil.")
    sira = sorted(v.items(), key=lambda x: (x[0] not in GUCLU_ISARET, -x[1]))
    return "Veriler: " + ", ".join(f"{k} {'✔' if x > 0 else '✖'}" for k, x in sira) + f" ({len(v)} işaretin {sum(x > 0 for x in v.values())} tanesi bu bahisten yana)."


# 28.12: ESPN'in 2022-2026 maç anlatımlarından 12.289 maç (146 bin şut, oranı bilinen), her maçtan 10 an. Kalan golleri şut sayısından iyi söyleyen bir şey
# çıkmadı: isabetli şut, yerinden gol beklentisi, ceza sahası şutu, korner, faul, ofsayt, son 10 dakika şutun üstüne hiçbir şey katmadı (z -4.6 ile +0.5).
# Toplam şut (tempo) golü söylemiyor (z 0.3-1.4), iki takımın FARKI söylüyor (z 3.2). Etki dakikayla büyüyor: kendi şutu 20'de 0.13, 45'te 0.19, 82'de 0.28;
# rakibin şutu -0.02'den -0.11'e. Eski çarpan (0.15-0.20, rakip yok) maç sonucunda z 3.7 kazandırıyordu, bu ondan da iyi (z 2.5; 82. dakikada 3.8)
SUT_PAY = ((0, 0.0), (12, 0.227), (20, 0.393), (27, 0.541), (35, 0.713), (45, 1.0), (53, 1.184), (60, 1.355), (67, 1.518), (75, 1.7), (82, 1.859), (90, 2.04))
SUT_ILK = 5.8  # takım başına ilk yarı şutu


# 28.12 18.37 (kullanıcı, Carlisle - Hartlepool: "elinde hiçbir veri yok, nasıl önerirsin"): İngiltere 5. liginde şut hiçbir kaynakta maç oynanırken yok ama
# tehlikeli atak var ve 4-17 Carlisle'ın aleyhineydi; hesap bunu görmüyordu. BSD'nin 229 maçında iki sayı da yazılı: atak farkı şut farkını r 0.76 ile söylüyor
# (dışarıda bırakılan maçlarda). Şutu olmayan maçta hesaba atağın söylediği şut girer; golle bağı yine 12.289 maçlık şut ölçüsünden gelir.
ATAK_SUT = (11.556, 0.179, -0.152)  # maç boyu şut = sabit + kendi atağı + rakibin atağı


def atak_sut(atak, dk):
    """Tehlikeli ataktan beklenen şut (ev, dep); atak sayısı azsa None."""
    if not atak or sum(atak) < 10:
        return None
    d_ = min(90, max(1, dk))
    (a, x), (b, y) = next(((p_, q_) for p_, q_ in zip(SUT_PAY, SUT_PAY[1:]) if p_[0] <= d_ <= q_[0]))
    s_ = ATAK_SUT[0] * (x + (y - x) * (d_ - a) / (b - a)) / SUT_PAY[-1][1]
    return [max(0.0, s_ + ATAK_SUT[1] * atak[i] + ATAK_SUT[2] * atak[1 - i]) for i in (0, 1)]


def sut_carpani(sut, lb, dk):
    """Takımların kalan gol hızına çarpan: (ev, dep). Şutu gücünün beklettiğinden fazla olan daha çok gol buluyor, rakibi daha az."""
    if not sut or not lb or dk < ILK_DAKIKA:
        return 1.0, 1.0
    d_ = min(90, max(0, dk))
    (a, x), (b, y) = next(((p_, q_) for p_, q_ in zip(SUT_PAY, SUT_PAY[1:]) if p_[0] <= d_ <= q_[0]))
    pay, t = x + (y - x) * (d_ - a) / (b - a), (d_ - 45) / 45
    z = [math.log((k + SUT_ILK) / (SUT_ILK * pay * (l_ / 1.35) ** 0.6 + SUT_ILK)) for k, l_ in zip(sut[:2], lb)]
    return tuple(math.exp((0.187 + 0.110 * t) * z[i] - (0.057 + 0.066 * t) * z[1 - i]) for i in (0, 1))


# 28.12 19.00: korner denendi, hesaba GİRMEDİ. ESPN'in takım alanı kornerde karışıkmış; takım yazıdan okununca 11.038 maçta korner tek başına şutun üçte biri kadar
# bilgi veriyor (z 1.8) ama İddaa'nın kaydındaki 146 maçta hesabı iyileştirmedi (z -1.4), ihtimali de ortalama yarım puan oynatıyor. Yalnız bildirimde yazar


def onden_oku(canli, on, sinir=40, cg=()):
    """Turda gereken baskı ve kadro sayfalarını aynı anda okur (sonuçlar _BASKI ve _KADRO önbelleğine düşer): 100+ maçta tek tek okumak turu
    dakikalarca uzatırdı. sinir saniyede bitmeyenler bu tur beklenmez, döngü onları kendisi okur."""
    adla = {v["ad"]: v for v in on.values()}
    isler = []
    for e in canli:
        sk = skor_oku(e.get("sc"))
        mp = str(e.get("mpi") or "")
        if sk and 1 <= sk[2] <= 85 and (on.get(mp) or str(e.get("i")) in cg or adla.get(f"{e.get('hn')} - {e.get('an')}")):
            kid = str(e.get("i"))
            isler.append((momentum, (kid,)))
            if sk[2] >= 8:
                isler.append((kadro_oku, (kid, mp)))
    if len(isler) < 6:
        return
    oyuncu_deposu()
    h = ThreadPoolExecutor(max_workers=6)
    _, kalan = wait([h.submit(f, *a) for f, a in isler], timeout=sinir)
    h.shutdown(wait=False, cancel_futures=True)
    if kalan:
        print(f"Ön okuma {sinir} saniyede bitmedi: {len(kalan)}/{len(isler)} sayfa kaldı")


def dongu(durum, simdi, konu):
    """Bir tur: canlı maçlar, öneriler, sonuçlar."""
    canli = canli_liste(durum.get("on", {}))
    durum["_korner_hak"] = 12  # maç sayfaları okunamazsa korner oranı için ayrıca en çok bu kadar istek
    durum["_canli"] = canli  # kayıt defteri (arsiv.py) elemeden hepsini yazar
    on = durum.get("on", {})
    try:
        onden_oku(canli, on, cg=durum.get("cguc") or ())
    except Exception as h_:
        print(f"Ön okuma yapılamadı: {type(h_).__name__}: {str(h_)[:80]}")
    try:
        detay_n = detay_oku(canli, durum)
        durum["_korner_hak"] = 0  # korner oranları da aynı sayfadan
    except Exception as h_:
        detay_n = 0
        print(f"Maç sayfaları okunamadı: {type(h_).__name__}: {str(h_)[:80]}")
    gonderilen = durum.setdefault("gonderilen", {})
    gun = f"{simdi:%Y-%m-%d}"
    bugun_gonderilen = sum(1 for o in durum.get("oneriler", []) if o.get("gun") == gun and o.get("bildirildi"))
    son = durum.setdefault("son_skor", {})
    yeni, aday100, sayac = [], [], Counter()
    sayac["sayfası okunan"] = detay_n
    bakis = durum.setdefault("bakis", {})
    orta_sinir_ = orta_sinir(durum)
    dusuk_acik, orta_acik, piyasa_ok = set(), {}, piyasa_acik(durum)
    durum["pzbek"] = {k_: v_ for k_, v_ in (durum.get("pzbek") or {}).items() if time.time() - v_[0] <= 900}
    aday5 = []  # canlı 5'lik için: hesabın İddaa'dan 3+ puan olası gördüğü, en kötü ihtimalle başa baş görünen seçenekler
    yorumlar = durum["_yorum"] = {}  # (maç, pazar, çizgi, seçenek) -> yorum_kur çıktısı; kupon bacaklarının yazısı da buradan
    durum["gidis"] = {k_: v_ for k_, v_ in (durum.get("gidis") or {}).items() if v_["t"] >= simdi.timestamp() - 5 * 3600}
    agirlik = olcum_agirligi(durum)
    defter = durum.setdefault("_defter", {})
    for k_ in [k_ for k_, m_ in defter.items() if m_.get("son") and sum(int(x.get("g") or 0) for x in m_["son"]) > 20]:
        del defter[k_]  # 23.12 öncesi deftere girmiş basketbol maçları (futbolda 20'den çok gol olmaz)
    huni = durum.get("huni") or {}
    if huni.get("gun") != gun:
        huni = {"gun": gun}
    durum["huni"] = huni

    def say(ad, kid_):  # günün maç hunisi: kaç maç görüldü, kaçı niçin elendi (sayfadaki "neden az öneri var?")
        v_ = huni.setdefault(ad, [])
        if kid_ not in v_:
            v_.append(kid_)
    for ad_, k_ in (("bsd", _BSD), ("pitch", _PITCH), ("af", _AF), ("hl", _HL), ("spk", _SPK)):  # günlük istek sayısı turlar (50 dakikalık çalışmalar) arasında da sürsün
        x_ = (durum.get("hak") or {}).get(ad_) or {}
        if not k_["gun"] and x_:
            k_.update(gun=x_["gun"], n=x_["n"])
    _ESPN_LIG.update(durum.get("espn_lig") or {})
    espn_ = espn_canli(simdi) if canli else []
    durum["espn_lig"] = dict(_ESPN_LIG)
    durum["_sutlar"], durum["_tam"] = {}, {}
    try:
        spk_topla(canli)
    except Exception as h_:
        spk_hata(h_, "toplu okuması")
    for e in canli:
        sk = skor_oku(e.get("sc"))
        if not sk:
            continue
        h, a, dk, kh, ka, durum_kodu = sk
        kid = str(e.get("i"))
        dk = saat_duzelt(dk, son.get(kid), simdi)
        say("futbol", kid)
        ist_ = mac_sutu(e, h, a, espn_)
        ek_ = atak_ = None  # ek_: şutu olmayan ama kartı ya da atağı bilinen maç
        if not ist_ and 5 <= dk <= 88:
            pt_ = kaynak("PitchAPI", pitch_istatistik, e, h, a, dk, simdi)
            if pt_:
                ist_ = {**pt_, **{k_: pt_[k_] or [0, 0] for k_ in ("isabet", "korner", "top")}, "kart": pt_["kart"] or [0, 0, 0, 0]}
                ek_ = None if pt_["kart"] else pt_  # kartı bilinmiyorsa sıfır sayılmasın
                sayac["şutu PitchAPI'den"] += 1
        if not ist_ and 5 <= dk <= 88:
            ss_ = kaynak("SStats", sst_istatistik, e, h, a)
            if ss_:
                ist_ = {**ss_, **{k_: ss_[k_] or [0, 0] for k_ in ("isabet", "korner", "top")}, "kart": ss_["kart"] or [0, 0, 0, 0]}
                ek_, atak_ = None if ss_["kart"] else ss_, ss_["atak"]
                sayac["şutu SStats'tan"] += 1
        if not ist_ and 5 <= dk <= 88:
            x_ = mac_sutu(e, h, a, bsd_canli())
            ek_ = kaynak("BSD", bsd_istatistik, x_) if x_ and "id" in x_ else None
            if ek_:
                atak_ = ek_["atak"]
                if ek_["sut"]:
                    ist_ = {**ek_, **{k_: ek_[k_] or [0, 0] for k_ in ("isabet", "korner", "top")}, "kart": ek_["kart"] or [0, 0, 0, 0]}
                sayac["şutu BSD'den"] += bool(ist_)
                sayac["atağı BSD'den"] += bool(atak_)
        if not ist_ and 5 <= dk <= 88:
            sp_ = kaynak("SportScore", spk_istatistik, durum, e, h, a, dk)
            if sp_ and sp_["sut"]:
                kart_ = (ek_ or {}).get("kart") or sp_["kart"]
                ist_ = {**sp_, **{k_: sp_[k_] or [0, 0] for k_ in ("isabet", "korner", "top")}, "kart": kart_ or [0, 0, 0, 0]}
                ek_, atak_ = None if kart_ else sp_, atak_ or sp_["atak"]
                sayac["şutu SportScore'dan"] += 1
            elif sp_ and (sp_["atak"] or sp_["kart"]):
                ek_, atak_ = ek_ if (ek_ or {}).get("kart") else sp_, atak_ or sp_["atak"]
        if not ist_ and kid in _AF["iste"] and time.time() - _AF["iste"][kid][1] < 900:
            hl_ = kaynak("Highlightly", hl_istatistik, durum, e, h, a, dk, simdi)
            if hl_:
                ist_ = {**hl_, **{k_: hl_[k_] or [0, 0] for k_ in ("isabet", "korner", "top")}, "kart": hl_["kart"] or (ek_ or {}).get("kart") or [0, 0, 0, 0]}
                ek_ = ek_ or (None if hl_["kart"] else hl_)
                sayac["şutu Highlightly'den"] += 1
        if not ist_ and kid in _AF["iste"] and time.time() - _AF["iste"][kid][1] < 900:
            af_ = kaynak("API-Football", af_istatistik, durum, e, h, a)
            if af_:
                ist_ = {**af_, **{k_: af_[k_] or [0, 0] for k_ in ("isabet", "korner", "top")}, "kart": af_["kart"] or (ek_ or {}).get("kart") or [0, 0, 0, 0]}
                ek_ = ek_ or (None if af_["kart"] else af_)
                sayac["şutu API-Football'dan"] += 1
        spk_karne(durum, e, dk)
        if ist_:
            durum["_sutlar"][kid] = ist_["sut"] + ist_["isabet"] + ist_["korner"] + ist_["top"] + ist_["kart"]
        tam_ = None
        if 3 <= dk <= 90:
            try:
                tam_ = sst_kayit(e, h, a, bool(ist_) and ist_.get("kaynak") != "SStats")
            except Exception as h_:
                sst_hata(h_, "kaydı")
        if tam_:
            durum["_tam"][kid] = tam_
            sayac["bütün sayıları kaydedilen"] += 1
        try:
            mp_ = str(e.get("mpi") or "")
            b_ = on.get(mp_) or next((v for v in on.values() if v["ad"] == f"{e.get('hn')} - {e.get('an')}"), None)
            defter_isle(defter, e, tamamla_sc(e.get("sc"), ek_ or ist_), dk, simdi, beklenti(b_) if b_ else None)
            if e.get("_sid"):
                defter[kid]["sid"] = e["_sid"]
            if atak_ and (not defter[kid].get("at") or dk - defter[kid]["at"][-1][0] >= 5):  # 5 dakikada bir: [dk, tehlikeli atak (ev, dep)]
                defter[kid].setdefault("at", []).append([dk, *atak_])
            if ist_ and (not defter[kid].get("su") or dk - defter[kid]["su"][-1][0] >= 5):  # 5 dakikada bir: [dk, şut, isabet, korner, top (ev, dep)]
                defter[kid].setdefault("su", []).append([dk, *durum["_sutlar"][kid]])
        except Exception as h_:
            print(f"Defter yazılamadı: {type(h_).__name__}: {str(h_)[:80]}")
        kart_dis = (ek_ or ist_ or {}).get("kart")  # ek_ kartı bilmiyorsa None: sıfır sayılmaz
        spk_kart = (_SPK["ist"][e["_spk"]][1] or {}).get("kart") if time.time() - _SPK["ist"].get(e.get("_spk"), (0,))[0] < ESKI_SAYI else None
        kart_dis = kart_dis or spk_kart  # 29.12: şutu başka kaynaktan gelen maçta kartı SportScore biliyor olabilir
        kart_espn = kart_dis and any("rc" not in ((e.get("sc") or {}).get(y_) or {}) for y_ in ("ht", "at"))
        if kart_espn:
            kh, ka = kart_dis[2:]
        elif spk_kart:  # iki kaynak da biliyor: oynanırken de aynı mı, kaydı tutulur [karşılaştırma, kırmızısı aynı, SportScore'da eksik]
            kk_ = durum.setdefault("spk_kart", [0, 0, 0])
            for i_, x_ in enumerate((1, spk_kart[2:] == [kh, ka], sum(spk_kart[2:]) < kh + ka)):
                kk_[i_] += int(x_)
        kart_celiski = bool(spk_kart) and (spk_kart[2] > kh or spk_kart[3] > ka)
        onceki = son.get(kid)
        son[kid] = [h, a, dk, simdi.timestamp(), str(e.get("mpi") or ""), kh, ka, durum_kodu if dk == sk[2] else 3]
        if onceki and len(onceki) > 7 and onceki[7] == 2 and durum_kodu in (3, 4) and simdi.timestamp() - onceki[3] < 360 and kid in durum.get("_olcum", {}):
            durum["_olcum"][kid]["dv"] = [h, a]  # ilk yarı bahislerinin sonucu
        if onceki and (h < onceki[0] or a < onceki[1]):  # gol geri alındı (VAR ya da veri hatası): o gol ilk gol sayılmaz
            for o in acik_bahisler(durum):
                if o["canli"] == kid and [h, a] == list(o["skor"]):
                    o["ilk_gol"] = None
            for x in (durum.get("_olcum", {}).get(kid) or {}).get("s", []):
                if (x["h"], x["a"]) == (h, a):
                    x["ilk"] = None
        # açık önerilerin "sıradaki gol" sonucu için ilk gol değişimi
        if onceki and (h, a) != (onceki[0], onceki[1]) and h >= onceki[0] and a >= onceki[1]:
            kim = "1" if h > onceki[0] else "2"
            olcum_gol(durum, kid, "?" if h > onceki[0] and a > onceki[1] else kim)
            for o in acik_bahisler(durum):
                if o["canli"] == kid and o.get("ilk_gol") is None and o["t"] < simdi.timestamp():
                    o["ilk_gol"] = "?" if h > onceki[0] and a > onceki[1] else kim  # iki takım aynı turda attıysa hangisinin ilk olduğu bilinmez
        mp = str(e.get("mpi") or "")
        bilgi = on.get(mp) or next((v for v in on.values() if v["ad"] == f"{e.get('hn')} - {e.get('an')}"), None)
        if not bilgi:
            try:
                bilgi = canli_guc(durum, kid, e, dk, (h, a, kh, ka), onceki, simdi)
            except Exception as h_:
                print(f"Canlı orandan güç kurulamadı: {type(h_).__name__}: {str(h_)[:80]}")
        if not bilgi:
            sayac["maç öncesi oranı yok"] += 1
            say("oransiz", kid)
            if dk <= 88:
                bakis.setdefault(kid, {"ad": f"{e.get('hn')} - {e.get('an')}", "n": 0, "tur": 0}).update(
                    t=simdi.timestamp(), dk=dk, sk=[h, a], neden="gücü henüz kurulamadı (oranlar kapalı ya da maç yeni görüldü)")
            continue
        cg = bool(bilgi.get("cg"))
        sayac["gücü canlı orandan"] += cg or bool(kid in (durum.get("cguc") or {}))
        if not 1 <= dk <= 85:  # 27.12 (kullanıcı): inceleme maç canlıya düştüğü an başlar
            continue
        lb = bilgi.get("lb") or beklenti(bilgi)
        if not lb:
            continue
        ev_, dep_ = e.get("hn"), e.get("an")
        b_ = bakis.setdefault(kid, {"ad": f"{ev_} - {dep_}", "n": 0, "tur": 0})
        b_.pop("neden", None)
        b_.update(t=simdi.timestamp(), dk=dk, sk=[h, a], tur=b_["tur"] + 1)
        b_["n"] = max(b_["n"], sum(len(m.get("o") or []) for m in (e.get("m") or []) + (e.get("_ek") or []) if m.get("st") in TEMEL or m.get("st") in TUR))
        lh, la = e["_lb"] = lb
        kupa = u.kupa_mi(bilgi.get("lig") or "")
        # biri kırmızı kart görüyor, öbürü görmüyor: takımların kaç kişi olduğu belli değil (28.12'ye dek 215 maçın 5'i)
        kart_var = not kart_celiski and (bool(kart_espn) or all("rc" in ((e.get("sc") or {}).get(y_) or {}) for y_ in ("ht", "at")))
        sayac["kartı dış kaynaktan"] += bool(kart_espn)
        sayac["kırmızı kartta kaynaklar çelişiyor"] += kart_celiski
        lig_ = bilgi.get("lig") or ""
        try:
            kd = kadro_oku(kid, mp)
            if kd:
                kadro_gecmisi(durum, kid, kd, (e.get("hn"), e.get("an")))
                if kupa:
                    as_kadro_isle(durum, kd, (e.get("hn"), e.get("an")), lig_)
        except Exception as h_:
            kd = None
            print(f"Kadro okunamadı: {type(h_).__name__}: {str(h_)[:80]}")
        tm = 1.0 if cg else tempo_carpani(lh, la, h, a, dk)  # gücü canlı orandan kurulan maçta tempo zaten oranın içinde
        if "(K)" in f"{ev_} {dep_}" or "kadın" in (bilgi.get("lig") or "").lower():
            tm *= kadin_carpani(dk)
        # 28.12 (kullanıcı: "verilere dayanarak mı, yoksa ben istedim diye mi"): karar, ölçülenden başka bir hesapla veriliyordu. Baskı (±%10) ve takımın dakika
        # profili arşivde işe yaramamıştı ama öneriyi sınırdan geçiriyordu (Sydney FC 8. dk: ölçülen %53, karar %57). Şimdi tek hesap: güç, skor, kart, tempo,
        # 75'ten sonra kadro ve sınanmış şut etkisi; ölçüme de bu yazılır ("sv")
        ko_ = [((e.get("sc") or {}).get(y_) or {}).get("co") for y_ in ("ht", "at")]
        ko_ = None if None in ko_ or not sum(map(int, ko_)) else [int(x) for x in ko_]
        if ko_ is None and ist_ and sum(ist_["korner"]):  # İddaa saymıyorsa ESPN'den
            ko_ = ist_["korner"]
        s0 = sut_carpani(ist_["sut"] if ist_ else atak_sut(atak_, dk), lb, dk)
        atakli = bool(not ist_ and atak_sut(atak_, dk))
        sayac["şut yerine atak"] += atakli
        D = dagilim(lh, la, dk, h, a, kh, ka, tuple(x_ * tm * y_ for x_, y_ in zip(kadro_carpani(kd, dk), s0)))
        sayac["izlenen"] += 1
        sayac["şut verisi olan"] += bool(ist_)
        sayac["kadrosu bilinen"] += bool(kd)
        sayac["değeri bilinen"] += bool(kd and any(k_["pay"] is not None for k_ in kd))
        sayac["kupa"] += kupa
        sh = baski(kid, dk)
        bt = baski_toplam(kid, dk)
        sayac["baskı verisi olan"] += bt is not None
        gidis = None
        oturmus = bool(onceki) and (h, a) == (onceki[0], onceki[1]) and (len(onceki) < 7 or (kh, ka) == (onceki[5], onceki[6]))
        sicradi = oran_sicradi(durum, kid, e, (h, a, kh, ka), simdi)
        if not sicradi and dk >= ILK_DAKIKA and skor_eski(e, dk, h, a, kh, ka, lb):
            sicradi = True
            sayac["oran bir gol sonrasının oranı"] += 1
        if not sicradi and spk_gol(e, h, a):
            sicradi = True
            sayac["golü SportScore gördü, İddaa yazmadı"] += 1
        if sicradi:
            sayac["oran sıçradı, skor bekleniyor"] += 1
        if onceki and (h, a) == (onceki[0], onceki[1]):  # skorun değiştiği turda oran eski skora ait olabilir
            try:
                gidis = oran_gidisi(durum, kid, e, bilgi, dk, (h, a, kh, ka), lb, simdi)
            except Exception as h_:
                print(f"Oran gidişi hesaplanamadı: {type(h_).__name__}: {str(h_)[:80]}")
        try:
            if oturmus and not sicradi:  # 27.12 denetimi: golün yazıldığı turda da ölçülüyordu; bayat oran sahte "ucuz oran" gösteriyordu
                olcum_yaz(durum, kid, e, dk, h, a, kh + ka, D, simdi, {
                    "ta": 1, "tv": 1, "sv": 1, "gv": 1, "pv": 2, **({"cg": 1} if cg else {}), "kupa": int(kupa), "kd": int(bool(kd)), "rc": int(kart_var), "lb": [round(lh, 2), round(la, 2)],
                    "b10": None if sh is None else round(sh, 3), "bt": None if bt is None else round(bt, 3),
                    "gd": [round(gidis["ev"], 4), round(gidis["dep"], 4)] if gidis else None,
                    **({"ko": ko_} if ko_ else {}), **({"su": ist_["sut"] + ist_["isabet"] + ist_["korner"] + ist_["top"]} if ist_ else {}), **({"at": atak_} if atak_ else {}), "kv": 1, **({"av": 1} if atakli else {}), **({"ss": {k_: tam_[k_] for k_ in TAM_OLCUM if k_ in tam_}} if tam_ else {}),
                    **({"xg": ist_["xg"]} if ist_ and ist_.get("xg") else {}), **({"kay": ist_["kaynak"]} if ist_ and ist_.get("kaynak") else {}),
                    **({"pz": [*pz_["ms"], *(pz_["ou"] or [None, None]), pz_["n"]]} if (pz_ := piyasa(e, h, a)) else {})})  # yabancı piyasanın o anki ihtimalleri
                if e.get("_ek"):
                    ek_olc(durum, kid, e, dk, h, a, D, dagilim(lh, la, dk, h, a, kh, ka, tuple(x_ * tm * y_ for x_, y_ in zip(kadro_carpani(kd, dk), s0)), 45) if durum_kodu == 2 and dk < 43 else None)
        except Exception as h_:
            print(f"Canlı ölçüm yazılamadı: {type(h_).__name__}: {str(h_)[:80]}")
        try:
            korner_olc(durum, kid, e, dk, e.get("sc"))
        except Exception as h_:
            print(f"Canlı korner yazılamadı: {type(h_).__name__}: {str(h_)[:80]}")
        if not oturmus or sicradi:
            continue  # skor (ya da kırmızı kart) bu turda değişti: oranlar ve skor aynı ana ait olmayabilir
        if not kart_var:
            sayac["kart bilgisi yok"] += 1
            say("kartsiz", kid)
            b_["neden"] = "kırmızı kartta kaynaklar çelişiyor" if kart_celiski else "İddaa bu maçta kırmızı kart bilgisi vermiyor"
            if dk >= ORTA_DAKIKA:
                for m in e.get("m") or []:
                    sec_ = [(str(y_.get("n")), y_.get("odd") or 0) for y_ in m.get("o") or []]
                    if m.get("s") == 1 and m.get("st") in TEMEL and len(sec_) >= 2 and all(od > 1.01 for _, od in sec_):
                        for (n, od), q in zip(sec_, adil([od for _, od in sec_])):
                            p = ihtimal(m["st"], m.get("sov"), n, h, a, D)
                            if p is not None:
                                bakis_aday(b_, "kırmızı kart bilgisi yok, öneri aranmadı", m["st"], m.get("sov"), n, od, p, q, dk, (h, a), ev_, dep_)
            if cg or not ((durum.get("turler") or {}).get(ORTA_KARTSIZ) or {}).get("acik"):
                continue  # bu sağlayıcı kırmızı kartı yazmıyor; kart hızı x0.5/x1.7 değiştirir, bilmeden öneri verilmez
        # kupa maçı (kullanıcı şartı 22.12): kadro kalitesi bilinmeden öneri yok
        if kupa and not (kd and any(k_["pay"] is not None or k_.get("bilinen") for k_ in kd)):
            sayac["kupa, kadro kalitesi bilinmiyor"] += 1
            if turlar_yaz(durum, f"kupa|{kid}"):
                print(f"Kupa maçı elendi, kadro kalitesi bilinmiyor: {e.get('hn')} - {e.get('an')} ({lig_}); ilk 11 {'var' if kd else 'yok'}"
                      + (f", ESPN'de bulunan {[k_.get('espn') for k_ in kd]}" if kd else ""))
            say("kadrosuz", kid)
            b_["neden"] = "kupa maçı, kadro kalitesi bilinmiyor"
            continue
        rotasyon = [yedek_agirlikli(k_) for k_ in (kd or ({}, {}))]
        if any(rotasyon) and (bilgi.get("d") or 0) - (bilgi.get("t") or 0) > 3000:
            sayac["oran kadrodan önce"] += 1
            b_["neden"] = "yedek ağırlıklı kadro, oran kadrodan önce alınmış"
            continue  # maç öncesi oran ilk 11'ler açıklanmadan alınmış: yedek ağırlıklı takımın gücü bilinmiyor
        say("bakilan", kid)
        if kupa and turlar_yaz(durum, f"kupa+|{kid}"):
            print(f"Kupa maçı değerlendiriliyor: {e.get('hn')} - {e.get('an')} ({lig_}); {kadro_yazisi(kd, e.get('hn'), e.get('an'))[:260]}")
        baglam = {"kd": kd, "sh": sh, "bt": bt, "lb": lb, "gidis": gidis, "kirmizi": (kh, ka), "atak": atak_, "skor": (h, a), "dk": dk, "ist": ist_, "korner": ko_}
        # 28.12 00.24 (kullanıcı: "yüksek oranlarda da verisiz oran verme"): 3.00 ve üstünde maçın içinden en az bir veri şart. Önceki yüksek oranların
        # neredeyse hepsi verisizdi (21 öneride 4 tuttu); verisiz olanlar ölçülmeye devam eder, telefona ve canlı kuponlara girmez
        veri_var = bool(ist_ or sh is not None or bt is not None or atak_ or kh != ka)
        veri_alt = bool(ist_ or sh is not None or bt is not None or atak_)  # 3.00 altı ve taraf bahsi: kırmızı kart tek başına yetmez
        b_["veri"] = veri_yazisi(ist_, bt, atak_, ko_, tam_) + (" Veri: SportScore (https://sportscore.com)" if "SportScore" in ((ist_ or {}).get("kaynak"), (ek_ or {}).get("kaynak")) else "")
        yorumlar[("sut", kid)] = bool(ist_)
        yorumlar[("atak", kid)] = atakli
        sinir_m = orta_sinir_ if ist_ or atakli else {**orta_sinir_, "yakın": 9.9}  # başa başa yakın bahis yalnız şutu ya da tehlikeli atağı bilinen maçta
        yorumlar[("D", kid)] = D
        yorumlar[("okuma", kid)] = (tuple(lb) if lb and min(lb) > 0 else (lh, la), ist_ and ist_.get("sut"), atak_)
        acik_giden = [(o_["st"], o_.get("sov"), str(o_["n"]), o_["skor"]) for o_ in durum.get("oneriler", [])
                      if str(o_.get("canli")) == kid and o_.get("sonuc") is None and o_.get("bildirildi")]
        sayac["maçın içinden verisi olan"] += veri_var
        rh, ra = D["rh"], D["ra"]
        profil_notu = ""  # takımların dakika profili arşivde kalıcı çıkmadı: hesaba da yoruma da girmez
        kadro_notu = kadro_yazisi(kd, ev_, dep_) or "Kadro: bu maçta İddaa ilk 11 vermiyor."
        # 22.12: İddaa canlıda aynı bahsi farklı adla farklı oranla veriyor (3-0'da "KG Yok" 1.63, "1 ve Yok" 1.72; çifte şans 1.41,
        # aynı sonuca handikap 1.47). Seçenekler tuttukları skorlara göre gruplanır, her gruptan en yüksek oranlısı alınır
        grup = {}
        for m in (e.get("m") or []) + (e.get("_ek") or []):
            if m.get("s") != 1 or m.get("t") != 4:
                continue
            st, sov = m.get("st"), m.get("sov")
            secenek = [(str(y.get("n")), y.get("odd") or 0) for y in m.get("o") or []]
            if len(secenek) < 2:
                continue
            ps = [ihtimal(st, sov, n, h, a, D) for n, _ in secenek]
            if all(x is None for x in ps):
                continue
            for (n, od), p, ipi in zip(secenek, ps, canli_ihtimaller(secenek, ps, 2.0 if st == 129 else 1.0)):
                if p is not None and ipi and od > 1.0:
                    grup.setdefault(sonuc_kumesi(st, sov, n, h, a), []).append((od, m, n, p, ipi))
        sayac["es degerli"] += sum(1 for v in grup.values() if len(v) > 1 and max(x[0] for x in v) >= 1.02 * min(x[0] for x in v))
        for v in grup.values():
            # 29.12 denetimi: aynı sonuca giden bahislerin oranı birbirine yakındır (1.63-1.72). Biri öbüründen %20'den çok yüksekse sayfası bayattır: seçilmez
            v = [x for x in v if x[0] <= 1.2 * min(y_[0] for y_ in v)]
            od, m, n, p, _ = max(v, key=lambda x: x[0])
            ipi = sum(x[4] for x in v) / len(v)
            st, sov = m.get("st"), m.get("sov")
            if p < 0.08 or od < 1.15:
                continue
            yuksek, p_ham, zayif_ = od >= 3.0, p, False
            red = lambda neden, a_=(b_, st, sov, n, od, p, ipi, dk, (h, a), ev_, dep_): dk < ORTA_DAKIKA or bakis_aday(a_[0], neden, *a_[1:])
            tb_ = tablo_sec(durum, v, h, a, dk) if od < 3.0 and kart_var and not cg and (veri_alt or not VERI_SART) else None
            yd_ = orta_yedek(durum, v, h, a, dk) if od < 3.0 and kart_var and not cg and (veri_alt or not VERI_SART) else None
            if yd_ and not (lehine(yd_[2].get("st"), yd_[3]) is not None and rotasyon[lehine(yd_[2].get("st"), yd_[3])]) and not any(celisir(
                    D, x_, (yd_[2].get("st"), yd_[2].get("sov"), yd_[3], [h, a]), h, a) for x_ in acik_giden):
                k_ = f"{kid}|{yd_[2].get('st')}|{yd_[2].get('sov')}|{yd_[3]}"
                if k_ not in gonderilen or simdi.timestamp() - gonderilen[k_] >= 20 * 60:
                    yorumlar[(kid, yd_[2].get("st"), yd_[2].get("sov"), str(yd_[3]))] = yorum_kur(yd_[2].get("st"), yd_[2].get("sov"), yd_[3], ev_, dep_, baglam)
                    yorumlar.setdefault(("yedek", kid), []).append((yd_[0], e, yd_[2], yd_[3], yd_[1], yd_[4], yd_[5], (h, a, dk, kh, ka), (lh, la, rh, ra, sh, profil_notu, kadro_notu, ""), k_))
            if tb_:  # 29.12 gece: 3.00 altında telefona giden seçici
                yan_, k = lehine(st, n), f"{kid}|{st}|{sov}|{n}"
                onc_ = [o_ for o_ in durum.get("oneriler", []) + durum.get("tablo_sessiz", []) if str(o_.get("canli")) == kid and (o_.get("kural") == TABLO_AD or o_.get("tablo"))]
                if yan_ is not None and rotasyon[yan_]:
                    red("takım yedek ağırlıklı")
                elif any(celisir(D, x_, (st, sov, n, [h, a]), h, a) for x_ in acik_giden):
                    red("bu maçta gönderdiğimiz öneriyle çelişiyor")
                elif len(onc_) >= 2 or any(list(o_["skor"]) == [h, a] for o_ in onc_):
                    red("bu skorda bu maçtan öneri zaten verildi")
                elif k not in gonderilen or simdi.timestamp() - gonderilen[k] >= 20 * 60:
                    sayac["maçın gidişine göre seçilen"] += 1
                    orta_acik[(kid, str(st), str(sov), str(n))] = TABLO_AD
                    yorumlar[(kid, st, sov, str(n))] = yorum_kur(st, sov, n, ev_, dep_, baglam)
                    yorumlar[("veri", kid)], yorumlar[("kadro", kid)] = b_["veri"], kd
                    ucuz = min(v, key=lambda x: x[0])
                    es = (f"Aynı bahis “{bahis_adi(ucuz[1].get('st'), ucuz[1].get('sov'), ucuz[2], ev_, dep_, h, a)}” adıyla {ucuz[0]:.2f}; bunu oyna."
                          if ucuz[0] < od - 0.005 else "")
                    yeni.append((tb_[0] * od, e, m, n, od, tb_[0], tb_[1], (h, a, dk, kh, ka), (lh, la, rh, ra, sh, profil_notu, kadro_notu, es), k))
                    aday5.append((tb_[0] * od, tb_[0], od, tb_[1], e, m, n, (h, a, dk)))
                    aday100.append((tb_[0] * od, tb_[0], od, tb_[1], e, m, n, (h, a, dk)))
                continue
            kopuk_ = abs(h - a) >= 3 and geri_donus(st, n, h, a, sov)
            if dk >= ILK_DAKIKA and veri_alt and 1.4 <= od < 18 and kart_var and not cg and not kopuk_ and not (DONUS["kapali"] and geri_donus(st, n, h, a, sov)):
                q_pz = piyasa_firsati(durum, e, f"{kid}|{st}|{sov}|{n}", st, sov, n, od, ipi, dk, h, a, time.time())
                if q_pz and not any(o_["canli"] == kid for o_ in durum.setdefault("pz_sessiz", [])):
                    durum["pz_sessiz"].append({"t": simdi.timestamp(), "canli": kid, "mpi": str(e.get("mpi") or ""), "mac": f"{ev_} - {dep_}", "st": st, "sov": sov, "n": n,
                                               "oran": od, "p": round(q_pz, 4), "iddaa_p": round(ipi, 4), "dk": dk, "skor": [h, a], "sonuc": None})
                    sayac["yabancı orana göre değerli (sessiz ölçüm)"] += 1
                if q_pz and piyasa_ok and not any(celisir(D, x_, (st, sov, n, [h, a]), h, a) for x_ in acik_giden):
                    sayac["yabancı orana göre değerli"] += 1
                    k = f"{kid}|{st}|{sov}|{n}"
                    if k not in gonderilen or simdi.timestamp() - gonderilen[k] >= 20 * 60:
                        orta_acik[(kid, str(st), str(sov), str(n))] = PIYASA_AD
                        yorumlar[("piyasa", kid, str(st), str(sov), str(n))] = q_pz
                        yorumlar.setdefault((kid, st, sov, str(n)), {"arti": [], "eksi": [], "puan": 0, "ters": False})
                        yeni.append((q_pz * od, e, m, n, od, q_pz, ipi, (h, a, dk, kh, ka), (lh, la, rh, ra, sh, profil_notu, kadro_notu, ""), k))
                    continue
            if not kart_var and orta_aile(st, n, od, p_ham, ipi, h, a, sinir_m) != "hesap":
                continue
            if cg:
                red("maç öncesi oranı yok, gücü canlı orandan kuruldu; önce ölçülüyor")
                continue
            if VERI_SART and od < 3.0 and not veri_alt or not veri_var and taraf_bahsi(st, n):
                # 28.12 23.23 (kullanıcı: "3 oran altında verisiz yapılmasın"): gol bahsi de artık şut ya da atak bilinen maçtan. Kayıt bunun isabeti artırdığını
                # göstermiyor (gol bahsi verisiz 36 maçta 18, 100 TL'den 103), ama SportScore'la maçların neredeyse hepsinde veri var; sayı düşmez
                # 28.12 18.46 (kullanıcı: "bilmeden hareket etmesin"): kimin baskın olduğu bilinmiyorsa taraf seçilmez. Gol sayısı bahsinde (alt/üst, KG) aranmaz: orada
                # şut zaten bir şey söylemiyor (12.289 maç, z 0.3-1.4)
                if dk >= ORTA_DAKIKA and p_ham * od >= 1.0 and 0.02 <= p_ham - ipi <= FARK_UST:
                    sayac["maçta şut ya da atak sayısı yok"] += 1
                    af_sor(kid, od < 3.0)
                red("bu maçta şut ya da tehlikeli atak sayısı yok; verisiz öneri verilmiyor")
                continue
            if not any(tur_acik(durum, x[1].get("st")) for x in v):
                red("bu bahis türü yeni izleniyor, kaydı yeterli değil")
                continue
            aile_ = (durum.get("dusuk") or {}).get("aile") or {}
            esik_ = max(DUSUK_DEGER, (durum.get("dusuk") or {}).get("esik") or 0)
            dus_ = dk >= ILK_DAKIKA and any((aile_.get(a_) or {}).get("acik") for a_ in dusuk_aile(st, sov, n, od, p_ham, ipi, (lh, la), kart_var, esik_))
            w_ = max(0.5, agirlik) if yuksek or dus_ else agirlik  # yüksek oranda karar öğrenilen eşikle; gösterilen ihtimal yine İddaa'ya çekilir
            if w_ < 1.0:
                q_ = min(0.99, max(0.01, ipi))
                l_ = math.log(q_ / (1 - q_))
                p = 1 / (1 + math.exp(-(l_ + w_ * (math.log(min(0.99, p) / (1 - min(0.99, p))) - l_))))
            g = p * od
            yan_ = lehine(st, n)
            if yan_ is not None and rotasyon[yan_]:
                red("takım yedek ağırlıklı")
                continue  # yedek ağırlıklı çıkan takımın lehine öneri yok
            if abs(h - a) >= 3 and geri_donus(st, n, h, a, sov):
                # 26.12: kopmuş maçta geride olan takıma öneri yok. Ölçümde farkın 3+ olduğu 13 maçta İddaa bizden isabetliydi (binde 33)
                sayac["maç kopmuş, geride olan takım"] += 1
                red("maç kopmuş, geride olan takım")
                continue
            if DONUS["kapali"] and geri_donus(st, n, h, a, sov):
                sayac["geri dönüş bahsi, kapalı"] += p_ham * od >= 1.0
                red(f"geri dönüş bekleyen bahis; bu türün kaydı kötü ({durum['donus']['mac']} maçta {durum['donus']['tuttu']} tuttu, başa baş için {durum['donus'].get('basabas', 0):.0f} gerekiyordu)")
                continue
            if not ist_ and not veri_var and orta_aile(st, n, od, p_ham, ipi, h, a, orta_sinir_) == "yakın" and dk >= ORTA_DAKIKA and af_sor(kid, True):
                red("başa başa yakın; şut verisi soruluyor, bir dakika sonra yeniden bakılacak")
                continue
            if not dus_ and ((p_ham * od if yuksek else g) < 0.98 or (p_ham if yuksek else p) - ipi < 0.02):
                red("oran, tutma ihtimaline göre düşük kalıyor")
                if not orta_aile(st, n, od, p_ham, ipi, h, a, sinir_m):
                    continue
                zayif_ = True  # orta oranın kendi karnesi var (tur_ogren); canlı kuponlara girmez
            yrm = yorum_kur(st, sov, n, ev_, dep_, baglam)
            yorumlar[(kid, st, sov, str(n))] = yrm
            yorumlar[("veri", kid)] = b_["veri"]
            yorumlar[("kadro", kid)] = kd
            if yrm["ters"]:  # skor değişmeden oran bu bahsin tersine gidiyor: hesabın görmediği bir şey var
                sayac["oran ters yönde"] += 1
            celiski = any(celisir(D, x_, (st, sov, n, [h, a]), h, a) for x_ in acik_giden)
            # 28.12 (kullanıcı): Sydney FC kazanır (1.69) açıkken 0-1'de ters yöne ikinci öneri gitti. Bir maçta gönderilen öneri sonuçlanana dek tersi gitmez, oranı ne olursa olsun
            if celiski:
                sayac["gönderilen öneriyle çelişiyor"] += p_ham * od >= 1.0
                red("bu maçta gönderdiğimiz öneriyle çelişiyor")
                continue
            if yuksek and not veri_var:
                sayac["yüksek oran, maçta veri yok"] += p_ham * od >= 1.0
                e_ = yuksek_esik(durum, od)
                if e_ is not None and dk >= ILK_DAKIKA and kart_var and not engel(yrm) and p_ham * od >= e_ and 0.02 <= p_ham - ipi <= FARK_UST:
                    af_sor(kid)  # verisi gelirse sonraki turda yeniden hesaplanır
                red("bu maçta şut, baskı ya da atak verisi yok; 3.00 ve üstünde verisiz öneri verilmiyor")
                continue
            # 28.12 21.40 (kullanıcı: "yüksek oranlı kuponda da bu tarz hata var galiba"): bacaklar öğrenilen sınıra bakmıyordu. 3.00 üstünde o oranın eşiği, altında
            # orta oran kuralı aranır; tek öneri olarak gönderilmeyecek bahis kupona da girmez
            des_, kar_ = uyum(yrm.get("isaret") or {}, sayilan_isaretler(durum))
            es_ = yuksek_esik(durum, od) if yuksek else None
            bacak_ok = (es_ is not None and p_ham * od >= es_ and 0.02 <= p_ham - ipi <= FARK_UST and kar_ <= des_) if yuksek else fark_acik(durum) and bool(dus_ or orta_aile(st, n, od, p_ham, ipi, h, a, sinir_m))
            if bacak_ok and not celiski and dk >= ILK_DAKIKA and kart_var and not zayif_ and not engel(yrm) and g >= (1.10 if yuksek else 1.05) and 0.02 <= p - ipi <= FARK_UST and p >= 0.12 and 1.5 <= od <= 12:
                aday100.append((p_ham * od, p_ham, od, ipi, e, m, n, (h, a, dk)))
            if bacak_ok and not celiski and dk >= ILK_DAKIKA and kart_var and not engel(yrm) and 0.02 <= p_ham - ipi <= FARK_UST and p >= 0.12 and 1.3 <= od <= 8:
                aday5.append((p_ham * od, p_ham, od, ipi, e, m, n, (h, a, dk)))
            if dk < (ORTA_DAKIKA if 1.60 <= od < 3 else ILK_DAKIKA):
                continue
            # "bariz" orta oran: maçın verisi karşı değil, maçın yorumu (kadro, değişiklik, şut) da yalnız aleyhte konuşmuyor
            orta_ok = bool(orta_aile(st, n, od, p_ham, ipi, h, a, sinir_m)) and not engel(yrm) and not kar_
            # elde yalnız tehlikeli atak varsa ve bahsin tersini gösteriyorsa o da yeter (atak kendini kanıtlayana dek başka yerde sayılmaz)
            if yuksek and (kar_ > des_ or not des_ and (yrm.get("isaret") or {}).get("tehlikeli atak") == -1):
                sayac["yüksek oran, veriler ters yönde"] += 1
                red("maçın verileri bahsin tersini gösteriyor")
                continue
            if yuksek:
                e_ = yuksek_esik(durum, od)
                if e_ is None:
                    sayac["dilimi kapalı (karnesi zayıf)"] += p_ham * od >= 1.06
                    red("bu oran aralığının kaydı zayıf, kapalı")
                    continue
                if p_ham * od < e_ or not 0.02 <= p_ham - ipi <= FARK_UST:
                    red("fark yeterli değil")
                    continue
                g = p_ham * od
            elif dus_ and not (orta_ok and des_ < 1):
                # 27.12 (kullanıcı): önce "yalnız oran farkına dayanmasın", 21.07'de "bulamadın diye maçları eleme": veri varsa en az biri bahisten yana
                # olacak; maçta hiç veri yoksa öğrenilen eşiğin tamamı aranır
                # 28.12 03.15: şut artık hemen her ligde var. "Veri varsa en az biri desteklesin" kuralı kalsaydı kararsız maçların hepsi elenirdi; kayıtta
                # kararsızlar (23 maç 14, 93) destekleyenlerden (7 maç 4, 85) kötü değil, karşı olanlar kötü (25 maç 13, 78): yalnız karşı olan elenir
                if kar_ or p_ham * od < esik_:
                    sayac["düşük oran, veriler uyuşmuyor"] += 1
                    red("maçın verileri (şut, baskı, kırmızı kart) bahsi desteklemiyor")
                    continue
                if engel(yrm) or any(str(o.get("canli")) == kid and o.get("dusuk") for o in durum.get("oneriler", [])):
                    continue  # düşük oranda maç başına tek öneri
                g = p_ham * od  # açık düşük oran ailesi
                dusuk_acik.add((kid, str(st), str(sov), str(n)))
            elif orta_ok:
                g, p = p_ham * od, p_ham  # bu grupta hesabın kendisi tutarlı: 48 maçta hesap %56, tutan %58
                orta_acik[(kid, str(st), str(sov), str(n))] = ORTA[orta_aile(st, n, od, p_ham, ipi, h, a, sinir_m)] if kart_var else ORTA_KARTSIZ
            elif g < ESIK or not (0.03 <= p - ipi <= FARK_UST):
                red("maçın verileri bahsin tersini gösteriyor" if kar_ or yrm["eksi"] and not yrm["arti"] else "fark yeterli değil")
                continue  # ya fark yok ya da benim bilmediğim bir şey var (sakatlık, oyundan atılma, hava)
            pm_ = piyasa_q(e, piyasa(e, h, a, taze=True), st, sov, n, dk, h, a, ipi)
            if pm_ is not None:
                yorumlar[("piyasa", kid, str(st), str(sov), str(n))] = pm_
                sayac["yabancı piyasayla karşılaştırılan"] += 1
            neden_ = piyasa_karari(durum, pm_, st, n, od, ipi, p_ham, (lh, la))
            if neden_:
                sayac["yabancı piyasa hesabın tersini söylüyor" if "yalnız kaldı" in neden_ else "bu türde hesap tek başına yetmiyor"] += 1
                red(neden_)
                continue
            if not veri_var and af_sor(kid, True):
                red("şut verisi soruluyor, bir dakika sonra yeniden bakılacak")
                continue
            k = f"{kid}|{st}|{sov}|{n}"
            if k in gonderilen and simdi.timestamp() - gonderilen[k] < 20 * 60:
                continue
            ucuz = min(v, key=lambda x: x[0])
            es = (f"Aynı bahis “{bahis_adi(ucuz[1].get('st'), ucuz[1].get('sov'), ucuz[2], ev_, dep_, h, a)}” adıyla {ucuz[0]:.2f}; bunu oyna."
                  if ucuz[0] < od - 0.005 else "")
            yeni.append((g, e, m, n, od, p, ipi, (h, a, dk, kh, ka), (lh, la, rh, ra, sh, profil_notu, kadro_notu, es), k))
    def beklenen(x):  # kaydı daha iyi olan bahis türü, sonra yabancı oranın da desteklediği öne geçer
        if orta_acik.get((str(x[1].get("i")), str(x[2].get("st")), str(x[2].get("sov")), str(x[3]))) == TABLO_AD:
            return x[5] * x[4]
        q_, r_ = yorumlar.get(("piyasa", str(x[1].get("i")), str(x[2].get("st")), str(x[2].get("sov")), str(x[3]))), gercekci(durum, x[5], x[6], x[2].get("st"), x[3], x[8][:2])
        return (r_ if q_ is None else (q_ + r_) / 2) * x[4]
    yeni.sort(key=lambda x: -beklenen(x))
    once_ = len(yeni)
    yeni = taraf_olc(durum, yeni, simdi, orta_acik)  # aşağıdaki çelişki süzgecinden önce: gitmeyecek düşük oran, yüksek oranı susturmasın
    if len(yeni) < once_:
        sayac["3.00 altı taraf bahsi (sessiz ölçülüyor)"] += once_ - len(yeni)
    once_ = len(yeni)
    yeni = yukselt(durum, secici_ayir(durum, yeni, orta_acik, simdi), orta_acik, yorumlar)
    if len(yeni) < once_:
        sayac["3.00 altı, yalnız eski hesaba göre (sessiz ölçülüyor)"] += once_ - len(yeni)
    # aynı turda çıkan düşük ve yüksek oran çelişiyorsa yalnız düşük oran kalır (aşağıdaki "aynı pazarda tek öneri" süzgecinden önce: o, daha kârlı görünen yükseği tutardı)
    bu_dusuk = {}
    for x in yeni:
        k_ = (str(x[1].get("i")), str(x[2].get("st")), str(x[2].get("sov")), str(x[3]))
        if x[4] < 3.0 and (k_ in dusuk_acik or k_ in orta_acik):
            bu_dusuk.setdefault(k_[0], []).append((x[2].get("st"), x[2].get("sov"), str(x[3]), list(x[7][:2])))
    kalan_ = []
    for x in yeni:
        kid_ = str(x[1].get("i"))
        if x[4] >= 3.0 and any(celisir(yorumlar[("D", kid_)], z, (x[2].get("st"), x[2].get("sov"), str(x[3]), list(x[7][:2])), *x[7][:2]) for z in bu_dusuk.get(kid_, [])):
            sayac["yüksek oran, düşük oranla çelişiyor"] += 1
            continue
        kalan_.append(x)
    yeni = kalan_
    ayni, tekil = set(), []
    for x in yeni:
        kid_ = str(x[1].get("i"))
        a_ = (kid_, pazar_kimligi(x[2].get("st"), x[2].get("sov"), x[3], x[7][0], x[7][1]))
        ters = any(o["canli"] == kid_ and o.get("sonuc") is None and (o["oran"] < 3.0) == (x[4] < 3.0)  # düşük oran, önce gitmiş ters yüksek oran yüzünden susmaz (öncelik düşükte)
                   and o["st"] == x[2].get("st") and str(o["n"]) != x[3]
                   and list(o["skor"]) == [x[7][0], x[7][1]] for o in durum.get("oneriler", []))
        if a_ not in ayni and not ters:  # aynı pazarda iki ters öneri de verilmez
            ayni.add(a_)
            tekil.append(x)
    yeni = tekil
    tur_say, fikirler, taze = Counter(), set(), None
    for g, e, m, n, od, p, ipi, (h, a, dk, kh, ka), (lh, la, rh, ra, sh, profil_notu, kadro_notu, es), k in yeni:
        kid = str(e.get("i"))
        # 26.12: Prachuap maçında aynı dakikada aynı fikre (deplasman) üç öneri gitti; üçü birden yatar. Aynı maçta aynı fikirden bir öneri:
        # yenisi ancak önceki tuttuysa ya da fikir değiştiyse. Bu turda da fikir başına en iyi öneri (liste kazanca göre sıralı)
        fk_ = fikir(m.get("st"), n, h, a)
        # 28.12: Pyramids maçında aynı fikre (Pyramids gol atar) iki düşük oran gitti, ikisi birden yattı; 3.00 altının hepsinde aynı fikir bir kez
        if od < 3.0 and any(
                str(o.get("canli")) == kid and o.get("bildirildi") and o.get("oran", 0) < 3.0 and o.get("sonuc") is not True
                and fikir(o.get("st"), o.get("n"), *(o.get("skor") or [0, 0])) == fk_ for o in durum.get("oneriler", [])):
            sayac["aynı maçta aynı fikir"] += 1
            continue
        # aynı turda biraz önce giden öneriyle de çelişmesin
        if any(str(o_.get("canli")) == kid and o_.get("bildirildi") and o_.get("sonuc") is None
               and celisir(yorumlar[("D", kid)], (o_["st"], o_.get("sov"), str(o_["n"]), o_["skor"]), (m.get("st"), m.get("sov"), str(n), [h, a]), h, a) for o_ in durum.get("oneriler", [])):
            sayac["gönderilen öneriyle çelişiyor"] += 1
            continue
        if (kid, fk_) in fikirler or any(str(o.get("canli")) == kid and o.get("sonuc") is not True and o.get("oran", 0) >= 3.0 and od >= 3.0
                                         and fikir(o.get("st"), o.get("n"), *(o.get("skor") or [0, 0])) == fk_ for o in durum.get("oneriler", [])):
            sayac["aynı maçta aynı fikir"] += 1
            continue
        if taze is None:
            try:
                taze = {str(z.get("i")): z for z in canli_liste(durum.get("on", {}))}
            except Exception as h_:
                taze = {}
                print(f"Göndermeden önce yeniden okunamadı: {type(h_).__name__}")
        if any(o_.get("bildirildi") and o_.get("sonuc") is None and str(o_.get("canli")) == kid and (o_.get("st"), str(o_.get("sov")), str(o_.get("n"))) == (m.get("st"), str(m.get("sov")), str(n))
               for o_ in durum.get("oneriler", [])):
            sayac["aynı bahis zaten açık"] += 1  # 29.12: RC Arbaa'da "iki takım da gol atar" 0-0'da 2.78'den, 1-0'da 2.77'den iki kez gitti
            continue
        kural_ = orta_acik.get((kid, str(m.get("st")), str(m.get("sov")), str(n))) or ("düşük oran" if (kid, str(m.get("st")), str(m.get("sov")), str(n)) in dusuk_acik else "yüksek oran" if od >= 3.0 else "normal")
        if kural_ == TABLO_AD and any(str(o_.get("canli")) == kid and o_.get("kural") == TABLO_AD and list(o_.get("skor") or []) == [h, a] for o_ in durum.get("oneriler", [])):
            sayac["bu skorda yeni seçicinin önerisi zaten gitti"] += 1  # 30.12 00.12: Benfica - Sporting'de aynı turda iki öneri birden gitti
            continue
        fren_ = 0.8 if kural_ == TABLO_AD else 0.4  # yeni seçici maç başına en çok iki öneri verir; 28.12 akşamının oynatmasında 12'lik fren iyi önerileri de kesti
        if konu and sum(1 for o_ in durum.get("oneriler", []) if o_.get("bildirildi") and o_.get("kural") == kural_ and simdi.timestamp() - o_["t"] < 3600) >= max(FREN, round(fren_ * len(canli))):
            sayac["fren: bu kuraldan bir saatte çok öneri"] += 1
            if turlar_yaz(durum, f"fren|{kural_}|{simdi:%Y-%m-%d %H}"):
                print(f"{simdi:%H:%M} FREN: '{kural_}' kuralından bir saatte {max(FREN, round(fren_ * len(canli)))} öneri gitti; arıza olabilir, bu saat içinde yenisi gönderilmiyor")
            continue
        if spk_gol(e, h, a) or spk_son_bakis(e, h, a):
            sayac["göndermeden önce SportScore'da gol ya da kapanan oran"] += 1
            continue
        if not hala_ayni(e, taze.get(kid), m, n, od):  # yeniden okunamadıysa da bir tur bekler
            sayac["gönderirken skor ya da oran değişmişti"] += 1
            continue  # kayda da girmez: o oran artık yok; hâlâ iyiyse bir dakika sonra yeniden çıkar
        dusuk_ = (kid, str(m.get("st")), str(m.get("sov")), str(n)) in dusuk_acik
        orta_ = orta_acik.get((kid, str(m.get("st")), str(m.get("sov")), str(n)))
        if dusuk_ and (kid, "dusuk") in fikirler:
            continue
        fikirler |= {(kid, fk_)} | ({(kid, "dusuk")} if dusuk_ else set())
        saatte = sum(1 for o in durum.get("oneriler", []) if o["canli"] == kid and simdi.timestamp() - o["t"] < 3600)
        if saatte >= MAC_SAATTE or tur_say[kid] >= TURDA_EN_COK:
            continue
        tur_say[kid] += 1
        ev, dep = e.get("hn"), e.get("an")
        ad = bahis_adi(m.get("st"), m.get("sov"), n, ev, dep, h, a)
        kirmizi = (f", kırmızı kart: {ev} {kh}" if kh else "") + (f", {dep} {ka}" if ka else "")
        yrm = yorumlar.get((kid, m.get("st"), m.get("sov"), str(n))) or {"arti": [], "eksi": [], "puan": 0, "ters": False}
        dayanak = dayanakli(yrm)
        okuma_ = None
        metin = (f"Dakika {dk}, skor {h}-{a}{kirmizi}.\nÖneri: {ad} · İddaa {od:.2f}\n{yorumlar.get(('veri', kid)) + chr(10) if yorumlar.get(('veri', kid)) else ''}{uyum_yazisi(yrm.get('isaret') or {}, bool(yorumlar.get(('sut', kid))), str(n) in ('Üst', 'Alt', 'Var', 'Yok', 'Olmaz'), yorumlar.get(('atak', kid)))}\n{yorum_metni(yrm) + chr(10) if yorum_metni(yrm) else ''}"
                 )
        pm_ = yorumlar.get(("piyasa", kid, str(m.get("st")), str(m.get("sov")), str(n)))
        piy_ = orta_acik.get((kid, str(m.get("st")), str(m.get("sov")), str(n))) == PIYASA_AD
        if piy_:
            metin += (f"Neden: yabancı şirketlerin canlı oranı bu bahse %{100 * p:.0f} ihtimal veriyor; İddaa'nın {od:.2f} oranı %{100 * ipi:.0f} demek. İddaa oranını güncellemekte "
                      f"geç kalmış görünüyor (en az bir dakikadır böyle).\nAdil oran {1 / p:.2f}. O ihtimale göre 100 TL'den ortalama {100 * p * od:.0f} TL. Yeni kural, deneme: "
                      "kaydı kötü çıkarsa kendiliğinden kapanır. Veri: SportScore (https://sportscore.com)")
        elif orta_acik.get((kid, str(m.get("st")), str(m.get("sov")), str(n))) == TABLO_AD:
            try:
                ok_, okuma_ = mac_okuma(m.get("st"), m.get("sov"), n, h, a, dk, ev, dep, yorumlar[("D", kid)], *yorumlar[("okuma", kid)])
            except Exception as h_:
                print(f"Maç okuması yazılamadı: {type(h_).__name__}: {str(h_)[:80]}")
                ok_ = ""
            metin += (ok_ + "\n" if ok_ else "") + tablo_nedeni(m.get("st"), n, h, a, dk, ev, dep, od, p, ipi, tablo_karne(durum))
            alt_s = yorumlar.get(("saglam_alt", kid)) if od >= ORTA_ALT else None
            if alt_s:
                metin += f"\nDaha sağlamı: {bahis_adi(alt_s['st'], alt_s['sov'], alt_s['n'], ev, dep, h, a)} {alt_s['oran']:.2f} (%{100 * alt_s['p']:.0f})."
        else:
            metin += (f"{neden_yazisi((lh, la), m.get('st'), m.get('sov'), n, od, p, ipi, dk, (h, a))}\nAdil oran {1 / p:.2f}. "
                      f"Kalan sürede beklenen gol {rh:.1f}-{ra:.1f}.\nGerçekçi ihtimal %{100 * gercekci(durum, p, ipi, m.get('st'), n, (lh, la)):.0f}: bu tür bahislerde İddaa'yla aramızdaki farkın %{100 * guven_payi(durum, m.get('st'), n, (lh, la)):.0f} kadarı doğru çıktı; "
                      f"ona göre 100 TL'den ortalama {100 * gercekci(durum, p, ipi, m.get('st'), n, (lh, la)) * od:.0f} TL.")
            if pm_ is not None:
                metin += (f"\n{'✔ Yabancı şirketler de bizden yana' if pm_ >= ipi + 0.02 else 'Yabancı şirketler İddaa ile aynı yerde'}: canlı oranlarına göre ihtimal %{100 * pm_:.0f} "
                          f"(İddaa %{100 * ipi:.0f}, biz %{100 * p:.0f}). Veri: SportScore (https://sportscore.com)")
        if es:
            metin += "\n" + es
        kd_ = (yorumlar.get(("kadro", kid)) or None)
        metin += "\n" + (kadro_yazisi([{**k_, "giren": []} for k_ in kd_], ev, dep) if kd_ and any(k_["pay"] is not None or k_.get("bilinen") for k_ in kd_)
                         else "Kadro: ilk 11'ler açıklandı, oyuncu değerleri bilinmiyor." if kd_ else kadro_notu)
        if profil_notu:
            metin += "\nMaç defterimiz: " + profil_notu + "."
        tk_ = kaynak("Takım dosyası", takim_notu, e, h, a)
        if tk_:
            metin += "\n" + tk_
        notlar = icgoruler(kid)
        if notlar:
            metin += "\nVeri notu: " + notlar[0]
        if dusuk_:
            metin += "\n" + giden_karne(durum, False) + " Yüksek girme."
        if orta_ and orta_ != TABLO_AD:
            metin += ("\nBaşa baş bahis: maçın verisine bakıp gelir diyorsan." if orta_ == ORTA["yakın"] else "") + (
                "\nBu maçta kırmızı kart bilgisi yok: girmeden önce takımların kaç kişi olduğuna bak." if orta_ == ORTA_KARTSIZ else "") + "\n" + giden_karne(durum, False)
        if od >= 3.0:
            metin += f"\nYüksek oran: tutarsa 100 TL'den {100 * od:.0f} TL döner. " + giden_karne(durum, True)
        yan_ = lehine(m.get("st"), n)
        onceki_ = [o_ for o_ in durum.get("oneriler", []) if o_.get("bildirildi") and not dusuk_ and not o_.get("dusuk") and str(o_.get("canli")) == kid
                   and yan_ is not None and lehine(o_.get("st"), o_.get("n")) == yan_]
        if onceki_:  # 26.12: aynı takıma üç öneri üç ayrı şans gibi göründü, üçü birden yattı
            metin += (f"\nDikkat: bu maçta {ev if yan_ == 0 else dep} için {len(onceki_) + 1}. öneri. Aynı fikrin devamı; öncekilerle birlikte "
                      "tutar ya da birlikte yatar.")
        kayit = {"t": simdi.timestamp(), "gun": f"{simdi:%Y-%m-%d}", "canli": kid, "mpi": str(e.get("mpi") or ""),
                 "mac": f"{ev} - {dep}", "st": m.get("st"), "sov": m.get("sov"), "n": n, "ad": ad, "oran": od,
                 "p": round(p, 4), "iddaa_p": round(ipi, 4), "dk": dk, "skor": [h, a], "sonuc": None, "bildirildi": False,
                 "baski": round(sh, 3) if sh is not None else None, "dayanak": dayanak, "isaret": yrm.get("isaret") or {}, "ters": yrm["ters"],
                 "dusuk": dusuk_, "kural": kural_, **({"pz": round(pm_, 4)} if pm_ is not None else {}), **({"orta": orta_} if orta_ else {}), "arti": yrm["arti"][:3], "eksi": yrm["eksi"][:2], "not": (notlar[0] if notlar else ""), "kadro": kadro_notu, "veri": yorumlar.get(("veri", kid)) or ""}
        if okuma_ is not None:
            kayit["okuma"] = okuma_
        if kural_ == TABLO_AD and od >= ORTA_ALT and yorumlar.get(("saglam_alt", kid)):
            kayit["alt"] = yorumlar[("saglam_alt", kid)]
        # kullanıcı isteği (23.12): yalnız oran farkına dayanan öneri telefona gitmez; sayfada ve karnede ayrı izlenir
        # 23.12 akşamı: "düşük oran atmasın, yüksek oran atabilir". Yalnız 3.00 ve üstü; oranı ters yöne gidenler gitmez
        # 24.12 kullanıcı isteği: aynı maçtan farklı bahisler de gider; yalnız birebir aynı bahis aynı skorda tekrar gitmez
        kim_ = lambda st_, sov_, n_: (pazar_kimligi(st_, sov_, n_, h, a), str(n_).replace("Olmaz", "Alt"))
        ayni = any(o_.get("bildirildi") and str(o_.get("canli")) == kid and list(o_.get("skor") or []) == [h, a]
                   and kim_(o_.get("st"), o_.get("sov"), o_.get("n")) == kim_(m.get("st"), m.get("sov"), n) for o_ in durum.get("oneriler", []))
        # 27.12 21.14 kullanıcı isteği: 3.00'ün altındaki her öneri düşük oran sekmesine
        gonder = (od >= 3.0 or dusuk_ or orta_) and not engel(yrm) and not ayni and bugun_gonderilen < GUNLUK_EN_COK
        if konu and gonder:
            try:
                u.bildirim_gonder(dusuk_konu(konu) if od < 3.0 else konu, f"{f'Düşük oran {od:.2f}' if dusuk_ else f'İddaa geç kaldı {od:.2f}' if orta_ == PIYASA_AD else f"{'Sağlam' if p >= TABLO_TELEFON else 'Orta oran'} {od:.2f} (%{100 * p:.0f})" if orta_ == TABLO_AD else f'Orta oran {od:.2f}' + (' (başa baş)' if orta_ == ORTA['yakın'] else '') if orta_ else 'DENEME'} · {ev} - {dep} ({dk}')", metin, oncelik(simdi), "stopwatch")
                kayit["bildirildi"] = True
                bugun_gonderilen += 1
            except Exception as h_:
                print(f"Bildirim gönderilemedi: {type(h_).__name__}")
        durum.setdefault("oneriler", []).append(kayit)
        if kid in bakis:
            bakis[kid].setdefault("oneri", []).append([ad, od, dk, int(kayit["bildirildi"])])
        gonderilen[k] = simdi.timestamp()
        print(f"{simdi:%H:%M} öneri: {ev} - {dep} dk {dk} {h}-{a}: {ad} @ {od:.2f}, hesap %{100 * p:.0f}, "
              f"İddaa %{100 * ipi:.0f}, dönüş {100 * p * od:.0f}; "
              + ("telefona" if konu and gonder else "sessiz (oran ters yönde)" if engel(yrm) else "sessiz (düşük oran)" if od < 3.0 else "sessiz (aynı bahis zaten gönderildi)" if ayni else "sessiz (bildirim kapalı saat)")
              + f"; lehte: {' | '.join(yrm['arti']) or '-'}; aleyhte: {' | '.join(yrm['eksi']) or '-'}; {kadro_notu[:160]}")
    try:
        sayac["pazarları birbirini tutmayan maç (sessiz ölçüm)"] += celiski_olc(durum, canli, simdi)
    except Exception as h_:
        print(f"Çelişki ölçümü yapılamadı: {type(h_).__name__}: {str(h_)[:80]}")
    durum["_sayac"] = sayac
    durum["hak"] = {ad_: {"gun": k_["gun"], "n": k_["n"]} for ad_, k_ in (("bsd", _BSD), ("pitch", _PITCH), ("af", _AF), ("hl", _HL), ("spk", _SPK)) if k_["gun"]}
    try:
        durum["_tablolu"] = {k_ for k_, ad_ in orta_acik.items() if ad_ == TABLO_AD} if tablo_acik(durum) else set()
        canli_surpriz(durum, [x for x in aday100 if not piyasa_tersi(x, durum)], simdi, konu)
    except Exception as h_:
        print(f"Canlı sürpriz kurulamadı: {type(h_).__name__}: {str(h_)[:80]}")
    try:
        canli_beslik(durum, [x for x in aday5 if not piyasa_tersi(x, durum)], simdi, konu)
    except Exception as h_:
        print(f"Canlı 5'lik kurulamadı: {type(h_).__name__}: {str(h_)[:80]}")
    return len(canli)


# --- 27.12 (kullanıcı: "bütün canlı maçları, her bahsi kontrol etsin; Chelsea'de 3.5 üstü niye demedi; her maçı didik didik incelesin") ---
# Canlı listede maç başına 5 pazar var, maçın ayrıntı sayfasında 19-51. Hesabın tanıdığı hepsi ayrıntıdan okunur; kaydı olmayan türler
# önce ölçülür (tur_ogren), kendini kanıtlayınca öneriye açılır.
TEMEL = (4, 14, 18, 23, 34, 131)
ILK_YARI = {47: 4, 63: 14, 707: 23, 735: 131, 737: 203, 738: 207, 625: 129}  # ilk yarı pazarı -> aynı kuralın maç boyu pazarı
TUR = {14: "ek alt/üst çizgileri", 18: "ek alt/üst çizgileri", 12: "handikap", 896: "handikap", 203: "takım gol sayısı", 207: "takım gol sayısı", 129: "çifte şans",
       708: "sonuç ve karşılıklı gol", 868: "maç skoru", **{k_: "ilk yarı bahisleri" for k_ in ILK_YARI}}
_DETAY = {}  # canlı maç no -> (son okuma, o anki skor)


def detay_oku(canli, durum, en_cok=20, sinir=25):
    """Maç sayfasındaki bütün pazarlar: maç başına 4 dakikada bir ya da skor değişince, turda en çok 20 maç (en uzun süredir okunmayan önce).
    e["_ek"]: listede olmayan açık pazarlar; e["_det"]: hepsi (korner ölçümü yeniden istemesin)."""
    on, cg = durum.get("on", {}), durum.get("cguc") or {}
    adla, isler = {v["ad"] for v in on.values()}, []
    for e in canli:
        sk, kid = skor_oku(e.get("sc")), str(e.get("i"))
        if not sk or not 1 <= sk[2] <= 85 or sk[5] not in (None, 2, 3, 4) or not (
                str(e.get("mpi") or "") in on or kid in cg or f"{e.get('hn')} - {e.get('an')}" in adla):
            continue
        o_ = durum.get("son_skor", {}).get(kid)
        if not o_ or tuple(o_[:2]) != sk[:2]:
            continue  # ilk görülen ya da skoru bu tur değişen maçta öneri aranmıyor; sayfası bir sonraki turda okunur
        t_, sk_ = _DETAY.get(kid, (0, None))
        if time.time() - t_ >= 240 or sk_ != sk[:2]:
            isler.append((t_, kid, e, sk[:2]))
    isler.sort(key=lambda x: x[:2])

    def oku(kid, e, sk):
        d = al(f"{SITE}/event/{e.get('i')}").get("data") or {}
        yeni = skor_oku(d.get("sc")) if isinstance(d.get("sc"), dict) else None
        if yeni and yeni[:2] != sk:
            return  # liste ile sayfa arasında gol oldu
        pz = [m for m in d.get("m") or [] if m.get("t") == 4 and m.get("s") == 1]
        var = {(m.get("st"), str(m.get("sov"))) for m in e.get("m") or []}
        e["_det"], e["_ek"] = pz, [m for m in pz if (m.get("st"), str(m.get("sov"))) not in var]
        _DETAY[kid] = (time.time(), sk)
    if not isler:
        return 0
    h = ThreadPoolExecutor(max_workers=6)
    wait([h.submit(oku, *x[1:]) for x in isler[:en_cok]], timeout=sinir)
    h.shutdown(wait=False, cancel_futures=True)
    return sum("_ek" in e for e in canli)


def erken_guc(e, dk, h, a):
    """Maç öncesi oranını görmediğimiz maçta takımların gücü: ilk dakikaların canlı oranlarını (sonuç, alt/üst, karşılıklı gol) veren beklenen goller.
    Sınama 27.12, 148 maç: maç öncesi orandan çıkan güçle toplam gol %5, sonraki dakikalarda isabet aynı (log-kayıp 0.6044, maç öncesiyle 0.6058)."""
    hed = []
    for m in e.get("m") or []:
        sec = [(str(y_.get("n")), y_.get("odd") or 0) for y_ in m.get("o") or []]
        if m.get("t") == 4 and m.get("s") == 1 and m.get("st") in (4, 14, 131) and len(sec) >= 2 and all(od > 1.01 for _, od in sec):
            hed += [(m["st"], m.get("sov"), n, q) for (n, _), q in zip(sec, (pay_ayikla if m["st"] == 4 else adil)([od for _, od in sec]))]
    if not {4, 14} <= {x[0] for x in hed}:
        return None
    gol = lambda t, f: (math.exp(t) / (1 + math.exp(-f)), math.exp(t) / (1 + math.exp(f)))

    def hata(t, f):
        D = dagilim(*gol(t, f), dk, h, a, 0, 0)
        return sum((ihtimal(st, sov, n, h, a, D) - q) ** 2 * (0.5 if st == 131 else 2) for st, sov, n, q in hed)
    x, ad = [math.log(2.6), 0.0], [0.3, 0.6]
    en = hata(*x)
    while max(ad) > 0.012:
        for i, yon in ((0, 1), (0, -1), (1, 1), (1, -1)):
            y_ = list(x)
            y_[i] += yon * ad[i]
            z = hata(*y_) if 0 < y_[0] < 2.1 and abs(y_[1]) < 3.5 else 9
            if z < en - 1e-9:
                x, en = y_, z
                break
        else:
            ad = [z / 2 for z in ad]
    return [round(v_, 3) for v_ in gol(*x)] if en < 0.02 else None


def canli_guc(durum, kid, e, dk, skor, onceki, simdi):
    """Maç öncesi oranı olmayan maç için ("on" kaydının yerine) {"ad", "lig", "lb", "cg"}; maç canlıya düştükten sonraki ilk turda bir kez
    kurulur, geç yakalanan maçta o anki oranlardan."""
    g = durum.setdefault("cguc", {})
    for k_ in [k_ for k_, v_ in g.items() if v_["t"] < simdi.timestamp() - 6 * 3600]:
        del g[k_]
    if kid not in g and 1 <= dk <= 75 and not skor[2] + skor[3] and onceki and tuple(onceki[:2]) == skor[:2]:
        lb = erken_guc(e, dk, skor[0], skor[1])
        if lb:
            g[kid] = {"t": simdi.timestamp(), "lb": lb, "lig": u.iddaa_ligleri().get(str(e.get("ci")), ""), "dk": dk}
    x = g.get(kid)
    # 29.12 (kullanıcı: "iyi maçlar da durduk yere eleniyor mu"): 28.12'de 75 maçın 15'ine yalnız bu yüzden öneri aranmamıştı. İlk dakikaların oranından kurulan güç,
    # 8 yabancı şirketin maç öncesi oranından çıkanla 18 maçta toplam golde %1, tarafta %1 farklı (oynama %4 ve %5); 148 maçlık sınamada isabeti de aynıydı.
    # İlk 15 dakikada kurulduysa olağan maç sayılır; geç yakalananda güç o anki oranın kendisi olduğundan yalnız ölçülür ("cg")
    return {"ad": f"{e.get('hn')} - {e.get('an')}", "lig": x["lig"], "lb": x["lb"], **({} if x.get("dk", 99) <= 15 else {"cg": 1})} if x else None


def ek_olc(durum, kid, e, dk, h, a, D, D1):
    """Ayrıntı sayfasındaki tanıdığımız pazarların oranı ve hesabı, ölçüm dilimi başına bir kez: {"i", "dk", "h", "a", "o": [[tür, çizgi, seçenek, oran,
    İddaa, hesap, sonuç]]}. D1: ilk yarının kalanı."""
    m_, i_ = durum.get("_olcum", {}).get(kid), sum(dk >= x for x in OLCUM_DILIM)
    if not m_ or not e.get("_ek") or not i_ or any(x["i"] == i_ for x in m_.get("ek", [])):
        return
    v = []
    for m in e["_ek"]:
        st, sov = m.get("st"), m.get("sov")
        ilk = st in ILK_YARI
        if st not in TUR or ilk and D1 is None:
            continue
        sec = [(str(y_.get("n")), y_.get("odd") or 0) for y_ in m.get("o") or []]
        ps = [ihtimal(ILK_YARI.get(st, st), sov, n, h, a, D1 if ilk else D) for n, _ in sec]
        if len(sec) < 2 or None in ps and st != 868:
            continue
        for (n, od), p, q in zip(sec, ps, canli_ihtimaller(sec, ps, 2.0 if st in (129, 625) else 1.0)):
            if p is not None and q and 1.2 <= od <= 17:
                v.append([st, sov, n, od, round(q, 4), round(p, 4)])
    if v:
        m_.setdefault("ek", []).append({"i": i_, "dk": dk, "h": h, "a": a, "pv": 2, "o": v})


def ek_sonuclandir(m_):
    """ek_olc kayıtlarının sonucu; ilk yarı bahisleri devre skoruyla ("dv")."""
    for x in m_.get("ek", []):
        sk = [m_.get("son"), m_.get("dv")]
        if x.get("sk") == sk or not sk[0]:
            continue
        x["sk"] = sk
        x["o"] = [o for o in x["o"] if o[5] > o[4] and o[5] * o[3] >= 0.9]  # karneye girebilecekler kalır: dosya her dakika yeniden yazılıyor
        for o in x["o"]:
            r, s_ = None, sk[o[0] in ILK_YARI]
            if s_ and s_[0] >= x["h"] and s_[1] >= x["a"]:
                f = kosul(ILK_YARI.get(o[0], o[0]), o[1], o[2], x["h"], x["a"])
                r = int(bool(f(s_[0], s_[1]))) if f else None
            o[6:] = [r]


ORTA = {"hesap": "orta oran: ihtimaline göre iyi para veren", "yakın": "orta oran: başa başa yakın, maçın şut verisi var"}
ORTA_KARTSIZ = "orta oran: kırmızı kart bilgisi olmayan maç"  # 27.12: 11 maçta 5 tuttu, 107; 3.00 üstü aynı maçlarda 18'de 2 (41): yüksek oran kapalı kalır


# 27.12 (kullanıcı): "sınırı verilere göre vereceksin, bunun kararını sistem vermeli". 28.12 (kullanıcı): "benim dediklerim de mantık süzgecinden geçmeli".
# Üç kural vardı; ikisi kalktı. "gelir" (tutma ihtimali %54+): görmediği 69 maçta 36, 100 TL'den 86. "önde" (öndeki takım, hesap x oran 0.88+): kayıtta 24 maçta 16
# tuttu ama hepsi kendi hesabımıza göre zararınaydı; hesap öndeki takımı eksik göstermiyor (18.580 devre arası: zayıf takım öndeyken hesap %52.0, gerçek %51.9;
# canlı kayıtta %50.8 / %49.2), yani 16/24 şanstı (Macarthur FC 1.84: hesap %50, 100 TL'den 92). Kalan tek kural: hesap x oran en az 1.00, sıkısını kayıt seçer
# 28.12 12.48 (kullanıcı): "az gelmesin, ama veriler sayesinde bir şeyler bilebilmeliyiz". "yakın": hesap x oran 0.96-1.00, YALNIZ şut verisi olan maçta.
# Deneme: bu bandın tamamı kayıtta 38 maçta 15, 100 TL'den 88 (kötü); şutu olanlar yalnız 2 maç, yani bilinmiyor. Kendi karnesi sıfırdan tutulur, 15 maçtan
# sonra zarar ediyorsa kendiliğinden kapanır. Hesap İddaa'dan ayrılınca gerçek, farkın 0.75 ± 0.41'i kadar hesaba yakın çıktı (205 maç; is/erken/karisim.py)
SINIRLAR = {"hesap": (1.0, 1.02, 1.04, 1.06), "yakın": (0.96, 0.98)}
SINIR = {"hesap": 1.0, "yakın": 0.96}


def orta_deger(aile, st, n, od, p, q, h, a):
    """Bahsin ölçüsü, hesap x oran (sınırla karşılaştırılır); 1.40-2.99 dışında ya da İddaa'yla fark 2-15 puan değilse None. "yakın" yalnız 1.00'ın altı."""
    return p * od if 1.40 <= od <= 2.99 and 0.02 <= p - q <= FARK_UST and (aile != "yakın" or p * od < 1.0) else None


def orta_aile(st, n, od, p, q, h, a, sinir=None):
    """1.40-2.99 oranlı bahis telefona gidecek kadar iyi mi: kuralın adı ("hesap", "yakın") ya da None. Sınırı sinir_ogren kayıttan seçer."""
    for aile in SINIRLAR:
        x = orta_deger(aile, st, n, od, p, q, h, a)
        if x is not None and x >= (sinir or {}).get(aile, SINIR[aile]):
            return aile
    return None


def sinir_ogren(durum):
    """Her kuralın sınırı kayıttan: maç başına ilk uygun an; en az 20 maçı olan sınırlardan, 15 maçlık İddaa ortalaması (85) ön bilgisiyle 100 TL'den en
    çok döndüren (eşitse gevşek olan). 20 maça ulaşan sınır yoksa başlangıç değeri. durum["sinir"], durum["sinir_kayit"]: {kural: [[sınır, maç, tutan, dönüş]]}.
    28.12 (kullanıcı: "sırf ben istedim diye mi, mantık süzgecinden geçmeli"): seçildiği maçlarla sınanan sınır olduğundan iyi görünüyordu ("gelir" 47 maçta
    102; komşu sınırlar 86 ve 73). durum["sinir_ileri"] doğrusu: her maça yalnız ondan önceki maçlardan seçilen sınır uygulanır; [maç, tutan, İddaa, dönüş]."""
    donus_ogren(durum)
    say = {a_: {L: [] for L in v} for a_, v in SINIRLAR.items()}
    for kid, m_ in durum.get("_olcum", {}).items():
        if not m_.get("son"):
            continue
        dv_, gor = (durum.get("_defter") or {}).get(kid), set()
        DONUS["kapali"] = donus_kapali([z for z in durum["donus"]["v"] if z[0] < (m_.get("t") or 0) - 7200])  # o gün bilinene göre
        for x in sorted(m_["s"], key=lambda z: z["dk"]):
            if x["dk"] < ORTA_DAKIKA or x.get("rc") == 0 or x.get("iptal") or not temiz_an(x, dv_):
                continue
            for a_ in SINIRLAR:
                if a_ == "yakın" and not (x.get("su") or x.get("av")):
                    continue
                v = [(d_, o) for o in x["o"] if len(o) > 6 and o[6] in (0, 1) and not ters_an(x, o[0], o[2])
                     for d_ in [orta_deger(a_, o[0], o[2], o[3], o[5], o[4], x["h"], x["a"])] if d_ is not None]
                for L in SINIRLAR[a_]:
                    uy = [z for z in v if z[0] >= L]
                    if uy and (a_, L) not in gor:
                        gor.add((a_, L))
                        o = max(uy, key=lambda z: z[1][5] * z[1][3])[1]
                        say[a_][L].append((m_.get("t") or 0, o[6], o[4], o[3] * o[6]))
    DONUS["kapali"] = not durum["donus"]["acik"]
    puan = lambda y_: (100 * sum(z[3] for z in y_) + 15 * 85) / (len(y_) + 15)

    def sec(a_, once=None):
        v = {L: y_ if once is None else [z for z in y_ if z[0] < once] for L, y_ in say[a_].items()}
        return max((L for L in v if len(v[L]) >= 20), key=lambda L: (round(puan(v[L]), 1), -L), default=SINIR[a_])
    durum["sinir"] = {a_: sec(a_) for a_ in say}
    durum["sinir_kayit"] = {a_: [[L, len(y_), sum(z[1] for z in y_), round(100 * sum(z[3] for z in y_) / len(y_))] for L, y_ in v.items() if y_] for a_, v in say.items()}
    durum["sinir_ileri"] = {}
    for a_, v in say.items():
        secilen = {t_: sec(a_, t_ - 7200) for t_ in {z[0] for y_ in v.values() for z in y_}}  # o maç başlarken bitmiş olanlardan
        r = [z for L, y_ in v.items() for z in y_ if secilen[z[0]] == L]
        durum["sinir_ileri"][a_] = [len(r), sum(z[1] for z in r), round(sum(z[2] for z in r), 1), round(sum(z[3] for z in r), 2)]
    return durum["sinir"]


def orta_sinir(durum):
    """Karardaki sınırlar: kapalı kuralınki ulaşılmaz yapılır ki aynı bahis öbür kurallardan birine uyuyorsa oradan geçebilsin."""
    return {a_: (durum.get("sinir") or {}).get(a_, SINIR[a_]) if orta_acik_mi(durum, a_) else 9.9 for a_ in SINIR}


def orta_acik_mi(durum, aile):
    return bool(aile) and ((durum.get("turler") or {}).get(ORTA[aile]) or {}).get("acik", True)


def tur_ogren(durum):
    """Yeni bakılan her bahis türünün, orta oranların (1.66-2.99, iki kural) ve maç öncesi oranı olmayan maçların karnesi: maç başına ilk uygun an (hesap x
    oran en az 0.96; orta oranda orta_aile'nin kuralı; fark 2-15 puan). Orta oran kuralları ileriye doğru sınanır (sinir_ileri); 15 maçtan sonra 15 maçlık İddaa
    ortalaması (85) ön bilgisiyle 100 TL'den 90'ın altındaysa kapalıdır, düzelince açılır. Öbürleri öneriye ancak 30 maçtan sonra, 15 maçlık İddaa ortalaması (85) ön bilgisiyle bile 100 TL'den en az
    95 dönüyor ve İddaa'nın beklediğinden çok tutuyorsa açılır; kayıt bozulursa kapanır."""
    sinir_ogren(durum)
    ileri = {ORTA[a_]: {"mac": n, "tuttu": t, "iddaa": q, "don": round(100 * d / n), "acik": n < 15 or (100 * d + 15 * 85) / (n + 15) >= 90}
             for a_, (n, t, q, d) in durum["sinir_ileri"].items() if n}
    sinir = orta_sinir({"sinir": durum["sinir"], "turler": ileri})
    say = {}
    for kid, m_ in durum.get("_olcum", {}).items():
        if not m_.get("son"):
            continue
        gor, dv_ = set(), (durum.get("_defter") or {}).get(kid)
        cg_ = any(x.get("cg") for x in m_["s"])
        an = [(x["dk"], "ek", x) for x in m_.get("ek", [])] + [(x["dk"], "s", x) for x in m_["s"] if x.get("cg") or temiz_an(x, dv_)]
        for dk, tip, x in sorted(an, key=lambda z: z[0]):
            uygun = {}
            for o in x["o"]:
                if len(o) < 7 or o[6] not in (0, 1) or not 0.02 <= o[5] - o[4] <= FARK_UST:
                    continue
                if tip == "s":
                    ad = "maç öncesi oranı olmayan maçlar" if cg_ else (
                        ORTA_KARTSIZ if x.get("rc") == 0 and orta_aile(o[0], o[2], o[3], o[5], o[4], x["h"], x["a"], sinir) == "hesap" else None)
                    if not ad or dk < (ILK_DAKIKA if cg_ else ORTA_DAKIKA) or x.get("iptal") or ters_an(x, o[0], o[2]) or cg_ and (not 1.4 <= o[3] <= 12 or o[5] * o[3] < 0.96):
                        continue
                else:
                    ad = TUR.get(o[0])
                    if cg_ or not ad or dk < ILK_DAKIKA and o[0] not in ILK_YARI or not 1.4 <= o[3] <= 12 or o[5] * o[3] < 0.96:
                        continue
                if ad not in gor and o[5] * o[3] > uygun.get(ad, (0,))[0]:
                    uygun[ad] = (o[5] * o[3], o)
            for ad, (_, o) in uygun.items():
                gor.add(ad)
                y_ = say.setdefault(ad, [0, 0, 0.0, 0.0])
                y_[0] += 1; y_[1] += o[6]; y_[2] += o[4]; y_[3] += o[3] * o[6]
    return {**ileri, **({DONUS_AD: {k_: v_ for k_, v_ in durum["donus"].items() if k_ != "v"}} if durum["donus"]["mac"] else {}), **{ad: {"mac": n, "tuttu": t, "iddaa": round(q, 1), "don": round(100 * d / n), "acik": n >= (15 if ad == ORTA_KARTSIZ else 30) and (100 * d + 15 * 85) / (n + 15) >= 95 and t > q}
            for ad, (n, t, q, d) in say.items()}}


def kk_ozet(durum):
    """Korner ve kart kaydının özeti (sayfa için): sayıları bilinen maçlar ve canlı oranı da yazılan maçlar."""
    var = lambda d_, k: bool((d_.get("fin") or {}).get(k)) or bool(d_.get("bitti") and d_.get("son") and sum(int(x.get(k) or 0) for x in d_["son"]))
    df, ol = durum.get("_defter", {}).values(), durum.get("_olcum", {}).values()
    return {"mac": sum(bool(d_.get("bitti")) for d_ in df), "korner": sum(var(d_, "k") for d_ in df), "kart": sum(var(d_, "s") or var(d_, "r") for d_ in df),
            "korner_oran": sum(bool(m_.get("kor")) for m_ in ol), "kart_oran": sum(bool(m_.get("kar")) for m_ in ol),
            "tam": sum(bool(d_.get("tam")) for d_ in df), "tam_an": sum(bool(x.get("ss")) for m_ in ol for x in m_.get("s") or [])}


def tur_acik(durum, st):
    return st in TEMEL or bool(((durum.get("turler") or {}).get(TUR.get(st)) or {}).get("acik"))


def bakis_aday(b_, neden, st, sov, n, od, p, q, dk, skor, ev, dep):
    """Maçta görülen en iyi bahis adayı ve neden öneri olmadığı (sayfadaki "incelenen maçlar" listesi)."""
    if 1.4 <= od <= 12 and p - q <= FARK_UST and (not b_.get("en") or p * od > b_["en"]["d"]):
        b_["en"] = {"d": round(p * od, 3), "ad": bahis_adi(st, sov, n, ev, dep, *skor), "o": od, "p": round(p, 3), "q": round(q, 3), "dk": dk, "sk": list(skor), "neden": neden}


def bakis_doldur(durum, simdi):
    """Bugün bu liste gelmeden önce izlenen maçlar ölçüm kaydından doldurulur; iki günden eskiler silinir."""
    b = durum.setdefault("bakis", {})
    for k_ in [k_ for k_, v_ in b.items() if v_["t"] < simdi.timestamp() - 2 * 86400]:
        del b[k_]
    for kid, m_ in durum.get("_olcum", {}).items():
        if kid in b or not m_["s"] or f"{datetime.fromtimestamp(m_['t'], TR):%Y-%m-%d}" != f"{simdi:%Y-%m-%d}":
            continue
        ev, _, dep = str(m_.get("ad")).partition(" - ")
        x_ = b[kid] = {"t": m_["t"], "ad": m_.get("ad"), "dk": m_["s"][-1]["dk"], "sk": [m_["s"][-1]["h"], m_["s"][-1]["a"]], "n": max(len(x["o"]) for x in m_["s"]), "tur": len(m_["s"])}
        for x in m_["s"]:
            for o in x["o"]:
                if x["dk"] >= ORTA_DAKIKA:
                    bakis_aday(x_, "kırmızı kart bilgisi yok, öneri aranmadı" if x.get("rc") == 0 else "oran, tutma ihtimaline göre düşük kalıyor", o[0], o[1], o[2], o[3], o[5], o[4], x["dk"],
                               (x["h"], x["a"]), ev, dep)


def birlikte(D, x, y_, h, a):
    """İki bahsin birlikte tutma ihtimali, bağımsız olsalardı çıkacak ihtimale oranı (1: ilgisiz, 0: biri tutarsa öteki yatar). x, y_: (st, sov, n,
    verildiği skor). Hesabı kurulamayan ya da birinin zaten bittiği çiftte None."""
    f = []
    for st, sov, n, sk in (x, y_):
        if st == 34:
            if list(sk) != [h, a]:
                return None  # o gol atıldı, bahis bitti
            f.append({"1": lambda i, j: i / (i + j) if i + j else 0.0, "2": lambda i, j: j / (i + j) if i + j else 0.0, "Olmaz": lambda i, j: float(i + j == 0)}.get(str(n)))
        else:
            k_ = kosul(st, sov, n, *sk)
            f.append(k_ and (lambda i, j, k_=k_: float(k_(h + i, a + j))))
    if None in f:
        return None
    J = D["J"]
    p1, p2, p12 = (sum(J[i][j] * g(i, j) for i in range(EN_GOL) for j in range(EN_GOL)) for g in (f[0], f[1], lambda i, j: f[0](i, j) * f[1](i, j)))
    return p12 / (p1 * p2) if p1 > 0.02 and p2 > 0.005 else None


def celisir(D, x, y_, h, a):
    """28.12 02.10 (kullanıcı: "yüksek oran düşük oranla çelişirse yüksek oran gönderilmesin"): iki bahis zıt takımların lehineyse ya da birlikte tutmaları
    birbirinden habersiz iki bahse göre belirgin zorsa (0.7'nin altı) çelişir. Yatmış ya da bitmiş bahisle çelişki aranmaz."""
    r = birlikte(D, x, y_, h, a)
    yan = [lehine(ILK_YARI.get(z[0], z[0]), z[2]) for z in (x, y_)]
    if r is None:
        # ilk yarı bahsi gibi ortak hesabı kurulamayanda yalnız takım yönüne bakılır; skor değiştiyse bahis bitmiş olabilir
        return None not in yan and yan[0] != yan[1] and any(z[0] in ILK_YARI for z in (x, y_)) and all(list(z[3]) == [h, a] for z in (x, y_))
    return r < 0.7 or None not in yan and yan[0] != yan[1]


def acik_bahisler(durum):
    """Sonuçlanmamış bütün canlı bahisler: tek öneriler ve sürpriz kuponların bacakları."""
    return [o for o in durum.get("oneriler", []) + durum.get("pz_sessiz", []) + durum.get("ic_sessiz", []) + durum.get("taraf_sessiz", [])
            + durum.get("fark_sessiz", []) + durum.get("tablo_sessiz", []) + durum.get("risk_sessiz", []) if o.get("sonuc") is None] + [
        b for k in durum.get("surpriz", []) + durum.get("beslik", []) for b in k["b"] if b.get("sonuc") is None]


def tablolu_bacak(durum, x):
    """Kupon bacağı adayı yeni seçiciden mi (durum["_tablolu"], dongu yazar)."""
    return (str(x[4].get("i")), str(x[5].get("st")), str(x[5].get("sov")), str(x[6])) in ((durum or {}).get("_tablolu") or ())


def piyasa_tersi(x, durum=None):
    """Kupon bacağı adayı tek öneride de elenir miydi (piyasa_karari; 29.12'ye dek kuponda bakılmıyordu)."""
    if tablolu_bacak(durum, x):
        return False
    _, _, od, ipi, e, m, n, (h, a, dk) = x
    q = piyasa_q(e, piyasa(e, h, a), m.get("st"), m.get("sov"), n, dk, h, a, ipi)
    return bool(piyasa_karari(durum or {}, q, m.get("st"), n, od, ipi, lb=e.get("_lb")))


def bacaklar_ayni(durum, c):
    """Canlı kupon gönderilmeden hemen önce bütün bacakların skoru ve oranı yeniden okunur; okunamazsa kupon bir tur bekler."""
    try:
        t_ = {str(z.get("i")): z for z in canli_liste(durum.get("on", {}))}
    except Exception:
        return False
    return all(hala_ayni(x[4], t_.get(str(x[4].get("i"))), x[5], x[6], x[2]) and not spk_gol(x[4], *skor_oku(x[4]["sc"])[:2]) and not spk_son_bakis(x[4], *skor_oku(x[4]["sc"])[:2]) for x in c)


SURPRIZ_GUNLUK = 3


def canli_surpriz(durum, aday, simdi, konu, alt=100.0, ust=500.0):
    """Kullanıcı isteği (22.12): "100 oranlı sürpriz kuponları da bu mantıkla zorlayabiliriz". Aynı anda oynanan maçlarda hesabın
    İddaa'dan olası gördüğü seçeneklerden (maç başına en iyi 3) 3-5 maçlık, toplam 100-500 oranlı, tutma ihtimali en yüksek kupon."""
    gun = f"{simdi:%Y-%m-%d}"
    liste = durum.setdefault("surpriz", [])
    bugun = [k for k in liste if k["gun"] == gun]
    if len(bugun) >= SURPRIZ_GUNLUK or any(simdi.timestamp() - k["t"] < 45 * 60 for k in bugun):
        return
    yorumlar = durum.get("_yorum") or {}
    yr = lambda x: yorumlar.get((str(x[4].get("i")), x[5].get("st"), x[5].get("sov"), str(x[6]))) or {"arti": [], "eksi": [], "puan": 0, "ters": False}

    def kur(havuz, dayanakli_en_az=0):
        mac = {}
        for x in sorted(havuz, key=lambda z: -z[0]):
            v = mac.setdefault(str(x[4].get("i")), [])
            if len(v) < 3 and not any(pazar_kimligi(x[5].get("st"), x[5].get("sov"), x[6], *x[7][:2]) ==
                                      pazar_kimligi(y[5].get("st"), y[5].get("sov"), y[6], *y[7][:2]) for y in v):
                v.append(x)
        en = None
        for r in (3, 4, 5):
            for ms in itertools.combinations(sorted(mac, key=lambda k: -mac[k][0][0])[:9], r):
                for c in itertools.product(*(mac[k] for k in ms)):
                    o = math.prod(x[2] for x in c)
                    if alt <= o <= ust and all((x[5].get("mbc") or x[4].get("mbc") or 1) <= r for x in c) \
                            and sum(dayanakli(yr(x)) or tablolu_bacak(durum, x) for x in c) >= dayanakli_en_az * r:
                        p = math.prod(x[1] for x in c)
                        if not en or p > en[0]:
                            en = (p, o, c)
        return en
    # kullanıcı isteği (23.12): "mantıklı gelen sürprizleri atsın". Her bacağın orandan bağımsız bir dayanağı olacak, en az yarısınınki
    # güçlü; öyle kupon çıkmazsa günde en çok bir tanesi yalnız karne için sessizce kurulur
    if any(k.get("dayanak") for k in bugun):  # telefona günde bir sürpriz
        return
    dayanak, en = True, kur([x for x in aday if yr(x)["puan"] >= 0.5 and not engel(yr(x)) or tablolu_bacak(durum, x)], 0.5)
    if not en:
        if any(k.get("dayanak") is False for k in bugun):
            return
        dayanak, en = False, kur(aday)
    if not en or not bacaklar_ayni(durum, en[2]):
        return
    p, o, c = en
    ip = math.prod(x[3] for x in c)
    bacak = [{"t": simdi.timestamp(), "canli": str(e.get("i")), "mpi": str(e.get("mpi") or ""), "mac": f"{e.get('hn')} - {e.get('an')}",
              "st": m.get("st"), "sov": m.get("sov"), "n": n, "ad": bahis_adi(m.get("st"), m.get("sov"), n, e.get("hn"), e.get("an"), h, a),
              "oran": od, "p": round(q, 4), "dk": dk, "skor": [h, a], "sonuc": None} for g, q, od, _, e, m, n, (h, a, dk) in c]
    for b, x in zip(bacak, c):
        y = (durum.get("_yorum") or {}).get((str(x[4].get("i")), x[5].get("st"), x[5].get("sov"), str(x[6]))) or {}
        b["arti"], b["eksi"] = (y.get("arti") or [])[:1], (y.get("eksi") or [])[:1]
    kayit = {"t": simdi.timestamp(), "gun": gun, "oran": round(o, 1), "p": round(p, 5), "iddaa_p": round(ip, 5), "b": bacak, "dayanak": dayanak}
    metin = "\n".join(f"• {b['mac']} (dk {b['dk']}, {b['skor'][0]}-{b['skor'][1]}): {b['ad']} · {b['oran']:.2f}"
                      + "".join(f"\n   ✔ {bas_buyuk(y)}" for y in b["arti"]) + "".join(f"\n   ✖ {bas_buyuk(y)}" for y in b["eksi"]) for b in bacak) + (
        f"\nToplam oran {o:.0f}. Hesabıma göre tutma ihtimali %{100 * p:.1f} (yaklaşık {1 / p:.0f} denemede 1), İddaa'ya göre %{100 * ip:.1f}."
        "\n" + gercek_olcum(durum))
    if konu and dayanak:
        try:
            u.bildirim_gonder(konu, f"DENEME · Canlı sürpriz: oran {o:.0f}, {1 / p:.0f} denemede 1", metin, oncelik(simdi), "game_die")
        except Exception as h_:
            print(f"Sürpriz bildirimi gönderilemedi: {type(h_).__name__}")
    liste.append(kayit)
    print(f"{simdi:%H:%M} canlı sürpriz ({'telefona' if dayanak else 'sessiz'}): oran {o:.0f}, hesap %{100 * p:.2f}, İddaa %{100 * ip:.2f}: " + " | ".join(
        f"{b['mac']} {b['ad']} {b['oran']:.2f}" for b in bacak))


BESLIK_GUNLUK = 5


def canli_beslik(durum, aday, simdi, konu, alt=4.5, ust=8.0):
    """Kullanıcı isteği (23.12): 5 oranlı kupon. Maç öncesinde hiçbir bahis türü 100 TL'den 87'nin üstüne çıkmıyor (31.390 maç); 22.12
    canlı ölçümünde ise hesabın İddaa'dan 5-10 puan yüksek gördüğü 46 oran 100 TL'den 114 döndürdü (12 maç, kanıt değil). Aynı anda
    oynanan maçlardan (maç başına bir bahis) 2-3 bacaklı, toplam 4.5-8 oranlı, hesaba göre başa başın üstünde, en sık tutacak kupon.
    28.12 21.40: tek bacaklı "kupon" kalktı. Sonuçlanan 8'in 8'i tek maçtı, 1'i tuttu; 4'ü geride olan takımın lehineydi, hiçbiri tutmadı. Tek maçlık 5+ oran
    zaten yüksek oranlı öneri olarak, kendi sınırından geçerse gidiyor."""
    gun, an = f"{simdi:%Y-%m-%d}", simdi.timestamp()
    liste = durum.setdefault("beslik", [])
    bugun = [k for k in liste if k["gun"] == gun]
    if len(bugun) >= BESLIK_GUNLUK or any(an - k["t"] < 20 * 60 for k in bugun):
        return
    dolu = {b["canli"] for k in bugun if k.get("sonuc") is None for b in k["b"]}  # açık kupondaki maça ikinci kupon yok
    yorumlar = durum.get("_yorum") or {}
    yr = lambda x: yorumlar.get((str(x[4].get("i")), x[5].get("st"), x[5].get("sov"), str(x[6]))) or {"arti": [], "eksi": [], "puan": 0, "ters": False}

    def kur(havuz):
        mac, en = {}, None
        for x in sorted(havuz, key=lambda z: -z[0]):
            kid = str(x[4].get("i"))
            if kid not in dolu and len(mac.setdefault(kid, [])) < 4:
                mac[kid].append(x)
        mac = {k: v for k, v in mac.items() if v}
        for r in (2, 3):
            for ms in itertools.combinations(sorted(mac, key=lambda k: -mac[k][0][0])[:9], r):
                for c in itertools.product(*(mac[k] for k in ms)):
                    o, p = math.prod(x[2] for x in c), math.prod(x[1] for x in c)
                    if alt <= o <= ust and (p * o >= 1.03 or all(tablolu_bacak(durum, x) for x in c)) and all((x[5].get("mbc") or x[4].get("mbc") or 1) <= r for x in c) \
                            and (not en or p > en[0]):
                        en = (p, o, c)
        return en
    if sum(k.get("dayanak", True) for k in bugun) >= 2:  # 23.12: telefona günde en çok 2; kullanıcı hepsine para yatırıyordu
        return
    # önce yalnız maç yorumu destekleyen bacaklarla; kurulamazsa hepsiyle, ama o kupon telefona gitmez (kullanıcı isteği 23.12)
    dayanak = True
    en = kur([x for x in aday if dayanakli(yr(x)) or tablolu_bacak(durum, x)])
    if not en:
        if sum(not k.get("dayanak", True) for k in bugun) >= 2:  # sessiz kuponlar günlük hakkı bitirmesin
            return
        dayanak, en = False, kur(aday)
    if not en or not bacaklar_ayni(durum, en[2]):
        return
    p, o, c = en
    ip = math.prod(x[3] for x in c)
    bacak = [{"t": an, "canli": str(e.get("i")), "mpi": str(e.get("mpi") or ""), "mac": f"{e.get('hn')} - {e.get('an')}",
              "st": m.get("st"), "sov": m.get("sov"), "n": n, "ad": bahis_adi(m.get("st"), m.get("sov"), n, e.get("hn"), e.get("an"), h, a),
              "oran": od, "p": round(q, 4), "dk": dk, "skor": [h, a], "sonuc": None} for g, q, od, _, e, m, n, (h, a, dk) in c]
    for b, x in zip(bacak, c):
        b["arti"], b["eksi"] = yr(x)["arti"][:2], yr(x)["eksi"][:1]
    liste.append({"t": an, "gun": gun, "oran": round(o, 2), "p": round(p, 4), "iddaa_p": round(ip, 4), "b": bacak, "sonuc": None,
                  "dayanak": dayanak})
    biten = [k for k in liste if k.get("sonuc") in (True, False) and k.get("dayanak", True)]
    metin = "\n".join(f"• {b['mac']} (dk {b['dk']}, {b['skor'][0]}-{b['skor'][1]}): {b['ad']} · {b['oran']:.2f}"
                      + "".join(f"\n   ✔ {bas_buyuk(y)}" for y in b["arti"]) + "".join(f"\n   ✖ {bas_buyuk(y)}" for y in b["eksi"]) for b in bacak) + (
        f"\nToplam oran {o:.2f}. Hesabıma göre tutma %{100 * p:.0f}, İddaa'ya göre %{100 * ip:.0f}."
        + (f"\nŞimdiye dek telefona giden {len(biten)} canlı 5'likten {sum(k['sonuc'] is True for k in biten)} tuttu." if biten else "")
        + "\n" + gercek_olcum(durum))
    if konu and dayanak:
        try:
            u.bildirim_gonder(konu, f"DENEME · Canlı 5'lik: oran {o:.2f}, tutma %{100 * p:.0f}", metin, oncelik(simdi), "ticket")
        except Exception as h_:
            print(f"Canlı 5'lik bildirimi gönderilemedi: {type(h_).__name__}")
    print(f"{simdi:%H:%M} canlı 5'lik ({'telefona' if dayanak else 'sessiz'}): oran {o:.2f}, hesap %{100 * p:.0f}, İddaa %{100 * ip:.0f}: " + " | ".join(
        f"{b['mac']} dk {b['dk']} {b['ad']} {b['oran']:.2f}" for b in bacak))


def sonuclari_duzelt(durum, biten):
    """Sonuçlanmış bahislerin yeniden kontrolü: bitiş skoru resmî sonuçtan farklıysa ya da "sıradaki gol" kesin kurala uymuyorsa."""
    n = 0
    kup = durum.get("surpriz", []) + durum.get("beslik", [])
    for o in durum.get("oneriler", []) + [b for k in kup for b in k["b"]]:
        if o.get("sonuc") is None or not o.get("son_skor"):
            continue
        sk = biten.get(o["canli"]) or biten.get(o.get("mpi") or "-")
        yeni = [sk[0], sk[1]] if sk else o["son_skor"]
        if o["st"] != 34 and yeni == o["son_skor"]:
            continue
        r = sonuclandir(o, yeni[0], yeni[1], o.get("ilk_gol"))
        if r is not None and bool(r) != o["sonuc"]:
            print(f"Sonuç düzeltildi: {o['mac']}, {o['ad']} · {o['oran']:.2f} ({o['skor'][0]}-{o['skor'][1]} → {yeni[0]}-{yeni[1]}): "
                  f"{'tuttu' if r else 'yattı'} (önce {'tuttu' if o['sonuc'] else 'yattı'} yazıyordu)")
            o["sonuc"], n = bool(r), n + 1
        o["son_skor"] = yeni
    if n:
        for k in kup:
            s_ = [b.get("sonuc") for b in k["b"]]
            k["sonuc"] = False if False in s_ else True if all(x is True for x in s_) else None
    return n


def sonuclari_isle(durum, simdi):
    """Bitmiş maçların önerilerini sonuçlandırır: İddaa'nın canlı sonuç servisi (biten maç) ya da canlı bültenden
    düşmüş, son görüldüğünde 88. dakikayı geçmiş ve 15 dakikadır görünmeyen maç."""
    acik = acik_bahisler(durum)
    defter = durum.get("_defter", {})
    bekleyen = [k for k, v in defter.items() if not v.get("bitti")]
    olcum_acik = any(not m_.get("son") for m_ in durum.get("_olcum", {}).values())
    yakin = any(o.get("sonuc") is not None and o["t"] >= simdi.timestamp() - 36 * 3600 for o in durum.get("oneriler", []))
    if not acik and not bekleyen and not olcum_acik and not yakin:
        return
    biten, finler = {}, {}
    try:
        # gece yarısından sonra liste yeni güne geçiyor: öğlene dek bir önceki günün sonuçları da okunur
        for url in [SKOR] + ([f"{SKOR}&date={simdi - timedelta(days=1):%Y-%m-%d}"] if simdi.hour < 14 else []):
            d = al(url).get("data") or {}
            olay = d.get("events") or []
            olay = olay if isinstance(olay, list) else list(olay.values())
            harita = {str(x.get("eventId")): str(x.get("mapId") or "") for x in olay if isinstance(x, dict)}
            for k, sc in (d.get("sc") or {}).items():
                sk = bitis_oku(sc)
                if sk:
                    finler[str(k)] = finler[harita.get(str(k)) or str(k)] = bitis_sayilari(sc)
                    biten[str(k)] = sk
                    if harita.get(str(k)):
                        biten[harita[str(k)]] = sk
    except Exception as h:
        print(f"Canlı sonuç servisi okunamadı: {type(h).__name__}")
    for kid, s_ in durum.get("son_skor", {}).items():
        # 27.12: servis bazı maçlara devre arasında "bitti" diyor (gençlik ve küçük ligler); az önce canlı gördüğümüz maç bitmiş sayılmaz
        if s_[2] < 88 and simdi.timestamp() - s_[3] < 600:
            biten.pop(kid, None)
            biten.pop(s_[4] or "-", None)
    for kid, dv_ in defter.items():  # bitişteki kesin korner ve kart sayıları maç defterine
        f_ = finler.get(kid) or finler.get(dv_.get("mpi") or "-")
        if f_ and (dv_.get("dk") or 0) >= 60:
            dv_["fin"] = f_
    for kid, dv_ in defter.items():  # servis, gözümüzle gördüğümüz skorla çelişiyorsa ona uyulmaz
        for no in {kid, dv_.get("mpi") or kid}:
            if no in biten:
                yeni_ = makul_sonuc(biten[no], dv_)
                if yeni_:
                    biten[no] = yeni_
                else:
                    del biten[no]
    son = durum.get("son_skor", {})
    for kid in bekleyen:
        v = defter[kid]
        if kid in biten or (v.get("dk", 0) >= 88 and simdi.timestamp() - v.get("st", 0) > 15 * 60) \
                or simdi.timestamp() - v.get("st", 0) > 3 * 3600:
            defter_bitir(defter, kid, simdi)
    olcum_sonuclandir(durum, biten, son, simdi)
    sonuclari_duzelt(durum, biten)
    for o in acik:
        sk = biten.get(o["canli"]) or biten.get(o.get("mpi") or "-")
        if not sk:
            s_ = son.get(o["canli"])
            if s_ and s_[2] >= 88 and simdi.timestamp() - s_[3] > 15 * 60:
                sk = (s_[0], s_[1])
        if sk:
            h, a = sk[0], sk[1]
            ilk = o.get("ilk_gol")
            r = sonuclandir(o, h, a, ilk)
            if r is not None:
                o["sonuc"] = bool(r)
                o["son_skor"] = [h, a]
    for k in durum.get("surpriz", []) + durum.get("beslik", []):
        if k.get("sonuc") is None:
            s_ = [b.get("sonuc") for b in k["b"]]
            k["sonuc"] = False if False in s_ else True if all(x is True for x in s_) else None


def kaydet(durum, simdi):
    """Durum (öneriler, karne) ve maç defteri ayrı dosyalara; defter 400 gün tutulur, profil kupon uygulaması için."""
    sinir = simdi.timestamp() - 400 * 86400
    defter = {k: v for k, v in durum.get("_defter", {}).items() if v.get("t", 0) >= sinir}
    for v in defter.values():
        if v.get("tam") and v.get("t", 0) < simdi.timestamp() - 60 * 86400:
            v["tam"], v["tamk"] = {}, 1  # ayrıntısı kalıcı arşivde
    durum["_defter"] = defter
    olc_ = {k: v for k, v in durum.get("_olcum", {}).items() if v.get("t", 0) >= simdi.timestamp() - (60 if v.get("son") else 3) * 86400}
    durum["_olcum"] = olc_
    OLCUM.write_text(json.dumps(olc_, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    DEFTER.write_text(json.dumps(defter, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    PROFIL.write_text(json.dumps(durum.get("_profil") or {}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    DOSYA.write_text(json.dumps({k: v for k, v in durum.items() if not k.startswith("_")}, ensure_ascii=False),
                     encoding="utf-8")


def yeni_surum_var():
    """Depodaki canli.py değiştiyse nöbet düzgünce biter; oran nöbeti birkaç dakika içinde yenisini başlatır."""
    try:
        with urllib.request.urlopen(f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', '')}/main/canli.py", timeout=20) as r:
            ham = r.read()
        if ham == Path(__file__).read_bytes():
            return False
        compile(ham, "canli.py", "exec")  # bozuk dosya için nöbet bırakılmaz
        return True
    except Exception:
        return False


def yatma_nedeni(o, mac):
    """Kullanıcı isteği (30.12 16.05): "son gönderdiklerin neden tutmadı bak". Yatan önerinin sonuç mesajına tek satır: bahsi hangi dakikada kimin golü bozdu, ya da
    beklenen gol gelmedi. Goller maçın defterinden; bitiş skoruyla uyuşmuyorsa boş döner, uydurulmaz."""
    g = sorted(((x[0], x[2]) for x in (mac or {}).get("o") or [] if x[1] == "g"), key=lambda x: x[0])
    son, (h, a) = o.get("son_skor"), o["skor"]
    if o.get("sonuc") is not False or not son or [sum(y == i for _, y in g) for i in (0, 1)] != list(son):
        return ""
    sonra = g[h + a:]
    if [sum(y == i for _, y in g[:h + a]) for i in (0, 1)] != [h, a]:
        return ""
    kim = lambda y: mac.get("dep" if y else "ev") or ("deplasman" if y else "ev sahibi")
    if str(o["st"]) == "34":
        tutar = (lambda H, A: H + A == h + a) if str(o["n"]) == "Olmaz" else None
    else:
        tutar = kosul(int(o["st"]), o.get("sov") or None, o["n"], h, a)
    if not tutar:
        return ""
    skor, iyi = [h, a], bool(tutar(h, a))
    ilk = iyi
    bozan = None
    for dk, y in sonra:
        skor[y] += 1
        yeni = bool(tutar(*skor))
        if iyi and not yeni:
            bozan = (dk, y)
        iyi = yeni
    if iyi:
        return ""
    if bozan:
        return f"Neden: {bozan[0]}. dakikaya kadar tutuyordu, {kim(bozan[1])} golü bozdu."
    return "" if ilk else "Neden: beklenen gol gelmedi." if not sonra else "Neden: gereken skor çıkmadı."


def sonuc_bildir(durum, simdi, konu):
    """Kullanıcı isteği (29.12 20.57): telefona giden her canlı önerinin sonucu maç bitince yazılır, tutan da yatan da. "sb": bildirilen sonuç; sonradan
    düzelirse düzeltme gider. İlk çalıştırmada eskiler sessizce işaretlenir. Aynı turda bitenler sekme başına tek mesajda toplanır."""
    kup = [(ad_, k) for ad_, b_ in (("Canlı 5'lik", "beslik"), ("Canlı sürpriz", "surpriz")) for k in durum.get(b_, []) if k.get("dayanak", True)]
    hepsi = [(None, o) for o in durum.get("oneriler", []) if o.get("bildirildi")] + kup
    if not durum.get("sonuc_bil"):
        for _, o in hepsi:
            if o.get("sonuc") in (True, False):
                o["sb"] = o["sonuc"]
        durum["sonuc_bil"] = simdi.timestamp()
        return 0
    if not konu:
        return 0
    yeni = [(ad_, o) for ad_, o in hepsi if o.get("sonuc") in (True, False) and o.get("sb") is not o["sonuc"] and o["t"] >= simdi.timestamp() - 30 * 3600]
    n = 0
    for dusuk in (True, False):
        v = [(ad_, o) for ad_, o in yeni if (o["oran"] < 3.0) == dusuk]
        if not v:
            continue

        def neden_(o):
            try:
                return yatma_nedeni(o, (durum.get("_defter") or {}).get(str(o.get("canli"))))
            except Exception as h_:
                print(f"Yatma nedeni yazılamadı: {type(h_).__name__}")
                return ""

        def satir(ad_, o):
            duz = "Düzeltme: " if "sb" in o else ""
            if ad_:
                return f"{duz}{'✅ tuttu' if o['sonuc'] else '❌ yattı'}: {ad_}, oran {o['oran']:.2f}\n" + "\n".join(
                    f"  {({True: '✅', False: '❌'}).get(b.get('sonuc'), '⏳')} {b['mac']}: {b['ad']} · {b['oran']:.2f}" for b in o["b"])
            sk = f", maç {o['son_skor'][0]}-{o['son_skor'][1]} bitti" if o.get("son_skor") else ""
            return f"{duz}{'✅ tuttu' if o['sonuc'] else '❌ yattı'}: {o['mac']}\n  {o['ad']} · {o['oran']:.2f} ({o['dk']}. dakikada {o['skor'][0]}-{o['skor'][1]} iken{sk})" + (f"\n  {nd}" if (nd := neden_(o)) else "")
        gun = f"{simdi:%Y-%m-%d}"
        bg = [o for _, o in hepsi if o.get("gun") == gun and (o["oran"] < 3.0) == dusuk and o.get("sonuc") in (True, False)]
        # 30.12 00.46 (kullanıcı): 14 sonucun son ikisi "ve 2 öneri daha" diye kesilmişti; şimdi hepsi yazılır, uzun liste 10'arlık mesajlara bölünür
        parca = [v[i:i + 10] for i in range(0, len(v), 10)]
        ozet_ = ""
        if bg:
            ozet_ = (f"\n\nBugün bu sekmede: {len(bg)} sonuç, {sum(o['sonuc'] for o in bg)} tuttu; her birine 100 TL konsa ortalama "
                      f"{100 * sum(o['oran'] * o['sonuc'] for o in bg) / len(bg):.0f} TL dönerdi.")
        o, giden = v[0][1], 0
        baslik = (f"{'Tuttu ✅' if o['sonuc'] else 'Yattı ❌'} {o['oran']:.2f} · {v[0][0] or o['mac']}" if len(v) == 1
                  else f"Sonuçlar: {len(v)} öneri, {sum(x['sonuc'] for _, x in v)} tuttu, {sum(not x['sonuc'] for _, x in v)} yattı")
        for i, p_ in enumerate(parca):
            try:
                u.bildirim_gonder(dusuk_konu(konu) if dusuk else konu, baslik + (f" ({i + 1}/{len(parca)})" if len(parca) > 1 else ""),
                                  "\n".join(satir(*x) for x in p_) + (ozet_ if p_ is parca[-1] else ""), min(3, oncelik(simdi)), "checkered_flag")
            except Exception as h_:
                print(f"Sonuç bildirimi gönderilemedi: {type(h_).__name__}")
                break  # işaretlenmez, sonraki turda yeniden denenir
            giden += len(p_)
            for _, o in p_:
                o["sb"] = o["sonuc"]
        n += giden
        if giden < len(v):
            continue
        print(f"{simdi:%H:%M} sonuç bildirimi ({'düşük' if dusuk else 'yüksek'}): {len(v)} öneri, {sum(x['sonuc'] for _, x in v)} tuttu")
    return n


def gunluk_ozet(durum, simdi, konu):
    """Kullanıcı isteği (23.12): gün boyu bildirim yerine gece tek özet; düşük oranlılar özette yok. 01.15'ten sonra (sonuçlanmayan
    kaldıysa en geç 02.45'te) bir önceki günün yüksek oranlı önerileri, canlı 5'likleri ve sürprizleri sonuçlarıyla."""
    if (simdi.hour, simdi.minute) < (1, 15):
        return False
    gun = f"{simdi - timedelta(days=1):%Y-%m-%d}"
    if durum.get("dusuk_gun") != gun and ((simdi.hour, simdi.minute) >= (2, 45) or all(o.get("sonuc") is not None for o in durum.get("oneriler", [])
                                                                                       if o.get("gun") == gun and o.get("bildirildi") and o["oran"] < 3.0)):
        durum["dusuk_gun"] = gun
        dusuk_mesaj(durum, simdi, konu, gun)
    if not durum.get("ozet_gun"):  # ilk kurulum: geçmiş gün için özet atılmaz
        durum["ozet_gun"] = gun
        return False
    if durum["ozet_gun"] >= gun:
        return False
    # yalnız telefona gidenler: 27.12 özeti gönderilmeyen üç öneriyi de saymıştı (13 öneri 2 tuttu yazdı; giden 10, tutan 1)
    yk = [o for o in durum.get("oneriler", []) if o.get("gun") == gun and o["oran"] >= 3.0 and o.get("bildirildi")]
    kup = {a_: [k for k in durum.get(b_, []) if k.get("gun") == gun and k.get("dayanak", True)] for a_, b_ in (("Canlı 5'lik", "beslik"), ("Canlı sürpriz", "surpriz"))}
    if any(x.get("sonuc") is None for x in yk + kup["Canlı 5'lik"] + kup["Canlı sürpriz"]) and (simdi.hour, simdi.minute) < (2, 45):
        return False
    if not yk and not any(kup.values()):
        durum["ozet_gun"] = gun
        return False
    tut = lambda v: sum(x.get("sonuc") is True for x in v)
    satir = []
    if yk:
        satir.append(f"3.00 ve üstü: {len(yk)} öneri ({len({o.get('canli') for o in yk})} ayrı maç), {tut(yk)} tuttu; hesap {sum(o['p'] for o in yk):.1f} bekliyordu.")
        satir += [ozet_satiri(o) for o in sorted(yk, key=lambda o: (o.get("sonuc") is not True, -o["oran"]))[:8]]
        if len(yk) > 8:
            satir.append(f"… ve {len(yk) - 8} öneri daha (sayfada)")
    satir += [f"{a_}: {len(v)} kupon, {tut(v)} tuttu" + (f" (oranı {', '.join(f'{k_:.2f}' for k_ in [k['oran'] for k in v if k.get('sonuc')])})" if tut(v) else "") + "."
              for a_, v in kup.items() if v]
    hep = [o for o in durum.get("oneriler", []) if o.get("sonuc") in (True, False) and o["oran"] >= 3.0 and o.get("bildirildi")]
    if hep:
        satir.append(f"Başından beri 3.00 üstü: {len(hep)} öneri ({len({(o.get('gun'), o.get('canli')) for o in hep})} maç), {tut(hep)} tuttu, hesap "
                     f"{sum(o['p'] for o in hep):.1f} bekliyordu. Bu bir karne, oyna çağrısı değil.")
    if konu:
        try:
            u.bildirim_gonder(konu, f"Günün özeti: {len(yk) + sum(map(len, kup.values()))} öneri, {tut(yk) + sum(map(tut, kup.values()))} tuttu",
                              "\n".join(satir), 3, "bar_chart")
        except Exception as h_:
            print(f"Günlük özet gönderilemedi: {type(h_).__name__}")
            return False
    durum["ozet_gun"] = gun
    print(f"{simdi:%H:%M} günlük özet ({gun}): " + " | ".join(satir))
    return True


def main():
    KLASOR.mkdir(parents=True, exist_ok=True)
    try:
        durum = json.loads(DOSYA.read_text(encoding="utf-8"))
    except Exception:
        durum = {}
    try:
        durum["_defter"] = json.loads(DEFTER.read_text(encoding="utf-8"))
    except Exception:
        durum["_defter"] = {}
    try:
        durum["_olcum"] = json.loads(OLCUM.read_text(encoding="utf-8"))
    except Exception:
        durum["_olcum"] = {}
    try:
        bakis_doldur(durum, datetime.now(TR))
        durum["turler"], durum["kk"] = tur_ogren(durum), kk_ozet(durum)
        print("Korner ve kart kaydı: " + str(durum["kk"]))
        print("Kayıttan seçilen sınırlar: " + str(durum["sinir"]) + "; denenenler [sınır, maç, tutan, 100 TL'den]: " + str(durum["sinir_kayit"]))
        print("Yeni izlenen bahisler: " + ("; ".join(f"{a_}: {x['mac']} maçta {x['tuttu']} (İddaa {x['iddaa']}), 100 TL'den {x['don']}{', AÇIK' if x['acik'] else ''}" for a_, x in durum["turler"].items()) or "kayıt yok"))
    except Exception as h_:
        print(f"Yeni bahislerin karnesi kurulamadı: {type(h_).__name__}: {str(h_)[:80]}")
    try:
        kayit_onar(durum)
    except Exception as h_:
        print(f"Eski kayıt onarımı yapılamadı: {type(h_).__name__}: {str(h_)[:80]}")
    print("Veri kaynağı anahtarları: " + ", ".join(f"{a_} {'var' if os.environ.get(k_, '').strip() else 'YOK'}" for a_, k_ in (
        ("BSD", "BSD_ANAHTAR"), ("PitchAPI", "PITCH_ANAHTAR"), ("API-Football", "APIF_ANAHTAR"), ("Highlightly", "RAPIDAPI_ANAHTAR"))) + ("; SStats kişisel anahtarla" if os.environ.get("SSTATS_ANAHTAR", "").strip() else "; SStats anahtarsız") + f"; API-Football ligleri [ad, sorulan, şutu gelen]: {list((durum.get('af_lig') or {}).values())}; Highlightly ligleri [sorulan, şutu gelen]: {durum.get('hl_lig') or {}}, bugünkü istek {((durum.get('hak') or {}).get('hl') or {}).get('n', 0)}")
    try:
        print(f"Kart bilgisi sonradan öğrenilen ölçüm anı: {kart_geri(durum)}")
    except Exception as h_:
        print(f"Eski ölçümlere kart bilgisi işlenemedi: {type(h_).__name__}: {str(h_)[:80]}")
    try:
        olcum_cevir(durum)
        print(f"Gücü şimdiki yönteme çevrilen ölçüm anı: {pay_cevir(durum)}")
    except Exception as h_:
        print(f"Eski ölçümler çevrilemedi: {type(h_).__name__}: {str(h_)[:80]}")
    durum["_profil"] = profil_kur(durum["_defter"])
    try:
        print("Öğrenilen canlı eşikler: " + "; ".join(f"{k_} oran: {'eşik %.2f' % v_['esik'] if v_['esik'] else 'KAPALI'} ({v_['mac']} maçta {v_['tuttu']} tuttu, "
              f"İddaa {v_['iddaa']}, 100 TL'den {v_['don']})" for k_, v_ in esik_ogren(durum).items()))
        g_, t_ = guven_ogren(durum), tablo_ogren(durum)
        kt_ = tablo_karne(durum)
        print(f"Yeni seçici: {'kendi tablosu' if t_['T'] else 'ilk tablo'} ({t_['mac']} maç), {'açık' if tablo_acik(durum) else 'DURDU'}; {kt_[0]} sonuçta {kt_[1]} tuttu, gereken {kt_[2]:.1f}; "
              f"eski kural {'açık' if fark_acik(durum) else 'sessiz'}: {sum(o.get('sonuc') is not None for o in durum.get('fark_sessiz', []))} sonuçta {sum(o.get('sonuc') is True for o in durum.get('fark_sessiz', []))} tuttu; ihtimali %{100 * TABLO_TELEFON:.0f} altı (telefona gitmeyen): "
              f"{'orta oran tek başına AÇIK, ' if orta_tek_acik(durum) else ''}{'' if orta_oran_acik(durum) else 'yükseltme DURDU, '}{sum(o.get('sonuc') is not None for o in durum.get('risk_sessiz', []))} sonuçta {sum(o.get('sonuc') is True for o in durum.get('risk_sessiz', []))} tuttu")
        print(f"Hesabın İddaa'dan ayrıldığı farkın doğru çıkan payı: {g_['ham']} ± {g_['sapma']} ({g_['mac']} maç), kullanılan {g_['w']}; türler [kullanılan, ham, sapma, maç] {g_['tur']}; {giden_karne(durum, True)} {giden_karne(durum, False)}")
        print("Düşük oran aileleri: " + "; ".join(f"{a_}: {'AÇIK' if x['acik'] else 'kapalı'} ({x['mac']} maçta {x['tuttu']} tuttu, İddaa {x['iddaa']}, "
              f"100 TL'den {x['don']})" for a_, x in dusuk_ogren(durum).items())
              + f"; öğrenilen eşik {durum['dusuk']['esik']} (" + ", ".join(f"{e_:.2f}: {n_} maç, {d_}" for e_, n_, d_ in durum["dusuk"]["dilim"]) + ")"
              + "; işaretler (maç, tutan, 100 TL'den, İddaa'nın beklediği): " + str(durum["dusuk"]["isaret"]) + f"; kararda sayılan: {', '.join(sayilan_isaretler(durum))}")
        dusuk_mesaj(durum, datetime.now(TR), os.environ.get("NTFY_KONU", "").strip())
    except Exception as h:
        print(f"Eşik öğrenilemedi: {type(h).__name__}: {str(h)[:100]}")
    pr_ = durum["_profil"]
    print(f"Maç defteri: {len(durum['_defter'])} maç kayıtlı, başından sonuna izlenen ve gücü bilinen {pr_['mac']}; "
          f"profili olan takım (5+ maç) {sum(1 for x in pr_['takim'].values() if x['mac'] >= 5)}; gollerin dilim payları "
          f"(0-15…75-90+): {', '.join(f'%{100 * x:.0f}' for x in pr_['pay'])}")
    ozet_konu = os.environ.get("NTFY_KONU", "").strip()
    konu = ozet_konu if u.ANLIK_BILDIRIM else ""
    sure = float(os.environ.get("CANLI_SURE", "50")) * 60  # 23.12: 280'di; sayfa ancak tur bitince güncellendiğinden sonuçlar saatlerce eski kalıyordu
    bas = time.time()
    son_on = son_sonuc = 0.0
    turlar = 0
    kd_ = arsiv.guvenli("açılış", arsiv.Defter, KLASOR, "canli")
    _SPK["D"] = dunya.oku(DUNYA)
    while time.time() - bas < sure:
        simdi, tur_bas = datetime.now(TR), time.time()
        durum["_canli"] = None
        try:
            if time.time() - son_on > 600:
                try:
                    on_mac_topla(durum, simdi)
                except Exception as h:  # bülten bir an gelmezse canlı takip durmasın; eldeki maç önü oranlarıyla sürer
                    print(f"{simdi:%H:%M} maç önü bülteni alınamadı: {type(h).__name__}")
                son_on = time.time()
            n_canli = dongu(durum, simdi, konu)  # 27.12 (kullanıcı: "mantıklıysa günün her anı canlı oran verebilir"): saat sınırı yok; gece sessiz (oncelik)
            sst_bitis(durum, simdi)
            if time.time() - son_sonuc > 300:
                sonuclari_isle(durum, simdi)
                olcum_karne(durum)
                esik_ogren(durum)
                dusuk_ogren(durum)
                guven_ogren(durum)
                tablo_ogren(durum)
                durum["turler"], durum["kk"] = tur_ogren(durum), kk_ozet(durum)
                son_sonuc = time.time()
                try:
                    sonuc_bildir(durum, simdi, ozet_konu)
                except Exception as h:  # sonuç yazısı yüzünden tur düşmesin
                    print(f"{simdi:%H:%M} sonuç bildirimi yapılamadı: {type(h).__name__}: {str(h)[:80]}")
                gunluk_ozet(durum, simdi, ozet_konu)
        except Exception as h:
            print(f"{simdi:%H:%M} tur hatası: {type(h).__name__}: {str(h)[:120]}")
            n_canli = 0
        sinir = simdi.timestamp() - 3 * 86400
        # sonuçlanan öneri 400 gün kalır (22.12'ye dek 3 günde siliniyordu, karne her 3 günde sıfırlanıyordu)
        durum["oneriler"] = [o for o in durum.get("oneriler", []) if o["t"] >= (sinir if o.get("sonuc") is None else
                                                                                simdi.timestamp() - 400 * 86400)]
        durum["pz_sessiz"] = [o for o in durum.get("pz_sessiz", []) if o["t"] >= (sinir if o.get("sonuc") is None else simdi.timestamp() - 120 * 86400)]
        for ad_ in ("taraf_sessiz", "fark_sessiz", "tablo_sessiz", "risk_sessiz"):
            durum[ad_] = [o for o in durum.get(ad_, []) if o["t"] >= (sinir if o.get("sonuc") is None else simdi.timestamp() - 120 * 86400)]
        durum["ic_sessiz"] = [o for o in durum.get("ic_sessiz", []) if o["t"] >= (sinir if o.get("sonuc") is None else simdi.timestamp() - 120 * 86400)]
        durum["kadro_g"] = {a_: v for a_, v in durum.get("kadro_g", {}).items() if v and v[-1][2] >= simdi.timestamp() - 120 * 86400}
        durum["surpriz"] = [k for k in durum.get("surpriz", []) if k["t"] >= simdi.timestamp() - 400 * 86400]
        durum["beslik"] = [k for k in durum.get("beslik", []) if k["t"] >= simdi.timestamp() - 400 * 86400]
        durum["son_skor"] = {k: v for k, v in durum.get("son_skor", {}).items() if v[3] >= sinir}
        durum["gonderilen"] = {k: v for k, v in durum.get("gonderilen", {}).items() if v >= sinir}
        karne(durum)
        durum["son_tur"] = simdi.timestamp()
        kaydet(durum, simdi)
        if konu is not None:
            arsiv.guvenli("dünya defteri", dunya_tur, 20)
            if turlar % 5 == 0:
                arsiv.guvenli("dünya defteri", dunya.yaz, DUNYA, _SPK["D"], time.time())
        turlar += 1
        if turlar % 30 == 0:
            durum["_profil"] = profil_kur(durum["_defter"])
        if turlar == 1 or turlar % 15 == 0:
            on_ = durum.get("on", {})
            print(f"{simdi:%H:%M} tur {turlar}: canlı maç {n_canli}, maç öncesi gücü bilinen {len(on_)} maç, "
                  f"bugünkü öneri {sum(1 for o in durum.get('oneriler', []) if o.get('gun') == f'{simdi:%Y-%m-%d}')}; "
                  + ", ".join(f"{a_} {n_}" for a_, n_ in (durum.get("_sayac") or {}).items() if n_))
        if os.environ.get("GITHUB_REPOSITORY") and turlar % 10 == 0 and yeni_surum_var():
            print(f"{simdi:%H:%M} yeni sürüm yayınlanmış: nöbet yenisine devrediliyor")
            break
        if kd_ and durum["_canli"] is not None:  # liste okunamadıysa bu tur atlanır (maçlar "bitti" sanılmasın)
            t_ = time.time()
            arsiv.guvenli("canlı", arsiv.canli_tur, kd_, durum["_canli"], al, SITE, ISTAT, t_, lambda: time.time() - t_ > 30)
            arsiv.guvenli("canlı", arsiv.sut_yaz, kd_, durum.get("_sutlar") or {}, t_)
            arsiv.guvenli("canlı", arsiv.tam_yaz, kd_, durum.get("_tam") or {}, durum.pop("_tam_son", None) or {}, t_)
            if turlar % 3 == 1:
                arsiv.guvenli("canlı", kd_.bosalt, time.time())
        yakin = any(simdi.timestamp() - 300 <= v.get("d", 0) <= simdi.timestamp() + 5400 for v in durum.get("on", {}).values())
        time.sleep(max(8, 60 - (time.time() - tur_bas)) if (n_canli or yakin) else 300)  # maç çokken de dakikada bir tur
    if kd_:
        arsiv.guvenli("canlı", kd_.bosalt, time.time())
        durum["ham"] = {"gun": f"{datetime.now(TR):%Y-%m-%d}", **(arsiv.guvenli("sayım", kd_.sayim, time.time()) or {})}
        print(f"Kayıt defteri (canlı): bugün {durum['ham'].get('mac')} maç, {durum['ham'].get('satir')} satır, {durum['ham'].get('oran')} oran")
    sonuclari_isle(durum, datetime.now(TR))
    k = karne(durum)
    olcum_karne(durum)
    kaydet(durum, datetime.now(TR))
    ok_ = durum.get("olcum_karne") or {}
    if ok_:
        yaz = lambda s_: " | ".join(f"{a_}: {y[0]} oran {y[5]} maç, tuttu {y[1]}, İddaa {y[2]}, hesap {y[3]}, 100 TL'den "
                                    f"{100 * y[4] / y[0]:.0f}" for a_, y in s_.items())
        print(f"Canlı ölçüm: {ok_['mac']} maç; hesabımın farkına verilmesi gereken ağırlık {ok_['agirlik']}, yarı ağırlıkla kazanç z {ok_['z']:+.1f}")
        print("Canlı ölçüm, farka göre: " + yaz(ok_["fark"]))
        print("Canlı ölçüm, türe göre: " + yaz(ok_["tur"]))
        if ok_.get("baski"):
            print("Canlı ölçüm, favorinin baskısına göre: " + yaz(ok_["baski"]))
    df_ = durum["_defter"]
    print(f"Maç defteri bu nöbette: {sum(1 for v in df_.values() if v.get('st', 0) >= bas)} maç izlendi, "
          f"{sum(len(v['o']) for v in df_.values() if v.get('st', 0) >= bas)} olay (gol/korner/kart) yazıldı, "
          f"{sum(1 for v in df_.values() if v.get('bitti') and v.get('baski') and v.get('st', 0) >= bas)} maçın dakika dakika baskısı alındı")
    arsiv.guvenli("dünya defteri", dunya.yaz, DUNYA, _SPK["D"], time.time())
    print("Dünya defteri: " + str(arsiv.guvenli("dünya defteri", dunya.ozet, _SPK["D"])) + f"; SportScore bugünkü istek {_SPK['n']}")
    print(f"Canlı nöbet bitti: {turlar} tur, bugünkü öneri "
          f"{sum(1 for o in durum.get('oneriler', []) if o.get('gun') == f'{datetime.now(TR):%Y-%m-%d}')}; karne: "
          + f"{durum.get('karne_mac', 0)} ayrı maç; " + "; ".join(f"{a}: {n} sonuçlanan, {t} tuttu (hesap {e:.1f} bekliyordu), 100 TL'den {100 * d / n:.0f}"
                      for a, (n, t, e, d) in k.items() if n) )


def kadro_dene():
    """Elle sınama: bugünkü Türkiye Kupası maçlarında ilk 11 ve as kadro karşılaştırması (hiçbir şey göndermez, kaydetmez)."""
    durum = {}
    mac = []

    def gez(o):
        if isinstance(o, dict) and o.get("homeTeam") and o.get("eventId"):
            mac.append(o)
        elif isinstance(o, (dict, list)):
            for y in (o.values() if isinstance(o, dict) else o):
                gez(y)
    gez(al(SKOR))
    for o in mac:
        if o.get("ci") != 1983:  # İddaa'nın Türkiye Kupası numarası (24.12.2026)
            continue
        ad = (o["homeTeam"], o["awayTeam"])
        for t in ad:
            try:
                a_ = as_kadro(durum, t, "Türkiye Kupası")
                print(t, "->", "ESPN'de yok" if not a_ else f"{a_['mac']} maç, as 11: " + ", ".join(f"{k[0]} {n_} (no {no})" for k, n_, no in a_["ilk"][:11]))
            except Exception as h_:
                print(t, "hata", type(h_).__name__, str(h_)[:120])
        kd = kadro_oku(str(o["eventId"]), None)
        if kd:
            as_kadro_isle(durum, kd, ad, "Türkiye Kupası")
            print("  ", " - ".join(ad), [(k.get("espn"), k.get("bilinen"), k["pay"], yedek_agirlikli(k)) for k in kd], kadro_yazisi(kd, *ad))
            for k, t in zip(kd, ad):
                print("    ", t, k["ilk"])
        else:
            print("  ", " - ".join(ad), "ilk 11 yok")


if __name__ == "__main__":
    if sys.argv[1:] == ["kadro-dene"]:
        kadro_dene()
    else:
        main()
