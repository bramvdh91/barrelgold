#!/usr/bin/env python3
"""My Maps KML -> per-stage QR codes, redirect pages and Dutch route text (Markdown).

    pip install segno
    python build_roadbook.py                    # offline: stages, landing pages, skeleton .md
    python build_roadbook.py --route           # + Dutch instructions via Valhalla map matching
    python build_roadbook.py --base-url https://jouwnaam.github.io/barrel/   # + QR codes
    python build_roadbook.py --assemble booklet.md --out build/booklet-full.md
"""
import argparse, html, json, math, re, sys, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"k": "http://www.opengis.net/kml/2.2"}
VALHALLA = "https://valhalla1.openstreetmap.de"   # public demo server: fine for a handful of requests

# Valhalla maneuver type -> arrow (see Valhalla API docs, "maneuver types")
ARROWS = {1: "↑", 2: "→", 3: "←", 4: "■", 5: "■", 6: "■", 7: "↑", 8: "↑", 9: "↗", 10: "→",
          11: "↘", 12: "↷", 13: "↶", 14: "↙", 15: "←", 16: "↖", 17: "↑", 18: "↗", 19: "↖",
          20: "↗", 21: "↖", 22: "↑", 23: "↗", 24: "↖", 25: "↑", 26: "⟳", 27: "⟳"}


def hav(a, b):
    """Great-circle distance in km between two (lon, lat) points."""
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dl, dp = math.radians(b[0] - a[0]), p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 12742.0 * math.asin(math.sqrt(h))


def length_km(pts):
    return sum(hav(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def nl(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


# ---------- KML ----------
def load_kml(path):
    pins, lines = {}, {}
    for folder in ET.parse(path).getroot().iter("{%s}Folder" % NS["k"]):
        fname = folder.find("k:name", NS).text
        for pm in folder.findall("k:Placemark", NS):
            ls = pm.find("k:LineString/k:coordinates", NS)
            pt = pm.find("k:Point/k:coordinates", NS)
            if ls is not None:
                lines[fname] = [tuple(map(float, c.split(",")[:2])) for c in ls.text.split()]
            elif pt is not None:
                pins.setdefault(pm.find("k:name", NS).text,
                                tuple(map(float, pt.text.strip().split(",")[:2])))
    return pins, lines


def nearest(pts, pin):
    i = min(range(len(pts)), key=lambda j: hav(pts[j], pin))
    return i, hav(pts[i], pin)


def cut_stage(stage, pins, lines):
    matches = [n for n in lines if stage["layer"] in n]
    if len(matches) != 1:
        sys.exit(f"{stage['id']}: layer text {stage['layer']!r} matches {matches or 'nothing'}")
    pts, notes = lines[matches[0]], []
    a, b = 0, len(pts) - 1
    for key, is_start in (("start_pin", True), ("end_pin", False)):
        if key in stage:
            i, d = nearest(pts, pins[stage[key]])
            if d > 0.1:
                notes.append(f"{stage[key]!r} ligt {d*1000:.0f} m naast de lijn: tekenpunt is benaderd")
            a, b = (i, b) if is_start else (a, i)
    return pts[a:b + 1], notes


# ---------- waypoints & links ----------
def seg_dist(p, a, b):
    """Distance in km from p to segment ab (flat-earth approximation, fine at this scale)."""
    kx, ky = 111.32 * math.cos(math.radians(p[1])), 110.57
    px, py = (p[0] - a[0]) * kx, (p[1] - a[1]) * ky
    bx, by = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    t = max(0, min(1, (px * bx + py * by) / (bx * bx + by * by or 1)))
    return math.hypot(px - t * bx, py - t * by)


def pick_waypoints(pts, k):
    """Greedy Douglas-Peucker: repeatedly add the vertex farthest from the current simplified
    line, so waypoints land where the route deviates most from the 'obvious' road."""
    chosen = {0, len(pts) - 1}
    while len(chosen) < k + 2:
        s, best = sorted(chosen), (0.05, None)
        for a, b in zip(s, s[1:]):
            for i in range(a + 1, b):
                d = seg_dist(pts[i], pts[a], pts[b])
                if d > best[0]:
                    best = (d, i)
        if best[1] is None:
            break
        chosen.add(best[1])
    return sorted(chosen)


def maps_url(pts, idx):
    ll = lambda p: f"{p[1]:.6f},{p[0]:.6f}"
    q = {"api": "1", "origin": ll(pts[idx[0]]), "destination": ll(pts[idx[-1]]), "travelmode": "driving"}
    if len(idx) > 2:
        q["waypoints"] = "|".join(ll(pts[i]) for i in idx[1:-1])
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(q, safe=",|")


def split_legs(pts, leg_km, via):
    """Cut a stage into short legs of about leg_km. Each leg gets its own Maps link with at most
    `via` waypoints (Google honours only ~3 waypoints in mobile browsers), so it has little
    room to shortcut your route."""
    cum = [0.0]
    for i in range(len(pts) - 1):
        cum.append(cum[-1] + hav(pts[i], pts[i + 1]))
    total = cum[-1]
    n = max(1, math.ceil(total / leg_km))
    cuts = [0] + [min(range(len(pts)), key=lambda i: abs(cum[i] - total * k / n))
                  for k in range(1, n)] + [len(pts) - 1]
    legs = []
    for a, b in zip(cuts, cuts[1:]):
        seg = pts[a:b + 1]
        legs.append({"url": maps_url(seg, pick_waypoints(seg, via)),
                     "from_km": cum[a], "to_km": cum[b]})
    return legs


def landing_page(title, total, legs):
    """Small mobile page the QR code points to: one big button per leg."""
    btns = "\n".join(
        f'<a class="btn" href="{html.escape(l["url"])}"><b>Deel {i}</b>'
        f'<span>km {nl(l["from_km"])} – {nl(l["to_km"])}</span></a>'
        for i, l in enumerate(legs, 1))
    return f"""<!doctype html>
<html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body{{font:17px/1.45 Palatino,Georgia,serif;margin:0 auto;max-width:30rem;padding:1.2rem;color:#111;background:#fff}}
@media (prefers-color-scheme:dark){{body{{color:#eee;background:#111}}.btn{{border-color:#eee}}}}
h1{{font-weight:400;font-style:italic;font-size:1.6rem;margin:.2em 0}}
.sub{{color:#666;margin:0 0 1em}}
.btn{{display:flex;justify-content:space-between;align-items:center;margin:.6rem 0;padding:1rem;border:1.5px solid #111;border-radius:.5rem;color:inherit;text-decoration:none}}
.btn span{{color:#666}}
</style></head><body>
<h1>{html.escape(title)}</h1>
<p class="sub">{nl(total)} km · {len(legs)} {"deel" if len(legs) == 1 else "delen"}</p>
<p>Kies het deel waar jullie nu zijn. De beschreven route in het roadbook is leidend: deze navigatie is een hulpmiddel, en Google kan op een stuk toch een andere weg kiezen.</p>
{btns}
</body></html>
"""


def write_qr(url, path):
    import segno   # imported here so everything else works without it
    segno.make(url, error="m").save(str(path), kind="svg", scale=4, border=2)


# ---------- Dutch instructions ----------
def valhalla_maneuvers(pts, server, relaxed=False):
    body = {"shape": [{"lat": lat, "lon": lon} for lon, lat in pts], "costing": "auto",
            "shape_match": "map_snap",
            "directions_options": {"language": "nl-NL", "units": "kilometers"}}
    if relaxed:   # more tolerant matching, for lines that sit a bit off the road network
        body["trace_options"] = {"search_radius": 100, "gps_accuracy": 30}
    req = urllib.request.Request(server.rstrip("/") + "/trace_route", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "User-Agent": "barrel-roadbook"})
    with urllib.request.urlopen(req, timeout=120) as r:
        legs = json.load(r)["trip"]["legs"]
    return [m for leg in legs for m in leg["maneuvers"]]


def fetch_instructions(pts, server):
    """Strict map matching first, then a more tolerant try. Returns (maneuvers, error text)."""
    err = None
    for relaxed in (False, True):
        try:
            return valhalla_maneuvers(pts, server, relaxed), None
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"
        except Exception as e:
            err = str(e)
    return None, err


def load_inserts(path):
    """Read your own text blocks from inserts/<stage>.md. Each block starts with a line '@km 12,5'."""
    if not path.exists():
        return []
    parts = re.split(r"^@km\s+([\d.,]+)\s*$", path.read_text(encoding="utf-8"), flags=re.M)
    return sorted(((float(parts[i].replace(",", ".")), parts[i + 1].strip())
                   for i in range(1, len(parts), 2)), key=lambda x: x[0])


def route_table(maneuvers, inserts=(), legs=()):
    """Instruction table, cut open where your inserts belong. An insert at km X is placed
    before the first instruction that starts at or after X km. A small marker row shows
    where each navigation leg (Deel 2, 3, ...) of the QR page begins."""
    rows, km = [], 0.0
    marks = [(l["from_km"], i) for i, l in enumerate(legs, 1)][1:]
    for m in maneuvers:
        while marks and marks[0][0] <= km:
            mk, num = marks.pop(0)
            rows.append((mk, f"| {nl(mk)} | ▸ | *Deel {num} begint* |"))
        rows.append((km, f"| {nl(km)} | {ARROWS.get(m['type'], '·')} | {m['instruction']} |"))
        km += m["length"]
    out, chunk, first, pend = [], [], True, list(inserts)

    def flush():
        nonlocal chunk, first
        if chunk:
            head = "| km | | Instructie |" if first else "| | | |"   # empty header = no header in Pandoc
            out.append("\n".join([head, "|---:|:-:|:---|"] + chunk))
            chunk, first = [], False

    for rkm, row in rows:
        while pend and pend[0][0] <= rkm:
            flush()
            out.append(pend.pop(0)[1])
        chunk.append(row)
    flush()
    return "\n\n".join(out + [t for _, t in pend])


# ---------- main ----------
def assemble(src, out, gen_dir):
    text = Path(src).read_text(encoding="utf-8")
    text = re.sub(r"^\{\{include (\S+)\}\}\s*$",
                  lambda m: (gen_dir / m.group(1)).read_text(encoding="utf-8"), text, flags=re.M)
    Path(out).write_text(text, encoding="utf-8")
    print("geschreven:", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="stages.json")
    ap.add_argument("--out", default="build")
    ap.add_argument("--route", action="store_true", help="haal Nederlandse instructies op via Valhalla")
    ap.add_argument("--valhalla", default=VALHALLA)
    ap.add_argument("--base-url", help="map met redirectpagina's, bv. https://naam.github.io/barrel/")
    ap.add_argument("--no-qr", action="store_true")
    ap.add_argument("--assemble", metavar="BOOKLET.md")
    a = ap.parse_args()
    out = Path(a.out)
    if a.assemble:
        return assemble(a.assemble, a.assemble.replace(".md", "-full.md"), out / "generated")

    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    pins, lines = load_kml(Path(a.config).parent / cfg["kml"])
    for sub in ("qr", "pages", "generated"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    if not a.base_url and not a.no_qr:
        print("Let op: zonder --base-url worden geen QR-codes gemaakt (ze verwijzen naar je pagina's).")

    failed = []
    for n, st in enumerate(cfg["stages"], 1):
        pts, notes = cut_stage(st, pins, lines)
        legs = split_legs(pts, st.get("leg_km", cfg.get("leg_km", 12)),
                          st.get("via_per_leg", cfg.get("via_per_leg", 3)))
        page = f"{a.base_url.rstrip('/')}/{st['id']}.html" if a.base_url else None
        (out / "pages" / f"{st['id']}.html").write_text(
            landing_page(st["title"], length_km(pts), legs), encoding="utf-8")
        if page and not a.no_qr:
            write_qr(page, out / "qr" / f"{st['id']}.svg")

        inserts = load_inserts(Path(a.config).parent / "inserts" / f"{st['id']}.md")
        placeholder = "*(Instructies volgen zodra het script met `--route` draait.)*"
        mans = None
        if a.route:
            mans, err = fetch_instructions(pts, a.valhalla)
            if not mans:
                failed.append(st["id"])
                notes.append(f"Instructies ophalen mislukt: {err or 'lege reactie'}")
                placeholder = "*(Instructies ophalen mislukt: zie de melding in het script.)*"
        if mans:
            table = route_table(mans, inserts, legs)
        else:   # offline or failed: placeholder, your inserts follow in order
            table = "\n\n".join([placeholder] + [t for _, t in inserts])
        info = f"{nl(length_km(pts))} km · {len(legs)} {'deel' if len(legs) == 1 else 'delen'}"
        (out / "generated" / f"{st['id']}.md").write_text(
            f"## Etappe {n}: {st['title']}\n\n"
            f"![QR-code etappe {n}]({out.as_posix()}/qr/{st['id']}.svg){{.qr}}\n\n"
            f"{info}{' · ' + page if page else ''}\n\n{table}\n", encoding="utf-8")

        print(f"etappe {n}: {info}, {len(pts)} punten, {len(inserts)} eigen tekstblokken"
              + "".join(f"\n   ! {x}" for x in notes))
    print(f"Klaar: landingspagina's in {out / 'pages'}, tekstbestanden in {out / 'generated'}")
    if failed:
        print("LET OP: geen geschreven instructies voor: " + ", ".join(failed))


if __name__ == "__main__":
    main()
