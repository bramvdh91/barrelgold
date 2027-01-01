#!/usr/bin/env python3
"""My Maps KML + tour.md -> docs/index.html: one page, one Google Maps button per part.

    brew install pandoc        # once
    python3 build_site.py      # no other packages needed
    python3 build_site.py --draft   # write tour-draft.md from the pin descriptions in your KML

Stops are the pins of one My Maps layer ("stops_layer" in tour.json) that lie on your route, or an
explicit "stops" list. Parts are the stretches between consecutive stops. Each part becomes a Maps link
with at most `via_per_part` waypoints. In tour.md, {{deel <id>}} inserts a part's heading and
button, {{overzicht}} a list of all parts, {{kaart}} the overview map, {{mymaps}} a button to your My Maps overview, and {{playlist}} the Spotify player for 'playlist_url'.
{{antwoord <answer>}} inside an opdracht gives participants an answer box, and {{crypto}} the final grid (see crypto.py).

    python3 build_site.py --kolomwoord GOLDBARRELS KAPELLETJES   # which column words fit your answers?
"""
import argparse, html, json, math, re, shutil, subprocess, sys, tempfile, unicodedata, urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

import crypto

NS = {"k": "http://www.opengis.net/kml/2.2"}


LABELS = {
    "tufte": {"part": "Deel", "heading": "{part} {n}: {title}", "start": "Start navigatie →",
              "mark": "Markeer als gereden", "marked": "Gereden ✓ (tik om te wissen)",
              "next": "Ga verder bij deel {n}", "goto": "Ga naar dit deel →",
              "hint": "Tik op een deel voor details. Grijs is al gereden.", "banner": "", "arrival": "Verwachte aankomst"},
    "gta":   {"part": "Missie", "heading": "{part} {n}/{total}: {title}", "start": "Start missie →",
              "mark": "Missie geslaagd?", "marked": "Geslaagd ✓ (tik om te wissen)",
              "next": "Volgende missie: {n}", "goto": "Naar deze missie →",
              "hint": "Tik op een missie voor details. Grijs = voltooid.", "banner": "Missie geslaagd", "arrival": "Verwachte aankomst"},
    "barrel": {"part": "Etappe", "heading": "{part} {n}/{total}: {title}", "start": "Start etappe →",
               "mark": "Etappe gereden", "marked": "Gereden ✓ (tik om te wissen)",
               "next": "Volgende etappe: {n}", "goto": "Naar deze etappe →",
               "hint": "Tik op een etappe voor details. Donkere segmenten zijn al gereden.", "banner": "Proost!", "arrival": "Verwachte aankomst"},
    "barrel-dark": {"part": "Etappe", "heading": "{part} {n}/{total}: {title}", "start": "Start etappe →",
               "mark": "Etappe gereden", "marked": "Gereden ✓ (tik om te wissen)",
               "next": "Volgende etappe: {n}", "goto": "Naar deze etappe →",
               "hint": "Tik op een etappe voor details. Donkere segmenten zijn al gereden.", "banner": "Proost!", "arrival": "Verwachte aankomst"},
}

# Per theme: show the logo (tour.json "logo") above the page, and the browser-bar colour on phones.
THEMES = {"tufte": {}, "gta": {}, "barrel": {"logo": True, "theme_color": "#f5c443"},
          "barrel-dark": {"logo": True, "theme_color": "#121417"}}


def hav(a, b):
    """Great-circle distance in km between two (lon, lat) points."""
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dl, dp = math.radians(b[0] - a[0]), p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 12742.0 * math.asin(math.sqrt(h))


def nl(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def clean(desc):
    """Pin description from My Maps -> plain text, one paragraph per line."""
    if not desc:
        return ""
    t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", desc))).replace("\xa0", " ")
    return "\n".join(l.strip() for l in t.splitlines() if l.strip())


def slug(text):
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "stop"


def load_kml(path):
    """Returns (route lines by layer name, pins by layer name)."""
    lines, layer_pins = {}, {}
    for folder in ET.parse(path).getroot().iter("{%s}Folder" % NS["k"]):
        fname = folder.find("k:name", NS).text
        for pm in folder.findall("k:Placemark", NS):
            ls = pm.find("k:LineString/k:coordinates", NS)
            pt = pm.find("k:Point/k:coordinates", NS)
            if ls is not None:
                lines[fname] = [tuple(map(float, c.split(",")[:2])) for c in ls.text.split()]
            elif pt is not None:
                d = pm.find("k:description", NS)
                layer_pins.setdefault(fname, []).append({
                    "name": pm.find("k:name", NS).text,
                    "pt": tuple(map(float, pt.text.strip().split(",")[:2])),
                    "desc": clean(d.text if d is not None else "")})
    return lines, layer_pins


def tour_line(lines, wanted):
    """Join the route layers, in the order given, into one line."""
    pts = []
    for text in wanted:
        found = [n for n in lines if text in n]
        if len(found) != 1:
            sys.exit(f"tour.json: laag {text!r} past op {found or 'niets'}.\nBeschikbare lagen: {list(lines)}")
        if pts and hav(pts[-1], lines[found[0]][0]) > 0.3:
            print(f"   ! tussen de lagen vóór {text!r} zit {hav(pts[-1], lines[found[0]][0])*1000:.0f} m gat")
        pts += lines[found[0]]
    return pts


def locate(pts, target, start):
    """Index of the first pass of the line within 150 m of target, at or after `start`
    (so a route that passes the same place twice is cut at the right pass)."""
    best = None
    for i in range(start, len(pts)):
        d = hav(pts[i], target)
        if d <= 0.15:
            if best is None or d < best[0]:
                best = (d, i)
        elif best is not None:
            return best[1], best[0]
    if best:
        return best[1], best[0]
    i = min(range(start, len(pts)), key=lambda j: hav(pts[j], target))
    return i, hav(pts[i], target)


def seg_dist(p, a, b):
    """Distance in km from p to segment ab (flat-earth approximation, fine at this scale)."""
    kx, ky = 111.32 * math.cos(math.radians(p[1])), 110.57
    px, py = (p[0] - a[0]) * kx, (p[1] - a[1]) * ky
    bx, by = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    t = max(0, min(1, (px * bx + py * by) / (bx * bx + by * by or 1)))
    return math.hypot(px - t * bx, py - t * by)


def pick_waypoints(pts, k, forced=()):
    """Waypoints for one part: first the forced ones (places the route must pass), then a greedy
    Douglas-Peucker fill: add the vertex farthest from the current simplified line, so the rest
    land where the route bends away from the obvious road. Returns sorted vertex indices."""
    chosen = {0, len(pts) - 1} | set(forced)
    while len(chosen) < max(k, len(forced)) + 2:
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


def maps_url(seg, idx, from_here, navigate):
    ll = lambda p: f"{p[1]:.6f},{p[0]:.6f}"
    q = {"api": "1", "destination": ll(seg[idx[-1]]), "travelmode": "driving"}
    if not from_here:                       # without origin Google starts from the phone's location
        q["origin"] = ll(seg[idx[0]])
    if len(idx) > 2:
        q["waypoints"] = "|".join(ll(seg[i]) for i in idx[1:-1])
    if navigate:                            # start turn-by-turn straight away where supported
        q["dir_action"] = "navigate"
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(q, safe=",")


def resolve_stops(cfg, layer_pins, pts):
    """Stops with their index on the route line: from a pin layer, or from an explicit list."""
    names, found = cfg.get("names", {}), []
    if cfg.get("stops_layer"):
        match = [n for n in layer_pins if cfg["stops_layer"] in n]
        if len(match) != 1:
            sys.exit(f"tour.json: stops_layer {cfg['stops_layer']!r} past op {match or 'niets'}.\n"
                     f"Lagen met pins: {list(layer_pins)}")
        for p in layer_pins[match[0]]:
            if p["name"] in cfg.get("skip", []):
                continue
            i = min(range(len(pts)), key=lambda j: hav(pts[j], p["pt"]))
            d = hav(pts[i], p["pt"])
            if d > cfg.get("max_off_km", 0.2):
                print(f"   ! pin {p['name']!r} ligt {d*1000:.0f} m van de route en wordt overgeslagen "
                      f"(zet hem op de route, of in 'skip')")
                continue
            sid = slug(p["name"])
            found.append({"id": sid, "name": names.get(sid, p["name"]), "desc": p["desc"], "idx": i, "off": d})
        found.sort(key=lambda s: s["idx"])
    else:
        allpins = {p["name"]: p["pt"] for ps in layer_pins.values() for p in ps}
        prev = -1
        for k, st in enumerate(cfg["stops"]):
            if "at" in st:
                target = (st["at"][1], st["at"][0])                # [lat, lon] in the config
            elif st["pin"] in allpins:
                target = allpins[st["pin"]]
            else:
                sys.exit(f"tour.json: pin {st['pin']!r} staat niet in de KML.\nBeschikbare pins: {list(allpins)}")
            i, d = locate(pts, target, prev + 1) if 0 < k < len(cfg["stops"]) - 1 else \
                ((0, hav(pts[0], target)) if k == 0 else (len(pts) - 1, hav(pts[-1], target)))
            found.append({"id": st["id"], "name": st.get("name", st["id"]), "desc": "", "idx": i, "off": d})
            prev = i

    stops = []
    for s in found:
        if stops and s["idx"] <= stops[-1]["idx"]:
            print(f"   ! {s['name']!r} valt samen met of ligt vóór {stops[-1]['name']!r} en wordt overgeslagen")
            continue
        while any(s["id"] == t["id"] for t in stops):
            s["id"] += "-2"
        stops.append(s)
    if len(stops) < 2:
        sys.exit("Minstens twee stops nodig (begin en einde).")
    for s, end in ((stops[0], 0), (stops[-1], len(pts) - 1)):      # first and last stop are the route's ends
        s["off"] = max(s["off"], hav(pts[s["idx"]], pts[end])) if s["idx"] != end else s["off"]
        s["idx"] = end
    for s in stops:
        if s["off"] > 0.1:
            print(f"   ! stop {s['name']!r} ligt {s['off']*1000:.0f} m van de lijn: het deel eindigt op het dichtstbijzijnde punt")
    return stops


def resolve_vias(cfg, layer_pins, pts):
    """Places the route must pass ("via" coordinates and/or the pins of "via_layer"),
    snapped to the nearest point of the route line. Returns vertex indices."""
    targets = [("via", (lon, lat)) for lat, lon in cfg.get("via", [])]
    if cfg.get("via_layer"):
        match = [n for n in layer_pins if cfg["via_layer"] in n]
        if len(match) != 1:
            sys.exit(f"tour.json: via_layer {cfg['via_layer']!r} past op {match or 'niets'}.\n"
                     f"Lagen met pins: {list(layer_pins)}")
        targets += [(p["name"], p["pt"]) for p in layer_pins[match[0]]]
    idxs = []
    for name, pt in targets:
        i = min(range(len(pts)), key=lambda j: hav(pts[j], pt))
        d = hav(pts[i], pt)
        if d > cfg.get("max_off_km", 0.2):
            print(f"   ! via-punt {name!r} ligt {d*1000:.0f} m van de route en wordt overgeslagen")
            continue
        idxs.append(i)
    return sorted(set(idxs))


def build_parts(cfg, stops, pts, vias=()):
    cum = [0.0]
    for i in range(len(pts) - 1):
        cum.append(cum[-1] + hav(pts[i], pts[i + 1]))
    parts = {}
    for n, (a, b) in enumerate(zip(stops, stops[1:]), 1):
        seg = pts[a["idx"]:b["idx"] + 1]
        forced = [v - a["idx"] for v in vias if a["idx"] < v < b["idx"]]
        k = cfg.get("via_per_part", 3)
        if len(forced) > k:
            print(f"   ! deel {n} heeft {len(forced)} verplichte via-punten (meer dan {k}): "
                  f"Google gebruikt er mogelijk minder; knip het deel met een extra stop")
        wp = pick_waypoints(seg, k, forced)
        parts[a["id"]] = {
            "n": n, "km": cum[b["idx"]] - cum[a["idx"]], "title": f"{a['name']} → {b['name']}",
            "url": maps_url(seg, wp, cfg.get("from_here", False), cfg.get("navigate", False)),
            "via": len(wp) - 2, "forced": len(forced), "end_name": b["name"], "end_desc": b["desc"],
            "i0": a["idx"], "i1": b["idx"]}
    return parts


def draft_block(text):
    """A pin description becomes a task if it asks a question, otherwise a fact."""
    kind, label = ("opdracht", "Opdracht") if "?" in text else ("weetje", "Weetje")
    return f"::: {kind}\n**{label}.** " + "\n\n".join(text.splitlines()) + "\n:::"


def write_draft(path, stops, parts):
    out = ['---', 'title: "2de Barrel Gold Race"', 'subtitle: "Rijd mee en ontdek de streek"', 'lang: nl', '---', '',
           "Welkom! Bij elk deel tik je op de knop om de navigatie te starten. Onder elk deel staat wat je "
           "doet bij aankomst. *Verdwaald? Rijd terug naar het laatste punt en tik opnieuw op de knop.*",
           '', '{{kaart}}', '']
    if stops[0]["desc"]:
        out += [draft_block(stops[0]["desc"]), '']
    for pid, p in parts.items():
        out += [f"{{{{deel {pid}}}}}", '',
                draft_block(p["end_desc"]) if p["end_desc"]
                else f"<!-- Aankomst bij {p['end_name']}: nog geen tekst -->", '']
    path.write_text("\n".join(out), encoding="utf-8")


def button(url, label, km_text):
    return f'<p class="nav"><a href="{html.escape(url)}" target="_blank" rel="noopener">{label}<span>{km_text}</span></a></p>'


def rdp_xy(P, tol):
    """Douglas-Peucker on a list of (x, y) points (iterative)."""
    if len(P) < 3:
        return P
    keep = [False] * len(P)
    keep[0] = keep[-1] = True
    stack = [(0, len(P) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = P[a]
        dx, dy = P[b][0] - ax, P[b][1] - ay
        L = dx * dx + dy * dy
        best, bi = 0.0, None
        for i in range(a + 1, b):
            t = max(0, min(1, ((P[i][0] - ax) * dx + (P[i][1] - ay) * dy) / L)) if L else 0
            d = math.hypot(P[i][0] - ax - t * dx, P[i][1] - ay - t * dy)
            if d > best:
                best, bi = d, i
        if bi is not None and best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(P, keep) if k]


def path_d(P):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in P)


def gif_seconds(path):
    """Length of one loop of an animated gif, in seconds (0 for other files or on errors).
    Follows browsers: a frame delay under 20 ms counts as 100 ms."""
    try:
        b = Path(path).read_bytes()
        if b[:3] != b"GIF":
            return 0.0
        i, total = 13, 0
        if b[10] & 0x80:                      # global colour table
            i += 3 << ((b[10] & 7) + 1)
        delay = 0
        while i < len(b):
            c = b[i]
            if c == 0x21:                     # extension
                if b[i + 1] == 0xF9:          # graphic control: frame delay in 1/100 s
                    delay = b[i + 4] | b[i + 5] << 8
                i += 2
                while b[i]:
                    i += b[i] + 1
                i += 1
            elif c == 0x2C:                   # image: one frame
                total += delay if delay >= 2 else 10
                delay = 0
                flags = b[i + 9]
                i += 10
                if flags & 0x80:              # local colour table
                    i += 3 << ((flags & 7) + 1)
                i += 1                        # LZW minimum code size
                while b[i]:
                    i += b[i] + 1
                i += 1
            else:                             # 0x3B trailer, or garbage
                break
        return total / 100
    except (OSError, IndexError):
        return 0.0


MAP_JS = """(function(){
var KEY='tour-klaar',parts=__PARTS__,L=__LABELS__;
function load(){try{return JSON.parse(localStorage.getItem(KEY)||'[]')}catch(e){return[]}}
function save(a){try{localStorage.setItem(KEY,JSON.stringify(a))}catch(e){}}
function each(sel,f){Array.prototype.forEach.call(document.querySelectorAll(sel),f)}
function imgFor(id){var m=L.images,i;
if(m&&!Array.isArray(m)&&m[id])return m[id];
if(Array.isArray(m)&&m.length){for(i=0;i<parts.length;i++)if(parts[i].id===id)return m[i%m.length]}
return L.image||''}
function toast(msg,id){var src=imgFor(id);
var t=document.getElementById('toast');
if(!t){t=document.createElement('div');t.id='toast';t.className='toast';document.body.appendChild(t)}
t.textContent='';
if(src){var im=document.createElement('img');im.alt=msg||'';im.src=src+(src.indexOf('?')<0?'?':'&')+Date.now();t.appendChild(im);t.classList.add('img')}
else{t.textContent=msg;t.classList.remove('img')}
t.classList.remove('show');void t.offsetWidth;t.classList.add('show');
var ms=src?Math.max(L.seconds||3,(L.gifs||{})[src]/.8||0)*1000:2200;t.style.animationDuration=src?ms/1000+'s':'';
clearTimeout(t._h);t._h=setTimeout(function(){t.classList.remove('show')},ms)}
function render(){
var done=load(),next=null;
parts.forEach(function(p){
var d=done.indexOf(p.id)>=0;
if(!d&&!next)next=p;
each('[data-seg="'+p.id+'"]',function(e){e.classList.toggle('done',d);e.classList.toggle('next',next===p)});
each('button[data-done="'+p.id+'"]',function(b){b.textContent=d?L.marked:L.mark;b.classList.toggle('on',d)});
});
var v=document.getElementById('verder');
if(v){var va=v.querySelector('a');if(next&&va){v.hidden=false;va.href='#deel-'+next.id;
var tn=va.firstChild;while(tn&&tn.nodeType!==3)tn=tn.nextSibling;if(tn)tn.nodeValue=L.next.replace('{n}',next.n)}else{v.hidden=true}}
}
function select(id){
var info=document.getElementById('kaartinfo');
each('.seg',function(e){e.classList.toggle('sel',e.getAttribute('data-seg')===id)});
parts.forEach(function(p){if(p.id===id&&info){info.innerHTML='';
var t=document.createElement('span');t.textContent=L.part+' '+p.n+': '+p.title+' \\u00b7 '+p.km+' km ';
var a=document.createElement('a');a.href='#deel-'+p.id;a.textContent=L.goto;
info.appendChild(t);info.appendChild(a)}});
}
document.addEventListener('DOMContentLoaded',function(){
each('.seg',function(e){e.addEventListener('click',function(ev){ev.preventDefault();select(e.getAttribute('data-seg'))})});
each('button[data-done]',function(b){b.addEventListener('click',function(){
var id=b.getAttribute('data-done'),d=load(),i=d.indexOf(id);
if(i>=0)d.splice(i,1);else{d.push(id);if(L.banner||imgFor(id))toast(L.banner,id)}save(d);render()})});
render();
});
})();"""


def render_map(parts, stops, pts, bg_path, labels_txt):
    """Inline SVG overview: the route in numbered segments (tap = select), optionally on a light
    background of rivers, roads, border and towns taken from background.json (OpenStreetMap)."""
    width, ox, oy = 380, 27, 44
    lat0 = sum(p[1] for p in pts) / len(pts)
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    xs = [p[0] * kx for p in pts]
    ys = [-p[1] * ky for p in pts]
    minx, miny = min(xs), min(ys)
    s = (width - 2 * ox) / (max(xs) - minx)
    proj = lambda lon, lat: (ox + (lon * kx - minx) * s, oy + (-lat * ky - miny) * s)
    px = [proj(*p) for p in pts]
    height = round(oy + (max(ys) - miny) * s + 40)

    def dense(P, step=4.0):
        out = []
        for (x0, y0), (x1, y1) in zip(P, P[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
            out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
        return out + [P[-1]]

    simp = [rdp_xy(px[p["i0"]:p["i1"] + 1], 0.7) for p in parts.values()]
    cloud = [dense(P) for P in simp]
    segs, labels = [], []
    (sx, sy), (ex, ey) = px[0], px[-1]
    endpts = [(sx + dx, sy - 10) for dx in (-20, 0, 20)] + [(ex + dx, ey + 22) for dx in (-20, 0, 20)]
    for k, (pid, p) in enumerate(parts.items()):
        P, d = simp[k], path_d(simp[k])
        others = [q for j, c in enumerate(cloud) if j != k for q in c] + endpts
        best = None
        for f in (.5, .35, .65, .2, .8):                  # number next to the line, where there is most air
            i = min(len(P) - 2, int((len(P) - 1) * f))
            (x0, y0), (x1, y1) = P[i], P[i + 1]
            L = math.hypot(x1 - x0, y1 - y0) or 1
            mx, my, nx, ny = (x0 + x1) / 2, (y0 + y1) / 2, -(y1 - y0) / L, (x1 - x0) / L
            for off in (11, 15):
                for side in (1, -1):
                    x, y = mx + side * off * nx, my + side * off * ny
                    if not (10 < x < width - 10 and 10 < y < height - 10):
                        continue
                    m = min([math.hypot(x - qx, y - qy) for qx, qy in others + labels] or [99])
                    if best is None or m > best[0] + 0.5:
                        best = (m, x, y)
        if best is None:
            best = (0, *P[len(P) // 2])
        labels.append((best[1], best[2]))
        segs.append(
            f'<a class="seg seg-{"a" if k % 2 == 0 else "b"}" data-seg="{pid}" href="#deel-{pid}">'
            f'<title>{labels_txt["part"]} {p["n"]}: {html.escape(p["title"])}</title>'
            f'<path class="line" d="{d}"/><path class="hit" d="{d}"/>'
            f'<g class="num"><circle cx="{best[1]:.1f}" cy="{best[2]:.1f}" r="13"/>'
            f'<text x="{best[1]:.1f}" y="{best[2]:.1f}">{p["n"]}</text></g></a>')

    bg = ""
    if bg_path and Path(bg_path).exists():
        water, roads, border, places = [], [], [], []
        for el in json.loads(Path(bg_path).read_text(encoding="utf-8")).get("elements", []):
            tags = el.get("tags", {})
            if el["type"] == "way" and el.get("geometry"):
                P = [proj(g["lon"], g["lat"]) for g in el["geometry"]]
                if all(x < -40 or x > width + 40 or y < -40 or y > height + 40 for x, y in P):
                    continue
                d = path_d(rdp_xy(P, 0.8))
                if tags.get("waterway") == "river":
                    water.append(d)
                elif tags.get("boundary") == "administrative":
                    border.append(d)
                elif tags.get("highway"):
                    roads.append(d)
            elif el["type"] == "node" and tags.get("place") in ("city", "town") and tags.get("name"):
                x, y = proj(el["lon"], el["lat"])
                if 12 < x < width - 12 and 12 < y < height - 6:
                    places.append((tags["name"], x, y))
        route = [q for c in cloud for q in c]
        shown = []
        for name, x, y in places:                        # towns, skipping any that crowd the route, a number or each other
            w = 3.2 * len(name) + 6                       # half the text width, roughly
            box = (x - w, y - 20, x + w, y + 2)
            on_route = any(box[0] <= qx <= box[2] and box[1] <= qy <= box[3] for qx, qy in route)
            on_number = any(x - w - 11 <= lx <= x + w + 11 and y - 28 <= ly <= y + 8 for lx, ly in labels)
            if not on_route and not on_number and \
               all(math.hypot(x - ox2, y - oy2) > 60 for _, ox2, oy2 in shown):
                shown.append((name, x, y))
        bg = ('<g class="bg">'
              + "".join(f'<path class="border" d="{d}"/>' for d in border)
              + "".join(f'<path class="water" d="{d}"/>' for d in water)
              + "".join(f'<path class="road" d="{d}"/>' for d in roads)
              + "".join(f'<text x="{x:.1f}" y="{y - 5:.1f}">{html.escape(n)}</text>' for n, x, y in shown)
              + '</g>')
    ex, ey = px[-1]
    svg = (f'<svg class="kaartsvg" viewBox="0 0 {width} {height}" role="group" aria-label="Overzichtskaart van de route">'
           + bg + "".join(segs)
           + f'<circle class="end" cx="{px[0][0]:.1f}" cy="{px[0][1]:.1f}" r="4"/>'
           f'<text class="endlabel" x="{px[0][0]:.1f}" y="{px[0][1] - 10:.1f}">Start</text>'
           f'<circle class="end" cx="{ex:.1f}" cy="{ey:.1f}" r="4"/>'
           f'<text class="endlabel" x="{ex:.1f}" y="{ey + 22:.1f}">Einde</text></svg>')
    meta = json.dumps([{"id": pid, "n": p["n"], "title": p["title"], "km": nl(p["km"])}
                       for pid, p in parts.items()], ensure_ascii=False)
    first = next(iter(parts))
    osm = '<p class="osm">Achtergrond: © OpenStreetMap-bijdragers</p>\n\n' if bg else ""
    return (svg + "\n\n"
            f'<p class="kaartinfo" id="kaartinfo">{html.escape(labels_txt["hint"])}</p>\n\n'
            + osm
            + f'<p class="nav" id="verder" hidden><a href="#deel-{first}">{html.escape(labels_txt["next"].replace("{n}", "1"))}<span>↓</span></a></p>\n\n'
            + "<script>" + MAP_JS.replace("__PARTS__", meta.replace("</", "<\\/"))
            .replace("__LABELS__", json.dumps(labels_txt, ensure_ascii=False).replace("</", "<\\/")) + "</script>\n")


def expand(md, parts, cfg, map_html="", L=None):
    L = L or LABELS["tufte"]
    used = set()

    def part(m):
        pid = m.group(1)
        intro = (m.group(2) or "").strip()
        if pid not in parts:
            sys.exit(f"tour.md: onbekend deel {pid!r}. Beschikbaar: {', '.join(parts)}")
        used.add(pid)
        p = parts[pid]
        head = L["heading"].format(part=L["part"], n=p["n"], total=len(parts), title=p["title"])
        return (f"## {head} {{#deel-{pid}}}\n\n"
                + (f"::: inleiding\n{intro}\n:::\n\n" if intro else "")
                + button(p["url"], L["start"], f"{nl(p['km'])} km") + "\n\n"
                + f'<p class="klaar"><button type="button" data-done="{pid}">{html.escape(L["mark"])}</button></p>\n')

    def overview(_):
        return "\n".join(f"- [{L['part']} {p['n']}: {p['title']}](#deel-{pid}) · {nl(p['km'])} km"
                         for pid, p in parts.items()) + "\n"

    def mymaps(_):
        if not cfg.get("my_maps_url"):
            print("   ! {{mymaps}} staat in tour.md, maar 'my_maps_url' is leeg in tour.json")
            return ""
        return button(cfg["my_maps_url"], "Bekijk de hele route op de kaart", "My Maps") + "\n"

    def playlist(_):
        url = cfg.get("playlist_url", "")
        m = re.search(r"open\.spotify\.com/(?:intl-[a-z]+/)?playlist/([A-Za-z0-9]+)", url)
        if not m:
            print("   ! {{playlist}} staat in tour.md, maar 'playlist_url' in tour.json is geen Spotify-playlistlink")
            return ""
        pid = m.group(1)
        src = f"https://open.spotify.com/embed/playlist/{pid}?utm_source=generator&amp;theme=0"   # theme=0: Spotify's dark player
        return (f'<div class="speler"><iframe class="playlist" src="{src}" height="352" loading="lazy" '
                'allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" '
                'title="Playlist op Spotify"></iframe></div>\n\n'
                + button(f"https://open.spotify.com/playlist/{pid}", "Open de playlist", "Spotify") + "\n")

    def arrival(m):
        t = m.group(1).strip()
        return f'<p class="aankomst">{html.escape(L.get("arrival", "Verwachte aankomst"))} <strong>{html.escape(t)}</strong></p>\n'

    # {{deel id}}, optionally followed by an intro block ("::: inleiding" ... ":::") that is placed above the button
    md = re.sub(r"^\{\{deel\s+(\S+)\}\}[ \t]*$(?:\s*\n:::+[ \t]*inleiding[ \t]*\n(.*?)\n:::+[ \t]*$)?", part, md, flags=re.M | re.S)
    md = re.sub(r"^\{\{aankomst\s+(.+?)\}\}[ \t]*$", arrival, md, flags=re.M)
    md = re.sub(r"^\{\{overzicht\}\}\s*$", overview, md, flags=re.M)
    md = re.sub(r"^\{\{kaart\}\}\s*$", lambda m: map_html, md, flags=re.M)
    md = re.sub(r"^\{\{mymaps\}\}\s*$", mymaps, md, flags=re.M)
    md = re.sub(r"^\{\{playlist\}\}\s*$", playlist, md, flags=re.M)
    for pid in parts:
        if pid not in used:
            print(f"   ! deel {pid!r} staat niet in tour.md (voeg {{{{deel {pid}}}}} toe)")
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="tour.json")
    ap.add_argument("--text", default="tour.md")
    ap.add_argument("--out", default="docs")      # GitHub Pages can serve the /docs folder
    ap.add_argument("--theme", help="tufte (standaard), gta, barrel of barrel-dark; overschrijft 'theme' in tour.json")
    ap.add_argument("--draft", action="store_true", help="schrijf tour-draft.md uit de pinbeschrijvingen")
    ap.add_argument("--kolomwoord", nargs="+", metavar="WOORD",
                    help="kijk of deze woorden als kolomwoord van de crypto passen, en stop")
    a = ap.parse_args()

    if a.kolomwoord:
        answers = crypto.collect(Path(a.text).read_text(encoding="utf-8"))
        if not answers:
            sys.exit("tour.md bevat nog geen {{antwoord ...}}")
        print(f"{len(answers)} antwoorden: {', '.join(answers)}")
        return crypto.check_words(answers, a.kolomwoord)

    base = Path(a.config).parent
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    lines, layer_pins = load_kml(base / cfg["kml"])
    pts = tour_line(lines, cfg["layers"])
    stops = resolve_stops(cfg, layer_pins, pts)
    parts = build_parts(cfg, stops, pts, resolve_vias(cfg, layer_pins, pts))
    print(f"route: {nl(sum(p['km'] for p in parts.values()))} km, {len(stops)} stops, {len(parts)} delen")
    for pid, p in parts.items():
        warn = "  ! lang deel: Google kan gaan afsnijden" if p["km"] > cfg.get("warn_km", 15) else ""
        forced = f", {p['forced']} verplicht via-punt" if p["forced"] else ""
        print(f"deel {p['n']:2d} ({pid}): {nl(p['km'])} km{forced}{warn}")

    if a.draft:
        write_draft(base / "tour-draft.md", stops, parts)
        return print("Klaar: tour-draft.md (kopieer wat je wilt naar tour.md)")
    if not shutil.which("pandoc"):
        sys.exit("Pandoc niet gevonden. Installeer het met: brew install pandoc")

    bg = base / cfg["background"] if cfg.get("background") else None
    if bg and not bg.exists():
        print(f"   ! {bg.name} bestaat nog niet: de kaart wordt zonder achtergrond getekend (zie fetch_background.py)")
    theme = a.theme or cfg.get("theme", "tufte")
    if theme not in LABELS:
        sys.exit(f"Onbekend thema {theme!r}. Kies uit: {', '.join(LABELS)}")
    L = {**LABELS[theme], **cfg.get("labels", {})}
    if cfg.get("banner_image"):
        L["image"] = cfg["banner_image"]
    if cfg.get("banner_images"):              # list (cycled in route order) or {part id: image}
        L["images"] = cfg["banner_images"]
    if cfg.get("banner_seconds"):             # how long a banner image stays on screen (default 3)
        L["seconds"] = float(cfg["banner_seconds"])
    imgs = ([L["image"]] if L.get("image") else []) + (
        list(L["images"].values()) if isinstance(L.get("images"), dict) else list(L.get("images") or []))
    L["gifs"] = {img: gif_seconds(base / img) for img in imgs if gif_seconds(base / img)}
    for img in ([L.get("image")] if L.get("image") else []) + (
            list(L["images"].values()) if isinstance(L.get("images"), dict) else list(L.get("images") or [])):
        if not (base / img).exists():
            print(f"   ! afbeelding {img!r} bestaat niet naast tour.json")
    text = crypto.expand(Path(a.text).read_text(encoding="utf-8"), cfg, L)
    text = expand(text, parts, cfg, render_map(parts, stops, pts, bg, L), L)
    css_files = ["site.css"] + ([] if theme == "tufte" else [f"{theme}.css"])
    out = Path(a.out)
    out.mkdir(exist_ok=True)

    extra_args, head, before = [], [], []
    opts = THEMES.get(theme, {})
    if opts.get("theme_color"):
        head.append(f'<meta name="theme-color" content="{opts["theme_color"]}">')
    if opts.get("logo"):                      # the brand's own headline font, if its web files were added
        found = [(f, k) for f, k in (("MonstroSolid.woff2", "woff2"), ("MonstroSolid.woff", "woff"))
                 if (base / "fonts" / f).exists()]
        if found:
            srcs = ", ".join(f'url("fonts/{f}") format("{k}")' for f, k in found)
            head.append('<style>@font-face{font-family:"MonstroSolid";font-weight:100 900;font-display:swap;'
                        f'src:{srcs}}}</style>')
            print("   MonstroSolid gevonden in fonts/: wordt gebruikt voor de koppen")
    logo = cfg.get("logo")
    if opts.get("logo") and logo:
        if not (base / logo).exists():
            print(f"   ! logo {logo!r} bestaat niet naast tour.json: de pagina krijgt geen logo")
        else:
            alt = html.escape(cfg.get("logo_alt", "Logo"))
            before.append(f'<div class="hero"><img class="logo" src="{html.escape(logo)}" alt="{alt}"></div>')
            mime = "image/svg+xml" if logo.lower().endswith(".svg") else "image/png"
            head.append(f'<link rel="icon" type="{mime}" href="{html.escape(logo)}">')
    with tempfile.TemporaryDirectory() as tmp:
        for name, flag, parts_ in (("head.html", "-H", head), ("before.html", "-B", before)):
            if parts_:
                f = Path(tmp) / name
                f.write_text("\n".join(parts_) + "\n", encoding="utf-8")
                extra_args += [flag, str(f)]
        subprocess.run(["pandoc", "-f", "markdown-implicit_figures", "-t", "html5", "-s"]
                       + [x for c in css_files for x in ("--css", c)] + extra_args
                       + ["-M", "document-css=false", "-o", str(out / "index.html")],
                       input=text, text=True, encoding="utf-8", check=True)
    for c in css_files:
        shutil.copy(base / c, out / c)
    (out / ".nojekyll").write_text("", encoding="utf-8")        # no Jekyll build on GitHub Pages
    for extra in ("images", "et-book", "fonts"):                          # optional folders next to this script
        if (base / extra).is_dir():
            shutil.copytree(base / extra, out / extra, dirs_exist_ok=True)
    print(f"Klaar: {out / 'index.html'}")


if __name__ == "__main__":
    main()
