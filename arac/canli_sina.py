"""Canlı listenin kuru denemesi: bütün canlı maçlar okunuyor mu, bir tur ne kadar sürüyor. Bildirim göndermez, gerçek kaydı değiştirmez."""
import os
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
os.environ["CANLI_KLASOR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import canli as c  # noqa: E402

d = {"_defter": {}, "_olcum": {}, "dusuk": {"aile": {"hesap": {"acik": True, "mac": 0}}, "esik": 0.90}}
c.on_mac_topla(d, datetime.now(c.TR))
vitrin = c.al(f"{c.SITE}/live-events-for-widget?sportId=1").get("data") or []
L = c.canli_liste(d["on"])
ad = {v["ad"] for v in d["on"].values()}
print("maç önü", len(d["on"]), "| vitrinde futbol", sum((e.get("sid") or 1) == 1 for e in vitrin), "| tam liste", len(L), "| oranı olan", sum(bool(e.get("m")) for e in L),
      "| durum", dict(Counter((e.get("sc") or {}).get("s") for e in L)))
for n in range(3):
    b = time.time()
    c.dongu(d, datetime.now(c.TR), "")
    print("tur", n + 1, round(time.time() - b, 1), "sn |", {k: v for k, v in d["_sayac"].items() if v})
    time.sleep(35)
print("ölçülen", len(d["_olcum"]), "defter", len(d["_defter"]), "öneri", len(d.get("oneriler", [])))
