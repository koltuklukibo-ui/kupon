# Kod haritası (önce bunu oku; dosyaları baştan okuma, işlev adını `grep -n "^def ad"` ile bul)

## Dosyalar
- `KuponUygulamasi.pyw` (~20.900 satır): maç önü hesap, kuponlar, sayfa. `canli.py` içinden `u.` diye çağrılır.
- `canli.py` (~5.350): canlı nöbet. `takim.py`: gecelik takım dosyaları. `nobet.py`: oran nöbeti. `dunya.py`: dünya canlı kaydı. `arsiv.py`: günlük arşiv. `yayinla.py`: site.
- `.github/workflows`: kupon (site), canli (50 dk'lık nöbet), nobet, takim (05:17), arsiv, pitch, dene (elle, yalnız okur).
- `arac/`: aktar.py (kayıt), ham_aktar.py (dakikalık oran), arsiv_aktar.py, canli_sina.py (kuru çalışma). Çıktı şifreli.

## canli.py ana işlevleri
- Hesap: `dagilim`, `ihtimal`, `kosul`, `tempo_carpani`, `sut_carpani`, `piyasa_guc`
- Döngü: `dongu` (seçim, süzgeçler, bildirim); `hala_ayni`, `oran_sicradi`, `skor_eski`, `spk_gol` (yazılmamış gol)
- **3.00 altı seçici:** `tablo_ogren` → `tablo_ihtimali` → `tablo_sec` (eşik TABLO_ESIK .83, oran 1.40-3.00, dk 20-86); `tablo_acik` (kendini durdurur), `tablo_nedeni` (metin), `secici_ayir` (eski kural sessiz), `fark_acik`, `taraf_olc`
- 3.00 üstü: `yuksek_esik`, `esik_ogren`. Kupon: `canli_beslik`, `canli_surpriz`
- Sonuç: `sonuclandir`, `sonuclari_isle`, `sonuc_bildir` (10'arlık mesaj). Gece 01-09 sessiz: `oncelik`
- Ölçüm: `olcum_yaz`, `guven_ogren`, `olcum_karne`; durum anahtarları: oneriler, tablo, tablo_sessiz, fark_sessiz, taraf_sessiz, pz_sessiz, ic_sessiz
- Kaynaklar: SportScore (`spk_*`), SStats (`sst_*`), BSD (`bsd_*`), Highlightly (`hl_*`), ESPN (`espn_*`)

## KuponUygulamasi.pyw önemli yerler
- `stat_modeli`, `kart_modeli`, `gecen_sezon_isle/yukle` (geçen sezon %30, kart %40), `takim_sekmesi`, `canli_html`, `bildirim_gonder`

## Bilinenler (yeniden araştırma)
- İddaa canlı payı %21-26. Hesap-İddaa farkının yalnız türsel kısmı (skor+dakika+tür) doğru; maça özel kısım değersiz.
- Elenenler: yabancı canlı oran, şut/baskı/değişiklik uyarıları, son dakika oran hareketi, küçük ligde geri dönüş, "17+ şut" tipi bahisler, takım gücü kaynağı değiştirme.
- Tutma ihtimali %50+: %66 tuttu; altı: %40 (başlıkta Sağlam / Riskli).

## 30.12 ek
- `en_saglam_sec / en_saglam_sekmesi` (KuponUygulamasi.pyw): "En sağlam" sekmesi, maç başına en olası bahis, karnesi `iddaa_kayit.json`dan.
- `TABLO_TELEFON` (canli.py): 3.00 altında telefona gidecek en az ihtimal (.55); altı `durum["risk_sessiz"]`.
- `saglam.py`: bütün dünya liglerinde maç başına en olası bahis. `nobet.py: saglam_isle` 15 dakikada bir doldurur (`durum["saglam"]`), sayfada "En sağlam" sekmesi gösterir. Kural oran ≥1.25, ihtimal ≥.58, çarpım ≥.86; ihtimal Pinnacle'dan üs yöntemiyle.
- `yedek_fikstur` (KuponUygulamasi.pyw): kaynağın oran dosyası olmayan ligler (Portekiz, Belçika) için program aynı kaynaktan, oran Pinnacle tahtasından.
- Maç öncesi hiçbir pazarda ihtimal x oran 0.93'ü geçmiyor (8.943 bahis + 16.211 türev bahis); toplu özel bahisler ("haftanın 10 maçı") ortalama 60.

## 30.12 öğle ek
- **Her orana tek maç** (saglam.py: tek_aday, tek_isle, tek_bolumu; durum["tek"]): 5 oran basamağı (1.60'tan başlar), basamak başına günde en çok 3, yalnız MBS 1, değer .84-1.10. "En sağlam" sekmesinin başında, kendi karnesi var. Test t70.
- Dengeli kupon (2.5-3.5) ve ikincisi: aynı oranda tek maç daha sık tutuyorsa kupon o olur (tek_ya_da).
- Neden: 447 maçta 2.5 orana 1/2/3/4 maçla hesaplanan dönüş 88/80/71/63; 5 orana 1-5 maçla 83/78/71/64/57. Tahmin değil, maç sayısı geri dönüşü düşürüyor.
- **Spor Toto** denendi, konmadı: 38 haftanın gerçek ikramiyeleri. Ortalama kolon devirsiz haftada .70, devirlide .85 (en yüksek .99); en değerli 50 kolonda ikramiye ihtimali haftada %1.3; geçmişte ilk 100 bin değerli kolon hesapta 1.62, gerçekte .19. 66.935 TL üstü ikramiyeden %20 kesinti de var.
- "Önde olan kazanır, ama kalanda rakip güçlü" (kullanıcı 30.12): kesilmez. Telefon listesinde 24'te 18; benzer 61'de 40 (beklenen %55). 14.000 devre arasında model %59.0 / gerçek %60.2: fiyat bunu zaten içeriyor.
- **En az 1.60 bacak** (kullanıcı 30.12; BACAK_ALT, yedek 1.40): toplamı 2.5+ olan bütün kuponlar, Günün tek kuponu, karma, kombine (artık 3-4 maç), nöbet kuponları. Az kayıplı ve Rahat dışında.
- **Takım simülasyonu denendi, eklenmedi** (is/sim): 86 bin maçla öğrenip 28.839 maçta sınandı. Stil verisi (şut, isabet, korner, devre golleri, öndeyken/gerideyken) orana eklenince hata payı %0.04 iyileşiyor (gürültü).
  Oransız takım simülasyonu orandan 15+ puan iyimserken %48 diyor, gerçek %28 (oran %29): ayrıştıkları yerde oran haklı.
- **Canlıda alt sınır 1.60 denendi**: aynı son maçlarda 1.40 sınırı 60'ta 40 (dönüş 97), 1.60 sınırı 33'te 17 (85). 1.40 kaldı; kullanıcı isterse değişir.
- **Yatanlar incelendi (30.12 16.05)**: Newroz-Al Mosul KG Yok 1.46 (69. dk, 0-1, 90'da bozuldu) ve Buriram-BG Pathum X 1.49 (78. dk, 0-0, 86-89'da bozuldu). Tekrarlanabilir hata yok.
  15.631 maçlık arşivde 78'de 0-0 biten %64 berabere; yatanların %56'sı 86'dan sonra. 180 telefon önerisinde tür, dakika, güç, şut, "hesap ile karar ayrışması" yatanı ayırmıyor.
  dagilim'i sınarken tempo_carpani'yı uygulamayı unutma: onsuz "gollü maçta gol eksik" gibi görünür, düzeltme zaten var. Tür başına otomatik fren denendi: durdurduğu 10-13 maçın 8-9'u tutuyordu, konmadı.
  29.12 22.50'den beri yatan 14'ün 11'i ihtimali %55 altı önerilerdi; onlar 30.12 07.07'den beri telefona gitmiyor.
- Yatan önerinin sonuç mesajında "Neden: 88. dakikaya kadar tutuyordu, X golü bozdu" satırı (yatma_nedeni, t71).
- **Üst / KG Var telefona** (kullanıcı 30.12 16.37 "hiç üst gelmiyor"): GOL_ESIK .79 (öbürleri .83), ihtimal ≥%55, dk 20-70. Oynatma: karışık 185'te 126 (99), eski 180'de 120 (97); üst 20'de 15. .78'de üst 153'e çıkar, toplam %63/90'a iner. Araç gece29/ust3.py, test t72.
- **İki takım karşılaştırması** (30.12 17.21; saglam.py gollu_isle/gollu_bolumu, durum["gollu"], test t73): "En sağlam" sekmesinin en başında; 30 saatlik maçlar, Premier Lig ayrı. 15.631 maçta tutarlı (gece29/gol77.py).
- Erken gol sınırı GOL_ERKEN .7875 (dk ≤46): karışık 200'de 136 (98), gol isteyen 58'de 38. Araç gece29/karisik785.py, erken_gol.py.
- Günün kombinesi: "oynamam" denen bacak artık kurarken de elenir (30.12'de Kilmarnock bacağı yüzünden kilitlenmedi, gün kombinesiz kaldı).
- **Orta oran TEK BAŞINA KAPALI (31.12; orta_tek_acik, test t79):** 164 maçta 75 (%46, 81); 1.90+ 52'de 18. Sessiz ölçülür, son 40'ı başa başı bulursa açılır. Yükseltme (yukselt) sürüyor, freni orta_oran_acik ("alt" kayıtları). Araçlar /is/dusuk31 (oyn, uc, ozel). "Hesabımız İddaa'dan iyimserse yatıyor" sanısı 513 maçta çıkmadı (b=.07±.30), uygulanmadı.
- **Orta oran, eski hali** (30.12 17.41; canli.py orta_oran_mi/orta_oran_acik, test t74): seçicinin ihtimali %40-55 olan önerisi 1.60-2.35 orandaysa ve değer ≥ .84 ise telefona "Orta oran" başlığıyla gider. Oynatma: tek başına 82'de 45, karışık 207'de 135 (98). Kendi freni var. Araç gece29/orta2.py.
- **Maç okuması** (mac_okuma): bildirimde "Maçı okuyunca: ..."; kayıtta "okuma" puanı, karara katılmaz (oynatmada tutanı ayırmadı: destek 20'de 14, ters 38'de 28; gece29/okuma_sina.py). 1-2 hafta sonra canlı kayıttan yeniden bak.
- **Premier Lig açıkta** (30.12 17.56): tek kupon varken öbür kuponlar "Öbür kuponlar ve seçenekler" adlı kapalı bölümdedir; PL kombinesi oradan çıkarılıp üste alınır (PL_PARCA), altına premier_bolumu (maç maç, nobet_durum saglam/tek/gollu). Kayıttaki "Premier Lig açıkta:" satırı doğrular. Test t75. DERS: "Kupon |" satırı kuponun görünür olduğunu göstermez.
- **Yükseltme** (30.12 21.11 "hâlâ 1.40 geliyor"; canli.py orta_yedek, yukselt; test t76, t67): 1.60 altı öneri, aynı an aynı maçta değeri en çok .02 düşük (≥.80), ihtimali ≥%45 olan 1.60-2.35 bahisle değişir; mesajda "Daha sağlamı: ..." yazar, kayıtta "alt". ORTA_DEGER .83. Oynatma 221'de 139 (99); araç gece29/orta3.py.
- 31.12: Gece özetinin satırı `ozet_satiri` (öneri anındaki skor + bitiş skoru; iki özet de bunu kullanır), uzun özet `mesaj_bol` ile parçalanır (ntfy sınırı 4.096 bayt), hiçbir öneri kesilmez. Sınama: t77.
- 31.12: "En gollü maçlar" listesinin oranları `gol_oranlari` ile doğrudan bültenden (1.5/2.5/3.5 Üst, KG Var, maç sonucu); 1.00 = kapalı, yazılmaz. Sınama: t78.
- **Renk (31.12 23.47, kullanıcı seçti):** açıkta sarı kırmızı (vurgu #9B1B30, altın #FDB912), koyuda vurgu sarı #FBC23C, kupon başlığı kırmızı; "Yattı" etiketi gri (--yatti), uyarı turuncu-kırmızı. Şifre ekranı (yayinla.KILIT) ve simgeler de aynı renkte. Bej kalktı.
- **Arayüz (31.12 17.48, "kaliteli, kutucuklu, modern"):** STIL baştan yazıldı. Bilgisayarda solda simgeli menü, telefonda altta simgeli menü + "Diğer" kutuları. Simgeler IKON/ikon(). Kuponlar sekmesi: ozet_kutulari (4 kutu), notlari_topla (küçük notlar "Kupon notları"nda; uyarılar NOT_ACIK ile açıkta). Maç kutusu: li.mk + .mk-bahis (saglam.bahis_kutusu) + .kutular (saglam.kutu, oran_kutulari). Liste bölümü: section.liste-bolum. Test t80. Gerçek sayfayı bulutta kurup bakmak: is/ui31/kur.sh, ekran görüntüsü cek2.py.
- **Korner bahsinin altı (01.01.2027 10.36, kullanıcı):** saglam.korner_kutusu: ev sahibi evinde / deplasman dışarıda kullandığı korner (1. yarı, 2. yarı, maç), toplam, aynı bahsin kaç kez tuttuğu. Kaynak sırası: u.espn_korner_gecmisi (ESPN anlatımından devre; resmi toplamla tutmazsa yalnız toplam; biten maç korner_gecmis.json'da saklanır), ham (football-data, yalnız toplam), takım dosyaları. Son sonuçlarda korner sayısı (v["kor"]). İddaa sonuç servisi yalnız son iki günü tutuyor. Test t81, t82.
