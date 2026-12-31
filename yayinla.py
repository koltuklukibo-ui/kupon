"""GitHub sunucusunda çalışır: kupon sayfasını hazırlar, şifreler ve site/index.html olarak yazar."""
import base64, gzip, os, subprocess, sys, tempfile
from pathlib import Path

KILIT = """<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex">
<title>Kupon</title><meta name="theme-color" content="#F8F3EE"><meta name="color-scheme" content="only light"><meta name="darkreader-lock"><link rel="manifest" href="manifest.webmanifest">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600;700&family=Dancing+Script:wght@700&display=swap" media="print" onload="this.media='all'">
<link rel="apple-touch-icon" href="apple-touch-icon.png"><link rel="icon" href="icon-192.png">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Kupon">
<style>
:root{color-scheme:only light;--zemin:#F8F3EE;--yuzey:#FFFFFF;--yuzey2:#F8F1EB;--yazi:#231416;--soluk:#75605F;--vurgu:#9B1B30;--ana:#fff;--kotu:#B5420F;--cizgi:rgba(90,20,30,.18)}
html[data-tema='koyu']{color-scheme:dark;--zemin:#120D0E;--yuzey:#1D1617;--yuzey2:#2A2022;--yazi:#F6EDEA;--soluk:#A99896;--vurgu:#FBC23C;--ana:#2B1206;--kotu:#F58D6E;--cizgi:rgba(255,230,220,.18)}
body{margin:0;font-family:'Onest',system-ui,-apple-system,sans-serif;background:var(--zemin);color:var(--yazi);min-height:100vh;display:grid;place-items:center;padding:24px;box-sizing:border-box}
.kart{width:100%;max-width:360px;background:var(--yuzey);border-radius:24px;overflow:hidden;box-shadow:0 1px 2px rgba(20,22,40,.04),0 16px 40px rgba(20,22,40,.08)}
.kart-ust{padding:24px 24px 18px;display:flex;justify-content:space-between;align-items:baseline}
h1{margin:0;font-weight:700;font-size:28px;letter-spacing:-.02em}
.imza{font-family:'Dancing Script','Segoe Script',cursive;font-weight:700;font-size:22px;color:var(--vurgu)}
.delik{position:relative;border-top:1.5px dashed var(--cizgi);margin:0 18px}
.delik::before,.delik::after{content:"";position:absolute;top:-10px;width:18px;height:18px;border-radius:50%;background:var(--zemin)}
.delik::before{left:-27px}.delik::after{right:-27px}
form{padding:20px 24px 24px}
input,button{font:inherit;font-size:16px;padding:13px 15px;border-radius:14px;width:100%;box-sizing:border-box;margin-top:10px}
input{border:1px solid var(--cizgi);background:var(--yuzey2);color:var(--yazi)}
button{background:var(--vurgu);color:var(--ana);border:0;font-weight:600;cursor:pointer}
label{display:flex;gap:8px;align-items:center;margin-top:14px;font-size:14px;color:var(--soluk)}label input{width:auto;margin:0;accent-color:var(--vurgu)}
#m{min-height:1.5em;margin:12px 0 0;font-size:14px;color:var(--kotu)}</style>
<div class="kart"><div class="kart-ust"><h1>Kupon</h1><div class="imza">M.TahaUludag</div></div><div class="delik"></div>
<form id="f"><input id="s" type="password" placeholder="Şifre" autocomplete="current-password" aria-label="Şifre">
<label><input type="checkbox" id="h" checked> Bu telefonda hatırla</label><button>Kuponları aç</button><p id="m" role="status"></p></form></div>
<script>
try{if(localStorage.getItem('tema')==='koyu'){document.documentElement.dataset.tema='koyu';document.querySelector("meta[name='theme-color']").content='#120D0E';document.querySelector("meta[name='color-scheme']").content='dark'}}catch(e){}
var VERI_S="__VERI__";
async function ac(sifre){
 var ham=Uint8Array.from(atob(VERI_S),function(c){return c.charCodeAt(0)});
 var k=await crypto.subtle.importKey('raw',new TextEncoder().encode(sifre),'PBKDF2',false,['deriveBits']);
 var b=new Uint8Array(await crypto.subtle.deriveBits({name:'PBKDF2',salt:ham.slice(8,16),iterations:200000,hash:'SHA-256'},k,384));
 var a=await crypto.subtle.importKey('raw',b.slice(0,32),'AES-CBC',false,['decrypt']);
 var sik=await crypto.subtle.decrypt({name:'AES-CBC',iv:b.slice(32)},a,ham.slice(16));
 return await new Response(new Blob([sik]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
}
function dene(sifre,hatirla){
 document.getElementById('m').textContent='Açılıyor...';
 ac(sifre).then(function(h){
  if(h.indexOf('<!doctype')!==0) throw 0;
  try{if(hatirla)localStorage.setItem('kupon_sifre',sifre)}catch(e){}
  document.open();document.write(h);document.close();
 }).catch(function(){try{localStorage.removeItem('kupon_sifre')}catch(e){} document.getElementById('m').textContent='Şifre yanlış.'});
}
document.getElementById('f').onsubmit=function(e){e.preventDefault();dene(document.getElementById('s').value,document.getElementById('h').checked)};
try{var k=localStorage.getItem('kupon_sifre'); if(k) dene(k,true)}catch(e){}
</script></html>"""


DENETIM = "2"  # değişince sayfanın bir kopyası günlüğe ŞİFRELİ yazılır (yalnız geliştirme ortamındaki anahtar açar)


def denetim_kopyasi(sayfa, klasor):
    """Site denetimi (kullanıcı isteği 22.12: "en dibine kadar incele"): hazırlanan sayfa bir kez şifreli olarak dışa verilir."""
    isaret = klasor / "sayfa_denetim.txt"
    if isaret.exists() and isaret.read_text(encoding="utf-8") == DENETIM:
        return
    try:
        import re
        kod = Path(__file__).resolve().with_name("KuponUygulamasi.pyw").read_text(encoding="utf-8")
        pem = klasor / "aktar.pem"
        pem.write_text(re.search(r'AKTAR_PEM = """(.+?)"""', kod, re.S)[1] + "\n", encoding="utf-8")
        icerik = gzip.compress(__import__("json").dumps({"html": sayfa.read_text(encoding="utf-8")}).encode("utf-8"), 9)
        s = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", str(pem)], input=icerik, capture_output=True, check=True)
        b = base64.b64encode(s.stdout).decode()
        for i in range(0, len(b), 30000):
            print(f"AKT{i // 30000:05d} {b[i:i + 30000]}")
        isaret.write_text(DENETIM, encoding="utf-8")
    except Exception as h:
        print(f"Denetim kopyası yazılamadı: {type(h).__name__}")


def main():
    sifre = os.environ.get("SIFRE", "")
    if len(sifre) < 8:
        sys.exit("SIFRE adlı gizli değer yok ya da 8 karakterden kısa (Settings > Secrets and variables > Actions).")
    uygulama = Path(__file__).resolve().with_name("KuponUygulamasi.pyw")
    klasor = Path.home() / "KuponUygulamasi"
    klasor.mkdir(exist_ok=True)
    for ortam, dosya in (("BBS_ANAHTAR", "anahtar.txt"), ("YZ_ANAHTAR", "yz.txt"),
                         ("KESKIN_ANAHTAR", "keskin.txt"), ("GEMINI_ANAHTAR", "gemini.txt"),
                         ("NTFY_KONU", "ntfy.txt"), ("FD_ANAHTAR", "fd.txt"), ("PINN_ANAHTAR", "pinn.txt")):  # isteğe bağlı gizli değerler
        anahtar = os.environ.get(ortam, "").strip()
        if anahtar:
            (klasor / dosya).write_text(anahtar, encoding="utf-8")
    with tempfile.TemporaryDirectory() as t:
        r = subprocess.run([sys.executable, str(uygulama), "--acma"], cwd=t)
        sayfalar = list(Path(t).glob("kupon-*.html"))
        if r.returncode or not sayfalar:
            hata = Path(tempfile.gettempdir()) / "kupon-hata.html"
            sys.exit("Kupon hazırlanamadı. " + (hata.read_text(encoding="utf-8") if hata.exists() else ""))
        denetim_kopyasi(sayfalar[0], klasor)
        sikisik = gzip.compress(sayfalar[0].read_bytes(), 9)  # telefonda hızlı insin
        sifreli = base64.b64encode(subprocess.run(
            ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-md", "sha256", "-pass", "env:SIFRE"],
            input=sikisik, check=True, capture_output=True).stdout).decode()
    Path("site").mkdir(exist_ok=True)
    Path("site/index.html").write_text(KILIT.replace("__VERI__", sifreli), encoding="utf-8")
    # telefonda "Ana ekrana ekle" ile uygulama gibi açılsın
    Path("site/manifest.webmanifest").write_text(
        '{"name":"Kupon","short_name":"Kupon","start_url":"./","scope":"./","display":"standalone",'
        '"background_color":"#F8F3EE","theme_color":"#F8F3EE","lang":"tr",'
        '"icons":[{"src":"icon-192.png","sizes":"192x192","type":"image/png"},'
        '{"src":"icon-512.png","sizes":"512x512","type":"image/png","purpose":"any maskable"}]}', encoding="utf-8")
    for ad in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        kaynak = Path(__file__).resolve().with_name(ad)
        if kaynak.exists():
            Path("site", ad).write_bytes(kaynak.read_bytes())


if __name__ == "__main__":
    main()
