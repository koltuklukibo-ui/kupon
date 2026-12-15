"""GitHub sunucusunda çalışır: kupon sayfasını hazırlar, şifreler ve site/index.html olarak yazar."""
import base64, gzip, os, subprocess, sys, tempfile
from pathlib import Path

KILIT = """<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Kupon</title>
<style>@import url('https://fonts.googleapis.com/css2?family=Dancing+Script:wght@700&display=swap');
.imza{position:absolute;top:10px;right:16px;font-family:'Dancing Script','Segoe Script',cursive;font-weight:700;font-size:24px;color:#ffd166}
body{font-family:system-ui,sans-serif;background:#0b261b;color:#eaf4ee;max-width:340px;margin:0 auto;padding:60px 20px;text-align:center}
input,button{font:inherit;font-size:16px;padding:12px;border-radius:10px;border:0;width:100%;box-sizing:border-box;margin-top:10px}
button{background:#ffd166;color:#10241a}label input{width:auto}</style>
<div class="imza">M.TahaUludag</div>
<h1>&#9917; Kupon</h1>
<form id="f"><input id="s" type="password" placeholder="Şifre" autocomplete="current-password">
<label><input type="checkbox" id="h" checked> Bu telefonda hatırla</label><button>Aç</button></form><p id="m"></p>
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


if __name__ == "__main__":
    main()
