#!/usr/bin/env python3
"""Derive a doctor's name from a facility name, the way the rest of the store does.

The store already shows a doctor for 4,175 records: where a facility is named after the person
who practises there, that name appears as the doctor. This module fills the gap where a record
has no doctor name at all. It is deliberately narrow — only a name that is purely a person's
name qualifies, because guessing which part of «مركز د/ محمد نجيب للعيون» is the person risks
inventing one, and inventing a name is the one thing this project never does.

The organisation test looks for a stem at the start of a token, with or without an Arabic
prefix, so «المركز» / «بجمعية» / «لعيادة» all count as organisations while «دويدار» (a surname
containing دار) and a trailing «عياد» (a surname) do not.
"""

import re

ORG_STEMS = (
    'عياد', 'مركز', 'مستشف', 'مستوص', 'وحده', 'وحدا', 'معمل', 'معام', 'صيدل', 'دار',
    'جمعي', 'شرك', 'مؤسس', 'كلينيك', 'حضان', 'مطران', 'كنيس', 'مسجد', 'لاب', 'مكتب',
    'مجمع', 'مستشفي', 'عياده', 'كلينك', 'سنتر', 'جروب',
)
PREFIXES = ('', 'ال', 'وال', 'بال', 'كال', 'لل', 'و', 'ب', 'ل', 'ك', 'ف')
ARABIC = re.compile(r'^[\u0621-\u064A\s]+$')


def norm(text):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', (text or ''))
    s = re.sub(r'[إأآ]', 'ا', s)
    return re.sub(r'\s+', ' ', s.replace('ة', 'ه').replace('ى', 'ي')).strip()


def is_organisation(name):
    tokens = norm(name).split()
    for i, token in enumerate(tokens):
        for prefix in PREFIXES:
            stem = next((s for s in ORG_STEMS if token.startswith(prefix + s)), None)
            if not stem:
                continue
            # «عياد» standing alone at the end of a personal name is a surname
            if stem == 'عياد' and token == 'عياد' and i == len(tokens) - 1 and len(tokens) >= 3:
                continue
            return True
    return False


def derive_doctor(name_ar):
    """Return the person's name when the facility name is simply that person's name."""
    name = (name_ar or '').strip()
    if not name or not ARABIC.match(name):
        return None
    if is_organisation(name):
        return None
    tokens = name.split()
    if not (2 <= len(tokens) <= 7):
        return None
    if any(len(t) < 2 for t in tokens):
        return None
    return name
