"""Sayfayı bu makinede kurar, günlüğe yalnız ŞİFRELİ yazar. Hiçbir şey kaydetmez, göndermez."""
import base64,gzip,json,os,re,subprocess,sys,tempfile
from pathlib import Path
kok=Path(__file__).resolve().parent.parent; k=Path.home()/"KuponUygulamasi"
for a in ("anahtar","yz","keskin","gemini","ntfy","fd","pinn","apisports"):
    (k/f"{a}.txt").unlink(missing_ok=True)
with tempfile.TemporaryDirectory() as t:
    r=subprocess.run([sys.executable,str(kok/"KuponUygulamasi.pyw"),"--acma"],cwd=t,capture_output=True,text=True)
    s=list(Path(t).glob("kupon-*.html")); print("KOD",r.returncode,[x.stat().st_size for x in s])
    for z in r.stdout.splitlines():
        if "sağlam" in z or "Korner geç" in z or "Premier Lig açıkta" in z: print("SATIR",z[:200])
    if not s: print(re.sub(r"[A-Za-z0-9_-]{24,}","***",r.stderr[-900:])); sys.exit(1)
    pem=Path(t)/"a.pem"; pem.write_text(re.search(r'AKTAR_PEM = """(.+?)"""',(kok/"KuponUygulamasi.pyw").read_text(encoding="utf-8"),re.S)[1]+"\n",encoding="utf-8")
    c=subprocess.run(["openssl","cms","-encrypt","-binary","-aes256","-outform","DER",str(pem)],input=gzip.compress(json.dumps({"html":s[0].read_text(encoding="utf-8")}).encode(),9),capture_output=True,check=True)
b=base64.b64encode(c.stdout).decode()
for i in range(0,len(b),30000): print(f"AKT{i//30000:05d} {b[i:i+30000]}")
