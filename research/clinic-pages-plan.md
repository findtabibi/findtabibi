# Plan: one static page per clinic

Queued 17 Dec by the owner's decision through main. Not started: Dairut comes first, and a
half-built template across ten thousand records is hard to unpick. This note exists so the
thinking survives until the sweep ends.

## Why

The site now has 439 indexable pages (homepage, 27 governorates, 409 areas) and 10,761 clinic
records. A clinic is only reachable through the single-page app, whose canonical is the site
root, so no clinic can rank for «دكتور جلدية في ديروط» on its own. The area pages rank for the
place; the clinics inside them do not rank for the doctor.

## Shape

- One file per record: `/c/<id>.html` (e.g. `/c/fd-10534.html`). ASCII path on purpose: the area
  pages already showed how Arabic filenames turn into percent-encoded URLs that are painful to
  link and to check. Arabic lives in the title, the h1 and the body, not in the path.
- Same generator, same templates directory, one new template `page_clinic.html`. The card
  renderer and `source_line()` / `qualifier_notes()` are reused so a clinic page can never say
  something the card does not say.
- Content per page: name, doctor line when known, address, area link, governorate link, the same
  qualifier notes and source line as the card, the map search link, and «عيادات أخرى في
  <area>» listing up to eight neighbours so the page is not a dead end.
- Canonical: the clinic page itself. The app's `?clinic=fd-…&gov=…` deep link keeps working and
  gets a canonical pointing at the static page, so the two do not compete.

## Title and description

- Title: «<name> — <specialty as published> في <area>، <governorate> | FindTabibi». When the
  specialty is unknown, drop that clause rather than invent one.
- Description: address plus the source caveat, in the same words the card uses.

## Structured data

JSON-LD `MedicalClinic` (or `Physician` when the record is a person's clinic) with:
- `name`, `address` (streetAddress, addressLocality = area, addressRegion = governorate, EG)
- `telephone` only when `phones` is non-empty, and only with `phone_source` present in the page
- `openingHours` only when the hours were owner-supplied; never inferred
- `medicalSpecialty` only from a published specialty, never from the record's guess
- `sameAs` the map search link

No `aggregateRating`, no review markup: there are no reviews, and inventing them is both a lie
and a penalty risk.

## Sitemap and rollout

1. Build the template against 20 records chosen across villages, a hospital, an owner-added
   record and a registry-imported one, and read them.
2. Full build. At ~1.3 s for 409 pages, 10,761 should take well under a minute; check the commit
   size before pushing and consider generating in one commit even if it is large.
3. Sitemap becomes: homepage, governorates, areas, clinic pages. The `?clinic=` deep links stay
   out of it (they are one shell with one canonical).
4. Keep the area pages as they are: they carry the per-village list and the caveat banner, and
   they are what currently ranks.

## Open questions for the owner

- Arabic slug (`/c/ديروط-صنبو-عيادة-د-فلان.html`) or the id path above? The id path is safer and
  the Arabic still appears in the title; an Arabic slug is prettier in a shared link.
- Whether a clinic page should show the phone at all before anyone has verified it. Current rule
  on the cards: show it only with its source named.
