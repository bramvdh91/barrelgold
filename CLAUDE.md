# 2de Barrel Gold Race

Tour material for a car tour among friends (the "2de Barrel Gold Race", Belgian/Dutch Limburg). Goal: a workflow that turns the route drawn in Google My Maps into the booklet participants use on the day. Texts for participants are in Dutch; the code and README are in English.

## Current state

- **Main output: the mobile tour page.** `build_site.py` reads the KML export plus `tour.json` and `tour.md`, and writes `docs/index.html` (GitHub Pages). It has one part per stage, Google Maps buttons, an overview map and a "gereden" tracker. Themes: `tufte`, `gta`, `barrel` (the current one, Bas' brand), `barrel-dark`. README.md is the full manual.
- **Older: the printed PDF roadbook.** `build_roadbook.py` + `make_pdf.py` turn `booklet.md` into `booklet.pdf` (Pandoc + WeasyPrint, QR codes per stage). It is kept for a paper version, but new work goes into the site.
- The route lives in My Maps; the KML is the single source for the stops. To change the route, change the map, export it again and rebuild.

## Rules

- Build the page with `python3 build_site.py` after editing the map or `tour.md`.
- Do not use Google Maps data for the overview map; use `fetch_background.py` (OpenStreetMap) instead.
- Run `python3 fetch_background.py` once to create `background.json`; do not hand-edit it.
- Do not edit files in `docs/` by hand; change the sources and rebuild.
- Copy text from `tour-draft.md` into `tour.md` rather than editing `tour-draft.md` as the source.
