#!/usr/bin/env python3
"""Download rivers, main roads, the border and towns from OpenStreetMap for the area of your
route and save them as background.json (used by build_site.py for the overview map).

    python3 fetch_background.py

Data: © OpenStreetMap contributors (ODbL). Uses the public Overpass API; one request, so it is
well within its fair-use limits. Run it once; the result is reused until you delete it.
"""
import json, sys, urllib.parse, urllib.request
from pathlib import Path

import build_site as b

OVERPASS = "https://overpass-api.de/api/interpreter"


def main():
    cfg = json.loads(Path("tour.json").read_text(encoding="utf-8"))
    lines, _ = b.load_kml(cfg["kml"])
    pts = b.tour_line(lines, cfg["layers"])
    south, north = min(p[1] for p in pts) - 0.07, max(p[1] for p in pts) + 0.07
    west, east = min(p[0] for p in pts) - 0.11, max(p[0] for p in pts) + 0.11
    box = f"({south:.4f},{west:.4f},{north:.4f},{east:.4f})"
    query = f"""[out:json][timeout:90];
(
  way["waterway"="river"]{box};
  way["highway"~"^(motorway|trunk|primary)$"]{box};
  way["boundary"="administrative"]["admin_level"="2"]{box};
  node["place"~"^(city|town)$"]{box};
);
out geom;"""
    req = urllib.request.Request(OVERPASS, urllib.parse.urlencode({"data": query}).encode(),
                                 {"User-Agent": "tour-site-background/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.load(r)
    except Exception as e:
        sys.exit(f"Downloaden mislukt: {e}\nAlternatief: plak de query hieronder in overpass-turbo.eu, "
                 f"kies Export > raw OSM data, en sla het op als background.json:\n\n{query}")
    Path("background.json").write_text(json.dumps(data), encoding="utf-8")
    kinds = {}
    for el in data.get("elements", []):
        t = el.get("tags", {})
        k = ("rivier" if t.get("waterway") else "grens" if t.get("boundary") else
             "weg" if t.get("highway") else "plaats")
        kinds[k] = kinds.get(k, 0) + 1
    print("background.json opgeslagen:", kinds)


if __name__ == "__main__":
    main()
