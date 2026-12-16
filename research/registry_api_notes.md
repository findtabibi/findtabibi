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
