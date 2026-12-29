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
