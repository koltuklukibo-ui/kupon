"""Kuru deneme (yalnız okur): ESPN'in canlı skor listesinde şut/korner var mı, İddaa'nın canlı maçlarının kaçıyla eşleşiyor."""
import difflib, json, os, sys, tempfile, time
from datetime import datetime
from pathlib import Path
os.environ["CANLI_KLASOR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import canli as c  # noqa: E402
u = c.u
gun = datetime.now(c.TR).strftime("%Y%m%d")
for yol in (f"all/scoreboard?dates={gun}&limit=900", "all/scoreboard?limit=900"):
    try:
        t = time.time()
        d = c.al(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{yol}")
        ev = d.get("events") or []
        can = [e for e in ev if ((e.get("status") or {}).get("type") or {}).get("state") == "in"]
        ist = [e for e in can if any(x.get("statistics") for x in (e["competitions"][0].get("competitors") or []))]
        print(yol, "maç", len(ev), "oynanan", len(can), "istatistikli", len(ist), round(time.time() - t, 1), "sn")
        for e in ist[:3]:
            print("  ", e["name"], e["status"].get("displayClock"), [(x["homeAway"], x["score"], {s["name"]: s.get("displayValue") for s in x["statistics"]}) for x in e["competitions"][0]["competitors"]])
        print("   istatistiksiz örnek:", [(e["name"], (e.get("season") or {}).get("slug")) for e in can if e not in ist][:8])
        L = c.canli_liste({})
        n = 0
        for x in L:
            sk = c.skor_oku(x.get("sc"))
            en = max(((min(difflib.SequenceMatcher(None, u.ad_anahtari(x["hn"]), u.ad_anahtari(y[0]["team"]["displayName"])).ratio(),
                       difflib.SequenceMatcher(None, u.ad_anahtari(x["an"]), u.ad_anahtari(y[1]["team"]["displayName"])).ratio()), e)
                      for e in can for y in [sorted(e["competitions"][0]["competitors"], key=lambda z: z["homeAway"] != "home")]), key=lambda z: z[0], default=(0, None))
            n += en[0] >= .6
            print("   ", x["hn"], "-", x["an"], sk and sk[:3], "→", round(en[0], 2), en[1] and en[1]["name"], "ist" if en[1] in ist else "-")
        print("eşleşen", n, "/", len(L))
        break
    except Exception as h:
        print(yol, type(h).__name__, str(h)[:200])
