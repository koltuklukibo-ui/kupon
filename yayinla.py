"""GitHub sunucusunda çalışır: kupon sayfasını hazırlar, şifreler ve site/index.html olarak yazar."""
import base64, gzip, os, subprocess, sys, tempfile
from pathlib import Path

KILIT = """<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex">
<title>Kupon</title><meta name="theme-color" content="#0F2B21"><link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="apple-touch-icon.png"><link rel="icon" href="icon-192.png">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Kupon">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<style>@import url('https://fonts.googleapis.com/css2?family=Barlow:wght@400;600&family=Barlow+Condensed:wght@700&family=Dancing+Script:wght@700&display=swap');
body{margin:0;font-family:'Barlow',system-ui,sans-serif;background:#0F2B21;color:#EEF3EC;min-height:100vh;display:grid;place-items:center;padding:24px}
.kart{width:100%;max-width:340px;background:#F7F8F3;color:#14281F;border-radius:16px;overflow:hidden}
.kart-ust{padding:22px 22px 16px;display:flex;justify-content:space-between;align-items:baseline}
h1{margin:0;font:700 34px/1 'Barlow Condensed','Arial Narrow',sans-serif}
.imza{font-family:'Dancing Script','Segoe Script',cursive;font-weight:700;font-size:21px;color:#B7770A}
.delik{position:relative;border-top:2px dashed rgba(20,40,31,.22);margin:0 14px}
.delik::before,.delik::after{content:"";position:absolute;top:-11px;width:20px;height:20px;border-radius:50%;background:#0F2B21}
.delik::before{left:-25px}.delik::after{right:-25px}
form{padding:18px 22px 22px}
input,button{font:inherit;font-size:16px;padding:12px 14px;border-radius:10px;width:100%;box-sizing:border-box;margin-top:10px}
input{border:1px solid rgba(20,40,31,.2);background:#fff;color:#14281F}
button{background:#14281F;color:#F7F8F3;border:0;font-weight:600;cursor:pointer}
label{display:flex;gap:8px;align-items:center;margin-top:12px;font-size:14px}label input{width:auto;margin:0}
#m{min-height:1.5em;margin:10px 0 0;font-size:14px;color:#C2412F}</style>
<div class="kart"><div class="kart-ust"><h1>Kupon</h1><div class="imza">M.TahaUludag</div></div><div class="delik"></div>
<form id="f"><input id="s" type="password" placeholder="Şifre" autocomplete="current-password" aria-label="Şifre">
<label><input type="checkbox" id="h" checked> Bu telefonda hatırla</label><button>Kuponları aç</button><p id="m" role="status"></p></form></div>
<script>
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


def main():
    sifre = os.environ.get("SIFRE", "")
    if len(sifre) < 8:
        sys.exit("SIFRE adlı gizli değer yok ya da 8 karakterden kısa (Settings > Secrets and variables > Actions).")
    uygulama = Path(__file__).resolve().with_name("KuponUygulamasi.pyw")
    anahtar = os.environ.get("BBS_ANAHTAR", "").strip()
    if anahtar:
        klasor = Path.home() / "KuponUygulamasi"
        klasor.mkdir(exist_ok=True)
        (klasor / "anahtar.txt").write_text(anahtar, encoding="utf-8")
    with tempfile.TemporaryDirectory() as t:
        r = subprocess.run([sys.executable, str(uygulama), "--acma"], cwd=t)
        sayfalar = list(Path(t).glob("kupon-*.html"))
        if r.returncode or not sayfalar:
            hata = Path(tempfile.gettempdir()) / "kupon-hata.html"
            sys.exit("Kupon hazırlanamadı. " + (hata.read_text(encoding="utf-8") if hata.exists() else ""))
        sikisik = gzip.compress(sayfalar[0].read_bytes(), 9)  # telefonda hızlı insin
        sifreli = base64.b64encode(subprocess.run(
            ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-md", "sha256", "-pass", "env:SIFRE"],
            input=sikisik, check=True, capture_output=True).stdout).decode()
    Path("site").mkdir(exist_ok=True)
    Path("site/index.html").write_text(KILIT.replace("__VERI__", sifreli), encoding="utf-8")
    # telefonda "Ana ekrana ekle" ile uygulama gibi açılsın
    Path("site/manifest.webmanifest").write_text(
        '{"name":"Kupon","short_name":"Kupon","start_url":"./","scope":"./","display":"standalone",'
        '"background_color":"#0F2B21","theme_color":"#0F2B21","lang":"tr",'
        '"icons":[{"src":"icon-192.png","sizes":"192x192","type":"image/png"},'
        '{"src":"icon-512.png","sizes":"512x512","type":"image/png","purpose":"any maskable"}]}', encoding="utf-8")
    for ad in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        kaynak = Path(__file__).resolve().with_name(ad)
        if kaynak.exists():
            Path("site", ad).write_bytes(kaynak.read_bytes())


if __name__ == "__main__":
    main()
