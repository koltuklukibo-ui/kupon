"""Kuru deneme (yalnız okur): yeni canlı kural gerçek maçlarda. Bildirim göndermez, gerçek kaydı değiştirmez."""
import json, os, sys, tempfile, time
from collections import Counter
from datetime import datetime
from pathlib import Path
eski = Path.home() / "KuponCanli"
os.environ["CANLI_KLASOR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import canli as c  # noqa: E402
oku = lambda ad: json.loads((eski / ad).read_text(encoding="utf-8"))
d = {k: v for k, v in oku("canli.json").items() if k in ("on", "dusuk", "esik_ogren", "olcum_karne")}
d["_olcum"], d["_defter"] = oku("olcum.json"), oku("defter.json")
print("öğrenme", c.dusuk_ogren(d), d["dusuk"]["esik"], d["dusuk"]["dilim"], d["dusuk"]["sut"])
for n in range(4):
    b = time.time()
    m = c.dongu(d, datetime.now(c.TR), "")
    print("tur", n + 1, "maç", m, round(time.time() - b, 1), "sn |", {k: v for k, v in d["_sayac"].items() if v})
    if n == 0:
        for e in c.canli_liste(d["on"]):
            sk = c.skor_oku(e.get("sc"))
            i = sk and c.mac_sutu(e, sk[0], sk[1], c._ESPN["v"])
            if i:
                print("   ", e["hn"], "-", e["an"], sk[:3], "şut", i["sut"], "isabet", i["isabet"], "ad", i["ad"])
    time.sleep(40)
print("bu denemede öneri", len(d.get("oneriler", [])), "| şutlu ölçüm", sum(bool(x.get("su")) for m in d["_olcum"].values() for x in m["s"]))
