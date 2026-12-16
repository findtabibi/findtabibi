# FindTabibi

دليل عيادات خاصة في مصر — موقع ثابت من صفحة HTML واحدة وملفات بيانات JSON.
Live site: https://findtabibi.github.io/findtabibi/

## Rebuilding the site

Everything on the site is generated from one data file, `build/data/data-all.json`.
Nothing else is a source. To change the site, change records there and rebuild:

    python3 build/build.py

That writes `index.html`, `data.json`, `data-<gov>.json` for each governorate,
`data-cg.json`, `data-all.json`, `gov/<code>.html`, `areas/<gov>-<area>.html`,
`sitemap.xml`, `robots.txt`, the terms and privacy pages, the Google verification
file and the fonts, into the repository root.

Preview somewhere else without touching the live files:

    OUT_DIR=/tmp/preview BASE_URL='http://localhost:8000' python3 build/build.py

`BASE_URL` defaults to `https://findtabibi.github.io/findtabibi` and is used in
canonical links, the sitemap and `robots.txt`.

Then publish:

    git add -A
    git -c user.email=agent@findtabibi.local -c user.name=findtabibi commit -m "..."
    GIT_SSH_COMMAND='ssh -o StrictHostKeyChecking=no -o BatchMode=yes' \
      git push git@github.com:findtabibi/findtabibi.git main

GitHub Pages serves the root of `main` and picks a push up in roughly a minute.
Check the live page with a cache-busting query before calling it live.

## What lives where

| Path | What it is |
| --- | --- |
| `build/data/data-all.json` | the data store: every record plus `specs`, `cats`, `gov_points` |
| `build/build.py` | the generator; the only code that writes site files |
| `build/templates/` | the HTML templates for the homepage, governorate pages and area pages |
| `build/static/` | files copied as-is: terms, privacy, robots, the Google verification file, fonts |
| `build/gov_order.txt` | the display order of governorates in lists; edit to reorder |
| `areas/`, `gov/`, `data*.json`, `index.html`, `sitemap.xml` | generated, do not edit by hand |

## Record fields

`name_ar`, `addr_ar`, `addr_display`, `gov`, `gov_ar`, `gov_en`, `area_ar`,
`area_en`, `spec`, `doctor_ar`, `phones`, `verified_at`, `id`, plus the source
fields `imported`, `owner_added`, `source_name`, `source_url`, `source_note`.

A record shows the registry as its source unless `imported` is true; imported
records show `source_name`. Every record keeps its own source line — never the
syndicate badge on an imported row.
