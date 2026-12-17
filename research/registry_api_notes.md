# Syndicate registry API — what actually works (measured 17 Dec 2026)

Endpoint: `https://www.ems.org.eg/api/inquiry/clinic`

Parameters, from the inquiry page's own bundle:
- `governorate` — the registry's own spelling, **bare Arabic, no hamza**: `اسيوط`, `الاسكندرية`,
  `الاسماعيلية`, `اسوان`, `البحر الاحمر`. Passing `أسيوط` returns nothing, which is why the
  earlier national crawl missed governorates.
- `clinicType` — one of `عيادة خاصة`, `عيادات تخصصية`, `مستشفى`, `دار النقاهة`,
  `مركز تخصصي`, `معامل تحليل`, `معمل تحاليل (خاص)`.
- `name` — a contains filter on the facility name. `name` alone, without `governorate` or
  `clinicType`, is rejected with «من فضلك اكتب اسم المنشأة أو اختر نوع المنشأة أو المحافظة».

Two hard limits:
1. **19 rows per query.** No paging parameter exists; the web UI itself shows at most 19.
   Anything past that needs a longer `name` prefix.
2. **Silent throttling.** Repeated queries come back `{"data":[]}` — HTTP 200, no error — not
   a rate-limit status. An empty result is therefore not proof of an empty governorate. Pace
   queries at least a second apart and re-ask before believing a zero.

Consequence: a complete enumeration is a prefix walk (expand one letter deeper whenever a
query returns the 19-row cap), paced slowly. It is a long job, not a few hundred requests.

Gap measured with two prefixes per governorate (`ا`, `م`), clinics only, paced:
most governorates returned 19–20 facilities that are **not** in our records at all
(Red Sea, Ismailia, Aswan, Dakahlia, Beheira, Fayoum, Menoufia, Minya, Qalyubia, New Valley,
Suez, Beni Suef, Port Said, Damietta, Sharqia, South Sinai, Kafr el-Sheikh, Matrouh, Luxor,
Qena, North Sinai, Sohag). Cairo, Giza, Alexandria and Assiut showed none in that sample,
which fits them being the governorates the earlier crawl covered.

## Doctor search endpoint: name only, no address

`https://www.ems.org.eg/api/inquiry/doctor?name=<substring>` answers, and `name` is the only
parameter it honours. `governorate` is accepted silently and ignored: `name=م` returns the same
nationwide rows with and without it. Rows carry `ID`, `DOCTORNAME`, `SPECIALIZATION_ARABIC_NAME`,
`CONSULTANT_TYPE`, `REG_YEAR` and nothing else: no clinic, no address, no phone. There is no
detail route (`?id=` and `/doctor/<id>` both answer "اسم الطبيب مطلوب" or 404), so a name cannot be
turned into a location.

Matching is substring, not prefix, and capped like the clinic endpoint. Because no row carries an
address, this endpoint cannot place a doctor in a village and is not a discovery source for the
directory. It is only usable to confirm that a doctor name taken from a clinic record exists in
the registry and to read their registered specialty.

The inquiry page's own JavaScript calls exactly two endpoints, `api/inquiry/clinic` and
`api/inquiry/doctor?name=`, so there is no hidden branch or address search to find.

## Open question: «نزلة مصطفى» in registry addresses

The registry row «العيادات التخصصية للراهبات الاليزابتين | نزلة مصطفى - ديروط - اسيوط» names a
place the village list does not hold exactly: it has «نزلة مصطفى عبد الحليم», and `mentions` only
matches the full name. Two readings are possible, and the difference decides whether the row is a
village record or a town record:

1. «نزلة مصطفى» is the everyday short form of «نزلة مصطفى عبد الحليم».
2. It is a separate hamlet in the markaz that the village list (built from ar.wikipedia «قرى ديروط»)
   does not list.

Do not import it either way until the village list is checked against another source. If it turns
out to be the same village, add «نزلة مصطفى» as an alias in dairut_villages.json rather than a new
village, and give the alias its source in the file.
