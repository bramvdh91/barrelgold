# Tour page: 2de Barrel Gold Race

Turns your My Maps route into one mobile web page: for every part of the route a heading, a button that opens Google Maps, and your own text (facts, tasks). Published with GitHub Pages.

## Folder contents

| File | What it is | Edit it? |
|---|---|---|
| `2de_Barrel_Gold_Race.kml` | Export from My Maps (put it in this folder) | Re-export after changing the map |
| `tour.json` | Which route layers to use, which layer holds the stops, link settings | Yes |
| `tour.md` | The page itself: your text plus `{{deel ...}}` markers | Yes |
| `tour-draft.md` | Written by `--draft` from your pin descriptions. Never overwrites `tour.md` | Copy from it |
| `site.css` | Fonts and colours (Tufte-ish), map and button styles | To taste |
| `gta.css` | Optional theme: neon dusk, "Missie" wording (see Themes) | To taste |
| `barrel.css` | Optional theme: the tour's own look, from Bas' logo and colours (see Themes) | To taste |
| `barrel-dark.css` | Optional theme: dark variant of the barrel look, after Bas' Gemini page (see Themes) | To taste |
| `fetch_background.py` | Downloads rivers, main roads, border and towns from OpenStreetMap | Run once |
| `background.json` | Its result (not included until you run it) | No |
| `build_site.py` | The generator (standard library only) | No |
| `docs/` | The generated site. Safe to delete and rebuild | No |
| `images/barrel-logo.png` | The tour logo by Bas (700 px, transparent corners) | Replace to change logo |
| `fonts/` | Inter (OFL licence, subset to Latin) for the barrel theme; optional `MonstroSolid.woff2` | |
| `et-book/` | Optional, for the tufte theme. Copied into `docs/` if present | |

## Build

```
brew install pandoc      # once
python3 build_site.py            # builds docs/index.html
python3 build_site.py --draft    # writes tour-draft.md from the pin descriptions in the KML
```

Open `docs/index.html` in a browser, then check every button **on a phone**.

## Stops and parts

The pins in the My Maps layer named in `stops_layer` (in `tour.json`) are your stops. The script puts them in route order, and a *part* is the stretch between two consecutive stops. Each part gets one Google Maps link with at most 3 waypoints, which keeps Google from shortcutting your route. Parts longer than `warn_km` (default 15) get a warning: add a pin in My Maps.

- **Edit the map, re-export, rebuild.** The KML stays the single source for where the stops are.
- **Pins more than `max_off_km` (default 200 m) from the route** are skipped, with a message. Move the pin onto the road. Pins 100-200 m away work, but the part ends at the nearest point of the line.
- **`skip`**: pin names that should not be a stop (for example a route-shaping point). Text about them can still go in the nearby part.
- **`names`**: display names, by id. The id is the pin name in lowercase without accents, e.g. `"start-herkenrode": "Herkenrode"`.
- The first and last stop are the two ends of the route. A route that passes a pin twice is not supported in this mode; use an explicit `"stops"` list instead (`{"id": "x", "pin": "Pin name", "name": "Shown name"}` or `"at": [lat, lon]`, in route order).

## Writing tour.md

- `--draft` is the quickest start: it writes a `{{deel ...}}` marker for every part, plus the description of the pin where the part *ends* (a question becomes an `::: opdracht` block, anything else a `::: weetje` block).
- `{{deel id}}` inserts the heading and Maps button of the part that *starts* at that stop.
- `{{kaart}}` inserts the overview map (see below). `{{overzicht}}` inserts a plain list of all parts. `{{mymaps}}` inserts a button to your My Maps overview (set `my_maps_url` in `tour.json`). `{{playlist}}` inserts a Spotify player plus an "Open de playlist" button (set `playlist_url` in `tour.json`; the tracking part of a copied link is dropped). In phone browsers the player usually plays 30-second previews only; the button opens the full playlist in the app.
- Text under a part is for the stop where that part ends: read it on arrival.
- **Intro under the title.** Put a `::: inleiding` block directly under `{{deel id}}`. It appears between the part title and the Start button, so people read it before they set off. Several paragraphs are fine:

  ```
  {{deel stookkot}}

  ::: inleiding
  Een korte inleiding op deze etappe.
  :::
  ```

  The block must come right after the marker, with nothing in between.
- **Expected arrival time.** `{{aankomst ca. 12u15}}` shows "Verwachte aankomst **ca. 12u15**" wherever you put it. Put it at the top of the text for the stop where the part ends, because that is read on arrival. What follows the marker is shown as you type it, so write "ca.", a range or whatever you like. The label comes from the `arrival` key in the theme labels (override it with `"labels": {"arrival": "Aankomst"}` in `tour.json`).
- Facts and tasks:

  ```
  ::: opdracht
  **Opdracht.** Take a team photo at the church.
  :::
  ```

  Use `::: weetje` for facts. Images go in `images/` and are referenced as `![](images/foto.jpg)`.

## Overview map

`{{kaart}}` draws your route as numbered segments. Tapping a segment shows its title and a link to that part. Every part has a "Markeer als gereden" button: finished parts turn grey on the map, and a "Ga verder" button jumps to the next unfinished part. This is remembered in the browser of that phone, without an account.

**Background (rivers, main roads, the border, towns).** The data comes from OpenStreetMap, not from a drawing:

```
python3 fetch_background.py    # needs internet; writes background.json
python3 build_site.py
```

Run it once. Without `background.json` the map is drawn on a blank background. The page then shows "© OpenStreetMap-bijdragers", which the licence requires. If the download fails, the script prints the query to paste into overpass-turbo.eu instead. Roads and rivers can be changed in the query inside `fetch_background.py`.

Google Maps data cannot be used for this: its terms do not allow extracting map data for your own drawings.

## Themes

The page has four looks. `tufte` is the default. For the neon-dusk look, set `"theme": "gta"` in `tour.json` or run:

```
python3 build_site.py --theme gta
```

`gta.css` is loaded on top of `site.css`. The wording changes with the theme: "Deel 3" becomes "Missie 3/16", the buttons become "Start missie" and "Missie geslaagd?", and marking a part shows a "Missie geslaagd" banner. Override any word with `"labels"` in `tour.json`, for example `"labels": {"part": "Etappe", "banner": ""}` (an empty banner switches it off). Keys: `part`, `heading`, `start`, `mark`, `marked`, `next`, `goto`, `hint`, `banner`.

### The barrel theme

`python3 build_site.py --theme barrel`, or `"theme": "barrel"` in `tour.json`. It follows Bas' brief:

- **Colours:** `#f5c443` page, `#000000` for text, strips and buttons, `#877852` (khaki) for lines and decoration. All three are variables at the top of `barrel.css`. Khaki is too pale for small text on yellow (contrast 2.7, where 4.5 is the minimum), so text uses a darker derived khaki, `#5a4f33` (4.9). On black, plain khaki is fine (4.8). Black on yellow is 12.9.
- **Fonts:** Inter for running text, self-hosted in `fonts/` (four small files, so no Google request). Headings use Inter Black in capitals.
- **Logo:** `tour.json` has `"logo"` and `"logo_alt"`. The logo sits in a black block at the top, and doubles as the browser-tab icon. The page background colour also sets the phone's browser bar to yellow.
- **Navigation button:** a black pill (fully rounded), under a black strip with small corners, so the two differ in shape.
- **Wording:** "Etappe 3/16", "Start etappe", "Etappe gereden", and a "Proost!" banner when you mark one done. Same override mechanism as before (`"labels"`).
- **Map:** a black card with the route in yellow and white, finished parts in dull khaki, rivers and roads in khaki.
- **No dark mode** in this theme: the brand yellow does not invert well.

**MonstroSolid (the lettering in the logo).** It is not used for headings, because the visitors' phones do not have it, and a font can only be served from a website with a web licence from its maker. The logo already carries that lettering as drawn shapes. If Bas has a web licence, put `MonstroSolid.woff2` (and/or `.woff`) in `fonts/`: the build detects it and uses it for the headings and buttons.

### The barrel-dark theme

`python3 build_site.py --theme barrel-dark`, or `"theme": "barrel-dark"` in `tour.json`. A dark alternative to `barrel`, after the page Bas made with Gemini. It uses the same logo, Inter fonts and wording ("Etappe"), and has its own colours in the `:root` block of `barrel-dark.css`:

- **Colours:** charcoal page (`#121417`), cards `#191c21`, gold `#f5c443` for titles, route and buttons, red for the "Opdracht" label, grey for facts.
- **Navigation button:** a solid gold pill, so it differs clearly from the plain gold part title. In `barrel` the button is a black pill under a black strip with small corners.
- **Map:** dark card, gold route, solid blue rivers and grey roads (no transparency, so overlaps do not darken), finished parts grey.
- **Dark only:** no light mode.

In the gta theme, `::: opdracht` blocks show as "Zijmissie" and `::: weetje` blocks as "Loading tip". The label words come from `gta.css`, so edit them there. Your intro text in `tour.md` is not changed by the theme, so write "missie" there yourself.

For the condensed headline font, download Anton (free, OFL licence) and save it as `fonts/Anton-Regular.woff2`. Without it the page falls back to Impact or a system condensed font. Do not use any game's logo or its logo font.

## Cheer image instead of text

When you mark a part as done, the page can show a picture or gif instead of the banner text ("Proost!"). Put the files in `images/` and set, in `tour.json`:

- `"banner_image": "images/proost.gif"`: the same image every time.
- `"banner_images": ["images/a.gif", "images/b.gif", ...]`: a different image per part, in route order. With fewer images than parts the list starts over.
- `"banner_images": {"stookkot": "images/a.gif"}`: per part id. Parts not listed use `banner_image`.

The image is shown for 3 seconds (change it with `"banner_seconds": 5`), or longer when a gif needs more time to play once through before it fades, and the banner text becomes its alt text. The build warns about files that do not exist.

## Forcing the route through a place

If Google shortcuts a part, force a waypoint where it goes wrong:

- **`"via": [[lat, lon], ...]`** in `tour.json`: coordinates (right-click a spot in Google Maps to copy them). Each one is snapped to the nearest point of your route.
- **`"via_layer": "Via"`**: or put the pins in a separate My Maps layer with that name, and every pin there is forced.

A forced point takes one of the part's `via_per_part` waypoints (default 3), and the rest are placed automatically. If a part needs more than 3 forced points, cut it with an extra stop instead.

## Link settings (`tour.json`)

- `via_per_part` (default 3): waypoints per link. Google honours few more in mobile browsers.
- `from_here` (default false): leave out the starting point, so Google starts from the phone's current location. Handy at a stop, but the route no longer starts exactly where you drew it.
- `navigate` (default false): ask Google to start turn-by-turn straight away. Ignored where unsupported.

## Publish on GitHub Pages

1. Create a new **public** repo (e.g. `barrel`) and push this folder.
2. In the repo: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. The page appears at `https://<you>.github.io/barrelgold/`.

**Automatic rebuild.** `.github/workflows/build-site.yml` runs `build_site.py` on GitHub whenever `tour.md` (or `tour.json`, the KML, the CSS, `background.json`, `images/` or `fonts/`) changes on `main`, and deploys the result straight to GitHub Pages. It commits nothing, so it works with branch protection on `main`, and the `docs/` in the repo may lag behind the live page (that's fine; it's only your local preview). So you can edit `tour.md` or upload a new KML straight on github.com and the page updates a minute or two later. Follow it under the repo's **Actions** tab, where **Run workflow** also starts a rebuild by hand.

Note that a public repo also exposes `tour.md` and the KML to anyone who looks.

## Before the day

1. Open every button on a phone, in the Maps app. Check that it follows your road. Add stops where it does not.
2. Open the page once on wifi, and keep a screenshot of each part as a fallback. Dead spots exist in the hills.
3. Check parking at each stop.

## Answer boxes and the crypto grid

Put the answer under a question in `tour.md`, on its own line inside the `::: opdracht` block:

```
::: opdracht
**Opdracht.** Welke paus verleende deze kerk de status van Basiliek?

{{antwoord Pius XI}}
:::
```

Each `{{antwoord ...}}` becomes an answer box ("Antwoord vraag 3 (6 letters)") with letter cells. Questions are numbered in the order the boxes appear. `{{crypto}}` places the final grid: one row per answer, shifted so that one letter of each answer lands in a single highlighted column. Read from top to bottom, that column spells `"kolomwoord"` in `tour.json`. The build reorders the rows and picks the letters so that the grid is as narrow as possible.

- Answers are normalized: capitals only, accents, spaces and signs dropped (`Pius XI` → `PIUSXI`).
- The answers never reach the page: only their lengths and which letter goes into the column. Participants' input stays in their phone's localStorage. Don't put real answers in an HTML comment in `tour.md`, because pandoc copies comments into the page.
- The kolomwoord needs as many letters as there are answers, and each letter must come from a different answer. To try words: `python3 build_site.py --kolomwoord GOLDBARRELS KAPELLETJES`.
