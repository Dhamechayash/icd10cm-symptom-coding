"""Small text helpers shared by every stage.

Matching is done on a *normalised* copy of the text, but evidence is always cut from
the original note using character offsets, so quotes are exact.
"""
from __future__ import annotations

import re

# British -> American spellings used by ICD-10-CM. Applied to lowercase text.
_SPELLING = [
    ("oesophag", "esophag"), ("oedema", "edema"), ("diarrhoea", "diarrhea"),
    ("dyspnoea", "dyspnea"), ("haemat", "hemat"), ("haemorrh", "hemorrh"), ("haem", "hem"),
    ("anaem", "anem"), ("ischaem", "ischem"), ("paediatr", "pediatr"), ("tumour", "tumor"),
    ("oestro", "estro"), ("foetal", "fetal"), ("orthopaed", "orthoped"), ("gynaec", "gynec"),
    ("leukaem", "leukem"), ("septicaem", "septicem"), ("coeliac", "celiac"), ("faec", "fec"),
    ("apnoea", "apnea"), ("pyrexial", "pyrexial"), ("colour", "color"),
]

STOPWORDS = {"a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or", "with",
             "without", "by", "from", "is", "was", "nos", "unspecified", "other", "type",
             "site", "not", "specified", "elsewhere", "classified"}

WORD = re.compile(r"[a-z0-9]+")


def us_spelling(text: str) -> str:
    t = text.lower()
    for gb, us in _SPELLING:
        # only at the start of a word (or after a hyphen): 'gastroesophageal' already
        # contains 'oesophag' and must not be touched.
        t = re.sub(rf"(?<![a-z]){gb}", us, t)
    return t


def normalise(text: str) -> str:
    """Lowercase, US spelling, punctuation -> space. 'Gastro-oesophageal' -> 'gastroesophageal'."""
    t = us_spelling(text)
    t = re.sub(r"(gastro|broncho|naso|oro|cardio|neuro|uro|osteo|musculo)-(?=[a-z])", r"\1", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def stem(word: str) -> str:
    """Very small stemmer: enough to match plurals ('crackles'/'crackle', 'feet'/'foot')."""
    irregular = {"feet": "foot", "teeth": "tooth", "lymph": "lymph"}
    if word in irregular:
        return irregular[word]
    for suf in ("ies", "es", "s"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            if suf == "ies":
                return word[:-3] + "y"
            if suf == "es" and word[-3] in "sxz":
                return word[:-2]
            return word[:-1] if suf == "s" and not word.endswith("ss") else word
    return word


def content_words(text: str) -> list[str]:
    return [stem(w) for w in WORD.findall(normalise(text)) if w not in STOPWORDS]


def phrase_in(phrase: str, text_norm: str) -> bool:
    """Whole-word phrase containment on normalised strings (plural-tolerant on last word)."""
    p = normalise(phrase)
    if not p:
        return False
    pattern = r"\b" + re.escape(p) + r"(?:s|es)?\b"
    return re.search(pattern, text_norm) is not None


def sentences(text: str) -> list[str]:
    """Split source-document text into sentences / list items for quoting."""
    parts = re.split(r"(?<=[.!?])\s+|\n+|\s{2,}", text)
    return [p.strip() for p in parts if p and p.strip()]
